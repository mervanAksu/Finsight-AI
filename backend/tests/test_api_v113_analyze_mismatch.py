"""Sözleşme v1.13: `/jobs/{id}.analyze` işin GERÇEK analyze değeridir (FR-15).

"Aynı şirket için çalışan iş varsa onun kimliği döner" kuralı yüzünden istekteki `analyze`
değeri dönen işin değerinden farklı olabilir; arayüz (IngestPanel) atlanan aşamaları panel
prop'una değil sunucunun `analyze` değerine göre gösterir. Bu dosya:
- çalışan / kuyruktaki iş varken ters `analyze` ile POST → yeni iş açılmaz, mevcut kimlik döner,
  GET /jobs/{id} mevcut işin değerini (istekteki değeri değil) döndürür;
- aynı CIK'li diğer ticker (K3 alias; veritabanından ve SEC ticker haritasından) için aynısı;
- iş bitmişse ters istek yeni iş açar ve yeni işin analyze'ı istekteki değerdir.

İş çalıştırıcısı gerçekten koşturulmaz (submit sahte; iş kuyrukta kalır). FastAPI + SQLAlchemy
gerekir; yoksa atlanır. Ağa çıkılmaz.
"""

import os
from concurrent.futures import Future

import pytest

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")

from fastapi.testclient import TestClient  # noqa: E402
from integration_support import (TICKER, FakeSec, memory_session_factory,  # noqa: E402
                                 use_light_models)
from sqlalchemy import func, select  # noqa: E402
from test_api import LOCAL_BASE, seed_example  # noqa: E402

from finsight import api, jobs  # noqa: E402
from finsight import repository as repo  # noqa: E402
from finsight.models import IngestionJob  # noqa: E402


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
def submitted():
    """Sahte çalıştırıcıya gönderilen işler: (job_id, ticker, analyze)."""
    return []


@pytest.fixture
def client(factory, submitted, monkeypatch):
    app = api.create_app(session_factory=factory, client_factory=FakeSec(),
                         serve_frontend=False)
    with TestClient(app, base_url=LOCAL_BASE) as c:
        runner = c.app.state.job_runner

        def fake_submit(fn, job_id, ticker, analyze, *args, track_job_id=None, **kwargs):
            # İş koşturulmaz: kuyrukta kalır. Ayrılan kapasite hemen geri verilir.
            submitted.append((job_id, ticker, analyze))
            runner.release()
            done: Future = Future()
            done.set_result(None)
            return done

        monkeypatch.setattr(runner, "submit", fake_submit)
        yield c


def job_count(factory) -> int:
    with factory() as s:
        return s.scalar(select(func.count(IngestionJob.id)))


def start_job(factory, ticker: str, analyze: bool, *, running: bool) -> dict:
    """Kuyrukta (running=False) veya çalışan (running=True) iş yazar."""
    with factory() as s:
        job = repo.create_job(s, ticker, analyze=analyze)
        if running:
            assert repo.claim_job(s, job["id"])
            repo.update_job(s, job["id"], stage="financials", step="Finansallar")
        return repo.get_job(s, job["id"])


@pytest.mark.parametrize("running", [False, True], ids=["queued", "running"])
@pytest.mark.parametrize("existing,requested", [(True, False), (False, True)],
                         ids=["true_running_false_request", "false_running_true_request"])
def test_fr15_ingest_returns_existing_job_with_its_real_analyze(client, factory, submitted,
                                                                running, existing, requested):
    """FR-15 / v1.13: ters analyze isteği yeni iş açmaz; /jobs mevcut işin analyze'ını verir."""
    job = start_job(factory, TICKER, existing, running=running)
    before = job_count(factory)

    res = client.post(f"/api/companies/{TICKER}/ingest", json={"analyze": requested})
    assert res.status_code == 202, res.text
    body = res.json()
    assert body["job_id"] == job["id"]
    assert body["status"] == ("running" if running else "queued")
    assert job_count(factory) == before  # yeni iş yok
    assert submitted == []  # çalıştırıcıya hiçbir şey gönderilmedi

    got = client.get(f"/api/jobs/{job['id']}").json()
    assert got["analyze"] is existing  # istekteki değer DEĞİL
    assert got["analyze"] is not requested
    assert got["stage"] == ("financials" if running else "queued")
    # skipped_stages yalnızca done iken dolu (sözleşme v1.13)
    assert got["skipped_stages"] == []


@pytest.mark.parametrize("existing", [True, False])
def test_fr15_force_request_does_not_change_running_job(client, factory, submitted, existing):
    """v1.8 + v1.13: force=true ile gelen istek de çalışan işi döndürür; analyze değişmez."""
    job = start_job(factory, TICKER, existing, running=True)
    res = client.post(f"/api/companies/{TICKER}/ingest",
                      json={"analyze": not existing, "force": True})
    assert res.status_code == 202 and res.json()["job_id"] == job["id"]
    assert client.get(f"/api/jobs/{job['id']}").json()["analyze"] is existing
    assert submitted == []


def test_fr15_ingest_without_body_returns_existing_analyze_false_job(client, factory, submitted):
    """Gövdesiz POST varsayılan analyze=true'dur; çalışan analyze=false işi yine de döner."""
    job = start_job(factory, TICKER, False, running=True)
    res = client.post(f"/api/companies/{TICKER}/ingest")
    assert res.status_code == 202 and res.json()["job_id"] == job["id"]
    assert client.get(f"/api/jobs/{job['id']}").json()["analyze"] is False
    assert submitted == []


@pytest.mark.parametrize("existing", [True, False])
def test_fr15_alias_ticker_same_cik_db_returns_existing_analyze(client, factory, submitted,
                                                                 existing):
    """K3: aynı CIK'li diğer ticker (veritabanındaki şirket) ile ters istek → mevcut iş."""
    seed_example(factory, "EXMA", "0000000001", tickers=["EXMA", "EXMB"])
    job = start_job(factory, "EXMA", existing, running=True)
    before = job_count(factory)
    res = client.post("/api/companies/EXMB/ingest", json={"analyze": not existing})
    assert res.status_code == 202 and res.json()["job_id"] == job["id"]
    assert job_count(factory) == before and submitted == []
    got = client.get(f"/api/jobs/{job['id']}").json()
    assert got["analyze"] is existing and got["ticker"] == "EXMA"


@pytest.mark.parametrize("existing", [True, False])
def test_fr15_alias_ticker_same_cik_ticker_map_returns_existing_analyze(client, factory,
                                                                         submitted, existing):
    """K3: şirket veritabanında yokken alias SEC ticker haritasından (önbellek) gelir."""
    # Önbellekteki harita (ağa çıkılmaz); kurgusal iki ticker aynı CIK'e bağlı.
    client.app.state.ticker_maps._map = {
        "ZZQA": {"cik": "0000000099", "name": "ZZQ Ornek Corp"},
        "ZZQB": {"cik": "0000000099", "name": "ZZQ Ornek Corp"},
    }
    job = start_job(factory, "ZZQA", existing, running=False)
    before = job_count(factory)
    res = client.post("/api/companies/zzqb/ingest", json={"analyze": not existing})
    assert res.status_code == 202 and res.json()["job_id"] == job["id"]
    assert job_count(factory) == before and submitted == []
    assert client.get(f"/api/jobs/{job['id']}").json()["analyze"] is existing


@pytest.mark.parametrize("existing", [True, False])
def test_fr15_finished_job_does_not_capture_new_request(client, factory, submitted, existing):
    """Bitmiş (done / error) iş "çalışan iş" değildir: ters istek yeni iş açar ve yeni işin
    analyze'ı istekteki değerdir."""
    for final in ("done", "error"):
        old = start_job(factory, TICKER, existing, running=True)
        with factory() as s:
            repo.update_job(s, old["id"], status=final, stage="done" if final == "done"
                            else "financials")
        submitted.clear()
        res = client.post(f"/api/companies/{TICKER}/ingest", json={"analyze": not existing})
        assert res.status_code == 202, res.text
        new_id = res.json()["job_id"]
        assert new_id != old["id"], final
        assert submitted == [(new_id, TICKER, not existing)]
        assert client.get(f"/api/jobs/{new_id}").json()["analyze"] is (not existing)
        assert client.get(f"/api/jobs/{old['id']}").json()["analyze"] is existing
        # Sonraki tur için yeni işi kapat (kuyrukta kalmasın).
        with factory() as s:
            repo.update_job(s, new_id, status="error", error="test")


def test_fr15_other_company_running_job_is_not_returned(client, factory, submitted):
    """Başka şirketin (farklı CIK) çalışan işi bu şirkete döndürülmez."""
    other = start_job(factory, "ZZOT", True, running=True)
    res = client.post(f"/api/companies/{TICKER}/ingest", json={"analyze": False})
    assert res.status_code == 202
    new_id = res.json()["job_id"]
    assert new_id != other["id"]
    assert client.get(f"/api/jobs/{new_id}").json()["analyze"] is False
    assert submitted == [(new_id, TICKER, False)]
