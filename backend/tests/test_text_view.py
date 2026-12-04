"""Metinsel risk görünümü ``text_view`` ve bölüm benzerliği (sözleşme v1.12 kabul ölçütü 3;
FR-08, FR-09, FR-11, NFR-06).

Saf fonksiyonlar; ağ ve veritabanı yok (veritabanı testi ``importorskip`` ile). Metinler
sentetiktir.
"""

from __future__ import annotations

from datetime import date

import pytest

from finsight import text_view as tv
from finsight.risk_diff import SECTION_SIMILARITY_METHOD, section_similarity

RISK_OLD = ("Our supply chain depends on a limited number of suppliers in Asia. "
            "Disruptions could delay shipments and increase component costs.\n\n"
            "We face intense competition from larger firms with greater resources.")
RISK_NEW = ("Our supply chain depends on a limited number of suppliers in Asia. "
            "Disruptions could delay shipments and increase component costs.\n\n"
            "We face intense competition from larger firms with greater resources.\n\n"
            "New export control regulations may restrict sales of advanced products.")
OLD_10K = {"id": 1, "form": "10-K", "accession_no": "0000000009-25-000001",
           "filing_date": date(2025, 2, 1), "report_date": date(2024, 12, 31)}
NEW_10K = {"id": 2, "form": "10-K", "accession_no": "0000000009-26-000001",
           "filing_date": date(2026, 2, 1), "report_date": date(2025, 12, 31)}
Q_FILING = {"form": "10-Q", "accession_no": "0000000009-26-000005",
            "filing_date": date(2026, 5, 1)}
SIGNALS = {"mdna_net_tone": 0.08, "risk_net_tone": -0.52, "risk_added": 24,
           "mdna_filing": Q_FILING, "risk_filing": NEW_10K, "tone_model": "ProsusAI/finbert"}
RISK = {"old_filing": OLD_10K, "new_filing": NEW_10K,
        "counts": {"added": 24, "removed": 6, "modified": 43, "unchanged": 64},
        "changes": []}


# --------------------------------------------------------------------------- section_similarity


def test_section_similarity_identical_text_is_one():
    """Kabul 3: aynı metin → 1,0."""
    assert section_similarity(RISK_OLD, RISK_OLD) == pytest.approx(1.0)
    assert section_similarity(RISK_OLD, RISK_OLD) <= 1.0  # kırpılır


def test_section_similarity_no_common_tokens_is_zero():
    """Kabul 3: ortak kelimesi olmayan metin → 0."""
    assert section_similarity("Inventory obsolescence risk rises sharply.",
                              "Currency fluctuations hurt overseas margins.") == 0.0


def test_section_similarity_between_zero_and_one_and_symmetric():
    s = section_similarity(RISK_OLD, RISK_NEW)
    assert 0.5 < s < 1.0
    assert section_similarity(RISK_NEW, RISK_OLD) == pytest.approx(s)
    # yalnızca durak kelime değişikliği belirteçleri değiştirmez (aynı belirteçleme)
    assert section_similarity("The risks are high.", "Risks high!") == pytest.approx(1.0)


@pytest.mark.parametrize("old, new", [(None, RISK_NEW), (RISK_OLD, None), ("", RISK_NEW),
                                      ("the and of", RISK_NEW), ("...", "!!!")])
def test_section_similarity_missing_text_is_none(old, new):
    """Eksik veri sıfır değildir: metin yoksa veya anlamlı belirteç yoksa None."""
    assert section_similarity(old, new) is None


def test_section_similarity_method_name():
    assert SECTION_SIMILARITY_METHOD == "tfidf-cosine-v1"


# --------------------------------------------------------------------------- text_view


def test_text_view_ok_shape_and_values():
    view = tv.build_text_view(SIGNALS, RISK, RISK_OLD, RISK_NEW)
    assert set(view) == {"status", "reason", "in_score", "validated", "note", "tone",
                         "risk_change"}
    assert view["status"] == "ok" and view["reason"] is None
    assert view["in_score"] is False and view["validated"] is False
    assert view["note"] == tv.NOTE_TEXT_VIEW
    tone = view["tone"]
    assert tone == {"model": "ProsusAI/finbert",
                    "mdna_net_tone": 0.08, "mdna_filing": {
                        "form": "10-Q", "accession_no": Q_FILING["accession_no"],
                        "filing_date": date(2026, 5, 1)},
                    "risk_net_tone": -0.52, "risk_filing": {
                        "form": "10-K", "accession_no": NEW_10K["accession_no"],
                        "filing_date": date(2026, 2, 1)}}
    rc = view["risk_change"]
    assert rc["old_filing"]["accession_no"] == OLD_10K["accession_no"]
    assert rc["new_filing"] == {"form": "10-K", "accession_no": NEW_10K["accession_no"],
                                "filing_date": date(2026, 2, 1)}
    assert rc["counts"] == RISK["counts"]
    assert rc["new_paragraphs"] == 24 + 43 + 64 == 131
    assert rc["old_paragraphs"] == 6 + 43 + 64 == 113
    assert rc["shares"] == {"added": 0.183, "modified": 0.328, "removed": 0.053}
    assert rc["section_similarity"] == round(section_similarity(RISK_OLD, RISK_NEW), 3)
    assert rc["similarity_method"] == "tfidf-cosine-v1"


def test_text_view_has_no_score_or_judgement_fields():
    """Puansız ve yorumsuz: bant, puan, iyi / kötü alanı yok; yatırım tavsiyesi dili yok."""
    view = tv.build_text_view(SIGNALS, RISK, RISK_OLD, RISK_NEW)

    def keys(obj):
        if isinstance(obj, dict):
            for k, v in obj.items():
                yield k
                yield from keys(v)

    assert not set(keys(view)) & {"points", "band", "score", "total", "level", "weight"}
    note = tv.NOTE_TEXT_VIEW.lower()
    for word in (" al ", " sat ", " tut ", "tavsiye"):
        assert word not in f" {note} "


def test_text_view_unavailable_without_text_analysis():
    """Kabul 3: metin analizi yoksa status unavailable + Türkçe neden."""
    for signals, risk in ((None, None), ({}, None),
                          ({"mdna_net_tone": None, "risk_net_tone": None}, None)):
        view = tv.build_text_view(signals, risk)
        assert view["status"] == "unavailable"
        assert view["reason"] == tv.REASON_TEXT_VIEW_NO_ANALYSIS
        assert view["tone"] is None and view["risk_change"] is None
        assert view["in_score"] is False and view["validated"] is False
        assert view["note"] == tv.NOTE_TEXT_VIEW
    assert tv.unavailable("x")["reason"] == "x"


def test_text_view_risk_change_null_without_two_10ks():
    """Kabul 3: iki 10-K yoksa risk_change null; ton varsa görünüm yine ok."""
    for risk in (None, {"old_filing": None, "new_filing": NEW_10K, "counts": RISK["counts"]}):
        view = tv.build_text_view(SIGNALS, risk)
        assert view["status"] == "ok" and view["risk_change"] is None
        assert view["tone"]["mdna_net_tone"] == 0.08


def test_text_view_risk_only_and_tone_partial():
    view = tv.build_text_view({"risk_net_tone": -0.3, "risk_filing": NEW_10K}, RISK)
    assert view["tone"]["mdna_net_tone"] is None and view["tone"]["mdna_filing"] is None
    assert view["tone"]["risk_net_tone"] == -0.3 and view["tone"]["model"] is None
    view = tv.build_text_view(None, RISK)  # ton yok, risk farkı var → ok
    assert view["status"] == "ok" and view["tone"] is None
    assert view["risk_change"]["section_similarity"] is None  # metin verilmedi


def test_text_view_zero_paragraph_shares_are_none():
    """Sıfıra bölme yok: paragraf sayısı 0 ise pay None."""
    risk = {**RISK, "counts": {"added": 0, "removed": 0, "modified": 0, "unchanged": 0}}
    rc = tv.build_text_view(None, risk)["risk_change"]
    assert rc["new_paragraphs"] == rc["old_paragraphs"] == 0
    assert rc["shares"] == {"added": None, "modified": None, "removed": None}
    only_removed = {**RISK, "counts": {"added": 0, "removed": 4, "modified": 0,
                                       "unchanged": 0}}
    rc = tv.build_text_view(None, only_removed)["risk_change"]
    assert rc["shares"] == {"added": None, "modified": None, "removed": 1.0}


def test_text_view_nan_tone_is_missing():
    view = tv.build_text_view({"mdna_net_tone": float("nan"), "risk_net_tone": None}, None)
    assert view["status"] == "unavailable"
