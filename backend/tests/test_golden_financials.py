"""Altın değer testleri: gerçek SEC verisi ↔ 10-K / 10-Q tabloları (B4; FR-05, FR-06, NFR-06).

Girdi: ``fixtures/real/*_companyfacts.json`` — SEC companyfacts API yanıtının küçültülmüş hali
(yalnızca xbrl.METRICS etiketleri, USD, 10-K/10-Q, 2022-06 sonrası; kayıtlar değiştirilmedi).
Ağa çıkılmaz.

Beklenen değerler companyfacts'ten DEĞİL, başvurunun kendisinden alınmıştır: 10-K / 10-Q
belgesindeki finansal tablolar (gelir tablosu, bilanço, nakit akış tablosu) satır satır
okunmuş, milyon USD olarak buraya yazılmıştır:

- MSFT 10-K, mali yıl sonu 2026-06-30, accession 0001193125-26-323660 (msft-20260630.htm)
- MSFT 10-Q, çeyrek sonu 2026-09-30, accession 0001193125-26-436133 (msft-20260930.htm)
- AAPL 10-K, mali yıl sonu 2026-09-26, accession 0000320193-26-000026 (aapl-20260926.htm)
- NVDA 10-K, mali yıl sonu 2026-01-25, accession 0001045810-26-000021 (nvda-20260125.htm)
- NVDA 10-Q, çeyrek sonu 2026-07-26, accession 0001045810-26-000075 (nvda-20260726.htm)
- AMD 10-K, mali yıl sonu 2025-12-27, accession 0000002488-26-000018 (amd-20251227.htm)
- AMD 10-Q, çeyrek sonu 2026-09-26, accession 0000002488-26-000191 (amd-20260926.htm)

NVDA / AMD fixture'ları ``backend/.sec_cache`` içindeki önbellekli companyfacts yanıtından aynı
kuralla küçültüldü (METRICS + LiabilitiesAndStockholdersEquity etiketleri, USD, 10-K/10-Q ve
/A biçimleri, 2022-06 sonrası); kayıtlar değiştirilmedi.

Böylece test, etiket seçimi, dönem eşleştirme, yeniden düzenleme (restatement) seçimi ve TTM
formülünün gerçek veride tabloyla aynı sonucu verdiğini kanıtlar. Oranların beklenen değerleri
de koddan değil, tablo değerlerinden elle (formülle) hesaplanır.
"""

from datetime import date

import pytest
from conftest import load

from finsight.ratios import compute_ratios
from finsight.xbrl import dynamic_from_companyfacts, extract_all

M = 1_000_000  # tablolar milyon USD

# ---- MSFT 10-K (FY2026, FY2025, FY2024 sütunları) ----
MSFT_FY = {date(2026, 6, 30): "FY2026", date(2025, 6, 30): "FY2025", date(2024, 6, 30): "FY2024"}
MSFT_10K_ACC = "0001193125-26-323660"
MSFT_TABLE = {
    "revenue": {"FY2026": 331_839, "FY2025": 281_724, "FY2024": 245_122},
    "cost_of_revenue": {"FY2026": 106_374, "FY2025": 87_831, "FY2024": 74_114},
    "gross_profit": {"FY2026": 225_465, "FY2025": 193_893, "FY2024": 171_008},
    "operating_income": {"FY2026": 155_237, "FY2025": 128_528, "FY2024": 109_433},
    "net_income": {"FY2026": 133_749, "FY2025": 101_832, "FY2024": 88_136},
    "operating_cash_flow": {"FY2026": 182_935, "FY2025": 136_162, "FY2024": 118_548},
    "capex": {"FY2026": 115_948, "FY2025": 64_551, "FY2024": 44_477},
    "total_assets": {"FY2026": 758_376, "FY2025": 619_003},
    "current_assets": {"FY2026": 207_710, "FY2025": 191_131},
    "current_liabilities": {"FY2026": 168_825, "FY2025": 141_218},
    "total_liabilities": {"FY2026": 315_989, "FY2025": 275_524},
    "stockholders_equity": {"FY2026": 442_387, "FY2025": 343_479, "FY2024": 268_477},
}

# ---- MSFT 10-Q (Q1 FY2027: 2026-07-01..2026-09-30 ve önceki yılın aynı çeyreği) ----
MSFT_10Q_ACC = "0001193125-26-436133"
MSFT_Q = {
    "revenue": (92_279, 77_673),
    "net_income": (36_629, 27_747),
    "operating_income": (45_915, 37_961),
    "operating_cash_flow": (58_000, 45_057),
}
MSFT_Q_BALANCE = {"total_assets": 779_403, "total_liabilities": 308_894,
                  "stockholders_equity": 470_509}

# ---- AAPL 10-K (FY2026, FY2025, FY2024 sütunları) ----
AAPL_FY = {date(2026, 9, 26): "FY2026", date(2025, 9, 27): "FY2025", date(2024, 9, 28): "FY2024"}
AAPL_10K_ACC = "0000320193-26-000026"
AAPL_TABLE = {
    "revenue": {"FY2026": 478_834, "FY2025": 416_161, "FY2024": 391_035},
    "cost_of_revenue": {"FY2026": 245_232, "FY2025": 220_960, "FY2024": 210_352},
    "gross_profit": {"FY2026": 233_602, "FY2025": 195_201, "FY2024": 180_683},
    "operating_income": {"FY2026": 158_063, "FY2025": 133_050, "FY2024": 123_216},
    "net_income": {"FY2026": 132_175, "FY2025": 112_010, "FY2024": 93_736},
    "operating_cash_flow": {"FY2026": 145_097, "FY2025": 111_482, "FY2024": 118_254},
    "capex": {"FY2026": 9_041, "FY2025": 12_715, "FY2024": 9_447},
    "total_assets": {"FY2026": 404_548, "FY2025": 359_241},
    "current_assets": {"FY2026": 173_857, "FY2025": 147_957},
    "current_liabilities": {"FY2026": 169_915, "FY2025": 165_631},
    "total_liabilities": {"FY2026": 292_455, "FY2025": 285_508},
    "stockholders_equity": {"FY2026": 112_093, "FY2025": 73_733, "FY2024": 56_950},
}

# ---- NVDA 10-K (FY2026, FY2025, FY2024 sütunları), accession 0001045810-26-000021 ----
# Kaynak tablolar (nvda-20260125.htm): "Consolidated Statements of Income" (gelir tablosu),
# "Consolidated Balance Sheets" (bilanço; yalnızca FY2026/FY2025 sütunları), "Consolidated
# Statements of Cash Flows" (nakit akış) ve "Consolidated Statements of Shareholders' Equity"
# (FY2024 özkaynağı: "Balances as of Jan 28, 2024" satırı).
NVDA_FY = {date(2026, 1, 25): "FY2026", date(2025, 1, 26): "FY2025", date(2024, 1, 28): "FY2024"}
NVDA_10K_ACC = "0001045810-26-000021"
NVDA_TABLE = {
    # Gelir tablosu: "Revenue", "Cost of revenue", "Gross profit", "Operating income", "Net income"
    "revenue": {"FY2026": 215_938, "FY2025": 130_497, "FY2024": 60_922},
    "cost_of_revenue": {"FY2026": 62_475, "FY2025": 32_639, "FY2024": 16_621},
    "gross_profit": {"FY2026": 153_463, "FY2025": 97_858, "FY2024": 44_301},
    "operating_income": {"FY2026": 130_387, "FY2025": 81_453, "FY2024": 32_972},
    "net_income": {"FY2026": 120_067, "FY2025": 72_880, "FY2024": 29_760},
    # Nakit akış: "Net cash provided by operating activities"
    "operating_cash_flow": {"FY2026": 102_718, "FY2025": 64_089, "FY2024": 28_090},
    # Nakit akış: "Purchases related to property and equipment and intangible assets" (NVDA
    # ayrı bir PP&E satırı vermez; satır PaymentsToAcquireProductiveAssets ile etiketli).
    "capex": {"FY2026": 6_042, "FY2025": 3_236, "FY2024": 1_069},
    # Bilanço: "Total assets", "Total current assets", "Total current liabilities",
    # "Total liabilities"
    "total_assets": {"FY2026": 206_803, "FY2025": 111_601},
    "current_assets": {"FY2026": 125_605, "FY2025": 80_126},
    "current_liabilities": {"FY2026": 32_163, "FY2025": 18_047},
    "total_liabilities": {"FY2026": 49_510, "FY2025": 32_274},
    # Bilanço "Total shareholders' equity"; FY2024 özkaynak tablosundan
    "stockholders_equity": {"FY2026": 157_293, "FY2025": 79_327, "FY2024": 42_978},
}

# ---- NVDA 10-Q (Q2 MY2027, "Six Months Ended" Jul 26, 2026 ve Jul 27, 2025 sütunları) ----
# Kaynak: nvda-20260726.htm, accession 0001045810-26-000075 — "Condensed Consolidated Statements
# of Income", "Condensed Consolidated Statements of Cash Flows", "Condensed Consolidated Balance
# Sheets". NVDA'da Q2 YTD = 6 ay.
NVDA_10Q_ACC = "0001045810-26-000075"
NVDA_YTD = {
    "revenue": (177_837, 90_805),
    "cost_of_revenue": (44_538, 30_284),
    "gross_profit": (133_299, 60_521),
    "operating_income": (117_270, 50_078),
    "net_income": (118_010, 45_197),
    "operating_cash_flow": (74_421, 42_779),
    "capex": (4_434, 3_122),
}
NVDA_Q_BALANCE = {"total_assets": 320_272, "current_assets": 197_412,
                  "current_liabilities": 43_019, "total_liabilities": 91_288,
                  "stockholders_equity": 228_984}
# Aynı gelir tablosunun "Three Months Ended" sütunları (bu çeyrek, geçen yılın aynı çeyreği)
NVDA_Q2_3M = {"revenue": (96_221, 46_743), "net_income": (59_688, 26_422),
              "operating_income": (63_734, 28_440)}

# ---- AMD 10-K (FY2025, FY2024, FY2023 sütunları), accession 0000002488-26-000018 ----
# Kaynak tablolar (amd-20251227.htm): "Consolidated Statements of Operations", "Consolidated
# Balance Sheets" (yalnızca FY2025/FY2024), "Consolidated Statements of Cash Flows",
# "Consolidated Statements of Stockholders' Equity" (FY2023 "Total stockholders' equity").
AMD_FY = {date(2025, 12, 27): "FY2025", date(2024, 12, 28): "FY2024", date(2023, 12, 30): "FY2023"}
AMD_10K_ACC = "0000002488-26-000018"
AMD_TABLE = {
    # Gelir tablosu: "Net revenue"
    "revenue": {"FY2025": 34_639, "FY2024": 25_785, "FY2023": 22_680},
    # Gelir tablosu: "Total cost of sales" (= "Cost of sales" + satış maliyetindeki
    # "Amortization of acquisition-related intangibles"); brüt kâr bu toplamdan hesaplanır.
    "cost_of_revenue": {"FY2025": 17_487, "FY2024": 13_060, "FY2023": 12_220},
    "gross_profit": {"FY2025": 17_152, "FY2024": 12_725, "FY2023": 10_460},
    "operating_income": {"FY2025": 3_694, "FY2024": 1_900, "FY2023": 401},
    # "Net income" (durdurulan faaliyetler dahil: FY2025'te 66 milyon USD)
    "net_income": {"FY2025": 4_335, "FY2024": 1_641, "FY2023": 854},
    # Nakit akış: "Net cash provided by operating activities" (sürdürülen + durdurulan toplamı;
    # FY2025 sürdürülen faaliyetler satırı 6,493)
    "operating_cash_flow": {"FY2025": 7_709, "FY2024": 3_041, "FY2023": 1_667},
    # Nakit akış: sürdürülen faaliyetler yatırım bölümündeki "Purchases of property and
    # equipment" satırı. FY2025'te durdurulan faaliyetler bölümünde ayrıca (38) vardır;
    # PaymentsToAcquirePropertyPlantAndEquipment yalnızca sürdürülen satırı etiketler.
    "capex": {"FY2025": 974, "FY2024": 636, "FY2023": 546},
    "total_assets": {"FY2025": 76_926, "FY2024": 69_226},
    "current_assets": {"FY2025": 26_947, "FY2024": 19_049},
    "current_liabilities": {"FY2025": 9_455, "FY2024": 7_281},
    # AMD bilançosunda "Total liabilities" satırı YOKTUR; değer bilançodaki yükümlülük
    # satırlarının elle toplamıdır (cari 9,455 + uzun vadeli borç 2,348 + kira 625 + ertelenmiş
    # vergi 313 + diğer 1,186; FY2024: 7,281 + 1,721 + 491 + 349 + 1,816) ve
    # "Total liabilities and stockholders' equity" − "Total stockholders' equity" ile aynıdır.
    "total_liabilities": {"FY2025": 13_927, "FY2024": 11_658},
    "stockholders_equity": {"FY2025": 62_999, "FY2024": 57_568, "FY2023": 55_892},
}

# ---- AMD 10-Q (Q3 MY2026, "Nine Months Ended" September 26, 2026 / September 27, 2025) ----
# Kaynak: amd-20260926.htm, accession 0000002488-26-000191 — "Condensed Consolidated Statements
# of Operations", "Condensed Consolidated Statements of Cash Flows", "Condensed Consolidated
# Balance Sheets".
AMD_10Q_ACC = "0000002488-26-000191"
AMD_YTD = {
    "revenue": (35_166, 24_369),
    "cost_of_revenue": (16_337, 12_794),  # "Total cost of sales"
    "gross_profit": (18_829, 11_575),
    "operating_income": (6_298, 1_942),
    "net_income": (6_108, 2_824),
    "operating_cash_flow": (6_523, 5_109),  # toplam satır (2025: 4,189 sürdürülen + 920)
    "capex": (1_845, 752),  # sürdürülen faaliyetler "Purchases of property and equipment"
}
# total_liabilities: tabloda toplam satırı yok; 14,486 + 7,079 + 1,837 + 295 + 2,726
AMD_Q_BALANCE = {"total_assets": 94_812, "current_assets": 39_471,
                 "current_liabilities": 14_486, "total_liabilities": 26_423,
                 "stockholders_equity": 68_389}
AMD_Q3_3M = {"revenue": (13_377, 9_246), "net_income": (2_428, 1_243),
             "operating_income": (2_832, 1_270)}

CASES = {
    "MSFT": ("real/msft_companyfacts.json", MSFT_FY, MSFT_TABLE, MSFT_10K_ACC),
    "AAPL": ("real/aapl_companyfacts.json", AAPL_FY, AAPL_TABLE, AAPL_10K_ACC),
    "NVDA": ("real/nvda_companyfacts.json", NVDA_FY, NVDA_TABLE, NVDA_10K_ACC),
    "AMD": ("real/amd_companyfacts.json", AMD_FY, AMD_TABLE, AMD_10K_ACC),
}


def _cur_prev(fy: dict[date, str]) -> tuple[str, str]:
    """Son ve bir önceki mali yılın sütun etiketi (ör. AMD: FY2025, FY2024)."""
    ends = sorted(fy)
    return fy[ends[-1]], fy[ends[-2]]


def _facts(fixture: str) -> dict:
    return extract_all(load(fixture), years=4)


def _by_end(series: list[dict]) -> dict[date, dict]:
    return {i["period_end"]: i for i in series}


@pytest.mark.parametrize("ticker", sorted(CASES))
def test_annual_items_match_10k_tables(ticker):
    """Her kalem, her dönem: companyfacts'ten çıkarılan değer = 10-K tablosundaki değer."""
    fixture, fy, table, _ = CASES[ticker]
    facts = _facts(fixture)
    mismatches = []
    for metric, cols in table.items():
        got = _by_end(facts[metric])
        for end, label in fy.items():
            if label not in cols:
                continue
            item = got.get(end)
            value = item["value"] if item else None
            if value != cols[label] * M:
                mismatches.append(f"{metric} {label}: beklenen {cols[label] * M}, bulunan {value}")
    assert not mismatches, "\n".join(mismatches)


@pytest.mark.parametrize("ticker", sorted(CASES))
def test_latest_annual_items_cite_the_10k(ticker):
    """NFR-06: son mali yıl değerleri o yılın 10-K'sına (accession) izlenebilir olmalı."""
    fixture, fy, table, acc = CASES[ticker]
    facts = _facts(fixture)
    latest_end = max(fy)
    for metric in table:
        item = _by_end(facts[metric])[latest_end]
        assert item["accession_no"] == acc, metric
        assert item["form"] == "10-K", metric
        assert item["tag"], metric


def _ratio(res: dict, key: str, end: date) -> dict:
    r = next(r for r in res["ratios"] if r["key"] == key)
    return next(v for v in r["values"] if v["period_end"] == end)


@pytest.mark.parametrize("ticker", sorted(CASES))
def test_latest_annual_ratios_match_hand_calculation(ticker):
    """FR-06: 10 oran, tablo değerlerinden elle hesaplanan değere eşit (ROA/ROE ortalama payda)."""
    fixture, fy, t, _ = CASES[ticker]
    res = compute_ratios(_facts(fixture), periods=3)
    end = max(fy)
    cur, prev = _cur_prev(fy)
    expected = {
        "gross_margin": t["gross_profit"][cur] / t["revenue"][cur],
        "operating_margin": t["operating_income"][cur] / t["revenue"][cur],
        "net_margin": t["net_income"][cur] / t["revenue"][cur],
        "roa": t["net_income"][cur] / ((t["total_assets"][cur] + t["total_assets"][prev]) / 2),
        "roe": t["net_income"][cur] / ((t["stockholders_equity"][cur]
                                        + t["stockholders_equity"][prev]) / 2),
        "current_ratio": t["current_assets"][cur] / t["current_liabilities"][cur],
        "debt_to_equity": t["total_liabilities"][cur] / t["stockholders_equity"][cur],
        "liabilities_to_assets": t["total_liabilities"][cur] / t["total_assets"][cur],
        "ocf_to_net_income": t["operating_cash_flow"][cur] / t["net_income"][cur],
        "fcf_margin": (t["operating_cash_flow"][cur] - t["capex"][cur]) / t["revenue"][cur],
    }
    for key, value in expected.items():
        entry = _ratio(res, key, end)
        assert entry["status"] == "ok", (key, entry["reason"])
        assert entry["value"] == pytest.approx(value, rel=1e-9), key
        assert entry["note"] is None, (key, entry["note"])  # ortalama için önceki yıl bulundu


def test_msft_ttm_matches_10k_plus_10q_tables():
    """Aşama 4 TTM: TTM = 10-K yıllık + 10-Q bu yıl çeyrek − 10-Q geçen yıl aynı çeyrek
    (MSFT'de Q1 = YTD). Bilanço kalemleri doğrudan 10-Q bilançosu. Dayanak 10-Q'ya izlenebilir."""
    cf = load("real/msft_companyfacts.json")
    dyn = dynamic_from_companyfacts(cf, extract_all(cf, years=0))
    assert dyn["basis"] == "ttm"
    assert dyn["as_of_period"] == date(2026, 9, 30)
    assert dyn["annual_period"] == date(2026, 6, 30)
    assert dyn["as_of_filing"]["accession_no"] == MSFT_10Q_ACC
    latest = dyn["latest"]
    for metric, (q_cur, q_prior) in MSFT_Q.items():
        expected = (MSFT_TABLE[metric]["FY2026"] + q_cur - q_prior) * M
        assert latest[metric]["basis"] == "ttm", metric
        assert latest[metric]["value"] == expected, metric
        roles = {p["role"]: p for p in latest[metric]["derived_from"]}
        assert roles["annual"]["accession_no"] == MSFT_10K_ACC, metric
        assert roles["ytd_current"]["accession_no"] == MSFT_10Q_ACC, metric
    for metric, value in MSFT_Q_BALANCE.items():
        assert latest[metric]["value"] == value * M, metric
        assert latest[metric]["accession_no"] == MSFT_10Q_ACC, metric


def test_msft_ttm_ratio_column_uses_ttm_values():
    """TTM sütunundaki net kâr marjı ve cari olmayan oranlar TTM / 10-Q tablolarından elle
    hesaplananla aynı."""
    cf = load("real/msft_companyfacts.json")
    facts = extract_all(cf, years=4)
    dyn = dynamic_from_companyfacts(cf, extract_all(cf, years=0))
    res = compute_ratios(facts, periods=3, dynamic=dyn)
    e_q = date(2026, 9, 30)
    assert res["periods"][-1] == e_q
    rev = (331_839 + 92_279 - 77_673) * M
    ni = (133_749 + 36_629 - 27_747) * M
    assert _ratio(res, "net_margin", e_q)["value"] == pytest.approx(ni / rev, rel=1e-9)
    assert _ratio(res, "debt_to_equity", e_q)["value"] == pytest.approx(308_894 / 470_509,
                                                                        rel=1e-9)
    assert _ratio(res, "liabilities_to_assets", e_q)["value"] == pytest.approx(
        308_894 / 779_403, rel=1e-9)


# --------------------------------------------------------------------------- çeyreklik (FR-05)
# Beklenen değerler başvuru tablolarından: MSFT 10-Q (Q1 MY2027, msft-20260930.htm) ve
# AAPL 10-Q (Q3 MY2026, aapl-20260627.htm; "Three Months Ended" ve "Nine Months Ended"
# sütunları). 4. çeyrek = 10-K yıllık − 10-Q 9 aylık: iki ayrı belgeden elle hesaplandı.

from finsight.xbrl import METHOD_Q4, METHOD_REPORTED, METHOD_YTD, extract_quarterly  # noqa: E402

AAPL_10Q_Q3_ACC = "0000320193-26-000020"
AAPL_Q3_3M = {"revenue": (109_417, 94_036), "net_income": (29_789, 23_434),
              "operating_income": (35_695, 28_202)}
AAPL_9M = {"revenue": 364_357, "net_income": 101_464, "operating_income": 122_432,
           "operating_cash_flow": 116_996}
AAPL_Q3_BALANCE = {"total_assets": 383_266, "total_liabilities": 275_746,
                   "stockholders_equity": 107_520}


def _quarter(res: dict, metric: str, end: date) -> dict:
    return next(v for v in res["metrics"][metric]["values"] if v["period_end"] == end)


def test_aapl_quarters_match_10q_and_10k_tables():
    res = extract_quarterly(load("real/aapl_companyfacts.json"), 8)
    q3, q4 = date(2026, 6, 27), date(2026, 9, 26)
    labels = {(q["period_end"], q["fiscal_year"], q["fiscal_quarter"]) for q in res["quarters"]}
    assert (q3, 2026, 3) in labels and (q4, 2026, 4) in labels
    for metric, (cur, prior) in AAPL_Q3_3M.items():
        v = _quarter(res, metric, q3)
        assert v["value"] == cur * M and v["method"] == METHOD_REPORTED, metric
        assert v["accession_no"] == AAPL_10Q_Q3_ACC, metric
        assert v["yoy"] == pytest.approx(cur / prior - 1, rel=1e-9), metric
    # 4. çeyrek = 10-K yıllık − 10-Q 9 aylık (iki belge)
    for metric, nine in AAPL_9M.items():
        v = _quarter(res, metric, q4)
        assert v["value"] == (AAPL_TABLE[metric]["FY2026"] - nine) * M, metric
        assert v["method"] == METHOD_Q4, metric
        roles = {p["role"]: p for p in v["parts"]}
        assert roles["annual"]["accession_no"] == AAPL_10K_ACC
        assert roles["ytd_previous"]["accession_no"] == AAPL_10Q_Q3_ACC
    # AAPL nakit akışını 10-Q'da yalnızca YTD verir → 3. çeyrek YTD farkıyla türetilir
    assert _quarter(res, "operating_cash_flow", q3)["method"] == METHOD_YTD
    for metric, value in AAPL_Q3_BALANCE.items():
        v = _quarter(res, metric, q3)
        assert v["value"] == value * M and v["accession_no"] == AAPL_10Q_Q3_ACC, metric


@pytest.mark.parametrize("ticker", sorted(CASES))
def test_four_quarters_sum_to_10k_annual(ticker):
    """Mali yılın dört ayrık çeyreği toplamı = 10-K yıllık değeri (her süreli kalem).

    Ç4 = yıllık − 9 ay olduğundan bu, Ç1–Ç3 DOĞRUDAN raporlandığında bağımsız bir tutarlılık
    denetimidir (raporlanan üç çeyrek toplamı = 9 aylık YTD); Ç1–Ç3 YTD farkıyla türetilmişse
    (ör. AAPL nakit akışı) kendini doğrular. Bağımsız değer kontrolü: AAPL / MSFT testleri."""
    fixture, fy, table, _ = CASES[ticker]
    res = extract_quarterly(load(fixture), 12)
    fy_end = max(fy)
    for metric in ("revenue", "net_income", "operating_income", "operating_cash_flow"):
        vals = [v for v, q in zip(res["metrics"][metric]["values"], res["quarters"])
                if q["fiscal_year"] == fy_end.year]
        assert len(vals) == 4 and all(v["value"] is not None for v in vals), metric
        assert sum(v["value"] for v in vals) == table[metric][fy[fy_end]] * M, metric


def test_msft_latest_quarter_matches_10q_and_changes_are_hand_computed():
    res = extract_quarterly(load("real/msft_companyfacts.json"), 8)
    q1 = date(2026, 9, 30)
    assert res["quarters"][-1] == {"period_start": date(2026, 7, 1), "period_end": q1,
                                   "fiscal_year": 2027, "fiscal_quarter": 1}
    for metric, (cur, prior) in MSFT_Q.items():
        v = _quarter(res, metric, q1)
        assert v["value"] == cur * M and v["accession_no"] == MSFT_10Q_ACC, metric
        assert v["yoy"] == pytest.approx(cur / prior - 1, rel=1e-9), metric
    # QoQ: önceki çeyrek MY2026 Q4 = 10-K yıllık − 9 aylık (türetilmiş). 9 aylık YTD yerel
    # belgelerde olmadığından taban kodun Ç4 çıktısıdır; burada yalnızca QoQ formülü sınanır.
    rev = _quarter(res, "revenue", q1)
    q4 = _quarter(res, "revenue", date(2026, 6, 30))
    assert q4["method"] == METHOD_Q4
    assert rev["qoq"] == pytest.approx(92_279 / (q4["value"] / M) - 1, rel=1e-9)
    for metric, value in MSFT_Q_BALANCE.items():
        assert _quarter(res, metric, q1)["value"] == value * M, metric


# --------------------------------------------------------------------- NVDA / AMD: TTM + 10-Q
# TTM = 10-K yıllık + 10-Q bu yıl YTD − 10-Q geçen yıl aynı YTD (NVDA: 6 ay, AMD: 9 ay). Üç
# değer de iki ayrı başvurunun tablolarından okundu (yukarıdaki *_TABLE ve *_YTD sözlükleri).
TTM_CASES = {
    # ticker: (fixture, yıllık tablo, yıllık sütun, 10-K acc, 10-Q acc, çeyrek sonu, YTD, bilanço)
    "NVDA": ("real/nvda_companyfacts.json", NVDA_TABLE, "FY2026", NVDA_10K_ACC, NVDA_10Q_ACC,
             date(2026, 7, 26), NVDA_YTD, NVDA_Q_BALANCE),
    "AMD": ("real/amd_companyfacts.json", AMD_TABLE, "FY2025", AMD_10K_ACC, AMD_10Q_ACC,
            date(2026, 9, 26), AMD_YTD, AMD_Q_BALANCE),
}


@pytest.mark.parametrize("ticker", sorted(TTM_CASES))
def test_ttm_matches_10k_plus_10q_tables(ticker):
    """Aşama 4 TTM (NVDA, AMD): süreli kalemler yıllık + YTD − önceki YTD; bilanço kalemleri
    doğrudan 10-Q bilançosu. Her parça kendi başvurusuna (accession) izlenebilir (NFR-06)."""
    fixture, table, fy_col, acc_k, acc_q, q_end, ytd, balance = TTM_CASES[ticker]
    cf = load(fixture)
    dyn = dynamic_from_companyfacts(cf, extract_all(cf, years=0))
    assert dyn["basis"] == "ttm"
    assert dyn["as_of_period"] == q_end
    assert dyn["as_of_filing"]["accession_no"] == acc_q
    latest = dyn["latest"]
    for metric, (y_cur, y_prior) in ytd.items():
        expected = (table[metric][fy_col] + y_cur - y_prior) * M
        assert latest[metric]["basis"] == "ttm", metric
        assert latest[metric]["value"] == expected, metric
        roles = {p["role"]: p for p in latest[metric]["derived_from"]}
        assert roles["annual"]["accession_no"] == acc_k, metric
        assert roles["ytd_current"]["accession_no"] == acc_q, metric
        assert roles["ytd_current"]["value"] == y_cur * M, metric
        assert roles["ytd_prior"]["value"] == y_prior * M, metric
    for metric, value in balance.items():
        assert latest[metric]["value"] == value * M, metric
        assert latest[metric]["accession_no"] == acc_q, metric


@pytest.mark.parametrize("ticker", sorted(TTM_CASES))
def test_ttm_ratio_column_uses_ttm_values(ticker):
    """TTM sütunundaki marj ve bilanço oranları TTM / 10-Q tablolarından elle hesaplananla aynı."""
    fixture, table, fy_col, _, _, q_end, ytd, bal = TTM_CASES[ticker]
    cf = load(fixture)
    res = compute_ratios(extract_all(cf, years=4), periods=3,
                         dynamic=dynamic_from_companyfacts(cf, extract_all(cf, years=0)))
    assert res["periods"][-1] == q_end
    ttm = {m: table[m][fy_col] + c - p for m, (c, p) in ytd.items()}
    expected = {
        "gross_margin": ttm["gross_profit"] / ttm["revenue"],
        "operating_margin": ttm["operating_income"] / ttm["revenue"],
        "net_margin": ttm["net_income"] / ttm["revenue"],
        "current_ratio": bal["current_assets"] / bal["current_liabilities"],
        "debt_to_equity": bal["total_liabilities"] / bal["stockholders_equity"],
        "liabilities_to_assets": bal["total_liabilities"] / bal["total_assets"],
        "ocf_to_net_income": ttm["operating_cash_flow"] / ttm["net_income"],
        "fcf_margin": (ttm["operating_cash_flow"] - ttm["capex"]) / ttm["revenue"],
    }
    for key, value in expected.items():
        assert _ratio(res, key, q_end)["value"] == pytest.approx(value, rel=1e-9), key


Q3M_CASES = {
    # ticker: (fixture, çeyrek sonu, (mali yıl, çeyrek), 3 aylık sütunlar, 10-Q acc, bilanço)
    "NVDA": ("real/nvda_companyfacts.json", date(2026, 7, 26), (2027, 2), NVDA_Q2_3M,
             NVDA_10Q_ACC, NVDA_Q_BALANCE),
    "AMD": ("real/amd_companyfacts.json", date(2026, 9, 26), (2026, 3), AMD_Q3_3M,
            AMD_10Q_ACC, AMD_Q_BALANCE),
}


@pytest.mark.parametrize("ticker", sorted(Q3M_CASES))
def test_latest_quarter_matches_10q_three_month_columns(ticker):
    """FR-05: son çeyrek = 10-Q "Three Months Ended" sütunu; YoY geçen yılın aynı sütunundan
    elle hesaplanır. Bilanço kalemleri 10-Q bilançosu."""
    fixture, q_end, (fy, fq), cols, acc, bal = Q3M_CASES[ticker]
    res = extract_quarterly(load(fixture), 8)
    last = res["quarters"][-1]
    assert (last["period_end"], last["fiscal_year"], last["fiscal_quarter"]) == (q_end, fy, fq)
    for metric, (cur, prior) in cols.items():
        v = _quarter(res, metric, q_end)
        assert v["value"] == cur * M and v["method"] == METHOD_REPORTED, metric
        assert v["accession_no"] == acc, metric
        assert v["yoy"] == pytest.approx(cur / prior - 1, rel=1e-9), metric
    # Çeyreklik seride yalnızca üç bilanço kalemi var (sözleşme v1.7)
    for metric in ("total_assets", "total_liabilities", "stockholders_equity"):
        v = _quarter(res, metric, q_end)
        assert v["value"] == bal[metric] * M and v["accession_no"] == acc, metric
