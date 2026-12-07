"""jobs.py testleri: arka plan işi uçtan uca, atlama, hata dayanıklılığı, model önbelleği.

SQLAlchemy gerekir (yoksa atlanır). Ağa çıkılmaz; modeller sözlük + hashing, LLM kapalı.
FR-15 (arka plan işi), NFR-02 (paylaşılan hız sınırı), NFR-10 (gizli bilgi sızdırmama).
"""

import pytest
from datetime import date
from pathlib import Path

pytest.importorskip("sqlalchemy")

from integration_support import (ACC_K_NEW, ACC_K_OLD, ACC_Q, ADDED_RISK_PREFIX,  # noqa: E402
                                 TICKER, FakeSec, build_routes, doc_url,
                                 memory_session_factory, use_light_models)
from sqlalchemy import func, select  # noqa: E402

from finsight import jobs  # noqa: E402
from finsight import repository as repo  # noqa: E402
from finsight.config import ConfigError  # noqa: E402
from finsight.embeddings import HashingEmbedder  # noqa: E402
from finsight.models import (ChunkEmbedding, CompanyScore, Filing, FilingDocument,  # noqa: E402
                             FilingSection, FinancialFact, RiskComparison, SentimentResult,
                             TextChunk)
from finsight.sec_client import SecError  # noqa: E402


@pytest.fixture(autouse=True)
def light_models(monkeypatch, tmp_path):
    monkeypatch.setenv("FINSIGHT_DOCUMENTS_DIR", str(tmp_path / "docs"))
    monkeypatch.delenv("FINSIGHT_ANALYZE_10Q", raising=False)
    # ingest CLI artık jobs.shared_limiter() kullanıyor; testin geçici önbellek klasörüne
    # bağlanan süreç düzeyi sınırlayıcı diğer testlere sızmasın.
    monkeypatch.setattr(jobs, "_limiter", None)
    use_light_models()
    yield
    jobs.reset_models()


@pytest.fixture
def factory():
    return memory_session_factory()


def count(session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


def run(factory, sec, ticker=TICKER, analyze=True) -> dict:
    with factory() as s:
        job = repo.create_job(s, ticker, analyze)
    jobs.run_ingest_job(job["id"], ticker, analyze, session_factory=factory,
                        client_factory=sec)
    with factory() as s:
        return repo.get_job(s, job["id"])


def test_ingest_job_end_to_end_steps_progress_and_results(factory, monkeypatch, tmp_path):
    steps: list[tuple[str | None, float | None]] = []
    original = repo.update_job

    def recording(session, job_id, **fields):
        steps.append((fields.get("step"), fields.get("progress")))
        return original(session, job_id, **fields)

    monkeypatch.setattr(repo, "update_job", recording)
    sec = FakeSec()
    job = run(factory, sec)

    assert job["status"] == "done", job
    assert job["progress"] == 1.0 and job["error"] is None and job["warnings"] == []
    assert job["started_at"] is not None and job["finished_at"] is not None
    # tickers + submissions + companyfacts + 3 belge (10-K/A ve 8-K indirilmez)
    assert job["request_count"] == len(sec.urls()) == 6
    assert sorted(sec.document_calls()) == sorted([doc_url(ACC_K_NEW), doc_url(ACC_K_OLD),
                                                   doc_url(ACC_Q)])

    names = [s for s, _ in steps if s]
    assert names[0] == "SEC verisi çekiliyor"
    assert names[1] == "Finansal veriler kaydediliyor"
    # O2: model yükleme adımı ve bitişi işte görünür
    assert names[2] == "Modeller yükleniyor"
    assert names[3] == "Modeller hazır (lexicon-fallback, hashing-fallback)"
    for prefix in ("Belge indiriliyor (10-K ", "Bölümler ve duygu analizi (10-K ",
                   "Gömme (10-K ", "Belge indiriliyor (10-Q "):
        assert any(n.startswith(prefix) for n in names), prefix
    assert names.index("Risk karşılaştırması") < names.index("Skor hesaplanıyor")
    assert names[-1] == "Tamamlandı"
    progress = [p for _, p in steps if p is not None]
    assert progress == sorted(progress) and progress[-1] == 1.0

    with factory() as s:
        company = repo.load_company(s, TICKER)
        assert company["analysis_updated_at"] is not None
        filings = {f["accession_no"]: f for f in repo.load_filings(s, company["id"])}
        assert {a for a, f in filings.items() if f["analyzed"]} == {ACC_K_NEW, ACC_K_OLD, ACC_Q}
        codes = sorted((f.accession_no, sec_.item_code) for sec_, f in s.execute(
            select(FilingSection, Filing).join(Filing)))
        assert codes == sorted([(ACC_K_NEW, "1A"), (ACC_K_NEW, "7"), (ACC_K_OLD, "1A"),
                                (ACC_K_OLD, "7"), (ACC_Q, "1A"), (ACC_Q, "2")])
        assert count(s, SentimentResult) > 0
        assert count(s, ChunkEmbedding) == count(s, TextChunk) > 0
        risk = repo.load_risk(s, company["id"])
        assert risk["old_filing"]["accession_no"] == ACC_K_OLD
        assert risk["new_filing"]["accession_no"] == ACC_K_NEW
        assert risk["counts"]["added"] >= 1
        assert any((c["new_text"] or "").startswith(ADDED_RISK_PREFIX)
                   for c in risk["changes"] if c["change_type"] == "added")
        score = repo.load_latest_score(s, company["id"])
        assert score["total"] is not None
        # v1.9: güvenilirlik analiz sırasında hesaplanıp skorla kaydedilir
        assert score["reliability"]["status"] == "ok"
        # v1.12: ton skora girmez → fallback_tone_model üretilmez; yedek model text_view'de
        assert "fallback_tone_model" not in {c["code"] for c in score["reliability"]["caveats"]}
        assert [c["code"] for c in score["reliability"]["checks"]] == [
            "financial_sector", "low_coverage", "negative_equity_profitable",
            "nonoperating_gain", "nonoperating_loss", "high_accruals", "small_revenue_base",
            "large_asset_change", "restated_data", "near_band_edge",
            "capital_return_low_equity"]  # v1.16
        assert all(c["key"] != "text_tone" for c in score["components"])
        text_view = score["text_view"]
        assert text_view["status"] == "ok" and text_view["in_score"] is False
        assert text_view["tone"]["model"] == "lexicon-fallback"
        rc = text_view["risk_change"]
        assert rc["old_filing"]["accession_no"] == ACC_K_OLD
        assert rc["new_filing"]["accession_no"] == ACC_K_NEW
        assert rc["counts"] == risk["counts"]
        assert 0.0 < rc["section_similarity"] < 1.0  # filing_section.text'ten (SEC'e gidilmez)
        docs = s.scalars(select(FilingDocument)).all()
        assert len(docs) == 3 and all(d.sha256 and d.size_bytes for d in docs)
        assert all(d.local_path and d.local_path.startswith(str(tmp_path)) for d in docs)


def test_second_run_skips_analyzed_filings_and_creates_no_duplicates(factory):
    sec = FakeSec()
    run(factory, sec)
    with factory() as s:
        before = {m: count(s, m) for m in (Filing, FinancialFact, FilingSection, TextChunk,
                                           SentimentResult, RiskComparison)}
    n_docs = len(sec.document_calls())
    job = run(factory, sec)
    assert job["status"] == "done"
    assert len(sec.document_calls()) == n_docs  # belgeler yeniden indirilmedi
    with factory() as s:
        after = {m: count(s, m) for m in before}
        assert after == before
        assert count(s, CompanyScore) == 2  # skor geçmişi tutulur


def test_model_change_triggers_reanalysis(factory):
    sec = FakeSec()
    run(factory, sec)

    class OtherEmbedder(HashingEmbedder):
        name = "other-embedder"

    jobs.override_models(embedder=OtherEmbedder(dim=128))
    n_docs = len(sec.document_calls())
    assert run(factory, sec)["status"] == "done"
    assert len(sec.document_calls()) == n_docs + 3
    with factory() as s:
        models = set(s.scalars(select(ChunkEmbedding.model_name).distinct()))
        assert models == {"other-embedder"}  # eski vektörler silindi
        dims = set(s.scalars(select(ChunkEmbedding.dim).distinct()))
        assert dims == {128}


def test_failing_document_does_not_stop_job(factory):
    sec = FakeSec(build_routes(missing_docs=(ACC_Q,)))
    job = run(factory, sec)
    assert job["status"] == "done"
    assert len(job["warnings"]) == 1 and job["warnings"][0].startswith("10-Q ")
    assert "404" in job["warnings"][0]
    with factory() as s:
        company = repo.load_company(s, TICKER)
        analyzed = {f["form"] for f in repo.load_filings(s, company["id"]) if f["analyzed"]}
        assert analyzed == {"10-K"}
        assert repo.load_risk(s, company["id"]) is not None


def test_all_documents_missing_writes_no_score(factory):
    """K2: hiçbir başvuru analiz edilemezse (tüm belgeler 404) skor ve analysis_updated_at
    yazılmaz, risk karşılaştırması yapılmaz; iş uyarıyla tamamlanır."""
    sec = FakeSec(build_routes(missing_docs=(ACC_K_NEW, ACC_K_OLD, ACC_Q)))
    job = run(factory, sec)
    assert job["status"] == "done"
    assert len(job["warnings"]) == 4
    assert all("404" in w for w in job["warnings"][:3])
    assert job["warnings"][-1].startswith("Hiçbir başvuru analiz edilemedi")
    with factory() as s:
        company = repo.load_company(s, TICKER)
        assert company["analysis_updated_at"] is None
        assert repo.load_latest_score(s, company["id"]) is None
        assert repo.load_risk(s, company["id"]) is None
        assert count(s, FinancialFact) > 0  # finansal veriler yine kaydedildi
        summary = jobs.run_analysis_for_company(s, sec(), company["id"])
    assert summary["score"] is None and summary["risk"] is None
    assert [f["status"] for f in summary["filings"]] == ["error"] * 3


def test_previously_analyzed_company_keeps_score_when_all_documents_fail(factory):
    """K2: önceden analiz edilmiş başvurular 'atlandı' sayılır; skor yine güncellenir. Model
    değişip tüm belgeler indirilemezse yeni skor yazılmaz (eski skor kalır)."""
    run(factory, FakeSec())
    with factory() as s:
        company = repo.load_company(s, TICKER)
        n_scores = count(s, CompanyScore)
        updated = company["analysis_updated_at"]

    class OtherEmbedder(HashingEmbedder):
        name = "other-embedder"

    jobs.override_models(embedder=OtherEmbedder())
    job = run(factory, FakeSec(build_routes(missing_docs=(ACC_K_NEW, ACC_K_OLD, ACC_Q))))
    assert job["status"] == "done"
    assert job["warnings"][-1].startswith("Hiçbir başvuru analiz edilemedi")
    with factory() as s:
        assert count(s, CompanyScore) == n_scores
        assert repo.load_company(s, TICKER)["analysis_updated_at"] == updated


def test_unknown_ticker_marks_job_error(factory):
    job = run(factory, FakeSec(), ticker="ZZZZ")
    assert job["status"] == "error"
    assert "ZZZZ" in job["error"] and job["finished_at"] is not None


def test_missing_user_agent_marks_job_error(factory, monkeypatch):
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    with factory() as s:
        job = repo.create_job(s, TICKER)
    jobs.run_ingest_job(job["id"], TICKER, True, session_factory=factory,
                        client_factory=jobs.make_sec_client)
    with factory() as s:
        failed = repo.get_job(s, job["id"])
    assert failed["status"] == "error" and failed["error"].startswith("Yapılandırma hatası")


def test_analyze_false_saves_financials_without_text_analysis(factory):
    job = run(factory, FakeSec(), analyze=False)
    assert job["status"] == "done" and job["request_count"] == 3
    with factory() as s:
        company = repo.load_company(s, TICKER)
        assert count(s, FilingSection) == 0
        assert count(s, FinancialFact) > 0
        # sözleşme: analiz yoksa skor null
        assert repo.load_latest_score(s, company["id"]) is None


def test_run_analysis_for_company_summary(factory, tmp_path):
    sec = FakeSec()
    run(factory, sec, analyze=False)
    with factory() as s:
        company = repo.load_company(s, TICKER)
        summary = jobs.run_analysis_for_company(s, sec(), company["id"],
                                                documents_dir=str(tmp_path / "d"))
    assert summary["sentiment_model"] == "lexicon-fallback"
    assert summary["embedding_model"] == "hashing-fallback"
    assert summary["llm"] is None
    assert [f["status"] for f in summary["filings"]] == ["analyzed"] * 3
    assert summary["risk"]["added"] >= 1 and summary["score"]["total"] is not None
    assert (tmp_path / "d").exists()


class CountingSentiment:
    """Modele giden cümleleri sayan sözlük modeli sarmalayıcısı (adı lexicon-fallback)."""

    def __init__(self):
        from finsight.sentiment import LexiconModel

        self._inner = LexiconModel(dictionary_path="")
        self.name = self._inner.name
        self.seen: list[str] = []

    def predict(self, sentences):
        self.seen.extend(sentences)
        return self._inner.predict(sentences)


def _analyze(factory, sec, tmp_path, **kwargs) -> dict:
    with factory() as s:
        company = repo.load_company(s, TICKER)
        return jobs.run_analysis_for_company(s, sec(), company["id"],
                                             documents_dir=str(tmp_path / "d"), **kwargs)


def test_summary_has_step_timings_and_sentiment_rate(factory, tmp_path):
    sec = FakeSec()
    run(factory, sec, analyze=False)
    summary = _analyze(factory, sec, tmp_path)
    timings = summary["timings"]
    assert set(timings) == {key for key, _ in jobs.TIMING_STEPS}
    assert all(v >= 0 for v in timings.values())
    # adımlar ayrık aralıklardır; yuvarlama (3 basamak) payı bırakılır
    assert summary["total_seconds"] >= sum(timings.values()) - 0.01
    st = summary["sentiment_stats"]
    total_sentences = sum(f["sentences"] for f in summary["filings"])
    assert st["sentences"] == total_sentences > 0
    assert st["predicted"] + st["cache_hits"] + st["duplicates"] == st["sentences"]
    assert st["cache_enabled"] is True and st["cache_preloaded"] == 0
    for f in summary["filings"]:
        assert f["sentiment"]["sentences"] == f["sentences"]
    assert summary["quarterly_analysis"] is True and summary["notes"] == []


def test_second_10k_reuses_sentence_results_within_run(factory, tmp_path):
    """Eski 10-K önce analiz edilir; yeni 10-K'daki aynı cümleler modele gitmez."""
    sec = FakeSec()
    run(factory, sec, analyze=False)
    model = CountingSentiment()
    summary = _analyze(factory, sec, tmp_path, sentiment_model=model)
    by_acc = {f["accession_no"]: f for f in summary["filings"]}
    old, new = by_acc[ACC_K_OLD], by_acc[ACC_K_NEW]
    assert old["sentiment"]["cache_hits"] == 0
    assert new["sentiment"]["cache_hits"] > 0
    assert new["sentiment"]["predicted"] < new["sentences"]
    assert any(s.startswith(ADDED_RISK_PREFIX) for s in model.seen)  # yeni cümle tahmin edildi
    assert len(model.seen) == len(set(model.seen))  # hiçbir cümle iki kez modele gitmedi


def test_force_rerun_uses_saved_sentence_cache_unless_disabled(factory, tmp_path):
    sec = FakeSec()
    run(factory, sec, analyze=False)
    _analyze(factory, sec, tmp_path)
    with factory() as s:
        before = {(r.sentence, r.label, r.score) for r in s.scalars(select(SentimentResult))}

    cached_model = CountingSentiment()
    summary = _analyze(factory, sec, tmp_path, sentiment_model=cached_model, force=True)
    assert [f["status"] for f in summary["filings"]] == ["analyzed"] * 3
    assert cached_model.seen == []  # aynı model + aynı metin → modele hiç gidilmedi
    st = summary["sentiment_stats"]
    assert st["predicted"] == 0 and st["cache_preloaded"] > 0
    with factory() as s:
        after = {(r.sentence, r.label, r.score) for r in s.scalars(select(SentimentResult))}
    assert after == before  # sonuçlar değişmedi

    uncached = CountingSentiment()
    summary = _analyze(factory, sec, tmp_path, sentiment_model=uncached, force=True,
                       sentence_cache=False)
    st = summary["sentiment_stats"]
    assert st["cache_enabled"] is False and st["cache_hits"] == 0
    assert len(uncached.seen) == st["predicted"] > 0


def test_sentence_cache_ignores_other_models(factory, tmp_path):
    sec = FakeSec()
    run(factory, sec, analyze=False)
    _analyze(factory, sec, tmp_path)
    other = CountingSentiment()
    other.name = "other-sentiment-model"
    summary = _analyze(factory, sec, tmp_path, sentiment_model=other)
    assert summary["sentiment_stats"]["cache_preloaded"] == 0
    assert other.seen  # farklı model: önbellek kullanılmadı


def test_analyze_10q_disabled_lists_but_does_not_analyze(factory, tmp_path, monkeypatch):
    monkeypatch.setenv("FINSIGHT_ANALYZE_10Q", "0")
    sec = FakeSec()
    run(factory, sec, analyze=False)
    summary = _analyze(factory, sec, tmp_path)
    assert [f["accession_no"] for f in summary["filings"]] == [ACC_K_OLD, ACC_K_NEW]
    assert summary["quarterly_analysis"] is False
    assert any("FINSIGHT_ANALYZE_10Q=0" in n for n in summary["notes"])
    assert summary["warnings"] == []
    assert doc_url(ACC_Q) not in sec.document_calls()
    assert summary["risk"] is not None and summary["score"]["total"] is not None
    with factory() as s:
        company = repo.load_company(s, TICKER)
        quarterly = repo.load_filings(s, company["id"], form="10-Q")
        assert [f["accession_no"] for f in quarterly] == [ACC_Q]  # listede duruyor
        assert quarterly[0]["analyzed"] is False


def test_ingest_cli_prints_step_timings_and_sentiment_rate(monkeypatch, tmp_path, capsys):
    from finsight import ingest
    from finsight.rate_limiter import RateLimiter
    from finsight.sec_client import SecClient

    sec = FakeSec()
    monkeypatch.setenv("SEC_USER_AGENT", "FinSight-AI Test test@example.com")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'cli.db'}")
    monkeypatch.setenv("SEC_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("FINSIGHT_DOCUMENTS_DIR", str(tmp_path / "docs"))
    monkeypatch.setattr(ingest, "SecClient", lambda ua, **_kw: SecClient(
        ua, fetcher=sec.fetcher, limiter=RateLimiter(8, clock=sec.clock, sleep=sec.clock.sleep),
        sleep=lambda _s: None))
    assert ingest.main([TICKER, "--analyze", "--no-sentence-cache"]) == 0
    out = capsys.readouterr().out
    assert "Adım süreleri:" in out
    for _key, label in jobs.TIMING_STEPS:
        assert label in out
    assert "Duygu        :" in out and "cümle/sn" in out
    assert "cümle önbelleği kapalı" in out


# --------------------------------------------------------------------------- yardımcılar


def test_safe_error_hides_secrets(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-secret-123")
    assert jobs.safe_error(ValueError("bad key sk-ant-secret-123")) == "bad key ***"
    assert jobs.safe_error(RuntimeError("sk-ant-secret-123")) == \
        "Beklenmeyen hata (RuntimeError)"
    assert jobs.safe_error(KeyError("Şirket bulunamadı: ZZZZ")) == "Şirket bulunamadı: ZZZZ"
    assert jobs.safe_error(ConfigError("UA yok")).startswith("Yapılandırma hatası")
    assert jobs.safe_error(SecError("SEC isteği başarısız (404): u")).endswith("u")


def test_store_document_write_failure_keeps_hash(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    meta = jobs.store_document(b"<html/>", "0000000001", "0000000001-26-000010", "a/b.htm",
                               documents_dir=str(blocker))
    assert meta["local_path"] is None and meta["size_bytes"] == 7 and len(meta["sha256"]) == 64
    ok = jobs.store_document(b"<html/>", "1", "0000000001-26-000010", "../x.htm",
                             documents_dir=str(tmp_path / "docs"))
    # yol dışına çıkılmaz; Windows'ta ayırıcı "\\" olduğundan parçalarla karşılaştırılır
    assert Path(ok["local_path"]).parts[-2:] == ("000000000126000010", "x.htm")
    assert Path(ok["local_path"]).resolve().is_relative_to((tmp_path / "docs").resolve())


def test_models_are_loaded_once_per_process(monkeypatch):
    jobs.reset_models()
    calls = {"sentiment": 0, "embedder": 0, "llm": 0}

    def fake_sentiment():
        calls["sentiment"] += 1
        from finsight.sentiment import LexiconModel
        return LexiconModel(dictionary_path="")

    def fake_embedder():
        calls["embedder"] += 1
        return HashingEmbedder()

    def fake_llm():
        calls["llm"] += 1
        return None

    monkeypatch.setattr(jobs, "get_sentiment_model", fake_sentiment)
    monkeypatch.setattr(jobs, "get_embedder", fake_embedder)
    monkeypatch.setattr(jobs, "get_llm_client", fake_llm)
    for _ in range(3):
        jobs.get_sentiment()
        jobs.get_embedder_cached()
        assert jobs.get_llm() is None
    assert calls == {"sentiment": 1, "embedder": 1, "llm": 1}


def test_model_status_does_not_load_models(monkeypatch):
    jobs.reset_models()
    monkeypatch.setenv("FINSIGHT_SENTIMENT_MODEL", "lexicon")
    monkeypatch.setenv("FINSIGHT_EMBEDDER", "hashing")
    monkeypatch.setenv("FINSIGHT_LLM_PROVIDER", "none")
    monkeypatch.delenv("LM_DICTIONARY_PATH", raising=False)
    status = jobs.model_status()
    assert status["sentiment"] == "lexicon-fallback"
    assert status["embedding"] == "hashing-fallback"
    assert status["llm"] == {"provider": "none", "model": None, "enabled": False}
    assert status["loaded"] == {"sentiment": False, "embedding": False}
    assert jobs._cache.sentiment is None and jobs._cache.embedder is None


def test_shared_limiter_is_process_wide(monkeypatch):
    monkeypatch.setenv("SEC_USER_AGENT", "FinSight-AI Test test@example.com")
    a, b = jobs.make_sec_client(), jobs.make_sec_client()
    assert a.limiter is b.limiter is jobs.shared_limiter()


def test_ingest_cli_save_error_does_not_stop_other_companies(monkeypatch, tmp_path, capsys):
    """O13: bir şirketin veritabanı yazım hatası diğer şirketlerin işlenmesini durdurmaz."""
    from finsight import ingest
    from finsight.rate_limiter import RateLimiter
    from finsight.sec_client import SecClient

    sec = FakeSec()
    monkeypatch.setenv("SEC_USER_AGENT", "FinSight-AI Test test@example.com")
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'cli.db'}")
    monkeypatch.setenv("SEC_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(ingest, "SecClient", lambda ua, **_kw: SecClient(
        ua, fetcher=sec.fetcher, limiter=RateLimiter(8, clock=sec.clock, sleep=sec.clock.sleep),
        sleep=lambda _s: None))
    real_save = ingest.save
    calls = {"n": 0}

    def flaky_save(session, data):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("veritabanı kilitli")
        return real_save(session, data)

    monkeypatch.setattr(ingest, "save", flaky_save)
    assert ingest.main([TICKER, TICKER]) == 1  # bir başarısız → çıkış kodu 1
    assert calls["n"] == 2
    out = capsys.readouterr().out
    assert "Example Corp" in out  # ikinci deneme işlendi ve özet yazıldı


# --------------------------------------------------------------------------- indirme/çıkarım örtüşmesi


class _Timeline:
    def __init__(self):
        import threading

        self.lock = threading.Lock()
        self.events: list[tuple[str, str, float, float]] = []

    def add(self, kind, name, start, end):
        with self.lock:
            self.events.append((kind, name, start, end))


def _slow_world(factory, tmp_path, delay: float):
    """Belge indirmesi ve duygu çıkarımı `delay` sn süren dünya; zaman çizelgesi kaydeder."""
    import threading
    import time

    from finsight.sentiment import LexiconModel

    timeline = _Timeline()
    sec = FakeSec()
    inner = sec.fetcher

    def fetch(url, headers):
        start = time.perf_counter()
        if "/Archives/" in url:
            time.sleep(delay)
        out = inner(url, headers)
        timeline.add("download", threading.current_thread().name, start, time.perf_counter())
        return out

    class SlowSentiment:
        def __init__(self):
            self._inner = LexiconModel(dictionary_path="")
            self.name = self._inner.name

        def predict(self, sentences):
            start = time.perf_counter()
            time.sleep(delay)
            out = self._inner.predict(sentences)
            timeline.add("sentiment", "main", start, time.perf_counter())
            return out

    run(factory, sec, analyze=False)
    sec.fetcher = fetch
    return sec, SlowSentiment(), timeline


def test_download_overlaps_inference_same_summary_and_score(tmp_path, monkeypatch):
    """docs/performans-asama4.md §6.1: sonraki belge çıkarım sırasında iner; sonuç aynıdır."""
    import time

    import functools

    # v1.9 skor güvenilirliği (1000 örnekte ~0,5 sn) bu zamanlama ölçümünün konusu değil;
    # 20 örnekle küçültülür ama iki yolda da gerçekten çalışır.
    monkeypatch.setattr(jobs.reliability, "assess",
                        functools.partial(jobs.reliability.assess, samples=20))
    delay = 0.25
    f_fast, f_slow = memory_session_factory(), memory_session_factory()
    sec_fast = FakeSec()
    run(f_fast, sec_fast, analyze=False)
    fast = _analyze(f_fast, sec_fast, tmp_path / "a")

    sec, slow_model, timeline = _slow_world(f_slow, tmp_path, delay)
    started = time.perf_counter()
    slow = _analyze(f_slow, sec, tmp_path / "b", sentiment_model=slow_model)
    elapsed = time.perf_counter() - started

    keys = ("accession_no", "form", "status", "sections", "sentences", "chunks")
    assert [{k: f[k] for k in keys} for f in slow["filings"]] == \
        [{k: f[k] for k in keys} for f in fast["filings"]]
    assert slow["score"]["total"] == fast["score"]["total"]
    assert slow["risk"] == fast["risk"]
    rels = []
    for factory_ in (f_fast, f_slow):
        with factory_() as s:
            rels.append(repo.load_latest_score(s, repo.load_company(s, TICKER)["id"])
                        ["reliability"])
    assert rels[0]["status"] == "ok" and rels[0]["samples"] == 20
    assert rels[0] == rels[1]  # iki yol aynı güvenilirlik sonucunu üretir

    downloads = [e for e in timeline.events if e[0] == "download" and e[3] - e[2] >= delay]
    inference = [e for e in timeline.events if e[0] == "sentiment"]
    assert len(downloads) == 3 and len(inference) >= 2  # 2. 10-K cümle önbelleğinden
    assert all(e[1].startswith("sec-prefetch") for e in downloads)  # havuzdan
    # Aynı anda en fazla bir SEC isteği (tek işçi)
    ordered = sorted(downloads, key=lambda e: e[2])
    assert all(a[3] <= b[2] + 1e-3 for a, b in zip(ordered, ordered[1:]))
    # En az bir indirme bir çıkarımla örtüşür
    assert any(d[2] < s[3] and s[2] < d[3] for d in downloads for s in inference)
    # Örtüşme gerçek bir kazanç sağlar: indirme ve çıkarımın aynı anda geçen toplam süresi en az
    # yarım delay. Duvar saati sınırı (elapsed < sıralı süre) yerine zaman çizelgesinden ölçülür:
    # makine yükteyken uykular dışındaki iş (ayrıştırma, veritabanı) uzar ve duvar saati sınırı
    # örtüşme varken bile aşılabiliyordu; örtüşen süre bu yükten etkilenmez.
    overlap = sum(max(0.0, min(d[3], s[3]) - max(d[2], s[2]))
                  for d in downloads for s in inference)
    assert overlap >= 0.5 * delay, (overlap, elapsed)


def test_ingest_cli_uses_shared_limiter_and_prints_device(monkeypatch, tmp_path, capsys):
    from finsight import ingest

    monkeypatch.setenv("SEC_USER_AGENT", "FinSight-AI Test test@example.com")
    monkeypatch.setenv("SEC_CACHE_DIR", str(tmp_path / "cache"))
    seen = {}

    class Stop(Exception):
        pass

    def fake_client(ua, **kw):
        seen.update(kw)
        raise Stop

    monkeypatch.setattr(ingest, "SecClient", fake_client)
    with pytest.raises(Stop):
        ingest.main([TICKER, "--no-db"])
    assert seen["limiter"] is jobs.shared_limiter()

    ingest.print_analysis({"sentiment_model": "ProsusAI/finbert",
                           "embedding_model": "hashing-fallback", "llm": None, "filings": [],
                           "sentiment_device": "CUDA GeForce MX130 (sm_50) fp32"})
    out = capsys.readouterr().out
    assert "Duygu cihazı : CUDA GeForce MX130 (sm_50) fp32 (GPU kullanılıyor)" in out
    ingest.print_analysis({"sentiment_model": "lexicon-fallback",
                           "embedding_model": "hashing-fallback", "llm": None, "filings": [],
                           "sentiment_device": "CPU (ONNX Runtime)"})
    assert "(GPU kullanılmıyor)" in capsys.readouterr().out


# --------------------------------------------------------------------------- B3: kapanışta kuyruk


def test_shutdown_closes_cancelled_queued_jobs_and_releases_lock(factory):
    """B3 (FR-15): sunucu kapanırken kuyruktan iptal edilen iş veritabanında "queued" kalmaz;
    hata olarak kapanır, şirket kilidi silinir ve aynı şirket için hemen yeni iş açılabilir.
    Çalışmakta olan iş etkilenmez."""
    import threading

    from finsight.models import JobLock

    with factory() as s:
        running_job, _ = repo.create_job_if_idle(s, "AAA")
        queued_job, created = repo.create_job_if_idle(s, "BBB")
        assert created
    runner = jobs.JobRunner(max_running=1, max_queued=1)
    started, gate = threading.Event(), threading.Event()

    def busy() -> None:
        with factory() as s:
            assert repo.claim_job(s, running_job["id"])
        started.set()
        gate.wait(10)

    assert runner.try_reserve() and runner.try_reserve()
    first = runner.submit(busy, track_job_id=running_job["id"])
    second = runner.submit(lambda: None, track_job_id=queued_job["id"])
    assert started.wait(5)
    try:
        closed = runner.shutdown(session_factory=factory)
    finally:
        gate.set()
    first.result(timeout=5)

    assert second.cancelled()
    assert closed == [queued_job["id"]]
    with factory() as s:
        q = repo.get_job(s, queued_job["id"])
        assert q["status"] == "error" and q["error"] == repo.SHUTDOWN_JOB_ERROR
        assert repo.get_job(s, running_job["id"])["status"] == "running"
        assert s.scalar(select(JobLock).where(JobLock.job_id == queued_job["id"])) is None
        assert repo.find_running_job(s, "BBB") is None
        again, created = repo.create_job_if_idle(s, "BBB")
        assert created and again["id"] != queued_job["id"]


def test_abandon_queued_jobs_ignores_started_or_finished_jobs(factory):
    """B3: yalnızca hâlâ "queued" olan iş kapatılır (bu arada başka süreçte başlamış veya
    bitmiş iş değişmez)."""
    with factory() as s:
        queued, _ = repo.create_job_if_idle(s, "AAA")
        started, _ = repo.create_job_if_idle(s, "BBB")
        done, _ = repo.create_job_if_idle(s, "CCC")
        assert repo.claim_job(s, started["id"])
        repo.update_job(s, done["id"], status="done")
        closed = repo.abandon_queued_jobs(s, [queued["id"], started["id"], done["id"], 999])
        assert closed == [queued["id"]]
        assert repo.get_job(s, started["id"])["status"] == "running"
        assert repo.get_job(s, done["id"])["status"] == "done"
        assert repo.abandon_queued_jobs(s, []) == []


def test_shutdown_without_session_factory_keeps_old_behaviour():
    """Geriye uyumluluk: session_factory verilmezse yalnızca kuyruk iptal edilir."""
    runner = jobs.JobRunner(max_running=1, max_queued=1)
    assert runner.shutdown() == []


# --------------------------------------------------------------------------- v1.8 force (FR-15)


def run_forced(factory, sec, analyze=True, force=True) -> dict:
    with factory() as s:
        job = repo.create_job(s, TICKER, analyze)
    jobs.run_ingest_job(job["id"], TICKER, analyze, session_factory=factory,
                        client_factory=sec, fresh=True, force=force)
    with factory() as s:
        return repo.get_job(s, job["id"])


ANALYSIS_MODELS = (FilingSection, SentimentResult, TextChunk, ChunkEmbedding, RiskComparison)


def _analysis_snapshot(s) -> dict:
    return {
        "counts": {m: count(s, m) for m in ANALYSIS_MODELS},
        "section_ids": set(s.scalars(select(FilingSection.id))),
        "risk_created": set(s.scalars(select(RiskComparison.created_at))),
        "texts": {(f.accession_no, sec_.item_code): sec_.text for sec_, f in s.execute(
            select(FilingSection, Filing).join(Filing))},
    }


def test_force_false_job_is_incremental(factory):
    """v1.8: force=False (varsayılan) → aynı modellerle analiz edilmiş başvurular atlanır."""
    sec = FakeSec()
    run(factory, sec)
    n_docs = len(sec.document_calls())
    job = run_forced(factory, sec, force=False)
    assert job["status"] == "done"
    assert len(sec.document_calls()) == n_docs


def test_force_true_reanalyzes_and_replaces_rows_without_duplicates(factory):
    """v1.8: force=True → seçilen 3 başvuru yeniden indirilip analiz edilir; eski bölüm /
    duygu / parça / gömme / risk satırları silinip yenileri yazılır (yineleme yok), skor
    yeniden hesaplanır, view_cache damgası (sentiment_version) değişir."""
    sec = FakeSec()
    run(factory, sec)
    with factory() as s:
        before = _analysis_snapshot(s)
        company_id = repo.load_company(s, TICKER)["id"]
        version_before = repo.sentiment_version(s, company_id)
        analyzed_at_before = repo.load_company(s, TICKER)["analysis_updated_at"]
    n_docs = len(sec.document_calls())

    job = run_forced(factory, sec, force=True)
    assert job["status"] == "done" and job["warnings"] == []
    assert sorted(sec.document_calls()[n_docs:]) == sorted(
        [doc_url(ACC_K_NEW), doc_url(ACC_K_OLD), doc_url(ACC_Q)])
    with factory() as s:
        after = _analysis_snapshot(s)
        assert after["counts"] == before["counts"]  # yineleme yok
        assert after["counts"][RiskComparison] == 1
        # SQLite silinen en büyük kimliği yeniden kullanabilir; kimlik yerine zaman damgası ve
        # yetim kayıt denetimi (bayat metin senaryosu ayrıca aşağıdaki testte).
        assert after["risk_created"].isdisjoint(before["risk_created"])  # kayıt değiştirildi
        assert after["texts"] == before["texts"]
        assert count(s, CompanyScore) == 2  # skor yeniden hesaplandı (geçmiş tutulur)
        assert repo.sentiment_version(s, company_id) != version_before
        assert repo.load_company(s, TICKER)["analysis_updated_at"] >= analyzed_at_before
        # Yetim kayıt yok: her duygu / parça satırı var olan bir bölüme, her gömme bir parçaya ait
        section_ids = set(s.scalars(select(FilingSection.id)))
        assert set(s.scalars(select(SentimentResult.section_id))) <= section_ids
        assert set(s.scalars(select(TextChunk.section_id))) <= section_ids
        assert set(s.scalars(select(ChunkEmbedding.chunk_id))) == set(
            s.scalars(select(TextChunk.id)))


def test_force_true_replaces_stale_extraction(factory):
    """Bölüm ayıklayıcı düzeltildikten sonraki senaryo: eski (bozuk) bölüm metni, duygu ve
    risk farkı force=True ile belgeden yeniden üretilir."""
    sec = FakeSec()
    run(factory, sec)
    with factory() as s:
        good = _analysis_snapshot(s)
        company_id = repo.load_company(s, TICKER)["id"]
        good_risk = repo.load_risk(s, company_id)["counts"]
        # Eski ayıklayıcının çıktısını taklit et: metin ve cümleler bozuk, risk farkı yanlış.
        for section in s.scalars(select(FilingSection)):
            section.text = "STALE " + section.text[:20]
        for r in s.scalars(select(SentimentResult)):
            r.sentence = "stale sentence"
        risk_row = s.scalar(select(RiskComparison))
        risk_row.added = 999
        s.commit()

    # force=False bozuk veriyi düzeltmez (artımlı: atlanır)
    run_forced(factory, sec, force=False)
    with factory() as s:
        assert repo.load_section_text(s, s.scalar(select(Filing.id).where(
            Filing.accession_no == ACC_K_NEW)), "1A").startswith("STALE ")

    assert run_forced(factory, sec, force=True)["status"] == "done"
    with factory() as s:
        fixed = _analysis_snapshot(s)
        assert fixed["texts"] == good["texts"]
        assert fixed["counts"] == good["counts"]
        assert "stale sentence" not in set(s.scalars(select(SentimentResult.sentence)))
        assert repo.load_risk(s, company_id)["counts"] == good_risk


def test_analyze_false_ignores_force(factory):
    """v1.8: analyze=False iken force yok sayılır; yalnızca veri çekilir, belge inmez."""
    sec = FakeSec()
    job = run_forced(factory, sec, analyze=False, force=True)
    assert job["status"] == "done"
    assert sec.document_calls() == []
    with factory() as s:
        assert count(s, FilingSection) == 0 and count(s, CompanyScore) == 0
        assert count(s, FinancialFact) > 0


def test_analyze_false_force_on_analyzed_company_keeps_analysis(factory):
    """Analiz edilmiş şirkette analyze=False + force=True: belge inmez, analiz satırları
    değişmez; skor yeni finansal verilerle güncellenir (mevcut analyze=False davranışı)."""
    sec = FakeSec()
    run(factory, sec)
    with factory() as s:
        before = _analysis_snapshot(s)
    n_docs = len(sec.document_calls())
    assert run_forced(factory, sec, analyze=False, force=True)["status"] == "done"
    assert len(sec.document_calls()) == n_docs
    with factory() as s:
        after = _analysis_snapshot(s)
        assert after["section_ids"] == before["section_ids"]
        assert after["counts"] == before["counts"]
        assert count(s, CompanyScore) == 2


def test_force_clears_stale_analysis_outside_selection(factory):
    """v1.8 (inceleme bulgusu): force=True iken seçim dışında kalan eski analizler (ör. eski
    ayıklayıcıyla analiz edilmiş önceki 10-Q) silinir ve "analiz edilmedi" olarak işaretlenir;
    ton sekmesi ve Soru-Cevap bayat bölümlere dayanmaz."""
    sec = FakeSec()
    run(factory, sec)
    with factory() as s:
        company_id = repo.load_company(s, TICKER)["id"]
        stale = Filing(company_id=company_id, accession_no="0000000000-20-000001", form="10-Q",
                       filing_date=date(2020, 5, 1), report_date=date(2020, 3, 31),
                       primary_document="old.htm", analyzed=True)
        s.add(stale)
        s.flush()
        s.add(FilingSection(filing_id=stale.id, item_code="2", title="MD&A",
                            text="Pages 18-29", word_count=2))
        s.commit()
        stale_id = stale.id

    job = run_forced(factory, sec, force=True)
    assert job["status"] == "done"
    with factory() as s:
        assert s.get(Filing, stale_id).analyzed is False
        assert s.scalar(select(func.count()).select_from(FilingSection)
                        .where(FilingSection.filing_id == stale_id)) == 0
        # Seçilen başvurular analizli kalır
        assert s.scalar(select(func.count()).select_from(Filing)
                        .where(Filing.analyzed.is_(True))) == 3


def test_force_removes_stale_risk_comparison_when_1a_missing(factory, monkeypatch):
    """v1.8 (inceleme bulgusu): yeniden analizde risk karşılaştırması yapılamazsa (Item 1A yok)
    eski karşılaştırma silinir; artık var olmayan bölümlere dayanan fark gösterilmez."""
    sec = FakeSec()
    run(factory, sec)
    with factory() as s:
        company_id = repo.load_company(s, TICKER)["id"]
        assert repo.load_risk(s, company_id) is not None
    monkeypatch.setattr(jobs, "compare_risk", lambda old, new: None)
    job = run_forced(factory, sec, force=True)
    assert job["status"] == "done"
    assert any("Item 1A yok" in w for w in job["warnings"])
    with factory() as s:
        assert repo.load_risk(s, company_id) is None


def test_force_keeps_old_analyses_when_every_filing_fails(factory):
    """Dış inceleme B5 (FR-15): force=True'da tüm belgeler alınamazsa seçim dışı eski analizler
    silinmez."""
    run(factory, FakeSec())
    with factory() as s:
        company_id = repo.load_company(s, TICKER)["id"]
        old = Filing(company_id=company_id, accession_no="0000000000-20-000001", form="10-K",
                     filing_date=date(2020, 5, 1), report_date=date(2020, 3, 31),
                     primary_document="old.htm", analyzed=True)
        s.add(old)
        s.flush()
        s.add(FilingSection(filing_id=old.id, item_code="7", title="MD&A", text="x",
                            word_count=1))
        s.commit()
        old_id = old.id
    broken = FakeSec(build_routes(missing_docs=(ACC_K_NEW, ACC_K_OLD, ACC_Q)))
    with factory() as s:
        summary = jobs.run_analysis_for_company(s, broken(), company_id, force=True)
    assert [f["status"] for f in summary["filings"]] == ["error"] * 3
    with factory() as s:
        assert s.get(Filing, old_id).analyzed is True
        assert s.scalar(select(func.count()).select_from(FilingSection)
                        .where(FilingSection.filing_id == old_id)) == 1
