"""Sermaye yapısı bağlam katmanı: Q20 / Q10 eşiğinin evrenden hesaplanması (FR-11, NFR-06).

Ön kayıt: ``docs/dogrulama-plani-baglam.md`` §5. Bu modül YALNIZCA evren istatistiği üretir:
E2 ana örneği (``docs/olcumler/dogrulama-kayitlar.json`` → ``main``) firma-yıllarında
özkaynak / toplam varlık dağılımının 10. ve 20. yüzdeliği. Hiçbir şirket için uyarı koşulu
veya sonucu hesaplanmaz, şirket adı ya da şirkete özel değer yazdırılmaz.

Kurallar (ön kayıt §5):
- SIC 6000–6999 (finansal sektör, ön kayıt K0) hariç. SIC eksikse firma-yılı dışlanır.
  Not: projedeki ``scoring.FINANCIAL_SIC_RANGE`` 6000–6799'dur; burada ön kayıttaki daha
  geniş aralık (``CONTEXT_FINANCIAL_SIC_RANGE``) uygulanır.
- Değerler PIT: kaydın ``t_fy`` tarihindeki görünüm (``pit.filter_companyfacts``: yalnızca
  ``filed ≤ t_fy``), üretimdeki ``xbrl.extract_all`` seçim kuralları (``stockholders_equity``
  ve ``total_assets`` etiketleri ``xbrl.METRICS``'teki gibi; yalnızca 10-K/10-K/A), kaydın
  ``period_end`` dönemi (±7 gün, ``pit.item_at``).
- Yalnızca özkaynak > 0 ve varlık > 0 ve ikisi de varsa sayılır; diğerleri nedeniyle sayılır.
- Yüzdelik: doğrusal enterpolasyon (numpy ``percentile`` varsayılanı, "linear"), 3 basamak.

Saf kısım (``percentile``, ``sic_exclusion``, ``equity_to_assets``, ``pit_equity_assets``,
``compute_threshold``) ağsızdır. CLI ince kabuktur: companyfacts yalnızca ``SecClient``
üzerinden ve disk önbelleğiyle (``config.get_cache_dir()``) alınır (NFR-01…03).

Kullanım (``backend/`` içinden):
    python -m finsight.context_threshold --out ../docs/olcumler/baglam-esik.json
"""

from __future__ import annotations

import argparse
import math
import os
import subprocess
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from datetime import date, datetime, timezone

from .pit import filter_companyfacts, item_at
from .xbrl import METRICS, extract_all

PREREGISTRATION = "docs/dogrulama-plani-baglam.md §5 (commit f1946eb)"
CONTEXT_FINANCIAL_SIC_RANGE = (6000, 6999)  # ön kayıt K0
QUANTILES = (0.10, 0.20)
DIGITS = 3
EXTRACT_YEARS = 4  # pit.financial_score_at ile aynı

DEFAULT_RECORDS = os.path.join("..", "docs", "olcumler", "dogrulama-kayitlar.json")
DEFAULT_UNIVERSE = os.path.join("..", "docs", "olcumler", "dogrulama-evren.json")
SAMPLE_MAIN = "main"

# Dışlama nedenleri (JSON anahtarları sabit; açıklamalar Türkçe)
EXCL_SIC_MISSING = "sic_missing"
EXCL_SIC_FINANCIAL = "sic_financial_6000_6999"
EXCL_BOTH_MISSING = "equity_and_assets_missing"
EXCL_EQUITY_MISSING = "equity_missing"
EXCL_ASSETS_MISSING = "assets_missing"
EXCL_EQUITY_NONPOSITIVE = "equity_nonpositive"
EXCL_ASSETS_NONPOSITIVE = "assets_nonpositive"
EXCL_NOT_FINITE = "value_not_finite"
EXCL_BAD_RECORD = "record_unreadable"
EXCL_DUPLICATE = "duplicate_firm_year"
EXCL_FACTS_UNAVAILABLE = "companyfacts_unavailable"

EXCLUSION_TEXT = {
    EXCL_SIC_MISSING: "SIC kodu yok",
    EXCL_SIC_FINANCIAL: "finansal sektör (SIC 6000–6999)",
    EXCL_BOTH_MISSING: "PIT görünümde özkaynak ve toplam varlık yok",
    EXCL_EQUITY_MISSING: "PIT görünümde özkaynak yok",
    EXCL_ASSETS_MISSING: "PIT görünümde toplam varlık yok",
    EXCL_EQUITY_NONPOSITIVE: "özkaynak ≤ 0 (K1 alt sınırı dışı)",
    EXCL_ASSETS_NONPOSITIVE: "toplam varlık ≤ 0",
    EXCL_NOT_FINITE: "değer sayı değil (NaN/sonsuz)",
    EXCL_BAD_RECORD: "kayıtta cik / period_end / t_fy okunamadı",
    EXCL_DUPLICATE: "aynı (cik, period_end) için mükerrer kayıt",
    EXCL_FACTS_UNAVAILABLE: "companyfacts alınamadı",
}


# --------------------------------------------------------------------------- saf yardımcılar


def percentile(values: Iterable[float], q: float) -> float | None:
    """Doğrusal enterpolasyonlu yüzdelik (numpy ``percentile(..., method="linear")`` ile aynı).

    q ∈ [0, 1]. h = (n − 1)·q; sonuç x[⌊h⌋] + (h − ⌊h⌋)·(x[⌊h⌋+1] − x[⌊h⌋]). Boş girdi → None.
    """
    if not 0.0 <= q <= 1.0:
        raise ValueError("q 0 ile 1 arasında olmalı")
    xs = sorted(float(v) for v in values)
    if not xs:
        return None
    h = (len(xs) - 1) * q
    lo = math.floor(h)
    hi = min(lo + 1, len(xs) - 1)
    return xs[lo] + (h - lo) * (xs[hi] - xs[lo])


def sic_exclusion(sic) -> str | None:
    """SIC → dışlama nedeni (None: evrende kalır). Eksik/okunamayan SIC dışlanır."""
    try:
        code = int(str(sic).strip())
    except (TypeError, ValueError):
        return EXCL_SIC_MISSING
    if code <= 0:
        return EXCL_SIC_MISSING
    lo, hi = CONTEXT_FINANCIAL_SIC_RANGE
    return EXCL_SIC_FINANCIAL if lo <= code <= hi else None


def equity_to_assets(equity: float | None, assets: float | None) -> tuple[float | None,
                                                                          str | None]:
    """(oran, dışlama nedeni). Yalnızca ikisi de var, sonlu, özkaynak > 0 ve varlık > 0."""
    if equity is None and assets is None:
        return None, EXCL_BOTH_MISSING
    if equity is None:
        return None, EXCL_EQUITY_MISSING
    if assets is None:
        return None, EXCL_ASSETS_MISSING
    if not (math.isfinite(equity) and math.isfinite(assets)):
        return None, EXCL_NOT_FINITE
    if assets <= 0:
        return None, EXCL_ASSETS_NONPOSITIVE
    if equity <= 0:
        return None, EXCL_EQUITY_NONPOSITIVE
    return equity / assets, None


def _val(item: dict | None) -> float | None:
    if item is None:
        return None
    try:
        return float(item["value"])
    except (KeyError, TypeError, ValueError):
        return None


def pit_equity_assets(cf: dict, t_fy: date, period_end: date) -> dict:
    """``t_fy`` PIT görünümünde ``period_end`` dönemine ait özkaynak ve toplam varlık.

    Üretim zinciri: ``filter_companyfacts`` (filed ≤ t_fy) → ``extract_all(years=4)`` →
    ``item_at`` (±7 gün). Dönüş: {"equity", "assets", "equity_tag", "assets_tag"}.
    """
    view = filter_companyfacts(cf, t_fy)
    facts = extract_all(view, years=EXTRACT_YEARS)
    eq = item_at(facts, "stockholders_equity", period_end)
    ta = item_at(facts, "total_assets", period_end)
    return {"equity": _val(eq), "assets": _val(ta),
            "equity_tag": eq.get("tag") if eq else None,
            "assets_tag": ta.get("tag") if ta else None}


def _parse_record(rec: dict) -> tuple[str, date, date] | None:
    try:
        cik = str(rec["cik"]).strip()
        pe = date.fromisoformat(rec["period_end"])
        t = date.fromisoformat(rec["t_fy"])
    except (KeyError, TypeError, ValueError):
        return None
    return (cik, pe, t) if cik else None


def compute_threshold(records: list[dict], sic_by_cik: dict[str, object],
                      load_cf: Callable[[str], dict | None]) -> dict:
    """Evren istatistiği (saf; companyfacts ``load_cf`` ile verilir, şirket başına bir kez).

    Dışlama sırası: kayıt okunamıyor → mükerrer → SIC → companyfacts yok → özkaynak/varlık.
    Dönüş yalnızca toplu istatistiktir; şirket kimliği veya şirkete özel değer içermez.
    """
    excluded: Counter = Counter()
    ratios: list[float] = []
    used_firms: set[str] = set()
    tags: Counter = Counter()
    seen: set[tuple[str, date]] = set()
    cf_cache: dict[str, dict | None] = {}
    for rec in records:
        parsed = _parse_record(rec)
        if parsed is None:
            excluded[EXCL_BAD_RECORD] += 1
            continue
        cik, pe, t = parsed
        if (cik, pe) in seen:
            excluded[EXCL_DUPLICATE] += 1
            continue
        seen.add((cik, pe))
        reason = sic_exclusion(sic_by_cik.get(cik))
        if reason:
            excluded[reason] += 1
            continue
        if cik not in cf_cache:
            cf_cache[cik] = load_cf(cik)
        cf = cf_cache[cik]
        if cf is None:
            excluded[EXCL_FACTS_UNAVAILABLE] += 1
            continue
        got = pit_equity_assets(cf, t, pe)
        ratio, reason = equity_to_assets(got["equity"], got["assets"])
        if reason:
            excluded[reason] += 1
            continue
        ratios.append(ratio)
        used_firms.add(cik)
        tags[f"equity:{got['equity_tag']}"] += 1
        tags[f"assets:{got['assets_tag']}"] += 1

    def rnd(x: float | None) -> float | None:
        return None if x is None else round(x, DIGITS)

    q = {f"q{int(round(p * 100))}": rnd(percentile(ratios, p)) for p in QUANTILES}
    return {
        "records_total": len(records),
        "firm_years_used": len(ratios),
        "firms_used": len(used_firms),
        "firms_in_records": len({str(r.get("cik")) for r in records if r.get("cik")}),
        "excluded": {k: excluded[k] for k in sorted(excluded)},
        "excluded_total": sum(excluded.values()),
        "exclusion_text": {k: EXCLUSION_TEXT[k] for k in sorted(excluded)},
        **q,
        "info": {"min": rnd(min(ratios)) if ratios else None,
                 "median": rnd(percentile(ratios, 0.5)),
                 "max": rnd(max(ratios)) if ratios else None},
        "tags_used": dict(sorted(tags.items())),
    }


def sic_lookup(records_data: dict, universe: dict | None) -> tuple[dict[str, object], str]:
    """CIK → SIC: önce kayıt dosyasındaki ``main.companies[].sic``, yoksa evren dosyası."""
    out: dict[str, object] = {}
    sources = []
    for c in (records_data.get(SAMPLE_MAIN) or {}).get("companies") or []:
        if c.get("cik") and c.get("sic"):
            out[str(c["cik"])] = c["sic"]
    if out:
        sources.append("dogrulama-kayitlar.json main.companies[].sic")
    if universe:
        added = 0
        for c in universe.get("companies") or []:
            if c.get("cik") and c.get("sic") and str(c["cik"]) not in out:
                out[str(c["cik"])] = c["sic"]
                added += 1
        if added:
            sources.append("dogrulama-evren.json companies[].sic")
    return out, " + ".join(sources) or "yok"


# --------------------------------------------------------------------------- CLI (ince kabuk)


def _git_head(repo_dir: str) -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=repo_dir,
                             capture_output=True, text=True, timeout=10, check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None


def _git_dirty(repo_dir: str, path: str) -> bool | None:
    try:
        out = subprocess.run(["git", "status", "--porcelain", "--", path], cwd=repo_dir,
                             capture_output=True, text=True, timeout=10, check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return bool(out.stdout.strip())


def main(argv: list[str] | None = None) -> int:
    from .console import safe_stdio
    from .validation_data import DEFAULT_JSON_TTL, _read_json, make_client, write_json

    safe_stdio()
    parser = argparse.ArgumentParser(
        description="Bağlam katmanı Q10/Q20 eşiği (ön kayıt §5; yalnızca evren istatistiği).")
    parser.add_argument("--records", default=DEFAULT_RECORDS,
                        help="E2 firma-yılı JSON'u (dogrulama-kayitlar.json)")
    parser.add_argument("--universe", default=DEFAULT_UNIVERSE,
                        help="E2 evren JSON'u (SIC yedeği)")
    parser.add_argument("--out", required=True, help="Çıktı JSON (baglam-esik.json)")
    parser.add_argument("--cache-dir", help="SEC disk önbelleği (varsayılan config)")
    parser.add_argument("--json-ttl", type=int, default=DEFAULT_JSON_TTL,
                        help="companyfacts önbellek süresi, sn")
    args = parser.parse_args(argv)

    data = _read_json(args.records)
    records = list((data.get(SAMPLE_MAIN) or {}).get("records") or [])
    universe = _read_json(args.universe) if os.path.exists(args.universe) else None
    sic_by_cik, sic_source = sic_lookup(data, universe)

    client = make_client(args.cache_dir, args.json_ttl)
    errors: list[str] = []

    def load_cf(cik: str) -> dict | None:
        try:
            return client.companyfacts(cik)
        except Exception as exc:  # noqa: BLE001 - tek şirket tüm hesabı düşürmez; sayılır
            errors.append(type(exc).__name__)
            return None

    stats = compute_threshold(records, sic_by_cik, load_cf)
    repo = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    result = {
        "description": "Özkaynak / toplam varlık dağılımının yüzdelikleri (bağlam katmanı K1 "
                       "eşiği). Yalnızca evren istatistiği; şirket sonucu içermez.",
        "preregistration": PREREGISTRATION,
        "universe": {
            "source": "docs/olcumler/dogrulama-kayitlar.json → main.records (E2 ana örneği)",
            "e2_data_date": data.get("data_date"),
            "sic_exclusion": f"SIC {CONTEXT_FINANCIAL_SIC_RANGE[0]}–"
                             f"{CONTEXT_FINANCIAL_SIC_RANGE[1]} hariç (ön kayıt K0)",
            "sic_source": sic_source + " (E2 toplanırken SEC submissions'tan alınan GÜNCEL "
                                       "SIC; EDGAR geçmiş SIC tutmaz)",
            "value_rule": "PIT: kaydın t_fy tarihine kadar (filed ≤ t_fy) verilmiş 10-K/10-K/A "
                          "olguları; kaydın period_end dönemi (±7 gün); xbrl.extract_all "
                          "seçim kuralları (stockholders_equity, total_assets; xbrl.METRICS)",
            "equity_tags": METRICS["stockholders_equity"][0],
            "assets_tags": METRICS["total_assets"][0],
            "inclusion": "özkaynak > 0 ve toplam varlık > 0 ve ikisi de var",
        },
        "method": "doğrusal enterpolasyonlu yüzdelik (numpy percentile varsayılanı), "
                  f"{DIGITS} basamağa yuvarlama",
        **stats,
        "companyfacts_errors": len(errors),
        "sec_requests": client.request_count,
        "computed_at": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "code": {"git_head": _git_head(repo),
                 "module": "backend/finsight/context_threshold.py",
                 "module_uncommitted_at_run": _git_dirty(
                     repo, "backend/finsight/context_threshold.py")},
    }
    write_json(args.out, result)
    print(f"Firma-yılı: {stats['firm_years_used']} / {stats['records_total']} "
          f"(firma {stats['firms_used']}); dışlanan {stats['excluded_total']}")
    print(f"Q10 = {stats['q10']}, Q20 = {stats['q20']}; SEC isteği: {client.request_count}")
    print(f"JSON yazıldı: {args.out}")
    return 3 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
