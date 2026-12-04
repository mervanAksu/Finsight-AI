"""``/score.validation`` sabit özeti (sözleşme v1.12 kabul ölçütü 4 ve 6; FR-11, NFR-06).

Özet değerleri ``docs/olcumler/dogrulama-c.json`` (ana evren) ile birebir aynı olmalıdır; bu
test JSON'u okuyup 3 ondalığa yuvarlanmış değerleri sabitlerle karşılaştırır. Ağ yok.
"""

from __future__ import annotations

import json
import pathlib

import pytest

from finsight import validation_summary as vs

REPO = pathlib.Path(__file__).resolve().parents[2]
RESULTS = REPO / "docs" / "olcumler" / "dogrulama-c.json"
README = REPO / "docs" / "olcumler" / "README.md"


@pytest.fixture(scope="module")
def results() -> dict:
    return json.loads(RESULTS.read_text(encoding="utf-8"))


def _r3(x: float) -> float:
    return round(x, 3)


def test_constants_match_dogrulama_c_json(results):
    """Kabul 4: AUC, AUC GA, olay sayıları, ROA ΔAUC ve GA dogrulama-c.json ile eşit."""
    main = results["main"]
    by_key = {o["key"]: o for o in main["outcomes"]}
    assert [o["source_key"] for o in vs.OUTCOMES] == ["o1", "o1b", "o3"]
    for const in vs.OUTCOMES:
        outcome = by_key[const["source_key"]]
        auc = next(a for a in outcome["auc"] if a["measure"] == "score")
        delta = next(d for d in outcome["delta_auc"] if d["a"] == "score" and d["b"] == "roa")
        assert auc["status"] == "ok" and delta["status"] == "ok"
        assert const["auc"] == _r3(auc["auc"]), const["key"]
        assert tuple(const["auc_ci"]) == (_r3(auc["ci_low"]), _r3(auc["ci_high"])), const["key"]
        assert const["events_firm_years"] == outcome["events"], const["key"]
        assert const["events_companies"] == outcome["event_companies"], const["key"]
        assert const["delta_auc"] == _r3(delta["delta_auc"]), const["key"]
        assert tuple(const["delta_ci"]) == (_r3(delta["ci_low"]), _r3(delta["ci_high"])), \
            const["key"]
    assert vs.SAMPLE["companies"] == main["companies"] == 149
    assert vs.SAMPLE["firm_years"] == main["firm_years"] == 887
    # test edilen tanım: JSON'daki yöntem sürümü (yıllık dayanak, §8)
    assert results["method_version"] in vs.NOTE_VALIDATION_TESTED_DEFINITION


def test_basis_tested_follows_e3_decision():
    """E3 ön kayıtlı birincil kararı (docs/dogrulama-plani-e3.md §4) ile BASIS_TESTED aynı;
    karar yalnızca tam ve geçerli çalıştırmadan alınır (Sapma 12; FR-11, NFR-06)."""
    e3 = json.loads((REPO / "docs" / "olcumler" / "dogrulama-e3.json").read_text(encoding="utf-8"))
    dec = e3["decision"]
    assert dec["valid_for_decision"] is True
    assert e3["incomplete"] is False and e3["limited_run"] is False
    assert vs.BASIS_TESTED == dec["basis_tested"] == "annual+ttm"
    assert dec["decision"] == "ttm_validated"
    assert dec["auc_score_ttm"]["ci_low"] > 0.5
    assert dec["delta_auc_score_ttm_minus_score_ann"]["ci_low"] > -0.05
    assert e3["method_version"] in vs.NOTE_VALIDATION_TESTED_DEFINITION


def test_sample_period_and_values_match_readme():
    """README §8 ile tutarlılık (dönem ve tablo değerleri)."""
    text = README.read_text(encoding="utf-8")
    assert "FY2016–FY2023" in text and vs.SAMPLE["period"] == "FY2016–FY2023"
    assert "0,824** [0,781; 0,863]" in text
    assert "−0,059 [−0,094; −0,028]" in text and "+0,070 [−0,008; 0,164]" in text


def test_verdicts_follow_rule_and_match_json_interpretation(results):
    """Kabul 4: verdict kuralı; JSON'daki yorumla uyumlu (O1 daha kötü, diğerleri ayırt
    edilemiyor)."""
    got = {o["key"]: o["vs_roa"]["verdict"] for o in vs.outcomes()}
    assert got == {"loss_next_year": "worse", "profit_to_loss": "not_distinguishable",
                   "bankruptcy_24m": "not_distinguishable"}


@pytest.mark.parametrize("low, high, expected", [
    (0.01, 0.2, "better"), (-0.2, -0.01, "worse"), (-0.1, 0.1, "not_distinguishable"),
    (0.0, 0.1, "not_distinguishable"),   # alt sınır tam 0: tamamen üstünde değil
    (-0.1, 0.0, "not_distinguishable"),  # üst sınır tam 0: tamamen altında değil
    (0.0, 0.0, "not_distinguishable"),
])
def test_verdict_rule(low, high, expected):
    assert vs.verdict(low, high) == expected


def _v3(**over):
    return {"total": 72.0, "method_version": "v3-2026-12-ttm", "basis": "annual", **over}


def test_validation_view_shape_for_v3_annual():
    view = vs.validation_view(_v3())
    assert set(view) == {"applies", "reason", "tested_definition", "basis_tested", "basis_note",
                         "sample", "outcomes", "summary", "doc"}
    assert view["applies"] is True and view["reason"] is None
    assert view["basis_note"] is None  # yıllık dayanak test edilen dayanakla aynı
    assert view["tested_definition"] == vs.NOTE_VALIDATION_TESTED_DEFINITION
    assert view["basis_tested"] == "annual+ttm"
    assert view["sample"] == {"companies": 149, "firm_years": 887, "period": "FY2016–FY2023",
                              "note": vs.NOTE_VALIDATION_SAMPLE}
    assert [o["key"] for o in view["outcomes"]] == ["loss_next_year", "profit_to_loss",
                                                     "bankruptcy_24m"]
    o1 = view["outcomes"][0]
    assert o1 == {"key": "loss_next_year", "label": "Sonraki yıl zarar", "auc": 0.824,
                  "auc_ci": [0.781, 0.863], "events_firm_years": 377, "events_companies": 97,
                  "vs_roa": {"delta_auc": -0.059, "ci": [-0.094, -0.028], "verdict": "worse"}}
    assert view["doc"] == "docs/olcumler/README.md §8, §12"
    assert view["summary"] == vs.NOTE_VALIDATION_SUMMARY
    # Altman Z″ / Piotroski yanıta girmez
    assert "z2" not in json.dumps(view) and "piotroski" not in json.dumps(view).lower()
    json.dumps(view)


def test_basis_note_absent_after_ttm_validated():
    """E3 TTM'i doğruladı: TTM dayanaklı skorda da basis_note yok (ön kayıt §4)."""
    assert vs.validation_view(_v3(basis="ttm"))["basis_note"] is None
    assert vs.validation_view(_v3(basis="annual"))["basis_note"] is None


def test_basis_note_for_ttm_when_only_annual_tested(monkeypatch):
    """Dayanak yalnızca yıllık test edilmiş olsaydı TTM skorda not dolu olurdu (kural korunur)."""
    monkeypatch.setattr(vs, "BASIS_TESTED", "annual")
    assert vs.validation_view(_v3(basis="ttm"))["basis_note"] == vs.NOTE_VALIDATION_BASIS_TTM
    assert vs.validation_view(_v3(basis="annual"))["basis_note"] is None


@pytest.mark.parametrize("version", ["v2.2-2026-12-ttm", "v2.1-2026-12-ttm", "v2-2026-11-ttm",
                                     "v1-2026-11", None])
def test_legacy_scores_do_not_apply(version):
    """Kabul 6: eski (v1 / v2.x, metin bileşenli) kayıt → applies false + sözleşmedeki neden."""
    view = vs.validation_view({"total": 70.0, "method_version": version, "basis": "annual"})
    assert view["applies"] is False
    assert view["reason"] == ("Bu skor metin bileşenleri içeren eski yöntemle hesaplandı; "
                              "tarihsel test yalnızca finansal bileşenleri kapsar.")
    assert view["outcomes"]  # özet yine gösterilir


def test_no_score_or_no_total_does_not_apply():
    for score in (None, {}, _v3(total=None)):
        view = vs.validation_view(score)
        assert view["applies"] is False and view["reason"] == vs.REASON_VALIDATION_NO_TOTAL


def test_view_returns_independent_copies():
    a = vs.validation_view(_v3())
    a["sample"]["companies"] = 0
    a["outcomes"][0]["auc_ci"][0] = 0
    b = vs.validation_view(_v3())
    assert b["sample"]["companies"] == 149 and b["outcomes"][0]["auc_ci"][0] == 0.781


@pytest.mark.parametrize("sic", ["6021", "6000", "6799", " 6311 "])
def test_financial_sector_does_not_apply(sic):
    """Test evreni finans sektörünü (SIC 6000–6799) dışladı → applies false + neden."""
    view = vs.validation_view(_v3(), {"sic": sic})
    assert view["applies"] is False
    assert view["reason"] == vs.REASON_VALIDATION_FINANCIAL == (
        "Tarihsel test finans, sigorta ve gayrimenkul şirketlerini (SIC 6000–6799) kapsamadı; "
        "sonuçlar bu şirkete uygulanmaz.")


@pytest.mark.parametrize("company", [None, {}, {"sic": None}, {"sic": "7372"}, {"sic": "6800"}])
def test_non_financial_or_unknown_sector_applies(company):
    assert vs.validation_view(_v3(), company)["applies"] is True


def test_reason_priority_legacy_then_no_total_then_financial():
    """Öncelik: eski kayıt > toplam yok > finans sektörü."""
    bank = {"sic": "6021"}
    legacy = {"total": None, "method_version": "v2.2-2026-12-ttm"}
    assert vs.validation_view(legacy, bank)["reason"] == vs.REASON_VALIDATION_LEGACY
    assert vs.validation_view(_v3(total=None), bank)["reason"] == vs.REASON_VALIDATION_NO_TOTAL
    assert vs.validation_view(None, bank)["reason"] == vs.REASON_VALIDATION_NO_TOTAL
    assert vs.validation_view(_v3(), bank)["reason"] == vs.REASON_VALIDATION_FINANCIAL


def test_summary_text_matches_results():
    """Özet metni ölçülen sonuçla tutarlı: iflas 16 şirket / 27 olay, O1'de ROA'dan zayıf."""
    o3 = next(o for o in vs.OUTCOMES if o["key"] == "bankruptcy_24m")
    assert f"{o3['events_companies']} şirketteki {o3['events_firm_years']} olay" in \
        vs.NOTE_VALIDATION_SUMMARY
    assert "ROA'dan zayıf" in vs.NOTE_VALIDATION_SUMMARY
    assert "149'unun gözlemi var" in vs.NOTE_VALIDATION_SAMPLE
