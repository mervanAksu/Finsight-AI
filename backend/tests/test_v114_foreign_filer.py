"""Sözleşme v1.14 — yabancı özel ihraççı: açık "kapsam dışı" sonucu (FR-01, FR-02, FR-15).

Kabul ölçütleri 1–5 (docs/api-contract.md "v1.14"): yalnızca 20-F/40-F/6-K veren şirkette
``UnsupportedFilerError`` companyfacts isteğinden önce yükselir, veritabanına şirket yazılmaz, iş
``error`` + ``error_code="foreign_filer"`` + ``error_info`` ile biter; 10-K/10-Q içeren karışık
pencerede ve hiç form olmayan pencerede eski davranış sürer; diğer hatalarda ve eski işlerde iki
alan ``null``; eski şemaya sütunlar eklenir; CLI açıklama yazar, çıkış kodu ≠ 0, sonraki ticker
işlenir. Ağa çıkılmaz: SEC yanıtları sahte (FakeFetcher). Sentetik yabancı şirket "Example
Overseas Holdings Ltd" (EXOV, CIK 2) gerçek bir şirket değildir.
"""

from __future__ import annotations

import copy
import json
import sqlite3
from datetime import date, timedelta

import pytest
from conftest import UA, FakeClock, FakeFetcher, load

from finsight.edgar import (ERROR_CODE_FOREIGN_FILER, UnsupportedFilerError, build_ticker_map,
                            check_supported_filer, foreign_filer_info, foreign_filer_message,
                            parse_filings)
from finsight.pipeline import collect
from finsight.rate_limiter import RateLimiter
from finsight.sec_client import SecClient

FOREIGN_CIK = "0000000002"
FOREIGN_TICKER = "EXOV"
FOREIGN_NAME = "EXAMPLE OVERSEAS HOLDINGS LTD"
TODAY = date(2026, 12, 7)
TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
SUBS_URL = f"https://data.sec.gov/submissions/CIK{FOREIGN_CIK}.json"
FACTS_URL = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{FOREIGN_CIK}.json"
OLDER_FILE = f"CIK{FOREIGN_CIK}-submissions-001.json"
OLDER_URL = f"https://data.sec.gov/submissions/{OLDER_FILE}"

TSM_LIKE_MESSAGE = (
    f"{FOREIGN_NAME}, SEC'e yabancı özel ihraççı olarak rapor veriyor (yıllık rapor 20-F, ara "
    "dönem ve olay bildirimleri 6-K). FinSight yalnızca 10-K, 10-Q ve 8-K veren şirketleri "
    "analiz edebiliyor.")


def ago(days: int, today: date = TODAY) -> str:
    return (today - timedelta(days=days)).isoformat()


def arrays(rows: list[tuple[str, int]], today: date = TODAY) -> dict:
    """[(form, kaç gün önce)] → SEC'in sütunlu filings dizileri."""
    n = len(rows)
    return {
        "accessionNumber": [f"0000000002-26-{i:06d}" for i in range(1, n + 1)],
        "filingDate": [ago(d, today) for _f, d in rows],
        "reportDate": [ago(d + 30, today) for _f, d in rows],
        "form": [f for f, _d in rows],
        "primaryDocument": [f"exov-{i}.htm" for i in range(1, n + 1)],
        "items": ["" for _ in rows],
        "isXBRL": [0 for _ in rows],
    }


def submissions(rows: list[tuple[str, int]], *, files: list | None = None,
                today: date = TODAY) -> dict:
    return {"cik": FOREIGN_CIK, "name": FOREIGN_NAME, "tickers": [FOREIGN_TICKER],
            "exchanges": ["NYSE"], "sic": "3674", "fiscalYearEnd": "1231",
            "filings": {"recent": arrays(rows, today), "files": files or []}}


def tickers_json() -> dict:
    data = copy.deepcopy(load("company_tickers_example.json"))
    data["2"] = {"cik_str": 2, "ticker": FOREIGN_TICKER, "title": "Example Overseas Holdings"}
    return data


def make_client(routes: dict) -> tuple[SecClient, FakeFetcher]:
    fetcher = FakeFetcher(routes)
    clock = FakeClock()
    client = SecClient(UA, fetcher=fetcher,
                       limiter=RateLimiter(8, clock=clock, sleep=clock.sleep),
                       sleep=lambda _s: None)
    return client, fetcher


def foreign_routes(subs: dict, *, extra: dict | None = None) -> dict:
    routes = {
        TICKERS_URL: (200, json.dumps(tickers_json()).encode()),
        SUBS_URL: (200, json.dumps(subs).encode()),
        FACTS_URL: (200, json.dumps(load("companyfacts_example.json")).encode()),
    }
    routes.update(extra or {})
    return routes


def urls(fetcher: FakeFetcher) -> list[str]:
    return [u for u, _h in fetcher.calls]


# --------------------------------------------------------------------------- saf tespit


def scanned(rows: list[tuple[str, int]]) -> list[dict]:
    forms = frozenset({"10-K", "10-Q", "8-K", "20-F", "40-F", "6-K"})
    return parse_filings(arrays(rows), forms=forms, since=date(2023, 1, 1))


def test_fr01_foreign_info_20f_and_6k():
    info = foreign_filer_info(scanned([("6-K", 10), ("20-F", 200), ("6-K/A", 300)]),
                              "2", FOREIGN_NAME)
    assert info == {"cik": FOREIGN_CIK, "name": FOREIGN_NAME, "annual_form": "20-F",
                    "forms": ["20-F", "6-K"]}
    assert foreign_filer_message(info) == TSM_LIKE_MESSAGE


def test_fr01_foreign_info_only_6k_annual_none():
    info = foreign_filer_info(scanned([("6-K", 10), ("6-K", 50)]), FOREIGN_CIK, FOREIGN_NAME)
    assert info["annual_form"] is None and info["forms"] == ["6-K"]
    msg = foreign_filer_message(info)
    assert "(ara dönem ve olay bildirimleri 6-K)" in msg and "yıllık rapor" not in msg


def test_fr01_foreign_info_40f_and_amendment_base_names():
    info = foreign_filer_info(scanned([("40-F/A", 20), ("6-K", 30)]), FOREIGN_CIK, None)
    assert info["annual_form"] == "40-F" and info["forms"] == ["40-F", "6-K"]
    assert info["name"] is None
    msg = foreign_filer_message(info)
    assert msg.startswith("Bu şirket, SEC'e yabancı özel ihraççı")
    assert "(yıllık rapor 40-F, ara dönem ve olay bildirimleri 6-K)" in msg


def test_fr01_foreign_info_annual_is_latest_and_forms_fixed_order():
    """20-F'den 40-F'ye geçmiş şirket: annual_form en son verilen; forms sabit sırada."""
    info = foreign_filer_info(scanned([("6-K", 5), ("40-F", 100), ("20-F", 400)]),
                              FOREIGN_CIK, FOREIGN_NAME)
    assert info["annual_form"] == "40-F"
    assert info["forms"] == ["20-F", "40-F", "6-K"]
    # Yalnızca yıllık form, 6-K yok: parantezde yalnızca yıllık rapor anılır.
    only_annual = foreign_filer_info(scanned([("20-F", 100)]), FOREIGN_CIK, FOREIGN_NAME)
    assert "(yıllık rapor 20-F)." in foreign_filer_message(only_annual)


def test_fr01_us_forms_or_no_forms_are_not_foreign():
    assert foreign_filer_info(scanned([("10-K", 100), ("20-F", 400), ("6-K", 5)]),
                              FOREIGN_CIK, FOREIGN_NAME) is None
    assert foreign_filer_info(scanned([("10-Q/A", 100), ("6-K", 5)]),
                              FOREIGN_CIK, FOREIGN_NAME) is None
    assert foreign_filer_info([], FOREIGN_CIK, FOREIGN_NAME) is None
    assert foreign_filer_info(scanned([("8-K", 10)]), FOREIGN_CIK, FOREIGN_NAME) is None
    check_supported_filer([], FOREIGN_CIK, FOREIGN_NAME)  # yükseltmez


def test_fr01_unsupported_filer_error_is_value_error_with_info():
    with pytest.raises(UnsupportedFilerError) as caught:
        check_supported_filer(scanned([("20-F", 100), ("6-K", 5)]), FOREIGN_CIK, FOREIGN_NAME)
    exc = caught.value
    assert isinstance(exc, ValueError)
    assert exc.code == ERROR_CODE_FOREIGN_FILER == "foreign_filer"
    assert exc.info["annual_form"] == "20-F" and str(exc) == TSM_LIKE_MESSAGE


# --------------------------------------------------------------------------- collect


def test_fr02_collect_raises_before_companyfacts():
    """Kabul 1: yalnızca 20-F + 6-K → hata; companyfacts çağrılmaz (fazladan istek yok)."""
    client, fetcher = make_client(foreign_routes(submissions([("6-K", 10), ("20-F", 200)])))
    tmap = build_ticker_map(tickers_json())
    with pytest.raises(UnsupportedFilerError) as caught:
        collect(client, FOREIGN_TICKER, tmap, years=3, today=TODAY)
    assert caught.value.info == {"cik": FOREIGN_CIK, "name": FOREIGN_NAME,
                                 "annual_form": "20-F", "forms": ["20-F", "6-K"]}
    assert urls(fetcher) == [SUBS_URL]
    assert FACTS_URL not in urls(fetcher)


def test_fr02_collect_scans_older_file_in_same_window_without_extra_requests():
    """Yabancı formlar eski dosyada (aynı since penceresi) da aranır; pencere dışı sayılmaz.
    Eski dosya zaten indirilen dosya kümesindedir; istek sayısı değişmez."""
    window_start = date(TODAY.year - 3, 1, 1)
    files = [{"name": OLDER_FILE, "filingCount": 2, "filingFrom": "2022-01-01",
              "filingTo": (window_start + timedelta(days=200)).isoformat()}]
    older = arrays([("20-F", (TODAY - window_start).days - 100),   # pencerede
                    ("10-K", (TODAY - window_start).days + 100)])  # pencere dışı
    subs = submissions([("6-K", 10)], files=files)
    client, fetcher = make_client(foreign_routes(subs, extra={
        OLDER_URL: (200, json.dumps(older).encode())}))
    with pytest.raises(UnsupportedFilerError) as caught:
        collect(client, FOREIGN_TICKER, build_ticker_map(tickers_json()), years=3, today=TODAY)
    assert caught.value.info["annual_form"] == "20-F"
    assert urls(fetcher) == [SUBS_URL, OLDER_URL]


def test_fr02_collect_mixed_10k_and_20f_keeps_old_behavior():
    """Kabul 2: 10-K + 20-F karışık pencere → hata yok; kaydedilecek liste yalnızca ABD formları."""
    subs = submissions([("10-Q", 20), ("6-K", 30), ("10-K", 100), ("20-F", 500)])
    client, fetcher = make_client(foreign_routes(subs))
    data = collect(client, FOREIGN_TICKER, build_ticker_map(tickers_json()), years=3,
                   today=TODAY)
    assert [f["form"] for f in data["filings"]] == ["10-Q", "10-K"]
    assert FACTS_URL in urls(fetcher)


def test_fr02_collect_no_us_or_foreign_forms_keeps_old_behavior():
    """Kabul 3 (saf katman): ne ABD ne yabancı form (yalnızca S-1) → hata yok, boş liste."""
    client, _ = make_client(foreign_routes(submissions([("S-1", 20)])))
    data = collect(client, FOREIGN_TICKER, build_ticker_map(tickers_json()), years=3,
                   today=TODAY)
    assert data["filings"] == []


# --------------------------------------------------------------------------- iş + veritabanı


@pytest.fixture
def db():
    pytest.importorskip("sqlalchemy")
    from integration_support import memory_session_factory, use_light_models

    from finsight import jobs

    use_light_models()
    yield memory_session_factory()
    jobs.reset_models()


def run_job(factory, routes: dict, ticker: str = FOREIGN_TICKER, analyze: bool = True):
    from finsight import jobs
    from finsight import repository as repo

    fetchers: list[FakeFetcher] = []

    def client_factory() -> SecClient:
        client, fetcher = make_client(routes)
        fetchers.append(fetcher)
        return client

    with factory() as s:
        job = repo.create_job(s, ticker, analyze)
    jobs.run_ingest_job(job["id"], ticker, analyze, session_factory=factory,
                        client_factory=client_factory, today=TODAY)
    with factory() as s:
        return repo.get_job(s, job["id"]), fetchers[0]


def company_count(factory) -> int:
    from sqlalchemy import func, select

    from finsight.models import Company, Filing

    with factory() as s:
        return (s.scalar(select(func.count()).select_from(Company))
                + s.scalar(select(func.count()).select_from(Filing)))


@pytest.mark.parametrize("rows,annual,forms", [
    ([("6-K", 10), ("20-F", 200), ("6-K", 300)], "20-F", ["20-F", "6-K"]),
    ([("6-K", 10), ("6-K", 100)], None, ["6-K"]),
    ([("40-F", 60), ("6-K", 10)], "40-F", ["40-F", "6-K"]),
])
def test_fr15_job_foreign_filer_error_code_and_no_company_row(db, rows, annual, forms):
    """Kabul 1: iş error + foreign_filer; error_info doğru; companyfacts yok; DB'de şirket yok;
    stage sec_fetch kalır; job_view iki alanı taşır."""
    from finsight import views

    job, fetcher = run_job(db, foreign_routes(submissions(rows)))
    assert job["status"] == "error" and job["stage"] == "sec_fetch"
    assert job["error_code"] == "foreign_filer"
    assert job["error_info"] == {"cik": FOREIGN_CIK, "name": FOREIGN_NAME,
                                 "annual_form": annual, "forms": forms}
    assert job["error"].startswith(f"{FOREIGN_NAME}, SEC'e yabancı özel ihraççı")
    assert job["finished_at"] is not None and job["warnings"] == []
    assert FACTS_URL not in urls(fetcher)
    assert job["request_count"] == 2  # company_tickers + submissions
    assert company_count(db) == 0
    view = views.job_view(job)
    assert view["error_code"] == "foreign_filer" and view["error_info"] == job["error_info"]
    assert view["status"] == "error" and view["stage"] == "sec_fetch"


def test_fr15_job_tsm_like_error_text_matches_contract(db):
    job, _ = run_job(db, foreign_routes(submissions([("6-K", 10), ("20-F", 200)])))
    assert job["error"] == TSM_LIKE_MESSAGE


def test_fr15_job_mixed_window_is_not_foreign(db):
    """Kabul 2 (iş katmanı): 10-K + 20-F karışık → foreign_filer değil, şirket kaydedilir."""
    subs = submissions([("6-K", 30), ("10-K", 100), ("20-F", 500)])
    job, fetcher = run_job(db, foreign_routes(subs), analyze=False)
    assert job["status"] == "done", job
    assert job["error_code"] is None and job["error_info"] is None
    assert FACTS_URL in urls(fetcher)
    assert company_count(db) > 0


def test_fr15_job_no_forms_keeps_done_with_warning(db):
    """Kabul 3: ne ABD ne yabancı form → v1.2 davranışı (done + uyarı)."""
    job, _ = run_job(db, foreign_routes(submissions([("S-1", 20)])))
    assert job["status"] == "done", job
    assert job["error_code"] is None and job["error_info"] is None
    assert any("10-K / 10-Q başvurusu bulunamadı" in w for w in job["warnings"]), job["warnings"]


def test_fr15_other_errors_have_null_error_code(db):
    """Kabul 4: diğer hatalarda (ör. submissions 404) error_code / error_info null."""
    from finsight import views

    routes = foreign_routes(submissions([("20-F", 100)]))
    routes[SUBS_URL] = (404, b"")
    job, _ = run_job(db, routes)
    assert job["status"] == "error" and job["error"]
    assert job["error_code"] is None and job["error_info"] is None
    view = views.job_view(job)
    assert "error_code" in view and view["error_code"] is None
    assert "error_info" in view and view["error_info"] is None


def test_fr15_done_and_old_jobs_have_null_fields(db):
    """Kabul 4: alanları hiç yazılmamış (eski) iş ve bozuk JSON → null."""
    from finsight import repository as repo
    from finsight import views
    from finsight.models import IngestionJob, utcnow

    with db() as s:
        row = IngestionJob(ticker="EXMP", status="done", step="Tamamlandı", progress=1.0,
                           request_count=0, analyze=True, created_at=utcnow(),
                           updated_at=utcnow())
        broken = IngestionJob(ticker="EXMQ", status="error", progress=0.0, request_count=0,
                              analyze=True, error_info="{bozuk", created_at=utcnow(),
                              updated_at=utcnow())
        s.add_all([row, broken])
        s.commit()
        old, bad = repo.get_job(s, row.id), repo.get_job(s, broken.id)
    assert old["error_code"] is None and old["error_info"] is None
    assert views.job_view(old)["error_code"] is None
    assert views.job_view(old)["error_info"] is None
    assert bad["error_info"] is None


OLD_JOB_SCHEMA_V113 = """
CREATE TABLE ingestion_job (id INTEGER NOT NULL, ticker VARCHAR(16) NOT NULL,
  status VARCHAR(16) NOT NULL, stage VARCHAR(32), stages_reached VARCHAR(255),
  step VARCHAR(255), progress FLOAT NOT NULL, error TEXT,
  request_count INTEGER NOT NULL, analyze BOOLEAN NOT NULL, warnings TEXT,
  created_at DATETIME NOT NULL, started_at DATETIME, finished_at DATETIME,
  updated_at DATETIME, PRIMARY KEY (id));
INSERT INTO ingestion_job (id, ticker, status, stage, step, progress, error, request_count,
  analyze, created_at, updated_at)
  VALUES (1, 'EXMP', 'error', 'sec_fetch', 'SEC verisi çekiliyor', 0.02, 'eski hata', 1, 1,
  '2026-11-01 10:00:00', '2026-11-01 10:05:00');
"""


def test_fr15_init_db_adds_error_columns_to_existing_sqlite(tmp_path):
    """Veritabanı: v1.13 şemalı SQLite'a error_code / error_info init_db ile eklenir; eski iş
    null; yeni işe dict yazılıp dict okunur."""
    pytest.importorskip("sqlalchemy")
    from finsight import repository as repo
    from finsight import views
    from finsight.db import init_db, make_engine, make_session_factory

    path = tmp_path / "v113.db"
    with sqlite3.connect(path) as conn:
        conn.executescript(OLD_JOB_SCHEMA_V113)
    engine = make_engine(f"sqlite:///{path}")
    added = init_db(engine)
    assert {"ingestion_job.error_code", "ingestion_job.error_info"} <= set(added)
    assert init_db(engine) == []
    factory = make_session_factory(engine)
    with factory() as s:
        old = repo.get_job(s, 1)
        assert old["error"] == "eski hata"
        assert old["error_code"] is None and old["error_info"] is None
        assert views.job_view(old)["error_code"] is None
        new = repo.create_job(s, "EXOV")
        info = {"cik": FOREIGN_CIK, "name": FOREIGN_NAME, "annual_form": None, "forms": ["6-K"]}
        updated = repo.update_job(s, new["id"], status="error", error="x",
                                  error_code="foreign_filer", error_info=info)
        assert updated["error_code"] == "foreign_filer" and updated["error_info"] == info
    engine.dispose()


# --------------------------------------------------------------------------- CLI


def test_fr15_cli_foreign_filer_explained_skipped_and_next_ticker_processed(
        monkeypatch, tmp_path, capsys):
    """Kabul 5: CLI açıklama yazar, şirketi atlar, çıkış kodu ≠ 0; sonraki ticker işlenir."""
    pytest.importorskip("sqlalchemy")
    from integration_support import build_routes
    from sqlalchemy import select

    from finsight import ingest, jobs
    from finsight.db import make_engine, make_session_factory
    from finsight.models import Company

    routes = build_routes()  # EXMP (Example Corp) rotaları
    routes.update(foreign_routes(submissions([("6-K", 10), ("20-F", 200)], today=date.today())))
    fetcher = FakeFetcher(routes)
    clock = FakeClock()
    monkeypatch.setattr(jobs, "_limiter", None)
    monkeypatch.setenv("SEC_USER_AGENT", UA)
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'cli.db'}")
    monkeypatch.setenv("SEC_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(ingest, "SecClient", lambda ua, **_kw: SecClient(
        ua, fetcher=fetcher, limiter=RateLimiter(8, clock=clock, sleep=clock.sleep),
        sleep=lambda _s: None))

    assert ingest.main([FOREIGN_TICKER, "EXMP"]) == 1
    captured = capsys.readouterr()
    assert f"{FOREIGN_TICKER}: atlandı — {FOREIGN_NAME}, SEC'e yabancı özel ihraççı" \
        in captured.err
    assert "Example Corp" in captured.out  # sonraki ticker işlendi
    assert FACTS_URL not in urls(fetcher)
    engine = make_engine(f"sqlite:///{tmp_path / 'cli.db'}")
    with make_session_factory(engine)() as s:
        assert [c.cik for c in s.scalars(select(Company))] == ["0000000001"]
    engine.dispose()


# --------------------------------------------------------------------------- API


def test_fr15_api_job_endpoint_returns_foreign_filer_fields(db):
    """GET /api/jobs/{id}: error_code ve error_info yanıtta; şirket sayfası oluşmaz (404)."""
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from test_api import LOCAL_BASE

    from finsight import api

    routes = foreign_routes(submissions([("6-K", 10), ("20-F", 200)], today=date.today()))

    def client_factory() -> SecClient:
        return make_client(routes)[0]

    app = api.create_app(session_factory=db, client_factory=client_factory,
                         serve_frontend=False)
    with TestClient(app, base_url=LOCAL_BASE) as http:
        res = http.post(f"/api/companies/{FOREIGN_TICKER}/ingest", json={"analyze": True})
        assert res.status_code == 202, res.text
        job = http.get(f"/api/jobs/{res.json()['job_id']}").json()
        assert job["status"] == "error" and job["stage"] == "sec_fetch", job
        assert job["error_code"] == "foreign_filer"
        assert job["error_info"] == {"cik": FOREIGN_CIK, "name": FOREIGN_NAME,
                                     "annual_form": "20-F", "forms": ["20-F", "6-K"]}
        assert job["error"] == TSM_LIKE_MESSAGE
        assert http.get(f"/api/companies/{FOREIGN_TICKER}").status_code == 404


# --------------------------------------------------------------------------- v1.14 öncesi boş kayıt

EMPTY_QUARTERLY = {"quarters": [], "metrics": {}, "reason": "çeyreklik veri yok"}


def seed_old_company(factory, *, with_data: str | None = None) -> int:
    """v1.14 öncesi sürümün bıraktığı şirket satırı. with_data: None (boş), "filing", "fact",
    "quarterly" — o türden tek bir bağlı veriyle."""
    from finsight import repository as repo
    from finsight.models import Company, FinancialFact, Filing

    with factory() as s:
        quarterly = EMPTY_QUARTERLY
        if with_data == "quarterly":
            quarterly = {"quarters": ["2026-06-30"], "metrics": {"revenue": [1.0]}}
        company = Company(cik=FOREIGN_CIK, ticker=FOREIGN_TICKER, name=FOREIGN_NAME,
                          tickers=repo.dumps([FOREIGN_TICKER]), ttm_reasons="{}",
                          quarterly=repo.dumps(quarterly))
        s.add(company)
        s.flush()
        if with_data == "filing":
            s.add(Filing(company_id=company.id, accession_no="0000000002-20-000001",
                         form="10-K", filing_date=date(2020, 3, 1)))
        elif with_data == "fact":
            s.add(FinancialFact(company_id=company.id, metric="revenue", tag="Revenues",
                                unit="USD", value=1.0, period_end=date(2020, 12, 31),
                                form="10-K", accession_no="0000000002-21-000001",
                                filed=date(2021, 3, 1)))
        s.commit()
        return company.id


def companies(factory) -> list[str]:
    from sqlalchemy import select

    from finsight.models import Company

    with factory() as s:
        return list(s.scalars(select(Company.cik)))


def test_fr15_foreign_filer_deletes_old_empty_company_row(db):
    """v1.14 inceleme: eski sürümün bıraktığı boş şirket satırı silinir; iş foreign_filer."""
    seed_old_company(db)
    job, _ = run_job(db, foreign_routes(submissions([("6-K", 10), ("20-F", 200)])))
    assert job["status"] == "error" and job["error_code"] == "foreign_filer"
    assert companies(db) == []


@pytest.mark.parametrize("with_data", ["filing", "fact", "quarterly"])
def test_fr15_foreign_filer_keeps_company_row_with_data(db, with_data):
    """Veri taşıyan (başvuru, finansal kalem veya çeyreklik veri) kayda dokunulmaz."""
    seed_old_company(db, with_data=with_data)
    job, _ = run_job(db, foreign_routes(submissions([("6-K", 10), ("20-F", 200)])))
    assert job["error_code"] == "foreign_filer"
    assert companies(db) == [FOREIGN_CIK]


def test_fr15_foreign_filer_delete_failure_still_finishes_job(db, monkeypatch):
    """Silme başarısız olsa da iş foreign_filer ile kapanır (yalnızca log)."""
    from finsight import repository as repo

    def boom(_session, _cik):
        raise RuntimeError("veritabanı kilitli")

    monkeypatch.setattr(repo, "delete_company_if_empty", boom)
    seed_old_company(db)
    job, _ = run_job(db, foreign_routes(submissions([("6-K", 10), ("20-F", 200)])))
    assert job["status"] == "error" and job["error_code"] == "foreign_filer"
    assert job["error_info"]["annual_form"] == "20-F"
    assert companies(db) == [FOREIGN_CIK]


def test_fr15_api_overview_404_after_old_empty_row_removed(db):
    """Boş eski satır silinince şirket sayfası (overview) 404 → arayüz NotIngested gösterir."""
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from test_api import LOCAL_BASE

    from finsight import api

    seed_old_company(db)
    routes = foreign_routes(submissions([("6-K", 10), ("20-F", 200)], today=date.today()))
    app = api.create_app(session_factory=db, client_factory=lambda: make_client(routes)[0],
                         serve_frontend=False)
    with TestClient(app, base_url=LOCAL_BASE) as http:
        assert http.get(f"/api/companies/{FOREIGN_TICKER}/overview").status_code == 200
        res = http.post(f"/api/companies/{FOREIGN_TICKER}/ingest", json={"analyze": True})
        assert res.status_code == 202, res.text
        job = http.get(f"/api/jobs/{res.json()['job_id']}").json()
        assert job["error_code"] == "foreign_filer", job
        assert http.get(f"/api/companies/{FOREIGN_TICKER}/overview").status_code == 404
