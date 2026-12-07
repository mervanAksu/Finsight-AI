"""Skor güvenilirliği testleri (sözleşme v1.9, Paket A + D; FR-11, NFR-06, NFR-12).

Saf fonksiyonlar; ağ ve veritabanı yok (veritabanı testi en sonda ``importorskip`` ile).
Sentetik şirketler: ``companyfacts_full_example.json`` (Haziran mali yılı) ve elle kurulan
tek / iki yıllık kalemler.
"""

import copy
import json
import time
from datetime import date

import numpy as np
import pytest
from conftest import load

from finsight import reliability as rel
from finsight.ratios import compute_ratios
from finsight.scoring import BAND_EDGES, COMPONENTS, band, compute_score
from finsight.views import json_safe, overview_view, score_view
from finsight.xbrl import build_dynamic, dynamic_from_companyfacts, extract_all

FULL = load("companyfacts_full_example.json")
END = date(2025, 12, 31)
PREV = date(2024, 12, 31)
SIGNALS = {"mdna_net_tone": 0.08, "risk_net_tone": -0.5, "risk_added": 3,
           "tone_model": "ProsusAI/finbert"}
NO_SIGNALS = {"mdna_net_tone": None, "risk_net_tone": None, "risk_added": None}
CLEAN = dict(revenue=1000, gross_profit=400, operating_income=125, net_income=100,
             operating_cash_flow=90, capex=40, total_assets=2000, current_assets=500,
             current_liabilities=400, total_liabilities=1200, stockholders_equity=800)
ACC = "0000000009-26-000001"


def fact(metric, end, value, acc=ACC):
    return {"metric": metric, "tag": "Test", "period_start": None, "period_end": end,
            "value": value, "unit": "USD", "accession_no": acc, "form": "10-K",
            "filed": date(end.year + 1, 2, 1), "fy": end.year, "fp": "FY",
            "derived_from": None}


def one_year(**values):
    return {m: [fact(m, END, v)] for m, v in values.items() if v is not None}


def two_years(cur: dict, prev: dict):
    out = {}
    for m in set(cur) | set(prev):
        series = []
        if prev.get(m) is not None:
            series.append(fact(m, PREV, prev[m], "0000000009-25-000001"))
        if cur.get(m) is not None:
            series.append(fact(m, END, cur[m]))
        out[m] = series
    return out


def inputs(facts, signals=SIGNALS, dynamic=None):
    ratios = compute_ratios(facts, periods=3, dynamic=dynamic)
    score = compute_score(ratios, facts, signals, dynamic=dynamic)
    return score, ratios


def run(facts, signals=SIGNALS, sic=None, samples=rel.SAMPLES, dynamic=None):
    score, ratios = inputs(facts, signals, dynamic)
    return score, rel.assess(score, ratios, facts, signals, dynamic, sic, samples=samples)


def codes(facts, signals=SIGNALS, sic=None, dynamic=None, score_patch=None):
    score, ratios = inputs(facts, signals, dynamic)
    if score_patch:
        score = {**score, **score_patch}
    return {c["code"]: c for c in rel.caveats(score, ratios, facts, signals, dynamic, sic)}


def full_facts():
    return extract_all(FULL, years=4)


# --------------------------------------------------------------------------- Paket A


def test_assess_is_deterministic_and_matches_contract_shape():
    facts = full_facts()
    _, a = run(facts)
    _, b = run(facts)
    assert a == b  # aynı girdi → aynı sonuç (sabit tohum)
    assert set(a) == {"status", "reason", "level", "method", "samples", "seed", "perturbation",
                      "interval", "band_stability", "band_distribution", "nearest_band_edge",
                      "saturated_indicators", "used_indicators", "caveats", "checks",
                      "explanation", "computed_with", "context"}  # v1.16: context
    assert a["status"] == "ok" and a["reason"] is None and a["method"] == "mc-v2"
    assert a["samples"] == 1000 and a["seed"] == 20261201
    assert a["perturbation"] == {"weight_points": 5, "threshold_share": 0.2}
    assert a["computed_with"] == {"weights_version": "v2-2026-12",
                                  "method_version": "v3-2026-12-ttm"}
    assert a["interval"]["level"] == 0.9
    json.dumps(json_safe(a))  # JSON'a dönüşür
    # sözleşme v1.12: açıklama "güven aralığı değildir" cümlesiyle BAŞLAR
    assert a["explanation"].startswith("Bu aralık istatistiksel güven aralığı değildir")
    assert a["explanation"].endswith("Yatırım tavsiyesi değildir.")


def test_interval_distribution_and_stability_are_consistent():
    facts = full_facts()
    score, r = run(facts)
    iv, dist = r["interval"], r["band_distribution"]
    assert iv["low"] <= iv["high"]
    assert set(dist) == {"Güçlü", "Dengeli", "İzlenmeli", "Zayıf"}
    assert sum(dist.values()) == pytest.approx(1.0, abs=0.003)
    assert r["band_stability"] == dist[score["band"]]
    # Bu sentetik şirkette taban skor aralığın içinde (genel olarak şart değildir: aralık
    # yalnızca yöntem belirsizliğidir, taban dağılımın kuyruğunda olabilir).
    assert iv["low"] <= score["total"] <= iv["high"]
    # Aralık yeniden hesaplanabilir (numpy varsayılan yüzdeliği ile aynı)
    totals = [t for t in rel.simulate(*_args(facts)) if t is not None]
    assert iv["low"] == round(float(np.percentile(totals, 5)), 1)
    assert iv["high"] == round(float(np.percentile(totals, 95)), 1)


def _args(facts, signals=SIGNALS):
    score, ratios = inputs(facts, signals)
    return ratios, facts, signals, build_dynamic(facts)


@pytest.mark.parametrize("values", [[1.0], [3.0, 1.0], [5, 1, 4, 2, 3], list(range(37))])
@pytest.mark.parametrize("q", [0.0, 0.05, 0.5, 0.95, 1.0])
def test_percentile_matches_numpy_linear(values, q):
    s = sorted(values)
    assert rel.percentile(s, q) == pytest.approx(float(np.percentile(s, q * 100)))


def test_percentile_empty_raises():
    with pytest.raises(ValueError):
        rel.percentile([], 0.5)


def test_simulation_uses_production_compute_score():
    """Kabul 3: örnek k'nın spec'i ile doğrudan compute_score aynı toplamı verir."""
    facts = full_facts()
    ratios, facts, signals, dynamic = _args(facts)
    totals = rel.simulate(ratios, facts, signals, dynamic, samples=1000)
    specs = rel.sample_specs(1000)
    for k in (0, 1, 417, 999):
        direct = compute_score(ratios, facts, signals, dynamic=dynamic, components_spec=specs[k])
        assert direct["total"] == totals[k]
    # Önek özelliği: aynı tohumla daha az örnek, ilk örneklerin aynısıdır.
    assert rel.simulate(ratios, facts, signals, dynamic, samples=25) == totals[:25]
    # Örnekler gerçekten farklı (pertürbasyon uygulanıyor)
    assert len(set(totals)) > 50


def test_sample_specs_respect_bounds_and_do_not_mutate_components():
    before = copy.deepcopy(COMPONENTS)
    specs = rel.sample_specs(300, seed=7)
    assert COMPONENTS == before
    assert rel.sample_specs(300, seed=7) == specs
    assert rel.sample_specs(5, seed=8) != specs[:5]
    for spec in specs:
        for base, comp in zip(COMPONENTS, spec):
            w = base["weight"]
            assert w - min(5, w - 1) <= comp["weight"] <= w + min(5, w - 1)
            for (k0, _, _, a, b), (k1, _, _, a2, b2) in zip(base["indicators"],
                                                            comp["indicators"]):
                width = abs(b - a)
                assert k0 == k1
                assert abs(a2 - a) <= 0.2 * width + 1e-12 and abs(b2 - b) <= 0.2 * width + 1e-12
                assert (b2 - a2) * (b - a) > 0  # yön korunur (ters yönlü göstergede de)


def test_rule_based_points_constant_across_samples():
    """Kabul 4: negatif özkaynakta kaldıraç tüm örneklerde 0; net kâr ≤ 0 iken OCF kuralı 50."""
    facts = one_year(**{**CLEAN, "stockholders_equity": -300, "net_income": -50,
                        "operating_cash_flow": 80})
    ratios = compute_ratios(facts)
    dynamic = build_dynamic(facts)
    for spec in rel.sample_specs(200):
        r = compute_score(ratios, facts, SIGNALS, dynamic=dynamic, components_spec=spec)
        lev = next(c for c in r["components"] if c["key"] == "leverage")
        cash = next(c for c in r["components"] if c["key"] == "cash_quality")
        assert lev["score"] == 0.0
        assert cash["indicators"][0]["points"] == 50.0 and cash["indicators"][0]["value"] is None


def test_unavailable_component_stays_unavailable_and_invalid_samples_reported():
    # Kullanılan ağırlık tam 50 (kârlılık 25 + nakit akışı 15 + büyüme 10; v3'te yalnızca
    # finansal bileşenler): örneklerin bir kısmında 50'nin altına düşer ve toplam üretilmez;
    # bunlar yüzdeliklere girmez.
    facts = two_years(dict(revenue=1000, net_income=100, operating_income=125,
                           total_assets=2000, operating_cash_flow=90, capex=40),
                      dict(revenue=900))
    signals = NO_SIGNALS
    score, r = run(facts, signals)
    assert score["used_weight"] == 50 and score["total"] is not None
    totals = rel.simulate(*_args(facts, signals))
    invalid = sum(t is None for t in totals)
    assert 0 < invalid < len(totals)
    assert f"{invalid} örnekte kullanılan ağırlık 50'nin altına düştüğü" in r["explanation"]
    assert sum(r["band_distribution"].values()) == pytest.approx(1.0, abs=0.003)


def test_nearest_band_edge():
    assert BAND_EDGES == (45, 60, 75)
    assert rel.nearest_band_edge(82.3) == {"edge": 75, "distance": 7.3}
    assert rel.nearest_band_edge(61.0) == {"edge": 60, "distance": 1.0}
    assert rel.nearest_band_edge(10.0) == {"edge": 45, "distance": 35.0}
    assert rel.nearest_band_edge(52.5)["edge"] == 45  # eşit uzaklıkta küçük sınır


def test_indicator_usage_saturation_from_raw_values():
    score, _ = inputs(full_facts())
    saturated, used = rel.indicator_usage(score)
    valued = [i for c in score["components"] for i in c["indicators"]
              if i["value"] is not None and i["points"] is not None]
    assert used == len(valued)
    for i in valued:
        assert (i["key"] in saturated) == (i["points"] in (0.0, 100.0))
    # kural tabanlı puan (değer None) sayılmaz
    neg = one_year(**{**CLEAN, "net_income": -50})
    s2, _ = inputs(neg)
    _, used2 = rel.indicator_usage(s2)
    cash = next(c for c in s2["components"] if c["key"] == "cash_quality")
    assert cash["indicators"][0]["points"] == 50.0
    assert used2 == sum(1 for c in s2["components"] for i in c["indicators"]
                        if i["value"] is not None and i["points"] is not None)


def test_assess_runs_under_three_seconds():
    """Kabul 8 (NFR-04/NFR-12): fixture şirkette 1000 örnek < 3 sn."""
    facts = full_facts()
    score, ratios = inputs(facts)
    started = time.perf_counter()
    rel.assess(score, ratios, facts, SIGNALS, None, None)
    assert time.perf_counter() - started < 3.0


# --------------------------------------------------------------------------- Paket D


def test_financial_sector_caveat():
    facts = one_year(**CLEAN)
    c = codes(facts, sic="6021")["financial_sector"]
    assert c["severity"] == "high" and c["evidence"] == {"sic": "6021"} and c["source"] is None
    assert "financial_sector" not in codes(facts, sic="6800")
    assert "financial_sector" not in codes(facts, sic=None)


def test_low_coverage_caveat_severity_boundaries():
    full = full_facts()
    assert "low_coverage" not in codes(full)  # kapsam 1
    # v3: metin sinyallerinin yokluğu kapsamı düşürmez (skora girmezler)
    assert "low_coverage" not in codes(full, NO_SIGNALS)
    # büyüme yok (tek yıl) → 75/85 ≈ 0,882 ≥ 0,85 → medium
    c = codes(one_year(**CLEAN), NO_SIGNALS)["low_coverage"]
    assert c["severity"] == "medium" and c["evidence"]["coverage"] == pytest.approx(75 / 85)
    assert c["evidence"]["missing_components"] == ["growth"]
    assert (c["evidence"]["used_weight"], c["evidence"]["total_weight"]) == (75, 85)
    assert c["source"] is not None and c["source"]["accession_no"]
    # büyüme ve likidite yok → 60/85 ≈ 0,706 → high
    no_liq = one_year(**{**CLEAN, "current_assets": None, "current_liabilities": None})
    c = codes(no_liq, NO_SIGNALS)["low_coverage"]
    assert c["severity"] == "high" and c["evidence"]["coverage"] == pytest.approx(60 / 85)


def test_negative_equity_profitable_caveat():
    pos = codes(one_year(**{**CLEAN, "stockholders_equity": -100}))
    c = pos["negative_equity_profitable"]
    assert c["severity"] == "high"
    assert c["evidence"] == {"stockholders_equity": -100, "net_income": 100,
                             "operating_cash_flow": 90}
    assert c["source"] == {"form": "10-K", "accession_no": ACC, "filing_date": date(2026, 2, 1)}
    assert "negative_equity_profitable" in codes(one_year(**{**CLEAN, "stockholders_equity": 0}))
    for patch in ({"operating_cash_flow": -10}, {"net_income": 0}, {"stockholders_equity": 1}):
        facts = one_year(**{**CLEAN, "stockholders_equity": -100, **patch})
        assert "negative_equity_profitable" not in codes(facts), patch


def test_nonoperating_gain_caveat():
    c = codes(one_year(**{**CLEAN, "net_income": 100, "operating_income": 30}))
    gain = c["nonoperating_gain"]  # %10 − %3 = 7 puan > 5
    assert gain["severity"] == "medium"
    assert gain["evidence"]["difference"] == pytest.approx(0.07)
    assert gain["source"]["accession_no"] == ACC
    assert "nonoperating_gain" not in codes(one_year(**{**CLEAN, "net_income": 100,
                                                        "operating_income": 60}))
    # Zarar eden şirkette (WVE: net −%297, faaliyet −%321) fark kazanç sayılmaz.
    assert "nonoperating_gain" not in codes(one_year(**{**CLEAN, "net_income": -2970,
                                                        "operating_income": -3210}))


def test_nonoperating_loss_caveat():
    c = codes(one_year(**{**CLEAN, "operating_income": 250, "net_income": 50}))
    assert c["nonoperating_loss"]["severity"] == "medium"  # %25 − %5 = 20 puan > 15
    assert c["nonoperating_loss"]["evidence"]["difference"] == pytest.approx(0.20)
    assert "nonoperating_loss" not in codes(one_year(**{**CLEAN, "operating_income": 150,
                                                        "net_income": 50}))
    # faaliyet kârı ≤ 0 → koşul uygulanmaz
    assert "nonoperating_loss" not in codes(one_year(**{**CLEAN, "operating_income": -10,
                                                        "net_income": -300}))


def test_high_accruals_caveat():
    c = codes(one_year(**{**CLEAN, "net_income": 300, "operating_cash_flow": 50}))
    acc = c["high_accruals"]  # (300 − 50) / 2000 = 0,125
    assert acc["severity"] == "medium" and acc["evidence"]["accrual_ratio"] == pytest.approx(0.125)
    assert "Sloan" in acc["message"]
    assert "high_accruals" not in codes(one_year(**{**CLEAN, "net_income": 300,
                                                    "operating_cash_flow": 150}))
    assert "high_accruals" not in codes(one_year(**{**CLEAN, "net_income": -300,
                                                    "operating_cash_flow": -900}))


def test_small_revenue_base_caveat():
    c = codes(one_year(**CLEAN))["small_revenue_base"]
    assert c["evidence"] == {"revenue": 1000} and c["source"]["accession_no"] == ACC
    big = one_year(**{k: v * 1_000_000 for k, v in CLEAN.items()})  # gelir 1 milyar USD
    assert "small_revenue_base" not in codes(big)
    assert "small_revenue_base" not in codes(one_year(**{**CLEAN, "revenue": 100_000_000}))


@pytest.mark.parametrize("prev_assets, fires", [(1000, True), (1400, False), (3500, True),
                                                (2800, False)])
def test_large_asset_change_caveat(prev_assets, fires):
    # 2000 / 1000 = +%100; 2000 / 1400 = +%43; 2000 / 3500 = −%43; 2000 / 2800 = −%29
    facts = two_years(CLEAN, {**CLEAN, "total_assets": prev_assets})
    got = codes(facts)
    assert ("large_asset_change" in got) == fires
    if fires:
        c = got["large_asset_change"]
        assert c["evidence"]["prior_total_assets"] == prev_assets
        assert c["evidence"]["prior_period_end"] == PREV
        assert c["source"]["accession_no"] == ACC


def test_large_asset_change_non_december_fiscal_year():
    """Haziran mali yılı (fixture): önceki mali yıl ±7 gün / 330–400 gün kuralıyla bulunur."""
    facts = full_facts()
    ta = facts["total_assets"]
    assert ta[-1]["period_end"].month == 6
    assert "large_asset_change" not in codes(facts)  # fixture'da büyük değişim yok
    bumped = copy.deepcopy(facts)
    bumped["total_assets"][-1]["value"] = ta[-2]["value"] * 1.8
    c = codes(bumped)["large_asset_change"]
    assert c["evidence"]["change"] == pytest.approx(0.8)


def test_fallback_tone_model_not_produced_in_v3():
    """Sözleşme v1.12: ton skora girmediği için ``fallback_tone_model`` üretilmez; yedek model
    ``text_view.tone.model``'den görülür. Kontrol listesinde de yoktur."""
    facts = full_facts()
    lex = {**SIGNALS, "tone_model": "lexicon-fallback",
           "mdna_filing": {"form": "10-K", "accession_no": ACC, "filing_date": END}}
    assert "fallback_tone_model" not in codes(facts, lex)
    assert "fallback_tone_model" not in rel.CHECK_CODES
    _, r = run(facts, lex)
    assert all(c["code"] != "fallback_tone_model" for c in r["caveats"])


def _ttm_inputs():
    cf = load("companyfacts_ttm_example.json")
    annual = extract_all(cf, years=4)
    return annual, dynamic_from_companyfacts(cf, annual)


def test_restated_data_caveat_ttm_only():
    annual, dyn = _ttm_inputs()
    assert dyn["basis"] == "ttm"
    # Fixture'da net kârın TTM parçası sonradan düzeltilmiş (xbrl._original_value).
    natural = codes(annual, dynamic=dyn)["restated_data"]
    assert "net_income" in {i["metric"] for i in natural["evidence"]["items"]}
    assert all(i["original_value"] is not None for i in natural["evidence"]["items"])
    clean = copy.deepcopy(dyn)
    for point in [*clean["latest"].values(), *clean["prior"].values()]:
        for p in (point or {}).get("derived_from") or []:
            if isinstance(p, dict):
                p["restated"] = False
    assert "restated_data" not in codes(annual, dynamic=clean)
    patched = copy.deepcopy(clean)
    part = patched["latest"]["revenue"]["derived_from"][0]
    part.update(restated=True, original_value=part["value"] - 10)
    c = codes(annual, dynamic=patched)["restated_data"]
    assert c["severity"] == "info"
    item = c["evidence"]["items"][0]
    assert item["metric"] == "revenue" and item["original_value"] == part["value"] - 10
    assert c["source"]["accession_no"] == part["accession_no"]
    # Yıllık dayanakta (ilk değer bilgisi yok) uyarı üretilmez
    assert "restated_data" not in codes(full_facts())


def test_near_band_edge_caveat():
    facts = full_facts()
    c = codes(facts, score_patch={"total": 76.0})["near_band_edge"]
    assert c["evidence"] == {"total": 76.0, "edge": 75, "distance": 1.0}
    assert "near_band_edge" not in codes(facts, score_patch={"total": 77.5})  # tam 2,5
    assert "near_band_edge" in codes(facts, score_patch={"total": 57.6})


def test_caveats_sorted_by_severity():
    facts = one_year(**{**CLEAN, "stockholders_equity": -100})
    got = list(codes(facts, NO_SIGNALS, sic="6021").values())
    sev = [c["severity"] for c in got]
    assert sev == sorted(sev, key=rel.SEVERITY_ORDER.get)
    assert sev[0] == "high"


# --------------------------------------------------------------------------- level kuralı


@pytest.mark.parametrize("stability, coverage, severities, expected", [
    (0.95, 1.0, [], "high"),
    (0.90, 1.0, ["info"], "high"),          # sınır ≥ 0,90; info engel değil
    (0.95, 1.0, ["medium"], "medium"),
    (0.89, 1.0, [], "medium"),
    (0.95, 0.9, [], "medium"),              # kapsam < 1 ama ≥ 0,85
    (0.70, 1.0, [], "medium"),              # sınır 0,70 low değil
    (0.69, 1.0, [], "low"),
    (0.95, 0.84, [], "low"),
    (0.99, 1.0, ["high"], "low"),
    (None, 1.0, [], "low"),
])
def test_level_rule(stability, coverage, severities, expected):
    caveat_list = [{"severity": s} for s in severities]
    assert rel.level(stability, coverage, caveat_list) == expected


def test_level_end_to_end_branches():
    _, r = run(full_facts())
    assert r["level"] == "high" and r["caveats"] == []
    # kapsam 75/85 (büyüme yok) → medium uyarılar (low_coverage; küçük gelir tabanı) → "medium"
    _, r = run(one_year(**CLEAN))
    assert {c["code"] for c in r["caveats"]} == {"low_coverage", "small_revenue_base"}
    assert {c["severity"] for c in r["caveats"]} == {"medium"}
    assert r["level"] == "medium"
    _, r = run(full_facts(), sic="6021")
    assert r["level"] == "low"


# --------------------------------------------------------------------------- unavailable


def test_unavailable_when_total_none_or_no_score():
    facts = one_year(revenue=1000, net_income=100)
    score, ratios = inputs(facts, NO_SIGNALS)
    assert score["total"] is None
    r = rel.assess(score, ratios, facts, NO_SIGNALS)
    assert r == rel.unavailable(rel.REASON_NO_TOTAL)
    assert r["status"] == "unavailable" and r["level"] is None and r["caveats"] == []
    assert r["method"] == "mc-v2" and r["samples"] == 1000 and r["perturbation"]
    assert rel.assess(None, ratios, facts, NO_SIGNALS)["status"] == "unavailable"


def test_view_reliability_legacy_and_stored():
    score, _ = inputs(full_facts())
    legacy = score_view(score)["reliability"]  # v1.9 öncesi kayıt: reliability alanı yok
    assert legacy["status"] == "unavailable" and "python -m finsight.reliability" in \
        legacy["reason"]
    assert legacy["saturated_indicators"] == [] and legacy["interval"] is None
    assert score_view(None)["reliability"]["status"] == "unavailable"
    assert score_view({**score, "total": None, "reliability": {"status": "ok"}}
                      )["reliability"]["reason"] == rel.REASON_NO_TOTAL

    _, r = run(full_facts())
    stored = json.loads(json.dumps(json_safe({**score, "reliability": r})))  # kayıttan okunmuş
    body = score_view(stored)
    assert body["reliability"] == json_safe(r)
    company = {"ticker": "EXMP", "name": "Example Corp", "cik": "0000000009", "sic": "3571"}
    ov = overview_view(company, {}, stored, [], [], None)
    assert ov["score"]["reliability"] == json_safe(r)
    assert overview_view(company, {}, score, [], [], None)["score"]["reliability"]["status"] \
        == "unavailable"


def test_total_unchanged_by_reliability():
    """Puan hesabı değişmez: güvenilirlik eklemek toplamı ve bandı etkilemez."""
    facts = full_facts()
    before, ratios = inputs(facts)
    snapshot = copy.deepcopy(before)
    rel.assess(before, ratios, facts, SIGNALS)
    assert before == snapshot
    assert band(before["total"]) == before["band"]


# --------------------------------------------------------------------------- veritabanı


def test_compute_and_save_score_stores_reliability():
    """Kabul 7: jobs.compute_and_save_score kaydedilen skora reliability ekler (SIC'ten)."""
    pytest.importorskip("sqlalchemy")
    from integration_support import CIK, TICKER, memory_session_factory

    from finsight import jobs
    from finsight import repository as repo
    from finsight.xbrl import extract_ttm

    factory = memory_session_factory()
    cf = load("companyfacts_full_example.json")
    annual = extract_all(cf, years=0)
    data = {"company": {"cik": CIK, "ticker": TICKER, "name": "Example Corp", "sic": "6021",
                        "fiscal_year_end": "0630"},
            "filings": [], "facts": {m: s[-4:] for m, s in annual.items()},
            "ttm": extract_ttm(cf, annual)}
    with factory() as s:
        cid = repo.save_collected(s, data).id
        timings: dict = {}
        score = jobs.compute_and_save_score(s, cid, timings=timings)
        stored = repo.load_latest_score(s, cid)
    assert timings["reliability_s"] >= 0
    r = stored["reliability"]
    assert r["status"] == "ok" and r["level"] == "low"
    assert "financial_sector" in {c["code"] for c in r["caveats"]}
    assert stored["total"] == score["total"]
    # skor, güvenilirlik olmadan hesaplanan üretim skoruyla aynı
    with factory() as s:
        facts = repo.load_facts(s, cid)
        dynamic = repo.load_dynamic(s, cid, facts)
    ratios = compute_ratios(facts, periods=3, dynamic=dynamic)
    plain = compute_score(ratios, facts, jobs.text_signals_for([], None), dynamic=dynamic)
    assert plain["total"] == stored["total"]
    assert score_view(stored, {"sic": "6021"})["reliability"]["status"] == "ok"


# --------------------------------------------------------------------------- inceleme düzeltmeleri


def _period_mix_dynamic(ocf_end_annual: bool):
    """TTM dayanağı: net kâr ve özkaynak TTM döneminde (as_of); OCF yıllık (E_A) veya TTM."""
    annual, dyn = _ttm_inputs()
    d = copy.deepcopy(dyn)
    as_of, e_a = d["as_of_period"], d["annual_period"]
    latest = d["latest"]
    assert latest["total_assets"] is not None and latest["total_assets"]["period_end"] == as_of
    assets = latest["total_assets"]["value"]
    latest["net_income"] = {**latest["net_income"], "value": assets, "period_end": as_of}
    latest["stockholders_equity"] = {**latest["total_assets"], "metric": "stockholders_equity",
                                     "value": -100.0}
    ocf = copy.deepcopy(latest["operating_cash_flow"] or latest["net_income"])
    ocf.update(metric="operating_cash_flow", value=1.0,
               period_end=e_a if ocf_end_annual else as_of)
    latest["operating_cash_flow"] = ocf
    return annual, d


def test_caveats_skip_items_from_another_period():
    """TTM'de OCF yalnızca yıllık (E_A) ise net kâr (TTM) ile karıştırılmaz: kural atlanır."""
    annual, mixed = _period_mix_dynamic(ocf_end_annual=True)
    got = codes(annual, dynamic=mixed)
    assert "high_accruals" not in got and "negative_equity_profitable" not in got
    annual, same = _period_mix_dynamic(ocf_end_annual=False)  # kontrol: aynı dönemde tetiklenir
    got = codes(annual, dynamic=same)
    assert "high_accruals" in got and "negative_equity_profitable" in got


def _clean_ttm():
    annual, dyn = _ttm_inputs()
    clean = copy.deepcopy(dyn)
    for point in [*clean["latest"].values(), *clean["prior"].values()]:
        for p in (point or {}).get("derived_from") or []:
            if isinstance(p, dict):
                p["restated"] = False
    return annual, clean


def test_restated_data_deduplicated_and_material_only():
    annual, clean = _clean_ttm()
    parts = clean["latest"]["revenue"]["derived_from"]
    parts[0].update(restated=True, original_value=parts[0]["value"] * 0.9)
    parts.append(copy.deepcopy(parts[0]))  # aynı (kalem, başvuru, dönem) iki kez
    items = codes(annual, dynamic=clean)["restated_data"]["evidence"]["items"]
    keys = [(i["metric"], i["accession_no"], str(i["period_end"])) for i in items]
    assert len(keys) == len(set(keys)) == 1
    # yuvarlama düzeyinde fark (%0,05) önemli değildir → uyarı yok
    annual, clean = _clean_ttm()
    part = clean["latest"]["revenue"]["derived_from"][0]
    part.update(restated=True, original_value=part["value"] * 1.0005)
    assert "restated_data" not in codes(annual, dynamic=clean)


def test_indicator_usage_skips_overridden_component():
    facts = one_year(**{**CLEAN, "stockholders_equity": -300})
    score, _ = inputs(facts)
    lev = next(c for c in score["components"] if c["key"] == "leverage")
    assert lev["override"] is True and lev["score"] == 0.0
    assert all(c["override"] is False for c in score["components"] if c["key"] != "leverage")
    lta = next(i for i in lev["indicators"] if i["key"] == "liabilities_to_assets")
    assert lta["value"] is not None  # değeri var ama bileşen kural gereği 0
    saturated, used = rel.indicator_usage(score)
    assert "liabilities_to_assets" not in saturated and "debt_to_equity" not in saturated
    assert used == sum(1 for c in score["components"] if c["key"] != "leverage"
                       for i in c["indicators"]
                       if i["value"] is not None and i["points"] is not None)


def test_level_uses_unrounded_band_stability(monkeypatch):
    facts = full_facts()
    score, ratios = inputs(facts)
    assert score["band"] == "Güçlü"
    fake = [80.0] * 6996 + [70.0] * 3004  # 0,6996 → yuvarlanınca 0,700
    monkeypatch.setattr(rel, "simulate", lambda *a, **k: list(fake))
    r = rel.assess(score, ratios, facts, SIGNALS, None, None, samples=len(fake))
    assert r["band_stability"] == 0.7
    assert r["level"] == "low"


def test_large_asset_change_message_mentions_growth():
    facts = two_years(CLEAN, {**CLEAN, "total_assets": 1000})
    msg = codes(facts)["large_asset_change"]["message"]
    assert "hızlı büyüme" in msg and "doğrudan karşılaştırılamayabilir" in msg


def _seed_db(session_factory, sic="7372"):
    from integration_support import CIK, TICKER, build_submissions
    from sqlalchemy import update

    from finsight import repository as repo
    from finsight.edgar import parse_filings
    from finsight.models import Filing
    from finsight.xbrl import extract_ttm

    cf = load("companyfacts_full_example.json")
    annual = extract_all(cf, years=0)
    data = {"company": {"cik": CIK, "ticker": TICKER, "name": "Example Corp", "sic": sic,
                        "fiscal_year_end": "0630"},
            "filings": parse_filings(build_submissions(date(2026, 11, 23))["filings"]["recent"]),
            "facts": {m: s[-4:] for m, s in annual.items()},
            "ttm": extract_ttm(cf, annual)}
    with session_factory() as s:
        cid = repo.save_collected(s, data).id
        s.execute(update(Filing).where(Filing.company_id == cid).values(analyzed=True))
        s.commit()
    return cid


def test_compute_and_save_score_survives_reliability_error(monkeypatch):
    """İnceleme 1: güvenilirlik hata atarsa skor yine kaydedilir, reliability unavailable."""
    pytest.importorskip("sqlalchemy")
    from integration_support import memory_session_factory

    from finsight import jobs
    from finsight import repository as repo

    def boom(*a, **k):
        raise RuntimeError("deneme hatası")

    monkeypatch.setattr(jobs.reliability, "assess", boom)
    factory = memory_session_factory()
    cid = _seed_db(factory)
    with factory() as s:
        score = jobs.compute_and_save_score(s, cid)
        stored = repo.load_latest_score(s, cid)
    assert stored["total"] == score["total"] is not None
    r = stored["reliability"]
    assert r["status"] == "unavailable" and r["reason"].startswith("Güvenilirlik hesaplanamadı")
    assert r["level"] is None and r["caveats"] == []


def test_cli_main_recomputes_and_writes_json(monkeypatch, tmp_path, capsys):
    """İnceleme 9: CLI geçici SQLite'ta tek şirket için çalışır, toplam değişmez, JSON yazar."""
    pytest.importorskip("sqlalchemy")
    from integration_support import TICKER

    from finsight import jobs
    from finsight import repository as repo
    from finsight.db import init_db, make_engine, make_session_factory

    url = f"sqlite:///{(tmp_path / 'cli.db').as_posix()}"
    monkeypatch.setenv("DATABASE_URL", url)
    engine = make_engine(url)
    init_db(engine)
    factory = make_session_factory(engine)
    cid = _seed_db(factory)
    with factory() as s:
        before = jobs.compute_and_save_score(s, cid)
    engine.dispose()

    out_path = tmp_path / "rel.json"
    assert rel.main([TICKER, "--json", str(out_path)]) == 0
    text = capsys.readouterr().out
    assert TICKER in text and "yatırım tavsiyesi değildir" in text
    data = json.loads(out_path.read_text(encoding="utf-8"))
    row = data["companies"][0]
    assert len(data["companies"]) == 1 and row["ticker"] == TICKER
    assert row["total"] == before["total"] and row["total_unchanged"] is True
    assert row["reliability"]["status"] == "ok"
    # v1.12: CLI v3 skor + text_view + güvenilirlik yazar (metin analizi yok → unavailable)
    assert row["method_version"] == "v3-2026-12-ttm"
    assert row["text_view"]["status"] == "unavailable" and row["text_view"]["in_score"] is False
    assert [c["code"] for c in row["reliability"]["checks"]] == list(rel.CHECK_CODES)
    engine = make_engine(url)
    with make_session_factory(engine)() as s:
        assert repo.load_latest_score(s, cid)["reliability"]["status"] == "ok"
    engine.dispose()
    # analiz edilmemiş / bilinmeyen şirket → 2
    assert rel.main(["ZZZZ"]) == 2


# --------------------------------------------------------------------------- checks (v1.12)


def _checks(facts, signals=SIGNALS, sic="7372", dynamic=None, score_patch=None):
    score, ratios = inputs(facts, signals, dynamic)
    if score_patch:
        score = {**score, **score_patch}
    got = rel.checks(score, ratios, facts, signals, dynamic, sic)
    return {c["code"]: c["status"] for c in got}, got


def test_checks_contain_ten_codes_in_fixed_order():
    """Kabul 5 (sözleşme v1.12; FR-11, NFR-06): sabit sıra, geçerli durumlar. v1.16: 11. kod
    ``capital_return_low_equity`` sona eklendi; eski 10 kod aynı yerde."""
    assert rel.CHECK_CODES == ("financial_sector", "low_coverage", "negative_equity_profitable",
                               "nonoperating_gain", "nonoperating_loss", "high_accruals",
                               "small_revenue_base", "large_asset_change", "restated_data",
                               "near_band_edge", "capital_return_low_equity")
    _, r = run(full_facts(), sic="7372")
    assert [c["code"] for c in r["checks"]] == list(rel.CHECK_CODES)
    assert all(set(c) == {"code", "status"} for c in r["checks"][:10])
    assert set(r["checks"][10]) <= {"code", "status", "reason"}
    assert {c["status"] for c in r["checks"]} <= {"triggered", "clear", "not_evaluated"}
    # tam veri, yıllık dayanak: yalnızca restated_data değerlendirilemez
    status = {c["code"]: c["status"] for c in r["checks"]}
    assert status["restated_data"] == "not_evaluated"
    assert all(v == "clear" for k, v in status.items()
               if k not in ("restated_data", "capital_return_low_equity"))
    # v1.16: fixture'da geri alım / temettü / faiz kalemi yok → değerlendirilemez
    assert status["capital_return_low_equity"] == "not_evaluated"


def test_checks_triggered_set_equals_caveat_codes():
    """``checks`` yalnızca kapsamı gösterir; tetiklenenler ``caveats`` ile aynı küme."""
    for facts, sic in ((one_year(**{**CLEAN, "stockholders_equity": -100}), "6021"),
                       (one_year(**CLEAN), None), (full_facts(), "7372")):
        _, r = run(facts, sic=sic)
        triggered = {c["code"] for c in r["checks"] if c["status"] == "triggered"}
        assert triggered == {c["code"] for c in r["caveats"]}


def test_checks_not_evaluated_when_inputs_missing():
    """Kabul 5: girdisi olmayan kural not_evaluated (v1.9'da sessizce atlanıyordu)."""
    status, _ = _checks({}, sic=None)  # hiç veri yok, SIC yok
    assert status["financial_sector"] == "not_evaluated"
    for code in ("negative_equity_profitable", "nonoperating_gain", "nonoperating_loss",
                 "high_accruals", "small_revenue_base", "large_asset_change", "restated_data",
                 "near_band_edge"):
        assert status[code] == "not_evaluated", code
    # tek yıl: önceki bilanço yok → large_asset_change değerlendirilemez
    status, _ = _checks(one_year(**CLEAN))
    assert status["large_asset_change"] == "not_evaluated"
    assert status["small_revenue_base"] == "triggered"  # gelir 1000 USD
    # gelir yok → small_revenue_base ve marj kuralları değerlendirilemez
    status, _ = _checks(one_year(**{**CLEAN, "revenue": None}))
    assert status["small_revenue_base"] == "not_evaluated"
    assert status["nonoperating_gain"] == status["nonoperating_loss"] == "not_evaluated"


def test_checks_three_valued_logic_for_partial_inputs():
    """Girdilerden biri eksik ama sonuç kesinse ``clear`` (ör. özkaynak pozitif → negatif
    özkaynak kuralı tetiklenemez); sonuç eksik girdiye bağlıysa ``not_evaluated``."""
    no_ocf = {**CLEAN, "operating_cash_flow": None}
    status, _ = _checks(one_year(**no_ocf))
    assert status["negative_equity_profitable"] == "clear"   # özkaynak > 0
    assert status["high_accruals"] == "not_evaluated"        # net kâr > 0, OCF yok
    status, _ = _checks(one_year(**{**no_ocf, "stockholders_equity": -100}))
    assert status["negative_equity_profitable"] == "not_evaluated"
    status, _ = _checks(one_year(**{**no_ocf, "net_income": -10}))
    assert status["high_accruals"] == "clear"                # net kâr ≤ 0: tetiklenemez
    # toplam varlık ≤ 0 → tahakkuk oranı anlamsız → değerlendirilemez
    status, _ = _checks(one_year(**{**CLEAN, "total_assets": 0}))
    assert status["high_accruals"] == "not_evaluated"


def test_checks_period_mismatch_is_not_evaluated():
    """TTM'de OCF yalnızca yıllık (E_A) ise net kâr (TTM) ile karıştırılmaz: not_evaluated."""
    annual, mixed = _period_mix_dynamic(ocf_end_annual=True)
    status, _ = _checks(annual, dynamic=mixed)
    assert status["high_accruals"] == "not_evaluated"
    assert status["negative_equity_profitable"] == "not_evaluated"
    annual, same = _period_mix_dynamic(ocf_end_annual=False)
    status, _ = _checks(annual, dynamic=same)
    assert status["high_accruals"] == status["negative_equity_profitable"] == "triggered"


def test_checks_restated_data_annual_vs_ttm():
    """restated_data yıllık dayanakta not_evaluated; TTM'de triggered / clear."""
    status, _ = _checks(full_facts())
    assert status["restated_data"] == "not_evaluated"
    annual, dyn = _ttm_inputs()
    status, _ = _checks(annual, dynamic=dyn)
    assert status["restated_data"] == "triggered"
    annual, clean = _clean_ttm()
    status, _ = _checks(annual, dynamic=clean)
    assert status["restated_data"] == "clear"


def test_checks_financial_sector_and_near_band_edge_statuses():
    status, _ = _checks(one_year(**CLEAN), sic="6021")
    assert status["financial_sector"] == "triggered"
    for sic in (None, "", "abc"):
        assert _checks(one_year(**CLEAN), sic=sic)[0]["financial_sector"] == "not_evaluated"
    assert _checks(one_year(**CLEAN), sic="7372")[0]["financial_sector"] == "clear"
    assert _checks(full_facts(), score_patch={"total": 76.0})[0]["near_band_edge"] == \
        "triggered"
    assert _checks(full_facts(), score_patch={"total": 77.5})[0]["near_band_edge"] == "clear"


def test_explanation_reports_check_counts():
    _, r = run(full_facts(), sic="7372")
    # v1.16: 11 kontrol; bağlam kalemleri olmayan fixture'da capital_return_low_equity de
    # değerlendirilemez (1 + 1).
    assert "Tanımlı uyarı kontrolleri: 11 kontrolden 0 tetiklendi" in r["explanation"]
    assert "2 kontrol veri yetersizliğinden değerlendirilemedi" in r["explanation"]


def test_monte_carlo_uses_five_financial_components():
    """Sözleşme v1.12: Monte Carlo yalnızca 5 finansal bileşen üzerinde (mc-v2 kuralı aynı)."""
    specs = rel.sample_specs(20)
    assert all([c["key"] for c in spec] == [c["key"] for c in COMPONENTS] for spec in specs)
    assert len(COMPONENTS) == 5
    for spec in specs:
        for base, comp in zip(COMPONENTS, spec):
            d = min(5, base["weight"] - 1)
            assert base["weight"] - d <= comp["weight"] <= base["weight"] + d


def test_missing_liquidity_is_low_coverage_high_and_level_low():
    """COVERAGE_HIGH 0,85 korunur; kapsam skorun kendi 85 ağırlığına göredir: 15 ağırlıklı tek
    bileşenin (likidite) eksikliği 70/85 ≈ 0,82 → low_coverage "high", level "low"."""
    assert rel.COVERAGE_HIGH == 0.85
    facts = copy.deepcopy(full_facts())
    facts.pop("current_assets")
    facts.pop("current_liabilities")
    score, r = run(facts, sic="7372")
    assert score["missing_components"] == ["liquidity"]
    assert score["coverage"] == pytest.approx(70 / 85)
    c = next(c for c in r["caveats"] if c["code"] == "low_coverage")
    assert c["severity"] == "high"
    assert r["level"] == "low"


def _strip_parts(dyn, keep: str | None = None):
    d = copy.deepcopy(dyn)
    for group in ("latest", "prior"):
        for metric, point in (d.get(group) or {}).items():
            if point and metric != keep:
                point["derived_from"] = None
    return d


def test_restated_data_not_evaluated_when_no_ttm_parts_inspected():
    """TTM dayanağında hiçbir kalemin parçası (derived_from) incelenemediyse (TTM kurulamamış /
    yıllığa düşmüş kalemler) restated_data not_evaluated."""
    annual, clean = _clean_ttm()
    status, _ = _checks(annual, dynamic=_strip_parts(clean))
    assert status["restated_data"] == "not_evaluated"
    assert "restated_data" not in codes(annual, dynamic=_strip_parts(clean))


def test_restated_data_partial_inspection_is_clear():
    """Kısmi inceleme: tek kalemin parçaları incelenip düzeltme bulunmadıysa clear ("skorun TTM
    parçalarında yeniden düzenleme bulunmadı")."""
    annual, clean = _clean_ttm()
    status, _ = _checks(annual, dynamic=_strip_parts(clean, keep="revenue"))
    assert status["restated_data"] == "clear"
