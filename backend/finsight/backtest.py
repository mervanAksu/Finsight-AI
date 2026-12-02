"""Paket C — look-ahead bias'sız geriye dönük test (FR-11; ``docs/dogrulama-plani.md`` §4–5).

Kullanım:
    python -m finsight.backtest --universe-in docs/olcumler/dogrulama-evren.json \
        --bankrupt-list iflas.json --records-out kayitlar.json --json docs/olcumler/dogrulama-c.json
    python -m finsight.backtest --records-in kayitlar.json --json sonuc.json   # SEC'siz
    python -m finsight.backtest --limit 3 --cache-dir <geçici>                 # duman testi

Gözlem noktası ``t_FY`` = FY 10-K'sının başvuru tarihi; skor ve tabanlar o tarihteki PIT
görünümden (``filed ≤ t_FY``), sonuçlar yalnızca sonraki başvurulardan (``finsight.pit``,
``finsight.validation_data``):
  O1  FY+1 net kâr < 0 (FY+1 10-K'sında ilk raporlanan)   O1b  O1, yalnızca FY net kârı > 0
  O2  ROA(FY+1) − ROA(FY)                                  O3   24 ay içinde 8-K Item 1.03

Metrikler (plan §5): O1, O1b, O3 için AUC (yön düzeltilmiş: yüksek skor = olay az; 0,5 =
rastgele) ve şirket kümesi bootstrap %95 GA (1000 tekrar, tohum 20261202); artımlı geçerlilik
ΔAUC = AUC(FinSight) − AUC(ROA) ve AUC(FinSight) − AUC(Z″) (ortak örneklemde, eşleşmiş
bootstrap); O2 için Spearman ve bant ortalamaları; bant başına O1 oranı ve tekdüzelik. Olay
sayısı 10'dan azsa AUC raporlanmaz ("olay sayısı yetersiz"). Sonuçlar keşifseldir; p değeri
yerine güven aralığı verilir. Ana evren ve iflas ek örneği ayrı raporlanır.

Bu çalışma yalnızca ölçer; skorun ağırlıkları ve eşikleri sonuçlara göre ayarlanmaz.
Skor yatırım tavsiyesi değildir.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter

from . import DISCLAIMER
from .console import safe_stdio
from .scoring import METHOD_VERSION, WEIGHTS_VERSION
from .validation_data import (
    EXIT_INCOMPLETE,
    UniverseIncompleteError,
    add_common_args,
    cross_check_table,
    gather,
    print_cross_check,
    report_errors,
    write_json,
)
from .validation_stats import (
    MIN_EVENTS,
    REASON_FEW_EVENTS,
    SEED,
    auc_diff_stat,
    auc_stat,
    band_means,
    band_rates,
    ci_contains_zero,
    cluster_bootstrap,
    count_events,
    event_companies,
    spearman_stat,
)

MEASURES = (
    ("score", "FinSight finansal skoru (metin hariç)"),
    ("roa", "ROA"),
    ("z2", "Altman Z″"),
    ("f_score", "Piotroski F8 (birincil; EQ_OFFER hariç, ölçeklenmiş)"),
    ("f9_raw", "Piotroski F9 ham (duyarlılık; 9 sinyal tam)"),
    ("net_margin", "Net kâr marjı"),
)
LABELS = dict(MEASURES)
OUTCOMES = (
    ("o1", "O1 — sonraki yıl net zarar"),
    ("o1b", "O1b — kârdan zarara geçiş"),
    ("o3", "O3 — 24 ay içinde iflas (8-K Item 1.03)"),
)
COMPARISONS = (("score", "roa"), ("score", "z2"))
SCOPE_NOTE = ("FinSight finansal skoru: metin tonu ve risk değişimi bileşenleri hariç "
              "(ağırlığın %85'i; kalan ağırlıklar compute_score kuralıyla yeniden oranlandı).")
AUC_NOTE = ("AUC yön düzeltilmiştir: P(olaysız firma-yılının skoru > olaylı firma-yılının "
            "skoru) + 0,5·P(eşit). 0,5 rastgele, 1 tam ayırım.")


def _diff_text(base: str, entry: dict) -> str:
    zero = ci_contains_zero(entry)
    if zero is None:
        return "güven aralığı hesaplanamadı"
    if zero:
        return f"FinSight skoru tek başına {base}'dan daha iyi ayırt etmiyor (aralık 0'ı içeriyor)"
    if entry["ci_low"] > 0:
        return f"FinSight skoru {base}'dan daha iyi ayırt ediyor (keşifsel; aralık 0'ın üstünde)"
    return f"FinSight skoru {base}'dan daha kötü ayırt ediyor (keşifsel; aralık 0'ın altında)"


_BASE_NAMES = {"roa": "ROA", "z2": "Z″"}


def _enough_events(records: list[dict], okey: str, require: tuple, n: int, ev: int) -> bool:
    """Plan §5: en az MIN_EVENTS olaylı firma-yılı; O3'te ayrıca en az MIN_EVENTS olaylı
    ŞİRKET (plan "Sapmalar", 2. inceleme)."""
    if ev < MIN_EVENTS or n - ev <= 0:
        return False
    return okey != "o3" or event_companies(records, okey, require=require)[1] >= MIN_EVENTS


def analyze_backtest(records: list[dict], *, n_boot: int = 1000, seed: int = SEED) -> dict:
    """Bir örneklemin (ana veya iflas) Paket C metrikleri (saf)."""
    stats: dict = {}
    plan: dict = {}
    for okey, _ in OUTCOMES:
        for mkey, _ in MEASURES:
            n, ev = count_events(records, okey, require=(mkey,))
            plan[(okey, mkey)] = (n, ev)
            if _enough_events(records, okey, (mkey,), n, ev):
                stats[f"auc:{okey}:{mkey}"] = auc_stat(mkey, okey)
        for a, b in COMPARISONS:
            n, ev = count_events(records, okey, require=(a, b))
            plan[(okey, f"{a}-{b}")] = (n, ev)
            if _enough_events(records, okey, (a, b), n, ev):
                stats[f"diff:{okey}:{a}-{b}"] = auc_diff_stat(a, b, okey)
    for mkey in ("score", "roa", "z2"):
        stats[f"rho:o2:{mkey}"] = spearman_stat(mkey, "o2")
    boot = cluster_bootstrap(records, stats, n_boot=n_boot, seed=seed)

    outcomes = []
    for okey, olabel in OUTCOMES:
        n_all, ev_all = count_events(records, okey)
        c_all, cev_all = event_companies(records, okey)
        rows = []
        for mkey, mlabel in MEASURES:
            n, ev = plan[(okey, mkey)]
            b = boot.get(f"auc:{okey}:{mkey}")
            _, cev = event_companies(records, okey, require=(mkey,))
            rows.append({"measure": mkey, "label": mlabel, "n": n, "events": ev,
                         "event_companies": cev,
                         "n_boot_valid": b["n_valid"] if b else None,
                         "auc": b["estimate"] if b else None,
                         "ci_low": b["ci_low"] if b else None,
                         "ci_high": b["ci_high"] if b else None,
                         "status": "ok" if b else REASON_FEW_EVENTS})
        diffs = []
        for a, bkey in COMPARISONS:
            n, ev = plan[(okey, f"{a}-{bkey}")]
            d = boot.get(f"diff:{okey}:{a}-{bkey}")
            _, cev = event_companies(records, okey, require=(a, bkey))
            diffs.append({"a": a, "b": bkey, "n": n, "events": ev, "event_companies": cev,
                          "n_boot_valid": d["n_valid"] if d else None,
                          "delta_auc": d["estimate"] if d else None,
                          "ci_low": d["ci_low"] if d else None,
                          "ci_high": d["ci_high"] if d else None,
                          "status": "ok" if d else REASON_FEW_EVENTS,
                          "interpretation": (_diff_text(_BASE_NAMES[bkey], d) if d
                                             else REASON_FEW_EVENTS)})
        outcomes.append({"key": okey, "label": olabel, "n": n_all, "events": ev_all,
                         "companies": c_all, "event_companies": cev_all,
                         "auc": rows, "delta_auc": diffs})

    o2 = [{"measure": m, "label": LABELS[m], "rho": boot[f"rho:o2:{m}"]["estimate"],
           "ci_low": boot[f"rho:o2:{m}"]["ci_low"], "ci_high": boot[f"rho:o2:{m}"]["ci_high"],
           "n_boot_valid": boot[f"rho:o2:{m}"]["n_valid"],
           "n": sum(1 for r in records if r.get(m) is not None and r.get("o2") is not None)}
          for m in ("score", "roa", "z2")]
    return {
        "firm_years": len(records),
        "companies": len({r["cik"] for r in records}),
        "with_score": sum(1 for r in records if r.get("score") is not None),
        "censoring": {
            "o1": _censor(records, "o1", "o1_censor"),
            "o2": _censor(records, "o2", "o2_censor"),
            "o3": _censor(records, "o3", "o3_censor"),
            "o1b_not_applicable_prior_loss_or_missing": sum(
                1 for r in records if r.get("o1") is not None and r.get("o1b") is None),
        },
        "outcomes": outcomes,
        "o2_spearman": o2,
        "o2_band_means": band_means(records, value_key="o2"),
        "o1_band_rates": band_rates(records, outcome_key="o1"),
    }


def _censor(records: list[dict], key: str, reason_key: str) -> dict:
    missing = [r for r in records if r.get(key) is None]
    n = len(records)
    return {"n": n, "censored": len(missing), "rate": len(missing) / n if n else None,
            "reasons": dict(Counter(r.get(reason_key) or "bilinmiyor" for r in missing))}


def _exclusions(part: dict | None) -> dict:
    infos = (part or {}).get("companies") or []
    return {"excluded_post_event": sum(i.get("excluded_post_event", 0) for i in infos),
            "excluded_after_data": sum(i.get("excluded_after_data", 0) for i in infos),
            "companies_with_bankruptcy_event": sum(1 for i in infos
                                                   if i.get("bankruptcy_events")),
            "companies_without_event": [i["cik"] for i in infos
                                        if not i.get("bankruptcy_events")],
            "excluded_financial": [i["cik"] for i in infos if i.get("excluded")],
            "errors": len((part or {}).get("errors") or [])}


def analyze_dataset(dataset: dict, *, n_boot: int = 1000, seed: int = SEED) -> dict:
    main = dataset.get("main") or {}
    bankrupt = dataset.get("bankrupt")
    out = {
        "package": "C",
        "title": "Geriye dönük test (look-ahead bias'sız)",
        "plan": "docs/dogrulama-plani.md",
        "weights_version": WEIGHTS_VERSION,
        "method_version": METHOD_VERSION,
        "scope_note": SCOPE_NOTE,
        "auc_note": AUC_NOTE,
        "data_date": dataset.get("data_date"),
        "universe": dataset.get("universe"),
        "bootstrap": {"n_boot": n_boot, "seed": seed, "cluster": "cik"},
        "main": analyze_backtest(main.get("records") or [], n_boot=n_boot, seed=seed),
        "main_exclusions": _exclusions(main),
        "main_errors": main.get("errors") or [],
        "bankrupt": None,
        "disclaimer": DISCLAIMER,
    }
    if bankrupt:
        out["bankrupt"] = analyze_backtest(bankrupt.get("records") or [], n_boot=n_boot,
                                           seed=seed)
        out["bankrupt_exclusions"] = _exclusions(bankrupt)
        out["bankrupt_errors"] = bankrupt.get("errors") or []
        out["bankrupt_cross_check"] = cross_check_table(bankrupt)
    return out


# --------------------------------------------------------------------------- konsol


def _f(x, digits: int = 3) -> str:
    return "—" if x is None else f"{x:.{digits}f}".replace(".", ",")


def _print_sample(title: str, res: dict | None, excl: dict | None) -> None:
    print(f"\n== {title} ==")
    if not res:
        print("  (örnek yok)")
        return
    print(f"  Firma-yılı: {res['firm_years']}  Şirket: {res['companies']}  "
          f"Skoru olan: {res['with_score']}")
    c = res["censoring"]
    for k in ("o1", "o2", "o3"):
        print(f"  Sansür/eksik {k.upper()}: {c[k]['censored']}/{c[k]['n']} "
              f"({_f(c[k]['rate'] and c[k]['rate'] * 100, 1)}%) {c[k]['reasons']}")
    if excl:
        print(f"  İflas sonrası dışlanan firma-yılı: {excl['excluded_post_event']}; "
              f"iflas olayı olan şirket: {excl['companies_with_bankruptcy_event']}")
    for o in res["outcomes"]:
        print(f"  {o['label']} — n={o['n']} firma-yılı / {o['companies']} şirket; olay "
              f"{o['events']} firma-yılı / {o['event_companies']} şirket")
        for r in o["auc"]:
            if r["status"] == "ok":
                print(f"    AUC {r['label']}: {_f(r['auc'])} [{_f(r['ci_low'])}; "
                      f"{_f(r['ci_high'])}] (n={r['n']}, olay={r['events']} firma-yılı/"
                      f"{r['event_companies']} şirket, geçerli bootstrap {r['n_boot_valid']})")
            else:
                print(f"    AUC {r['label']}: {r['status']} (olay={r['events']})")
        for d in o["delta_auc"]:
            if d["status"] == "ok":
                print(f"    ΔAUC FinSight − {_BASE_NAMES[d['b']]}: {_f(d['delta_auc'])} "
                      f"[{_f(d['ci_low'])}; {_f(d['ci_high'])}] (geçerli bootstrap "
                      f"{d['n_boot_valid']}) → {d['interpretation']}")
            else:
                print(f"    ΔAUC FinSight − {_BASE_NAMES[d['b']]}: {d['status']}")
    print("  O2 (ROA değişimi) Spearman:")
    for r in res["o2_spearman"]:
        print(f"    {r['label']}: {_f(r['rho'])} [{_f(r['ci_low'])}; {_f(r['ci_high'])}] "
              f"(n={r['n']}, geçerli bootstrap {r['n_boot_valid']})")
    print("  Bant başına O2 ortalaması: " + "; ".join(
        f"{b['band']} {_f(b['mean'], 4)} (n={b['n']})" for b in res["o2_band_means"]))
    br = res["o1_band_rates"]
    print("  Bant başına O1 oranı: " + "; ".join(
        f"{b['band']} {_f(b['rate'])} ({b['events']}/{b['n']})" for b in br["bands"]))
    mono = br["monotonic_decreasing"]
    print("  Tekdüzelik (Zayıf → Güçlü azalıyor mu): "
          + ("belirlenemedi" if mono is None else ("evet" if mono else "hayır")))


def print_summary(result: dict) -> None:
    print("Paket C — geriye dönük test (ön kayıtlı plan: docs/dogrulama-plani.md)")
    print(f"Veri tarihi (--data-date): {result.get('data_date')}")
    print(result["scope_note"])
    print(result["auc_note"])
    u = result.get("universe") or {}
    if u:
        print(f"Evren: {u.get('year')} {u.get('form')}; aday {u.get('candidates_total')}, "
              f"incelenen {u.get('examined')}, seçilen {u.get('passed')}/{u.get('target')}")
    _print_sample("Ana evren (U2016)", result["main"], result.get("main_exclusions"))
    if result.get("bankrupt") is not None:
        _print_sample("İflas ek örneği (case-control; ayrı raporlanır)", result["bankrupt"],
                      result.get("bankrupt_exclusions"))
        print_cross_check(result.get("bankrupt_cross_check") or [])
    print("\nSonuçlar keşifseldir; p değeri yerine güven aralığı verilmiştir.")
    print(result["disclaimer"])


def main(argv: list[str] | None = None) -> int:
    safe_stdio()
    parser = argparse.ArgumentParser(description="Paket C: look-ahead bias'sız geriye dönük test.")
    add_common_args(parser)
    args = parser.parse_args(argv)
    try:
        dataset = gather(args)
    except UniverseIncompleteError as exc:
        print(f"Evren oluşturma tamamlanmadı: {exc}", file=sys.stderr)
        for f in exc.failed:
            print(f"  {f['cik']}: {f['error']}", file=sys.stderr)
        return EXIT_INCOMPLETE
    except Exception as exc:  # noqa: BLE001 - yapılandırma / evren hatası
        print(f"Veri toplanamadı: {exc}", file=sys.stderr)
        return 2
    exit_code = report_errors(dataset)
    result = analyze_dataset(dataset, n_boot=args.n_boot, seed=args.seed)
    result["sec_requests"] = dataset.get("sec_requests")
    if exit_code:
        result["incomplete"] = True  # veri eksik: ölçüm olarak kullanılmamalı
    print_summary(result)
    if args.json:
        write_json(args.json, result)
        print(f"JSON yazıldı: {args.json}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
