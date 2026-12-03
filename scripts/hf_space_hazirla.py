"""Hugging Face Docker Space deposunu hazırlar (kullanıcı testi, NFR-11).

Çıktı klasörü doğrudan Space'e yüklenir (docs/huggingface-spaces-kurulum.md):

    python scripts/hf_space_hazirla.py
    hf upload <sahip>/<space> build/hf-space . --repo-type=space

Ne yapar:
1. Yalnızca imaj için gereken kaynakları kopyalar (backend paketi, gereksinimler, arayüz
   kaynakları) ve deploy/huggingface/ dosyalarını köke koyar (Dockerfile, README.md, start.sh).
   ``.env``, önbellekler ve testler kopyalanmaz.
2. Analiz edilmiş veritabanının tutarlı bir kopyasını alır (SQLite yedekleme API'si; WAL dahil)
   ve yayından önce temizler: soru-cevap kayıtları (qa_log, SEC-19), iş geçmişi ve kilitler
   silinir; indirilen belgelerin yerel yolları (kullanıcı adı içerir) boşaltılır.
3. Temizlenmiş kopyada kişisel iz (ev klasörü adı) kalmadığını ve bütünlüğü denetler; kalırsa
   hata verir ve yükleme yapılmamalıdır.

Gizli bilgi kopyalanmaz: SEC_USER_AGENT ve LLM anahtarı Space ayarlarında "Secrets" olarak girilir.
"""

from __future__ import annotations

import argparse
import pathlib
import shutil
import sqlite3
import sys

REPO = pathlib.Path(__file__).resolve().parents[1]
DEPLOY = REPO / "deploy" / "huggingface"

# (kaynak, hedef) — hedef çıktı klasörüne göreli.
SOURCES = (
    ("backend/finsight", "backend/finsight"),
    ("backend/requirements.txt", "backend/requirements.txt"),
    ("backend/requirements-ml.txt", "backend/requirements-ml.txt"),
    ("frontend/package.json", "frontend/package.json"),
    ("frontend/package-lock.json", "frontend/package-lock.json"),
    ("frontend/build.mjs", "frontend/build.mjs"),
    ("frontend/index.html", "frontend/index.html"),
    ("frontend/tsconfig.json", "frontend/tsconfig.json"),
    ("frontend/src", "frontend/src"),
)
DEPLOY_FILES = ("Dockerfile", "README.md", "start.sh")
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache")

# Yayından önce boşaltılan tablolar ve alanlar.
CLEAR_TABLES = ("qa_log", "ingestion_job", "job_lock")
NULL_COLUMNS = (("filing_document", "local_path"),)


class SanitizeError(RuntimeError):
    """Temizlenmiş veritabanında kişisel iz veya bütünlük hatası."""


def copy_database(src: pathlib.Path, dst: pathlib.Path) -> None:
    """Çalışan sunucu yazarken bile tutarlı kopya (WAL içeriği dahil); kaynak salt okunur açılır."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        dst.unlink()
    source = sqlite3.connect(f"file:{src.as_posix()}?mode=ro", uri=True)
    target = sqlite3.connect(dst)
    try:
        source.backup(target)
    finally:
        source.close()
        target.close()


def _tables(conn: sqlite3.Connection) -> list[str]:
    return [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]


def find_traces(conn: sqlite3.Connection, needles: list[str]) -> list[tuple[str, str, int]]:
    """Metin sütunlarında aranan iz; [(tablo, sütun, satır sayısı)]."""
    hits = []
    for table in _tables(conn):
        for col in [r[1] for r in conn.execute(f'PRAGMA table_info("{table}")')]:
            for needle in needles:
                n = conn.execute(f'SELECT COUNT(*) FROM "{table}" WHERE '
                                 f'CAST("{col}" AS TEXT) LIKE ?', (f"%{needle}%",)).fetchone()[0]
                if n:
                    hits.append((table, col, n))
    return hits


def sanitize_database(path: pathlib.Path, needles: list[str]) -> dict[str, int]:
    """Kopyayı yayın için temizler ve denetler; silinen satır sayılarını döndürür."""
    conn = sqlite3.connect(path)
    try:
        existing = set(_tables(conn))
        removed: dict[str, int] = {}
        for table in CLEAR_TABLES:
            if table in existing:
                removed[table] = conn.execute(f'DELETE FROM "{table}"').rowcount
        for table, col in NULL_COLUMNS:
            if table in existing:
                conn.execute(f'UPDATE "{table}" SET "{col}" = NULL')
        conn.commit()
        conn.execute("VACUUM")
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise SanitizeError("veritabanı bütünlük denetimi başarısız")
        hits = find_traces(conn, [n for n in needles if n])
        if hits:
            raise SanitizeError(f"kişisel iz kaldı: {hits}")
        return removed
    finally:
        conn.close()


def copy_sources(out: pathlib.Path) -> None:
    for src, dst in SOURCES:
        s, d = REPO / src, out / dst
        d.parent.mkdir(parents=True, exist_ok=True)
        if s.is_dir():
            shutil.copytree(s, d, ignore=IGNORE)
        else:
            shutil.copy2(s, d)
    for name in DEPLOY_FILES:
        data = (DEPLOY / name).read_bytes()
        if name.endswith(".sh"):
            data = data.replace(b"\r\n", b"\n")  # Linux kapsayıcısında CRLF sh'yi bozar
        (out / name).write_bytes(data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Hugging Face Docker Space deposunu hazırlar.")
    parser.add_argument("--out", type=pathlib.Path, default=REPO / "build" / "hf-space")
    parser.add_argument("--db", type=pathlib.Path, default=REPO / "backend" / "finsight.db")
    args = parser.parse_args(argv)

    if not args.db.exists():
        print(f"Veritabanı bulunamadı: {args.db}", file=sys.stderr)
        return 2
    out = args.out.resolve()
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    copy_sources(out)
    db = out / "data" / "finsight.db"
    copy_database(args.db, db)
    needles = [pathlib.Path.home().name]
    try:
        removed = sanitize_database(db, needles)
    except SanitizeError as exc:
        print(f"HATA: {exc}. Çıktı yüklenmemeli.", file=sys.stderr)
        return 1

    conn = sqlite3.connect(db)
    tickers = [r[0] for r in conn.execute("SELECT ticker FROM company ORDER BY ticker")]
    conn.close()
    print(f"Space klasörü hazır: {out}")
    print(f"Şirketler ({len(tickers)}): {', '.join(tickers)}")
    print(f"Silinen satırlar: {removed}; veritabanı {db.stat().st_size / 1e6:.1f} MB")
    print(f"Yükleme: hf upload <sahip>/<space> \"{out}\" . --repo-type=space")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
