"""Sözleşme v1.13 API testleri: /ask `searched` + kapsamlı "bulunamadı", /jobs `stage`
(FR-10, FR-15, NFR-07). FastAPI + SQLAlchemy gerekir; yoksa atlanır. Ağa çıkılmaz."""

import os

import pytest

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")

from fastapi.testclient import TestClient  # noqa: E402
from integration_support import (TICKER, FakeSec, memory_session_factory,  # noqa: E402
                                 use_light_models)
from test_api import LOCAL_BASE, seed_example  # noqa: E402

from finsight import api, jobs  # noqa: E402
from finsight import repository as repo  # noqa: E402
from finsight.rag import (EMBEDDING_MISMATCH_WARNING, NO_TEXT_ANSWER,  # noqa: E402
                          NOT_FOUND_ANSWER)
from finsight.text_extract import SECTION_TITLES  # noqa: E402

OLD_SENTENCE = "Bu bilgi işlenen raporlarda bulunamadı."


@pytest.fixture(autouse=True)
def light_models(monkeypatch, tmp_path):
    monkeypatch.setenv("FINSIGHT_DOCUMENTS_DIR", str(tmp_path / "docs"))
    use_light_models()
    yield
    jobs.reset_models()


@pytest.fixture
def factory():
    return memory_session_factory()


@pytest.fixture
def client(factory):
    app = api.create_app(session_factory=factory, client_factory=FakeSec(),
                         serve_frontend=False)
    with TestClient(app, base_url=LOCAL_BASE) as c:
        yield c


@pytest.fixture
def ingested(client):
    res = client.post(f"/api/companies/{TICKER}/ingest", json={"analyze": True})
    assert res.status_code == 202, res.text
    job = client.get(f"/api/jobs/{res.json()['job_id']}").json()
    assert job["status"] == "done", job
    return job


def test_fr15_job_endpoint_reports_stage(client, ingested, factory):
    """FR-15: GET /jobs/{id} `stage` taşır; bitmiş işte "done", kuyruktaki işte "queued"."""
    assert ingested["stage"] == "done" and ingested["step"] == "Tamamlandı"
    assert ingested["analyze"] is True and ingested["skipped_stages"] == []
    assert "stages_reached" not in ingested  # iç alan
    with factory() as s:
        queued = repo.create_job(s, "QQQX")
    assert client.get(f"/api/jobs/{queued['id']}").json()["stage"] == "queued"


def test_fr10_ask_returns_searched_scope(client, ingested, factory):
    """FR-10 / NFR-07: /ask yanıtında `searched`; belgeler yeniden eskiye, report_date
    veritabanından; bölümler 1A, 7, 2 sırasıyla."""
    body = client.post(f"/api/companies/{TICKER}/ask",
                       json={"question": "What are the supply chain risks for semiconductors?"})
    assert body.status_code == 200, body.text
    body = body.json()
    assert body["found"] is True
    searched = body["searched"]
    assert set(searched) == {"sections", "documents", "chunks", "top_k"}
    assert searched["top_k"] == 5 and searched["chunks"] > 0
    assert [s["code"] for s in searched["sections"]] == ["1A", "7", "2"]
    assert all(s["title"] == SECTION_TITLES[s["code"]] for s in searched["sections"])
    with factory() as s:
        company = repo.load_company(s, TICKER)
        analyzed = [f for f in repo.load_filings(s, company["id"]) if f["analyzed"]]
    expected = sorted(({"form": f["form"], "filing_date": f["filing_date"].isoformat(),
                        "report_date": f["report_date"].isoformat() if f["report_date"]
                        else None, "accession_no": f["accession_no"]} for f in analyzed),
                      key=lambda d: d["filing_date"], reverse=True)
    assert searched["documents"] == expected
    dates = [d["filing_date"] for d in searched["documents"]]
    assert dates == sorted(dates, reverse=True)


def test_fr10_ask_not_found_uses_new_sentence_with_scope(client, ingested):
    """Kabul 1: found=false cevabı yeni cümle; kapsam yine dolu."""
    body = client.post(f"/api/companies/{TICKER}/ask",
                       json={"question": "zebra giraffe xylophone"}).json()
    assert body["mode"] == "not_found" and body["found"] is False
    assert body["answer"] == NOT_FOUND_ANSWER and OLD_SENTENCE not in body["answer"]
    assert body["searched"]["chunks"] > 0 and body["searched"]["documents"]


def test_fr10_ask_without_chunks_has_empty_searched(client, factory):
    """`chunks` boşken (analiz yok) de `searched` var ve boş; cevap Ö1 "metin yok" cümlesi."""
    seed_example(factory)
    body = client.post("/api/companies/EXMP/ask", json={"question": "suppliers"}).json()
    assert body["mode"] == "not_found" and body["found"] is False
    assert body["answer"] == NO_TEXT_ANSWER and "warning" not in body
    assert body["searched"] == {"sections": [], "documents": [], "chunks": 0, "top_k": 5}


def test_fr10_ask_other_embedding_model_no_text_with_warning(client, ingested):
    """Ö1 + K4: parçalar başka gömme modeliyle (api'de load_chunks_for_rag boş döner) →
    "metin yok" cümlesi, yeniden analiz uyarısı ve boş kapsam."""
    from finsight.embeddings import HashingEmbedder

    class OtherEmbedder(HashingEmbedder):
        name = "other-embedder"

    jobs.override_models(embedder=OtherEmbedder())
    body = client.post(f"/api/companies/{TICKER}/ask", json={"question": "supplier"}).json()
    assert body["mode"] == "not_found" and body["answer"] == NO_TEXT_ANSWER
    assert body["warning"] == EMBEDDING_MISMATCH_WARNING
    assert body["searched"]["chunks"] == 0
