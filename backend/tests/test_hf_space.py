"""Hugging Face Space paketi (NFR-11 kullanıcı testi, SEC-19 gizlilik, NFR-10).

scripts/hf_space_hazirla.py yayımlanacak veritabanı kopyasını temizler; bu testler soru
kayıtlarının, iş geçmişinin ve yerel yolların kopyada kalmadığını, iz kalırsa betiğin hata
verdiğini ve Space dosyalarının Hugging Face kurallarıyla tutarlı olduğunu denetler.
Saf Python; ağa çıkmaz, Docker gerektirmez.
"""

from __future__ import annotations

import importlib.util
import pathlib
import sqlite3

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
DEPLOY = REPO / "deploy" / "huggingface"


def _load_script():
    spec = importlib.util.spec_from_file_location(
        "hf_space_hazirla", REPO / "scripts" / "hf_space_hazirla.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


hf = _load_script()


def _make_db(path: pathlib.Path) -> None:
    conn = sqlite3.connect(path)
    conn.executescript("""
        CREATE TABLE company (id INTEGER PRIMARY KEY, ticker TEXT);
        CREATE TABLE filing (id INTEGER PRIMARY KEY, company_id INTEGER);
        CREATE TABLE filing_document (id INTEGER PRIMARY KEY, filing_id INTEGER, local_path TEXT);
        CREATE TABLE qa_log (id INTEGER PRIMARY KEY, company_id INTEGER, question TEXT);
        CREATE TABLE ingestion_job (id INTEGER PRIMARY KEY, ticker TEXT, error TEXT);
        CREATE TABLE job_lock (id INTEGER PRIMARY KEY);
        INSERT INTO company VALUES (1, 'MSFT');
        INSERT INTO filing VALUES (1, 1);
        INSERT INTO filing_document VALUES (1, 1, 'C:\\Users\\ornekkisi\\belge.htm');
        INSERT INTO qa_log VALUES (1, 1, 'gizli soru');
        INSERT INTO ingestion_job VALUES (1, 'MSFT', 'C:\\Users\\ornekkisi\\hata');
        INSERT INTO job_lock VALUES (1);
    """)
    conn.commit()
    conn.close()


def test_copy_and_sanitize_removes_questions_jobs_and_local_paths(tmp_path):
    src, dst = tmp_path / "src.db", tmp_path / "out" / "finsight.db"
    _make_db(src)
    hf.copy_database(src, dst)
    removed = hf.sanitize_database(dst, ["ornekkisi"])

    assert removed == {"qa_log": 1, "ingestion_job": 1, "job_lock": 1}
    conn = sqlite3.connect(dst)
    assert conn.execute("SELECT COUNT(*) FROM qa_log").fetchone()[0] == 0
    assert conn.execute("SELECT local_path FROM filing_document").fetchone()[0] is None
    assert conn.execute("SELECT ticker FROM company").fetchall() == [("MSFT",)]
    conn.close()
    # Kaynak veritabanı değişmez (salt okunur kopya).
    conn = sqlite3.connect(src)
    assert conn.execute("SELECT COUNT(*) FROM qa_log").fetchone()[0] == 1
    conn.close()


def test_sanitize_fails_when_personal_trace_remains(tmp_path):
    db = tmp_path / "finsight.db"
    _make_db(db)
    conn = sqlite3.connect(db)
    conn.execute("INSERT INTO company VALUES (2, 'ornekkisi-notu')")
    conn.commit()
    conn.close()
    with pytest.raises(hf.SanitizeError):
        hf.sanitize_database(db, ["ornekkisi"])


def test_copy_sources_excludes_secrets_and_normalizes_start_script(tmp_path):
    hf.copy_sources(tmp_path)
    assert (tmp_path / "Dockerfile").exists() and (tmp_path / "README.md").exists()
    assert b"\r\n" not in (tmp_path / "start.sh").read_bytes()
    names = {p.name for p in tmp_path.rglob("*")}
    assert ".env" not in names and "finsight.db" not in names and "tests" not in names
    assert not list(tmp_path.rglob("__pycache__"))


def test_space_files_agree_on_port_user_and_sdk():
    readme = (DEPLOY / "README.md").read_text(encoding="utf-8")
    front = readme.split("---")[1]
    assert "sdk: docker" in front and "app_port: 7860" in front
    dockerfile = (DEPLOY / "Dockerfile").read_text(encoding="utf-8")
    assert "useradd -m -u 1000 user" in dockerfile and "USER user" in dockerfile
    # Uygulama, veri ve önbellek klasörleri UID 1000'e ait olmalı; chown USER'dan önce gelir
    # (Space'te "mkdir: cannot create directory .sec_cache: Permission denied" hatası).
    chown = dockerfile.index("chown -R user:user /home/user/app")
    assert "/home/user/app/data" in dockerfile and "/home/user/app/.sec_cache" in dockerfile
    assert chown < dockerfile.index("\nUSER user")
    assert "FINSIGHT_QA_LOG=0" in dockerfile and "FINSIGHT_WARM_EMBEDDER=1" in dockerfile
    start = (DEPLOY / "start.sh").read_text(encoding="utf-8")
    assert "--port 7860" in start and "SPACE_HOST" in start
