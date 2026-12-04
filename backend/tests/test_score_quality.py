"""Skor kapsamı ve karşılaştırılabilirlik (FR-11, FR-13, NFR-06; sözleşme v1.6).

Puan hesabı değişmedi; burada yalnızca yeni alanlar test edilir: ``coverage`` /
``used_weight`` / ``total_weight``, ``applicability`` (finans sektörü SIC 6000–6799) ve
/compare ``score_notes``.
"""

import pytest
from conftest import load

from finsight.ratios import compute_ratios
from finsight.scoring import (COMPONENTS, NOTE_FINANCIAL, applicability, compute_score,
                              coverage_fields)
from finsight.views import compare_score_brief, score_notes, score_view
from finsight.xbrl import extract_all

FULL = load("companyfacts_full_example.json")
SIGNALS = {"mdna_net_tone": 0.08, "risk_net_tone": -0.5, "risk_added": 3}


def _score(signals, years=4):
    facts = extract_all(FULL, years=years)
    return compute_score(compute_ratios(facts, periods=3), facts, signals)


# ---- kapsam ----

def test_full_data_coverage_is_one():
    s = _score(SIGNALS)
    assert s["missing_components"] == []
    # v3 (sözleşme v1.12): toplam ağırlık 85 (yalnızca finansal bileşenler)
    assert (s["used_weight"], s["total_weight"], s["coverage"]) == (85, 85, 1.0)


def test_missing_text_signals_do_not_reduce_coverage():
    """v3: metin sinyalleri skora girmez; yoklukları kapsamı düşürmez (FR-11, v1.12)."""
    assert _score({})["coverage"] == 1.0 and _score({})["missing_components"] == []


def test_missing_component_reduces_coverage_and_matches_components():
    """Büyüme (10) yoksa kullanılan ağırlık 75/85; değer bileşenlerin available alanlarıyla
    aynı (açıklama metniyle de tutarlı)."""
    s = _score({}, years=1)
    assert s["missing_components"] == ["growth"]
    assert s["used_weight"] == 75 and s["coverage"] == pytest.approx(75 / 85)
    assert s["used_weight"] == sum(c["weight"] for c in s["components"] if c["available"])
    assert "75/85" in s["explanation"]


def test_coverage_reported_even_when_total_not_produced():
    """Kullanılabilen ağırlık 50'nin altında → total None; kapsam yine raporlanır."""
    s = compute_score(compute_ratios({}, 3), {}, {})
    assert s["total"] is None
    assert s["coverage"] == 0.0 and s["used_weight"] == 0


def test_coverage_derived_for_old_snapshot_without_fields():
    """v1.6 öncesi kaydedilmiş skor (alanlar yok): bileşenlerden türetilir."""
    old = {k: v for k, v in _score({}, years=1).items()
           if k not in ("coverage", "used_weight", "total_weight")}
    assert coverage_fields(old) == {"coverage": pytest.approx(75 / 85), "used_weight": 75,
                                    "total_weight": 85}
    # v2.x kaydı (7 bileşen, metin bileşenleri eksik): bileşenlerden 85/100 türetilir
    legacy = {"components": [{"weight": w, "available": a} for w, a in (
        (25, True), (20, True), (15, True), (15, True), (10, True), (10, False), (5, False))]}
    assert coverage_fields(legacy) == {"coverage": pytest.approx(0.85), "used_weight": 85,
                                       "total_weight": 100}
    assert coverage_fields(None) == {"coverage": None, "used_weight": None, "total_weight": None}
    assert coverage_fields({"components": []})["coverage"] is None


def test_components_spec_changes_weights():
    """Ağırlık değiştirilince toplam beklenen ağırlıklı ortalamaya eşit olur."""
    base = _score(SIGNALS)
    spec = [dict(c) for c in COMPONENTS]
    spec[0]["weight"] = 30  # kârlılık 25 → 30
    changed = compute_score(compute_ratios(extract_all(FULL, years=4), periods=3),
                            extract_all(FULL, years=4), SIGNALS, components_spec=spec)
    scores = {c["key"]: c["score"] for c in base["components"]}
    weights = {c["key"]: c["weight"] for c in spec}
    expected = sum(weights[k] * scores[k] for k in scores) / sum(weights.values())
    assert changed["total"] == pytest.approx(round(expected, 1), abs=0.051)
    assert changed["total_weight"] == 90 and COMPONENTS[0]["weight"] == 25  # kopya değişti


# ---- uygulanabilirlik (finans sektörü) ----

@pytest.mark.parametrize("sic,status", [
    ("6000", "limited"), ("6021", "limited"), ("6798", "limited"), ("6799", "limited"),
    (6311, "limited"), ("5999", "standard"), ("6800", "standard"), ("7372", "standard"),
    (None, "standard"), ("", "standard"), ("abc", "standard"), (" 6022 ", "limited"),
])
def test_applicability_financial_sic_range(sic, status):
    a = applicability(sic)
    assert a["status"] == status
    assert (a["note"] == NOTE_FINANCIAL) if status == "limited" else a["note"] is None


def test_score_view_carries_quality_fields():
    s = _score({}, years=1)
    view = score_view(s, {"ticker": "BANK", "sic": "6021"})
    assert view["coverage"] == pytest.approx(75 / 85)
    assert view["applicability"]["status"] == "limited"
    assert view["total"] == s["total"]  # skor yine hesaplanır, yalnızca uyarı eklenir
    # Şirket bilinmiyorsa uygunluk iddia edilmez (finans şirketine yanlışlıkla "standard" yok).
    assert score_view(s)["applicability"] is None
    assert score_view(None, {"sic": "6021"})["applicability"]["status"] == "limited"


# ---- karşılaştırma notları ----

def _brief(ticker, signals=SIGNALS, sic="7372", years=4, **over):
    score = {**_score(signals, years), **over}
    return {"ticker": ticker, "score": compare_score_brief(score, {"sic": sic})}


def test_same_method_same_coverage_no_notes():
    assert score_notes([_brief("AAA"), _brief("BBB")]) == []


def test_different_coverage_note_lists_each_company():
    notes = score_notes([_brief("AAA"), _brief("BBB", years=1)])
    assert len(notes) == 1
    assert "AAA %100" in notes[0] and "BBB %88" in notes[0]  # 75/85 = %88


def test_basis_period_method_and_sector_notes():
    a = _brief("AAA")
    b = _brief("BBB", basis="ttm", as_of_period="2026-09-30", method_version="v1-2026-11",
               sic="6021")
    notes = score_notes([a, b])
    text = " ".join(notes)
    assert "veri dayanağı farklı" in text and "BBB son on iki ay (TTM)" in text
    assert "farklı dönemlere ait" in text
    assert "farklı yöntem sürümüyle" in text
    assert notes[-1].startswith("BBB: finans")  # sektör notu her zaman sonda
    assert len(notes) == 4


def test_close_period_ends_are_comparable():
    """52–53 haftalık mali yıl kayması (birkaç gün) not üretmez."""
    a = _brief("AAA", as_of_period="2025-06-30")
    b = _brief("BBB", as_of_period="2025-06-28")
    assert score_notes([a, b]) == []


def test_one_quarter_apart_is_noted():
    """İnceleme bulgusu: bir çeyrek fark (92 gün) eskiden (eşik 100 gün) not üretmiyordu."""
    a = _brief("AAA", as_of_period="2026-06-30")
    b = _brief("BBB", as_of_period="2026-09-30")
    notes = score_notes([a, b])
    assert len(notes) == 1 and "farklı dönemlere ait" in notes[0]


def test_unreadable_period_is_skipped_not_500():
    a = _brief("AAA", as_of_period="2026-06-30")
    b = _brief("BBB", as_of_period="geçersiz")
    assert score_notes([a, b]) == []


def test_companies_without_score_are_ignored():
    empty = {"ticker": "EMPT", "score": None}
    no_total = {"ticker": "LOW", "score": {**_brief("LOW")["score"], "total": None,
                                          "coverage": 0.3}}
    assert score_notes([_brief("AAA"), empty, no_total]) == []
    assert score_notes([_brief("AAA")]) == []


def test_single_scored_financial_company_still_gets_sector_note():
    """İnceleme bulgusu: skoru olan tek şirket finans sektöründeyse kıyas notu yok ama sektör
    uyarısı verilir."""
    notes = score_notes([_brief("BANK", sic="6021"), {"ticker": "EMPT", "score": None}])
    assert notes == ["BANK: finans, sigorta veya gayrimenkul sektöründe (SIC 6000–6799); skor "
                     "yöntemi bu kuruluşlar için tasarlanmadı."]
