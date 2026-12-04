"""Sözleşme v1.13 — iş aşaması `stage` (FR-15). SQLAlchemy gerekir; ağa çıkılmaz (sahte SEC).

Kabul 4: `stage` her `update` çağrısında doğru değeri alır; hata durumunda son aşama korunur;
sütundan önce oluşturulmuş işte `null`. Yeni sütun mevcut SQLite'a `init_db` ile eklenir.
"""

import functools
import sqlite3

import pytest

pytest.importorskip("sqlalchemy")

from integration_support import (ACC_K_NEW, ACC_K_OLD, ACC_Q, TICKER,  # noqa: E402
                                 FakeSec, build_routes, memory_session_factory,
                                 use_light_models)

from finsight import jobs, views  # noqa: E402
from finsight import repository as repo  # noqa: E402
from finsight.db import init_db, make_engine, make_session_factory  # noqa: E402
from finsight.models import IngestionJob, utcnow  # noqa: E402

# Adım metni → beklenen aşama (sözleşme v1.13 eşlemesi; ön ek eşleşmesi).
STEP_STAGES = (
    ("SEC verisi çekiliyor", "sec_fetch"),
    ("Finansal veriler kaydediliyor", "financials"),
    ("Modeller yükleniyor", "documents"),
    ("Modeller hazır", "documents"),
    ("Belge indiriliyor", "documents"),
    ("Önceden analiz edilmiş, atlandı", "text_analysis"),
    ("Bölümler ve duygu analizi", "text_analysis"),
    ("Gömme", "text_analysis"),
    ("Risk karşılaştırması", "risk"),
    ("Skor hesaplanıyor", "score"),
    ("Tamamlandı", "done"),
)


def expected_stage(step: str) -> str:
    for prefix, stage in STEP_STAGES:
        if step.startswith(prefix):
            return stage
    raise AssertionError(f"eşlenmemiş adım: {step!r}")


@pytest.fixture(autouse=True)
def light_models(monkeypatch, tmp_path):
    monkeypatch.setenv("FINSIGHT_DOCUMENTS_DIR", str(tmp_path / "docs"))
    monkeypatch.delenv("FINSIGHT_ANALYZE_10Q", raising=False)
    monkeypatch.setattr(jobs, "_limiter", None)
    use_light_models()
    yield
    jobs.reset_models()


@pytest.fixture
def factory():
    return memory_session_factory()


@pytest.fixture
def recorded(monkeypatch):
    """repo.update_job çağrılarının alanlarını kaydeder."""
    calls: list[dict] = []
    original = repo.update_job

    def recording(session, job_id, **fields):
        calls.append(dict(fields))
        return original(session, job_id, **fields)

    monkeypatch.setattr(repo, "update_job", recording)
    return calls


def run(factory, sec, analyze=True, ticker=TICKER) -> dict:
    with factory() as s:
        job = repo.create_job(s, ticker, analyze)
        assert job["stage"] == "queued"  # kuyruktaki iş
    jobs.run_ingest_job(job["id"], ticker, analyze, session_factory=factory, client_factory=sec)
    with factory() as s:
        return repo.get_job(s, job["id"])


def _dedup(stages: list[str]) -> list[str]:
    out: list[str] = []
    for st in stages:
        if not out or out[-1] != st:
            out.append(st)
    return out


def test_fr15_stage_transitions_analyze_true(factory, recorded):
    """Kabul 4 (FR-15): analyze=True başarılı işte her update aşama taşır ve adımla eşleşir."""
    job = run(factory, FakeSec())
    assert job["status"] == "done" and job["stage"] == "done"
    assert all("stage" in c for c in recorded), recorded  # her update çağrısında stage var
    for c in recorded:
        assert c["stage"] == expected_stage(c["step"]), c
        assert c["stage"] in jobs.JOB_STAGES
    stages = [c["stage"] for c in recorded]
    assert stages[:3] == ["sec_fetch", "financials", "documents"]
    assert stages[-3:] == ["risk", "score", "done"]
    assert "text_analysis" in stages
    # İlk görülme sırası akış sırasıdır (documents ↔ text_analysis başvuru başına gidip gelir).
    first_seen = list(dict.fromkeys(stages))
    assert first_seen == ["sec_fetch", "financials", "documents", "text_analysis", "risk",
                          "score", "done"]
    assert _dedup(stages)[-4:] == ["text_analysis", "risk", "score", "done"]
    with factory() as s:
        assert views.job_view(repo.get_job(s, job["id"]))["stage"] == "done"


def test_fr15_stage_skipped_filings_count_as_text_analysis(factory, recorded):
    """2. inceleme Y1: yeni başvurusu olmayan güncellemede atlanan (önceden analiz edilmiş)
    başvurular "text_analysis" aşamasında raporlanır. Bitmiş işte hiçbir aşama "atlandı"
    görünmez (skipped_stages == [])."""
    run(factory, FakeSec())
    recorded.clear()
    job = run(factory, FakeSec())
    assert job["status"] == "done"
    skipped = [c for c in recorded if (c.get("step") or "").startswith("Önceden analiz")]
    assert skipped and all(c["stage"] == "text_analysis" for c in skipped)
    assert "documents" in [c["stage"] for c in recorded]  # modeller yükleniyor
    assert views.job_view(job)["skipped_stages"] == []


def test_fr15_stage_analyze_false_new_company(factory, recorded):
    """analyze=False, analiz edilmemiş şirket: sec_fetch → financials → done."""
    job = run(factory, FakeSec(), analyze=False)
    assert job["status"] == "done" and job["stage"] == "done"
    assert [c["stage"] for c in recorded] == ["sec_fetch", "financials", "done"]


def test_fr15_stage_analyze_false_analyzed_company(factory, recorded):
    """analyze=False, önceden analiz edilmiş şirket: sec_fetch → financials → score → done
    (documents, text_analysis, risk atlanır)."""
    run(factory, FakeSec())
    recorded.clear()
    job = run(factory, FakeSec(), analyze=False)
    assert job["status"] == "done"
    assert [c["stage"] for c in recorded] == ["sec_fetch", "financials", "score", "done"]


def test_fr15_stage_kept_on_error_during_score(factory, recorded, monkeypatch):
    """Kabul 4: skor sırasında hata → status=error, stage "score"da kalır (error update'inde
    stage verilmez)."""
    def boom(*_a, **_k):
        raise RuntimeError("skor patladı")

    monkeypatch.setattr(jobs, "compute_and_save_score", boom)
    job = run(factory, FakeSec())
    assert job["status"] == "error" and job["stage"] == "score"
    assert "stage" not in recorded[-1] and recorded[-1]["status"] == "error"
    assert recorded[-2]["stage"] == "score"
    with factory() as s:
        assert views.job_view(repo.get_job(s, job["id"]))["stage"] == "score"


def test_fr15_stage_kept_on_error_during_sec_fetch(factory):
    """Bilinmeyen ticker: hata SEC verisi aşamasında; stage sec_fetch kalır."""
    job = run(factory, FakeSec(), ticker="ZZZZ")
    assert job["status"] == "error" and job["stage"] == "sec_fetch"


def test_fr15_stage_kept_on_error_during_financials(factory, monkeypatch):
    """Finansal veriler kaydedilirken hata: stage financials kalır."""
    def boom(*_a, **_k):
        raise RuntimeError("yazılamadı")

    monkeypatch.setattr(repo, "save_collected", boom)
    job = run(factory, FakeSec())
    assert job["status"] == "error" and job["stage"] == "financials"


def test_fr15_progress_callback_without_stage_still_works(factory, tmp_path):
    """Eski iki argümanlı geri çağrı (ingest CLI) bozulmaz; stage kabul eden geri çağrı
    aşamayı alır."""
    sec = FakeSec()
    run(factory, sec, analyze=False)
    plain: list[tuple[str, float]] = []
    staged: list[tuple[str, str]] = []
    with factory() as s:
        company_id = repo.load_company(s, TICKER)["id"]
        jobs.run_analysis_for_company(s, sec(), company_id, documents_dir=str(tmp_path / "a"),
                                      progress=lambda step, frac: plain.append((step, frac)))
        jobs.run_analysis_for_company(
            s, sec(), company_id, documents_dir=str(tmp_path / "b"), force=True,
            progress=lambda step, frac, stage=None: staged.append((step, stage)))
    assert plain and plain[0][0] == "Modeller yükleniyor"
    assert staged and all(stage == expected_stage(step) for step, stage in staged)
    assert {st for _, st in staged} == {"documents", "text_analysis", "risk", "score"}


def test_accepts_stage_detection():
    assert jobs._accepts_stage(lambda step, frac, stage=None: None)
    assert jobs._accepts_stage(lambda step, frac, **kw: None)
    assert not jobs._accepts_stage(lambda step, frac: None)
    assert isinstance(jobs._accepts_stage(print), bool)  # yerleşik: hata vermez


def test_accepts_stage_with_functools_partial():
    """functools.partial ile sarılmış geri çağrıların imzası doğru okunur."""
    def staged(prefix, step, frac, stage=None):
        return None

    def plain(prefix, step, frac):
        return None

    def kw(prefix, step, frac, **extra):
        return None

    assert jobs._accepts_stage(functools.partial(staged, "x"))
    assert jobs._accepts_stage(functools.partial(kw, "x"))
    assert not jobs._accepts_stage(functools.partial(plain, "x"))
    # stage partial ile sabitlenmişse de anahtar olarak kabul edilir (üzerine yazılabilir).
    assert jobs._accepts_stage(functools.partial(staged, "x", stage="risk"))


# --------------------------------------------------------------------------- skipped_stages


def _view(factory, job_id) -> dict:
    with factory() as s:
        return views.job_view(repo.get_job(s, job_id))


def test_fr15_skipped_stages_empty_for_full_successful_job(factory):
    """Ö3/Ö4: tam başarılı analyze=True iş → skipped_stages [], analyze True."""
    job = run(factory, FakeSec())
    view = _view(factory, job["id"])
    assert view["status"] == "done" and view["analyze"] is True
    assert view["skipped_stages"] == []
    assert "stages_reached" not in view  # iç alan yanıta girmez
    assert job["stages_reached"] == ["queued", "sec_fetch", "financials", "documents",
                                     "text_analysis", "risk", "score", "done"]


def test_fr15_skipped_stages_analyze_false_new_company(factory):
    """analyze=False + analiz edilmemiş şirket → documents, text_analysis, risk, score atlandı."""
    job = run(factory, FakeSec(), analyze=False)
    view = _view(factory, job["id"])
    assert view["analyze"] is False
    assert view["skipped_stages"] == ["documents", "text_analysis", "risk", "score"]


def test_fr15_skipped_stages_analyze_false_analyzed_company(factory):
    """analyze=False + önceden analiz edilmiş şirket → skor güncellenir; yalnız üç aşama atlandı."""
    run(factory, FakeSec())
    job = run(factory, FakeSec(), analyze=False)
    view = _view(factory, job["id"])
    assert view["analyze"] is False
    assert view["skipped_stages"] == ["documents", "text_analysis", "risk"]


def test_fr15_skipped_stages_k2_no_filing_analyzed(factory, recorded):
    """K2: hiç başvuru analiz edilemedi (tüm belgeler 404) → risk ve score girilmez;
    belge indirilemediği için text_analysis de girilmez."""
    sec = FakeSec(build_routes(missing_docs=(ACC_K_NEW, ACC_K_OLD, ACC_Q)))
    job = run(factory, sec)
    assert job["status"] == "done"
    stages = [c["stage"] for c in recorded if "stage" in c]
    assert "risk" not in stages and "score" not in stages
    assert _view(factory, job["id"])["skipped_stages"] == ["text_analysis", "risk", "score"]


def test_fr15_skipped_stages_empty_unless_done(factory, monkeypatch):
    """Hata veya sürüyor durumunda skipped_stages []."""
    def boom(*_a, **_k):
        raise RuntimeError("skor patladı")

    monkeypatch.setattr(jobs, "compute_and_save_score", boom)
    job = run(factory, FakeSec())
    assert job["status"] == "error"
    assert _view(factory, job["id"])["skipped_stages"] == []
    with factory() as s:
        queued = repo.create_job(s, "QQQX", analyze=False)
        running = repo.update_job(s, queued["id"], status="running", stage="sec_fetch")
    assert views.job_view(queued)["skipped_stages"] == []
    assert views.job_view(running)["skipped_stages"] == []
    assert views.job_view(running)["analyze"] is False


def test_fr15_old_job_without_stage_is_none(factory):
    """Kabul 4: sütundan önce oluşturulmuş (stage NULL) işte job_view stage None."""
    with factory() as s:
        row = IngestionJob(ticker="EXMP", status="done", step="Tamamlandı", progress=1.0,
                           request_count=0, analyze=True, created_at=utcnow(),
                           updated_at=utcnow())
        s.add(row)
        s.commit()
        job = repo.get_job(s, row.id)
    assert job["stage"] is None and job["stages_reached"] is None
    view = views.job_view(job)
    assert "stage" in view and view["stage"] is None
    assert view["step"] == "Tamamlandı"
    # Eski iş: skipped_stages [] (bitmiş olsa da), analyze kayıttaki değer.
    assert view["skipped_stages"] == [] and view["analyze"] is True


OLD_JOB_SCHEMA = """
CREATE TABLE ingestion_job (id INTEGER NOT NULL, ticker VARCHAR(16) NOT NULL,
  status VARCHAR(16) NOT NULL, step VARCHAR(255), progress FLOAT NOT NULL, error TEXT,
  request_count INTEGER NOT NULL, analyze BOOLEAN NOT NULL, warnings TEXT,
  created_at DATETIME NOT NULL, started_at DATETIME, finished_at DATETIME,
  updated_at DATETIME, PRIMARY KEY (id));
INSERT INTO ingestion_job (id, ticker, status, step, progress, request_count, analyze,
  created_at, updated_at)
  VALUES (1, 'EXMP', 'done', 'Tamamlandı', 1.0, 4, 1, '2026-11-01 10:00:00',
  '2026-11-01 10:05:00');
"""


def test_fr15_init_db_adds_stage_column_to_existing_sqlite(tmp_path):
    """Veritabanı: mevcut SQLite'taki ingestion_job'a `stage` init_db ile eklenir (NULL
    olabilir); eski satır None, yeni iş "queued" ile başlar ve aşama yazılabilir."""
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as conn:
        conn.executescript(OLD_JOB_SCHEMA)
    engine = make_engine(f"sqlite:///{path}")
    added = init_db(engine)
    assert {"ingestion_job.stage", "ingestion_job.stages_reached"} <= set(added)
    assert init_db(engine) == []  # ikinci çalıştırma bir şey eklemez
    factory = make_session_factory(engine)
    with factory() as s:
        old = repo.get_job(s, 1)
        assert old["stage"] is None and old["stages_reached"] is None
        old_view = views.job_view(old)
        assert old_view["stage"] is None and old_view["skipped_stages"] == []
        assert old_view["analyze"] is True
        new = repo.create_job(s, "EXMQ")
        assert new["stage"] == "queued" and new["stages_reached"] == ["queued"]
        updated = repo.update_job(s, new["id"], status="running", stage="sec_fetch")
        assert updated["stage"] == "sec_fetch"
        assert updated["stages_reached"] == ["queued", "sec_fetch"]
        # Aynı aşamaya yeniden girmek tekrar eklemez.
        again = repo.update_job(s, new["id"], stage="sec_fetch", step="x")
        assert again["stages_reached"] == ["queued", "sec_fetch"]
    engine.dispose()


def test_fr15_legacy_job_without_stages_reached_has_no_skipped_stages(factory):
    """2. inceleme Y2: sütundan önce oluşturulmuş (stages_reached NULL) iş çalışıp bitse de
    baştaki aşamalar bilinmediği için birikim yapılmaz; skipped_stages [] kalır."""
    with factory() as s:
        job = repo.create_job(s, TICKER, True)
        row = s.get(IngestionJob, job["id"])
        row.stages_reached = None
        row.stage = None
        s.commit()
        repo.update_job(s, job["id"], status="running", stage="score", step="Skor hesaplanıyor")
        repo.update_job(s, job["id"], status="done", stage="done", step="Tamamlandı")
        done = repo.get_job(s, job["id"])
    assert done["stages_reached"] is None
    assert views.job_view(done)["skipped_stages"] == []
