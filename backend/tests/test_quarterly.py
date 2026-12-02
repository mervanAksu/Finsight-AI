"""xbrl.extract_quarterly birim testleri (FR-05, sözleşme v1.7). Sentetik companyfacts; ağ yok.

Gerçek MSFT / AAPL verisiyle doğrulama: test_golden_financials.py.
"""

from datetime import date

import pytest

from finsight.xbrl import (METHOD_DERIVED, METHOD_Q4, METHOD_REPORTED, METHOD_YTD,
                           REASON_Q_GAP, REASON_Q_NO_BALANCE, REASON_Q_NO_PREV, REASON_Q_NO_TAG,
                           REASON_Q_NONE, REASON_Q_RESTATED_MIX, extract_quarterly)

REV = "RevenueFromContractWithCustomerExcludingAssessedTax"


def fact(start, end, val, form="10-Q", filed=None, accn=None):
    f = {"end": end, "val": val, "form": form, "filed": filed or end,
         "accn": accn or f"acc-{form}-{end}-{start}"}
    if start:
        f["start"] = start
    return f


def cf(**tags) -> dict:
    return {"facts": {"us-gaap": {t: {"units": {"USD": facts}} for t, facts in tags.items()}}}


# Takvim yılı şirketi, 2024 ve 2025 mali yılları. Gelir: 10-Q'larda 3 aylık + YTD, Q4 yok.
def revenue_facts():
    return [
        fact("2024-01-01", "2024-12-31", 400, "10-K", "2025-02-01"),
        fact("2024-01-01", "2024-03-31", 90), fact("2024-04-01", "2024-06-30", 100),
        fact("2024-01-01", "2024-06-30", 190), fact("2024-07-01", "2024-09-30", 105),
        fact("2024-01-01", "2024-09-30", 295),
        fact("2025-01-01", "2025-12-31", 480, "10-K", "2026-02-01"),
        fact("2025-01-01", "2025-03-31", 110), fact("2025-04-01", "2025-06-30", 120),
        fact("2025-01-01", "2025-06-30", 230), fact("2025-07-01", "2025-09-30", 115),
        fact("2025-01-01", "2025-09-30", 345),
        fact("2026-01-01", "2026-03-31", 132),
    ]


def values(res, metric="revenue"):
    return [(v["period_end"], v["value"], v["method"]) for v in res["metrics"][metric]["values"]]


def test_reported_quarters_and_q4_from_annual_minus_nine_months():
    res = extract_quarterly(cf(**{REV: revenue_facts()}), 12)
    assert values(res)[-5:] == [
        (date(2025, 3, 31), 110, METHOD_REPORTED), (date(2025, 6, 30), 120, METHOD_REPORTED),
        (date(2025, 9, 30), 115, METHOD_REPORTED), (date(2025, 12, 31), 135, METHOD_Q4),
        (date(2026, 3, 31), 132, METHOD_REPORTED)]
    q4 = res["metrics"]["revenue"]["values"][-2]
    assert [p["role"] for p in q4["parts"]] == ["annual", "ytd_previous"]
    assert [p["value"] for p in q4["parts"]] == [480, 345]
    # Mali dönem etiketleri: takvim yılı → MY = yıl; açık yıl (10-K yok) da doğru numaralanır
    assert [(q["fiscal_year"], q["fiscal_quarter"]) for q in res["quarters"][-5:]] == [
        (2025, 1), (2025, 2), (2025, 3), (2025, 4), (2026, 1)]


def test_changes_hand_computed_and_first_shown_quarter_uses_hidden_history():
    res = extract_quarterly(cf(**{REV: revenue_facts()}), 2)
    prev, last = res["metrics"]["revenue"]["values"]  # eskiden yeniye
    assert len(res["quarters"]) == 2
    assert last["qoq"] == pytest.approx(132 / 135 - 1)
    assert last["yoy"] == pytest.approx(132 / 110 - 1)
    # Gösterilen ilk çeyreğin (2025 Q4) değişimleri gizli geçmişten hesaplanır
    assert prev["qoq"] == pytest.approx(135 / 115 - 1)
    assert prev["yoy"] == pytest.approx(135 / (400 - 295) - 1)


def test_ytd_only_reporting_uses_ytd_difference():
    """Nakit akışını yalnızca YTD raporlayan şirket: Q2 = 6 ay − 3 ay, Q3 = 9 ay − 6 ay."""
    ocf = [fact("2025-01-01", "2025-12-31", 100, "10-K", "2026-02-01"),
           fact("2025-01-01", "2025-03-31", 20), fact("2025-01-01", "2025-06-30", 45),
           fact("2025-01-01", "2025-09-30", 70)]
    res = extract_quarterly(cf(**{REV: revenue_facts(),
                                  "NetCashProvidedByUsedInOperatingActivities": ocf}), 12)
    got = {v["period_end"]: (v["value"], v["method"])
           for v in res["metrics"]["operating_cash_flow"]["values"]}
    assert got[date(2025, 3, 31)] == (20, METHOD_REPORTED)  # Q1: 3 ay = YTD
    assert got[date(2025, 6, 30)] == (25, METHOD_YTD)
    assert got[date(2025, 9, 30)] == (25, METHOD_YTD)
    assert got[date(2025, 12, 31)] == (30, METHOD_Q4)


def test_missing_middle_quarter_is_not_bridged():
    """2. çeyrek hiç raporlanmamışsa 3. çeyrek '9 ay − 3 ay' (iki çeyrek) ile türetilmez."""
    facts = [fact("2025-01-01", "2025-12-31", 480, "10-K", "2026-02-01"),
             fact("2025-01-01", "2025-03-31", 110), fact("2025-01-01", "2025-09-30", 345)]
    res = extract_quarterly(cf(**{REV: facts}), 12)
    got = {v["period_end"]: v for v in res["metrics"]["revenue"]["values"]}
    assert got[date(2025, 9, 30)]["value"] is None
    assert got[date(2025, 9, 30)]["reason"] == REASON_Q_GAP
    assert got[date(2025, 12, 31)]["value"] == 135  # Q4 = yıllık − 9 ay yine hesaplanır


def test_missing_previous_ytd_gives_reason_not_zero():
    """Q3'ün 3 aylık değeri ve 6 aylık YTD'si yok, 9 aylık var: değer None + neden (0 değil)."""
    facts = [fact("2025-01-01", "2025-12-31", 480, "10-K", "2026-02-01"),
             fact("2025-01-01", "2025-03-31", 110), fact("2025-04-01", "2025-06-30", 120),
             fact("2025-01-01", "2025-09-30", 345)]
    res = extract_quarterly(cf(**{REV: facts}), 12)
    q3 = next(v for v in res["metrics"]["revenue"]["values"]
              if v["period_end"] == date(2025, 9, 30))
    assert q3["value"] is None and q3["reason"] == REASON_Q_NO_PREV


def test_restated_quarter_uses_latest_filing_and_keeps_original():
    facts = revenue_facts() + [fact("2025-04-01", "2025-06-30", 125, filed="2026-08-01",
                                    accn="acc-restated")]
    res = extract_quarterly(cf(**{REV: facts}), 12)
    q2 = next(v for v in res["metrics"]["revenue"]["values"]
              if v["period_end"] == date(2025, 6, 30))
    assert q2["value"] == 125 and q2["accession_no"] == "acc-restated"
    assert q2["parts"][0]["restated"] is True and q2["parts"][0]["original_value"] == 120


def test_only_primary_tag_is_used():
    """Birincil etiket (en son yıllık) RevenueFromContract...; eski 'Revenues' etiketindeki
    çeyrekler karıştırılmaz."""
    old = [fact("2023-01-01", "2023-12-31", 999, "10-K", "2024-02-01"),
           fact("2026-01-01", "2026-03-31", 777)]  # yanlış etiketten yeni çeyrek
    res = extract_quarterly(cf(**{REV: revenue_facts(), "Revenues": old}), 12)
    assert res["metrics"]["revenue"]["tag"] == REV
    assert values(res)[-1] == (date(2026, 3, 31), 132, METHOD_REPORTED)


def test_zero_and_negative_bases():
    ni = [fact("2025-01-01", "2025-12-31", -10, "10-K", "2026-02-01"),
          fact("2025-01-01", "2025-03-31", 0), fact("2025-04-01", "2025-06-30", -5),
          fact("2025-01-01", "2025-06-30", -5), fact("2025-07-01", "2025-09-30", 5),
          fact("2025-01-01", "2025-09-30", 0)]
    res = extract_quarterly(cf(**{REV: revenue_facts(), "NetIncomeLoss": ni}), 12)
    got = {v["period_end"]: v for v in res["metrics"]["net_income"]["values"]}
    assert got[date(2025, 6, 30)]["qoq"] is None          # taban 0 → None (sıfır değil)
    assert got[date(2025, 9, 30)]["qoq"] == pytest.approx((5 - (-5)) / 5)  # |taban|
    assert got[date(2025, 12, 31)]["value"] == -10 and got[date(2025, 12, 31)]["method"] == METHOD_Q4


def test_balance_sheet_items_and_missing_balance_reason():
    assets = [fact(None, "2025-12-31", 1000, "10-K", "2026-02-01"),
              fact(None, "2025-09-30", 950), fact(None, "2024-12-31", 900, "10-K", "2025-02-01")]
    res = extract_quarterly(cf(**{REV: revenue_facts(), "Assets": assets}), 12)
    got = {v["period_end"]: v for v in res["metrics"]["total_assets"]["values"]}
    assert got[date(2025, 12, 31)]["value"] == 1000
    assert got[date(2025, 12, 31)]["yoy"] == pytest.approx(1000 / 900 - 1)
    assert got[date(2025, 9, 30)]["qoq"] is None  # 30 Haziran bilançosu yok
    assert got[date(2025, 6, 30)]["value"] is None
    assert got[date(2025, 6, 30)]["reason"] == REASON_Q_NO_BALANCE
    # Hiç verisi olmayan kalem: etiket yok nedeni, değerler None
    assert res["metrics"]["stockholders_equity"]["reason"] == REASON_Q_NO_TAG
    assert all(v["value"] is None for v in res["metrics"]["stockholders_equity"]["values"])


def test_52_53_week_fiscal_year_labels():
    """Eylül sonuna yakın biten 52–53 haftalık yıl (Apple tipi): MY = bitiş yılı."""
    facts = [fact("2024-09-29", "2025-09-27", 400, "10-K", "2025-11-01"),
             fact("2024-09-29", "2024-12-28", 120), fact("2024-12-29", "2025-03-29", 90),
             fact("2024-09-29", "2025-03-29", 210), fact("2025-03-30", "2025-06-28", 85),
             fact("2024-09-29", "2025-06-28", 295), fact("2025-09-28", "2025-12-27", 140)]
    res = extract_quarterly(cf(**{REV: facts}), 12)
    assert [(q["period_end"], q["fiscal_year"], q["fiscal_quarter"]) for q in res["quarters"]] == [
        (date(2024, 12, 28), 2025, 1), (date(2025, 3, 29), 2025, 2),
        (date(2025, 6, 28), 2025, 3), (date(2025, 9, 27), 2025, 4),
        (date(2025, 12, 27), 2026, 1)]
    assert values(res)[3] == (date(2025, 9, 27), 105, METHOD_Q4)


def test_no_quarterly_data():
    res = extract_quarterly(cf(), 8)
    assert res == {"quarters": [], "metrics": {}, "reason": REASON_Q_NONE}


# --------------------------------------------------------------------------- 1. inceleme turu


def test_twelve_month_column_in_10q_is_not_a_fiscal_year():
    """Bulgu 1 (yüksek): 10-Q'daki "son on iki ay" sütunu sahte mali yıl oluşturmamalı;
    2026-03-31 çeyreği MY2026 Ç1 kalmalı ve raporlanan 132 değeri korunmalı."""
    facts = revenue_facts() + [fact("2025-04-01", "2026-03-31", 492)]  # 10-Q, 12 ay
    res = extract_quarterly(cf(**{REV: facts}), 12)
    assert values(res)[-1] == (date(2026, 3, 31), 132, METHOD_REPORTED)
    assert [(q["fiscal_year"], q["fiscal_quarter"]) for q in res["quarters"][-5:]] == [
        (2025, 1), (2025, 2), (2025, 3), (2025, 4), (2026, 1)]


def test_reported_quarter_kept_when_previous_quarter_missing():
    """Bulgu 2: Ç1 hiç raporlanmamış (etiket yıl ortasında başlamış); Ç2'nin 3 aylık
    raporlanmış değeri yine kullanılır, başlangıcı kaydın kendisinden gelir."""
    facts = [fact("2025-01-01", "2025-12-31", 480, "10-K", "2026-02-01"),
             fact("2025-04-01", "2025-06-30", 120), fact("2025-01-01", "2025-06-30", 230)]
    res = extract_quarterly(cf(**{REV: facts}), 12)
    q2 = next(v for v in res["metrics"]["revenue"]["values"]
              if v["period_end"] == date(2025, 6, 30))
    assert (q2["value"], q2["method"], q2["period_start"]) == (
        120, METHOD_REPORTED, date(2025, 4, 1))
    row = next(q for q in res["quarters"] if q["period_end"] == date(2025, 6, 30))
    assert row["period_start"] == date(2025, 4, 1)  # bulgu 3: 6 aylık aralık değil


def test_quarter_row_start_not_taken_from_gap_item():
    """Bulgu 3: değeri olmayan (boşluk) öğenin başlangıcı çeyrek satırına yazılmaz."""
    facts = [fact("2025-01-01", "2025-12-31", 480, "10-K", "2026-02-01"),
             fact("2025-01-01", "2025-03-31", 110), fact("2025-01-01", "2025-09-30", 345)]
    res = extract_quarterly(cf(**{REV: facts}), 12)
    row = next(q for q in res["quarters"] if q["period_end"] == date(2025, 9, 30))
    assert row["period_start"] is None


def test_restated_annual_with_unrestated_nine_months_is_not_derived():
    """Bulgu 4: yıllık değer sonraki 10-K'da 480 → 470 düzeltilmiş, 9 aylık YTD düzeltilmemiş
    (345). Fark (125) düzeltmenin tamamını Ç4'e yükler; değer üretilmez, neden yazılır."""
    facts = revenue_facts() + [fact("2025-01-01", "2025-12-31", 470, "10-K", "2027-02-01",
                                    accn="acc-10k-next")]
    res = extract_quarterly(cf(**{REV: facts}), 12)
    q4 = next(v for v in res["metrics"]["revenue"]["values"]
              if v["period_end"] == date(2025, 12, 31))
    assert q4["value"] is None and q4["reason"] == REASON_Q_RESTATED_MIX
    assert [p["restated"] for p in q4["parts"]] == [True, False]


def test_fiscal_year_name_from_sec_fy_for_retailer():
    """Bulgu 7: Şubat başında yıl kapatan şirket 2025-02-01'de biten yıla kendi 10-K'sında
    fy=2024 der; çeyrek adları buna uyar (bitiş yılı 2025 değil)."""
    def k(start, end, val, filed, fy):
        f = fact(start, end, val, "10-K", filed)
        f["fy"] = fy
        return f
    facts = [k("2024-02-04", "2025-02-01", 400, "2025-03-15", 2024),
             k("2024-02-04", "2025-02-01", 400, "2026-03-15", 2025),  # sonraki 10-K karşılaştırması
             fact("2024-02-04", "2024-05-04", 95), fact("2024-05-05", "2024-08-03", 100),
             fact("2024-02-04", "2024-08-03", 195), fact("2024-08-04", "2024-11-02", 100),
             fact("2024-02-04", "2024-11-02", 295), fact("2025-02-02", "2025-05-03", 105)]
    res = extract_quarterly(cf(**{REV: facts}), 12)
    assert [(q["fiscal_year"], q["fiscal_quarter"]) for q in res["quarters"]] == [
        (2024, 1), (2024, 2), (2024, 3), (2024, 4), (2025, 1)]


def test_total_liabilities_derived_when_tag_missing():
    """Bulgu 9: Liabilities etiketi yoksa (AMD) çeyrek sonu toplam yükümlülük, yıllık seride
    olduğu gibi (yükümlülük + özkaynak) − özkaynak ile türetilir; parçalar izlenebilir."""
    lse = [fact(None, "2025-12-31", 1000, "10-K", "2026-02-01"), fact(None, "2025-09-30", 950)]
    eq = [fact(None, "2025-12-31", 600, "10-K", "2026-02-01"), fact(None, "2025-09-30", 580)]
    res = extract_quarterly(cf(**{REV: revenue_facts(), "LiabilitiesAndStockholdersEquity": lse,
                                  "StockholdersEquity": eq}), 12)
    got = {v["period_end"]: v for v in res["metrics"]["total_liabilities"]["values"]}
    v = got[date(2025, 12, 31)]
    assert (v["value"], v["method"], v["tag"]) == (400, METHOD_DERIVED, "derived")
    assert [p["metric"] for p in v["parts"]] == ["liabilities_and_equity", "total_equity"]
    assert got[date(2025, 9, 30)]["value"] == 370
    assert v["qoq"] == pytest.approx(400 / 370 - 1)
    assert res["metrics"]["total_liabilities"]["reason"] is None


# --------------------------------------------------------------------------- 2. inceleme turu


def _annual(start, end, val, filed, fy, accn=None):
    f = fact(start, end, val, "10-K", filed, accn)
    f["fy"] = fy
    return f


def test_fiscal_year_names_never_repeat():
    """Eski yılların kendi 10-K'sı etikette yok (etiket değişikliği / yeni halka arz: yılları ilk
    raporlayan 2025 10-K'sı, fy=2025) ve 2024'ün kendi 10-K'sında SEC fy hatalı (2023). Adlar
    en son 10-K'dan tek bir farkla verilir: art arda, tekrarsız."""
    facts = [
        _annual("2023-01-01", "2023-12-31", 300, "2025-02-01", 2025, "k25"),  # karşılaştırma
        _annual("2024-01-01", "2024-12-31", 350, "2025-02-01", 2025, "k25"),
        _annual("2024-01-01", "2024-12-31", 350, "2025-01-15", 2023, "k24"),  # hatalı fy
        _annual("2025-01-01", "2025-12-31", 480, "2026-02-01", 2025, "k26"),
        fact("2023-10-01", "2023-12-31", 80), fact("2024-01-01", "2024-03-31", 85),
        fact("2024-10-01", "2024-12-31", 90), fact("2025-01-01", "2025-03-31", 110),
        fact("2026-01-01", "2026-03-31", 132)]
    res = extract_quarterly(cf(**{REV: facts}), 12)
    labels = [(q["fiscal_year"], q["fiscal_quarter"]) for q in res["quarters"]]
    assert labels == [(2023, 4), (2024, 1), (2024, 4), (2025, 1), (2025, 4), (2026, 1)]
    assert len(set(labels)) == len(labels)


def test_rounding_difference_is_not_a_restatement():
    """Yıllık değer sonraki 10-K'da 480.000 → 480.200 (birim yuvarlaması, %0,04): Ç4 yine
    türetilir; %0,1 üzerindeki gerçek düzeltme (test_restated_annual…) türetilmez."""
    base = [f for f in revenue_facts() if not (f["form"] == "10-K" and f["end"] == "2025-12-31")]
    base = [dict(f, val=f["val"] * 1000) for f in base]
    facts = base + [fact("2025-01-01", "2025-12-31", 480_000, "10-K", "2026-02-01"),
                    fact("2025-01-01", "2025-12-31", 480_200, "10-K", "2027-02-01", "k-next")]
    res = extract_quarterly(cf(**{REV: facts}), 12)
    q4 = next(v for v in res["metrics"]["revenue"]["values"]
              if v["period_end"] == date(2025, 12, 31))
    assert q4["value"] == 480_200 - 345_000 and q4["method"] == METHOD_Q4
    assert q4["parts"][0]["restated"] is True  # izlenebilirlik korunur


@pytest.mark.parametrize("restated_ytd,derived", [(348, False), (515, True), (480, False)])
def test_both_parts_restated_only_consistent_restatements_are_derived(restated_ytd, derived):
    """İkisi de düzenlenmiş: yıllık 480 → 720 (+%50). 9 aylık 345 → 348 (+%0,9) ise farklı
    tanım, türetilmez; 345 → 515 (+%49) ise aynı kapsam, türetilir (FR-05, NFR-06)."""
    facts = revenue_facts() + [
        fact("2025-01-01", "2025-12-31", 720, "10-K", "2027-02-01", accn="acc-10k-next"),
        fact("2025-01-01", "2025-09-30", restated_ytd, "10-Q", "2026-11-01", accn="acc-q-next")]
    res = extract_quarterly(cf(**{REV: facts}), 12)
    q4 = next(v for v in res["metrics"]["revenue"]["values"]
              if v["period_end"] == date(2025, 12, 31))
    assert [p["restated"] for p in q4["parts"]] == [True, True]
    if derived:
        assert q4["value"] == 720 - 515 and q4["reason"] is None
    else:
        assert q4["value"] is None and q4["reason"] == REASON_Q_RESTATED_MIX


def test_derived_total_liabilities_parts_carry_restatement():
    end = "2025-12-31"
    tags = {REV: revenue_facts(),
            "LiabilitiesAndStockholdersEquity": [
                fact(None, end, 1000, "10-K", "2026-02-01"),
                fact(None, end, 1050, "10-Q", "2026-05-01", accn="acc-restated")],
            "StockholdersEquity": [fact(None, end, 400, "10-K", "2026-02-01")]}
    res = extract_quarterly(cf(**tags), 12)
    v = next(v for v in res["metrics"]["total_liabilities"]["values"]
             if v["period_end"] == date(2025, 12, 31))
    assert v["method"] == METHOD_DERIVED and v["value"] == 650
    lse = next(p for p in v["parts"] if p["metric"] == "liabilities_and_equity")
    assert lse["restated"] is True and lse["original_value"] == 1000


def test_equal_absolute_restatements_keep_derived_quarter():
    """Düzeltmenin tamamı ilk 9 aydaysa (+50 / +50) Ç4 değişmez ve türetilir."""
    facts = revenue_facts() + [
        fact("2025-01-01", "2025-12-31", 530, "10-K", "2027-02-01", accn="acc-10k-next"),
        fact("2025-01-01", "2025-09-30", 395, "10-Q", "2026-11-01", accn="acc-q-next")]
    res = extract_quarterly(cf(**{REV: facts}), 12)
    q4 = next(v for v in res["metrics"]["revenue"]["values"]
              if v["period_end"] == date(2025, 12, 31))
    assert q4["value"] == 135


def test_restatement_conflict_measures_the_quarter():
    from finsight.xbrl import _restatement_conflict

    def part(original, value):
        return {"value": value, "original_value": original, "restated": True}

    assert _restatement_conflict(part(480, 504), part(345, 345.5)) is True
    assert _restatement_conflict(part(480, 48), part(345, 40.5)) is True
    assert _restatement_conflict(part(480, 240), part(345, 175)) is False
