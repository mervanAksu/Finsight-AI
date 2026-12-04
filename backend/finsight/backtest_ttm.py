"""E3 — TTM dayanaklı skorun doğrulanması (FR-11, NFR-06; ön kayıt ``docs/dogrulama-plani-e3.md``).

Kullanım (``backend`` içinde):
    python -m finsight.backtest_ttm --data-date 2026-12-02 \
        --universe-in ../docs/olcumler/dogrulama-evren.json \
        --json ../docs/olcumler/dogrulama-e3.json \
        --records-out ../docs/olcumler/dogrulama-e3-kayitlar.json
    python -m finsight.backtest_ttm --records-in kayitlar.json --json sonuc.json   # SEC'siz
    python -m finsight.backtest_ttm --limit 3 ...                                  # deneme

Gözlem noktası (firma-çeyrek) ``t_Q``: mali yılı FY2016–FY2023 olan, bir 10-K'dan sonra
verilen her ORİJİNAL 10-Q'nun başvuru tarihi (temel kalemlerin ``filed`` alanı; ``pit``
kuralı). 10-Q/A yeni nokta yaratmaz. Her noktada aynı PIT görünümden (``filed ≤ t_Q``):
  S_ttm    üretim yolu: extract_all + extract_ttm → build_dynamic → compute_ratios(dynamic)
           → compute_score(dynamic) (v3, metin yok). ``basis != "ttm"`` veya TTM dönem sonu
           (E_Q) bu 10-Q'nun dönemi değilse nokta birincil analizden çıkar (M4 kapsam).
  S_ann    yalnızca son 10-K'ya dayanan yıllık skor (``pit.financial_score_at``; §8 hesabı).
  ROA_ttm  S_ttm ile aynı dinamik serideki ROA.
Sonuçlar yalnızca sonraki başvurulardan:
  Q1   bir yıl sonraki aynı çeyrek 10-Q'nun kendi PIT görünümünde TTM net kâr < 0 (ilk
       raporlanan); o 10-Q yoksa sansürlü.   Q1b  Q1, yalnızca t_Q'daki TTM net kâr > 0.
  Q3   (t_Q, t_Q + 24 ay] içinde 8-K Item 1.03 (§8 O3 kuralı ve sansürü aynen).
Metrikler: M1 uyum (Spearman, bant uyumu, mutlak fark), M2 AUC (şirket kümesi bootstrap,
1000 tekrar, tohum 20261204, §8 yön düzeltmesi), M3 eşleşmiş ΔAUC, M4 kapsam. Birincil karar
sonuç JSON'unda ``decision`` alanındadır; kural metni ``decision.rule``'dadır.

Bu çalışma yalnızca ölçer; skorun ağırlıkları, eşikleri ve TTM kuralları sonuçlara göre
değiştirilmez. Skor yatırım tavsiyesi değildir.
"""

from __future__ import annotations

import argparse
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterable
from datetime import date

from . import DISCLAIMER
from .console import safe_stdio
from .edgar import pad_cik
from .pit import (
    BASE_METRICS,
    SAME_FY_DAYS,
    _filed,
    _ratio_values,
    filter_companyfacts,
    financial_score_at,
    fiscal_year_name,
    observation_points,
)
from .ratios import compute_ratios
from .scoring import METHOD_VERSION, WEIGHTS_VERSION, compute_score
from .validation_data import (
    EVENTS_SINCE,
    EXIT_INCOMPLETE,
    UNIVERSE_RETRIES,
    UNIVERSE_RETRY_WAIT,
    _add_years,
    _is_transient,
    _progress,
    _read_json,
    bankruptcy_events,
    last_filing_date,
    make_client,
    o3_outcome,
    prior_bankruptcies,
    sic_code,
    submission_pages,
    write_json,
)
from .validation_stats import (
    BAND_ORDER,
    MIN_EVENTS,
    REASON_FEW_EVENTS,
    _finite,
    auc_diff_stat,
    auc_stat,
    cluster_bootstrap,
    count_events,
    event_companies,
    percentile,
    spearman_stat,
)
from .xbrl import (
    BASIS_TTM,
    METRICS,
    NOTE_NO_FLOW_TTM,
    QUARTERLY_FORMS,
    REASON_TTM_NO_ANNUAL,
    REASON_TTM_NO_ANNUAL_DATA,
    REASON_TTM_NO_BALANCE,
    REASON_TTM_NO_YTD_CUR,
    REASON_TTM_NO_YTD_PRIOR,
    REASON_TTM_NO_QUARTER,
    REASON_TTM_PARTS_MISSING,
    TTM_MAX_GAP_DAYS,
    TTM_MIN_GAP_DAYS,
    _near,
    build_dynamic,
    extract_all,
    extract_ttm,
)

PLAN = "docs/dogrulama-plani-e3.md"
SEED = 20261204
N_BOOT = 1000
FIRST_OBS_FY = 2016
LAST_OBS_FY = 2023
# Üretimdeki yıllık seri uzunluğu: pipeline.collect(years=3) → extract_all(years=0)[-4:]
PRODUCTION_FACT_YEARS = 4
RATIO_PERIODS = 3  # api.RATIO_PERIODS ile aynı (compute_ratios varsayılanı)
# "Bir yıl sonraki aynı çeyrek": dönem sonu 330–400 gün sonra (ratios.is_prior_fiscal_year
# ile aynı pencere; 52–53 haftalık yıllar dahil). Çeyrek aralığı ~91 gün olduğundan pencereye
# en fazla bir çeyrek düşer; yine de çeyrek sırası eşleşmesi ayrıca denetlenir.
NEXT_MIN_DAYS = 330
NEXT_MAX_DAYS = 400
# Çeyrek sırası: E_Q − E_A (gün) < 137 → 1., < 228 → 2., aksi 3. çeyrek (1,5 ve 2,5 çeyrek).
Q2_FROM_DAYS = 137
Q3_FROM_DAYS = 228
JSON_TTL_NO_EXPIRY = 3650 * 24 * 3600  # §8 disk önbelleği yaşından bağımsız okunur

# --- Karar kuralı (ön kayıt §4) ---------------------------------------------------------------
DECISION_OUTCOME = "q1"
AUC_CI_LOW_MIN = 0.5
DELTA_CI_LOW_MIN = -0.05
DECISION_VALIDATED = "ttm_validated"
DECISION_NOT_VALIDATED = "not_validated"
DECISION_INSUFFICIENT = "insufficient"
DECISION_RULE = (
    "Birincil karar (ön kayıt docs/dogrulama-plani-e3.md §4, tek): Q1 için AUC(S_ttm)'nin %95 "
    "güven aralığının alt sınırı > 0,5 VE ΔAUC(S_ttm − S_ann) aralığının alt sınırı > −0,05 "
    "ise 'ttm_validated' (validation.basis_tested = 'annual+ttm', basis_note kalkar). "
    "Koşullardan biri sağlanmazsa 'not_validated' (basis_tested = 'annual'). AUC(S_ttm) veya "
    "ΔAUC için olaylı firma-çeyrek sayısı veya olaylı ŞİRKET sayısı 10'dan az (Sapma 5, 8) ya "
    "da güven aralığı hesaplanamadıysa "
    "'insufficient' (basis_tested = 'annual', 'kanıt yetersiz'). Sınırlar kesin büyüktür (>). "
    "AUC(S_ttm) S_ttm'i olan tüm birincil noktalarda; ΔAUC S_ttm ve S_ann'in ikisinin de dolu "
    "olduğu ortak örneklemde, eşleşmiş şirket kümesi bootstrap'ıyla.")

# --- Yapısal dışlama nedenleri (gözlem noktası değil) -------------------------------------------
EXCL_AMEND_ONLY = "çeyrek yalnızca 10-Q/A ile raporlanmış (10-Q/A yeni gözlem noktası değil)"
EXCL_NO_10K = "10-Q'dan önce verilmiş 10-K yok"
EXCL_10K_LATE = "önceki mali yılın 10-K'sı bu 10-Q'dan sonra verilmiş"
EXCL_NOT_AFTER_10K = "10-Q dönemi son 10-K döneminden sonra değil (gecikmiş 10-Q)"
EXCL_GAP = "10-Q dönemi son 10-K döneminden 300 günden fazla sonra"

# --- TTM kurulamama (M4) ------------------------------------------------------------------------
TTM_OK = "ok"
DROP_EA_MISMATCH = "ea_mismatch"
DROP_NO_ANNUAL = "no_annual"
DROP_NO_QUARTER = "no_quarter_data"
DROP_PARTS = "ttm_parts_missing"
DROP_FLOW = "flow_ttm_missing"
DROP_EQ_MISMATCH = "eq_mismatch"
DROP_SCORE_BASIS = "score_not_ttm"
DROP_OTHER = "other"
DROP_LABELS = {
    DROP_EA_MISMATCH: "PIT görünümün son yıllık dönemi (E_A) önceki 10-K'nın dönemi değil",
    DROP_NO_ANNUAL: "PIT görünümde yıllık veri yok",
    DROP_NO_QUARTER: "son 10-K'dan sonra 10-Q verisi yok (companyfacts'te bu 10-Q eksik/gecikmeli)",
    DROP_PARTS: "hiçbir kalem için TTM parçaları tam değil",
    DROP_FLOW: "gelir ve net kâr için TTM yok (yalnızca bilanço; dayanak yıllık)",
    DROP_EQ_MISMATCH: "TTM dönem sonu (E_Q) bu 10-Q'nun dönemi değil",
    DROP_SCORE_BASIS: "skor TTM dayanağında hesaplanmadı",
    DROP_OTHER: "diğer",
}

CENSOR_Q1_NO_NEXT = "bir yıl sonraki aynı çeyrek 10-Q yok (raporlama bırakılmış olabilir)"
CENSOR_Q1_AFTER_DATA = "bir yıl sonraki 10-Q veri tarihinden sonra"
CENSOR_Q1_NEXT_INVALID = "bir yıl sonraki 10-Q gözlem noktası değil"
CENSOR_Q1_NEXT_QUARTER = "bir yıl sonraki 10-Q farklı çeyrek sırasında (mali yıl değişimi)"
CENSOR_Q1_NO_TTM_NI = "bir yıl sonraki 10-Q görünümünde TTM net kâr kurulamadı"

MEASURES = (
    ("score_ttm", "S_ttm — FinSight finansal skoru, TTM dayanağı (üretim yolu)"),
    ("score_ann", "S_ann — FinSight finansal skoru, yalnızca son 10-K (yıllık)"),
    ("roa_ttm", "ROA_ttm — aynı dinamik serideki ROA"),
)
LABELS = dict(MEASURES)
OUTCOMES = (
    ("q1", "Q1 — bir yıl sonraki aynı çeyrekte TTM net zarar"),
    ("q1b", "Q1b — kârdan zarara geçiş (t_Q'da TTM net kâr > 0)"),
    ("q3", "Q3 — 24 ay içinde iflas (8-K Item 1.03)"),
)
COMPARISONS = (("score_ttm", "score_ann"), ("score_ttm", "roa_ttm"))
SCOPE_NOTE = ("FinSight finansal skoru (v3, yalnızca finansal bileşenler; metin göstergeleri "
              "skora girmez). S_ttm ve S_ann aynı t_Q PIT görünümünden hesaplanır.")
AUC_NOTE = ("AUC yön düzeltilmiştir: P(olaysız firma-çeyreğin skoru > olaylı firma-çeyreğin "
            "skoru) + 0,5·P(eşit). 0,5 rastgele, 1 tam ayırım. Bootstrap şirket kümesi "
            "düzeyindedir (aynı şirketin çeyrekleri bağımlıdır).")


# --------------------------------------------------------------------------- gözlem noktaları


def quarter_filings(cf: dict) -> list[dict]:
    """10-Q / 10-Q/A başvurularının rapor dönemleri (eskiden yeniye).

    Her başvurunun (accession) rapor dönemi, o başvurudaki temel kalem kayıtlarının (gelir, net
    kâr, toplam varlık; ``pit.BASE_METRICS``) en son ``end`` tarihidir; karşılaştırma sütunları
    bu yüzden dönemi belirlemez. 30 günden yakın dönemler aynı çeyrektir. ``t_q`` = o çeyreği
    raporlayan ORİJİNAL 10-Q'ların en erken ``filed`` tarihi. Yalnızca 10-Q/A varsa
    ``amendment_only = True`` (gözlem noktası olmaz; ön kayıt §1: 10-Q/A yeni nokta değil).

    Dönüş: [{"period_end", "t_q", "accession_no", "amendment_only"}].
    """
    us_gaap = (cf.get("facts") or {}).get("us-gaap") or {}
    by_accn: dict[str, dict] = {}
    for metric in BASE_METRICS:
        tags, is_instant = METRICS[metric]
        for tag in tags:
            for f in us_gaap.get(tag, {}).get("units", {}).get("USD", []):
                if f.get("form") not in QUARTERLY_FORMS or not f.get("end") or not f.get("accn"):
                    continue
                if is_instant and f.get("start"):
                    continue
                filed = _filed(f)
                if filed is None:
                    continue
                try:
                    end = date.fromisoformat(f["end"])
                except (TypeError, ValueError):
                    continue
                rec = by_accn.setdefault(f["accn"], {"end": end, "filed": filed,
                                                     "form": f["form"]})
                if end > rec["end"]:
                    rec["end"] = end
                if filed < rec["filed"]:
                    rec["filed"] = filed
                if f["form"] == "10-Q":
                    rec["form"] = "10-Q"
    groups: list[dict] = []
    for accn, rec in sorted(by_accn.items(), key=lambda kv: (kv[1]["end"], kv[0])):
        if groups and (rec["end"] - groups[-1]["period_end"]).days < SAME_FY_DAYS:
            groups[-1]["period_end"] = rec["end"]
            groups[-1]["members"].append((accn, rec))
        else:
            groups.append({"period_end": rec["end"], "members": [(accn, rec)]})
    out = []
    for g in groups:
        originals = [(a, r) for a, r in g["members"] if r["form"] == "10-Q"]
        pool = originals or g["members"]
        accn, rec = min(pool, key=lambda ar: (ar[1]["filed"], ar[0]))
        out.append({"period_end": g["period_end"], "t_q": rec["filed"], "accession_no": accn,
                    "amendment_only": not originals})
    return out


def fiscal_quarter(gap_days: int) -> int:
    """E_Q − E_A gün farkından mali çeyrek sırası (1, 2, 3)."""
    if gap_days < Q2_FROM_DAYS:
        return 1
    return 2 if gap_days < Q3_FROM_DAYS else 3


def ttm_observation_points(cf: dict) -> tuple[list[dict], list[dict]]:
    """Tüm 10-Q çeyrekleri → (geçerli gözlem noktaları, yapısal olarak dışlananlar).

    Geçerli nokta: orijinal 10-Q; ``t_Q``'dan önce veya aynı gün verilmiş en son 10-K'nın
    dönemi (E_A) ile 10-Q dönemi (E_Q) arasında 30 < gün ≤ 300 (``xbrl`` TTM kuralı). Mali yıl
    adı E_A + 1 yılın adıdır (Compustat kuralı, ``pit.fiscal_year_name``). Mali yıl aralığı
    süzgeci burada UYGULANMAZ (bir yıl sonraki çeyrek aralık dışında olabilir).

    Nokta: {"fiscal_year", "fiscal_quarter", "period_end", "t_q", "accession_no",
    "annual_period_end", "annual_t_fy", "annual_accession_no"}. Dışlanan: {"period_end",
    "t_q", "accession_no", "fiscal_year" | None, "reason"}.
    """
    annual = observation_points(cf)
    points, excluded = [], []
    for q in quarter_filings(cf):
        base = {"period_end": q["period_end"], "t_q": q["t_q"],
                "accession_no": q["accession_no"]}
        if q["amendment_only"]:
            excluded.append({**base, "fiscal_year": None, "reason": EXCL_AMEND_ONLY})
            continue
        known = [a for a in annual if a["t_fy"] <= q["t_q"]]
        if not known:
            excluded.append({**base, "fiscal_year": None, "reason": EXCL_NO_10K})
            continue
        prev = max(known, key=lambda a: a["period_end"])
        gap = (q["period_end"] - prev["period_end"]).days
        fy = fiscal_year_name(_add_years(prev["period_end"], 1))
        if gap <= TTM_MIN_GAP_DAYS:
            excluded.append({**base, "fiscal_year": None, "reason": EXCL_NOT_AFTER_10K})
            continue
        if gap > TTM_MAX_GAP_DAYS:
            late = any(TTM_MIN_GAP_DAYS < (a["period_end"] - prev["period_end"]).days
                       and a["period_end"] < q["period_end"] for a in annual)
            excluded.append({**base, "fiscal_year": None,
                             "reason": EXCL_10K_LATE if late else EXCL_GAP})
            continue
        points.append({**base, "fiscal_year": fy, "fiscal_quarter": fiscal_quarter(gap),
                       "annual_period_end": prev["period_end"], "annual_t_fy": prev["t_fy"],
                       "annual_accession_no": prev["accession_no"]})
    return points, excluded


def next_year_quarter(point: dict, quarters: Iterable[dict]) -> dict | None:
    """``point``'in bir yıl sonraki aynı çeyreği (dönem sonu 330–400 gün sonra; birden çoksa
    365 güne en yakını). ``quarters``: geçerli ve dışlanan çeyreklerin birleşimi."""
    cands = [q for q in quarters
             if NEXT_MIN_DAYS <= (q["period_end"] - point["period_end"]).days <= NEXT_MAX_DAYS]
    if not cands:
        return None
    return min(cands, key=lambda q: (abs((q["period_end"] - point["period_end"]).days - 365),
                                     q["t_q"]))


# --------------------------------------------------------------------------- skorlar


def _drop_code(ttm: dict, dynamic: dict) -> str:
    reason = ttm.get("reason")
    if reason == REASON_TTM_NO_ANNUAL_DATA:
        return DROP_NO_ANNUAL
    if reason == REASON_TTM_NO_QUARTER:
        return DROP_NO_QUARTER
    if reason == REASON_TTM_PARTS_MISSING:
        return DROP_PARTS
    if dynamic.get("note") == NOTE_NO_FLOW_TTM:
        return DROP_FLOW
    return DROP_OTHER


_REASON_CATEGORIES = (
    ("son mali yıl", "son mali yıl (E_A) yıllık değeri yok"),
    ("birincil etiket", "birincil etikette parça eksik (başka etikete geçilmedi)"),
    (REASON_TTM_NO_ANNUAL, REASON_TTM_NO_ANNUAL),
    (REASON_TTM_NO_YTD_CUR, REASON_TTM_NO_YTD_CUR),
    (REASON_TTM_NO_YTD_PRIOR, REASON_TTM_NO_YTD_PRIOR),
    (REASON_TTM_NO_BALANCE, REASON_TTM_NO_BALANCE),
    ("veri yok", "veri yok"),
)


def reason_category(text: str | None) -> str | None:
    """TTM neden metnini (etiket adı / tarih içerir) sayılabilir kategoriye indirger."""
    if not text:
        return None
    for key, label in _REASON_CATEGORIES:
        if key in text:
            return label
    return "diğer"


def ttm_score_at(view: dict, *, expected_eq: date, expected_ea: date) -> dict:
    """PIT görünümde üretimdeki TTM skor yolu (S_ttm, ROA_ttm, TTM net kâr) ve dayanak kontrolü.

    Zincir ``pipeline.collect`` + ``jobs.compute_and_save_score`` ile aynı: yıllık seri
    ``extract_all(years=0)``, saklanan seri son 4 yıl, ``extract_ttm`` →
    ``build_dynamic(yıllık, ttm.facts, ttm.reasons)`` → ``compute_ratios(periods=3, dynamic)``
    → ``compute_score(text_signals=None, dynamic)``.

    ``status``: "ok" yalnızca E_A ≈ expected_ea, dinamik dayanak "ttm", E_Q ≈ expected_eq (±7
    gün) ve skorun dayanağı "ttm" ise; aksi halde ``DROP_*`` kodu. ``net_income_ttm``: net kâr
    kalemi gerçekten TTM ve E_Q/E_A eşleşiyorsa (Q1 ve Q1b için), aksi halde None.
    """
    all_annual = extract_all(view, years=0)
    facts = {m: s[-PRODUCTION_FACT_YEARS:] for m, s in all_annual.items()}
    ttm = extract_ttm(view, all_annual)
    dynamic = build_dynamic(facts, ttm["facts"], ttm["reasons"])
    ratios = compute_ratios(facts, periods=RATIO_PERIODS, dynamic=dynamic)
    score = compute_score(ratios, facts, None, dynamic=dynamic)
    e_a, e_q = dynamic.get("annual_period"), dynamic.get("as_of_period")

    if e_a is None:
        status = DROP_NO_ANNUAL
    elif not _near(e_a, expected_ea):
        status = DROP_EA_MISMATCH
    elif dynamic.get("basis") != BASIS_TTM:
        status = _drop_code(ttm, dynamic)
    elif not _near(e_q, expected_eq):
        status = DROP_EQ_MISMATCH
    elif score.get("basis") != BASIS_TTM:
        status = DROP_SCORE_BASIS
    else:
        status = TTM_OK

    ni_item = (dynamic.get("latest") or {}).get("net_income")
    ni_is_ttm = ni_item is not None and ni_item.get("basis") == BASIS_TTM
    ni_ttm = None
    if (ni_item is not None and ni_item.get("basis") == BASIS_TTM
            and _near(ni_item.get("period_end"), expected_eq) and _near(e_a, expected_ea)):
        ni_ttm = float(ni_item["value"])

    ok = status == TTM_OK
    values, _ = _ratio_values(ratios, (ratios.get("periods") or [None])[-1])
    flow_reasons = {m: (ttm.get("reasons") or {}).get(m) for m in ("revenue", "net_income")}
    notes = dynamic.get("reasons") if ok else {}
    return {
        "status": status,
        "basis": dynamic.get("basis"),
        "as_of_period": e_q,
        "annual_period": e_a,
        "ttm_reason": ttm.get("reason"),
        "dynamic_note": dynamic.get("note"),
        "flow_reasons": {m: r for m, r in flow_reasons.items() if r},
        "flow_reason_categories": {m: reason_category(r) for m, r in flow_reasons.items()
                                   if r},
        "total": score["total"] if ok else None,
        "band": score["band"] if ok else None,
        "coverage": score.get("coverage") if ok else None,
        "missing_components": score.get("missing_components") if ok else None,
        "components": score.get("components") if ok else None,  # yalnızca testler (kayda girmez)
        "basis_notes": list(score.get("basis_notes") or []) if ok else [],
        "basis_note_categories": {m: reason_category(r) for m, r in (notes or {}).items()},
        # Sapma 11: ROA_ttm yalnızca net kâr TTM dayanaklıysa (aksi halde pay yıllık kalır).
        "roa": values.get("roa") if ok and ni_is_ttm else None,
        "roa_withheld": ok and not ni_is_ttm,
        "net_income_ttm": ni_ttm,
    }


# --------------------------------------------------------------------------- firma-çeyrekler


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d is not None else None


def build_firm_quarters(cf: dict, *, cik: str, name: str | None, events: Iterable[date] = (),
                        data_date: date, last_filing: date | None = None,
                        first_fy: int = FIRST_OBS_FY, last_fy: int = LAST_OBS_FY
                        ) -> tuple[list[dict], dict]:
    """Bir şirketin firma-çeyrek kayıtları (saf). Dönüş: (kayıtlar, özet sayımlar).

    events: Item 1.03 tarihleri; ``EVENTS_SINCE`` öncesi yok sayılır (§8 kuralı). İlk olaydan
    önce olmayan (olay günü dahil) t_Q'lar dışlanır. Kayıtlar yalnızca gözlem noktalarıdır
    (FY aralığında, t_Q ≤ veri tarihi, iflas öncesi); TTM kurulamayanlar ``ttm_status`` ile
    işaretli olarak kayıtta kalır (M4 kapsamı)."""
    # Sapma 10: veri tarihinden sonraki olaylar yok sayılır; son başvuru en çok veri tarihi.
    events = sorted({e for e in events if EVENTS_SINCE <= e <= data_date})
    if last_filing is not None and last_filing > data_date:
        last_filing = data_date
    first_event = events[0] if events else None
    points, structural = ttm_observation_points(cf)
    quarters = points + structural
    valid_by_accn = {p["accession_no"]: p for p in points}
    summary: dict = {"quarter_filings": len(quarters),
                     "structural_exclusions": dict(Counter(e["reason"] for e in structural)),
                     "observation_points": 0, "excluded_after_data": 0,
                     "excluded_post_event": 0, "ttm_ok": 0, "ttm_dropped": 0}
    views: dict[date, dict] = {}
    ttm_cache: dict[tuple, dict] = {}

    def view(t: date) -> dict:
        if t not in views:
            views[t] = filter_companyfacts(cf, t)
        return views[t]

    def ttm_eval(p: dict) -> dict:
        key = (p["t_q"], p["period_end"], p["annual_period_end"])
        if key not in ttm_cache:
            ttm_cache[key] = ttm_score_at(view(p["t_q"]), expected_eq=p["period_end"],
                                          expected_ea=p["annual_period_end"])
        return ttm_cache[key]

    records = []
    for p in points:
        if not first_fy <= p["fiscal_year"] <= last_fy:
            continue
        summary["observation_points"] += 1
        if p["t_q"] > data_date:
            summary["excluded_after_data"] += 1
            continue
        if first_event is not None and first_event <= p["t_q"]:
            summary["excluded_post_event"] += 1
            continue
        s = ttm_eval(p)
        ann = financial_score_at(cf, p["t_q"], p["annual_period_end"], cf_pit=view(p["t_q"]))
        ok = s["status"] == TTM_OK
        summary["ttm_ok" if ok else "ttm_dropped"] += 1
        rec = {
            "cik": cik, "name": name, "fiscal_year": p["fiscal_year"],
            "fiscal_quarter": p["fiscal_quarter"], "period_end": _iso(p["period_end"]),
            "t_q": _iso(p["t_q"]), "accession_no": p["accession_no"],
            "annual_period_end": _iso(p["annual_period_end"]),
            "annual_t_fy": _iso(p["annual_t_fy"]),
            "annual_accession_no": p["annual_accession_no"],
            "ttm_status": s["status"], "basis": s["basis"],
            "ttm_as_of_period": _iso(s["as_of_period"]),
            "ttm_annual_period": _iso(s["annual_period"]),
            "ttm_reason": s["ttm_reason"], "dynamic_note": s["dynamic_note"],
            "flow_reasons": s["flow_reasons"],
            "flow_reason_categories": s["flow_reason_categories"],
            "score_ttm": s["total"], "band_ttm": s["band"], "coverage_ttm": s["coverage"],
            "missing_components_ttm": s["missing_components"],
            "basis_notes": s["basis_notes"],
            "basis_note_categories": s["basis_note_categories"],
            "roa_ttm": s["roa"], "roa_ttm_withheld": s["roa_withheld"],
            "net_income_ttm": s["net_income_ttm"],
            "score_ann": ann["total"], "band_ann": ann["band"],
            "coverage_ann": ann["coverage"], "score_ann_reason": ann["reason"],
            "annual_score_period": _iso(ann["period_end"]),
        }
        rec.update(_q1(p, s, quarters, valid_by_accn, data_date, ttm_eval))
        rec.update({f"q3{k[2:]}": v for k, v in
                    o3_outcome(p["t_q"], events, data_date, last_filing).items()})
        records.append(rec)
    return records, summary


def _q1(p: dict, s: dict, quarters: list[dict], valid_by_accn: dict, data_date: date,
        ttm_eval: Callable[[dict], dict]) -> dict:
    out: dict = {"next_period_end": None, "next_t_q": None, "next_net_income_ttm": None,
                 "q1": None, "q1b": None, "q1_censor": None}
    nxt = next_year_quarter(p, quarters)
    if nxt is None:
        out["q1_censor"] = CENSOR_Q1_NO_NEXT
        return out
    out["next_period_end"], out["next_t_q"] = _iso(nxt["period_end"]), _iso(nxt["t_q"])
    if nxt["t_q"] > data_date:
        out["q1_censor"] = CENSOR_Q1_AFTER_DATA
        return out
    valid = valid_by_accn.get(nxt["accession_no"])
    if valid is None:
        out["q1_censor"] = f"{CENSOR_Q1_NEXT_INVALID}: {nxt.get('reason')}"
        return out
    if valid["fiscal_quarter"] != p["fiscal_quarter"]:
        out["q1_censor"] = CENSOR_Q1_NEXT_QUARTER
        return out
    ni_next = ttm_eval(valid)["net_income_ttm"]
    out["next_net_income_ttm"] = ni_next
    if ni_next is None:
        out["q1_censor"] = CENSOR_Q1_NO_TTM_NI
        return out
    out["q1"] = int(ni_next < 0)
    ni = s["net_income_ttm"]
    if ni is not None and ni > 0:
        out["q1b"] = out["q1"]
    return out


# --------------------------------------------------------------------------- SEC kabuğu


def collect_company(client, cik: str, name: str | None, *, data_date: date) -> dict:
    """Bir şirket: companyfacts + submissions (+ eski sayfalar) → firma-çeyrekler.

    ``companyfacts_from_network``: companyfacts önbellekten değil SEC'ten alındıysa True
    (istemcinin ``request_count`` sayacı arttı mı)."""
    before = getattr(client, "request_count", 0) or 0
    cf = client.companyfacts(cik)
    cf_network = (getattr(client, "request_count", 0) or 0) > before
    subs = client.submissions(cik)
    pages = submission_pages(client, subs)
    events = bankruptcy_events(pages)
    last = last_filing_date(pages)
    after = [d for d in events if d > data_date]
    events = [d for d in events if d <= data_date]  # Sapma 10
    if last is not None and last > data_date:
        last = data_date
    records, summary = build_firm_quarters(cf, cik=pad_cik(cik), name=name or subs.get("name"),
                                           events=events, data_date=data_date,
                                           last_filing=last)
    return {"cik": pad_cik(cik), "name": name or subs.get("name"), "sic": sic_code(subs),
            "companyfacts_from_network": cf_network,
            "bankruptcy_events": [d.isoformat() for d in events],
            "bankruptcy_events_after_data_date": [d.isoformat() for d in after],
            "prior_bankruptcies": [d.isoformat() for d in prior_bankruptcies(pages)],
            "last_filing_date": _iso(last), "firm_quarters": len(records), **summary,
            "records": records}


def collect_all(client, companies: list[dict], *, data_date: date, progress=sys.stderr,
                retries: int = UNIVERSE_RETRIES, retry_wait: float = UNIVERSE_RETRY_WAIT,
                sleep: Callable[[float], None] | None = None) -> dict:
    """Şirket listesini toplar (§8 ``validation_data.collect_all`` ile aynı hata politikası:
    yalnızca geçici hatada yeniden deneme; yine alınamazsa ``errors``)."""
    sleep = sleep or time.sleep
    records, infos, errors = [], [], []
    for i, c in enumerate(companies, 1):
        cik = c.get("cik")
        got, last_exc = None, None
        for attempt in range(retries + 1):
            try:
                got = collect_company(client, cik, c.get("name"), data_date=data_date)
                break
            except Exception as exc:  # noqa: BLE001 - tek şirket tüm çalışmayı düşürmez
                last_exc = exc
                if not _is_transient(exc):
                    break
                if attempt < retries:
                    _progress(progress, f"  {cik} alınamadı ({exc}); yeniden deneniyor "
                                        f"({attempt + 1}/{retries})")
                    sleep(retry_wait * (2 ** attempt))
        if got is None:
            errors.append({"cik": str(cik), "name": c.get("name"),
                           "error": str(last_exc)[:300]})
            _progress(progress, f"  {i}/{len(companies)} {cik}: HATA {last_exc}")
            continue
        recs = got.pop("records")
        infos.append(got)
        records.extend(recs)
        _progress(progress, f"  {i}/{len(companies)} {cik} {(got['name'] or '')[:40]}: "
                            f"{len(recs)} firma-çeyrek")
    return {"records": records, "companies": infos, "errors": errors}


def gather(args, *, client_factory: Callable[[], object] | None = None,
           progress=sys.stderr) -> dict:
    """Evren JSON'u → firma-çeyrekler. ``--records-in`` verilirse SEC'e gidilmez."""
    if args.records_in:
        data = _read_json(args.records_in)
        if args.data_date and args.data_date.isoformat() != data.get("data_date"):
            _progress(progress, f"UYARI: --data-date {args.data_date.isoformat()} verildi ama "
                                f"kayıtlar {data.get('data_date')} veri tarihiyle toplanmış; "
                                "kayıttaki tarih geçerlidir.")
        return data
    if not args.universe_in:
        raise ValueError("--universe-in veya --records-in gerekli")
    data_date = args.data_date or date.today()
    source = ("--data-date" if args.data_date else
              "bugün (varsayılan; tekrarlanabilirlik için --data-date verin)")
    _progress(progress, f"Veri tarihi: {data_date.isoformat()} ({source})")
    universe = _read_json(args.universe_in)
    companies = list(universe.get("companies") or [])
    if args.limit is not None:
        companies = companies[:args.limit]
    client = (client_factory or (lambda: make_client(args.cache_dir, args.json_ttl)))()
    _progress(progress, f"Ana evren: {len(companies)} şirket toplanıyor…")
    part = collect_all(client, companies, data_date=data_date, progress=progress)
    infos = part["companies"]
    dataset = {
        "plan": PLAN, "data_date": data_date.isoformat(), "data_date_source": source,
        "universe": {k: v for k, v in universe.items() if k not in ("rejected", "companies")}
        | {"companies_in_file": len(universe.get("companies") or []),
           "companies_used": len(companies), "limit": args.limit},
        "main": part,
        "sec_requests": getattr(client, "request_count", None),
        "companyfacts_from_network": sum(1 for i in infos if i.get("companyfacts_from_network")),
        "companyfacts_from_cache": sum(1 for i in infos
                                       if not i.get("companyfacts_from_network")),
    }
    if args.records_out:
        write_json(args.records_out, dataset)
    return dataset


# --------------------------------------------------------------------------- analiz (saf)


def _enough_events(records: list[dict], okey: str, require: tuple, n: int, ev: int) -> bool:
    """En az MIN_EVENTS olaylı firma-çeyrek VE en az MIN_EVENTS olaylı ŞİRKET; tüm sonuçlar
    (Q1, Q1b, Q3) ve ΔAUC satırları için (ön kayıt §4, Sapma 5 ve 8: firma-çeyrekler şirket
    içinde bağımlıdır)."""
    if ev < MIN_EVENTS or n - ev <= 0:
        return False
    return event_companies(records, okey, require=require)[1] >= MIN_EVENTS


def primary_records(records: list[dict]) -> list[dict]:
    """Birincil analiz örneklemi: TTM'si kurulmuş (``ttm_status == "ok"``) firma-çeyrekler."""
    return [r for r in records if r.get("ttm_status") == TTM_OK]


def agreement(records: list[dict], boot: dict | None = None) -> dict:
    """M1 — S_ttm ↔ S_ann uyumu (betimsel; iki skoru da olan birincil noktalar)."""
    pairs = [r for r in records if _finite(r.get("score_ttm")) and _finite(r.get("score_ann"))]
    diffs = sorted(abs(r["score_ttm"] - r["score_ann"]) for r in pairs)
    signed = [r["score_ttm"] - r["score_ann"] for r in pairs]
    banded = [r for r in pairs if r.get("band_ttm") and r.get("band_ann")]
    same = sum(1 for r in banded if r["band_ttm"] == r["band_ann"])
    rho = (boot or {}).get("rho:score_ttm:score_ann") or {}
    return {
        "n": len(pairs), "companies": len({r["cik"] for r in pairs}),
        "spearman": rho.get("estimate"), "spearman_ci_low": rho.get("ci_low"),
        "spearman_ci_high": rho.get("ci_high"), "spearman_n_boot_valid": rho.get("n_valid"),
        "band_agreement": same / len(banded) if banded else None, "band_n": len(banded),
        "abs_diff_median": percentile(diffs, 0.5) if diffs else None,
        "abs_diff_p90": percentile(diffs, 0.9) if diffs else None,
        "mean_diff_ttm_minus_ann": sum(signed) / len(signed) if signed else None,
    }


def coverage(records: list[dict]) -> dict:
    """M4 — TTM kurulabilen gözlem noktası oranı ve kurulamama nedenleri."""
    n = len(records)
    ok = primary_records(records)
    dropped = [r for r in records if r.get("ttm_status") != TTM_OK]
    flow = Counter(f"{m}: {c}" for r in dropped
                   for m, c in (r.get("flow_reason_categories") or {}).items() if c)
    notes = Counter(f"{m}: {c}" for r in ok
                    for m, c in (r.get("basis_note_categories") or {}).items() if c)
    return {
        "observation_points": n, "companies": len({r["cik"] for r in records}),
        "ttm_ok": len(ok), "ttm_ok_rate": len(ok) / n if n else None,
        "ttm_ok_companies": len({r["cik"] for r in ok}),
        "dropped": len(dropped),
        "drop_reasons": {DROP_LABELS.get(k, k): v for k, v in
                         Counter(r.get("ttm_status") for r in dropped).most_common()},
        "drop_flow_reasons": dict(flow.most_common()),
        "ok_basis_note_categories": dict(notes.most_common()),
        "ok_without_score_ttm": sum(1 for r in ok if r.get("score_ttm") is None),
        "ok_without_score_ann": sum(1 for r in ok if r.get("score_ann") is None),
        # Sapma 11: net kâr TTM değilken ROA_ttm yazılmadı
        "ok_roa_ttm_withheld_ni_not_ttm": sum(1 for r in ok if r.get("roa_ttm_withheld")),
        "by_fiscal_quarter": {str(q): {"n": sum(1 for r in records
                                                if r.get("fiscal_quarter") == q),
                                       "ttm_ok": sum(1 for r in ok
                                                     if r.get("fiscal_quarter") == q)}
                              for q in (1, 2, 3)},
    }


NO_BAND = "skor yok"


def _group_summary(rows: list[dict]) -> dict:
    known = [r for r in rows if r.get("q1") is not None]
    ann = sorted(float(r["score_ann"]) for r in rows if _finite(r.get("score_ann")))
    return {"n": len(rows), "companies": len({r.get("cik") for r in rows}),
            "q1_known": len(known), "q1_events": sum(1 for r in known if r["q1"]),
            "q1_event_rate": (sum(1 for r in known if r["q1"]) / len(known)) if known else None,
            "q1_censor_rate": (1 - len(known) / len(rows)) if rows else None,
            "score_ann_n": len(ann),
            "score_ann_median": percentile(ann, 0.5) if ann else None}


def selection_bias(records: list[dict]) -> dict:
    """Betimsel seçim yanlılığı raporu (Sapma 9; karar kuralını değiştirmez).

    - ``q1_censoring_by_ann_band``: Q1 sansür oranı S_ann bandına göre (birincil örneklem ve
      tüm gözlem noktaları ayrı).
    - ``primary_vs_dropped``: TTM'si kurulan (birincil) ve kurulamayan (düşen) noktalarda n,
      Q1 olay oranı (Q1 biliniyorsa) ve medyan S_ann.
    """
    def by_band(rows: list[dict]) -> list[dict]:
        out = []
        for b in (*BAND_ORDER, NO_BAND):
            use = [r for r in rows if (r.get("band_ann") or NO_BAND) == b]
            cens = sum(1 for r in use if r.get("q1") is None)
            out.append({"band": b, "n": len(use), "censored": cens,
                        "rate": cens / len(use) if use else None})
        return out

    prim = primary_records(records)
    dropped = [r for r in records if r.get("ttm_status") != TTM_OK]
    return {"q1_censoring_by_ann_band": {"primary": by_band(prim), "all": by_band(records)},
            "primary_vs_dropped": {"primary": _group_summary(prim),
                                   "dropped": _group_summary(dropped)}}


def _censor(records: list[dict], key: str, reason_key: str) -> dict:
    missing = [r for r in records if r.get(key) is None]
    n = len(records)
    return {"n": n, "censored": len(missing), "rate": len(missing) / n if n else None,
            "reasons": dict(Counter(r.get(reason_key) or "bilinmiyor" for r in missing))}


def decide(auc_entry: dict | None, delta_entry: dict | None) -> dict:
    """Ön kayıtlı birincil karar (saf). auc_entry: Q1 AUC(S_ttm) satırı; delta_entry: Q1
    ΔAUC(S_ttm − S_ann) satırı ({"status", "auc"/"delta_auc", "ci_low", "ci_high"})."""
    out = {"rule": DECISION_RULE, "outcome": DECISION_OUTCOME,
           "auc_ci_low_must_exceed": AUC_CI_LOW_MIN,
           "delta_ci_low_must_exceed": DELTA_CI_LOW_MIN,
           "auc_score_ttm": auc_entry, "delta_auc_score_ttm_minus_score_ann": delta_entry}
    usable = all(e is not None and e.get("status") == "ok" and e.get("ci_low") is not None
                 for e in (auc_entry, delta_entry))
    if not usable:
        out.update(decision=DECISION_INSUFFICIENT, basis_tested="annual",
                   auc_condition=None, delta_condition=None,
                   basis_note_suggestion=("TTM dayanaklı skorun doğrulaması için kanıt "
                                          "yetersiz (olay sayısı veya güven aralığı)."))
        return out
    auc_ok = auc_entry["ci_low"] > AUC_CI_LOW_MIN
    delta_ok = delta_entry["ci_low"] > DELTA_CI_LOW_MIN
    out.update(auc_condition=auc_ok, delta_condition=delta_ok)
    if auc_ok and delta_ok:
        out.update(decision=DECISION_VALIDATED, basis_tested="annual+ttm",
                   basis_note_suggestion=None)
        return out
    parts = []
    if not delta_ok:
        parts.append(f"TTM dayanaklı skor yıllık skora göre zayıf ayırt etti (ΔAUC "
                     f"{_f(delta_entry.get('delta_auc'))}, %95 GA [{_f(delta_entry['ci_low'])};"
                     f" {_f(delta_entry.get('ci_high'))}])")
    if not auc_ok:
        parts.append(f"TTM dayanaklı skorun ayırt ediciliği rastgeleden ayrışmadı (AUC "
                     f"{_f(auc_entry.get('auc'))}, %95 GA [{_f(auc_entry['ci_low'])}; "
                     f"{_f(auc_entry.get('ci_high'))}])")
    out.update(decision=DECISION_NOT_VALIDATED, basis_tested="annual",
               basis_note_suggestion="; ".join(parts) + ".")
    return out


def analyze_records(records: list[dict], *, n_boot: int = N_BOOT, seed: int = SEED) -> dict:
    """Tüm gözlem noktalarından M1–M4 ve birincil karar (saf)."""
    prim = primary_records(records)
    stats: dict = {"rho:score_ttm:score_ann": spearman_stat("score_ttm", "score_ann")}
    plan: dict = {}
    for okey, _ in OUTCOMES:
        for mkey, _ in MEASURES:
            n, ev = count_events(prim, okey, require=(mkey,))
            plan[(okey, mkey)] = (n, ev)
            if _enough_events(prim, okey, (mkey,), n, ev):
                stats[f"auc:{okey}:{mkey}"] = auc_stat(mkey, okey)
        for a, b in COMPARISONS:
            n, ev = count_events(prim, okey, require=(a, b))
            plan[(okey, f"{a}-{b}")] = (n, ev)
            if _enough_events(prim, okey, (a, b), n, ev):
                stats[f"diff:{okey}:{a}-{b}"] = auc_diff_stat(a, b, okey)
    boot = cluster_bootstrap(prim, stats, n_boot=n_boot, seed=seed)

    outcomes = []
    for okey, olabel in OUTCOMES:
        n_all, ev_all = count_events(prim, okey)
        c_all, cev_all = event_companies(prim, okey)
        rows = []
        for mkey, mlabel in MEASURES:
            n, ev = plan[(okey, mkey)]
            b = boot.get(f"auc:{okey}:{mkey}")
            _, cev = event_companies(prim, okey, require=(mkey,))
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
            _, cev = event_companies(prim, okey, require=(a, bkey))
            diffs.append({"a": a, "b": bkey, "n": n, "events": ev, "event_companies": cev,
                          "n_boot_valid": d["n_valid"] if d else None,
                          "delta_auc": d["estimate"] if d else None,
                          "ci_low": d["ci_low"] if d else None,
                          "ci_high": d["ci_high"] if d else None,
                          "status": "ok" if d else REASON_FEW_EVENTS})
        outcomes.append({"key": okey, "label": olabel, "n": n_all, "events": ev_all,
                         "companies": c_all, "event_companies": cev_all,
                         "interpretable": ev_all >= MIN_EVENTS and cev_all >= MIN_EVENTS,
                         "auc": rows, "delta_auc": diffs})

    q1 = next(o for o in outcomes if o["key"] == DECISION_OUTCOME)
    auc_entry = next(r for r in q1["auc"] if r["measure"] == "score_ttm")
    delta_entry = next(d for d in q1["delta_auc"]
                       if d["a"] == "score_ttm" and d["b"] == "score_ann")
    return {
        "firm_quarters": len(records),
        "primary_firm_quarters": len(prim),
        "companies": len({r["cik"] for r in records}),
        "primary_companies": len({r["cik"] for r in prim}),
        "m1_agreement": agreement(prim, boot),
        "m2_m3_outcomes": outcomes,
        "m4_coverage": coverage(records),
        "selection_bias": selection_bias(records),
        "censoring": {
            "q1": _censor(prim, "q1", "q1_censor"),
            "q3": _censor(prim, "q3", "q3_censor"),
            "q1b_not_applicable_prior_loss_or_missing": sum(
                1 for r in prim if r.get("q1") is not None and r.get("q1b") is None),
        },
        "decision": decide(auc_entry, delta_entry),
    }


def analyze_dataset(dataset: dict, *, n_boot: int = N_BOOT, seed: int = SEED) -> dict:
    main = dataset.get("main") or {}
    infos = main.get("companies") or []
    structural: Counter = Counter()
    for i in infos:
        structural.update(i.get("structural_exclusions") or {})
    res = analyze_records(main.get("records") or [], n_boot=n_boot, seed=seed)
    return {
        "experiment": "E3",
        "title": "TTM dayanaklı skorun doğrulanması (look-ahead bias'sız, firma-çeyrek)",
        "plan": PLAN,
        "weights_version": WEIGHTS_VERSION,
        "method_version": METHOD_VERSION,
        "scope_note": SCOPE_NOTE,
        "auc_note": AUC_NOTE,
        "data_date": dataset.get("data_date"),
        "universe": dataset.get("universe"),
        "bootstrap": {"n_boot": n_boot, "seed": seed, "cluster": "cik"},
        "observation_window": {"first_fy": FIRST_OBS_FY, "last_fy": LAST_OBS_FY},
        "decision": res.pop("decision"),
        "results": res,
        "exclusions": {
            "structural": dict(structural.most_common()),
            "excluded_post_event": sum(i.get("excluded_post_event", 0) for i in infos),
            "excluded_after_data": sum(i.get("excluded_after_data", 0) for i in infos),
            "companies_with_bankruptcy_event": sum(1 for i in infos
                                                   if i.get("bankruptcy_events")),
        },
        "companyfacts_from_network": dataset.get("companyfacts_from_network"),
        "companyfacts_from_cache": dataset.get("companyfacts_from_cache"),
        "errors": main.get("errors") or [],
        "disclaimer": DISCLAIMER,
    }


# --------------------------------------------------------------------------- konsol


def _f(x, digits: int = 3) -> str:
    return "—" if x is None else f"{x:.{digits}f}".replace(".", ",")


def print_summary(result: dict) -> None:
    print(f"E3 — TTM dayanaklı skorun doğrulanması (ön kayıt: {PLAN})")
    print(f"Veri tarihi: {result.get('data_date')}; yöntem {result['method_version']}")
    print(result["scope_note"])
    print(result["auc_note"])
    res = result["results"]
    cov = res["m4_coverage"]
    rate = cov["ttm_ok_rate"] * 100 if cov["ttm_ok_rate"] is not None else None
    print(f"Gözlem noktası: {cov['observation_points']} firma-çeyrek / {cov['companies']} "
          f"şirket; TTM kurulan {cov['ttm_ok']} ({_f(rate, 1)}%)")
    print(f"  Kurulamama nedenleri: {cov['drop_reasons']}")
    print(f"  Yapısal dışlamalar: {result['exclusions']['structural']}")
    print(f"  companyfacts ağdan: {result.get('companyfacts_from_network')}, önbellekten: "
          f"{result.get('companyfacts_from_cache')}")
    m1 = res["m1_agreement"]
    print(f"M1: n={m1['n']}; Spearman {_f(m1['spearman'])} [{_f(m1['spearman_ci_low'])}; "
          f"{_f(m1['spearman_ci_high'])}]; bant uyumu {_f(m1['band_agreement'])}; |fark| "
          f"medyan {_f(m1['abs_diff_median'], 1)}, %90 {_f(m1['abs_diff_p90'], 1)}")
    for o in res["m2_m3_outcomes"]:
        print(f"{o['label']} — n={o['n']} / {o['companies']} şirket; olay {o['events']} / "
              f"{o['event_companies']} şirket" + ("" if o["interpretable"]
                                                  else " (yorumlanmaz: olaylı şirket < 10)"))
        for r in o["auc"]:
            print(f"  AUC {r['measure']}: " + (
                f"{_f(r['auc'])} [{_f(r['ci_low'])}; {_f(r['ci_high'])}] (n={r['n']}, "
                f"olay={r['events']})" if r["status"] == "ok" else r["status"]))
        for d in o["delta_auc"]:
            print(f"  ΔAUC {d['a']} − {d['b']}: " + (
                f"{_f(d['delta_auc'])} [{_f(d['ci_low'])}; {_f(d['ci_high'])}]"
                if d["status"] == "ok" else d["status"]))
    c = res["censoring"]
    print(f"Sansür Q1: {c['q1']['censored']}/{c['q1']['n']} {c['q1']['reasons']}")
    print(f"Sansür Q3: {c['q3']['censored']}/{c['q3']['n']} {c['q3']['reasons']}")
    dec = result["decision"]
    print(f"Birincil karar: {dec['decision']} (basis_tested = {dec['basis_tested']})")
    if result.get("incomplete"):
        print("UYARI: veri eksik (alınamayan şirket var); bu çıktı ölçüm olarak kullanılmamalı.")
    print("Sonuçlar (Q1 kararı dışında) keşifseldir; p değeri yerine güven aralığı verilmiştir.")
    print(result["disclaimer"])


def report_errors(dataset: dict, stream=None) -> int:
    stream = stream or sys.stderr
    errors = (dataset.get("main") or {}).get("errors") or []
    if not errors:
        return 0
    print(f"UYARI: veri eksik; SEC'ten alınamayan şirket: {len(errors)}", file=stream)
    for e in errors:
        print(f"  {e['cik']}: {e['error']}", file=stream)
    return EXIT_INCOMPLETE


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="E3: TTM dayanaklı skorun look-ahead bias'sız "
                                            "doğrulanması (firma-çeyrek).")
    p.add_argument("--universe-in", help="Evren JSON'u (docs/olcumler/dogrulama-evren.json)")
    p.add_argument("--records-in", help="Toplanmış firma-çeyrek JSON'u (SEC'e gidilmez)")
    p.add_argument("--records-out", help="Toplanan firma-çeyrekleri bu JSON'a yaz")
    p.add_argument("--json", help="Sonuç metriklerini bu JSON'a yaz")
    p.add_argument("--limit", type=int, help="Deneme: evrenden en fazla N şirket")
    p.add_argument("--data-date", type=date.fromisoformat,
                   help="Veri tarihi (YYYY-AA-GG; sansür için; varsayılan bugün)")
    p.add_argument("--cache-dir", help="SEC disk önbelleği (varsayılan SEC_CACHE_DIR / "
                                       "backend/.sec_cache)")
    p.add_argument("--json-ttl", type=int, default=JSON_TTL_NO_EXPIRY,
                   help="submissions/companyfacts önbellek süresi, sn (varsayılan: süresiz; "
                        "§8 önbelleği yaşından bağımsız kullanılır)")
    p.add_argument("--n-boot", type=int, default=N_BOOT, help="Bootstrap tekrar sayısı")
    p.add_argument("--seed", type=int, default=SEED, help=f"Bootstrap tohumu (varsayılan {SEED})")
    return p


def main(argv: list[str] | None = None, *, client_factory=None) -> int:
    safe_stdio()
    args = build_parser().parse_args(argv)
    try:
        dataset = gather(args, client_factory=client_factory)
    except Exception as exc:  # noqa: BLE001 - yapılandırma / evren hatası
        print(f"Veri toplanamadı: {exc}", file=sys.stderr)
        return 2
    exit_code = report_errors(dataset)
    result = analyze_dataset(dataset, n_boot=args.n_boot, seed=args.seed)
    result["sec_requests"] = dataset.get("sec_requests")
    result["incomplete"] = bool(exit_code)
    limited = (dataset.get("universe") or {}).get("limit") is not None or args.limit is not None
    result["limited_run"] = limited
    # Veri eksikse veya --limit ile deneme çalıştırmasıysa (Sapma 12) karar kullanılmaz.
    result["decision"]["valid_for_decision"] = not exit_code and not limited
    print_summary(result)
    if args.json:
        write_json(args.json, result)
        print(f"JSON yazıldı: {args.json}")
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
