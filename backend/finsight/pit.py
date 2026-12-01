"""Zaman noktası (point-in-time, PIT) görünümü — look-ahead bias önlemi (FR-11; NFR-06).

Skor doğrulama planı (``docs/dogrulama-plani.md`` §1) için saf fonksiyonlar. Ağ, veritabanı
yoktur; girdi SEC companyfacts JSON'udur.

- ``filter_companyfacts(cf, as_of)``: yalnızca ``filed ≤ as_of`` kayıtları bırakır. Böylece
  sonradan yayımlanan ve yeniden düzenlenen (restated) değerler o tarihin hesabına sızmaz.
- ``observation_points(cf)``: her mali yıl için gözlem noktası ``t_FY`` = o yılın 10-K'sının
  başvuru tarihi (temel kalemlerin ``filed`` alanı).
- ``financial_score_at(cf, as_of)``: PIT görünümde üretimdeki ``xbrl.extract_all`` +
  ``ratios.compute_ratios`` + ``scoring.compute_score`` (metin sinyalleri yok, yıllık dayanak).
- ``extra_items(cf_pit, fy_end)``: yalnızca doğrulama için okunan ek etiketler (birikmiş
  kârlar, toplam uzun vadeli borç, adi hisse ihracı). Üretimdeki ``xbrl.METRICS`` DEĞİŞMEZ.

t_FY kuralı (10-K/A dahil):
  Her yıllık başvurunun (accession) "rapor dönemi", o başvurudaki temel kalem kayıtlarının
  (gelir, net kâr, toplam varlık; 10-K/10-K/A, süreli kalemde 330–400 gün) en son ``end``
  tarihidir. Karşılaştırma sütunları (önceki yıl) bu yüzden rapor dönemini belirlemez.
  Rapor dönemleri birbirine 30 günden yakınsa aynı mali yıldır (52–53 haftalık yıl).
  ``t_FY`` = o mali yılı rapor eden ORİJİNAL 10-K başvurularının en erken ``filed`` tarihi.
  Yalnızca 10-K/A varsa (orijinal 10-K'da XBRL yok) en erken 10-K/A'nın tarihi kullanılır ve
  ``amendment_only = True`` işaretlenir. Sonradan gelen 10-K/A (düzeltme) ``t_FY``'yi
  değiştirmez ve ``filed ≤ t_FY`` süzgeci sayesinde o tarihteki görünüme de girmez.

"İlk raporlanan" değer: FY+1 sonuçları FY+1'in kendi ``t_{FY+1}`` görünümünden okunur; bu
görünümde FY+1 dönemi için yalnızca FY+1 10-K'sı (ve varsa aynı gün veya önceki başvurular)
bulunur, sonraki yılların karşılaştırma sütunundaki yeniden düzenlenmiş değerler bulunmaz.
"""

from __future__ import annotations

from datetime import date

from .ratios import compute_ratios, is_prior_fiscal_year, match_period, select_periods
from .scoring import compute_score
from .xbrl import (
    ANNUAL_FORMS,
    METRICS,
    _extract_tags,
    _is_annual_duration,
    _near,
    extract_all,
)

SAME_FY_DAYS = 30  # rapor dönemleri bundan yakınsa aynı mali yıl (ratios.select_periods ile aynı)
BASE_METRICS = ("revenue", "net_income", "total_assets")
# Mali yıl adı (Compustat "fyear" kuralı): dönem sonu Haziran veya sonrasıysa o yıl, Ocak–Mayıs
# arasındaysa bir önceki yıl (ör. 31 Ocak 2017'de biten perakendeci yılı = FY2016).
FY_NAME_FIRST_MONTH = 6

# --- Ek etiketler (yalnızca doğrulama; dogrulama-plani.md §3) ---------------------------------
RETAINED_EARNINGS_TAGS = ["RetainedEarningsAccumulatedDeficit"]
# Toplam uzun vadeli borç (kısa vadeye geçen kısım dahil) önce; yoksa uzun vadeli kısım.
LONG_TERM_DEBT_TAGS = ["LongTermDebt", "LongTermDebtNoncurrent"]
# Yıl içinde adi hisse ihracından nakit girişi (nakit akış tablosu, süreli).
EQUITY_ISSUANCE_TAGS = ["ProceedsFromIssuanceOfCommonStock"]

REASON_NO_PERIOD = "PIT görünümde mali yıl verisi yok"
REASON_PERIOD_MISMATCH = "PIT görünümün son dönemi gözlem yılının dönem sonu değil"


def _filed(fact: dict) -> date | None:
    try:
        return date.fromisoformat(fact["filed"])
    except (KeyError, TypeError, ValueError):
        return None


def filter_companyfacts(cf: dict, as_of: date) -> dict:
    """companyfacts'in ``as_of`` tarihindeki görünümü: yalnızca ``filed ≤ as_of`` kayıtları.

    Tüm taksonomiler (us-gaap, dei, …) süzülür; yapı korunur, girdi DEĞİŞTİRİLMEZ (yeni sözlük
    döner, kayıt sözlükleri paylaşılır ama değiştirilmez). Hiç kaydı kalmayan birim ve etiketler
    çıkarılır. ``filed`` alanı okunamayan kayıt dışlanır (tarihi bilinmeyen veri sızmasın).
    """
    out = {k: v for k, v in cf.items() if k != "facts"}
    facts_out: dict = {}
    for taxonomy, tags in (cf.get("facts") or {}).items():
        tax_out: dict = {}
        for tag, body in (tags or {}).items():
            units_out = {}
            for unit, facts in (body.get("units") or {}).items():
                kept = [f for f in facts if (d := _filed(f)) is not None and d <= as_of]
                if kept:
                    units_out[unit] = kept
            if units_out:
                tax_out[tag] = {**{k: v for k, v in body.items() if k != "units"},
                                "units": units_out}
        facts_out[taxonomy] = tax_out
    out["facts"] = facts_out
    return out


def fiscal_year_name(period_end: date) -> int:
    """Mali yıl adı (Compustat kuralı, ``FY_NAME_FIRST_MONTH``)."""
    return period_end.year if period_end.month >= FY_NAME_FIRST_MONTH else period_end.year - 1


def _base_annual_facts(cf: dict) -> list[dict]:
    us_gaap = (cf.get("facts") or {}).get("us-gaap") or {}
    out = []
    for metric in BASE_METRICS:
        tags, is_instant = METRICS[metric]
        for tag in tags:
            for f in us_gaap.get(tag, {}).get("units", {}).get("USD", []):
                if f.get("form") not in ANNUAL_FORMS or not f.get("end") or not f.get("accn"):
                    continue
                if is_instant and f.get("start"):
                    continue
                if not is_instant and not _is_annual_duration(f):
                    continue
                if _filed(f) is None:
                    continue
                out.append(f)
    return out


def observation_points(cf: dict) -> list[dict]:
    """Her mali yıl için gözlem noktası (eskiden yeniye).

    Dönüş: [{"fiscal_year", "period_end", "t_fy", "accession_no", "form", "amendment_only"}].
    Kural modül belgesinde ("t_FY kuralı").
    """
    by_accn: dict[str, dict] = {}
    for f in _base_annual_facts(cf):
        end = date.fromisoformat(f["end"])
        rec = by_accn.setdefault(f["accn"], {"end": end, "filed": _filed(f), "form": f["form"]})
        if end > rec["end"]:
            rec["end"] = end
        if _filed(f) < rec["filed"]:
            rec["filed"] = _filed(f)
    # Rapor dönemlerini mali yıllara grupla (30 günden yakın → aynı yıl; en son tarih tutulur).
    groups: list[dict] = []
    for accn, rec in sorted(by_accn.items(), key=lambda kv: (kv[1]["end"], kv[0])):
        if groups and (rec["end"] - groups[-1]["period_end"]).days < SAME_FY_DAYS:
            groups[-1]["period_end"] = rec["end"]
            groups[-1]["members"].append((accn, rec))
        else:
            groups.append({"period_end": rec["end"], "members": [(accn, rec)]})
    points = []
    for g in groups:
        originals = [(a, r) for a, r in g["members"] if r["form"] == "10-K"]
        pool = originals or g["members"]
        accn, rec = min(pool, key=lambda ar: (ar[1]["filed"], ar[0]))
        points.append({"fiscal_year": fiscal_year_name(g["period_end"]),
                       "period_end": g["period_end"], "t_fy": rec["filed"],
                       "accession_no": accn, "form": rec["form"],
                       "amendment_only": not originals})
    return points


def _ratio_values(ratios: dict, end: date | None) -> tuple[dict, dict]:
    values, reasons = {}, {}
    for r in ratios.get("ratios", []):
        for v in r.get("values", []):
            if v["period_end"] == end:
                values[r["key"]] = v["value"]
                reasons[r["key"]] = v["reason"]
    return values, reasons


def financial_score_at(cf: dict, as_of: date, fy_end: date | None = None, *,
                       cf_pit: dict | None = None) -> dict:
    """``as_of`` tarihindeki PIT görünümde FinSight finansal skoru (metin bileşenleri hariç).

    Üretimle aynı zincir: ``extract_all(years=4)`` → ``compute_ratios(periods=3)`` →
    ``compute_score(text_signals=None)``; dinamik (TTM) seri verilmez, dayanak yıllıktır.
    fy_end verilirse görünümün son dönemi ondan ±7 günden uzaksa skor kullanılmaz (``reason``).
    cf_pit: önceden süzülmüş görünüm (tekrar süzmemek için; verilirse ``cf`` kullanılmaz).

    Dönüş: {"as_of", "period_end", "total", "band", "coverage", "used_weight",
    "missing_components", "ratios": {key: değer}, "ratio_reasons", "facts", "score", "reason"}.
    """
    view = cf_pit if cf_pit is not None else filter_companyfacts(cf, as_of)
    facts = extract_all(view, years=4)
    ratios = compute_ratios(facts, periods=3)
    score = compute_score(ratios, facts, None)
    periods = ratios.get("periods") or []
    period_end = periods[-1] if periods else None
    values, reasons = _ratio_values(ratios, period_end)
    reason = None
    if period_end is None:
        reason = REASON_NO_PERIOD
    elif fy_end is not None and not _near(period_end, fy_end):
        reason = REASON_PERIOD_MISMATCH
    usable = reason is None
    return {
        "as_of": as_of,
        "period_end": period_end,
        "total": score["total"] if usable else None,
        "band": score["band"] if usable else None,
        "coverage": score.get("coverage") if usable else None,
        "used_weight": score.get("used_weight"),
        "missing_components": score.get("missing_components"),
        "ratios": values if usable else {},
        "ratio_reasons": reasons,
        "facts": facts,
        "score": score,
        "reason": reason,
    }


# --------------------------------------------------------------------------- kalem erişimi


def item_at(facts: dict, metric: str, end: date | None) -> dict | None:
    """``extract_all`` serisinde ``end`` dönemine ait kayıt (±7 gün, oranlarla aynı kural)."""
    if end is None:
        return None
    return match_period({i["period_end"]: i for i in facts.get(metric) or []}, end)


def prior_period_end(facts: dict, end: date | None) -> date | None:
    """``end``'den bir önceki mali yıl sonu (330–400 gün önce; gelir ∪ net kâr ∪ varlık)."""
    if end is None:
        return None
    prior = [e for e in select_periods(facts, 0) if is_prior_fiscal_year(e, end)]
    return max(prior) if prior else None


def value_at(facts: dict, metric: str, end: date | None) -> float | None:
    item = item_at(facts, metric, end)
    return float(item["value"]) if item is not None else None


def _tag_item(cf_pit: dict, metric: str, tags: list[str], is_instant: bool, unit: str,
              fy_end: date) -> dict | None:
    series = _extract_tags(cf_pit, metric, tags, is_instant, unit)
    return match_period({i["period_end"]: i for i in series}, fy_end)


def extra_items(cf_pit: dict, fy_end: date) -> dict[str, dict | None]:
    """Doğrulama için ek kalemler (``fy_end`` dönemi; üretim seçim kurallarıyla).

    - ``retained_earnings``: RetainedEarningsAccumulatedDeficit (anlık).
    - ``long_term_debt``: LongTermDebt (toplam, kısa vadeye geçen kısım dahil), yoksa
      LongTermDebtNoncurrent (anlık; xbrl birincil etiket kuralı).
    - ``equity_issuance``: ProceedsFromIssuanceOfCommonStock (süreli, 330–400 gün; Piotroski
      EQ_OFFER). Etiket o yıl yoksa None — "ihraç yok" (0) sayılmaz.
    Aynı dönemde en son ``filed``; dönem eşleme ±7 gün (``ratios.match_period``). Bulunamazsa
    None. Plan: docs/dogrulama-plani.md §3 (araştırmacı düzeltmesi, "Sapmalar").
    """
    return {
        "retained_earnings": _tag_item(cf_pit, "retained_earnings", RETAINED_EARNINGS_TAGS,
                                       True, "USD", fy_end),
        "long_term_debt": _tag_item(cf_pit, "long_term_debt", LONG_TERM_DEBT_TAGS, True,
                                    "USD", fy_end),
        "equity_issuance": _tag_item(cf_pit, "equity_issuance", EQUITY_ISSUANCE_TAGS, False,
                                     "USD", fy_end),
    }
