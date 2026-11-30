"""POST /ingest ``force`` alanı (sözleşme v1.8, FR-15): zorla yeniden analiz.

Bellek içi SQLite + sahte SEC (integration_support); modeller sözlük + hashing, LLM kapalı.
Ağa çıkılmaz. Kapsanan: force=false artımlı, force=true yeniden analiz (yineleme yok, skor
yeniden, view_cache tazelenir), analyze=false + force=true yalnızca veri çeker, çalışan iş
varken force onun kimliğini döndürür, SEC-02 kapasite (429) ve CSRF kuralları aynen geçerli.
"""

import pytest

fastapi = pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")

from fastapi.testclient import TestClient  # noqa: E402
from integration_support import (ACC_K_NEW, ACC_K_OLD, ACC_Q, TICKER, FakeSec,  # noqa: E402
                                 doc_url, memory_session_factory, use_light_models)
from sqlalchemy import func, select  # noqa: E402

from finsight import api, jobs  # noqa: E402
from finsight import repository as repo  # noqa: E402
from finsight.models import (ChunkEmbedding, CompanyScore, FilingSection,  # noqa: E402
                             RiskComparison, SentimentResult, TextChunk)

LOCAL_BASE = "http://127.0.0.1:8000"
ANALYSIS_MODELS = (FilingSection, SentimentResult, TextChunk, ChunkEmbedding, RiskComparison)


@pytest.fixture(autouse=True)
def light_models(monkeypatch, tmp_path):
    monkeypatch.setenv("FINSIGHT_DOCUMENTS_DIR", str(tmp_path / "docs"))
    monkeypatch.delenv("FINSIGHT_ANALYZE_10Q", raising=False)
    use_light_models()
    yield
    jobs.reset_models()


@pytest.fixture
def factory():
    return memory_session_factory()


@pytest.fixture
def sec():
    return FakeSec()


@pytest.fixture
def client(factory, sec):
    app = api.create_app(session_factory=factory, client_factory=sec, serve_frontend=False)
    with TestClient(app, base_url=LOCAL_BASE) as c:
        yield c


def counts(factory) -> dict:
    with factory() as s:
        return {m: s.scalar(select(func.count()).select_from(m))
                for m in (*ANALYSIS_MODELS, CompanyScore)}


def post_ingest(client, body=None) -> dict:
    kwargs = {} if body is None else {"json": body}
    res = client.post(f"/api/companies/{TICKER}/ingest", **kwargs)
    assert res.status_code == 202, res.text
    data = res.json()
    assert set(data) == {"job_id", "status"}  # v1.8: yanıt şekli değişmez
    job = client.get(f"/api/jobs/{data['job_id']}").json()
    assert job["status"] == "done", job
    return job


def test_force_false_is_incremental(client, factory, sec):
    post_ingest(client, {"analyze": True})
    n_docs = len(sec.document_calls())
    before = counts(factory)
    post_ingest(client, {"analyze": True, "force": False})
    assert len(sec.document_calls()) == n_docs  # analiz edilmiş başvurular atlandı
    after = counts(factory)
    assert after[CompanyScore] == before[CompanyScore] + 1
    assert {m: after[m] for m in ANALYSIS_MODELS} == {m: before[m] for m in ANALYSIS_MODELS}


def test_force_true_reanalyzes_without_duplicates(client, factory, sec):
    post_ingest(client, {"analyze": True})
    n_docs = len(sec.document_calls())
    before = counts(factory)
    score_before = client.get(f"/api/companies/{TICKER}/score").json()

    job = post_ingest(client, {"analyze": True, "force": True})
    assert job["warnings"] == []
    assert sorted(sec.document_calls()[n_docs:]) == sorted(
        [doc_url(ACC_K_NEW), doc_url(ACC_K_OLD), doc_url(ACC_Q)])
    after = counts(factory)
    assert {m: after[m] for m in ANALYSIS_MODELS} == {m: before[m] for m in ANALYSIS_MODELS}
    assert after[RiskComparison] == 1
    assert after[CompanyScore] == before[CompanyScore] + 1  # skor yeniden hesaplandı
    score_after = client.get(f"/api/companies/{TICKER}/score").json()
    assert score_after["total"] == score_before["total"]  # aynı girdi → aynı skor


def test_force_refreshes_view_cache(client, factory):
    """Bayat analiz (ör. eski bölüm ayıklayıcı) önbelleğe alınmışken force=True sonrası
    /sentiment ve /overview yeni analizi gösterir (sentiment_version damgası değişir)."""
    post_ingest(client, {"analyze": True})
    good = client.get(f"/api/companies/{TICKER}/sentiment").json()
    with factory() as s:
        # Damgayı (kimlik / sayı / analyzed_at) değiştirmeden içeriği boz: önbellek bunu görmez.
        for r in s.scalars(select(SentimentResult)):
            r.sentence = "stale sentence"
            r.label = "negative"
        s.commit()
    client.app.state.sentiment_cache.clear()
    stale = client.get(f"/api/companies/{TICKER}/sentiment").json()
    assert stale != good  # bayat veri önbellekte
    assert client.get(f"/api/companies/{TICKER}/sentiment").json() == stale  # önbellekten

    post_ingest(client, {"analyze": True, "force": True})
    fresh = client.get(f"/api/companies/{TICKER}/sentiment").json()
    assert fresh == good
    overview = client.get(f"/api/companies/{TICKER}/overview").json()
    assert overview["analyzed"] is True
    assert overview["sentiment_summary"] is not None
    with factory() as s:
        assert "stale sentence" not in set(s.scalars(select(SentimentResult.sentence)))


def test_analyze_false_ignores_force(client, factory, sec):
    job = post_ingest(client, {"analyze": False, "force": True})
    assert job["request_count"] == 3  # tickers + submissions + companyfacts; belge yok
    assert sec.document_calls() == []
    after = counts(factory)
    assert after[FilingSection] == 0 and after[CompanyScore] == 0


def test_force_passed_to_job_only_with_analyze(client, monkeypatch):
    seen: list[tuple[bool, bool]] = []

    def fake_job(job_id, ticker, analyze=True, *, force=False, **kwargs):
        seen.append((analyze, force))
        with kwargs["session_factory"]() as s:
            repo.update_job(s, job_id, status="done", step="Tamamlandı", progress=1.0)

    monkeypatch.setattr(jobs, "run_ingest_job", fake_job)
    for body in (None, {}, {"analyze": True}, {"analyze": True, "force": True},
                 {"analyze": False, "force": True}, {"force": True}):
        kwargs = {} if body is None else {"json": body}
        assert client.post(f"/api/companies/{TICKER}/ingest", **kwargs).status_code == 202
    assert seen == [(True, False), (True, False), (True, False), (True, True),
                    (False, False), (True, True)]


def test_force_invalid_type_is_422(client):
    res = client.post(f"/api/companies/{TICKER}/ingest", json={"force": "evet"})
    assert res.status_code == 422


def test_force_returns_running_job_id(client, factory, sec):
    """Çalışan iş varken force isteği yeni iş açmaz, onun kimliğini döndürür."""
    with factory() as s:
        job = repo.create_job(s, TICKER)
        repo.update_job(s, job["id"], status="running", step="Gömme")
    res = client.post(f"/api/companies/{TICKER}/ingest", json={"analyze": True, "force": True})
    assert res.status_code == 202
    assert res.json() == {"job_id": job["id"], "status": "running"}
    assert sec.urls() == []


def test_force_capacity_full_is_429(client):
    """SEC-02: kapasite doluyken force isteği de 429 alır."""
    runner = client.app.state.job_runner
    taken = 0
    while runner.try_reserve():
        taken += 1
    try:
        res = client.post(f"/api/companies/{TICKER}/ingest",
                          json={"analyze": True, "force": True})
        assert res.status_code == 429 and res.headers.get("retry-after")
    finally:
        for _ in range(taken):
            runner.release()


def test_force_cross_site_request_is_403(client, sec):
    """CSRF kuralı force isteğinde de geçerli: başka siteden gelen POST reddedilir."""
    res = client.post(f"/api/companies/{TICKER}/ingest", json={"analyze": True, "force": True},
                      headers={"Origin": "https://evil.example"})
    assert res.status_code == 403
    assert sec.urls() == []
