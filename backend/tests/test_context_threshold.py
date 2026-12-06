"""Bağlam katmanı Q10/Q20 eşiği testleri (FR-11, NFR-06; docs/dogrulama-plani-baglam.md §5).

Ağsız: sahte companyfacts ("Example Corp" benzeri sentetik şirketler) kullanılır.
"""

import math
from datetime import date

import pytest

from finsight import context_threshold as ct

# --------------------------------------------------------------------------- yardımcılar


def _fact(end, val, filed, form="10-K", accn="0000000001-17-000001"):
    return {"end": end, "val": val, "accn": accn, "form": form, "filed": filed}


def _cf(equity=(), assets=(), equity_nci=()):
    """Sahte companyfacts: her öğe (end, val, filed[, form[, accn]])."""
    tags = {}
    for tag, rows in (("StockholdersEquity", equity), ("Assets", assets),
                      ("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest",
                       equity_nci)):
        if rows:
            tags[tag] = {"units": {"USD": [_fact(*r) for r in rows]}}
    return {"entityName": "Example Corp", "facts": {"us-gaap": tags}}


def _rec(cik, period_end, t_fy):
    return {"cik": cik, "period_end": period_end, "t_fy": t_fy}


# --------------------------------------------------------------------------- percentile


def test_percentile_linear_interpolation_matches_hand_values():
    xs = [0.5, 0.1, 0.4, 0.2, 0.3]  # sıralı: .1 .2 .3 .4 .5
    assert ct.percentile(xs, 0.0) == pytest.approx(0.1)
    assert ct.percentile(xs, 1.0) == pytest.approx(0.5)
    assert ct.percentile(xs, 0.5) == pytest.approx(0.3)
    # h = 4 * 0.2 = 0.8 → 0.1 + 0.8 * 0.1
    assert ct.percentile(xs, 0.2) == pytest.approx(0.18)
    assert ct.percentile([7.0], 0.2) == 7.0
    assert ct.percentile([], 0.2) is None
    with pytest.raises(ValueError):
        ct.percentile(xs, 1.5)


def test_percentile_matches_numpy_default():
    np = pytest.importorskip("numpy")
    xs = [0.91, 0.05, 0.33, 0.47, 0.12, 0.66, 0.29, 0.81, 0.4, 0.58, 0.07]
    for q in (0.1, 0.2, 0.5, 0.9):
        assert ct.percentile(xs, q) == pytest.approx(float(np.percentile(xs, q * 100)))


# --------------------------------------------------------------------------- SIC süzgeci


@pytest.mark.parametrize("sic, expected", [
    ("3714", None), ("5999", None), ("7000", None),
    ("6000", ct.EXCL_SIC_FINANCIAL), ("6799", ct.EXCL_SIC_FINANCIAL),
    ("6800", ct.EXCL_SIC_FINANCIAL),  # proje aralığı 6799'da biter; ön kayıt 6999
    ("6999", ct.EXCL_SIC_FINANCIAL),
    (None, ct.EXCL_SIC_MISSING), ("", ct.EXCL_SIC_MISSING), ("abc", ct.EXCL_SIC_MISSING),
    ("0", ct.EXCL_SIC_MISSING),
])
def test_sic_exclusion(sic, expected):
    assert ct.sic_exclusion(sic) == expected


# --------------------------------------------------------------------------- dışlama kuralları


def test_equity_to_assets_rules():
    assert ct.equity_to_assets(40.0, 100.0) == (0.4, None)
    assert ct.equity_to_assets(None, None) == (None, ct.EXCL_BOTH_MISSING)
    assert ct.equity_to_assets(None, 100.0) == (None, ct.EXCL_EQUITY_MISSING)
    assert ct.equity_to_assets(40.0, None) == (None, ct.EXCL_ASSETS_MISSING)
    assert ct.equity_to_assets(0.0, 100.0) == (None, ct.EXCL_EQUITY_NONPOSITIVE)
    assert ct.equity_to_assets(-5.0, 100.0) == (None, ct.EXCL_EQUITY_NONPOSITIVE)
    assert ct.equity_to_assets(5.0, 0.0) == (None, ct.EXCL_ASSETS_NONPOSITIVE)
    assert ct.equity_to_assets(math.nan, 100.0) == (None, ct.EXCL_NOT_FINITE)


# --------------------------------------------------------------------------- PIT seçimi


def test_pit_ignores_later_restatement_and_later_filings():
    """FY2016 özkaynağı FY2017 10-K'sında 40 → 10 olarak yeniden düzenleniyor; t_fy görünümünde
    ilk raporlanan değer (40) kullanılmalı."""
    cf = _cf(equity=[("2016-12-31", 40.0, "2017-02-20"),
                     ("2016-12-31", 10.0, "2018-02-20", "10-K", "0000000001-18-000001")],
             assets=[("2016-12-31", 100.0, "2017-02-20")])
    got = ct.pit_equity_assets(cf, date(2017, 2, 20), date(2016, 12, 31))
    assert got["equity"] == 40.0 and got["assets"] == 100.0
    assert got["equity_tag"] == "StockholdersEquity" and got["assets_tag"] == "Assets"
    # t_fy'den önce hiç başvuru yoksa değer yok (eksik ≠ 0)
    got = ct.pit_equity_assets(cf, date(2017, 2, 19), date(2016, 12, 31))
    assert got["equity"] is None and got["assets"] is None


def test_pit_uses_annual_forms_only_and_nci_fallback():
    cf = _cf(equity_nci=[("2017-06-30", 30.0, "2017-08-20")],
             assets=[("2017-06-30", 120.0, "2017-08-20", "10-Q")])
    got = ct.pit_equity_assets(cf, date(2017, 8, 20), date(2017, 6, 30))
    # Haziran'da biten mali yıl; özkaynak NCI dahil etikete düşer; 10-Q varlık sayılmaz
    assert got["equity"] == 30.0
    assert got["equity_tag"] == ("StockholdersEquityIncludingPortionAttributable"
                                 "ToNoncontrollingInterest")
    assert got["assets"] is None


def test_pit_period_match_tolerance_52_53_week_year():
    cf = _cf(equity=[("2016-10-01", 25.0, "2016-11-20")],
             assets=[("2016-10-01", 50.0, "2016-11-20")])
    got = ct.pit_equity_assets(cf, date(2016, 11, 20), date(2016, 9, 28))  # ±7 gün
    assert got["equity"] == 25.0 and got["assets"] == 50.0


# --------------------------------------------------------------------------- uçtan uca (saf)


def test_compute_threshold_counts_exclusions_and_quantiles():
    cfs = {
        "A": _cf(equity=[("2016-12-31", 10.0, "2017-02-01"), ("2017-12-31", 20.0, "2018-02-01")],
                 assets=[("2016-12-31", 100.0, "2017-02-01"),
                         ("2017-12-31", 100.0, "2018-02-01")]),
        "B": _cf(equity=[("2016-12-31", -5.0, "2017-03-01")],
                 assets=[("2016-12-31", 50.0, "2017-03-01")]),
        "C": _cf(assets=[("2016-12-31", 80.0, "2017-03-01")]),
        "D": _cf(equity=[("2016-12-31", 30.0, "2017-03-01")],
                 assets=[("2016-12-31", 100.0, "2017-03-01")]),
        "F": _cf(equity=[("2016-12-31", 5.0, "2017-03-01")],
                 assets=[("2016-12-31", 100.0, "2017-03-01")]),
    }
    records = [
        _rec("A", "2016-12-31", "2017-02-01"),
        _rec("A", "2017-12-31", "2018-02-01"),
        _rec("A", "2017-12-31", "2018-02-01"),  # mükerrer
        _rec("B", "2016-12-31", "2017-03-01"),  # negatif özkaynak
        _rec("C", "2016-12-31", "2017-03-01"),  # özkaynak yok
        _rec("D", "2016-12-31", "2017-03-01"),
        _rec("F", "2016-12-31", "2017-03-01"),  # finansal SIC
        _rec("G", "2016-12-31", "2017-03-01"),  # SIC yok
        _rec("H", "2016-12-31", "2017-03-01"),  # companyfacts alınamadı
        {"cik": "A", "period_end": "bozuk", "t_fy": "2017-02-01"},
    ]
    sic = {"A": "3714", "B": "2834", "C": "7372", "D": "5812", "F": "6798", "H": "3571"}
    calls = []

    def load(cik):
        calls.append(cik)
        return cfs.get(cik)

    res = ct.compute_threshold(records, sic, load)
    assert calls.count("A") == 1  # şirket başına bir kez
    assert "F" not in calls and "G" not in calls  # SIC dışlananlar için SEC'e gidilmez
    assert res["records_total"] == 10
    assert res["firm_years_used"] == 3 and res["firms_used"] == 2
    assert res["excluded"] == {
        ct.EXCL_BAD_RECORD: 1, ct.EXCL_DUPLICATE: 1, ct.EXCL_EQUITY_MISSING: 1,
        ct.EXCL_EQUITY_NONPOSITIVE: 1, ct.EXCL_FACTS_UNAVAILABLE: 1,
        ct.EXCL_SIC_FINANCIAL: 1, ct.EXCL_SIC_MISSING: 1,
    }
    assert res["excluded_total"] == 7
    assert res["firm_years_used"] + res["excluded_total"] == res["records_total"]
    # oranlar: 0.1, 0.2, 0.3 → Q10 = 0.1 + 0.2·0.1 = 0.12; Q20 = 0.14
    assert res["q10"] == 0.12 and res["q20"] == 0.14
    assert res["info"] == {"min": 0.1, "median": 0.2, "max": 0.3}
    # yalnızca toplu istatistik: hiçbir alan şirket kimliği (CIK) taşımaz
    flat = repr(res)
    assert all(f"'{cik}'" not in flat for cik in sic)


def test_compute_threshold_empty_universe():
    res = ct.compute_threshold([], {}, lambda cik: None)
    assert res["q10"] is None and res["q20"] is None
    assert res["info"] == {"min": None, "median": None, "max": None}


def test_sic_lookup_prefers_records_then_universe():
    data = {"main": {"companies": [{"cik": "1", "sic": "3714"}, {"cik": "2", "sic": None}]}}
    universe = {"companies": [{"cik": "1", "sic": "9999"}, {"cik": "2", "sic": "6500"}]}
    out, source = ct.sic_lookup(data, universe)
    assert out == {"1": "3714", "2": "6500"}
    assert "dogrulama-kayitlar.json" in source and "dogrulama-evren.json" in source
    assert ct.sic_lookup({}, None) == ({}, "yok")
