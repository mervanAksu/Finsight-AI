"""view_cache testleri (NFR-04): duygu bölümleri önbelleği doğru veriyi verir ve veri değişince
yenilenir. SQLAlchemy gerekir (yoksa atlanır); ağa çıkılmaz (sahte SEC, hafif modeller).
"""

import pytest

pytest.importorskip("sqlalchemy")

from integration_support import (TICKER, FakeSec, memory_session_factory,  # noqa: E402
                                 use_light_models)
from sqlalchemy import select  # noqa: E402

from finsight import jobs, views  # noqa: E402
from finsight import repository as repo  # noqa: E402
from finsight.models import FilingSection, SentimentResult  # noqa: E402
from finsight.view_cache import SentimentSectionsCache  # noqa: E402


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def _build_analyzed(docs_dir) -> tuple:
    factory = memory_session_factory()
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("FINSIGHT_DOCUMENTS_DIR", str(docs_dir))
        mp.delenv("FINSIGHT_ANALYZE_10Q", raising=False)
        mp.setattr(jobs, "_limiter", None)
        use_light_models()
        try:
            with factory() as s:
                job = repo.create_job(s, TICKER, True)
            jobs.run_ingest_job(job["id"], TICKER, True, session_factory=factory,
                                client_factory=FakeSec())
        finally:
            jobs.reset_models()
    with factory() as s:
        done = repo.get_job(s, job["id"])
        assert done["status"] == "done", done
        company_id = repo.load_company(s, TICKER)["id"]
        assert repo.load_sentiment_sections(s, company_id)  # testin anlamlı olması için
    return factory, company_id


@pytest.fixture(scope="module")
def analyzed(tmp_path_factory):
    """Analiz edilmiş tek şirketli bellek içi veritabanı: (factory, company_id). Bu fikstürü
    kullanan testler veriyi kalıcı olarak değiştirmez; değiştiren test ``own_db`` kullanır."""
    return _build_analyzed(tmp_path_factory.mktemp("docs"))


@pytest.fixture
def own_db(tmp_path):
    return _build_analyzed(tmp_path / "docs")


@pytest.fixture
def loads(monkeypatch):
    """repository.load_sentiment_sections çağrı sayacı."""
    calls = []
    original = repo.load_sentiment_sections

    def counting(session, company_id):
        calls.append(company_id)
        return original(session, company_id)

    monkeypatch.setattr(repo, "load_sentiment_sections", counting)
    return calls


def test_cache_returns_same_data_and_loads_once(analyzed, loads):
    factory, cid = analyzed
    cache = SentimentSectionsCache(clock=Clock())
    with factory() as s:
        expected = repo.load_sentiment_sections(s, cid)
        loads.clear()
        first = cache.get(s, cid)
        second = cache.get(s, cid)
    assert first == expected
    assert second is first
    assert loads == [cid]
    assert (cache.hits, cache.misses) == (1, 1)
    # Görünüm önbellekli veriyle önbelleksiz veriyle aynı sonucu üretir.
    assert views.sentiment_view(first) == views.sentiment_view(expected)


def _sentence_count(sections: list[dict]) -> int:
    return sum(len(x["sentences"]) for x in sections)


def test_new_sentiment_row_invalidates(own_db):
    """Yeni duygu satırı (ör. başka süreçteki analiz) damgayı değiştirir → yeniden yükleme."""
    factory, cid = own_db
    cache = SentimentSectionsCache(clock=Clock())
    with factory() as s:
        before = cache.get(s, cid)
        last = s.scalars(select(SentimentResult).order_by(SentimentResult.id.desc())).first()
        s.add(SentimentResult(section_id=last.section_id, sentence_index=last.sentence_index + 1,
                              sentence="Ek cümle.", label="positive", score=0.9,
                              model_name=last.model_name))
        s.commit()
        after = cache.get(s, cid)
        assert after is not before
        assert after == repo.load_sentiment_sections(s, cid)
        assert _sentence_count(after) == _sentence_count(before) + 1


def test_deleted_analysis_invalidates(own_db):
    """Yeniden analizin ilk adımı (delete_filing_analysis) önbelleği hemen geçersiz kılar:
    silinen başvurunun bölümleri artık dönmez."""
    factory, cid = own_db
    cache = SentimentSectionsCache(clock=Clock())
    with factory() as s:
        before = cache.get(s, cid)
        filing_id = s.scalars(select(FilingSection.filing_id)
                              .order_by(FilingSection.id.desc())).first()
        removed = s.scalars(select(FilingSection).where(FilingSection.filing_id == filing_id)
                            ).all()
        repo.delete_filing_analysis(s, filing_id)
        s.commit()
        after = cache.get(s, cid)
        assert len(after) == len(before) - len(removed)
        assert after == repo.load_sentiment_sections(s, cid)


def test_analysis_timestamp_invalidates(analyzed, loads):
    factory, cid = analyzed
    cache = SentimentSectionsCache(clock=Clock())
    with factory() as s:
        cache.get(s, cid)
        repo.touch_analysis(s, cid)
        cache.get(s, cid)
    assert loads == [cid, cid]


def test_ttl_expires_even_if_version_unchanged(analyzed, loads):
    """SQLite silinen en büyük kimliği yeniden verebilir (bkz. delete_filing_analysis); aynı
    sayı ve kimlikle yeniden yazılan veri damgayı değiştirmeyebilir. Süre sınırı bunu sınırlar."""
    factory, cid = analyzed
    clock = Clock()
    cache = SentimentSectionsCache(ttl_seconds=300, clock=clock)
    with factory() as s:
        cache.get(s, cid)
        clock.now += 299
        cache.get(s, cid)
        assert loads == [cid]
        clock.now += 2
        cache.get(s, cid)
    assert loads == [cid, cid]


def test_lru_keeps_at_most_max_companies(analyzed, loads):
    factory, cid = analyzed
    cache = SentimentSectionsCache(max_companies=1, clock=Clock())
    with factory() as s:
        cache.get(s, cid)
        cache.get(s, 999_999)  # kayıtsız şirket: boş liste, cid'yi dışarı iter
        cache.get(s, cid)
    assert loads == [cid, 999_999, cid]
    assert len(cache._entries) == 1


def test_unknown_company_is_cached_as_empty(analyzed):
    factory, _ = analyzed
    cache = SentimentSectionsCache(clock=Clock())
    with factory() as s:
        assert cache.get(s, 999_999) == []


def test_api_overview_and_sentiment_use_cache_and_see_changes(own_db):
    """NFR-04 uçtan uca: /overview ve /sentiment aynı önbelleği kullanır; ikinci istek veritabanından
    bölüm yüklemez; veri değişince yanıt önbelleksiz hesaplanan yanıtla aynıdır."""
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from finsight import api

    factory, cid = own_db
    app = api.create_app(session_factory=factory, serve_frontend=False)
    cache = app.state.sentiment_cache
    with TestClient(app, base_url="http://127.0.0.1:8000") as c:
        first = c.get(f"/api/companies/{TICKER}/sentiment").json()
        overview = c.get(f"/api/companies/{TICKER}/overview")
        assert overview.status_code == 200
        second = c.get(f"/api/companies/{TICKER}/sentiment").json()
        assert second == first
        assert (cache.misses, cache.hits) == (1, 2)

        with factory() as s:
            filing_id = s.scalars(select(FilingSection.filing_id)
                                  .order_by(FilingSection.id.desc())).first()
            repo.delete_filing_analysis(s, filing_id)
            s.commit()
            expected = views.sentiment_view(repo.load_sentiment_sections(s, cid),
                                            default_model=jobs.model_status()["sentiment"])
        changed = c.get(f"/api/companies/{TICKER}/sentiment").json()
        assert changed != first
        assert changed == views.json_safe(expected)
