"""Zaman noktası (PIT) görünümü testleri — look-ahead bias önlemi (FR-11; NFR-06).

docs/dogrulama-plani.md §1: t tarihindeki görünümde yalnızca filed ≤ t kayıtları bulunur;
sonradan yeniden düzenlenen değerler ve t'den sonraki başvurular sızmaz.
"""

import copy
from datetime import date

from finsight import pit
from finsight.ratios import compute_ratios
from finsight.scoring import compute_score
from finsight.xbrl import dynamic_from_companyfacts, extract_all

from validation_support import base_year, fy_end, make_cf, standard_years


def _ni(cf, fy, as_of=None):
    view = pit.filter_companyfacts(cf, as_of) if as_of else cf
    facts = extract_all(view, years=0)
    return pit.value_at(facts, "net_income", fy_end(fy))


# --------------------------------------------------------------------------- filter_companyfacts


def test_filter_excludes_later_filings_and_does_not_mutate_input():
    cf = make_cf(standard_years(2015, 2018),
                 dei={2016: (date(2017, 2, 10), 50.0), 2017: (date(2018, 2, 10), 51.0)})
    before = copy.deepcopy(cf)
    view = pit.filter_companyfacts(cf, date(2017, 3, 1))
    assert cf == before  # girdi değişmedi
    filed = [f["filed"] for tax in view["facts"].values() for body in tax.values()
             for facts in body["units"].values() for f in facts]
    assert filed and max(filed) <= "2017-03-01"
    # dei de süzülür; 2018 kapak değeri görünmez
    dei = view["facts"]["dei"]["EntityCommonStockSharesOutstanding"]["units"]["shares"]
    assert [f["val"] for f in dei] == [50.0]
    assert view["entityName"] == cf["entityName"]


def test_filter_drops_empty_tags_and_bad_filed_dates():
    cf = make_cf(standard_years(2015, 2016))
    cf["facts"]["us-gaap"]["Revenues"]["units"]["USD"].append(
        {"end": "2014-12-31", "start": "2014-01-01", "val": 1, "accn": "x", "form": "10-K",
         "filed": "bozuk"})
    view = pit.filter_companyfacts(cf, date(2000, 1, 1))
    assert view["facts"]["us-gaap"] == {}
    view = pit.filter_companyfacts(cf, date(2030, 1, 1))
    assert all(f["filed"] != "bozuk" for f in view["facts"]["us-gaap"]["Revenues"]["units"]["USD"])


def test_restated_value_does_not_leak_into_earlier_view():
    """FY2017 10-K'sı FY2016 net kârını 100 → 80 olarak yeniden düzenliyor (look-ahead testi)."""
    cf = make_cf(standard_years(2015, 2018), restated={(2017, 2016, "net_income"): 80.0})
    t_2016 = date(2017, 2, 19)  # FY2016 10-K (dönem sonu + 50 gün)
    assert _ni(cf, 2016, t_2016) == 100.0          # o tarihte bilinen
    assert _ni(cf, 2016) == 80.0                    # tüm veri: yeniden düzenlenmiş
    assert _ni(cf, 2016, date(2018, 2, 18)) == 100.0  # t_2017'den bir gün önce
    assert _ni(cf, 2016, date(2018, 2, 19)) == 80.0   # t_2017 (FY2017 10-K günü)


def test_later_filing_excluded_from_view():
    cf = make_cf(standard_years(2015, 2018))
    view = pit.filter_companyfacts(cf, date(2017, 2, 19))
    facts = extract_all(view, years=0)
    assert max(i["period_end"] for i in facts["revenue"]) == fy_end(2016)


# --------------------------------------------------------------------------- observation_points


def test_observation_points_use_original_10k_date_not_amendment():
    cf = make_cf(standard_years(2015, 2018),
                 amendments=[(2017, date(2018, 9, 1), {"revenue": 999.0})])
    pts = {p["fiscal_year"]: p for p in pit.observation_points(cf)}
    assert pts[2017]["t_fy"] == date(2018, 2, 19)
    assert pts[2017]["form"] == "10-K" and not pts[2017]["amendment_only"]
    # t_FY görünümünde sonraki 10-K/A (gelir 999) yok
    view = pit.filter_companyfacts(cf, pts[2017]["t_fy"])
    assert pit.value_at(extract_all(view, 0), "revenue", fy_end(2017)) == 1000.0
    # karşılaştırma sütunu rapor dönemini belirlemez: FY2016'nın t'si FY2016 10-K'sı
    assert pts[2016]["t_fy"] == date(2017, 2, 19)
    assert [p["fiscal_year"] for p in pit.observation_points(cf)] == [2015, 2016, 2017, 2018]


def test_observation_points_amendment_only_year():
    cf = make_cf(standard_years(2015, 2017), amendment_only={2016})
    pts = {p["fiscal_year"]: p for p in pit.observation_points(cf)}
    assert pts[2016]["amendment_only"] is True
    assert pts[2016]["form"] == "10-K/A"
    assert pts[2016]["t_fy"] == date(2017, 2, 19)


def test_observation_points_non_december_fiscal_year_names():
    june = make_cf(standard_years(2015, 2017), month=6, day=30)
    assert [(p["fiscal_year"], p["period_end"]) for p in pit.observation_points(june)] == [
        (2015, date(2015, 6, 30)), (2016, date(2016, 6, 30)), (2017, date(2017, 6, 30))]
    jan = make_cf(standard_years(2016, 2017), month=1, day=31)
    # 31 Ocak 2017'de biten perakendeci yılı = FY2016 (Compustat kuralı)
    assert [p["fiscal_year"] for p in pit.observation_points(jan)] == [2015, 2016]


def test_observation_points_empty_without_base_items():
    assert pit.observation_points({"facts": {"us-gaap": {}}}) == []
    assert pit.observation_points({}) == []


# --------------------------------------------------------------------------- skor


def test_financial_score_matches_production_compute_score():
    """Metin sinyali yokken PIT skoru = üretim zinciri (extract_all → compute_ratios →
    compute_score; yalnızca yıllık veri olduğunda dinamik seri de yıllıktır)."""
    years = standard_years(2015, 2018, y2018={"net_income": 40.0, "revenue": 1100.0})
    cf = make_cf(years)
    res = pit.financial_score_at(cf, date(2030, 1, 1), fy_end(2018))
    facts = extract_all(cf, years=4)
    dynamic = dynamic_from_companyfacts(cf, extract_all(cf, years=0))
    ratios = compute_ratios(facts, periods=3, dynamic=dynamic)
    prod = compute_score(ratios, facts, None, dynamic=dynamic)
    assert res["reason"] is None
    assert res["total"] == prod["total"] and res["total"] is not None
    assert res["band"] == prod["band"]
    assert res["score"]["basis"] == "annual"
    # v3 (sözleşme v1.12): metin bileşenleri skorda yok; finansal kapsam tam
    assert res["missing_components"] == []
    assert res["coverage"] == 1.0
    assert res["period_end"] == fy_end(2018)


def test_financial_score_at_uses_view_and_checks_period():
    cf = make_cf(standard_years(2015, 2018))
    res = pit.financial_score_at(cf, date(2017, 2, 19), fy_end(2016))
    assert res["period_end"] == fy_end(2016) and res["total"] is not None
    # gözlem yılı ile görünüm uyuşmazsa skor kullanılmaz
    bad = pit.financial_score_at(cf, date(2017, 2, 19), fy_end(2017))
    assert bad["total"] is None and bad["reason"] == pit.REASON_PERIOD_MISMATCH
    empty = pit.financial_score_at(cf, date(2010, 1, 1))
    assert empty["total"] is None and empty["reason"] == pit.REASON_NO_PERIOD


def test_financial_score_negative_equity_rule_kept():
    years = standard_years(2015, 2017, y2017={"equity": -50.0, "total_liabilities": 2050.0})
    res = pit.financial_score_at(make_cf(years), date(2030, 1, 1), fy_end(2017))
    lev = next(c for c in res["score"]["components"] if c["key"] == "leverage")
    assert lev["score"] == 0.0 and lev["override"] is True


# --------------------------------------------------------------------------- ek kalemler


def test_extra_items_found_and_point_in_time():
    years = standard_years(2015, 2017, y2016={"issuance": 25.0})
    cf = make_cf(years, restated={(2017, 2016, "retained_earnings"): 555.0})
    view = pit.filter_companyfacts(cf, date(2017, 2, 19))
    ex = pit.extra_items(view, fy_end(2016))
    assert set(ex) == {"retained_earnings", "long_term_debt", "equity_issuance"}
    assert ex["retained_earnings"]["value"] == 600.0  # yeniden düzenleme (555) henüz yok
    assert ex["long_term_debt"]["tag"] == "LongTermDebt"  # toplam uzun vadeli borç önce
    assert ex["equity_issuance"]["value"] == 25.0
    full = pit.extra_items(cf, fy_end(2016))
    assert full["retained_earnings"]["value"] == 555.0


def test_extra_items_long_term_debt_fallback_and_missing():
    years = {fy: {**base_year(), "ltd_total": None, "ltd": 333.0, "retained_earnings": None,
                  "issuance": None} for fy in (2015, 2016)}
    ex = pit.extra_items(make_cf(years), fy_end(2016))
    assert ex["long_term_debt"]["tag"] == "LongTermDebtNoncurrent"
    assert ex["long_term_debt"]["value"] == 333.0
    assert ex["retained_earnings"] is None
    assert ex["equity_issuance"] is None  # etiket yok → None (0 sayılmaz)


def test_extra_items_tolerance_52_53_week_year():
    cf = make_cf(standard_years(2015, 2016))
    # 52–53 haftalık yıl: dönem sonu 2 gün farklı → ±7 gün eşleşir
    assert pit.extra_items(cf, date(2016, 12, 29))["retained_earnings"]["value"] == 600.0
    assert pit.extra_items(cf, date(2016, 12, 29))["equity_issuance"]["value"] == 0.0
    assert pit.extra_items(cf, date(2016, 11, 1))["retained_earnings"] is None


def test_prior_period_end():
    facts = extract_all(make_cf(standard_years(2014, 2016)), years=0)
    assert pit.prior_period_end(facts, fy_end(2016)) == fy_end(2015)
    assert pit.prior_period_end(facts, fy_end(2014)) is None
    assert pit.prior_period_end(facts, None) is None
