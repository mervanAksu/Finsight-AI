"""Paket B — yakınsak geçerlilik: FinSight finansal skoru ↔ Altman Z″, Piotroski F, ROA, net
kâr marjı (FR-11; ``docs/dogrulama-plani.md`` §3).

Kullanım:
    python -m finsight.bench_validity --universe-out docs/olcumler/dogrulama-evren.json \
        --records-out kayitlar.json --json docs/olcumler/dogrulama-b.json
    python -m finsight.bench_validity --records-in kayitlar.json --json sonuc.json  # SEC'siz
    python -m finsight.bench_validity --limit 3 --cache-dir <geçici>              # duman testi

Her firma-yılı için ölçütler aynı zaman noktası (PIT) verisiyle hesaplanır (``finsight.pit``):
gözlem noktası FY 10-K'sının başvuru tarihi; sonradan düzeltilen değerler sızmaz. FinSight
skoru metin bileşenleri HARİÇ (ağırlığın %85'i) üretim ``compute_score`` ile hesaplanır.

Metrikler: ölçütler arası Spearman sıra korelasyonu (şirket kümesi bootstrap %95 güven aralığı,
1000 tekrar, tohum 20261202) ve FinSight bandı × Z″ bölgesi çapraz tablosu. Ana evren ve iflas
ek örneği AYRI raporlanır. Sınırlılık: ölçütler ortak girdiler kullandığı için korelasyonun
bir kısmı mekaniktir; yüksek korelasyon "doğruluk" değil, "aynı yapıyı ölçüyor" kanıtıdır.

SEC erişimi yalnızca ``SecClient`` ile (NFR-01…03); veritabanı kullanılmaz. Skor ve ölçütler
yatırım tavsiyesi değildir.
"""

from __future__ import annotations

import argparse
import sys
from itertools import combinations

from . import DISCLAIMER
from .academic_scores import Z2_SAFE_THRESHOLD_NOTE, ZONE_ORDER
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
    BAND_ORDER,
    SEED,
    cluster_bootstrap,
    crosstab,
    spearman_stat,
)

MEASURES = (
    ("score", "FinSight finansal skoru (metin hariç)"),
    ("z2", "Altman Z″"),
    ("f_score", "Piotroski F8 (birincil; EQ_OFFER hariç, ölçeklenmiş)"),
    ("f9_raw", "Piotroski F9 ham (duyarlılık; 9 sinyal tam)"),
    ("roa", "ROA"),
    ("net_margin", "Net kâr marjı"),
)
LABELS = dict(MEASURES)
SCOPE_NOTE = ("FinSight finansal skoru: metin tonu ve risk değişimi bileşenleri hariç "
              "(ağırlığın %85'i; kalan ağırlıklar compute_score kuralıyla yeniden oranlandı).")
MECHANICAL_NOTE = ("Ölçütler ortak girdiler (net kâr, toplam varlık, yükümlülükler) kullandığı "
                   "için korelasyonun bir kısmı mekaniktir; yüksek korelasyon 'aynı yapıyı "
                   "ölçüyor' kanıtıdır, 'doğruluk' kanıtı değildir.")


def _complete(records: list[dict], a: str, b: str) -> int:
    return sum(1 for r in records if r.get(a) is not None and r.get(b) is not None)


def analyze_validity(records: list[dict], *, n_boot: int = 1000, seed: int = SEED) -> dict:
    """Bir örneklemin (ana veya iflas) Paket B metrikleri (saf)."""
    pairs = list(combinations([k for k, _ in MEASURES], 2))
    stats = {f"{a}~{b}": spearman_stat(a, b) for a, b in pairs}
    boot = cluster_bootstrap(records, stats, n_boot=n_boot, seed=seed)
    correlations = [{"x": a, "y": b, "x_label": LABELS[a], "y_label": LABELS[b],
                     "n": _complete(records, a, b), "rho": boot[f"{a}~{b}"]["estimate"],
                     "ci_low": boot[f"{a}~{b}"]["ci_low"],
                     "ci_high": boot[f"{a}~{b}"]["ci_high"],
                     "n_boot_valid": boot[f"{a}~{b}"]["n_valid"]} for a, b in pairs]
    available = {k: sum(1 for r in records if r.get(k) is not None) for k, _ in MEASURES}
    return {
        "firm_years": len(records),
        "companies": len({r["cik"] for r in records}),
        "available": available,
        "spearman": correlations,
        "band_by_z2_zone": crosstab(records, "band", "z2_zone", BAND_ORDER, ZONE_ORDER),
        "z2_missing_components": _missing_counts(records, "z2_missing"),
        "f_missing_signals": _missing_counts(records, "f_missing"),
        "f_signal_count": _signal_count_hist(records, "f_available"),
        "f8_signal_count": _signal_count_hist(records, "f_available8"),
    }


def _missing_counts(records: list[dict], key: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in records:
        for m in r.get(key) or []:
            out[m] = out.get(m, 0) + 1
    return dict(sorted(out.items(), key=lambda kv: (-kv[1], kv[0])))


def _signal_count_hist(records: list[dict], key: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in records:
        if r.get(key) is not None:
            k = str(r[key])
            out[k] = out.get(k, 0) + 1
    return dict(sorted(out.items()))


def analyze_dataset(dataset: dict, *, n_boot: int = 1000, seed: int = SEED) -> dict:
    main = dataset.get("main") or {}
    bankrupt = dataset.get("bankrupt")
    return {
        "package": "B",
        "title": "Yakınsak geçerlilik",
        "plan": "docs/dogrulama-plani.md",
        "weights_version": WEIGHTS_VERSION,
        "method_version": METHOD_VERSION,
        "scope_note": SCOPE_NOTE,
        "limitation": MECHANICAL_NOTE,
        "data_date": dataset.get("data_date"),
        "universe": dataset.get("universe"),
        "bootstrap": {"n_boot": n_boot, "seed": seed, "cluster": "cik"},
        "main": analyze_validity(main.get("records") or [], n_boot=n_boot, seed=seed),
        "main_errors": main.get("errors") or [],
        "bankrupt": (analyze_validity(bankrupt.get("records") or [], n_boot=n_boot, seed=seed)
                     if bankrupt else None),
        "bankrupt_errors": (bankrupt or {}).get("errors") or [],
        "bankrupt_cross_check": cross_check_table(bankrupt),
        "z2_threshold_note": Z2_SAFE_THRESHOLD_NOTE,
        "disclaimer": DISCLAIMER,
    }


# --------------------------------------------------------------------------- konsol


def _f(x, digits: int = 2) -> str:
    return "—" if x is None else f"{x:.{digits}f}".replace(".", ",")


def _print_sample(title: str, res: dict | None) -> None:
    print(f"\n== {title} ==")
    if not res:
        print("  (örnek yok)")
        return
    print(f"  Firma-yılı: {res['firm_years']}  Şirket: {res['companies']}")
    print("  Kullanılabilir: " + ", ".join(f"{LABELS[k]} {v}" for k, v in
                                           res["available"].items()))
    print("  Spearman ρ [%95 GA, şirket kümesi bootstrap]:")
    for c in res["spearman"]:
        print(f"    {c['x_label']} ↔ {c['y_label']}: {_f(c['rho'])} "
              f"[{_f(c['ci_low'])}; {_f(c['ci_high'])}] (n={c['n']}, geçerli bootstrap "
              f"{c['n_boot_valid']})")
    ct = res["band_by_z2_zone"]
    print(f"  Bant × Z″ bölgesi (n={ct['n']}):")
    print("    " + "".ljust(12) + "".join(c.ljust(10) for c in ct["cols"]))
    for r in ct["rows"]:
        print("    " + r.ljust(12) + "".join(str(ct["counts"][r][c]).ljust(10)
                                             for c in ct["cols"]))


def print_summary(result: dict) -> None:
    print("Paket B — yakınsak geçerlilik (ön kayıtlı plan: docs/dogrulama-plani.md)")
    print(f"Veri tarihi (--data-date): {result.get('data_date')}")
    print(result["scope_note"])
    u = result.get("universe") or {}
    if u:
        print(f"Evren: {u.get('year')} {u.get('form')}; aday {u.get('candidates_total')}, "
              f"incelenen {u.get('examined')}, seçilen {u.get('passed')}/{u.get('target')}; "
              f"süzgeç {u.get('filter_counts')}")
    _print_sample("Ana evren (U2016)", result["main"])
    if result["main_errors"]:
        print(f"  Hata alan şirket: {len(result['main_errors'])}")
    if result["bankrupt"] is not None:
        _print_sample("İflas ek örneği (ayrı raporlanır; sonuca göre seçilmiş)",
                      result["bankrupt"])
        print_cross_check(result.get("bankrupt_cross_check") or [])
    print("\n" + result["limitation"])
    print(result["z2_threshold_note"])
    print(result["disclaimer"])


def main(argv: list[str] | None = None) -> int:
    safe_stdio()
    parser = argparse.ArgumentParser(description="Paket B: skorun yakınsak geçerliliği.")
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
