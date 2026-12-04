"""Sözleşme v1.12 "Model C" görünüm alanları ve eski kayıtlar (kabul ölçütü 3, 4, 6; FR-11,
NFR-06).

- ``/score`` ve ``/overview.score``: ``computed_at``, ``validation``, ``text_view``.
- Eski (v2.x, 7 bileşenli) kayıt olduğu gibi döner: ``text_view: null``,
  ``validation.applies: false``, ``reliability.checks`` yok.
- ``/companies``: ``last_periodic_filing_date``.

Saf görünüm testleri ağsız; veritabanı testleri ``importorskip("sqlalchemy")`` ile.
Sentetik şirket: "Example Corp".
"""

from __future__ import annotations

import copy
import json
from datetime import date, datetime, timedelta

import pytest
from conftest import load

import legacy_scoring_v22 as legacy
from finsight import reliability as rel
from finsight import text_view as tv
from finsight import validation_summary as vs
from finsight.ratios import compute_ratios
from finsight.scoring import compute_score
from finsight.views import json_safe, overview_view, score_view
from finsight.xbrl import extract_all

FULL = load("companyfacts_full_example.json")
COMPANY = {"ticker": "EXMP", "name": "Example Corp", "cik": "0000000009", "sic": "7372"}
SIGNALS = {"mdna_net_tone": 0.08, "risk_net_tone": -0.5, "risk_added": 3,
           "tone_model": "ProsusAI/finbert"}
CREATED = datetime(2026, 12, 2, 13, 5, 0)


def _v3_stored() -> dict:
    """Kayıttan okunmuş gibi v3 skoru (JSON gidiş-dönüşü + computed_at)."""
    facts = extract_all(FULL, years=4)
    ratios = compute_ratios(facts, periods=3)
    score = compute_score(ratios, facts, None)
    score["text_view"] = tv.build_text_view(SIGNALS, None)
    score["reliability"] = rel.assess(score, ratios, facts, None, None, "7372", samples=50)
    stored = json.loads(json.dumps(json_safe(score)))
    stored["computed_at"] = CREATED  # repository.load_latest_score satırın zamanını ekler
    return stored


def _legacy_stored() -> dict:
    """v2.2 yöntemiyle kaydedilmiş skor (7 bileşen, metin sinyalli; v1.9 güvenilirlik)."""
    facts = extract_all(FULL, years=4)
    ratios = compute_ratios(facts, periods=3)
    score = legacy.compute_score(ratios, facts, SIGNALS)
    score["reliability"] = {**rel.unavailable("eski"), "status": "ok", "level": "high",
                            "caveats": [], "computed_with": {
                                "weights_version": "v1-2026-11",
                                "method_version": "v2.2-2026-12-ttm"}}
    stored = json.loads(json.dumps(json_safe(score)))
    stored["computed_at"] = CREATED
    return stored


# --------------------------------------------------------------------------- v3 görünümü


def test_score_view_v3_carries_computed_at_validation_and_text_view():
    stored = _v3_stored()
    body = score_view(stored, COMPANY)
    json.dumps(body)
    assert body["computed_at"] == "2026-12-02T13:05:00Z"  # ISO UTC
    assert body["method_version"] == "v3-2026-12-ttm" and len(body["components"]) == 5
    assert body["total_weight"] == 85
    assert body["validation"]["applies"] is True and body["validation"]["reason"] is None
    assert body["validation"]["basis_note"] is None  # yıllık dayanak
    assert body["text_view"] == stored["text_view"]
    assert body["text_view"]["in_score"] is False and body["text_view"]["validated"] is False
    assert [c["code"] for c in body["reliability"]["checks"]] == list(rel.CHECK_CODES)


def test_overview_score_carries_same_v112_fields():
    stored = _v3_stored()
    ov = overview_view(COMPANY, {}, stored, [], [], None)
    body = score_view(stored, COMPANY)
    for key in ("computed_at", "validation", "text_view", "reliability"):
        assert ov["score"][key] == body[key], key


def test_validation_basis_note_for_ttm_score(monkeypatch):
    """E3 sonrası (basis_tested annual+ttm) TTM skorda not yok; yalnızca yıllık test edilmiş
    olsaydı not dolu olurdu."""
    stored = {**_v3_stored(), "basis": "ttm"}
    assert score_view(stored)["validation"]["basis_note"] is None
    monkeypatch.setattr(vs, "BASIS_TESTED", "annual")
    assert score_view(stored)["validation"]["basis_note"] == vs.NOTE_VALIDATION_BASIS_TTM


def test_score_view_without_score_has_v112_fields():
    body = score_view(None, COMPANY)
    json.dumps(body)
    assert body["computed_at"] is None and body["text_view"] is None
    assert body["validation"]["applies"] is False
    assert body["validation"]["reason"] == vs.REASON_VALIDATION_NO_TOTAL
    assert body["method_version"] == "v3-2026-12-ttm" and body["weights_version"] == "v2-2026-12"


def test_v3_score_without_stored_text_view_returns_null():
    stored = _v3_stored()
    del stored["text_view"]
    assert score_view(stored)["text_view"] is None


# --------------------------------------------------------------------------- eski kayıtlar


def test_legacy_v2_record_returned_as_is():
    """Kabul 6: v2.x kaydı — 7 bileşen aynen, text_view null, validation.applies false (Türkçe
    neden), reliability.checks yok; toplam ve kapsam olduğu gibi."""
    stored = _legacy_stored()
    original = copy.deepcopy(stored)
    body = score_view(stored, COMPANY)
    assert stored == original  # görünüm kaydı değiştirmez
    assert [c["key"] for c in body["components"]] == [c["key"] for c in original["components"]]
    assert len(body["components"]) == 7
    assert body["components"] == original["components"]
    assert body["total"] == original["total"] and body["band"] == original["band"]
    assert body["method_version"] == "v2.2-2026-12-ttm"
    assert body["weights_version"] == "v1-2026-11"
    assert (body["used_weight"], body["total_weight"]) == (100, 100)
    assert body["text_view"] is None
    assert body["validation"]["applies"] is False
    assert body["validation"]["reason"] == ("Bu skor metin bileşenleri içeren eski yöntemle "
                                            "hesaplandı; tarihsel test yalnızca finansal "
                                            "bileşenleri kapsar.")
    assert "checks" not in body["reliability"]
    assert body["computed_at"] == "2026-12-02T13:05:00Z"
    ov = overview_view(COMPANY, {}, stored, [], [], None)
    assert ov["score"]["text_view"] is None and ov["score"]["validation"]["applies"] is False


def test_legacy_record_with_stray_text_view_is_not_shown():
    """Eski yöntemli kayıtta (beklenmedik) text_view olsa da gösterilmez: sözleşme null der."""
    stored = {**_legacy_stored(), "text_view": tv.build_text_view(SIGNALS, None)}
    assert score_view(stored)["text_view"] is None


def test_pre_stage4_v1_record_keeps_v1_method_version():
    """Aşama 4 öncesi kayıt (method_version yok): yöntem v1-2026-11 sayılır (güncel ağırlık
    sürümüne düşülmez); tarihsel test uygulanmaz."""
    old = {"total": 70.0, "band": "Dengeli", "as_of_period": "2025-06-30",
           "weights_version": "v1-2026-11", "components": []}
    body = score_view(old)
    assert body["method_version"] == "v1-2026-11"
    assert body["validation"]["applies"] is False and body["text_view"] is None


# --------------------------------------------------------------------------- veritabanı


def _seed(factory, *, sic="7372"):
    from integration_support import CIK, TICKER, build_submissions

    from finsight import repository as repo
    from finsight.edgar import parse_filings
    from finsight.xbrl import extract_ttm

    annual = extract_all(FULL, years=0)
    data = {"company": {"cik": CIK, "ticker": TICKER, "name": "Example Corp", "sic": sic,
                        "fiscal_year_end": "0630"},
            "filings": parse_filings(build_submissions(date(2026, 11, 23))["filings"]["recent"]),
            "facts": {m: s[-4:] for m, s in annual.items()},
            "ttm": extract_ttm(FULL, annual)}
    with factory() as s:
        return repo.save_collected(s, data).id


def test_compute_and_save_score_stores_unavailable_text_view_and_computed_at():
    """Metin analizi yoksa text_view unavailable + neden; computed_at kayıt zamanından."""
    pytest.importorskip("sqlalchemy")
    from integration_support import memory_session_factory

    from finsight import jobs
    from finsight import repository as repo

    factory = memory_session_factory()
    cid = _seed(factory)
    with factory() as s:
        score = jobs.compute_and_save_score(s, cid)
        stored = repo.load_latest_score(s, cid)
    assert score["method_version"] == stored["method_version"] == "v3-2026-12-ttm"
    assert stored["text_view"] == tv.unavailable(tv.REASON_TEXT_VIEW_NO_ANALYSIS)
    assert isinstance(stored["computed_at"], datetime)
    body = score_view(stored, {"sic": "7372"})
    assert body["computed_at"].endswith("Z") and body["text_view"]["status"] == "unavailable"
    assert body["validation"]["applies"] is True


def test_compute_and_save_score_survives_text_view_error(monkeypatch):
    pytest.importorskip("sqlalchemy")
    from integration_support import memory_session_factory

    from finsight import jobs
    from finsight import repository as repo

    def boom(*a, **k):
        raise RuntimeError("deneme hatası")

    monkeypatch.setattr(jobs.text_view, "build_text_view", boom)
    factory = memory_session_factory()
    cid = _seed(factory)
    with factory() as s:
        score = jobs.compute_and_save_score(s, cid)
        stored = repo.load_latest_score(s, cid)
    assert stored["total"] == score["total"] is not None
    view = stored["text_view"]
    assert view["status"] == "unavailable"
    assert view["reason"].startswith(tv.REASON_TEXT_VIEW_ERROR_PREFIX + ": ")
    assert stored["reliability"]["status"] == "ok"


def test_list_companies_last_periodic_filing_date():
    """Sözleşme v1.12: en son 10-K / 10-Q (10-K/A, 10-Q/A ve 8-K hariç); last_filing_date
    aynen (8-K ve değişiklik başvuruları dahil en son başvuru)."""
    pytest.importorskip("sqlalchemy")
    from integration_support import memory_session_factory

    from finsight import repository as repo
    from finsight.views import company_list_item

    factory = memory_session_factory()
    _seed(factory)
    with factory() as s:
        entry = repo.list_companies(s)[0]
    today = date(2026, 11, 23)
    # fixture: 10-K/A 150 gün önce, 8-K 200, 10-Q 190, 10-K 280
    assert entry["last_filing_date"] == today - timedelta(days=150)
    assert entry["last_periodic_filing_date"] == today - timedelta(days=190)
    item = company_list_item(entry["company"], entry["analyzed"], entry["last_filing_date"],
                             entry["score"], entry["last_periodic_filing_date"])
    assert item["last_periodic_filing_date"] == (today - timedelta(days=190)).isoformat()


def test_list_companies_without_periodic_filing_is_null():
    pytest.importorskip("sqlalchemy")
    from integration_support import CIK, TICKER, memory_session_factory

    from finsight import repository as repo

    factory = memory_session_factory()
    data = {"company": {"cik": CIK, "ticker": TICKER, "name": "Example Corp", "sic": "7372"},
            "filings": [{"accession_no": "0000000001-26-000099", "form": "8-K",
                         "filing_date": date(2026, 3, 1), "report_date": date(2026, 3, 1),
                         "primary_document": "x.htm", "items": "2.02", "is_xbrl": False,
                         "url": None, "is_amendment": False}],
            "facts": {}}
    with factory() as s:
        repo.save_collected(s, data)
        entry = repo.list_companies(s)[0]
    assert entry["last_filing_date"] == date(2026, 3, 1)
    assert entry["last_periodic_filing_date"] is None


def test_score_view_validation_uses_company_sector():
    """/score ve /overview.score: finans sektörü şirketinde tarihsel test uygulanmaz."""
    stored = _v3_stored()
    bank = {**COMPANY, "sic": "6021"}
    assert score_view(stored, bank)["validation"]["reason"] == vs.REASON_VALIDATION_FINANCIAL
    ov = overview_view(bank, {}, stored, [], [], None)
    assert ov["score"]["validation"]["applies"] is False
    assert score_view(stored, COMPANY)["validation"]["applies"] is True


def test_compute_and_save_score_survives_text_signals_error(monkeypatch):
    """Metin sinyali okuma / hesap hatası skor kaydını engellemez (text_view unavailable)."""
    pytest.importorskip("sqlalchemy")
    from integration_support import memory_session_factory

    from finsight import jobs
    from finsight import repository as repo

    def boom(*a, **k):
        raise RuntimeError("sinyal hatası")

    monkeypatch.setattr(jobs, "text_signals_for", boom)
    factory = memory_session_factory()
    cid = _seed(factory)
    with factory() as s:
        score = jobs.compute_and_save_score(s, cid)
        stored = repo.load_latest_score(s, cid)
    assert stored["total"] == score["total"] is not None
    assert stored["text_view"]["status"] == "unavailable"
    assert stored["text_view"]["reason"].startswith(tv.REASON_TEXT_VIEW_ERROR_PREFIX + ": ")
    assert stored["reliability"]["status"] == "ok"


def test_compute_and_save_score_rolls_back_savepoint_on_sql_error(monkeypatch):
    """Metin okumasında gerçek SQL hatası: yalnızca savepoint geri alınır, dış işlem kullanılabilir
    kalır ve skor kaydedilir (PostgreSQL'de "current transaction is aborted" riskine karşı)."""
    pytest.importorskip("sqlalchemy")
    from integration_support import memory_session_factory
    from sqlalchemy import text
    from sqlalchemy.exc import OperationalError

    from finsight import jobs
    from finsight import repository as repo

    def broken_load_risk(session, company_id):
        # savepoint içindeki yazma geri alınmalı; ardından gerçek bir SQL hatası
        session.execute(text("UPDATE company SET name = 'Degisti' WHERE id = :i"),
                        {"i": company_id})
        session.execute(text("SELECT * FROM no_such_table"))
        raise AssertionError("buraya ulaşılmamalı")

    monkeypatch.setattr(jobs.repo, "load_risk", broken_load_risk)
    factory = memory_session_factory()
    cid = _seed(factory)
    with factory() as s:
        score = jobs.compute_and_save_score(s, cid)
    with factory() as s:
        stored = repo.load_latest_score(s, cid)
        name = s.execute(text("SELECT name FROM company WHERE id = :i"), {"i": cid}).scalar()
    assert score["total"] is not None and stored["total"] == score["total"]
    assert stored["text_view"]["status"] == "unavailable"
    assert stored["text_view"]["reason"].startswith(tv.REASON_TEXT_VIEW_ERROR_PREFIX + ": ")
    assert stored["reliability"]["status"] == "ok"
    assert name == "Example Corp"  # savepoint geri alındı
    with pytest.raises(OperationalError):  # hata gerçekten SQL katmanından geliyor
        with factory() as s:
            s.execute(text("SELECT * FROM no_such_table"))
