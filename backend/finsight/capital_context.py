"""Sermaye yapısı bağlam katmanı ve ``capital_return_low_equity`` kontrolü (sözleşme v1.16).

Tanımların ve eşiklerin tek kaynağı ön kayıttır: ``docs/dogrulama-plani-baglam.md`` §2–§4
(Q20 = 0,276: ``docs/olcumler/baglam-esik.json``, §5). Bu katman **skoru değiştirmez**; yalnızca
üç bağlam göstergesi verir ve bir bilgi uyarısı üretir (FR-11, NFR-06, NFR-07).

Göstergeler (yalnızca yıllık 10-K değerleri; TTM kullanılmaz, §3):
- ``equity_to_assets`` = özkaynak / toplam varlık (son mali yıl sonu),
- ``shareholder_distributions_3y_to_equity`` = son 3 mali yılın (geri alım + temettü) toplamı /
  son mali yıl sonu özkaynak. Herhangi bir yılın geri alım veya temettü kalemi eksikse ``None``
  (eksik 0 sayılmaz, bilinmiyor sayılır),
- ``interest_coverage`` = faaliyet kârı / faiz gideri (aynı mali yıl); faiz gideri ≤ 0 veya
  eksikse ``None`` ("sonsuz" yazılmaz).

Kontrol (§4): K0 SIC 6000–6999 değil; K1 0 < özkaynak/varlık < Q20; K2 dağıtım/özkaynak > 1,0
ve 3 yıl kümülatif net kâr > 0; K3 faiz karşılama ≥ 8,5. Girdilerden biri yoksa kontrol
``not_evaluated`` olur (neden ile), ``clear`` olmaz (§4 son paragraf).

Saf modüldür (ağ / veritabanı yok). Yatırım tavsiyesi değildir.
"""

from __future__ import annotations

import math
from datetime import date

from .ratios import MATCH_TOLERANCE_DAYS, REASON_EQUITY, match_period
from .xbrl import CONTEXT_METRICS, DERIVED_TAG, latest_annual_end, years_before

CHECK_CODE = "capital_return_low_equity"
SEVERITY = "info"

# Ön kayıt §4 / §5 (değiştirilmez; sonuç ne olursa olsun, §6).
EQUITY_TO_ASSETS_Q20 = 0.276  # docs/olcumler/baglam-esik.json "q20" ile aynı olmalı (test)
DISTRIBUTIONS_TO_EQUITY = 1.0
INTEREST_COVERAGE = 8.5  # Damodaran (Ocak 2026), büyük finansal olmayan şirketler, AAA alt sınırı
# K0: ön kayıttaki aralık. scoring.FINANCIAL_SIC_RANGE (6000–6799) bilinçli olarak AYRIDIR (§7).
CONTEXT_FINANCIAL_SIC_RANGE = (6000, 6999)
YEARS = 3

# Duyarlılık (yalnızca rapor, §6; uygulamayı değiştirmez).
SENSITIVITY_EQUITY_TO_ASSETS_Q10 = 0.200
SENSITIVITY_INTEREST_COVERAGE = 12.5  # Damodaran (2017) küçük şirket tablosu AAA sınırı

MESSAGE = ("Düşük özkaynak, hisse geri alımı ve temettü dağıtımından kaynaklanıyor olabilir. "
           "Faiz karşılama yüksek olduğundan kaldıraç göstergeleri bu durumda borç ödeme "
           "güçlüğü anlamına gelmeyebilir.")

UNIT_RATIO, UNIT_TIMES = "ratio", "times"

# Neden metinleri kapalı bir kümedir: arayüz bunları birebir eşleyip çevirir (EN). Yeni metin
# eklenirse arayüzün çeviri tablosu da güncellenmelidir.
REASON_NO_DATA = "veri yok"  # girdi kalemi / yıl eksik (eksik değer inputs'ta null)
REASON_NO_ANNUAL = REASON_NO_DATA
REASON_REFETCH = "yeni kalemler için veriler yeniden çekilmeli"
REASON_NO_INTEREST = "faiz gideri yok veya raporlanmadı"
REASON_ASSETS = "toplam varlık sıfır veya negatif; oran anlamlı değil"  # pratikte görülmez
REASON_FINANCIAL = "finansal sektörde değerlendirilmez"
REASON_NO_SIC = "sektör kodu (SIC) yok"
# Özkaynak ≤ 0: oran anlamsız; kontrol açısından negative_equity_profitable kapsamındadır.
REASON_NEGATIVE_EQUITY = REASON_EQUITY
# Veri eksikliği değil, kontrolün kapsamı dışı (açıklama metninde ayrı sayılır).
OUT_OF_SCOPE_REASONS = frozenset({REASON_FINANCIAL, REASON_EQUITY})
REASONS = frozenset({REASON_NO_DATA, REASON_REFETCH, REASON_NO_INTEREST, REASON_ASSETS,
                     REASON_FINANCIAL, REASON_EQUITY, REASON_NO_SIC})


def _num(value) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _as_date(value) -> date | None:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def _iso(value) -> str | None:
    d = _as_date(value)
    return d.isoformat() if d else None


def _by_end(facts: dict, metric: str) -> dict[date, dict]:
    out: dict[date, dict] = {}
    for item in facts.get(metric) or []:
        end = _as_date(item.get("period_end"))
        if end is not None:
            out[end] = item
    return out


def _at(facts: dict, metric: str, end: date) -> dict | None:
    """Kalemin ``end`` dönemindeki yıllık kaydı (±7 gün, oranlarla aynı kural)."""
    return match_period(_by_end(facts, metric), end, MATCH_TOLERANCE_DAYS)


def _value(item: dict | None) -> float | None:
    return _num(item.get("value")) if item else None


def _ref(item: dict, metric: str) -> dict:
    """Bir değerin kaynağı: başvuru (form, accession, filed) + kalem, dönem, etiket (NFR-06)."""
    tag = item.get("tag")
    derived = tag == DERIVED_TAG
    return {"metric": metric, "period_end": _iso(item.get("period_end")),
            "xbrl_tag": DERIVED_TAG if derived else (f"us-gaap:{tag}" if tag else None),
            "form": item.get("form"), "accession_no": item.get("accession_no"),
            "filed": _iso(item.get("filed") or item.get("filing_date")),
            "derived_from": list(item.get("derived_from") or []) if derived else None}


def filing_folder_url(cik, accession_no: str | None) -> str | None:
    """Başvuru klasörü (views.filing_folder_url ile aynı biçim); CIK yoksa None."""
    if cik is None or not accession_no:
        return None
    try:
        cik_int = int(str(cik).strip())
    except ValueError:
        return None
    return f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{accession_no.replace('-', '')}/"


def _sources(refs: list[dict], cik=None) -> list[dict]:
    """Kullanılan 10-K başvuruları (sözleşme: {form, accession_no, filed, url}); her başvuruda
    ondan okunan değerler ``items`` [{metric, period_end, xbrl_tag, derived_from}] olarak."""
    by_acc: dict[str, dict] = {}
    for ref in refs:
        acc = ref.get("accession_no")
        if not acc:
            continue
        src = by_acc.setdefault(acc, {"form": ref["form"], "accession_no": acc,
                                      "filed": ref["filed"], "url": filing_folder_url(cik, acc),
                                      "items": []})
        src["items"].append({k: ref[k] for k in ("metric", "period_end", "xbrl_tag",
                                                 "derived_from")})
    for src in by_acc.values():
        src["items"].sort(key=lambda i: (i["metric"], i["period_end"] or ""))
    return sorted(by_acc.values(), key=lambda s: (s["filed"] or "", s["accession_no"]))


def is_context_financial_sic(sic) -> bool | None:
    """K0: SIC 6000–6999 mi? SIC yok / okunamıyorsa None."""
    try:
        code = int(str(sic).strip())
    except (TypeError, ValueError):
        return None
    if code <= 0:
        return None
    lo, hi = CONTEXT_FINANCIAL_SIC_RANGE
    return lo <= code <= hi


def _year_ends(e_a: date) -> list[date]:
    """Son 3 mali yılın hedef dönem sonları, eskiden yeniye (52–53 haftalık yıllar ±7 günle
    eşleşir)."""
    return [years_before(e_a, k) for k in range(YEARS - 1, -1, -1)]


def _indicator(key: str, unit: str, value: float | None, reason: str | None,
               inputs: dict, years: list[str] | None = None) -> dict:
    out = {"key": key, "value": value if reason is None else None, "unit": unit,
           "reason": reason, "inputs": inputs}
    if years is not None:
        out["years"] = years
    return out


def build_context(facts: dict[str, list[dict]] | None, cik=None,
                  reported: dict | None = None) -> dict:
    """Üç bağlam göstergesi (sözleşme v1.16 ``reliability.context``). Saf, deterministik.

    reported: ``xbrl.context_items_reported`` çıktısı (çekim anında şirket kaydına yazılır;
    None = v1.16 öncesi çekim / bilinmiyor). Ön kayıt §7 düzeltmesi: geri alım veya temettü
    şirketin companyfacts geçmişinde HİÇ raporlanmamışsa (``reported[m] is False``) pencere
    boyunca 0 sayılır ve ``inputs.not_reported`` listesinde işaretlenir; kalem bazı yıllarda
    raporlanmış ama pencerenin bir yılında yoksa değer bilinmiyor (None) kalır.

    facts: yıllık seri (``xbrl.extract_all`` / ``repository.load_facts``). Dönüşte ayrıca
    ``cumulative_net_income_3y`` (K2'nin ikinci koşulu; eksik yıl varsa None) bulunur.
    """
    facts = facts or {}
    e_a = _as_date(latest_annual_end(facts))
    thresholds = {"equity_to_assets_q20": EQUITY_TO_ASSETS_Q20,
                  "distributions_to_equity": DISTRIBUTIONS_TO_EQUITY,
                  "interest_coverage": INTEREST_COVERAGE}
    if e_a is None:
        return {"as_of_period": None,
                "indicators": [
                    _indicator("equity_to_assets", UNIT_RATIO, None, REASON_NO_ANNUAL,
                               {"stockholders_equity": None, "total_assets": None}),
                    _indicator("shareholder_distributions_3y_to_equity", UNIT_TIMES, None,
                               REASON_NO_ANNUAL,
                               {"share_repurchases": [None] * YEARS,
                                "dividends_paid": [None] * YEARS,
                                "stockholders_equity": None}, []),
                    _indicator("interest_coverage", UNIT_TIMES, None, REASON_NO_ANNUAL,
                               {"operating_income": None, "interest_expense": None})],
                "thresholds": thresholds, "cumulative_net_income_3y": None, "sources": []}

    used: dict[tuple, dict] = {}

    def take(metric: str, end: date) -> dict | None:
        item = _at(facts, metric, end)
        if item is not None:
            used.setdefault((metric, _iso(item.get("period_end"))), _ref(item, metric))
        return item

    # v1.16 öncesi çekim: raporlama bilgisi yok ve kayıt bu kalemleri hiç taşımıyor.
    legacy = reported is None and not any(facts.get(m) for m in CONTEXT_METRICS)
    # Ön kayıt §7: geçmişte hiç raporlanmamış dağıtım kalemi (yalnızca bilgi kesinse).
    never = [m for m in ("share_repurchases", "dividends_paid")
             if isinstance(reported, dict) and reported.get(m) is False and not facts.get(m)]

    # equity_to_assets
    equity_item, assets_item = take("stockholders_equity", e_a), take("total_assets", e_a)
    equity, assets = _value(equity_item), _value(assets_item)
    if equity is None or assets is None:
        eta, eta_reason = None, REASON_NO_DATA
    elif assets <= 0:
        eta, eta_reason = None, REASON_ASSETS
    else:
        eta, eta_reason = equity / assets, None
    eta_ind = _indicator("equity_to_assets", UNIT_RATIO, eta, eta_reason,
                         {"stockholders_equity": equity, "total_assets": assets})

    # shareholder_distributions_3y_to_equity
    ends = _year_ends(e_a)
    repurchases: list[float | None] = []
    dividends: list[float | None] = []
    net_incomes: list[float | None] = []
    years: list[str] = []
    gaps = False
    for end in ends:
        rep_item, div_item = take("share_repurchases", end), take("dividends_paid", end)
        ni_item = take("net_income", end)
        rep, div = _value(rep_item), _value(div_item)
        if "share_repurchases" in never:
            rep = 0.0  # hiç raporlanmamış → 0 sayıldı (inputs.not_reported)
        if "dividends_paid" in never:
            div = 0.0
        repurchases.append(rep)
        dividends.append(div)
        net_incomes.append(_value(ni_item))
        anchor = next((i for i in (ni_item, rep_item, div_item) if i is not None), None)
        label = _iso(anchor.get("period_end")) if anchor else end.isoformat()
        years.append(label)
        gaps = gaps or rep is None or div is None  # eksik yıl: bilinmiyor, 0 sayılmaz
    if equity is None:
        dist, dist_reason = None, REASON_NO_DATA
    elif equity <= 0:
        dist, dist_reason = None, REASON_EQUITY
    elif legacy:
        dist, dist_reason = None, REASON_REFETCH
    elif gaps:
        dist, dist_reason = None, REASON_NO_DATA
    else:
        dist, dist_reason = (sum(repurchases) + sum(dividends)) / equity, None
    dist_inputs = {"share_repurchases": repurchases, "dividends_paid": dividends,
                   "stockholders_equity": equity}
    if never:
        dist_inputs["not_reported"] = never
    dist_ind = _indicator("shareholder_distributions_3y_to_equity", UNIT_TIMES, dist,
                          dist_reason, dist_inputs, years)

    # interest_coverage
    op = _value(take("operating_income", e_a))
    interest = _value(take("interest_expense", e_a))
    if interest is None or interest <= 0:
        cov, cov_reason = None, (REASON_REFETCH if legacy and interest is None
                                 else REASON_NO_INTEREST)
    elif op is None:
        cov, cov_reason = None, REASON_NO_DATA
    else:
        cov, cov_reason = op / interest, None
    cov_ind = _indicator("interest_coverage", UNIT_TIMES, cov, cov_reason,
                         {"operating_income": op, "interest_expense": interest})

    cum_ni = sum(net_incomes) if all(v is not None for v in net_incomes) else None
    sources = _sources(list(used.values()), cik)
    return {"as_of_period": e_a.isoformat(), "indicators": [eta_ind, dist_ind, cov_ind],
            "thresholds": thresholds, "cumulative_net_income_3y": cum_ni,
            "sources": sources}


def _indicator_value(context: dict, key: str) -> float | None:
    for ind in context.get("indicators") or []:
        if ind.get("key") == key:
            return _num(ind.get("value"))
    return None


def _indicator_reason(context: dict, key: str) -> str | None:
    for ind in context.get("indicators") or []:
        if ind.get("key") == key:
            return ind.get("reason")
    return None


def conditions(context: dict, *, q: float = EQUITY_TO_ASSETS_Q20,
               coverage_min: float = INTEREST_COVERAGE) -> dict:
    """K1–K3 (K0 hariç) koşul sonuçları; girdisi olmayan koşul None. ``q`` / ``coverage_min``
    yalnızca duyarlılık raporu için değiştirilir (uygulama sabitleri kullanır)."""
    eta = _indicator_value(context, "equity_to_assets")
    dist = _indicator_value(context, "shareholder_distributions_3y_to_equity")
    cov = _indicator_value(context, "interest_coverage")
    cum = _num(context.get("cumulative_net_income_3y"))
    k1 = None if eta is None else (0 < eta < q)
    k2 = None if dist is None or cum is None else (dist > DISTRIBUTIONS_TO_EQUITY and cum > 0)
    k3 = None if cov is None else cov >= coverage_min
    return {"K1": k1, "K2": k2, "K3": k3}


def evaluate_check(context: dict, sic, *, q: float = EQUITY_TO_ASSETS_Q20,
                   coverage_min: float = INTEREST_COVERAGE) -> dict:
    """``capital_return_low_equity`` durumu: {status, reason, conditions}.

    Sıra: K0 (SIC yok / finansal sektör) → özkaynak ≤ 0 → girdi eksik → K1–K3. Girdilerden biri
    yoksa ``not_evaluated`` (ön kayıt §4: ``clear`` olmaz)."""
    fin = is_context_financial_sic(sic)
    if fin is None:
        return {"status": "not_evaluated", "reason": REASON_NO_SIC, "conditions": None}
    if fin:
        return {"status": "not_evaluated", "reason": REASON_FINANCIAL, "conditions": None}
    equity = None
    for ind in context.get("indicators") or []:
        if ind.get("key") == "equity_to_assets":
            equity = _num((ind.get("inputs") or {}).get("stockholders_equity"))
    if equity is not None and equity <= 0:
        return {"status": "not_evaluated", "reason": REASON_NEGATIVE_EQUITY, "conditions": None}
    # Girdi eksik: neden, değeri olmayan ilk göstergenin nedenidir (kapalı küme); hepsi varsa
    # ve yalnızca 3 yıllık net kâr eksikse "veri yok".
    reasons = [_indicator_reason(context, key) or REASON_NO_DATA
               for key in ("equity_to_assets", "shareholder_distributions_3y_to_equity",
                           "interest_coverage") if _indicator_value(context, key) is None]
    if _num(context.get("cumulative_net_income_3y")) is None:
        reasons.append(REASON_NO_DATA)
    if reasons:
        reason = REASON_REFETCH if REASON_REFETCH in reasons else reasons[0]
        return {"status": "not_evaluated", "reason": reason, "conditions": None}
    conds = conditions(context, q=q, coverage_min=coverage_min)
    fired = all(conds.values())
    return {"status": "triggered" if fired else "clear", "reason": None, "conditions": conds}


def caveat_evidence(context: dict) -> dict:
    """Tetiklenen uyarının kanıtı: üç gösterge, 3 yıl kümülatif net kâr ve eşikler."""
    return {"equity_to_assets": _indicator_value(context, "equity_to_assets"),
            "shareholder_distributions_3y_to_equity":
                _indicator_value(context, "shareholder_distributions_3y_to_equity"),
            "interest_coverage": _indicator_value(context, "interest_coverage"),
            "cumulative_net_income_3y": _num(context.get("cumulative_net_income_3y")),
            "thresholds": dict(context.get("thresholds") or {})}


def caveat_source(context: dict) -> dict | None:
    """Uyarının kaynak başvurusu: son dönem özkaynak kaydının 10-K'sı. Değerlerle aynı kural:
    dönem sonu ``as_of_period``'a ±7 gün (en yakın kayıt; NFR-06)."""
    as_of = _as_date(context.get("as_of_period"))
    if as_of is None:
        return None
    best = None
    for src in context.get("sources") or []:
        for i in src.get("items") or []:
            end = _as_date(i.get("period_end"))
            if i.get("metric") != "stockholders_equity" or end is None                     or not src.get("accession_no"):
                continue
            gap = abs((end - as_of).days)
            if gap <= MATCH_TOLERANCE_DAYS and (best is None or gap < best[0]):
                best = (gap, src)
    if best is None:
        return None
    src = best[1]
    return {"form": src.get("form"), "accession_no": src["accession_no"],
            "filing_date": src.get("filed")}


def public_context(context: dict) -> dict:
    """API'de görünen ``reliability.context`` (sözleşme v1.16 şekli + ek kanıt alanı)."""
    return {"as_of_period": context.get("as_of_period"),
            "indicators": context.get("indicators") or [],
            "thresholds": context.get("thresholds") or {},
            "cumulative_net_income_3y": context.get("cumulative_net_income_3y"),
            "sources": context.get("sources") or []}
