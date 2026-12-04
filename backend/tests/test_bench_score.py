"""bench_score: skor duyarlılık analizi (FR-11, P1). Saf fonksiyonlar; veritabanı ve ağ yok."""

import pytest
from conftest import load

from finsight.bench_score import analyze, report, scenarios, spearman
from finsight.ratios import compute_ratios
from finsight.scoring import COMPONENTS, compute_score, lin
from finsight.xbrl import extract_all

FULL = load("companyfacts_full_example.json")


def _inputs(signals, years=4):
    facts = extract_all(FULL, years=years)
    return {"facts": facts, "dynamic": None, "signals": signals,
            "ratios": compute_ratios(facts, periods=3)}


def test_spearman_basic_cases():
    assert spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    assert spearman([1, 2, 2, 3], [1, 2, 2, 3]) == pytest.approx(1.0)  # eşitlikler
    assert spearman([1, 1, 1], [1, 2, 3]) is None  # sabit seri
    assert spearman([1], [1]) is None


def test_scenarios_change_exactly_one_thing_and_keep_original():
    sc = scenarios()
    n_ind = sum(len(c["indicators"]) for c in COMPONENTS)
    families = [s["family"] for s in sc]
    # Ağırlığı 0'a düşüren adım (ağırlık 5 olan bileşen; v3'te yok) atlanır: o bir çıkarma
    # senaryosudur.
    zero_steps = sum(1 for c in COMPONENTS if c["weight"] - 5 <= 0)
    assert families.count("agirlik") == 2 * len(COMPONENTS) - zero_steps
    assert all(c["weight"] > 0 for s in sc if s["family"] == "agirlik" for c in s["spec"])
    assert families.count("esik") == 4 * n_ind
    assert families.count("cikar") == len(COMPONENTS)
    assert families.count("esit") == 1
    for s in sc:
        if s["family"] in ("agirlik", "cikar"):
            changed = [i for i, (a, b) in enumerate(zip(COMPONENTS, s["spec"]))
                       if a["weight"] != b["weight"]]
            assert len(changed) == 1, s["name"]
        if s["family"] == "esik":
            changed = [(i, j) for i, (a, b) in enumerate(zip(COMPONENTS, s["spec"]))
                       for j, (x, y) in enumerate(zip(a["indicators"], b["indicators"]))
                       if x != y]
            assert len(changed) == 1, s["name"]
    assert COMPONENTS[0]["weight"] == 25  # özgün tanım değişmedi (derin kopya)


def test_equal_weight_scenario_keeps_total_weight_100_and_produces_scores():
    """Hata önleme: ağırlıklar 1 olsaydı 'kullanılan ağırlık ≥ 50' kuralı yüzünden skor
    üretilmezdi (eşit ağırlık senaryosu 0 değişim gösteriyordu)."""
    spec = next(s["spec"] for s in scenarios() if s["family"] == "esit")
    assert sum(c["weight"] for c in spec) == pytest.approx(100)
    inp = _inputs({"mdna_net_tone": 0.08, "risk_net_tone": -0.5, "risk_added": 3})
    r = compute_score(inp["ratios"], inp["facts"], inp["signals"], components_spec=spec)
    assert r["total"] is not None
    expected = sum(c["score"] for c in r["components"]) / len(r["components"])
    assert r["total"] == pytest.approx(round(expected, 1), abs=0.051)


def test_analyze_base_matches_production_score_and_reports_families():
    inputs = {"FULL": _inputs({"mdna_net_tone": 0.08, "risk_net_tone": -0.5, "risk_added": 3}),
              "ONEYEAR": _inputs({}, years=1)}
    res = analyze(inputs)
    for t, inp in inputs.items():
        prod = compute_score(inp["ratios"], inp["facts"], inp["signals"])
        assert res["per_company"][t]["base_total"] == prod["total"]
    assert set(res["families"]) == {"agirlik", "esik", "cikar", "esit"}
    assert len(res["scenarios"]) == len(scenarios())
    for fam in res["families"].values():
        assert fam["max_abs_delta"] is not None and fam["max_abs_delta"] >= 0
    # Tek yıllık şirkette büyüme zaten yok: büyümeyi çıkarmak skoru değiştirmez.
    row = next(r for r in res["scenarios"] if r["name"] == "growth çıkarıldı")
    assert row["totals"]["ONEYEAR"] == res["per_company"]["ONEYEAR"]["base_total"]
    # v3: metin bileşeni senaryosu yok (sözleşme v1.12)
    assert not any("text_tone" in r["name"] or "risk_change" in r["name"]
                   for r in res["scenarios"])
    text = report(res)
    assert "Skor duyarlılık analizi: 2 şirket" in text and "yatırım tavsiyesi değildir" in text


def test_threshold_moves_have_consistent_direction_for_normal_and_reversed_indicators():
    """İnceleme bulgusu: ×1,2 / ×0,8 negatif eşikte gevşetiyor, pozitifte sıkılaştırıyordu.
    Yeni senaryolarda "sıkılaştır" her göstergede (normal, ters, negatif eşikli) aynı değere
    daha az puan, "gevşet" daha çok puan verir; genişlet/daralt aralığın ortasını korur."""
    by_name = {s["name"]: s["spec"] for s in scenarios() if s["family"] == "esik"}
    for ci, comp in enumerate(COMPONENTS):
        for ii, (key, _label, _kind, a, b) in enumerate(comp["indicators"]):
            mid = a + 0.5 * (b - a)  # taban puanı 50
            q = a + 0.25 * (b - a)   # taban puanı 25
            pts = {move: lin(q, *by_name[f"{key} eşikleri {move}"][ci]["indicators"][ii][3:])
                   for move in ("sıkılaştır", "gevşet", "genişlet", "daralt")}
            assert pts["sıkılaştır"] < lin(q, a, b) < pts["gevşet"], key
            for move in ("genişlet", "daralt"):
                spec_ind = by_name[f"{key} eşikleri {move}"][ci]["indicators"][ii]
                assert lin(mid, *spec_ind[3:]) == pytest.approx(50.0), (key, move)


def test_no_effect_and_no_total_are_reported():
    """Büyümesi olmayan (tek yıllık) iki şirkette büyüme eşik senaryoları hiçbir şeyi
    etkilemez; raporda 'etkisiz' olarak işaretlenir ve ortalamaya girmez."""
    res = analyze({"A": _inputs({}, years=1), "B": _inputs({}, years=1)})
    idle = [r for r in res["scenarios"] if r["no_effect"]]
    assert any(r["name"].startswith("revenue_yoy eşikleri") for r in idle)
    fam = res["families"]["esik"]
    assert fam["no_effect_scenarios"] == sum(1 for r in idle if r["family"] == "esik")
    assert fam["no_total"] == 0 and fam["company_scenarios"] == fam["scenarios"] * 2
