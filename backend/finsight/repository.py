"""Veritabanı erişim katmanı: satırları düz sözlüklere çevirir, analiz sonuçlarını yazar.

``views.py`` bu modülün döndürdüğü düz sözlüklerle çalışır (docs/entegrasyon-plani.md).
Yazan fonksiyonlar işlemlerini kendileri ``commit`` eder; hata durumunda çağıran
``session.rollback()`` yapmalıdır. Okuyan fonksiyonlar yazmaz.
"""

from __future__ import annotations

import json
from collections.abc import Iterable
from datetime import date, datetime, timedelta

from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .edgar import document_url, pad_cik
from .embeddings import matrix_from_bytes, to_bytes
from .models import (ChunkEmbedding, Company, CompanyScore, Filing, FilingDocument,
                     FilingSection, FinancialFact, IngestionJob, JobLock, QALog, RiskChange,
                     RiskComparison, SentimentResult, TextChunk, utcnow)
from .scoring import WEIGHTS_VERSION
from .sentiment import LABELS, normalize_sentence
from .text_extract import SECTION_TITLES
from .views import json_safe
from .xbrl import BASIS_ANNUAL, BASIS_TTM, build_dynamic

ACTIVE_JOB_STATUSES = ("queued", "running")
# Bu süre boyunca ilerleme yazmayan "çalışıyor" işi ölü sayılır (süreç yeniden başlatıldı vb.).
STALE_JOB_AFTER = timedelta(minutes=30)
STALE_JOB_ERROR = "İş yarıda kaldı (sunucu yeniden başlatılmış olabilir); tekrar başlatın."
# O2 (güvenlik 2. tur): kuyruktaki (queued) iş 30 dk'lık eskimeye girmez — sınırlı kuyrukta
# (FINSIGHT_MAX_QUEUED_JOBS) beklerken hata sayılıp aynı şirkete ikinci iş açılmasın. Yalnızca
# sunucu yeniden başlatılınca sahipsiz kalan kuyruk işi için çok daha uzun bir süre uygulanır.
STALE_QUEUED_AFTER = timedelta(hours=6)
# B3: sunucu kapanırken JobRunner kuyruğundan iptal edilen iş (başlamadan).
SHUTDOWN_JOB_ERROR = "Sunucu kapatıldığı için iş başlamadan iptal edildi; tekrar başlatın."


def dumps(obj) -> str:
    """JSON metni (Türkçe karakterler korunur; tarih/numpy güvenli)."""
    return json.dumps(json_safe(obj), ensure_ascii=False)


def loads(text: str | None, default=None):
    if not text:
        return default
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        return default


# --------------------------------------------------------------------------- şirket


def company_dict(row: Company) -> dict:
    return {
        "id": row.id,
        "ticker": row.ticker,
        "cik": row.cik,
        "name": row.name,
        "sic": row.sic,
        "sic_description": row.sic_description,
        "fiscal_year_end": row.fiscal_year_end,
        "exchanges": loads(row.exchanges, []) or [],
        "tickers": company_tickers(row),
        "analysis_updated_at": row.analysis_updated_at,
        # v1.16: bağlam kalemi hiç raporlanmış mı (iç kullanım; API'de gösterilmez)
        "context_reporting": loads(row.context_reporting, None),
    }


def company_tickers(row: Company) -> list[str]:
    """Şirketin bilinen tüm ticker'ları (birincil ``ticker`` önce, büyük harf, tekrarsız)."""
    out: list[str] = []
    for t in [row.ticker, *(loads(row.tickers, []) or [])]:
        t = str(t or "").strip().upper()
        if t and t not in out:
            out.append(t)
    return out


def get_company_row(session: Session, ticker: str) -> Company | None:
    """Ticker'a göre şirket (K3): önce birincil ``Company.ticker``, yoksa ``tickers`` JSON
    listesinde ``"T"`` geçen şirket (ör. GOOGL kaydı GOOG ile de bulunur). Birden fazla
    eşleşmede en son güncellenen seçilir."""
    t = ticker.strip().upper()
    if not t:
        return None
    order = (Company.updated_at.desc(), Company.id.desc())
    row = session.scalar(select(Company).where(func.upper(Company.ticker) == t)
                         .order_by(*order).limit(1))
    if row is not None:
        return row
    # JSON metninde tırnaklı tam eşleşme ('%"GOOG"%' — "GOOGL" ile eşleşmez); autoescape
    # ile % ve _ karakterleri joker sayılmaz. save_collected listeyi büyük harfle yazar.
    candidates = session.scalars(
        select(Company).where(Company.tickers.contains(f'"{t}"', autoescape=True))
        .order_by(*order)).all()
    return next((c for c in candidates if t in company_tickers(c)), None)


def load_company(session: Session, ticker: str) -> dict | None:
    row = get_company_row(session, ticker)
    return company_dict(row) if row is not None else None


def load_company_by_id(session: Session, company_id: int) -> dict | None:
    row = session.get(Company, company_id)
    return company_dict(row) if row is not None else None


# Periyodik raporlar (değişiklik başvuruları hariç; sözleşme v1.12 last_periodic_filing_date).
PERIODIC_FORMS = ("10-K", "10-Q")


def list_companies(session: Session) -> list[dict]:
    """GET /companies girdisi: [{"company", "analyzed", "last_filing_date",
    "last_periodic_filing_date", "score"}].

    ``last_periodic_filing_date`` (sözleşme v1.12): en son 10-K / 10-Q başvurusunun tarihi;
    değişiklik başvuruları (10-K/A, 10-Q/A) ve 8-K hariç; yoksa None."""
    companies = session.scalars(select(Company).order_by(Company.ticker, Company.id)).all()
    last_dates = dict(session.execute(
        select(Filing.company_id, func.max(Filing.filing_date)).group_by(Filing.company_id)
    ).all())
    last_periodic = dict(session.execute(
        select(Filing.company_id, func.max(Filing.filing_date))
        .where(Filing.form.in_(PERIODIC_FORMS)).group_by(Filing.company_id)
    ).all())
    analyzed_ids = set(session.scalars(
        select(Filing.company_id).where(Filing.analyzed.is_(True)).distinct()).all())
    out = []
    for c in companies:
        out.append({
            "company": company_dict(c),
            "analyzed": c.id in analyzed_ids,
            "last_filing_date": last_dates.get(c.id),
            "last_periodic_filing_date": last_periodic.get(c.id),
            "score": load_latest_score(session, c.id),
        })
    return out


def is_company_analyzed(session: Session, company_id: int) -> bool:
    """Şirketin en az bir başvurusunda metin analizi yapılmış mı."""
    return session.scalar(select(Filing.id).where(
        Filing.company_id == company_id, Filing.analyzed.is_(True)).limit(1)) is not None


def all_tickers(session: Session) -> set[str]:
    """İşlenmiş şirketlerin tüm ticker'ları (aynı CIK'in diğer ticker'ları dahil)."""
    out: set[str] = set()
    for row in session.scalars(select(Company)).all():
        out.update(company_tickers(row))
    return out


def search_local(session: Session, query: str, limit: int = 10) -> list[dict]:
    """Yalnızca veritabanındaki şirketlerde ticker / ad / CIK araması."""
    q = query.strip()
    if not q:
        return []
    like = f"%{q.upper()}%"
    conditions = [func.upper(Company.ticker).like(like), func.upper(Company.name).like(like),
                  Company.tickers.like(like)]
    digits = q[3:] if q.upper().startswith("CIK") else q
    if digits.isdigit() and len(digits) <= 10:
        conditions.append(Company.cik == pad_cik(digits))
    rows = session.scalars(select(Company).where(or_(*conditions))
                           .order_by(Company.ticker).limit(limit)).all()
    exact = q.upper()
    rows = sorted(rows, key=lambda c: (0 if (c.ticker or "").upper() == exact else 1,
                                        c.ticker or ""))
    return [{"ticker": c.ticker, "cik": c.cik, "name": c.name} for c in rows]


def touch_analysis(session: Session, company_id: int) -> None:
    company = session.get(Company, company_id)
    if company is not None:
        company.analysis_updated_at = utcnow()
        session.commit()


# --------------------------------------------------------------------------- SEC verisi yazma


def save_collected(session: Session, data: dict) -> Company:
    """pipeline.collect çıktısını yazar; tekrar çalıştırmada mükerrer kayıt oluşturmaz (upsert).

    Kalemlerde derived_from (JSON) ve şirkette sic_description / exchanges saklanır.
    """
    info = data["company"]
    company = session.scalar(select(Company).where(Company.cik == info["cik"]))
    if company is None:
        company = Company(cik=info["cik"])
        session.add(company)
    # K3: birincil ticker yalnızca boşsa (veya SEC'in güncel listesinde artık yoksa — ticker
    # değişikliği) yazılır; istenen ticker ve aynı CIK'in diğer ticker'ları ``tickers``'a eklenir.
    requested = str(info.get("ticker") or "").strip().upper() or None
    sec_tickers = [str(t).strip().upper() for t in (info.get("tickers") or []) if t]
    current = (company.ticker or "").strip().upper()
    if not current or (sec_tickers and current not in sec_tickers):
        company.ticker = requested
    merged: list[str] = []
    for t in [company.ticker, requested, *sec_tickers, *(loads(company.tickers, []) or [])]:
        t = str(t or "").strip().upper()
        if t and t not in merged:
            merged.append(t)
    company.tickers = dumps(merged) if merged else None
    for key in ("name", "sic", "fiscal_year_end"):
        setattr(company, key, info.get(key))
    if "sic_description" in info:
        company.sic_description = info["sic_description"]
    if "exchanges" in info:
        company.exchanges = dumps(list(info["exchanges"] or []))
    session.flush()

    filings = data.get("filings") or []
    accessions = [f["accession_no"] for f in filings]
    existing: dict[str, Filing] = {}
    for start in range(0, len(accessions), 500):  # IN listesi sınırı için parçalı sorgu
        batch = accessions[start:start + 500]
        for row in session.scalars(select(Filing).where(Filing.accession_no.in_(batch))):
            existing[row.accession_no] = row
    for f in filings:
        row = existing.get(f["accession_no"])
        if row is None:
            row = Filing(accession_no=f["accession_no"], company_id=company.id, analyzed=False)
            session.add(row)
            existing[f["accession_no"]] = row
        row.company_id = company.id
        row.form = f["form"]
        row.is_amendment = bool(f.get("is_amendment"))
        row.filing_date = f["filing_date"]
        row.report_date = f.get("report_date")
        row.primary_document = f.get("primary_document")
        row.items = f.get("items")
        row.is_xbrl = bool(f.get("is_xbrl"))
        if f.get("primary_document"):
            row.url = document_url(info["cik"], f["accession_no"], f["primary_document"])

    facts_by_key = {(r.metric, r.period_end): r for r in session.scalars(
        select(FinancialFact).where(FinancialFact.company_id == company.id))}
    for metric, series in (data.get("facts") or {}).items():
        for item in series:
            row = facts_by_key.get((metric, item["period_end"]))
            if row is None:
                row = FinancialFact(company_id=company.id, metric=metric,
                                    period_end=item["period_end"])
                session.add(row)
                facts_by_key[(metric, item["period_end"])] = row
            for key in ("tag", "unit", "value", "period_start", "fy", "fp", "form",
                        "accession_no", "filed"):
                setattr(row, key, item[key])
            derived = item.get("derived_from")
            row.derived_from = dumps(list(derived)) if derived else None
            row.basis = BASIS_ANNUAL
    if "ttm" in data:
        company.ttm_reasons = dumps((data.get("ttm") or {}).get("reasons") or {})
        annual_keys = {(m, i["period_end"]) for m, series in (data.get("facts") or {}).items()
                       for i in series}
        _save_ttm_points(session, company.id, (data.get("ttm") or {}).get("facts") or {},
                         facts_by_key, annual_keys)
    if "context_reporting" in data:  # v1.16 (ön kayıt §7)
        company.context_reporting = dumps(data["context_reporting"])
    if "quarterly" in data:  # FR-05: her çekimde yeniden hesaplanır (yeniden düzenlemeler dahil)
        company.quarterly = dumps(data["quarterly"])
    session.commit()
    return company


def _save_ttm_points(session: Session, company_id: int, ttm_facts: dict[str, list[dict]],
                     facts_by_key: dict, annual_keys: set) -> None:
    """TTM noktalarını (basis="ttm") yazar; artık üretilmeyen eski TTM kayıtlarını siler
    (ör. yeni 10-K geldiğinde önceki 10-Q'ya dayanan TTM). Aynı (kalem, dönem sonu) için yıllık
    kayıt varsa yıllık korunur, TTM noktası yazılmaz (uq_fact_period)."""
    wanted = {(m, p["period_end"]) for m, points in ttm_facts.items() for p in points}
    for key, row in list(facts_by_key.items()):
        if row.basis == BASIS_TTM and key not in wanted:
            session.delete(row)
            del facts_by_key[key]
    for metric, points in ttm_facts.items():
        for item in points:
            key = (metric, item["period_end"])
            row = facts_by_key.get(key)
            if key in annual_keys or (row is not None and row.basis != BASIS_TTM):
                continue
            if row is None:
                row = FinancialFact(company_id=company_id, metric=metric,
                                    period_end=item["period_end"])
                session.add(row)
                facts_by_key[key] = row
            for field in ("tag", "unit", "value", "period_start", "fy", "fp", "form",
                          "accession_no", "filed"):
                setattr(row, field, item[field])
            derived = item.get("derived_from")
            row.derived_from = dumps(list(derived)) if derived else None
            row.basis = BASIS_TTM


# --------------------------------------------------------------------------- kalemler, başvurular


def fact_dict(row: FinancialFact) -> dict:
    """FactItem (docs/modul-arayuzleri.md); value float."""
    return {
        "metric": row.metric,
        "tag": row.tag,
        "period_start": row.period_start,
        "period_end": row.period_end,
        "value": float(row.value) if row.value is not None else None,
        "unit": row.unit,
        "accession_no": row.accession_no,
        "form": row.form,
        "filed": row.filed,
        "fy": row.fy,
        "fp": row.fp,
        "derived_from": loads(row.derived_from, None),
        "basis": row.basis or BASIS_ANNUAL,
    }


def _annual_filter():
    return or_(FinancialFact.basis.is_(None), FinancialFact.basis == BASIS_ANNUAL)


def load_facts(session: Session, company_id: int,
               metric: str | None = None) -> dict[str, list[dict]]:
    """dict[metric, list[FactItem]] — yalnızca YILLIK noktalar (basis "annual" veya eski
    kayıtlarda NULL); her seri period_end'e göre eskiden yeniye. TTM noktaları için
    ``load_ttm_facts`` / ``load_dynamic``."""
    stmt = select(FinancialFact).where(FinancialFact.company_id == company_id,
                                       _annual_filter())
    if metric:
        stmt = stmt.where(FinancialFact.metric == metric)
    out: dict[str, list[dict]] = {}
    for row in session.scalars(stmt.order_by(FinancialFact.metric, FinancialFact.period_end)):
        out.setdefault(row.metric, []).append(fact_dict(row))
    return out


def load_ttm_facts(session: Session, company_id: int) -> dict[str, list[dict]]:
    """basis="ttm" noktaları (son TTM ve önceki TTM / bilanço), kalem başına eskiden yeniye."""
    stmt = (select(FinancialFact)
            .where(FinancialFact.company_id == company_id, FinancialFact.basis == BASIS_TTM)
            .order_by(FinancialFact.metric, FinancialFact.period_end))
    out: dict[str, list[dict]] = {}
    for row in session.scalars(stmt):
        out.setdefault(row.metric, []).append(fact_dict(row))
    return out


# v1.14: şirkete doğrudan bağlı (company_id yabancı anahtarlı) tablolar. Bölüm, duygu, parça,
# gömme ve belge kayıtları başvuruya (Filing) bağlıdır; başvuru yoksa onlar da yoktur.
_COMPANY_CHILD_MODELS = (Filing, FinancialFact, CompanyScore, RiskComparison, QALog)


def _has_quarterly_data(text: str | None) -> bool:
    """Saklanan çeyreklik JSON'da en az bir çeyrek veya kalem var mı (boş sonuç veri değildir)."""
    value = loads(text, None)
    if not isinstance(value, dict):
        return False
    return bool(value.get("quarters") or value.get("metrics"))


def is_company_empty(session: Session, company: Company) -> bool:
    """Şirket satırı hiç veri taşımıyor mu (v1.14): başvuru, finansal kalem, skor, risk
    karşılaştırması, soru günlüğü ve çeyreklik veri yok. ``ttm_reasons`` yalnızca neden
    metinleridir, veri sayılmaz."""
    for model in _COMPANY_CHILD_MODELS:
        if session.scalar(select(model.id).where(model.company_id == company.id).limit(1)) \
                is not None:
            return False
    return not _has_quarterly_data(company.quarterly)


def delete_company_if_empty(session: Session, cik: str) -> bool:
    """v1.14: v1.14 öncesinden kalan boş şirket satırını (yabancı özel ihraççı) siler.

    Yalnızca aynı CIK'li satır varsa ve ``is_company_empty`` doğruysa silinir ve commit edilir;
    veri taşıyan kayda dokunulmaz. Silindiyse True. Şirketin ticker'ları ayrı bir tabloda
    değil, satırın kendi ``tickers`` sütunundadır; ``job_lock`` şirkete yabancı anahtarla
    bağlı değildir (iş bitince ``update_job`` serbest bırakır)."""
    company = session.scalar(select(Company).where(Company.cik == pad_cik(cik)))
    if company is None or not is_company_empty(session, company):
        return False
    session.delete(company)
    session.commit()
    return True


def load_quarterly(session: Session, company_id: int) -> dict | None:
    """FR-05: saklanan çeyreklik seri (xbrl.extract_quarterly çıktısı, tarihler ISO metin);
    v1.7 öncesinde çekilmiş şirkette None."""
    company = session.get(Company, company_id)
    return loads(company.quarterly, None) if company is not None else None


def load_dynamic(session: Session, company_id: int,
                 facts: dict[str, list[dict]] | None = None) -> dict:
    """xbrl.build_dynamic(yıllık, TTM): skor, /ratios ve /overview'ın son dönem görünümü."""
    annual = facts if facts is not None else load_facts(session, company_id)
    company = session.get(Company, company_id)
    reasons = loads(company.ttm_reasons, {}) if company is not None else {}
    return build_dynamic(annual, load_ttm_facts(session, company_id), reasons or {})


def latest_periodic_filings(session: Session, company_id: int) -> list[dict]:
    """Şirketin 10-K / 10-Q (ve /A) başvuruları, yeniden eskiye (tazelik kontrolü)."""
    stmt = (select(Filing)
            .where(Filing.company_id == company_id,
                   Filing.form.in_(["10-K", "10-K/A", "10-Q", "10-Q/A"]))
            .order_by(Filing.filing_date.desc(), Filing.accession_no.desc()))
    return [filing_dict(r) for r in session.scalars(stmt)]


def filing_dict(row: Filing) -> dict:
    return {
        "id": row.id,
        "company_id": row.company_id,
        "accession_no": row.accession_no,
        "form": row.form,
        "is_amendment": bool(row.is_amendment),
        "filing_date": row.filing_date,
        "report_date": row.report_date,
        "primary_document": row.primary_document,
        "items": row.items,
        "url": row.url,
        "analyzed": bool(row.analyzed),
    }


def load_filings(session: Session, company_id: int, form: str | None = None,
                 limit: int | None = None) -> list[dict]:
    """Başvurular yeniden eskiye. form verilirse değişiklik başvurusu (…/A) da dahildir."""
    stmt = select(Filing).where(Filing.company_id == company_id)
    if form:
        base = form.strip().upper()
        base = base[:-2] if base.endswith("/A") else base
        stmt = stmt.where(Filing.form.in_([base, f"{base}/A"]))
    stmt = stmt.order_by(Filing.filing_date.desc(), Filing.accession_no.desc())
    if limit:
        stmt = stmt.limit(limit)
    # in_ttm: başvurunun XBRL değerleri TTM noktalarında görünüyor mu (tazelik: xbrl_pending)
    ttm_accessions = set(session.scalars(
        select(FinancialFact.accession_no).where(FinancialFact.company_id == company_id,
                                                 FinancialFact.basis == BASIS_TTM)).all())
    out = []
    for r in session.scalars(stmt):
        d = filing_dict(r)
        d["in_ttm"] = r.accession_no in ttm_accessions
        out.append(d)
    return out


def get_filing(session: Session, filing_id: int | None) -> dict | None:
    if filing_id is None:
        return None
    row = session.get(Filing, filing_id)
    return filing_dict(row) if row is not None else None


# --------------------------------------------------------------------------- belge analizi


def _section_ids(filing_id: int):
    return select(FilingSection.id).where(FilingSection.filing_id == filing_id)


def filing_analysis_models(session: Session, filing_id: int) -> tuple[set[str], set[str]]:
    """Bir başvurunun kayıtlı duygu ve gömme model adları."""
    sentiment = set(session.scalars(
        select(SentimentResult.model_name)
        .where(SentimentResult.section_id.in_(_section_ids(filing_id))).distinct()).all())
    chunk_ids = select(TextChunk.id).where(TextChunk.section_id.in_(_section_ids(filing_id)))
    embedding = set(session.scalars(
        select(ChunkEmbedding.model_name)
        .where(ChunkEmbedding.chunk_id.in_(chunk_ids)).distinct()).all())
    return sentiment, embedding


def is_filing_analyzed(session: Session, filing_id: int, sentiment_model: str,
                       embedding_model: str) -> bool:
    """Başvuru aynı duygu ve gömme modeliyle analiz edildiyse True (yeniden analiz atlanır).

    Bölüm bulunamayan (kayıt üretmeyen) analiz edilmiş başvurular da atlanır: bölüm ayıklama
    modelden bağımsızdır.
    """
    row = session.get(Filing, filing_id)
    if row is None or not row.analyzed:
        return False
    sentiment, embedding = filing_analysis_models(session, filing_id)
    return sentiment <= {sentiment_model} and embedding <= {embedding_model}


def delete_filing_analysis(session: Session, filing_id: int) -> None:
    """Başvurunun bölüm / parça / gömme / duygu kayıtlarını siler (commit etmez).

    Yabancı anahtar zorlamasından bağımsız olsun diye alt tablolardan başlayarak açık DELETE.
    synchronize_session="fetch": silinen satırların nesneleri oturumdan da çıkarılır; aksi
    halde aynı oturumda yeniden yazarken (SQLite kimlikleri yeniden kullanabilir) eski nesne
    ile yeni nesne aynı kimliğe çakışır.
    """
    opts = {"synchronize_session": "fetch"}
    section_ids = _section_ids(filing_id)
    chunk_ids = select(TextChunk.id).where(TextChunk.section_id.in_(section_ids))
    session.execute(delete(ChunkEmbedding).where(ChunkEmbedding.chunk_id.in_(chunk_ids)),
                    execution_options=opts)
    session.execute(delete(TextChunk).where(TextChunk.section_id.in_(section_ids)),
                    execution_options=opts)
    session.execute(delete(SentimentResult).where(SentimentResult.section_id.in_(section_ids)),
                    execution_options=opts)
    session.execute(delete(FilingSection).where(FilingSection.filing_id == filing_id),
                    execution_options=opts)


def save_analysis_document(session: Session, filing_id: int, analysis: dict,
                           document: dict | None = None) -> dict:
    """analyze.analyze_document çıktısını yazar; eski analiz kayıtları önce silinir.

    document: ``{"local_path", "sha256", "size_bytes"}`` (filing_document upsert).
    Dönüş: ``{"sections": [kodlar], "sentences": n, "chunks": n}``.
    """
    filing = session.get(Filing, filing_id)
    if filing is None:
        raise ValueError(f"Başvuru bulunamadı: {filing_id}")
    delete_filing_analysis(session, filing_id)

    sentiment_model = analysis["sentiment_model"]
    embedding_model = analysis["embedding_model"]
    dim = int(analysis["embedding_dim"])
    n_sentences = n_chunks = 0
    codes: list[str] = []
    for sec in analysis.get("sections") or []:
        section = FilingSection(
            filing_id=filing_id, item_code=sec["item_code"], title=sec.get("title"),
            text=sec["text"], char_start=sec.get("char_start"), char_end=sec.get("char_end"),
            word_count=sec.get("word_count"))
        session.add(section)
        session.flush()  # section.id
        codes.append(sec["item_code"])
        session.add_all([
            SentimentResult(section_id=section.id, sentence_index=int(s["index"]),
                            sentence=s["sentence"], label=s["label"], score=float(s["score"]),
                            model_name=sentiment_model)
            for s in sec.get("sentences") or []])
        n_sentences += len(sec.get("sentences") or [])
        pairs = []
        for ch in sec.get("chunks") or []:
            chunk = TextChunk(section_id=section.id, chunk_index=int(ch["index"]),
                              text=ch["text"], word_count=ch.get("word_count"))
            session.add(chunk)
            pairs.append((chunk, ch))
        session.flush()  # chunk.id
        session.add_all([
            ChunkEmbedding(chunk_id=chunk.id, model_name=embedding_model, dim=dim,
                           vector=to_bytes(ch["embedding"]))
            for chunk, ch in pairs])
        n_chunks += len(pairs)

    if document is not None:
        doc = session.scalar(select(FilingDocument).where(FilingDocument.filing_id == filing_id))
        if doc is None:
            doc = FilingDocument(filing_id=filing_id)
            session.add(doc)
        doc.local_path = document.get("local_path")
        doc.sha256 = document.get("sha256")
        doc.size_bytes = document.get("size_bytes")
        doc.downloaded_at = utcnow()
    filing.analyzed = True
    filing.analyzed_at = utcnow()  # NFR-04: view_cache damgası (aynı commit)
    session.commit()
    return {"sections": codes, "sentences": n_sentences, "chunks": n_chunks}


def clear_filing_analysis(session: Session, filing_id: int) -> None:
    """Başvurunun analiz kayıtlarını siler ve "analiz edilmedi" olarak işaretler (v1.8).

    Zorla yeniden analizde seçim dışında kalan eski analizler (eski ayıklayıcıyla üretilmiş
    olabilir) ton ve Soru-Cevap kaynaklarında görünmesin diye kullanılır.
    """
    filing = session.get(Filing, filing_id)
    if filing is None:
        return
    delete_filing_analysis(session, filing_id)
    filing.analyzed = False
    filing.analyzed_at = utcnow()  # view_cache damgası değişsin
    session.commit()


def delete_risk_comparisons(session: Session, company_id: int) -> None:
    """Şirketin tüm risk karşılaştırmalarını siler (v1.8: yeniden analizde 1A yoksa bayat fark
    gösterilmesin)."""
    opts = {"synchronize_session": "fetch"}
    ids = select(RiskComparison.id).where(RiskComparison.company_id == company_id)
    session.execute(delete(RiskChange).where(RiskChange.comparison_id.in_(ids)),
                    execution_options=opts)
    session.execute(delete(RiskComparison).where(RiskComparison.company_id == company_id),
                    execution_options=opts)
    session.commit()


def load_section_text(session: Session, filing_id: int, item_code: str) -> str | None:
    return session.scalar(select(FilingSection.text).where(
        FilingSection.filing_id == filing_id, FilingSection.item_code == item_code))


def load_sentiment_sections(session: Session, company_id: int) -> list[dict]:
    """Analiz edilmiş başvuruların bölümleri ve cümle duyguları (views.sentiment_view girdisi).

    Öğe: ``{"filing", "item_code", "title", "char_start", "model", "sentences":
    [{"index", "sentence", "label", "score"}]}``; başvuru tarihine göre eskiden yeniye.
    """
    rows = session.execute(
        select(FilingSection, Filing).join(Filing, Filing.id == FilingSection.filing_id)
        .where(Filing.company_id == company_id, Filing.analyzed.is_(True))
        .order_by(Filing.filing_date, Filing.accession_no, FilingSection.char_start)
    ).all()
    if not rows:
        return []
    by_section: dict[int, list[SentimentResult]] = {}
    section_ids = [section.id for section, _ in rows]
    for start in range(0, len(section_ids), 500):
        batch = section_ids[start:start + 500]
        for r in session.scalars(select(SentimentResult)
                                 .where(SentimentResult.section_id.in_(batch))
                                 .order_by(SentimentResult.section_id,
                                           SentimentResult.sentence_index)):
            by_section.setdefault(r.section_id, []).append(r)
    out = []
    for section, filing in rows:
        results = by_section.get(section.id, [])
        out.append({
            "filing": filing_dict(filing),
            "item_code": section.item_code,
            "title": section.title or SECTION_TITLES.get(section.item_code, section.item_code),
            "char_start": section.char_start or 0,
            "model": results[0].model_name if results else None,
            "sentences": [{"index": r.sentence_index, "sentence": r.sentence, "label": r.label,
                           "score": float(r.score)} for r in results],
        })
    return out


def sentiment_version(session: Session, company_id: int) -> tuple:
    """NFR-04: ``load_sentiment_sections`` bölüm / cümle verisinin ucuz sürüm damgası
    (view_cache anahtarı).

    Analiz edilmiş başvuruların bölüm ve cümle duygusu kayıtlarının sayısı / en büyük kimliği,
    en son ``Filing.analyzed_at`` ve şirketin ``analysis_updated_at`` alanından oluşur. Bölüm
    veya duygu eklenince, silinince ya da bir başvuru (aynı kimliklerle bile) yeniden analiz
    edilince değişir; ``analyzed_at`` analiz kayıtlarıyla aynı commit'te yazılır. Başka süreçteki
    (refresh CLI) yazımları da görür. Başvuru meta verisi (form, tarih, url) damgaya girmez:
    view_cache onu her istekte ``analyzed_filings`` ile taze okur.
    """
    sections = session.execute(
        select(func.count(FilingSection.id), func.max(FilingSection.id))
        .join(Filing, Filing.id == FilingSection.filing_id)
        .where(Filing.company_id == company_id, Filing.analyzed.is_(True))).one()
    results = session.execute(
        select(func.count(SentimentResult.id), func.max(SentimentResult.id))
        .join(FilingSection, FilingSection.id == SentimentResult.section_id)
        .join(Filing, Filing.id == FilingSection.filing_id)
        .where(Filing.company_id == company_id, Filing.analyzed.is_(True))).one()
    filings = session.execute(
        select(func.count(Filing.id), func.max(Filing.analyzed_at))
        .where(Filing.company_id == company_id, Filing.analyzed.is_(True))).one()
    analyzed_at = session.scalar(select(Company.analysis_updated_at)
                                 .where(Company.id == company_id))
    return (tuple(sections), tuple(results), tuple(filings), analyzed_at)


def analyzed_filings(session: Session, company_id: int) -> dict[int, dict]:
    """Şirketin analiz edilmiş başvuruları: ``{filing_id: filing_dict}`` (view_cache her istekte
    önbellekteki bölümlere taze başvuru meta verisini bu sözlükle ekler; NFR-06)."""
    rows = session.scalars(select(Filing).where(Filing.company_id == company_id,
                                                Filing.analyzed.is_(True)))
    return {row.id: filing_dict(row) for row in rows}


def load_sentence_predictions(session: Session, company_id: int,
                              model_name: str) -> dict[str, dict]:
    """Şirketin `model_name` ile kaydedilmiş cümle duyguları: normalize metin → {label, score}.

    analyze.predict_with_cache için önbellek: aynı model + aynı metin = aynı sonuç, bu yüzden
    yeni (veya --force ile yeniden) analiz edilen başvurularda tekrar eden cümleler modele
    gönderilmez. Yalnızca bu modelin satırları okunur; farklı model adları karışmaz.
    """
    stmt = (select(SentimentResult.sentence, SentimentResult.label, SentimentResult.score)
            .join(FilingSection, FilingSection.id == SentimentResult.section_id)
            .join(Filing, Filing.id == FilingSection.filing_id)
            .where(Filing.company_id == company_id, SentimentResult.model_name == model_name)
            .order_by(SentimentResult.id))
    out: dict[str, dict] = {}
    for sentence, label, score in session.execute(stmt):
        key = normalize_sentence(sentence or "")
        if key and key not in out and label in LABELS and score is not None:
            out[key] = {"label": label, "score": float(score)}
    return out


def load_company_sentences(session: Session, company_id: int) -> list[str]:
    """Şirketin kayıtlı tüm (farklı) duygu cümleleri, kayıt sırasıyla (bench_sentiment)."""
    stmt = (select(SentimentResult.sentence)
            .join(FilingSection, FilingSection.id == SentimentResult.section_id)
            .join(Filing, Filing.id == FilingSection.filing_id)
            .where(Filing.company_id == company_id)
            .order_by(SentimentResult.id))
    seen: set[str] = set()
    out: list[str] = []
    for sentence in session.scalars(stmt):
        key = normalize_sentence(sentence or "")
        if key and key not in seen:
            seen.add(key)
            out.append(sentence)
    return out


def count_chunks_other_models(session: Session, company_id: int, embedding_model: str) -> int:
    """Şirketin `embedding_model` DIŞINDAKİ modellerle gömülmüş parça sayısı (K4: /ask'ta
    "farklı gömme modeli, yeniden analiz edin" uyarısı için)."""
    return int(session.scalar(
        select(func.count()).select_from(ChunkEmbedding)
        .join(TextChunk, TextChunk.id == ChunkEmbedding.chunk_id)
        .join(FilingSection, FilingSection.id == TextChunk.section_id)
        .join(Filing, Filing.id == FilingSection.filing_id)
        .where(Filing.company_id == company_id, ChunkEmbedding.model_name != embedding_model)
    ) or 0)


def load_chunks_for_rag(session: Session, company_id: int, embedding_model: str) -> list[dict]:
    """rag.answer_question parçaları — yalnızca `embedding_model` ile gömülenler (başka
    modelin vektörleri aynı uzayda değildir)."""
    rows = session.execute(
        select(TextChunk, ChunkEmbedding, FilingSection, Filing)
        .join(ChunkEmbedding, ChunkEmbedding.chunk_id == TextChunk.id)
        .join(FilingSection, FilingSection.id == TextChunk.section_id)
        .join(Filing, Filing.id == FilingSection.filing_id)
        .where(Filing.company_id == company_id, ChunkEmbedding.model_name == embedding_model)
        .order_by(Filing.filing_date, FilingSection.char_start, TextChunk.chunk_index)
    ).all()
    out = []
    for chunk, emb, section, filing in rows:
        out.append({
            "chunk_id": chunk.id,
            "text": chunk.text,
            "embedding": matrix_from_bytes(emb.vector, emb.dim),
            "section": section.item_code,
            "section_title": section.title or SECTION_TITLES.get(section.item_code),
            "form": filing.form,
            "filing_date": filing.filing_date.isoformat() if filing.filing_date else None,
            # v1.13: `searched.documents[].report_date` (bilinmiyorsa None)
            "report_date": filing.report_date.isoformat() if filing.report_date else None,
            "accession_no": filing.accession_no,
            "url": filing.url,
        })
    return out


# --------------------------------------------------------------------------- risk ve skor


def save_risk_comparison(session: Session, company_id: int, old_filing_id: int,
                         new_filing_id: int, comparison: dict) -> int:
    """compare_risk_sections çıktısını yazar; aynı başvuru çiftinin eski kaydı silinir."""
    opts = {"synchronize_session": "fetch"}
    old_ids = select(RiskComparison.id).where(
        RiskComparison.company_id == company_id,
        RiskComparison.old_filing_id == old_filing_id,
        RiskComparison.new_filing_id == new_filing_id)
    session.execute(delete(RiskChange).where(RiskChange.comparison_id.in_(old_ids)),
                    execution_options=opts)
    session.execute(delete(RiskComparison).where(RiskComparison.id.in_(old_ids)),
                    execution_options=opts)
    counts = comparison.get("counts") or {}
    row = RiskComparison(
        company_id=company_id, old_filing_id=old_filing_id, new_filing_id=new_filing_id,
        added=int(counts.get("added") or 0), removed=int(counts.get("removed") or 0),
        modified=int(counts.get("modified") or 0), unchanged=int(counts.get("unchanged") or 0),
        created_at=utcnow())
    session.add(row)
    session.flush()
    session.add_all([
        RiskChange(comparison_id=row.id, position=i, change_type=c["change_type"],
                   old_text=c.get("old_text"), new_text=c.get("new_text"),
                   similarity=float(c["similarity"]) if c.get("similarity") is not None
                   else None)
        for i, c in enumerate(comparison.get("changes") or [])])
    session.commit()
    return row.id


def load_risk(session: Session, company_id: int) -> dict | None:
    """En son risk karşılaştırması: {old_filing, new_filing, counts, changes} veya None."""
    row = session.scalar(select(RiskComparison).where(RiskComparison.company_id == company_id)
                         .order_by(RiskComparison.created_at.desc(), RiskComparison.id.desc())
                         .limit(1))
    if row is None:
        return None
    changes = session.scalars(select(RiskChange).where(RiskChange.comparison_id == row.id)
                              .order_by(RiskChange.position, RiskChange.id)).all()
    return {
        "id": row.id,
        "old_filing": get_filing(session, row.old_filing_id),
        "new_filing": get_filing(session, row.new_filing_id),
        "counts": {"added": row.added, "removed": row.removed, "modified": row.modified,
                   "unchanged": row.unchanged},
        "changes": [{"change_type": c.change_type, "old_text": c.old_text,
                     "new_text": c.new_text, "similarity": c.similarity} for c in changes],
        "created_at": row.created_at,
    }


def save_score(session: Session, company_id: int, score: dict) -> int:
    """compute_score çıktısının anlık görüntüsünü yazar (payload JSON)."""
    as_of = score.get("as_of_period")
    if isinstance(as_of, str):
        as_of = date.fromisoformat(as_of[:10])
    row = CompanyScore(company_id=company_id, as_of_period=as_of,
                       total=float(score["total"]) if score.get("total") is not None else None,
                       band=score.get("band"),
                       weights_version=score.get("weights_version") or WEIGHTS_VERSION,
                       payload=dumps(score), created_at=utcnow())
    session.add(row)
    session.commit()
    return row.id


def load_latest_score(session: Session, company_id: int) -> dict | None:
    row = session.scalar(select(CompanyScore).where(CompanyScore.company_id == company_id)
                         .order_by(CompanyScore.created_at.desc(), CompanyScore.id.desc())
                         .limit(1))
    if row is None:
        return None
    payload = loads(row.payload, {}) or {}
    payload.setdefault("total", row.total)
    payload.setdefault("band", row.band)
    payload.setdefault("as_of_period", row.as_of_period)
    payload.setdefault("weights_version", row.weights_version)
    # v1.12: skorun hesaplandığı an (kayıt zamanı, saat dilimsiz UTC).
    payload.setdefault("computed_at", row.created_at)
    return payload


# --------------------------------------------------------------------------- soru-cevap kaydı


def log_qa(session: Session, company_id: int, question: str, result: dict) -> int:
    row = QALog(company_id=company_id, question=question, answer=str(result.get("answer", "")),
                mode=str(result.get("mode", "")), model=result.get("model"),
                source_chunk_ids=dumps([s.get("chunk_id") for s in result.get("sources") or []]),
                latency_ms=int(result.get("latency_ms") or 0), created_at=utcnow())
    session.add(row)
    session.commit()
    return row.id


# --------------------------------------------------------------------------- işler


def job_dict(row: IngestionJob) -> dict:
    return {
        "id": row.id,
        "ticker": row.ticker,
        "status": row.status,
        "stage": row.stage,  # v1.13; sütundan önce oluşturulmuş işlerde None
        # v1.13 iç alan: girilen aşamalar (giriş sırasıyla); sütundan önceki işlerde None.
        "stages_reached": [x for x in row.stages_reached.split(",") if x]
        if row.stages_reached is not None else None,
        "step": row.step,
        "progress": float(row.progress or 0.0),
        "error": row.error,
        # v1.14: makine tarafından okunan hata türü ve ayrıntısı; diğer hatalarda / eski işte None
        "error_code": row.error_code,
        "error_info": _job_error_info(row.error_info),
        "request_count": int(row.request_count or 0),
        "analyze": bool(row.analyze),
        "warnings": loads(row.warnings, []) or [],
        "created_at": row.created_at,
        "started_at": row.started_at,
        "finished_at": row.finished_at,
        "updated_at": row.updated_at,
    }


def _job_error_info(text: str | None) -> dict | None:
    """``error_info`` JSON metni → dict; boş, bozuk veya nesne olmayan değer None."""
    value = loads(text, None)
    return value if isinstance(value, dict) else None


def create_job(session: Session, ticker: str, analyze: bool = True) -> dict:
    now = utcnow()
    row = IngestionJob(ticker=ticker.upper(), status="queued", stage="queued",
                       stages_reached="queued", step="Sırada", progress=0.0,
                       request_count=0, analyze=analyze, created_at=now, updated_at=now)
    session.add(row)
    session.commit()
    return job_dict(row)


_JOB_FIELDS = {"status", "stage", "step", "progress", "error", "error_code", "error_info",
               "request_count", "started_at", "finished_at"}


def claim_job(session: Session, job_id: int) -> bool:
    """O2: kuyruktaki işi atomik olarak "running" yapar (UPDATE ... WHERE status='queued').
    İş artık kuyrukta değilse (eskime ile hata sayıldı, başka süreç başlattı) False."""
    from sqlalchemy import update

    now = utcnow()
    result = session.execute(
        update(IngestionJob).where(IngestionJob.id == job_id,
                                   IngestionJob.status == "queued")
        .values(status="running", started_at=now, updated_at=now))
    session.commit()
    return bool(result.rowcount)


def update_job(session: Session, job_id: int, **fields) -> dict | None:
    """İş alanlarını günceller ve commit eder (ilerleme başka oturumlardan görünsün)."""
    row = session.get(IngestionJob, job_id)
    if row is None:
        return None
    unknown = set(fields) - _JOB_FIELDS
    if unknown:
        raise ValueError(f"Bilinmeyen iş alanı: {sorted(unknown)}")
    for key, value in fields.items():
        if key in ("request_count", "progress"):
            if value is None:
                continue
            value = min(1.0, max(0.0, float(value))) if key == "progress" else int(value)
        elif key == "error_info" and value is not None and not isinstance(value, str):
            value = dumps(value)  # v1.14: dict → JSON metni
        setattr(row, key, value)
        if key == "stage" and value and row.stages_reached is not None:
            # v1.13: girilen aşamalar `stages_reached`'te birikir (skipped_stages için). Sütundan
            # önce oluşturulmuş işte (NULL) birikim yapılmaz: baştaki aşamalar bilinmediği için
            # yanlış "atlandı" listesi çıkardı (2. inceleme Y2); skipped_stages [] kalır.
            reached = [x for x in row.stages_reached.split(",") if x]
            if value not in reached:
                row.stages_reached = ",".join([*reached, str(value)])
    if row.status == "running" and row.started_at is None:
        row.started_at = utcnow()
    row.updated_at = utcnow()  # canlılık işareti (bkz. find_running_job)
    if row.status not in ACTIVE_JOB_STATUSES:
        _release_job_lock(session, row.id)
    session.commit()
    return job_dict(row)


def abandon_queued_jobs(session: Session, job_ids: Iterable[int],
                        error: str = SHUTDOWN_JOB_ERROR) -> list[int]:
    """B3: hâlâ kuyruktaki (queued) işleri hata olarak kapatır ve şirket kilitlerini siler;
    kapatılan iş kimliklerini döndürür.

    Sunucu kapanırken iptal edilen kuyruk işi veritabanında "queued" kalırsa, aynı şirket için
    yeni iş STALE_QUEUED_AFTER (6 sa) boyunca açılamaz ve arayüz ölü işi izler. Yalnızca
    status='queued' satırlar değişir: bu arada başka süreçte başlamış (running) veya bitmiş iş
    etkilenmez.
    """
    ids = sorted({int(i) for i in job_ids})
    if not ids:
        return []
    now = utcnow()
    rows = session.scalars(select(IngestionJob).where(IngestionJob.id.in_(ids),
                                                      IngestionJob.status == "queued")).all()
    closed = []
    for row in rows:
        row.status = "error"
        row.error = error
        row.finished_at = now
        row.updated_at = now
        _release_job_lock(session, row.id)
        closed.append(row.id)
    session.commit()
    return closed


def add_job_warning(session: Session, job_id: int, message: str) -> None:
    """İşi durdurmayan adım hatasını işin uyarı listesine ekler."""
    row = session.get(IngestionJob, job_id)
    if row is None:
        return
    warnings = loads(row.warnings, []) or []
    warnings.append(message[:500])
    row.warnings = dumps(warnings[-50:])
    row.updated_at = utcnow()
    session.commit()


def get_job(session: Session, job_id: int) -> dict | None:
    row = session.get(IngestionJob, job_id)
    return job_dict(row) if row is not None else None


def job_tickers(session: Session, ticker: str, aliases: Iterable[str] = ()) -> list[str]:
    """Aynı şirketi (CIK) gösteren ticker'lar: verilen ticker, ``aliases`` (ör. SEC ticker
    listesinde aynı CIK'li olanlar) ve veritabanındaki şirketin bilinen ticker'ları."""
    out: list[str] = []
    for t in [ticker, *aliases]:
        t = str(t or "").strip().upper()
        if t and t not in out:
            out.append(t)
    for t in list(out):
        row = get_company_row(session, t)
        if row is not None:
            for alias in company_tickers(row):
                if alias not in out:
                    out.append(alias)
    return out


def _close_if_stale(session: Session, row: IngestionJob, now: datetime) -> bool:
    """Ölü işi (STALE_JOB_AFTER / STALE_QUEUED_AFTER aşılmış) hata olarak kapatır, kilidini siler."""
    last = row.updated_at or row.started_at or row.created_at
    limit = STALE_JOB_AFTER if row.status == "running" else STALE_QUEUED_AFTER
    if last is None or now - last <= limit:
        return False
    row.status = "error"
    row.error = STALE_JOB_ERROR
    row.finished_at = now
    _release_job_lock(session, row.id)
    session.commit()
    return True


def find_running_job(session: Session, ticker: str, now: datetime | None = None, *,
                     aliases: Iterable[str] = ()) -> dict | None:
    """Aynı şirket için kuyrukta / çalışan iş. Eşleşme ticker'a göre değil şirkete göredir:
    aynı CIK'in diğer ticker'larıyla (``job_tickers``) başlatılmış işler de bulunur (K3).

    STALE_JOB_AFTER boyunca ilerleme yazmamış iş (ör. sunucu yeniden başlatıldı) hata olarak
    kapatılır ve yok sayılır."""
    now = now or utcnow()
    tickers = job_tickers(session, ticker, aliases)
    rows = session.scalars(
        select(IngestionJob).where(IngestionJob.ticker.in_(tickers),
                                   IngestionJob.status.in_(ACTIVE_JOB_STATUSES))
        .order_by(IngestionJob.id.desc())).all()
    found = None
    for row in rows:
        if _close_if_stale(session, row, now):
            continue
        if found is None:
            found = job_dict(row)
    return found


# --------------------------------------------------------------------------- atomik iş açma


class JobBusyError(ValueError):
    """Aynı şirket için başka bir süreç iş açıyor (API 409; mesaj kullanıcıya gösterilebilir)."""


def _release_job_lock(session: Session, job_id: int) -> None:
    """İşe ait şirket kilidini siler (commit etmez)."""
    session.execute(delete(JobLock).where(JobLock.job_id == job_id),
                    execution_options={"synchronize_session": False})


def job_lock_key(session: Session, ticker: str, aliases: Iterable[str] = (),
                 cik: str | None = None) -> str:
    """Şirket kilidi anahtarı: CIK biliniyorsa (parametre, ticker haritası veya kayıtlı şirket)
    "cik:<10 hane>" (GOOG/GOOGL aynı kilit); değilse "t:<TICKER>"."""
    if cik:
        try:
            return f"cik:{pad_cik(cik)}"
        except ValueError:
            pass
    digits = ticker.strip().upper().removeprefix("CIK")
    if digits.isdigit() and len(digits) <= 10:  # ticker yerine CIK verilmiş
        return f"cik:{pad_cik(digits)}"
    for t in job_tickers(session, ticker, aliases):
        row = get_company_row(session, t)
        if row is not None:
            return f"cik:{row.cik}"
    return f"t:{ticker.strip().upper()}"[:32]


def create_job_if_idle(session: Session, ticker: str, analyze: bool = True, *,
                       aliases: Iterable[str] = (), now: datetime | None = None,
                       cik: str | None = None) -> tuple[dict, bool]:
    """Aynı şirket için etkin iş yoksa yeni iş açar; varsa onu döndürür → (iş, yeni_mi).

    Süreçler arası atomiktir (SEC-16 madde 3): ``job_lock`` birincil anahtarına INSERT yalnızca
    bir süreçte başarılı olur. API, ``finsight.refresh`` CLI ve otomatik yenileyici bu yolu
    kullanır. Ölü (STALE_JOB_AFTER) veya bitmiş işe ait artık kilit temizlenip bir kez yeniden
    denenir.
    """
    key = job_lock_key(session, ticker, aliases, cik)
    for _attempt in range(2):
        running = find_running_job(session, ticker, now, aliases=aliases)
        if running is not None:
            return running, False
        stamp = utcnow()
        lock = JobLock(key=key, job_id=None, created_at=stamp)
        session.add(lock)
        try:
            session.flush()
        except IntegrityError:
            session.rollback()
            existing = session.get(JobLock, key)
            job = session.get(IngestionJob, existing.job_id) \
                if existing is not None and existing.job_id is not None else None
            if job is not None and job.status in ACTIVE_JOB_STATUSES:
                if _close_if_stale(session, job, now or utcnow()):
                    session.expunge(existing)  # başka ticker'la açılmış ölü iş (GOOG / GOOGL):
                    continue                   # kilit satırı silindi, yeniden denenir
                return job_dict(job), False
            fresh_lock = existing is not None and existing.job_id is None and \
                (now or utcnow()) - (existing.created_at or stamp) < timedelta(minutes=1)
            if fresh_lock:
                # Başka süreç kilidi aldı ve işi oluşturmak üzere: onun işini bekleme yok,
                # "çalışan iş" olarak bulunamadıysa yeni iş açılmaz.
                raise JobBusyError("Bu şirket için başka bir süreç iş başlatıyor; "
                                   "biraz sonra tekrar deneyin.") from None
            if existing is not None:  # artık kilit (iş bitmiş / süreç ölmüş)
                session.delete(existing)
                session.commit()
            continue
        job = IngestionJob(ticker=ticker.upper(), status="queued", stage="queued",
                           stages_reached="queued", step="Sırada", progress=0.0,
                           request_count=0, analyze=analyze, created_at=stamp,
                           updated_at=stamp)
        session.add(job)
        session.flush()
        lock.job_id = job.id
        session.commit()
        return job_dict(job), True
    raise JobBusyError("İş kilidi alınamadı; biraz sonra tekrar deneyin.")
