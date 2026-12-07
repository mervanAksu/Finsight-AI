"""Skor duyarlılık analizi (FR-11; P1, 4. rapor "sonuçların yorumu").

Soru: ağırlıklar ve eşikler (v3: ağırlık sürümü ``v2-2026-12``, yalnızca 5 finansal bileşen;
sözleşme v1.12) optimize edilmiş bir model değil, başlangıç önerisidir (financial-analysis
SKILL.md §3). Bu seçimler biraz değişince skor, bant ve şirketlerin
sıralaması ne kadar değişir?

Kullanım:
    python -m finsight.bench_score                      # veritabanındaki tüm skorlu şirketler
    python -m finsight.bench_score MSFT AAPL NVDA --json sonuc.json

Senaryolar (her biri üretimdeki ``scoring.compute_score`` ile, yalnızca ``components_spec``
değiştirilerek hesaplanır; veri ve oranlar aynıdır. v3'te metin sinyalleri skora girmez,
yalnızca eski çağrı uyumu için geçirilir):

- ``agirlik``: her bileşenin ağırlığı ayrı ayrı +5 / −5 puan; toplam yeniden oranlanır. Ağırlığı
  0'a düşüren adım atlanır (o bir "çıkarma" senaryosudur, ``cikar`` ailesinde zaten var).
- ``esik``: her gösterge için aralık genişliğinin %20'si kadar (w = b − a; ters yönlü
  göstergede de doğru çalışır), yönü tutarlı dört senaryo:
  genişlet (a − 0,2w, b + 0,2w), daralt (a + 0,2w, b − 0,2w),
  sıkılaştır (a + 0,2w, b + 0,2w: aynı puan için daha iyi değer gerekir),
  gevşet (a − 0,2w, b − 0,2w). Örnek: net kâr marjı %0–%20 → sıkılaştır %4–%24.
- ``cikar``: her bileşen tek tek çıkarılır (ağırlık 0).
- ``esit``: beş finansal bileşen eşit ağırlıklı (20'şer; toplam 100). Toplam üretimdeki 85'ten
  farklıdır ama toplam ağırlıklı ortalama olduğu için ölçek sonucu değiştirmez; mutlak
  "kullanılan ağırlık ≥ 50" kuralı her iki ölçekte de en az 3 bileşen ister.

Ölçülenler: şirket başına en büyük mutlak skor değişimi, bant değişen senaryo sayısı; şirketler
arası sıralama kararlılığı (Spearman sıra korelasyonu, taban sıralamaya göre en düşük değer);
hiçbir şirketi etkilemeyen senaryolar (ör. o göstergeyi kullanan şirket yoksa) ve toplamı
üretilemeyen (kullanılan ağırlık < 50) şirket-senaryo sayısı ayrıca raporlanır.

Veritabanından yalnızca okur, SEC'e ve LLM'e istek atmaz. Skor yatırım tavsiyesi değildir.
"""

from __future__ import annotations

import argparse
import copy
import json
import sys
from collections.abc import Callable, Sequence

from .console import safe_stdio
from . import DISCLAIMER
from .scoring import COMPONENTS, band, compute_score

WEIGHT_STEP = 5
THRESHOLD_SHIFT = 0.2  # aralık genişliğinin oranı
# (ad, a katsayısı, b katsayısı): a' = a + ka·w, b' = b + kb·w, w = b − a
THRESHOLD_MOVES = (("genişlet", -1, 1), ("daralt", 1, -1), ("sıkılaştır", 1, 1),
                   ("gevşet", -1, -1))


# --------------------------------------------------------------------------- senaryolar


def _spec() -> list[dict]:
    return copy.deepcopy(COMPONENTS)


def scenarios() -> list[dict]:
    """[{"family", "name", "spec"}] — taban (değişmemiş) senaryo dahil değildir."""
    out: list[dict] = []
    for i, comp in enumerate(COMPONENTS):
        for step in (WEIGHT_STEP, -WEIGHT_STEP):
            weight = comp["weight"] + step
            if weight <= 0:  # çıkarma senaryosu; cikar ailesinde
                continue
            spec = _spec()
            spec[i]["weight"] = weight
            out.append({"family": "agirlik", "spec": spec,
                        "name": f"{comp['key']} ağırlık {comp['weight']}→{weight}"})
    for i, comp in enumerate(COMPONENTS):
        for j, ind in enumerate(comp["indicators"]):
            key, label, kind, a, b = ind
            w = b - a
            for move, ka, kb in THRESHOLD_MOVES:
                spec = _spec()
                spec[i]["indicators"][j] = (key, label, kind, a + ka * THRESHOLD_SHIFT * w,
                                            b + kb * THRESHOLD_SHIFT * w)
                out.append({"family": "esik", "spec": spec, "name": f"{key} eşikleri {move}"})
    for i, comp in enumerate(COMPONENTS):
        spec = _spec()
        spec[i]["weight"] = 0
        out.append({"family": "cikar", "spec": spec, "name": f"{comp['key']} çıkarıldı"})
    # Toplam 100 korunur: compute_score'un "kullanılan ağırlık ≥ 50" kuralı mutlak değerdir;
    # ağırlıklar 1 olsaydı hiçbir skor üretilmezdi.
    spec = _spec()
    for comp in spec:
        comp["weight"] = 100 / len(spec)
    out.append({"family": "esit", "spec": spec, "name": "eşit ağırlık"})
    return out


# --------------------------------------------------------------------------- istatistik


def _ranks(values: Sequence[float]) -> list[float]:
    """Ortalama sıra (eşitlikte ortalama), 1 = en büyük."""
    order = sorted(range(len(values)), key=lambda i: -values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman(x: Sequence[float], y: Sequence[float]) -> float | None:
    """Spearman sıra korelasyonu (eşitliklere dayanıklı: sıralar üzerinde Pearson)."""
    n = len(x)
    if n < 2 or n != len(y):
        return None
    rx, ry = _ranks(x), _ranks(y)
    mx, my = sum(rx) / n, sum(ry) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = sum((a - mx) ** 2 for a in rx)
    vy = sum((b - my) ** 2 for b in ry)
    if vx == 0 or vy == 0:
        return None
    return cov / (vx * vy) ** 0.5


# --------------------------------------------------------------------------- analiz


def analyze(inputs: dict[str, dict],
            score_fn: Callable[..., dict] = compute_score) -> dict:
    """inputs: {ticker: {"ratios", "facts", "signals", "dynamic"}} → sonuç sözlüğü (saf)."""
    tickers = sorted(inputs)
    base = {t: score_fn(inputs[t]["ratios"], inputs[t]["facts"], inputs[t]["signals"],
                        dynamic=inputs[t]["dynamic"]) for t in tickers}
    scored = [t for t in tickers if base[t]["total"] is not None]
    per_company = {t: {"base_total": base[t]["total"], "base_band": base[t]["band"],
                       "coverage": base[t].get("coverage"), "max_abs_delta": 0.0,
                       "max_delta_scenario": None, "band_changes": 0}
                   for t in scored}
    rows = []
    for sc in scenarios():
        totals = {}
        for t in scored:
            r = score_fn(inputs[t]["ratios"], inputs[t]["facts"], inputs[t]["signals"],
                         dynamic=inputs[t]["dynamic"], components_spec=sc["spec"])
            totals[t] = r["total"]
            pc = per_company[t]
            if r["total"] is None:
                continue
            delta = r["total"] - base[t]["total"]
            if abs(delta) > pc["max_abs_delta"]:
                pc["max_abs_delta"], pc["max_delta_scenario"] = abs(delta), sc["name"]
            if band(r["total"]) != base[t]["band"]:
                pc["band_changes"] += 1
        both = [t for t in scored if totals.get(t) is not None]
        rho = spearman([base[t]["total"] for t in both], [totals[t] for t in both])
        deltas = [abs(totals[t] - base[t]["total"]) for t in both]
        rows.append({"family": sc["family"], "name": sc["name"],
                     "max_abs_delta": max(deltas) if deltas else None,
                     "mean_abs_delta": sum(deltas) / len(deltas) if deltas else None,
                     "band_changes": sum(band(totals[t]) != base[t]["band"] for t in both),
                     # toplamı üretilemeyen şirket (kullanılan ağırlık < 50): ölçümden düşer
                     "no_total": len(scored) - len(both),
                     "no_effect": bool(deltas) and max(deltas) == 0,
                     "spearman": rho, "totals": totals})
    families = {}
    for fam in ("agirlik", "esik", "cikar", "esit"):
        fr = [r for r in rows if r["family"] == fam]
        rhos = [r["spearman"] for r in fr if r["spearman"] is not None]
        # hiçbir şirketin toplamı üretilemeyen senaryo (deltas boş) ortalamaya 0 olarak girmez
        effective = [r for r in fr if r["mean_abs_delta"] is not None and not r["no_effect"]]
        families[fam] = {
            "scenarios": len(fr),
            "no_effect_scenarios": len(fr) - len(effective),
            "max_abs_delta": max((r["max_abs_delta"] or 0.0) for r in fr) if fr else None,
            # ortalama yalnızca en az bir şirketi etkileyen senaryolar üzerinden
            "mean_abs_delta": (sum(r["mean_abs_delta"] or 0.0 for r in effective)
                               / len(effective) if effective else None),
            "band_changes": sum(r["band_changes"] for r in fr),
            "company_scenarios": len(fr) * len(scored),
            "no_total": sum(r["no_total"] for r in fr),
            "min_spearman": min(rhos) if rhos else None,
        }
    return {"tool": "finsight.bench_score", "companies": scored,
            "per_company": per_company, "families": families, "scenarios": rows,
            "notes": ["Ağırlık ve eşikler doğrulanmış bir model değil, başlangıç önerisidir.",
                      DISCLAIMER]}


# --------------------------------------------------------------------------- veritabanı


def load_inputs(session, tickers: Sequence[str] | None = None) -> dict[str, dict]:
    """Veritabanındaki analiz edilmiş şirketler için skor girdileri (jobs.compute_and_save_score
    ile aynı kaynaklar: yıllık + TTM seri; metin sinyalleri ve son risk farkı v3'te skora
    girmez, uyum için yüklenir)."""
    from sqlalchemy import select

    from . import repository as repo
    from .jobs import text_signals_for
    from .models import Company
    from .ratios import compute_ratios

    wanted = {t.upper() for t in tickers} if tickers else None
    out: dict[str, dict] = {}
    for company in session.scalars(select(Company).order_by(Company.ticker)):
        if wanted is not None and (company.ticker or "").upper() not in wanted:
            continue
        if not repo.is_company_analyzed(session, company.id):
            continue
        facts = repo.load_facts(session, company.id)
        dynamic = repo.load_dynamic(session, company.id, facts)
        signals = text_signals_for(repo.load_sentiment_sections(session, company.id),
                                   repo.load_risk(session, company.id))
        out[company.ticker] = {"facts": facts, "dynamic": dynamic, "signals": signals,
                               "ratios": compute_ratios(facts, periods=3, dynamic=dynamic)}
    return out


def _fmt(x: float | None, digits: int = 1) -> str:
    return "—" if x is None else f"{x:.{digits}f}".replace(".", ",")


def report(result: dict) -> str:
    lines = [f"Skor duyarlılık analizi: {len(result['companies'])} şirket "
             f"({', '.join(result['companies'])}), {len(result['scenarios'])} senaryo", ""]
    lines.append(f"{'Şirket':8s} {'Taban':>6s} {'Bant':10s} {'En büyük |Δ|':>13s}  Bant değişimi  "
                 "En etkili senaryo")
    for t, pc in result["per_company"].items():
        lines.append(f"{t:8s} {_fmt(pc['base_total']):>6s} {pc['base_band'] or '—':10s} "
                     f"{_fmt(pc['max_abs_delta']):>13s}  {pc['band_changes']:>13d}  "
                     f"{pc['max_delta_scenario'] or '—'}")
    lines += ["", f"{'Senaryo ailesi':16s} {'Sayı':>5s} {'Etkisiz':>8s} {'En büyük |Δ|':>13s} "
              f"{'Ort. |Δ|':>9s} {'Bant değ.':>10s} {'Skorsuz':>8s} {'En düşük Spearman':>18s}"]
    names = {"agirlik": "ağırlık ±5", "esik": "eşik ±%20 aralık", "cikar": "bileşen çıkar",
             "esit": "eşit ağırlık"}
    for fam, f in result["families"].items():
        lines.append(f"{names[fam]:16s} {f['scenarios']:>5d} {f['no_effect_scenarios']:>8d} "
                     f"{_fmt(f['max_abs_delta']):>13s} {_fmt(f['mean_abs_delta'], 2):>9s} "
                     f"{f['band_changes']:>10d} {f['no_total']:>8d} "
                     f"{_fmt(f['min_spearman'], 3):>18s}")
    idle = [r["name"] for r in result["scenarios"] if r["no_effect"]]
    if idle:
        lines += ["", f"Hiçbir şirketi etkilemeyen senaryolar ({len(idle)}): " + ", ".join(idle)]
    lines += ["", *result["notes"]]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    safe_stdio()  # Windows'ta yönlendirilen çıktıda cp1254 çökmesi
    parser = argparse.ArgumentParser(description="Skor duyarlılık analizi (salt okuma).")
    parser.add_argument("tickers", nargs="*", help="Şirketler (varsayılan: analiz edilmiş tümü)")
    parser.add_argument("--json", dest="json_path", help="Sonucu JSON olarak bu dosyaya yaz")
    args = parser.parse_args(argv)

    from .db import init_db, make_engine, make_session_factory

    engine = make_engine()
    init_db(engine)
    with make_session_factory(engine)() as session:
        inputs = load_inputs(session, args.tickers)
    if len(inputs) < 2:
        print("En az iki analiz edilmiş şirket gerekir.", file=sys.stderr)
        return 2
    result = analyze(inputs)
    print(report(result))
    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8") as fh:
            json.dump(result, fh, ensure_ascii=False, indent=1)
        print(f"\nJSON: {args.json_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
