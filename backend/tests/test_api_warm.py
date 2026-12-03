"""FINSIGHT_WARM_EMBEDDER (NFR-05; Hugging Face Space imajı): gömme modelini açılışta yükleme.

Bellek içi SQLite; gerçek model yüklenmez (sahte gömücü). Ağa çıkılmaz.
"""

import threading

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("sqlalchemy")

from fastapi.testclient import TestClient  # noqa: E402
from integration_support import memory_session_factory  # noqa: E402

from finsight import api, jobs  # noqa: E402


class _FakeEmbedder:
    def __init__(self, done: threading.Event, fail: bool = False):
        self.done, self.fail, self.calls = done, fail, []

    def embed(self, texts):
        self.calls.append(list(texts))
        self.done.set()
        if self.fail:
            raise RuntimeError("model yüklenemedi")
        return []


def _app():
    return api.create_app(session_factory=memory_session_factory(), serve_frontend=False,
                          auto_refresh_minutes=0)


def test_warm_embedder_loads_model_on_startup(monkeypatch):
    done = threading.Event()
    fake = _FakeEmbedder(done)
    monkeypatch.setattr(jobs, "get_embedder_cached", lambda: fake)
    monkeypatch.setenv("FINSIGHT_WARM_EMBEDDER", "1")
    with TestClient(_app(), base_url="http://127.0.0.1:8000") as client:
        assert done.wait(5), "gömücü açılışta yüklenmedi"
        assert client.get("/api/health").status_code == 200
    assert fake.calls == [["warm-up"]]


def test_warm_embedder_off_by_default(monkeypatch):
    called = []
    monkeypatch.setattr(jobs, "get_embedder_cached", lambda: called.append(1))
    monkeypatch.delenv("FINSIGHT_WARM_EMBEDDER", raising=False)
    with TestClient(_app(), base_url="http://127.0.0.1:8000") as client:
        assert client.get("/api/health").status_code == 200
    assert called == []


def test_warm_embedder_failure_does_not_stop_server(monkeypatch):
    done = threading.Event()
    monkeypatch.setattr(jobs, "get_embedder_cached", lambda: _FakeEmbedder(done, fail=True))
    monkeypatch.setenv("FINSIGHT_WARM_EMBEDDER", "1")
    with TestClient(_app(), base_url="http://127.0.0.1:8000") as client:
        assert done.wait(5)
        assert client.get("/api/health").status_code == 200
