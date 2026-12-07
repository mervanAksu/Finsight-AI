"""v1.16 sermaye yapısı bağlam katmanı ve ``capital_return_low_equity`` (FR-03, FR-11, NFR-06,
NFR-07).

Ön kayıt: ``docs/dogrulama-plani-baglam.md`` §2–§4 (tanımların ve eşiklerin tek kaynağı);
sözleşme: ``docs/api-contract.md`` "v1.16". Kabul ölçütleri 1–3: sınır değerler, ``None``
girdiler, eksik yıl, negatif işaretli nakit çıkışı, faiz gideri 0, finansal SIC 6800,
özkaynak ≤ 0, 3 yıl kümülatif net kâr ≤ 0, 11 kod sırası, eski kayıt, skor değişmezliği.

Saf testler ağsızdır; veritabanı / API testleri ``importorskip`` ile atlanabilir. Sentetik
şirketler gerçek şirket değildir ("Example Corp").
"""

import copy
import json
from datetime import date
from pathlib import Path

import pytest
from conftest import load

from finsight import capital_context as cc
from finsight import reliability as rel
from finsight.ratios import compute_ratios
from finsight.scoring import FINANCIAL_SIC_RANGE, compute_score
from finsight.views import export_rows, facts_view, json_safe, score_view
from finsight.xbrl import (
    CONTEXT_METRICS,
    METRICS,
    TTM_METRICS,
    build_dynamic,
    context_items_reported,
    dynamic_from_companyfacts,
    extract_all,
    extract_annual,
    extract_quarterly,
    extract_ttm,
)

REPO = Path(__file__).resolve().parents[2]
THRESHOLD_JSON = REPO / "docs" / "olcumler" / "baglam-esik.json"

ENDS = (date(2023, 12, 31), date(2024, 12, 31), date(2025, 12, 31))
ACCS = ("0000000009-24-000001", "0000000009-25-000001", "0000000009-26-000001")
SIGNALS = {"mdna_net_tone": None, "risk_net_tone": None, "risk_added": None}
SIC = "7372"


def fact(metric, end, value, acc, tag="Test", filed=None, form="10-K"):
    return {"metric": metric, "tag": tag, "period_start": None, "period_end": end,
            "value": value, "unit": "USD", "accession_no": acc, "form": form,
            "filed": filed or date(end.year + 1, 2, 1), "fy": end.year + 1, "fp": "FY",
            "derived_from": None}


def series(metric, values, ends=ENDS):
    """Eskiden yeniye değerler; None olan yıl kaydı YAZILMAZ (eksik ≠ 0)."""
    return [fact(metric, e, v, a) for e, v, a in zip(ends, values, ACCS) if v is not None]


def company(*, equity=500, assets=2000, rep=(200, 200, 200), div=(50, 50, 50),
            ni=(100, 100, 100), op=125, interest=10, ends=ENDS, with_context=True):
    """Tetiklenen varsayılan: e/a 0,25; dağıtım 750/500 = 1,5; karşılama 12,5; Σ net kâr 300."""
    last = {"revenue": 1000, "gross_profit": 400, "operating_income": op,
            "operating_cash_flow": 120, "capex": 40, "total_assets": assets,
            "current_assets": 500, "current_liabilities": 400,
            "total_liabilities": None if equity is None or assets is None else assets - equity,
            "stockholders_equity": equity}
    out = {m: series(m, [None, None, v], ends) for m, v in last.items() if v is not None}
    out["net_income"] = series("net_income", ni, ends)
    if with_context:
        out["share_repurchases"] = series("share_repurchases", rep, ends)
        out["dividends_paid"] = series("dividends_paid", div, ends)
        out["interest_expense"] = series("interest_expense", [None, None, interest], ends)
    return {m: s for m, s in out.items() if s}


def ind(context, key):
    return next(i for i in context["indicators"] if i["key"] == key)


def check(facts, sic=SIC, reported=None):
    return cc.evaluate_check(cc.build_context(facts, reported=reported), sic)


def assess(facts, sic=SIC, samples=200, dynamic=None):
    ratios = compute_ratios(facts, periods=3, dynamic=dynamic)
    score = compute_score(ratios, facts, SIGNALS, dynamic=dynamic)
    return score, rel.assess(score, ratios, facts, SIGNALS, dynamic, sic, samples=samples)


# --------------------------------------------------------------------------- sabitler


def test_q20_constant_matches_threshold_json():
    """Ön kayıt §5: Q20 çalışma zamanında okunmaz; sabit JSON'daki değerle aynı olmalı."""
    data = json.loads(THRESHOLD_JSON.read_text(encoding="utf-8"))
    assert cc.EQUITY_TO_ASSETS_Q20 == data["q20"] == 0.276
    assert cc.SENSITIVITY_EQUITY_TO_ASSETS_Q10 == data["q10"] == 0.2
    assert cc.DISTRIBUTIONS_TO_EQUITY == 1.0 and cc.INTEREST_COVERAGE == 8.5
    assert cc.SENSITIVITY_INTEREST_COVERAGE == 12.5


def test_k0_range_is_separate_from_scoring_financial_range():
    """K0 6000–6999; scoring.FINANCIAL_SIC_RANGE (6000–6799) değişmez (ön kayıt §7)."""
    from finsight.context_threshold import CONTEXT_FINANCIAL_SIC_RANGE

    assert cc.CONTEXT_FINANCIAL_SIC_RANGE == CONTEXT_FINANCIAL_SIC_RANGE == (6000, 6999)
    assert FINANCIAL_SIC_RANGE == (6000, 6799)


# --------------------------------------------------------------------------- XBRL kalemleri


def _cf_with(tags: dict[str, list[tuple]], base: dict | None = None) -> dict:
    """tags: etiket → [(start, end, val, form, filed, accn)]."""
    cf = copy.deepcopy(base) if base is not None else {"facts": {"us-gaap": {}}}
    g = cf["facts"]["us-gaap"]
    for tag, rows in tags.items():
        g.setdefault(tag, {"units": {"USD": []}})
        for start, end, val, form, filed, accn in rows:
            g[tag]["units"]["USD"].append({"start": start, "end": end, "val": val,
                                           "accn": accn, "fy": int(filed[:4]), "fp": "FY",
                                           "form": form, "filed": filed})
    return cf


def _fy(year, val, form="10-K", filed=None, accn=None):
    return (f"{year - 1}-07-01", f"{year}-06-30", val, form, filed or f"{year}-08-01",
            accn or f"0000000002-{year % 100:02d}-000040")


def test_metrics_order_and_tags_from_preregistration():
    """Ön kayıt §2 okuma sırası birebir; yalnızca süreli (yıllık) kalemler."""
    assert METRICS["share_repurchases"] == (
        ["PaymentsForRepurchaseOfCommonStock", "PaymentsForRepurchaseOfEquity"], False)
    assert METRICS["dividends_paid"] == (
        ["PaymentsOfDividendsCommonStock", "PaymentsOfDividends"], False)
    assert METRICS["interest_expense"] == (
        ["InterestExpenseNonoperating", "InterestExpense", "InterestExpenseDebt"], False)
    assert "InterestPaidNet" not in {t for tags, _ in METRICS.values() for t in tags}
    assert CONTEXT_METRICS == ("share_repurchases", "dividends_paid", "interest_expense")
    assert not set(CONTEXT_METRICS) & set(TTM_METRICS)


def test_first_found_tag_wins_and_values_are_not_summed():
    cf = _cf_with({"PaymentsForRepurchaseOfCommonStock": [_fy(2025, 300)],
                   "PaymentsForRepurchaseOfEquity": [_fy(2025, 350), _fy(2024, 200)],
                   "InterestExpenseNonoperating": [_fy(2025, 40)],
                   "InterestExpense": [_fy(2025, 45)],
                   "InterestExpenseDebt": [_fy(2025, 38), _fy(2024, 30)]})
    rep = extract_annual(cf, "share_repurchases", years=0)
    # Aynı dönemde öncelikli etiket; birincilde olmayan yıl için sıradaki etikete düşülür.
    assert [(i["period_end"].year, i["value"], i["tag"]) for i in rep] == [
        (2024, 200, "PaymentsForRepurchaseOfEquity"),
        (2025, 300, "PaymentsForRepurchaseOfCommonStock")]
    interest = extract_annual(cf, "interest_expense", years=0)
    assert interest[-1]["value"] == 40 and interest[-1]["tag"] == "InterestExpenseNonoperating"


def test_first_found_tag_per_period_not_primary_tag_rule():
    """İnceleme 2 (ön kayıt §2): her dönemde okuma sırasıyla ilk bulunan etiket. Birincil etiket
    kuralı (en son dönemi olan etiket önce) FY24 için Equity=130 seçerdi; doğru 110."""
    cf = _cf_with({"PaymentsForRepurchaseOfCommonStock": [_fy(2023, 100), _fy(2024, 110)],
                   "PaymentsForRepurchaseOfEquity": [_fy(2024, 130), _fy(2025, 140)]})
    rep = extract_annual(cf, "share_repurchases", years=0)
    assert [(i["period_end"].year, i["value"], i["tag"]) for i in rep] == [
        (2023, 100, "PaymentsForRepurchaseOfCommonStock"),
        (2024, 110, "PaymentsForRepurchaseOfCommonStock"),
        (2025, 140, "PaymentsForRepurchaseOfEquity")]
    # Skor kalemlerinde birincil etiket kuralı DEĞİŞMEDİ (aynı desen, gelir etiketleriyle)
    cf2 = _cf_with({"RevenueFromContractWithCustomerExcludingAssessedTax": [
        _fy(2023, 100), _fy(2024, 110)], "Revenues": [_fy(2024, 130), _fy(2025, 140)]})
    rev = extract_annual(cf2, "revenue", years=0)
    assert [(i["period_end"].year, i["value"]) for i in rev] == [(2023, 100), (2024, 130),
                                                                (2025, 140)]


def test_negative_signed_outflow_is_absolute():
    cf = _cf_with({"PaymentsOfDividends": [_fy(2025, -75)],
                   "PaymentsForRepurchaseOfCommonStock": [_fy(2025, -1)],
                   "InterestExpense": [_fy(2025, -10)]})
    assert extract_annual(cf, "dividends_paid")[-1]["value"] == 75
    assert extract_annual(cf, "share_repurchases")[-1]["value"] == 1
    # Faiz gideri mutlak değere ÇEVRİLMEZ (ön kayıt §3: faiz gideri ≤ 0 → None)
    assert extract_annual(cf, "interest_expense")[-1]["value"] == -10


def test_negative_interest_expense_gives_none_and_not_evaluated():
    """İnceleme 1: interest = −10 → karşılama None + "faiz gideri yok…" → not_evaluated."""
    cov = ind(cc.build_context(company(interest=-10)), "interest_coverage")
    assert cov["value"] is None and cov["reason"] == "faiz gideri yok veya raporlanmadı"
    assert cov["inputs"]["interest_expense"] == -10
    res = check(company(interest=-10))
    assert res == {"status": "not_evaluated", "reason": cc.REASON_NO_INTEREST,
                   "conditions": None}


def test_duplicate_period_latest_filed_wins():
    """Mükerrer kayıt: aynı dönem 10-K ve sonraki 10-K/A → en son filed."""
    cf = _cf_with({"PaymentsOfDividendsCommonStock": [
        _fy(2025, 70), _fy(2025, 72, form="10-K/A", filed="2025-10-01",
                           accn="0000000002-25-000099")]})
    item = extract_annual(cf, "dividends_paid")[-1]
    assert item["value"] == 72 and item["accession_no"] == "0000000002-25-000099"


def test_quarterly_and_short_durations_are_ignored():
    cf = _cf_with({"PaymentsOfDividends": [
        ("2025-01-01", "2025-03-31", 20, "10-Q", "2025-05-01", "0000000002-25-000011"),
        ("2024-07-01", "2025-06-30", 80, "10-K", "2025-08-01", "0000000002-25-000040")]})
    assert [i["value"] for i in extract_annual(cf, "dividends_paid", years=0)] == [80]


def _context_tags_for(cf: dict) -> dict:
    """Fixture'ın 10-K ve 10-Q dönemlerine bağlam etiketleri ekler (yıllık + YTD)."""
    g = cf["facts"]["us-gaap"]
    rows = [f for f in g["NetIncomeLoss"]["units"]["USD"] if f.get("start")]
    out = {}
    for tag, scale in (("PaymentsForRepurchaseOfCommonStock", 3), ("PaymentsOfDividends", -1),
                       ("InterestExpense", 0.1)):
        out[tag] = [(f["start"], f["end"], f["val"] * scale, f["form"], f["filed"], f["accn"])
                    for f in rows]
    return _cf_with(out, cf)


@pytest.mark.parametrize("fixture", ["companyfacts_full_example.json",
                                     "companyfacts_ttm_example.json"])
def test_context_items_never_get_ttm_or_quarterly_or_dynamic(fixture):
    cf = _context_tags_for(load(fixture))
    annual = extract_all(cf, years=0)
    assert all(annual[m] for m in CONTEXT_METRICS)
    ttm = extract_ttm(cf, annual)
    assert not set(CONTEXT_METRICS) & set(ttm["facts"]) and \
        not set(CONTEXT_METRICS) & set(ttm["reasons"])
    dyn = build_dynamic(annual, ttm["facts"], ttm["reasons"])
    assert not set(CONTEXT_METRICS) & (set(dyn["latest"]) | set(dyn["reasons"]))
    quarterly = json.dumps(extract_quarterly(cf), default=str)
    assert not any(m in quarterly for m in CONTEXT_METRICS)


@pytest.mark.parametrize("fixture", ["companyfacts_full_example.json",
                                     "companyfacts_ttm_example.json"])
def test_score_ratios_and_reliability_unchanged_by_context_items(fixture):
    """Kabul 2 (birim): yeni kalemler skor, oran, TTM, güvenilirlik sonucunu değiştirmez."""
    plain_cf = load(fixture)
    rich_cf = _context_tags_for(plain_cf)
    results = []
    for cf in (plain_cf, rich_cf):
        annual = extract_all(cf, years=4)
        dyn = dynamic_from_companyfacts(cf, extract_all(cf, years=0))
        ratios = compute_ratios(annual, periods=3, dynamic=dyn)
        score = compute_score(ratios, annual, SIGNALS, dynamic=dyn)
        r = rel.assess(score, ratios, annual, SIGNALS, dyn, SIC, samples=300)
        results.append((ratios, score, r))
    (r0, s0, a0), (r1, s1, a1) = results
    assert json_safe(r0) == json_safe(r1)
    assert json_safe(s0) == json_safe(s1)  # toplam, bileşenler, basis_notes dahil
    for key in ("interval", "band_stability", "band_distribution", "level",
                "nearest_band_edge", "saturated_indicators", "used_indicators"):
        assert a0[key] == a1[key], key
    assert a0["checks"][:10] == a1["checks"][:10]


def test_facts_view_lists_new_items_but_key_metrics_do_not():
    cf = _context_tags_for(load("companyfacts_full_example.json"))
    annual = extract_all(cf, years=4)
    view = facts_view({"ticker": "EXJN", "cik": "0000000002"}, annual)
    keys = [m["metric"] for m in view["metrics"]]
    assert keys[-3:] == list(CONTEXT_METRICS)
    dyn = dynamic_from_companyfacts(cf)
    with_dyn = facts_view({"ticker": "EXJN", "cik": "0000000002"}, annual, dynamic=dyn)
    assert all(m["latest"] is None for m in with_dyn["metrics"] if m["metric"] in CONTEXT_METRICS)
    from finsight.views import KEY_METRICS

    assert not set(KEY_METRICS) & set(CONTEXT_METRICS)
    rows = export_rows({"ticker": "EXJN", "cik": "0000000002"}, annual, {"ratios": []}, None)
    assert {"share_repurchases", "dividends_paid", "interest_expense"} <= {r["key"] for r in rows}


# --------------------------------------------------------------------------- göstergeler


def test_indicators_trigger_case_values_inputs_and_sources():
    ctx = cc.build_context(company())
    assert ctx["as_of_period"] == "2025-12-31"
    eta = ind(ctx, "equity_to_assets")
    assert eta["value"] == pytest.approx(0.25) and eta["unit"] == "ratio" and eta["reason"] is None
    assert eta["inputs"] == {"stockholders_equity": 500, "total_assets": 2000}
    dist = ind(ctx, "shareholder_distributions_3y_to_equity")
    assert dist["value"] == pytest.approx(1.5) and dist["unit"] == "times"
    assert dist["years"] == ["2023-12-31", "2024-12-31", "2025-12-31"]
    assert dist["inputs"]["share_repurchases"] == [200, 200, 200]
    assert dist["inputs"]["dividends_paid"] == [50, 50, 50]
    cov = ind(ctx, "interest_coverage")
    assert cov["value"] == pytest.approx(12.5)
    assert cov["inputs"] == {"operating_income": 125, "interest_expense": 10}
    assert ctx["thresholds"] == {"equity_to_assets_q20": 0.276, "distributions_to_equity": 1.0,
                                 "interest_coverage": 8.5}
    assert ctx["cumulative_net_income_3y"] == 300
    # NFR-06: kullanılan 10-K başvuruları {form, accession_no, filed, url} + okunan değerler
    assert [s["accession_no"] for s in ctx["sources"]] == list(ACCS)
    assert all({"form", "accession_no", "filed", "url", "items"} == set(s)
               for s in ctx["sources"])
    assert all(s["form"] == "10-K" and s["url"] is None for s in ctx["sources"])  # CIK yok
    items = {(i["metric"], i["period_end"], i["xbrl_tag"]) for s in ctx["sources"]
             for i in s["items"]}
    assert ("dividends_paid", "2023-12-31", "us-gaap:Test") in items
    assert ("interest_expense", "2025-12-31", "us-gaap:Test") in items
    with_cik = cc.build_context(company(), cik="0000000009")
    assert with_cik["sources"][-1]["url"] == \
        "https://www.sec.gov/Archives/edgar/data/9/000000000926000001/"
    assert check(company())["status"] == "triggered"


def test_missing_dividend_year_is_unknown_not_zero():
    """Ön kayıt §3: herhangi bir yılın temettüsü yoksa gösterge None; eksik 0 sayılmaz."""
    ctx = cc.build_context(company(div=(None, 50, 50)))
    dist = ind(ctx, "shareholder_distributions_3y_to_equity")
    assert dist["value"] is None and dist["reason"] == cc.REASON_NO_DATA == "veri yok"
    assert dist["inputs"]["dividends_paid"] == [None, 50, 50]  # null, 0 değil
    res = check(company(div=(None, 50, 50)))
    assert res == {"status": "not_evaluated", "reason": "veri yok", "conditions": None}


def test_only_repurchase_missing_or_both_missing_is_none():
    for kw in ({"rep": (200, None, 200)}, {"rep": (None, 200, 200), "div": (None, 50, 50)},
               {"div": (None, None, None)}):
        dist = ind(cc.build_context(company(**kw)), "shareholder_distributions_3y_to_equity")
        assert dist["value"] is None and dist["reason"], kw


def test_legacy_facts_without_new_items_ask_for_refetch():
    ctx = cc.build_context(company(with_context=False))
    assert cc.REASON_REFETCH == "yeni kalemler için veriler yeniden çekilmeli"
    assert ind(ctx, "shareholder_distributions_3y_to_equity")["reason"] == cc.REASON_REFETCH
    assert ind(ctx, "interest_coverage")["reason"] == cc.REASON_REFETCH
    assert ind(ctx, "equity_to_assets")["value"] == pytest.approx(0.25)
    assert check(company(with_context=False)) == {
        "status": "not_evaluated", "reason": cc.REASON_REFETCH, "conditions": None}


@pytest.mark.parametrize("interest", [0, None])
def test_interest_zero_or_missing_gives_none_not_infinity(interest):
    ctx = cc.build_context(company(interest=interest))
    cov = ind(ctx, "interest_coverage")
    assert cov["value"] is None and cov["reason"] == "faiz gideri yok veya raporlanmadı"
    assert "sonsuz" not in json.dumps(ctx, ensure_ascii=False).lower()
    res = check(company(interest=interest))
    assert res["status"] == "not_evaluated" and res["reason"] == cc.REASON_NO_INTEREST


def test_missing_operating_income_and_assets():
    cov = ind(cc.build_context(company(op=None)), "interest_coverage")
    assert cov["value"] is None and cov["reason"] == "veri yok"
    eta = ind(cc.build_context(company(assets=None)), "equity_to_assets")
    assert eta["value"] is None and eta["reason"] == "veri yok"
    eta = ind(cc.build_context(company(assets=0)), "equity_to_assets")
    assert eta["value"] is None and eta["reason"] == cc.REASON_ASSETS


def test_no_annual_data_gives_none_everywhere():
    ctx = cc.build_context({})
    assert ctx["as_of_period"] is None
    assert all(i["value"] is None and i["reason"] == cc.REASON_NO_ANNUAL
               for i in ctx["indicators"])
    assert cc.evaluate_check(ctx, SIC)["status"] == "not_evaluated"


def test_52_53_week_fiscal_years_match_within_seven_days():
    """Mali yılı Aralık dışında, 52–53 haftalık (Eylül sonu) şirket: yıllar ±7 günle eşlenir."""
    ends = (date(2023, 9, 30), date(2024, 9, 28), date(2025, 9, 27))
    ctx = cc.build_context(company(ends=ends))
    dist = ind(ctx, "shareholder_distributions_3y_to_equity")
    assert dist["years"] == ["2023-09-30", "2024-09-28", "2025-09-27"]
    assert dist["value"] == pytest.approx(1.5)
    assert ctx["as_of_period"] == "2025-09-27"


# --------------------------------------------------------------------------- §7 düzeltmesi


def test_context_items_reported_flags_any_fact_in_history():
    cf = _cf_with({"PaymentsForRepurchaseOfEquity": [  # yalnızca çok eski bir 10-Q olgusu
        ("2009-01-01", "2009-03-31", 5, "10-Q", "2009-05-01", "0000000002-09-000011")],
        "InterestExpenseDebt": [_fy(2025, 3)]})
    assert context_items_reported(cf) == {"share_repurchases": True, "dividends_paid": False,
                                          "interest_expense": True}
    assert context_items_reported({}) == dict.fromkeys(CONTEXT_METRICS, False)


def test_never_reported_dividends_count_as_zero_and_are_marked():
    """Ön kayıt §7: geçmişte hiç temettü olgusu yok → pencere boyunca 0, not_reported."""
    reported = {"share_repurchases": True, "dividends_paid": False, "interest_expense": True}
    facts = company(div=(None, None, None), rep=(300, 300, 300))
    ctx = cc.build_context(facts, reported=reported)
    dist = ind(ctx, "shareholder_distributions_3y_to_equity")
    assert dist["value"] == pytest.approx(900 / 500) and dist["reason"] is None
    assert dist["inputs"]["dividends_paid"] == [0, 0, 0]
    assert dist["inputs"]["not_reported"] == ["dividends_paid"]
    assert cc.evaluate_check(ctx, SIC)["status"] == "triggered"
    # bilgi yoksa (v1.16 öncesi kayıt) eski davranış: bilinmiyor
    assert ind(cc.build_context(facts), "shareholder_distributions_3y_to_equity")["value"] is None


def test_reported_item_missing_in_window_year_stays_unknown():
    """Kalem bazı yıllarda raporlanmış ama pencere yılında yok → None (0 değil)."""
    reported = dict.fromkeys(CONTEXT_METRICS, True)
    ctx = cc.build_context(company(div=(None, 50, 50)), reported=reported)
    dist = ind(ctx, "shareholder_distributions_3y_to_equity")
    assert dist["value"] is None and dist["reason"] == "veri yok"
    assert "not_reported" not in dist["inputs"]
    assert dist["inputs"]["dividends_paid"] == [None, 50, 50]


def test_company_reporting_none_of_items_is_not_refetch():
    """Yeniden çekilmiş, üç kalemi hiç raporlamayan şirket: 'yeniden çekilmeli' denmez."""
    reported = dict.fromkeys(CONTEXT_METRICS, False)
    ctx = cc.build_context(company(with_context=False), reported=reported)
    dist = ind(ctx, "shareholder_distributions_3y_to_equity")
    assert dist["value"] == 0 and dist["inputs"]["not_reported"] == [
        "share_repurchases", "dividends_paid"]
    cov = ind(ctx, "interest_coverage")
    assert cov["value"] is None and cov["reason"] == cc.REASON_NO_INTEREST
    res = cc.evaluate_check(ctx, SIC)
    assert res == {"status": "not_evaluated", "reason": cc.REASON_NO_INTEREST,
                   "conditions": None}  # §4: girdi eksik → not_evaluated (Kleene yok)


def test_never_reported_does_not_relax_none_rule_for_other_inputs():
    reported = {"share_repurchases": True, "dividends_paid": False, "interest_expense": True}
    res = check(company(div=(None, None, None), equity=1000, interest=None), reported=reported)
    assert res["status"] == "not_evaluated"  # K1 kesin yanlış olsa da


# --------------------------------------------------------------------------- kontrol sınırları


def _with_eta(eta: float) -> dict:
    """e/a tam istenen değerde (varlık 1000); dağıtım ve karşılama tetikleyici."""
    equity = round(eta * 1000, 6)
    return company(equity=equity, assets=1000, rep=(equity, equity, equity), div=(0, 0, 0))


def test_k1_q20_exact_boundary_is_not_low_equity():
    assert check(_with_eta(0.276))["status"] == "clear"
    assert check(_with_eta(0.276))["conditions"]["K1"] is False
    assert check(_with_eta(0.2759))["status"] == "triggered"


def test_k2_distribution_exact_one_is_not_enough():
    # dağıtım tam 1,0 × özkaynak → K2 yanlış
    facts = company(rep=(100, 100, 100), div=(100, 50, 50))  # 500 / 500
    res = check(facts)
    assert res["status"] == "clear" and res["conditions"]["K2"] is False
    assert check(company(rep=(100, 100, 100), div=(100, 50, 51)))["status"] == "triggered"


def test_k3_coverage_exact_8_5_is_enough():
    assert check(company(op=85, interest=10))["status"] == "triggered"
    res = check(company(op=84.9, interest=10))
    assert res["status"] == "clear" and res["conditions"]["K3"] is False


@pytest.mark.parametrize("ni", [(-100, 50, 50), (-200, 100, 100), (None, 100, 100)])
def test_k2_cumulative_net_income_not_positive(ni):
    res = check(company(ni=ni))
    if None in ni:  # kümülatif kâr bilinmiyor → değerlendirilemez
        assert res["status"] == "not_evaluated" and res["reason"] == "veri yok"
    else:  # Σ ≤ 0 → K2 yanlış → temiz
        assert res["status"] == "clear" and res["conditions"]["K2"] is False


def test_financial_sic_6800_not_evaluated_but_indicators_computed():
    ctx = cc.build_context(company())
    res = cc.evaluate_check(ctx, "6800")
    assert res == {"status": "not_evaluated", "reason": "finansal sektörde değerlendirilmez",
                   "conditions": None}
    assert all(i["value"] is not None for i in ctx["indicators"])
    for sic in ("6000", "6999", 6798):
        assert cc.evaluate_check(ctx, sic)["status"] == "not_evaluated"
    assert cc.evaluate_check(ctx, "5999")["status"] == "triggered"
    assert cc.evaluate_check(ctx, "7000")["status"] == "triggered"
    for sic in (None, "", "abc", "0"):
        assert cc.evaluate_check(ctx, sic)["reason"] == "sektör kodu (SIC) yok"


@pytest.mark.parametrize("equity", [0, -300])
def test_nonpositive_equity_is_not_evaluated(equity):
    res = check(company(equity=equity))
    assert res["status"] == "not_evaluated"
    assert res["reason"] == "özkaynak negatif veya sıfır; oran anlamlı değil"
    dist = ind(cc.build_context(company(equity=equity)), "shareholder_distributions_3y_to_equity")
    assert dist["value"] is None and dist["reason"] == res["reason"]


def test_any_missing_input_is_not_evaluated_even_if_k1_false():
    """Ön kayıt §4: girdilerden biri None ise not_evaluated, clear olmaz."""
    facts = company(equity=1000, assets=2000, interest=None)  # K1 kesin yanlış
    assert check(facts)["status"] == "not_evaluated"


def test_reason_texts_are_a_closed_set():
    """Arayüz neden metinlerini birebir eşler (TR → EN); üretilen her neden bu kümededir."""
    assert cc.REASONS == {"veri yok", "yeni kalemler için veriler yeniden çekilmeli",
                          "faiz gideri yok veya raporlanmadı",
                          "finansal sektörde değerlendirilmez",
                          "özkaynak negatif veya sıfır; oran anlamlı değil",
                          "toplam varlık sıfır veya negatif; oran anlamlı değil",
                          "sektör kodu (SIC) yok"}
    variants = [company(), company(div=(None, 1, 1)), company(interest=0), company(op=None),
                company(interest=-10),
                company(equity=-1), company(assets=0), company(with_context=False),
                company(ni=(None, 1, 1)), {}]
    for facts in variants:
        ctx = cc.build_context(facts)
        assert {i["reason"] for i in ctx["indicators"]} - {None} <= cc.REASONS
        for sic in (SIC, "6500", None):
            assert cc.evaluate_check(ctx, sic)["reason"] in cc.REASONS | {None}


def test_sensitivity_parameters_do_not_change_default():
    facts = company()  # e/a 0,25; karşılama 12,5
    assert cc.evaluate_check(cc.build_context(facts), SIC)["status"] == "triggered"
    ctx = cc.build_context(facts)
    assert cc.evaluate_check(ctx, SIC, q=0.2)["status"] == "clear"
    assert cc.evaluate_check(ctx, SIC, coverage_min=12.5)["status"] == "triggered"
    assert cc.evaluate_check(ctx, SIC, coverage_min=12.6)["status"] == "clear"


# --------------------------------------------------------------------------- reliability


def test_eleven_codes_in_fixed_order_and_new_code_last():
    assert rel.CHECK_CODES == (
        "financial_sector", "low_coverage", "negative_equity_profitable", "nonoperating_gain",
        "nonoperating_loss", "high_accruals", "small_revenue_base", "large_asset_change",
        "restated_data", "near_band_edge", "capital_return_low_equity")
    _, r = assess(company())
    assert [c["code"] for c in r["checks"]] == list(rel.CHECK_CODES)


def test_checks_and_caveats_pass_reported_and_cik_like_assess():
    """İnceleme 3: evaluate / checks / caveats build_context'e reported ve cik'i geçirir."""
    facts = company(div=(None, None, None), rep=(300, 300, 300))
    reported = {"share_repurchases": True, "dividends_paid": False, "interest_expense": True}
    ratios = compute_ratios(facts, periods=3)
    score = compute_score(ratios, facts, SIGNALS)
    full = rel.assess(score, ratios, facts, SIGNALS, None, SIC, samples=50, cik="9",
                      reported=reported)
    got = rel.checks(score, ratios, facts, SIGNALS, None, SIC, cik="9", reported=reported)
    assert got == full["checks"] and got[-1]["status"] == "triggered"
    cav = rel.caveats(score, ratios, facts, SIGNALS, None, SIC, reported=reported)
    assert "capital_return_low_equity" in {c["code"] for c in cav}
    # bilgi verilmezse eski davranış (bilinmiyor → not_evaluated)
    assert rel.checks(score, ratios, facts, SIGNALS, None, SIC)[-1]["status"] == "not_evaluated"


def test_triggered_caveat_is_info_with_message_evidence_and_source():
    _, r = assess(company())
    cav = next(c for c in r["caveats"] if c["code"] == "capital_return_low_equity")
    assert cav["severity"] == "info" and cav["message"] == cc.MESSAGE
    assert cav["message"] == (
        "Düşük özkaynak, hisse geri alımı ve temettü dağıtımından kaynaklanıyor olabilir. "
        "Faiz karşılama yüksek olduğundan kaldıraç göstergeleri bu durumda borç ödeme "
        "güçlüğü anlamına gelmeyebilir.")  # ön kayıt §4 birebir
    ev = cav["evidence"]
    assert set(ev["thresholds"]) == {"equity_to_assets_q20", "distributions_to_equity",
                                     "interest_coverage"}
    assert ev["equity_to_assets"] == pytest.approx(0.25)
    assert ev["shareholder_distributions_3y_to_equity"] == pytest.approx(1.5)
    assert ev["interest_coverage"] == pytest.approx(12.5)
    assert ev["thresholds"]["equity_to_assets_q20"] == 0.276
    assert cav["source"] == {"form": "10-K", "accession_no": ACCS[-1],
                             "filing_date": "2026-02-01"}
    assert r["caveats"][-1]["severity"] == "info"  # önem sırası: info en sonda
    status = {c["code"]: c for c in r["checks"]}
    assert status["capital_return_low_equity"] == {"code": "capital_return_low_equity",
                                                   "status": "triggered"}
    for word in ("al ", "sat ", "tut "):
        assert word not in cav["message"].lower()


def test_caveat_source_found_when_equity_period_end_differs_by_days():
    """İnceleme turu 2 (NFR-06): özkaynak dönem sonu E_A'dan birkaç gün farklıysa (52–53
    haftalık yıl; bilanço 28 Aralık, gelir 31 Aralık) kaynak yine ±7 günle bulunur."""
    facts = company()
    eq = facts["stockholders_equity"][-1]
    facts["stockholders_equity"][-1] = {**eq, "period_end": date(2025, 12, 28)}
    ctx = cc.build_context(facts)
    assert ctx["as_of_period"] == "2025-12-31"
    assert ind(ctx, "equity_to_assets")["value"] == pytest.approx(0.25)
    assert cc.caveat_source(ctx) == {"form": "10-K", "accession_no": ACCS[-1],
                                     "filing_date": "2026-02-01"}
    _, r = assess(facts)
    cav = next(c for c in r["caveats"] if c["code"] == "capital_return_low_equity")
    assert cav["source"] is not None and cav["source"]["accession_no"] == ACCS[-1]
    # 7 günden uzak özkaynak kaydı: değer de kaynak da yok
    facts["stockholders_equity"][-1] = {**eq, "period_end": date(2025, 12, 20)}
    far = cc.build_context(facts)
    assert ind(far, "equity_to_assets")["value"] is None and cc.caveat_source(far) is None


def test_info_caveat_does_not_change_level_or_score():
    """Kabul 2: bilgi uyarısı level'ı düşürmez; toplam, aralık ve bant kararlılığı aynı."""
    s1, with_ctx = assess(company(), samples=300)
    s0, without = assess(company(with_context=False), samples=300)
    assert s1["total"] == s0["total"]
    for key in ("level", "interval", "band_stability", "band_distribution"):
        assert with_ctx[key] == without[key], key
    assert with_ctx["checks"][:10] == without["checks"][:10]
    assert [c["code"] for c in with_ctx["caveats"]] == \
        [c["code"] for c in without["caveats"]] + ["capital_return_low_equity"]
    assert rel.level(0.95, 1.0, [{"severity": "info"}]) == "high"


def test_not_evaluated_check_carries_reason_and_context_shape():
    _, r = assess(company(div=(None, 50, 50)), sic="6800")
    last = r["checks"][-1]
    assert last["status"] == "not_evaluated" and last["reason"] == cc.REASON_FINANCIAL
    ctx = r["context"]
    assert set(ctx) == {"as_of_period", "indicators", "thresholds", "sources",
                        "cumulative_net_income_3y"}
    assert [i["key"] for i in ctx["indicators"]] == [
        "equity_to_assets", "shareholder_distributions_3y_to_equity", "interest_coverage"]
    for i in ctx["indicators"]:
        assert {"key", "value", "unit", "reason", "inputs"} <= set(i)
    assert "years" in ctx["indicators"][1]
    assert json.loads(json.dumps(json_safe(ctx)))  # JSON'a dönüşür


def test_legacy_record_has_no_context_and_view_does_not_break():
    """Kabul 3: eski kayıtta context yok; görünüm olduğu gibi döner."""
    score, r = assess(company())
    legacy = {k: v for k, v in r.items() if k != "context"}
    legacy["checks"] = legacy["checks"][:10]
    stored = {**score, "reliability": legacy}
    view = rel.reliability_for_view(stored)
    assert "context" not in view and len(view["checks"]) == 10
    out = score_view(stored, {"sic": SIC})
    assert "context" not in out["reliability"]


def test_explanation_does_not_count_out_of_scope_as_missing_data():
    """Finansal sektör (veya özkaynak ≤ 0) nedeniyle uygulanmayan bağlam kontrolü veri
    yetersizliği sayılmaz."""
    import re

    def counts(r):
        m = re.search(r"(\d+) kontrol veri yetersizliğinden değerlendirilemedi", r["explanation"])
        n = re.search(r"(\d+) kontrol kapsam dışı olduğu için", r["explanation"])
        return int(m.group(1)), (int(n.group(1)) if n else 0)

    _, ok = assess(company(), sic=SIC)          # bağlam kontrolü tetiklenir
    _, fin = assess(company(), sic="6800")      # finansal sektör: kapsam dışı
    _, neg = assess(company(equity=-5), sic=SIC)  # özkaynak ≤ 0: kapsam dışı
    _, miss = assess(company(interest=None), sic=SIC)  # girdi eksik: veri yetersizliği
    base = counts(ok)[0]
    assert counts(ok) == (base, 0) and "kapsam dışı" not in ok["explanation"]
    assert counts(fin) == (base, 1)
    assert counts(neg)[1] == 1
    assert counts(miss) == (base + 1, 0)


def test_unavailable_reliability_has_no_context():
    assert "context" not in rel.unavailable("x")


# --------------------------------------------------------------------------- veritabanı / API


def _seed(factory, *, with_context: bool, sic: str = SIC):
    from integration_support import CIK, TICKER, build_submissions
    from sqlalchemy import update

    from finsight import repository as repo
    from finsight.edgar import parse_filings
    from finsight.models import Filing

    facts = company(with_context=with_context)
    data = {"context_reporting": dict.fromkeys(CONTEXT_METRICS, with_context),
            "company": {"cik": CIK, "ticker": TICKER, "name": "Example Corp", "sic": sic,
                        "fiscal_year_end": "1231"},
            "filings": parse_filings(build_submissions(date(2026, 11, 23))["filings"]["recent"]),
            "facts": facts}
    with factory() as s:
        cid = repo.save_collected(s, data).id
        s.execute(update(Filing).where(Filing.company_id == cid).values(analyzed=True))
        s.commit()
    return cid


def test_compute_and_save_score_same_totals_with_and_without_new_items():
    """Kabul 2 (entegrasyon): yeni kalemlerle kaydedilen skor ve güvenilirlik aynı."""
    pytest.importorskip("sqlalchemy")
    from integration_support import memory_session_factory

    from finsight import jobs

    out = []
    for with_context in (False, True):
        factory = memory_session_factory()
        cid = _seed(factory, with_context=with_context)
        with factory() as s:
            out.append(jobs.compute_and_save_score(s, cid))
    a, b = out
    assert a["total"] == b["total"] and a["band"] == b["band"]
    for key in ("level", "interval", "band_stability", "band_distribution"):
        assert a["reliability"][key] == b["reliability"][key]
    assert a["reliability"]["checks"][-1]["status"] == "not_evaluated"
    assert b["reliability"]["checks"][-1]["status"] == "triggered"


def test_api_score_and_overview_expose_context():
    """Kabul 3: /score ve /overview.score üzerinden reliability.context ve 11 kontrol."""
    pytest.importorskip("fastapi")
    pytest.importorskip("sqlalchemy")
    from fastapi.testclient import TestClient
    from integration_support import TICKER, FakeSec, memory_session_factory

    from finsight import api, jobs

    factory = memory_session_factory()
    cid = _seed(factory, with_context=True)
    with factory() as s:
        jobs.compute_and_save_score(s, cid)
    app = api.create_app(session_factory=factory, client_factory=FakeSec(),
                         serve_frontend=False)
    with TestClient(app, base_url="http://127.0.0.1:8000") as client:
        score = client.get(f"/api/companies/{TICKER}/score").json()
        overview = client.get(f"/api/companies/{TICKER}/overview").json()
    assert "context_reporting" not in score.get("company", {})
    for r in (score["reliability"], overview["score"]["reliability"]):
        assert [c["code"] for c in r["checks"]] == list(rel.CHECK_CODES)
        ctx = r["context"]
        assert ctx["as_of_period"] == "2025-12-31"
        assert [i["key"] for i in ctx["indicators"]] == [
            "equity_to_assets", "shareholder_distributions_3y_to_equity", "interest_coverage"]
        assert ctx["thresholds"]["equity_to_assets_q20"] == 0.276
        # jobs.compute_and_save_score CIK'i geçirir → kaynak url'leri dolu
        assert [src["url"] for src in ctx["sources"]] == [
            f"https://www.sec.gov/Archives/edgar/data/1/{a.replace('-', '')}/" for a in ACCS]
        assert any(c["code"] == "capital_return_low_equity" and c["severity"] == "info"
                   for c in r["caveats"])
    assert "yatırım tavsiyesi değildir" in score["disclaimer"]


def test_pipeline_collect_stores_context_reporting():
    """İnceleme 6: pipeline.collect çıktısında context_reporting (ön kayıt §7)."""
    from integration_support import TICKER, FakeSec, build_routes

    from finsight.edgar import build_ticker_map
    from finsight.pipeline import collect

    client = FakeSec(build_routes(date(2026, 11, 23)))()
    data = collect(client, TICKER, build_ticker_map(load("company_tickers_example.json")),
                   years=3, today=date(2026, 11, 23))
    assert set(data["context_reporting"]) == set(CONTEXT_METRICS)
    assert all(isinstance(v, bool) for v in data["context_reporting"].values())


def test_legacy_db_record_end_to_end_asks_for_refetch():
    """İnceleme 6: DB'de context_reporting NULL ve bağlam olgusu yok → REASON_REFETCH."""
    pytest.importorskip("sqlalchemy")
    from integration_support import memory_session_factory

    from finsight import jobs
    from finsight import repository as repo

    factory = memory_session_factory()
    cid = _seed(factory, with_context=False)
    with factory() as s:
        from finsight.models import Company

        s.get(Company, cid).context_reporting = None  # v1.16 öncesi çekim
        s.commit()
        assert repo.load_company_by_id(s, cid)["context_reporting"] is None
        score = jobs.compute_and_save_score(s, cid)
    last = score["reliability"]["checks"][-1]
    assert last == {"code": "capital_return_low_equity", "status": "not_evaluated",
                    "reason": cc.REASON_REFETCH}
    inds = {i["key"]: i for i in score["reliability"]["context"]["indicators"]}
    assert inds["shareholder_distributions_3y_to_equity"]["reason"] == cc.REASON_REFETCH
    assert inds["interest_coverage"]["reason"] == cc.REASON_REFETCH


def _server_text_en_keys() -> set[str]:
    """frontend/src/i18n.ts içindeki SERVER_TEXT_EN sözlüğünün anahtarları (yalnızca okunur)."""
    import re

    text = (REPO / "frontend" / "src" / "i18n.ts").read_text(encoding="utf-8")
    start = text.index("const SERVER_TEXT_EN")
    body = text[start:text.index("\n};", start)]
    return {m.group(2) for m in re.finditer(r'^\s*(["\'])(.+?)\1\s*:', body, re.MULTILINE)}


@pytest.mark.parametrize("reason", sorted(cc.REASONS))
def test_every_reason_has_english_translation_in_frontend(reason):
    """D9 (NFR-11): kapalı neden kümesinin her öğesi arayüz çevirisinde (SERVER_TEXT_EN) var."""
    assert reason in _server_text_en_keys(), f"i18n.ts SERVER_TEXT_EN eksik: {reason!r}"
