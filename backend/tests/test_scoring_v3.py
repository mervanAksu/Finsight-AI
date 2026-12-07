"""v3 skor (Model C) ↔ doğrulanan tanım eşitliği (sözleşme v1.12 kabul ölçütü 1 ve 2; FR-11,
NFR-06).

Kabul 1: aynı girdiyle v3 toplamı, v2.2 ``compute_score``'un (7 bileşen) metin sinyalleri None
verilerek ürettiği toplama birebir eşittir. Başvuru olarak v2.2 modülünün dondurulmuş kopyası
(``tests/legacy_scoring_v22.py``) kullanılır; böylece eşitlik v3 koduna değil, eski kodun gerçek
davranışına karşı denetlenir.

Kabul 2: ``backtest`` / ``bench_validity`` skoru ``pit.financial_score_at`` ile (üretim
``compute_score``, metin sinyali yok, yıllık dayanak) hesaplar; v3 ile aynı toplam ve bandı verir
(§8 JSON'ları yeniden üretilmez; sentetik firma-yıllarında eşitlik).

Sentetik şirketler gerçek değildir ("Example … Corp"); ağa çıkılmaz.
"""

from __future__ import annotations

import copy
import random
from datetime import date

import pytest
from conftest import load

import legacy_scoring_v22 as legacy
from finsight import pit
from finsight.ratios import compute_ratios
from finsight.scoring import COMPONENTS, compute_score
from finsight.xbrl import build_dynamic, dynamic_from_companyfacts, extract_all

from validation_support import fy_end, make_cf, standard_years

FINANCIAL_KEYS = ("profitability", "leverage", "liquidity", "cash_quality", "growth")
SIGNALS = {"mdna_net_tone": 0.08, "risk_net_tone": -0.5, "risk_added": 3,
           "mdna_filing": {"form": "10-K", "accession_no": "0000000009-26-000001",
                           "filing_date": date(2026, 2, 1)}}
END = date(2025, 12, 31)
PREV = date(2024, 12, 31)
METRICS = ("revenue", "gross_profit", "operating_income", "net_income", "operating_cash_flow",
           "capex", "total_assets", "current_assets", "current_liabilities", "total_liabilities",
           "stockholders_equity")


def _fact(metric, end, value, acc="0000000009-26-000001"):
    return {"metric": metric, "tag": "Test", "period_start": None, "period_end": end,
            "value": value, "unit": "USD", "accession_no": acc, "form": "10-K",
            "filed": date(end.year + 1, 2, 1), "fy": end.year, "fp": "FY",
            "derived_from": None}


def _years(cur: dict, prev: dict | None = None) -> dict:
    out: dict = {}
    for m, v in (prev or {}).items():
        if v is not None:
            out.setdefault(m, []).append(_fact(m, PREV, v, "0000000009-25-000001"))
    for m, v in cur.items():
        if v is not None:
            out.setdefault(m, []).append(_fact(m, END, v))
    return out


def _both(facts: dict, dynamic: dict | None = None) -> tuple[dict, dict]:
    """(v3 skoru — metin sinyalleri VERİLMİŞ olsa da, v2.2 skoru — metin sinyalleri None)."""
    ratios = compute_ratios(facts, periods=3, dynamic=dynamic)
    dyn = dynamic if dynamic is not None else build_dynamic(facts)
    v3 = compute_score(ratios, facts, SIGNALS, dynamic=dyn)
    v22 = legacy.compute_score(ratios, facts, None, dynamic=dyn)
    return v3, v22


def _assert_equivalent(v3: dict, v22: dict) -> None:
    assert v3["total"] == v22["total"]
    assert v3["band"] == v22["band"]
    assert v3["as_of_period"] == v22["as_of_period"]
    assert v3["basis"] == v22["basis"] and v3["basis_notes"] == v22["basis_notes"]
    assert v3["as_of_filing"] == v22["as_of_filing"]
    assert v3["used_weight"] == v22["used_weight"]
    # finansal bileşenler (puan, göstergeler, açıklama) birebir aynı
    old = {c["key"]: c for c in v22["components"]}
    assert [c["key"] for c in v3["components"]] == list(FINANCIAL_KEYS)
    for c in v3["components"]:
        assert c == old[c["key"]], c["key"]
    # v2.2'de metin bileşenleri (sinyal None) hesaplanamadı ve toplama girmedi
    assert {c["key"] for c in v22["components"] if not c["available"]} >= {"text_tone",
                                                                          "risk_change"}
    assert v3["missing_components"] == [k for k in v22["missing_components"]
                                         if k in FINANCIAL_KEYS]


def test_legacy_reference_is_the_frozen_v22_module():
    """Başvuru modülü gerçekten 7 bileşenli v2.2 tanımıdır; v3'ün 5 bileşeni onun ilk 5'idir."""
    assert legacy.METHOD_VERSION == "v2.2-2026-12-ttm"
    assert legacy.WEIGHTS_VERSION == "v1-2026-11"
    assert [c["key"] for c in legacy.COMPONENTS] == [*FINANCIAL_KEYS, "text_tone", "risk_change"]
    assert COMPONENTS == legacy.COMPONENTS[:5]  # gösterge, eşik ve ağırlıklar değişmedi
    assert legacy.MIN_AVAILABLE_WEIGHT == 50


CASES = {
    "full_june_fy": lambda: (extract_all(load("companyfacts_full_example.json"), years=4), None),
    "one_year_no_growth": lambda: (extract_all(load("companyfacts_full_example.json"), years=1),
                                   None),
    "negative_equity": lambda: (_years(dict(revenue=1000, operating_income=120, net_income=90,
                                            operating_cash_flow=110, capex=30,
                                            total_assets=2000, current_assets=600,
                                            current_liabilities=500, total_liabilities=2300,
                                            stockholders_equity=-300)), None),
    "net_loss_positive_ocf": lambda: (_years(dict(revenue=1000, operating_income=-20,
                                                  net_income=-50, operating_cash_flow=80,
                                                  capex=60, total_assets=2000,
                                                  current_assets=500, current_liabilities=400,
                                                  total_liabilities=1200,
                                                  stockholders_equity=800),
                                             dict(revenue=900, net_income=-10)), None),
    # kullanılan ağırlık tam 50 (kârlılık + nakit + büyüme) → toplam üretilir
    "weight_exactly_50": lambda: (_years(dict(revenue=1000, operating_income=125,
                                              net_income=100, total_assets=2000,
                                              operating_cash_flow=90, capex=40),
                                         dict(revenue=800)), None),
    # kullanılan ağırlık 45 (kârlılık + kaldıraç) → ikisinde de toplam yok
    "weight_45_no_total": lambda: (_years(dict(revenue=1000, operating_income=125,
                                               net_income=100, total_assets=2000,
                                               total_liabilities=1200,
                                               stockholders_equity=800)), None),
    "empty": lambda: ({}, None),
}


@pytest.mark.parametrize("case", sorted(CASES))
def test_v3_total_equals_v22_without_text_signals(case):
    """Kabul 1 (FR-11, NFR-06): sentetik yıllık veride v3 = v2.2 (metin sinyali None)."""
    facts, dyn = CASES[case]()
    v3, v22 = _both(facts, dyn)
    _assert_equivalent(v3, v22)


def test_v3_total_equals_v22_on_ttm_basis():
    """Kabul 1: TTM dayanağında da eşit (dinamik seri, 10-Q sonrası)."""
    cf = load("companyfacts_ttm_example.json")
    annual = extract_all(cf, years=4)
    dyn = dynamic_from_companyfacts(cf, extract_all(cf, years=0))
    assert dyn["basis"] == "ttm"
    v3, v22 = _both(annual, dyn)
    assert v3["basis"] == "ttm" and v3["total"] is not None
    _assert_equivalent(v3, v22)


def test_text_signals_would_have_changed_v22_but_not_v3():
    """Eşitlik anlamlıdır: aynı sinyallerle v2.2 toplamı farklıdır, v3 değişmez."""
    facts = extract_all(load("companyfacts_full_example.json"), years=4)
    ratios = compute_ratios(facts, periods=3)
    with_text = legacy.compute_score(ratios, facts, {"mdna_net_tone": -0.4,
                                                     "risk_net_tone": None, "risk_added": 20})
    without = legacy.compute_score(ratios, facts, None)
    v3 = compute_score(ratios, facts, {"mdna_net_tone": -0.4, "risk_added": 20})
    assert with_text["total"] != without["total"]
    assert v3["total"] == without["total"]


def _random_facts(rng: random.Random) -> dict:
    cur, prev = {}, {}
    for m in METRICS:
        if rng.random() < 0.15:  # eksik kalem
            continue
        scale = 2000 if m in ("total_assets", "total_liabilities") else 1000
        lo = -0.3 if m in ("operating_income", "net_income", "operating_cash_flow",
                           "stockholders_equity") else 0.0
        cur[m] = round(rng.uniform(lo, 1.0) * scale, 2)
        if rng.random() < 0.7:
            prev[m] = round(rng.uniform(lo, 1.0) * scale, 2)
    if rng.random() < 0.1:  # sıfır payda durumları
        cur["revenue"] = 0.0
    return _years(cur, prev)


def test_v3_equals_v22_on_random_synthetic_companies():
    """Kabul 1: 300 rastgele sentetik şirkette (eksik kalem, negatif özkaynak / kâr, sıfır
    payda) v3 toplamı v2.2'nin metinsiz toplamına birebir eşit (sabit tohum)."""
    rng = random.Random(20261204)
    produced = 0
    for _ in range(300):
        facts = _random_facts(rng)
        v3, v22 = _both(facts)
        _assert_equivalent(v3, v22)
        produced += v3["total"] is not None
    assert produced > 100  # testin çoğu örnekte gerçek bir toplam karşılaştırdığı


def test_backtest_score_path_matches_v3_and_v22():
    """Kabul 2: backtest / bench_validity'nin skor yolu (``pit.financial_score_at``: PIT görünüm →
    extract_all → compute_ratios → compute_score(text_signals=None), yıllık) v3 ile aynı ve
    v2.2'nin metinsiz toplamına eşit; örnek firma-yıllarında (zarar yılı ve yeniden düzenleme
    dahil)."""
    years = standard_years(2014, 2020, y2017={"net_income": -40.0, "ocf": 30.0},
                           y2019={"equity": -50.0, "total_liabilities": 2050.0})
    cf = make_cf(years, restated={(2018, 2017, "revenue"): 990.0})
    checked = 0
    for fy in range(2015, 2021):
        as_of = date(fy + 1, 3, 1)
        res = pit.financial_score_at(cf, as_of, fy_end(fy))
        view = pit.filter_companyfacts(cf, as_of)
        facts = extract_all(view, years=4)
        ratios = compute_ratios(facts, periods=3)
        v22 = legacy.compute_score(ratios, facts, None)
        v3 = compute_score(ratios, facts, None)
        assert res["reason"] is None
        assert res["total"] == v3["total"] == v22["total"] and res["total"] is not None
        assert res["band"] == v3["band"] == v22["band"]
        checked += 1
    assert checked == 6


def test_v22_reference_not_mutated_by_v3_spec():
    """components_spec ile v2.2'nin ilk 5 bileşeni v3'e verilince sonuç varsayılanla aynı."""
    facts = extract_all(load("companyfacts_full_example.json"), years=4)
    ratios = compute_ratios(facts, periods=3)
    spec = copy.deepcopy(legacy.COMPONENTS[:5])
    assert compute_score(ratios, facts, None, components_spec=spec) == \
        compute_score(ratios, facts, None)


def test_explanation_says_not_optimized_rather_than_not_validated():
    """v3 açıklaması: "optimize edilmiş bir model değil" (aynı kartta tarihsel test sonuçları
    gösterildiği için "doğrulanmış değil" çelişkili okunurdu). Eski v2.2 cümlesi değişmez."""
    v3, v22 = _both(*CASES["full_june_fy"]())
    tail = ("optimize edilmiş bir model değil, başlangıç önerisidir; bant gösterim içindir, "
            "derecelendirme veya yatırım tavsiyesi değildir.")
    assert tail in v3["explanation"] and "doğrulanmış bir model" not in v3["explanation"]
    assert "doğrulanmış bir model değil" in v22["explanation"]
