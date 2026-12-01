"""Altman Z″ ve Piotroski F — elle hesaplanmış örnekler ve eksik veri davranışı (FR-11)."""

import math

import pytest

from finsight.academic_scores import (
    F8_MIN_SIGNALS,
    F8_SIGNALS,
    F_SIGNALS,
    ZONE_DISTRESS,
    ZONE_GREY,
    ZONE_SAFE,
    altman_z2,
    piotroski_f,
    z2_zone,
)

Z_INPUTS = dict(current_assets=500, current_liabilities=300, total_assets=1000,
                retained_earnings=200, ebit=100, book_equity=400, total_liabilities=600)


def test_altman_z2_hand_computed():
    r = altman_z2(**Z_INPUTS)
    # X1 = 0,2; X2 = 0,2; X3 = 0,1; X4 = 400/600
    assert r["components"]["x1"] == pytest.approx(0.2)
    assert r["components"]["x4"] == pytest.approx(2 / 3)
    expected = 6.56 * 0.2 + 3.26 * 0.2 + 6.72 * 0.1 + 1.05 * (2 / 3)  # = 3,336
    assert r["z"] == pytest.approx(expected)
    assert r["z"] == pytest.approx(3.336)
    assert r["zone"] == ZONE_SAFE and r["missing"] == [] and r["reason"] is None


def test_altman_z2_has_no_constant_term():
    zero = altman_z2(current_assets=0, current_liabilities=0, total_assets=1,
                     retained_earnings=0, ebit=0, book_equity=0, total_liabilities=1)
    assert zero["z"] == 0.0  # +3,25 sabitli EM sürümü kullanılmaz


def test_altman_z2_distress_with_deficit():
    r = altman_z2(current_assets=100, current_liabilities=300, total_assets=1000,
                  retained_earnings=-500, ebit=-50, book_equity=-100, total_liabilities=1100)
    assert r["z"] < 1.10 and r["zone"] == ZONE_DISTRESS


@pytest.mark.parametrize("z,zone", [(1.0999, ZONE_DISTRESS), (1.10, ZONE_GREY),
                                    (2.60, ZONE_GREY), (2.6001, ZONE_SAFE), (None, None)])
def test_z2_zone_boundaries(z, zone):
    assert z2_zone(z) == zone


def test_altman_z2_missing_component_named():
    r = altman_z2(**{**Z_INPUTS, "retained_earnings": None})
    assert r["z"] is None and r["zone"] is None
    assert r["missing"] == ["retained_earnings"]
    assert r["components"]["x2"] is None and r["components"]["x1"] == pytest.approx(0.2)
    assert "eksik veri: retained_earnings" in r["reason"]


def test_altman_z2_nonpositive_denominators_and_nan():
    r = altman_z2(**{**Z_INPUTS, "total_assets": 0})
    assert r["z"] is None and "toplam varlık" in r["reason"]
    r = altman_z2(**{**Z_INPUTS, "total_liabilities": -5})
    assert r["components"]["x4"] is None and "toplam yükümlülük" in r["reason"]
    r = altman_z2(**{**Z_INPUTS, "ebit": math.nan})
    assert r["z"] is None and r["missing"] == ["ebit"]


def _years():
    cur = dict(net_income=120, operating_cash_flow=150, total_assets=1100,
               total_assets_begin=1000, long_term_debt=200, current_assets=600,
               current_liabilities=300, equity_issuance=0, gross_profit=450, revenue=1000)
    prev = dict(net_income=80, operating_cash_flow=90, total_assets=1000,
                total_assets_begin=950, long_term_debt=250, current_assets=500,
                current_liabilities=300, shares=100, gross_profit=380, revenue=900)
    return cur, prev


def test_piotroski_all_nine_positive():
    cur, prev = _years()
    r = piotroski_f(cur, prev)
    # ROA = 120/1000 = 0,12 > 0 (yıl başı TA); CFO/1000 > 0; ΔROA 0,12 − 80/950 > 0;
    # CFO 150 > NI 120; kaldıraç 200/1050 = 0,190 < 250/975 = 0,256; cari oran 2,0 > 1,667;
    # bu yıl hisse ihracı 0 (önceki yılın ihracı önemsiz);
    # brüt marj 0,45 > 0,422; devir 1,0 > 0,947
    assert r["signals"] == {k: 1 for k in F_SIGNALS}
    assert r["f8"] == 8 and r["f9_raw"] == 9
    assert r["available"] == 9 and r["available8"] == 8 and r["missing"] == []


def test_piotroski_negative_signals():
    cur, prev = _years()
    cur.update(net_income=-10, operating_cash_flow=-5, equity_issuance=12.5, gross_profit=300,
               long_term_debt=400, current_assets=300)
    r = piotroski_f(cur, prev)
    assert r["signals"]["roa"] == 0 and r["signals"]["cfo"] == 0
    assert r["signals"]["delta_roa"] == 0
    assert r["signals"]["accrual"] == 1  # CFO (−5) > NI (−10)
    assert r["signals"]["eq_offer"] == 0 and r["signals"]["delta_margin"] == 0
    assert r["signals"]["delta_lever"] == 0 and r["signals"]["delta_liquid"] == 0
    assert r["signals"]["delta_turn"] == 1
    assert r["f8"] == 2 and r["f9_raw"] == 2


def test_piotroski_unchanged_leverage_is_not_positive():
    cur, prev = _years()
    cur.update(long_term_debt=0)
    prev.update(long_term_debt=0)
    assert piotroski_f(cur, prev)["signals"]["delta_lever"] == 0  # Δ = 0 (< 0 değil)


def test_piotroski_delta_lever_requires_same_debt_tag():
    cur, prev = _years()
    cur["long_term_debt_tag"], prev["long_term_debt_tag"] = "LongTermDebt", "LongTermDebt"
    assert piotroski_f(cur, prev)["signals"]["delta_lever"] == 1
    prev["long_term_debt_tag"] = "LongTermDebtNoncurrent"
    r = piotroski_f(cur, prev)
    assert r["signals"]["delta_lever"] is None and "delta_lever" in r["missing"]


def test_piotroski_f8_excludes_eq_offer_and_scales():
    cur, prev = _years()
    cur["equity_issuance"] = None   # etiket yok ≠ ihraç yok: eq_offer eksik
    r = piotroski_f(cur, prev)
    assert r["signals"]["eq_offer"] is None
    assert r["f8"] == 8 and r["f9_raw"] is None  # F9 yalnızca 9 sinyal tamsa
    cur["long_term_debt"] = None     # delta_lever de yok → 7/8 sinyal, 7 olumlu
    r = piotroski_f(cur, prev)
    assert r["available8"] == 7 and r["f8"] == pytest.approx(7 * 8 / 7)
    cur["gross_profit"] = None       # 6/8 sinyal (sınır)
    cur["current_assets"] = 100      # delta_liquid = 0 → 5 olumlu
    r = piotroski_f(cur, prev)
    assert r["available8"] == F8_MIN_SIGNALS and r["f8"] == pytest.approx(5 * 8 / 6)
    assert set(F8_SIGNALS) == set(F_SIGNALS) - {"eq_offer"}


def test_piotroski_f8_below_six_signals_is_none():
    cur, prev = _years()
    for k in ("long_term_debt", "gross_profit", "current_assets"):
        cur[k] = None                # 5/8 sinyal
    r = piotroski_f(cur, prev)
    assert r["available8"] == 5 and r["f8"] is None and "5/8" in r["reason"]


def test_piotroski_missing_beginning_assets_drops_scaled_signals():
    cur, prev = _years()
    cur["total_assets_begin"] = None
    r = piotroski_f(cur, prev)
    assert set(r["missing"]) == {"roa", "cfo", "delta_roa", "delta_lever", "delta_turn"}
    assert r["f8"] is None and r["f9_raw"] is None


def test_piotroski_no_prior_year():
    cur, _ = _years()
    r = piotroski_f(cur, {})
    assert r["f8"] is None
    assert r["signals"]["roa"] == 1 and r["signals"]["cfo"] == 1 and r["signals"]["accrual"] == 1
    assert r["signals"]["eq_offer"] == 1 and r["available"] == 4
