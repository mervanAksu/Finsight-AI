"""FinSight AI demo / sunum sunucusu (yalnızca standart kütüphane).

- `frontend/dist/` klasörünü `/` altından sunar (derlenmiş arayüz).
- `/api/*` uç noktalarını `frontend/mock/*.json` içindeki KURGUSAL verilerle yanıtlar.
  Yanıt şekilleri `docs/api-contract.md` ile birebir aynıdır.
- Gerçek backend'e, SEC'e veya bir LLM'e bağlanmaz; ağ erişimi gerektirmez.

Kullanım:
    python3 frontend/scripts/mock_server.py            # http://127.0.0.1:8765
    python3 frontend/scripts/mock_server.py 9000 --latency 300
    python3 frontend/scripts/mock_server.py 8765 --empty   # hiç işlenmiş şirket yok (boş ana sayfa)

Şirket durumları (gerçek backend'deki gibi):
- full: finansal veri + metin analizi (EXMP, HRBR, NVLT).
- fin:  yalnızca finansal veri; `/overview` → `analyzed: false` (QNTA). Şirket başlığındaki
        "Metin analizini çalıştır" ile ~9 sn'lik iş sonunda full olur.
- none: hiç işlenmemiş; şirket uçları 404 döner (CDRW, LMNR, ORVB, PLSD, EXMR).
        CDRW için iş başarıyla biter; LMNR, ORVB, PLSD, EXMR için örnek veri yoktur ve iş
        hata ile biter (şirket kaydı oluşur ama verisi boş kalır: "empty").

Tazelik (Aşama 4, `GET /api/companies/{t}/freshness`): EXMP, QNTA, CDRW güncel (`stale: false`);
HRBR'de analizden sonra yayımlanmış bir 10-Q var (`stale: true`; bu başvuru "Güncelle" ile iş
bitene kadar başvuru listelerinde görünmez); NVLT'de SEC'e ulaşılamamış gibi davranılır
(`stale: null`, `error`). `--no-freshness`: uç nokta yokmuş gibi 404 (eski sunucu). Not: demo
sunucusunda güncelleme yalnızca tazelik durumunu ve başvuru listesini değiştirir; skor ve
oranlar aynı kalır.

v1.5 sınır ve güvenlik yanıtları (`--reject`, virgülle birden fazla): `ingest-429` (iş
kapasitesi dolu, Retry-After 30), `ingest-503` (veritabanı meşgul, Retry-After 5), `ask-429`
(dakikalık soru sınırı, Retry-After 42), `post-403` (başka siteden istek; tüm POST'lar).
Metinler backend `api.py` ile aynıdır.

v1.8: `POST /ingest` gövdesinde `{"analyze": true, "force": true}` kabul edilir (zorla yeniden
analiz; iş adımları gerçek backend'deki gibi aynıdır). `analyze: false` iken
`force` yok sayılır. Çalışan iş varsa onun kimliği döner.

v1.12 (Model C): EXMP, HRBR, QNTA ve CDRW skorları v3 biçimindedir (5 finansal bileşen, toplam
ağırlık 85, `computed_at`, `validation`, `text_view`, `reliability.checks`; EXMP'de bir kontrol
`not_evaluated`, HRBR'de ton yedek sözlük modeliyle ölçülmüş, QNTA yalnızca finansal veriyle
`text_view.status = "unavailable"`). NVLT eski (v2.x, 7 bileşenli) kayıt örneğidir: `text_view: null`,
`validation.applies: false`, `reliability.checks` yok. `/companies` `last_periodic_filing_date`
döner. `--no-score NVLT,…`: analiz edilmiş ama toplam skoru üretilmemiş şirket ("Skor yok").

Soru-Cevap: soruda "bulunamadı"/"kripto"/"crypto" → `not_found`, "alıntı" → `extractive`, "gömme" →
`warning` alanı; "almalı mıyım" gibi tavsiye soruları → `advice_refused: true` ve cevabın başında
sabit ret cümlesi. Metin analizi yapılmamış şirkette her soru `not_found` döner.
v1.13: her /ask yanıtında `searched` (aranan bölümler / belgeler; metin analizi yoksa veya "gömme"
sorusunda boş kapsam); bulunamadı cümlesi kapsamlıdır. /jobs yanıtında `stage` (queued → sec_fetch →
financials → documents → text_analysis → risk → score → done; analyze=false işte metin aşamaları
atlanır; LMNR / ORVB / PLSD / EXMR işi `sec_fetch` aşamasında hata ile biter). İş yanıtında
`analyze` ve `skipped_stages` (yalnızca done iken; analiz edilmemiş şirkette analyze=false işi
`score`'a da girmez). Parça yoksa bulunamadı yerine "aranabilecek ... metin yok" cümlesi.
v1.15: her /ask yanıtında `absence_claim`; soruda "temettü"/"dividend" → LLM cevabının sonuna
atıfsız bir yokluk cümlesi eklenir ve `absence_claim: true` (diğer yanıtlarda `false`).
v1.16 (sermaye yapısı bağlamı): `reliability.context` ve 11. kontrol `capital_return_low_equity`.
EXMP tetiklenmiş (bilgi uyarısı, `level`'e katılmaz), HRBR temiz, QNTA değerlendirilemedi (yeni
kalemler çekilmemiş: iki gösterge `None` + neden). CDRW eski kayıt: `context` yok, 10 kontrol.
Ortam değişkeni `FINSIGHT_MOCK_CAPITAL="EXMP=financial,HRBR=negative_equity,QNTA=no_sic"` kapsam dışı
(finansal sektör SIC 6020, özkaynak ≤ 0) ve sektör kodu yok senaryolarını verir.
Senaryolar: `--job-analyze-false CDRW` ("atlandı" listesi), `--queued-error CDRW` (kuyrukta hata).
v1.14 (yabancı özel ihraççı): kurgusal FMSC (20-F + 6-K), MPLR (40-F + 6-K) ve KSTL (yalnızca 6-K)
arama listesindedir; işleri `sec_fetch` aşamasında `status: "error"`, `error_code: "foreign_filer"`
ve `error_info` ile biter, şirket kaydı oluşmaz. `--foreign-filer LMNR,…`: listedeki başka bir
şirketi de 20-F + 6-K veren yabancı ihraççı gibi bitirir. Diğer işlerde `error_code`/`error_info` null.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import mimetypes
import os
import re
import threading
import time
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
MOCK_DIR = ROOT / "mock"
DIST_DIR = ROOT / "dist"
JOB_SECONDS = 9.0


def _load() -> tuple[dict, dict]:
    meta = json.loads((MOCK_DIR / "meta.json").read_text(encoding="utf-8"))
    companies: dict[str, dict] = {}
    for path in sorted(MOCK_DIR.glob("*.json")):
        if path.stem == "meta":
            continue
        companies[path.stem.upper()] = json.loads(path.read_text(encoding="utf-8"))
    return meta, companies


META, DATA = _load()
DISCLAIMER = META["disclaimer"]
STATE_LOCK = threading.RLock()
# Şirket durumu: "full" | "fin" | "empty" | "none" (bkz. modül açıklaması)
STATE: dict[str, str] = {c["ticker"]: c["state"] for c in META["search_index"]}
JOBS: dict[int, dict] = {}
NEXT_JOB = [1]
TICKER_RE = re.compile(r"^[A-Za-z0-9.\-]{1,10}$")  # backend api.TICKER_RE ile aynı
EMPTY_SCORE = {"total": None, "band": None, "as_of_period": None, "basis": None, "as_of_filing": None,
               "data_through": None, "weights_version": "v1-2026-11", "method_version": "v2-2026-11-ttm",
               "components": [], "missing_components": [], "explanation": None}
# "Güncelle" (POST /ingest) ile tamamlanmış tazelik güncellemeleri
REFRESHED: set[str] = set()

# Yatırım tavsiyesi niyeti (backend rag._ADVICE_QUESTION'ın sadeleştirilmiş kopyası)
_ADVICE_PATTERNS = (
    r"(?:al|sat|tut)mal[ıi]\s*m[ıi]y[ıi](?:m|z)",
    r"(?:al[ıi]n|sat[ıi]l|tutul)(?:[ıi]r|mal[ıi])\s*m[ıi]",
    r"yat[ıi]r[ıi]m\s+yap(?:mal[ıi]|[ıi]l[ıi]r|ay[ıi]m|s[ıi]n|al[ıi]m|mak\s+mant[ıi]kl[ıi])",
    r"\b(?:al|sat|tut)ay[ıi]m\s+m[ıi]",
    r"\bhedef\s+fiyat",
    r"yat[ıi]r[ıi]m\s+tavsiye",
    (r"\b(?:should|shall|would|could|do|must|can)\s+(?:i|we|you|one)\s+(?:still\s+|now\s+)?"
     r"(?:buy|sell|hold|invest|short)\b"),
    r"\b(?:price\s+target|target\s+price)\b",
    r"\bworth\s+(?:buying|investing|selling)\b",
)
ADVICE_RE = re.compile("|".join(_ADVICE_PATTERNS), re.IGNORECASE)


def state_of(ticker: str) -> str:
    with STATE_LOCK:
        return STATE.get(ticker, "none")


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# v1.13: iş aşamaları (/jobs/{id}.stage) ve her aşamadaki step metni (backend jobs.py sırası).
ANALYZE_PLAN = (
    ("sec_fetch", "Şirket bilgileri alınıyor (submissions)"),
    ("sec_fetch", "XBRL finansal verileri çekiliyor (companyfacts)"),
    ("financials", "Finansal veriler kaydediliyor; oranlar hesaplanıyor"),
    ("documents", "10-K belgeleri indiriliyor"),
    ("text_analysis", "Bölümler ayıklanıyor (Item 1A, Item 7)"),
    ("text_analysis", "Duygu analizi (10-K 2025)"),
    ("text_analysis", "Gömme vektörleri oluşturuluyor"),
    ("risk", "Risk bölümleri karşılaştırılıyor"),
    ("score", "Skor hesaplanıyor"),
)
# analyze=false: documents, text_analysis, risk atlanır; şirket analiz edilmemişse score da.
FINANCIAL_PLAN = (
    ("sec_fetch", "Şirket bilgileri alınıyor (submissions)"),
    ("sec_fetch", "XBRL finansal verileri çekiliyor (companyfacts)"),
    ("financials", "Finansal veriler kaydediliyor; oranlar hesaplanıyor"),
    ("score", "Skor hesaplanıyor"),
)
PLAN_STAGES = ("sec_fetch", "financials", "documents", "text_analysis", "risk", "score")
# Senaryo bayrakları (main): --job-analyze-false, --queued-error
JOB_ANALYZE_FALSE: set[str] = set()
QUEUED_ERROR: set[str] = set()
# v1.14: yabancı özel ihraççılar (kurgusal); ticker → (annual_form, forms)
FOREIGN_FILERS: dict[str, tuple[str | None, list[str]]] = {
    "FMSC": ("20-F", ["20-F", "6-K"]),
    "MPLR": ("40-F", ["40-F", "6-K"]),
    "KSTL": (None, ["6-K"]),
}
FOREIGN_INDEX = [
    {"ticker": "FMSC", "cik": "0009990011", "name": "FORMOSA CHIP FOUNDRY CO LTD", "state": "none"},
    {"ticker": "MPLR", "cik": "0009990012", "name": "MAPLE RIDGE RESOURCES LTD", "state": "none"},
    {"ticker": "KSTL", "cik": "0009990013", "name": "KESTREL HOLDINGS PLC", "state": "none"},
]
SHUTDOWN_JOB_ERROR = "Sunucu kapatıldığı için iş başlamadan iptal edildi; tekrar başlatın."


def job_plan(job: dict) -> tuple:
    if job["analyze"]:
        return ANALYZE_PLAN
    return FINANCIAL_PLAN if job.get("was_full") else FINANCIAL_PLAN[:-1]


def foreign_filer_error(name: str, annual: str | None, forms: list[str]) -> str:
    """Backend'in Türkçe yedek `error` metni (sözleşme v1.14; yeni arayüz göstermez)."""
    if annual and "6-K" in forms:
        how = f"yıllık rapor {annual}, ara dönem ve olay bildirimleri 6-K"
    elif annual:
        how = f"yıllık rapor {annual}"
    else:
        how = "ara dönem ve olay bildirimleri 6-K"
    return (f"{name}, SEC'e yabancı özel ihraççı olarak rapor veriyor ({how}). FinSight yalnızca "
            "10-K, 10-Q ve 8-K veren şirketleri analiz edebiliyor.")


def job_view(job: dict) -> dict:
    """İşin anlık durumunu geçen süreye göre hesaplar (v1.13: `stage` dahil)."""
    elapsed = time.time() - job["t0"]
    ticker = job["ticker"]
    plan = job_plan(job)
    has_data = ticker in DATA
    view = {"id": job["id"], "ticker": ticker, "status": "running", "stage": None, "step": None,
            "progress": 0.0, "error": None, "started_at": job["started_at"], "finished_at": None,
            "request_count": 0, "warnings": [], "analyze": job["analyze"], "skipped_stages": [],
            "error_code": None, "error_info": None}
    if ticker in QUEUED_ERROR and elapsed >= 1.5:
        # Ö2: iş kuyruktayken kapatıldı (sunucu kapanışı); stage queued kalır
        job.setdefault("finished_at", now_iso())
        view.update(status="error", stage="queued", step="Sırada bekliyor", progress=0.0,
                    error=SHUTDOWN_JOB_ERROR, finished_at=job["finished_at"])
        return view
    if elapsed < 0.8 or ticker in QUEUED_ERROR:
        view.update(status="queued", stage="queued", step="Sırada bekliyor", progress=0.0)
        return view
    if ticker in FOREIGN_FILERS and elapsed >= 1.6:
        # v1.14: submissions taranınca yabancı özel ihraççı anlaşılır; companyfacts istenmez,
        # veritabanına hiçbir şey yazılmaz (STATE değişmez).
        annual, forms = FOREIGN_FILERS[ticker]
        rec = company_record(ticker) or {"cik": "", "name": ticker}
        job.setdefault("finished_at", now_iso())
        view.update(status="error", stage="sec_fetch", step=ANALYZE_PLAN[0][1], progress=0.02,
                    error=foreign_filer_error(rec["name"], annual, forms), finished_at=job["finished_at"],
                    request_count=1, error_code="foreign_filer",
                    error_info={"cik": rec["cik"], "name": rec["name"], "annual_form": annual,
                                "forms": list(forms)})
        return view
    frac = min(1.0, (elapsed - 0.8) / JOB_SECONDS)
    if frac >= 0.5:
        view["warnings"] = list(META.get("job_warnings", {}).get(ticker, []))
    if not has_data and frac >= 0.34:
        with STATE_LOCK:
            # submissions alındı, şirket kaydı oluştu; XBRL verisi yok → boş şirket
            if STATE.get(ticker, "none") == "none":
                STATE[ticker] = "empty"
        job.setdefault("finished_at", now_iso())
        # Hata aşaması korunur (sözleşme v1.13): XBRL verisi çekilirken (sec_fetch)
        stage, step = plan[1]
        view.update(status="error", stage=stage, step=step, progress=0.34,
                    error="Demo modunda bu şirket için örnek veri yok; SEC'e bağlanılmadı.",
                    finished_at=job["finished_at"], request_count=6)
        return view
    if frac >= 1.0:
        with STATE_LOCK:
            REFRESHED.add(ticker)
            if job["analyze"]:
                STATE[ticker] = "full"
            elif STATE.get(ticker) != "full":
                STATE[ticker] = "fin"
        job.setdefault("finished_at", now_iso())
        entered = {st for st, _ in plan}
        view.update(status="done", stage="done", step="Tamamlandı", progress=1.0,
                    finished_at=job["finished_at"], request_count=27 if job["analyze"] else 9,
                    skipped_stages=[st for st in PLAN_STAGES if st not in entered])
        return view
    idx = min(len(plan) - 1, int(frac * len(plan)))
    stage, step = plan[idx]
    view.update(stage=stage, step=step, progress=round(frac, 3), request_count=int(3 + frac * 24))
    return view


ADVICE_NOT_FOUND_ANSWER = ("FinSight AI yatırım tavsiyesi vermez. Bu soruyla ilgili bilgi, aranan "
                           "bölümlerde soruya en yakın bulunan pasajlarda yer almıyor.")
NO_TEXT_ANSWER = "Bu şirket için aranabilecek analiz edilmiş rapor metni yok."
ADVICE_NO_TEXT_ANSWER = ("FinSight AI yatırım tavsiyesi vermez. Bu şirket için aranabilecek analiz "
                         "edilmiş rapor metni yok.")
ASK_TOP_K = 5


def searched_scope(ticker: str, compatible: bool = True) -> dict:
    """v1.13 `/ask.searched`: aranan bölümler (1A, 7, 2) ve 10-K / 10-Q belgeleri (yeniden eskiye).

    Metin analizi yoksa veya parçalar uyumsuz gömme modeliyle oluşturulmuşsa kapsam boştur.
    """
    d = DATA.get(ticker)
    if not compatible or d is None or state_of(ticker) != "full":
        return {"sections": [], "documents": [], "chunks": 0, "top_k": ASK_TOP_K}
    hidden = pending_of(ticker)
    docs = [f for f in d["filings"] if f["form"] in ("10-K", "10-Q") and f["accession_no"] not in hidden]
    docs.sort(key=lambda f: f["filing_date"], reverse=True)
    sections = [{"code": "1A", "title": "Risk Faktörleri"},
                {"code": "7", "title": "Yönetimin Değerlendirmesi (MD&A)"}]
    if any(f["form"] == "10-Q" for f in docs):
        sections.append({"code": "2", "title": "Yönetimin Değerlendirmesi (MD&A)"})
    return {"sections": sections,
            "documents": [{k: f[k] for k in ("form", "filing_date", "report_date", "accession_no")}
                          for f in docs],
            "chunks": 140 * len(docs) + 12 * len(ticker), "top_k": ASK_TOP_K}


def search_index() -> list[dict]:
    return META["search_index"] + FOREIGN_INDEX


def company_record(ticker: str) -> dict | None:
    for c in search_index():
        if c["ticker"] == ticker:
            return c
    return None


def company_obj(ticker: str) -> dict:
    """Ortak Company nesnesi; örnek verisi olmayan şirketler için asgari alanlar."""
    if ticker in DATA:
        return DATA[ticker]["company"]
    rec = company_record(ticker) or {}
    return {"ticker": ticker, "cik": rec.get("cik"), "name": rec.get("name"), "sic": None,
            "sic_description": None, "fiscal_year_end": None, "exchanges": []}


def pending_of(ticker: str) -> set[str]:
    """Henüz analiz edilmemiş (Güncelle bekleyen) başvuruların accession numaraları."""
    d = DATA.get(ticker)
    if not d or ticker in REFRESHED:
        return set()
    return set(d["freshness"].get("pending", []))


def freshness_of(ticker: str) -> dict:
    d = DATA.get(ticker)
    base = {"checked_at": now_iso(), "disclaimer": DISCLAIMER}
    if not d or state_of(ticker) not in ("full", "fin"):
        return {**base, "sec_latest": None, "analyzed_latest": None, "new_filings": [], "stale": None,
                "error": None}
    fr = {k: v for k, v in d["freshness"].items() if k != "pending"}
    if fr["stale"] and ticker in REFRESHED:
        fr = {**fr, "analyzed_latest": fr["sec_latest"], "new_filings": [], "stale": False}
    return {**base, **fr}


# v1.9 güvenilirlik örneği (KURGUSAL): sunucudaki Türkçe uyarı metinleri ve evidence
# anahtarları (api-contract v1.9) — arayüz çevirisini (NFR-11) gözle denetlemek için.
_SRC = {"form": "10-K", "accession_no": "0000000000-24-000001", "filing_date": "2024-02-01"}
MOCK_RELIABILITY = {
    "status": "ok", "reason": None, "level": "medium", "method": "monte_carlo_v1",
    "samples": 1000, "seed": 42, "perturbation": {"weight_points": 5, "threshold_share": 0.1},
    "interval": {"low": 58.2, "high": 66.9, "level": 0.9}, "band_stability": 0.78,
    "band_distribution": {"İzlenmeli": 0.22, "Dengeli": 0.78}, "nearest_band_edge": {"edge": 60, "distance": 1.8},
    "saturated_indicators": ["current_ratio"], "used_indicators": 12,
    "explanation": None, "computed_with": {"weights_version": "1.0", "method_version": "1.9"},
    "caveats": [
        {"code": "financial_sector", "severity": "high", "message": "Şirket finans, sigorta veya gayrimenkul sektöründe (SIC 6000–6799); skor yöntemi bu kuruluşlar için tasarlanmadı (cari oran ve kaldıraç ölçütleri aynı anlamı taşımaz).", "evidence": {"sic": "6021"}, "source": None},
        {"code": "low_coverage", "severity": "medium", "message": "Skor eksik bileşenlerle hesaplandı (kullanılan ağırlık %85,0); eksik bileşenlerin ağırlığı kalanlara dağıtıldı.", "evidence": {"coverage": 0.85, "used_weight": 85, "total_weight": 100, "missing_components": ["text_tone"]}, "source": _SRC},
        {"code": "negative_equity_profitable", "severity": "high", "message": "Özkaynak negatif veya sıfır, ama şirket kârlı ve faaliyet nakit akışı pozitif. Kaldıraç bileşeni kural gereği 0 puan aldı; bu durum zayıflıktan değil hisse geri alımı / temettü birikiminden kaynaklanıyor olabilir.", "evidence": {"stockholders_equity": -1.2e9, "net_income": 3.4e9, "operating_cash_flow": 4.1e9}, "source": _SRC},
        {"code": "nonoperating_gain", "severity": "medium", "message": "Net kâr marjı (%24,0) faaliyet kâr marjını (%15,0) belirgin biçimde aşıyor; faaliyet dışı veya tek seferlik bir kazanç kârlılığı olduğundan yüksek gösteriyor olabilir.", "evidence": {"net_margin": 0.24, "operating_margin": 0.15, "difference": 0.09}, "source": _SRC},
        {"code": "nonoperating_loss", "severity": "medium", "message": "Faaliyet kâr marjı (%20,0) net kâr marjının (%5,0) çok üzerinde; olağandışı gider, değer düşüklüğü veya vergi etkisi net kârı düşürmüş olabilir.", "evidence": {"net_margin": 0.05, "operating_margin": 0.2, "difference": 0.15}, "source": _SRC},
        {"code": "high_accruals", "severity": "medium", "message": "Net kâr faaliyet nakit akışını toplam varlıkların %12,0'i kadar aşıyor (tahakkuk oranı yüksek); kârın nakde dönüşmeyen kısmı büyük (Sloan, 1996).", "evidence": {"net_income": 3.4e9, "operating_cash_flow": 1.0e9, "total_assets": 2.0e10, "accrual_ratio": 0.12}, "source": _SRC},
        {"code": "small_revenue_base", "severity": "medium", "message": "Gelir 100 milyon USD'nin altında; küçük tabanda yüzde değişimler ve marjlar oynak olabilir.", "evidence": {"revenue": 8.2e7}, "source": _SRC},
        {"code": "large_asset_change", "severity": "medium", "message": "Toplam varlıklar bir yılda %-32,5 değişti; hızlı büyüme, birleşme / satın alma veya elden çıkarma olabilir; oranlar ve büyüme önceki dönemle doğrudan karşılaştırılamayabilir.", "evidence": {"total_assets": 1.35e10, "prior_total_assets": 2.0e10, "change": -0.325, "period_end": "2023-12-31", "prior_period_end": "2022-12-31"}, "source": _SRC},
        {"code": "fallback_tone_model", "severity": "medium", "message": "Metin tonu FinBERT yerine yedek sözlük modeliyle (lm-lexicon) ölçüldü; ton bileşeni daha kaba bir ölçümdür.", "evidence": {"tone_model": "lm-lexicon"}, "source": _SRC},
        {"code": "near_band_edge", "severity": "medium", "message": "Toplam skor (61,8) 60 bant sınırına 1,8 puan uzaklıkta; ağırlık veya eşiklerdeki küçük bir değişiklik bandı değiştirebilir.", "evidence": {"total": 61.8, "edge": 60, "distance": 1.8}, "source": _SRC},
        {"code": "restated_data", "severity": "info", "message": "Skorun kullandığı kalemlerden bazıları sonradan yeniden düzenlenmiş (restated); en son raporlanan değer kullanıldı, ilk değer kanıtta gösterildi.", "evidence": {"items": [{"metric": "revenue", "value": 1.05e10, "original_value": 1.02e10, "period_end": "2023-12-31"}]}, "source": _SRC},
        {"code": "near_band_edge", "severity": "medium", "message": "Toplam skor (61,8) 60 bant sınırına 1,8 puan uzaklıkta (evidence yok örneği).", "evidence": None, "source": None},
    ],
}



# --------------------------------------------------------------------------- v1.12 (Model C)
# KURGUSAL örnekler; şekil ve sunucu metinleri backend (scoring.py, validation_summary.py,
# text_view.py, reliability.py) ile aynıdır.
FINANCIAL_KEYS = ("profitability", "leverage", "liquidity", "cash_quality", "growth")
V3_METHOD = "v3-2026-12-ttm"
V3_WEIGHTS = "v2-2026-12"
TEXT_EXCLUDED_SENTENCE = ("Metin göstergeleri (MD&A ve risk bölümü tonu, risk değişimi) skora "
                          "girmez; ayrı ve puansız metinsel risk görünümünde betimlenir.")
NOTE_TEXT_VIEW = ("Metin göstergeleri skora dahil değildir. Rapor dilini betimler; riskin "
                  "arttığını veya azaldığını tek başına göstermez.")
REASON_TEXT_VIEW_NO_ANALYSIS = ("Metin analizi yok: MD&A veya risk bölümü tonu ve risk "
                                "karşılaştırması bulunamadı.")
INTERVAL_DISCLAIMER = ("Bu aralık istatistiksel güven aralığı değildir: yalnızca ağırlık ve eşik "
                       "seçiminin skora etkisini ölçer; veri hatasını, sektör farkını ve "
                       "geleceği öngörme gücünü kapsamaz.")
CHECK_CODES = ("financial_sector", "low_coverage", "negative_equity_profitable", "nonoperating_gain",
               "nonoperating_loss", "high_accruals", "small_revenue_base", "large_asset_change",
               "restated_data", "near_band_edge", "capital_return_low_equity")
# v1.16: ön kayıt §4 mesajı ve eşikleri (docs/dogrulama-plani-baglam.md).
CAPITAL_MESSAGE = ("Düşük özkaynak, hisse geri alımı ve temettü dağıtımından kaynaklanıyor olabilir. "
                   "Faiz karşılama yüksek olduğundan kaldıraç göstergeleri bu durumda borç ödeme güçlüğü "
                   "anlamına gelmeyebilir.")
CONTEXT_THRESHOLDS = {"equity_to_assets_q20": 0.276, "distributions_to_equity": 1.0, "interest_coverage": 8.5}
REASON_CONTEXT_REFETCH = "yeni kalemler için veriler yeniden çekilmeli"
# KURGUSAL girdiler: (özkaynak, toplam varlık, geri alım ×3, temettü ×3, faaliyet kârı, faiz gideri,
# 3 yıl toplam net kâr, XBRL geçmişinde hiç raporlanmamış kalemler)
CONTEXT_INPUTS = {
    # tetiklenmiş: özkaynak/varlık %18,2 < %27,6; dağıtım 2,9x > 1,0; faiz karşılama 24,1x ≥ 8,5
    "triggered": (6.2e9, 3.41e10, [4.1e9, 5.3e9, 6.0e9], [1.0e9, 1.1e9, 1.2e9], 9.4e9, 3.9e8, 2.18e10, []),
    # temiz: özkaynak/varlık %47,9 (eşiğin üstünde), dağıtım 0,25x, faiz karşılama 6,2x; temettü
    # şirketin XBRL geçmişinde hiç raporlanmamış (0 sayıldı, `not_reported`)
    "clear": (1.15e10, 2.4e10, [1.2e9, 0.9e9, 0.8e9], [0.0, 0.0, 0.0], 2.1e9, 3.4e8, 4.6e9, ["dividends_paid"]),
    # değerlendirilemedi: yeni kalemler (geri alım, temettü, faiz gideri) henüz çekilmedi
    "not_evaluated": (5.1e9, 1.72e10, [None, None, None], [None, None, None], 1.4e9, None, 3.0e9, []),
    # kapsam dışı: finansal sektör (SIC 6020); göstergeler hesaplanır, kontrol uygulanmaz
    "financial": (9.8e9, 1.21e11, [1.1e9, 1.3e9, 1.5e9], [0.6e9, 0.65e9, 0.7e9], 4.2e9, 1.9e9, 1.05e10, []),
    # kapsam dışı: özkaynak ≤ 0 (negative_equity_profitable kapsamı); dağıtım oranı anlamsız
    "negative_equity": (-1.2e9, 3.4e10, [3.0e9, 3.4e9, 3.9e9], [0.9e9, 1.0e9, 1.1e9], 7.8e9, 5.1e8, 1.6e10, []),
    # sektör kodu (SIC) yok: K0 değerlendirilemez
    "no_sic": (7.0e9, 2.9e10, [1.0e9, 1.2e9, 1.1e9], [0.3e9, 0.3e9, 0.3e9], 3.3e9, 2.0e8, 8.1e9, []),
}
REASON_CONTEXT_EQUITY = "özkaynak negatif veya sıfır; oran anlamlı değil"
REASON_CONTEXT_FINANCIAL = "finansal sektörde değerlendirilmez"
REASON_CONTEXT_NO_SIC = "sektör kodu (SIC) yok"
# Senaryo → kontrol durumu ve `checks[].reason` (kapalı küme; sözleşme v1.16)
CAPITAL_STATUS = {
    "triggered": ("triggered", None), "clear": ("clear", None),
    "not_evaluated": ("not_evaluated", REASON_CONTEXT_REFETCH),
    "financial": ("not_evaluated", REASON_CONTEXT_FINANCIAL),
    "negative_equity": ("not_evaluated", REASON_CONTEXT_EQUITY),
    "no_sic": ("not_evaluated", REASON_CONTEXT_NO_SIC),
}
# Kontrol satırındaki neden (kapalı küme; sözleşme v1.16)
REASON_CHECK_MISSING_INPUTS = REASON_CONTEXT_REFETCH
_XBRL_TAGS = {"stockholders_equity": "us-gaap:StockholdersEquity", "total_assets": "us-gaap:Assets",
              "share_repurchases": "us-gaap:PaymentsForRepurchaseOfCommonStock",
              "dividends_paid": "us-gaap:PaymentsOfDividends", "operating_income": "us-gaap:OperatingIncomeLoss",
              "interest_expense": "us-gaap:InterestExpense", "net_income": "us-gaap:NetIncomeLoss"}
VALIDATION_BASE = {
    "tested_definition": ("Finansal bileşenler; tablodaki sonuçlar yıllık dayanakla (yöntem v2.1-2026-12-ttm); "
                          "TTM dayanağı ayrı bir çeyreklik testte doğrulandı (yöntem v3-2026-12-ttm)"),
    "basis_tested": "annual+ttm",
    "sample": {"companies": 149, "firm_years": 887, "period": "FY2016–FY2023",
               "note": ("150 şirket rastgele seçildi, 149'unun gözlemi var; finans sektörü hariç; mikro ölçekli "
                        "şirket ağırlıklı.")},
    "outcomes": [
        {"key": "loss_next_year", "label": "Sonraki yıl zarar", "auc": 0.824, "auc_ci": [0.781, 0.863],
         "events_firm_years": 377, "events_companies": 97,
         "vs_roa": {"delta_auc": -0.059, "ci": [-0.094, -0.028], "verdict": "worse"}},
        {"key": "profit_to_loss", "label": "Kârdan zarara geçiş", "auc": 0.645, "auc_ci": [0.55, 0.728],
         "events_firm_years": 69, "events_companies": 54,
         "vs_roa": {"delta_auc": 0.046, "ci": [-0.051, 0.138], "verdict": "not_distinguishable"}},
        {"key": "bankruptcy_24m", "label": "24 ay içinde iflas", "auc": 0.775, "auc_ci": [0.685, 0.85],
         "events_firm_years": 27, "events_companies": 16,
         "vs_roa": {"delta_auc": 0.07, "ci": [-0.008, 0.164], "verdict": "not_distinguishable"}}],
    "summary": ("Skor sonraki yıl zararı ve iflası rastgeleden belirgin biçimde iyi ayırt ediyor. Sonraki "
                "yıl zararında tek başına ROA'dan zayıf; kârdan zarara geçiş ve iflasta ROA'dan ayırt "
                "edilemiyor (iflas sonucu 16 şirketteki 27 olaya dayanıyor)."),
    "doc": "docs/olcumler/README.md §8, §12",
}
BASIS_NOTE_TTM = ("Test yıllık 10-K verileriyle yapıldı; bu skor TTM dayanaklı ve TTM ayrıca test "
                  "edilmedi.")
REASON_VALIDATION_LEGACY = ("Bu skor metin bileşenleri içeren eski yöntemle hesaplandı; tarihsel "
                            "test yalnızca finansal bileşenleri kapsar.")
REASON_VALIDATION_NO_TOTAL = "Toplam skor üretilmedi; tarihsel test sonuçları bu şirkete uygulanmaz."
EDGES = (45, 60, 75)
BANDS = ("Zayıf", "İzlenmeli", "Dengeli", "Güçlü")

# Şirkete özgü kurgusal ayrıntılar: hesaplanma anı, ton modeli, bölüm benzerliği, kontroller.
MODEL_C = {
    "EXMP": {"computed_at": "2026-12-02T13:05:00Z", "tone_model": "ProsusAI/finbert", "similarity": 0.81,
             "not_evaluated": ["large_asset_change"], "capital": "triggered"},
    "HRBR": {"computed_at": "2026-12-01T08:40:00Z", "tone_model": "lm-lexicon-v1", "similarity": 0.74,
             "not_evaluated": [], "missing": ["liquidity"], "capital": "clear"},  # kapsam 70/85 (coverage < 1)
    "QNTA": {"computed_at": "2026-11-30T17:20:00Z", "tone_model": "ProsusAI/finbert", "similarity": 0.88,
             "not_evaluated": ["restated_data", "large_asset_change"], "capital": "not_evaluated"},
    "CDRW": {"computed_at": "2026-12-03T10:15:00Z", "tone_model": "ProsusAI/finbert", "similarity": None,
             "not_evaluated": []},
}
# v1.16 ekran senaryoları: FINSIGHT_MOCK_CAPITAL="EXMP=financial,HRBR=negative_equity,QNTA=no_sic"
# (senaryolar: triggered, clear, not_evaluated, financial, negative_equity, no_sic)
CAPITAL_OVERRIDE = dict(x.split("=", 1) for x in os.environ.get("FINSIGHT_MOCK_CAPITAL", "").split(",") if "=" in x)
LEGACY_V2 = {"NVLT"}  # v2.x kayıt: 7 bileşen, text_view null, validation.applies false


def _band(total: float) -> str:
    return "Güçlü" if total >= 75 else "Dengeli" if total >= 60 else "İzlenmeli" if total >= 45 else "Zayıf"


def _dec(x: float, digits: int = 1) -> str:
    return f"{x:.{digits}f}".replace(".", ",")


def _brief(f: dict | None) -> dict | None:
    return None if not f else {"form": f["form"], "accession_no": f["accession_no"],
                               "filing_date": f["filing_date"]}


def _v3_explanation(comps: list[dict], used: int, score: dict) -> str:
    missing = [c["label"] for c in comps if not c["available"]]
    text = (f"Toplam skor, kullanılabilen {len(comps) - len(missing)} finansal bileşenin ağırlıklı "
            f"ortalamasıdır (kullanılan ağırlık {used}/85"
            + (f"; eksik bileşenler: {', '.join(missing)}; kalan ağırlıklar yeniden oranlandı" if missing else "")
            + ").")
    as_of, filing = score.get("as_of_period"), score.get("as_of_filing")
    src = f" ({filing['form']}, {filing['filing_date']})" if filing else ""
    if as_of:
        text += (f" Veri dayanağı: {as_of} tarihinde biten son on iki ay (TTM){src}." if score.get("basis") == "ttm"
                 else f" Veri dayanağı: {as_of} tarihinde biten mali yıl{src}.")
    text += " " + TEXT_EXCLUDED_SENTENCE
    text += (f" Ağırlıklar ve eşikler (sürüm {V3_WEIGHTS}) optimize edilmiş bir model değil, başlangıç "
             "önerisidir; bant gösterim içindir, derecelendirme veya yatırım tavsiyesi değildir.")
    return text


def _context(d: dict, scenario: str) -> dict:
    """v1.16 `reliability.context` (KURGUSAL): son üç 10-K'nın dönem sonları ve kaynakları."""
    tenk = [f for f in d["filings"] if f["form"] == "10-K"][:3]
    years = [f["report_date"] for f in reversed(tenk)]
    eq, ta, buy, div, oi, ie, cum_ni, not_reported = CONTEXT_INPUTS[scenario]
    eta = round(eq / ta, 4)
    if eq <= 0:
        dist, dist_reason = None, REASON_CONTEXT_EQUITY
    elif None in buy or None in div:
        dist, dist_reason = None, REASON_CONTEXT_REFETCH
    else:
        dist, dist_reason = round((sum(buy) + sum(div)) / eq, 2), None
    if ie is None:
        cov, cov_reason = None, REASON_CONTEXT_REFETCH
    else:
        cov, cov_reason = round(oi / ie, 1), None
    return {
        "as_of_period": tenk[0]["report_date"],
        "indicators": [
            {"key": "equity_to_assets", "value": eta, "unit": "ratio", "reason": None,
             "inputs": {"stockholders_equity": eq, "total_assets": ta}},
            {"key": "shareholder_distributions_3y_to_equity", "value": dist, "unit": "times",
             "reason": dist_reason, "years": years,
             "inputs": {"share_repurchases": buy, "dividends_paid": div, "stockholders_equity": eq,
                        **({"not_reported": not_reported} if not_reported else {})}},
            {"key": "interest_coverage", "value": cov, "unit": "times", "reason": cov_reason,
             "inputs": {"operating_income": oi, "interest_expense": ie}},
        ],
        "thresholds": dict(CONTEXT_THRESHOLDS),
        "cumulative_net_income_3y": cum_ni,
        "sources": [{"form": f["form"], "accession_no": f["accession_no"], "filed": f["filing_date"],
                     # en eski başvurunun bağlantısı yok (url null → arayüz yedek bağlantıyı kurar)
                     "url": f["url"] if i < 2 else None,
                     "items": _source_items(i, f["report_date"], buy, div, ie, not_reported)}
                    for i, f in enumerate(tenk)],
    }


def _source_items(i: int, period_end: str, buy: list, div: list, ie, not_reported: list) -> list[dict]:
    """Başvurudan alınan kalemler (i = 0 en yeni 10-K). Değeri bilinmeyen kalem listelenmez."""
    y = 2 - i  # yıl dizileri eskiden yeniye
    metrics = (["stockholders_equity", "total_assets", "operating_income"] if i == 0 else [])
    if ie is not None and i == 0:
        metrics.append("interest_expense")
    if buy[y] is not None:
        metrics.append("share_repurchases")
    if div[y] is not None and "dividends_paid" not in not_reported:
        metrics.append("dividends_paid")
    metrics.append("net_income")
    return [{"metric": m, "period_end": period_end, "xbrl_tag": _XBRL_TAGS[m], "derived_from": None}
            for m in metrics]


def _context_facts(metrics: list[dict]) -> list[dict]:
    """v1.16: /facts bağlam kalemlerini de döndürür (KURGUSAL). Dönemleri temel kalemlerden eski
    olabilir (gerçek veride AAPL faiz gideri 2020–2023); arayüz bunlardan sütun açmamalı."""
    base = next((m for m in metrics if m["values"]), None)
    if not base:
        return []
    first = base["values"][0]["period_end"]  # "YYYY-MM-DD"
    y0, md = int(first[:4]), first[4:]
    def series(metric: str, label: str, years: range, start: float, step: float, tag: str) -> dict:
        vals = []
        for i, y in enumerate(years):
            pe = f"{y}{md}"
            vals.append({"period_start": f"{y - 1}{md}", "period_end": pe, "value": start + i * step, "yoy": None,
                         "source": {"xbrl_tag": tag, "form": "10-K", "accession_no": f"0009990000-{str(y + 1)[2:]}-000100",
                                    "filed": f"{y}-{'08' if md[1:3] == '06' else '11'}-15", "derived_from": None,
                                    "url": "https://www.sec.gov/Archives/edgar/data/999000/"}})
        return {"metric": metric, "label": label, "kind": "duration", "values": vals, "latest": None}
    return [
        series("interest_expense", "Faiz gideri", range(y0 - 4, y0), 3.2e8, 0.2e8, "us-gaap:InterestExpense"),
        series("share_repurchases", "Hisse geri alımı", range(y0 - 5, y0 + 3), 2.0e9, 0.6e9,
               "us-gaap:PaymentsForRepurchaseOfCommonStock"),
        series("dividends_paid", "Ödenen temettü", range(y0 - 2, y0 + 3), 0.9e9, 0.1e9, "us-gaap:PaymentsOfDividends"),
    ]


def _v3_reliability(total: float, filing: dict | None, not_evaluated: list[str], used: int = 85,
                    missing: list[str] | None = None, context: dict | None = None,
                    capital: str | None = None) -> dict:
    """Kurgusal mc-v2 ölçümü: aralık, bant dağılımı, en yakın sınır, uyarılar ve kontroller.

    `capital` None ise eski kayıt (v1.16 öncesi): 10 kontrol ve `context` yok."""
    coverage, missing = used / 85, missing or []
    band = _band(total)
    low, high = round(total - 3.1, 1), round(total + 2.6, 1)
    edge = min(EDGES, key=lambda e: abs(total - e))
    dist = round(abs(total - edge), 1)
    caveats = []
    if dist < 2.5:
        caveats.append({"code": "near_band_edge", "severity": "medium",
                        "message": (f"Toplam skor ({_dec(total)}) {edge} bant sınırına {_dec(dist)} puan "
                                    "uzaklıkta; ağırlık veya eşiklerdeki küçük bir değişiklik bandı "
                                    "değiştirebilir."),
                        "evidence": {"total": total, "edge": edge, "distance": dist}, "source": filing})
    if coverage < 1:
        caveats.insert(0, {"code": "low_coverage", "severity": "high" if coverage < 0.85 else "medium",
                           "message": (f"Skor eksik bileşenlerle hesaplandı (kullanılan ağırlık %{_dec(coverage * 100)}); "
                                       "eksik bileşenlerin ağırlığı kalanlara dağıtıldı."),
                           "evidence": {"coverage": round(coverage, 4), "used_weight": used, "total_weight": 85,
                                        "missing_components": missing},
                           "source": filing})
    if capital == "triggered" and context:
        vals = {i["key"]: i["value"] for i in context["indicators"]}
        caveats.append({"code": "capital_return_low_equity", "severity": "info", "message": CAPITAL_MESSAGE,
                        "evidence": {**vals, "cumulative_net_income_3y": context["cumulative_net_income_3y"],
                                     "thresholds": dict(CONTEXT_THRESHOLDS)},
                        "source": ({"form": context["sources"][0]["form"],
                                    "accession_no": context["sources"][0]["accession_no"],
                                    "filing_date": context["sources"][0]["filed"]}
                                   if context["sources"] else None)})
    status, check_reason = CAPITAL_STATUS.get(capital or "", (None, None))
    if status == "not_evaluated":
        not_evaluated = [*not_evaluated, "capital_return_low_equity"]
    if capital == "no_sic":
        # SIC yoksa sektör kontrolü de değerlendirilemez (backend ile aynı)
        not_evaluated = [*not_evaluated, "financial_sector"]
    if capital == "financial":
        # SIC 6020 (6000–6799): financial_sector kontrolü de tetiklenir (yüksek önem)
        caveats.insert(0, {"code": "financial_sector", "severity": "high",
                           "message": ("Şirket finans, sigorta veya gayrimenkul sektöründe (SIC 6000–6799); skor "
                                       "yöntemi bu kuruluşlar için tasarlanmadı (cari oran ve kaldıraç ölçütleri "
                                       "aynı anlamı taşımaz)."),
                           "evidence": {"sic": "6020"}, "source": None})
    codes = CHECK_CODES if capital else CHECK_CODES[:-1]
    triggered = {c["code"] for c in caveats}
    checks = [{"code": c, "status": "triggered" if c in triggered else
               "not_evaluated" if c in not_evaluated else "clear"} for c in codes]
    for ch in checks:  # v1.16: yalnızca 11. kayıt, not_evaluated iken `reason` taşır
        if ch["code"] == "capital_return_low_equity" and ch["status"] == "not_evaluated":
            ch["reason"] = check_reason or REASON_CHECK_MISSING_INPUTS
    stability = 0.62 if dist < 2.5 else 0.97
    distribution = {b: 0.0 for b in BANDS}
    distribution[band] = stability
    if stability < 1:
        # En yakın sınırın öbür yanındaki bant (sınırın altındaysa bir üst, üstündeyse bir alt bant).
        i = BANDS.index(band)
        other = BANDS[i + 1] if total < edge and i < 3 else BANDS[max(0, i - 1)]
        distribution[other] = round(1 - stability, 3)
    # v1.16: bilgi uyarısı (capital_return_low_equity) seviye hesabına katılmaz.
    graded = [c for c in caveats if c["code"] != "capital_return_low_equity"]
    level = ("low" if stability < 0.7 or coverage < 0.85 or any(c["severity"] == "high" for c in graded)
             else ("high" if not graded else "medium"))
    high_n = sum(c["severity"] == "high" for c in caveats)
    med_n = sum(c["severity"] == "medium" for c in caveats)
    # v1.16 (backend reliability._explanation ile aynı): kapsam dışı neden veri eksikliği sayılmaz
    out_of_scope = sum(c["status"] == "not_evaluated" and c.get("reason") in
                       (REASON_CONTEXT_FINANCIAL, REASON_CONTEXT_EQUITY) for c in checks)
    skipped = sum(c["status"] == "not_evaluated" for c in checks) - out_of_scope
    explanation = " ".join([
        INTERVAL_DISCLAIMER,
        "Ağırlıklar ±5 puan, eşikler aralık genişliğinin ±%20'si kadar rastgele değiştirilerek skor 1000 "
        "kez yeniden hesaplandı.",
        f"Örneklerin %90'ı {_dec(low)}–{_dec(high)} aralığında kaldı; taban bantta ({band}) kalma oranı "
        f"%{round(stability * 100)}.",
        f"Tanımlı uyarı kontrolleri: {len(checks)} kontrolden {len(caveats)} tetiklendi (yüksek {high_n}, "
        f"orta {med_n}, bilgi {len(caveats) - high_n - med_n}); {skipped} kontrol veri yetersizliğinden "
        "değerlendirilemedi"
        + (f"; {out_of_scope} kontrol kapsam dışı olduğu için (finansal sektör veya sıfır / negatif özkaynak) "
           "uygulanmadı" if out_of_scope else "") + ".",
        "Yatırım tavsiyesi değildir.",
    ])
    out = {"status": "ok", "reason": None, "level": level, "method": "mc-v2", "samples": 1000,
            "seed": 20261201, "perturbation": {"weight_points": 5, "threshold_share": 0.2},
            "interval": {"low": low, "high": high, "level": 0.9}, "band_stability": stability,
            "band_distribution": distribution, "nearest_band_edge": {"edge": edge, "distance": dist},
            "saturated_indicators": ["fcf_margin"], "used_indicators": 9, "caveats": caveats,
            "checks": checks, "explanation": explanation,
            "computed_with": {"weights_version": V3_WEIGHTS, "method_version": V3_METHOD}}
    if context is not None:
        out["context"] = context
    return out


def _text_view(d: dict, overview: dict, spec: dict) -> dict:
    sent = overview.get("sentiment_summary")
    counts = overview.get("risk_summary")
    rc = d.get("risk_changes") or {}
    if not sent and not counts:
        return {"status": "unavailable", "reason": REASON_TEXT_VIEW_NO_ANALYSIS, "in_score": False,
                "validated": False, "note": NOTE_TEXT_VIEW, "tone": None, "risk_change": None}
    tone = None
    if sent:
        mdna_src = next((f for f in d["filings"] if f["form"] == "10-Q"), sent["filing"])
        tone = {"model": spec["tone_model"], "mdna_net_tone": sent["mdna_net_tone"], "mdna_filing": _brief(mdna_src),
                "risk_net_tone": sent["risk_net_tone"], "risk_filing": _brief(sent["filing"])}
    change = None
    if counts and rc.get("old_filing"):
        a, r, m, u = counts["added"], counts["removed"], counts["modified"], counts["unchanged"]
        new_p, old_p = a + m + u, r + m + u
        change = {"old_filing": _brief(rc["old_filing"]), "new_filing": _brief(rc["new_filing"]),
                  "counts": dict(counts), "new_paragraphs": new_p, "old_paragraphs": old_p,
                  "shares": {"added": round(a / new_p, 3) if new_p else None,
                             "modified": round(m / new_p, 3) if new_p else None,
                             "removed": round(r / old_p, 3) if old_p else None},
                  "section_similarity": spec["similarity"], "similarity_method": "tfidf-cosine-v1"}
    return {"status": "ok", "reason": None, "in_score": False, "validated": False, "note": NOTE_TEXT_VIEW,
            "tone": tone, "risk_change": change}


def _validation(score: dict, applies: bool, reason: str | None) -> dict:
    return {**VALIDATION_BASE, "applies": applies, "reason": reason,
            # E3 TTM'i doğruladı (basis_tested annual+ttm): TTM skorda da not yok.
            "basis_note": (BASIS_NOTE_TTM if score.get("basis") == "ttm"
                           and VALIDATION_BASE["basis_tested"] != "annual+ttm" else None)}


def _to_v3(ticker: str, d: dict, score_key: str, overview_key: str) -> None:
    """7 bileşenli kurgusal skoru v3 (5 finansal bileşen) biçimine çevirir; overview.score'u eşler."""
    spec = MODEL_C[ticker]
    score, overview = d[score_key], d[overview_key]
    comps = [c for c in score["components"] if c["key"] in FINANCIAL_KEYS]
    for c in comps:
        if c["key"] in spec.get("missing", ()):
            # Kapsamı eksik örnek: bileşen hesaplanamadı (göstergeler veri yok)
            c.update({"available": False, "score": None,
                      "explanation": "Hesaplanamadı: " + "; ".join(
                          f"{i['label']} hesaplanamadı (veri yok)" for i in c["indicators"])
                      + "; bileşen skora katılmadı."})
            for i in c["indicators"]:
                i.update({"value": None, "points": None, "display": "—", "reason": "veri yok"})
    avail = [c for c in comps if c["available"] and c["score"] is not None]
    used = sum(c["weight"] for c in avail)
    total = round(sum(c["weight"] * c["score"] for c in avail) / used, 1) if used >= 50 else None
    score.update({
        "total": total, "band": _band(total) if total is not None else None, "components": comps,
        "missing_components": [c["key"] for c in comps if not c["available"]],
        "weights_version": V3_WEIGHTS, "method_version": V3_METHOD,
        "coverage": round(used / 85, 4), "used_weight": used, "total_weight": 85,
        "explanation": _v3_explanation(comps, used, score),
        "computed_at": spec["computed_at"],
        "validation": _validation(score, total is not None, None if total is not None else REASON_VALIDATION_NO_TOTAL),
        "text_view": _text_view(d, overview, spec),
    })
    capital = CAPITAL_OVERRIDE.get(ticker, spec.get("capital"))
    score["reliability"] = _v3_reliability(total, score.get("as_of_filing"), spec["not_evaluated"], used,
                                           [c["key"] for c in comps if not c["available"]],
                                           _context(d, capital) if capital else None, capital)
    if overview.get("score"):
        overview["score"].update({k: score[k] for k in ("total", "band", "coverage", "used_weight", "total_weight",
                                                         "computed_at", "validation", "text_view", "reliability")})


def _to_legacy_v2(d: dict) -> None:
    """Eski (v2.x) kayıt: 7 bileşen aynen; text_view null, validation.applies false, checks yok."""
    for score_key, overview_key in (("score", "overview"), ("score_fin", "overview_fin")):
        score = d[score_key]
        comps = score["components"]
        missing = [c["label"] for c in comps if not c["available"]]
        used = sum(c["weight"] for c in comps if c["available"])
        filing = score.get("as_of_filing")
        # v2.x sunucusunun açıklama biçimi (scoring.compute_score, v1.12 öncesi)
        score["explanation"] = (
            f"Toplam skor, kullanılabilen {len(comps) - len(missing)} bileşenin ağırlıklı ortalamasıdır "
            f"(kullanılan ağırlık {used}/100"
            + (f"; eksik bileşenler: {', '.join(missing)}; kalan ağırlıklar yeniden oranlandı" if missing else "")
            + f"). Veri dayanağı: {score['as_of_period']} tarihinde biten son on iki ay (TTM)"
            + (f" ({filing['form']}, {filing['filing_date']})" if filing else "")
            + ". Ağırlıklar ve eşikler (sürüm v1-2026-11) doğrulanmış bir model değil, başlangıç önerisidir; "
              "bant gösterim içindir, derecelendirme veya yatırım tavsiyesi değildir.")
        score.update({"method_version": "v2.1-2026-12-ttm", "weights_version": "v1-2026-11",
                      "total_weight": 100, "computed_at": "2026-11-20T09:12:00Z",
                      "validation": _validation(score, False, REASON_VALIDATION_LEGACY), "text_view": None})
        if d[overview_key].get("score"):
            d[overview_key]["score"].update({k: score[k] for k in ("computed_at", "validation", "text_view")})


def _apply_model_c() -> None:
    for ticker, d in DATA.items():
        if ticker in MODEL_C:
            _to_v3(ticker, d, "score", "overview")
            _to_v3(ticker, d, "score_fin", "overview_fin")
        elif ticker in LEGACY_V2:
            _to_legacy_v2(d)


_apply_model_c()
# --no-score: analiz edilmiş ama toplam skoru üretilmemiş şirketler ("Skor yok" durumu)
NO_SCORE: set[str] = set()


def score_of(ticker: str) -> dict:
    """Şirketin durumuna göre skor yanıtı (disclaimer hariç)."""
    st = state_of(ticker)
    d = DATA.get(ticker)
    if d and ticker in NO_SCORE and st == "full":
        return {**EMPTY_SCORE, "weights_version": V3_WEIGHTS, "method_version": V3_METHOD,
                "computed_at": None, "validation": _validation({}, False, REASON_VALIDATION_NO_TOTAL),
                "text_view": None, "disclaimer": DISCLAIMER}
    if d and st == "full":
        if "reliability" not in d["score"]:
            return {**d["score"], "reliability": MOCK_RELIABILITY}
        return d["score"]
    if d and st == "fin":
        return d["score_fin"]
    return {**EMPTY_SCORE, "disclaimer": DISCLAIMER}


class Handler(SimpleHTTPRequestHandler):
    server_version = "FinSightMock/0.3"
    latency_ms = 250

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(DIST_DIR), **kwargs)

    # ------------------------------------------------------------ yardımcılar
    search_reason: str | None = None
    no_freshness = False
    reject: frozenset[str] = frozenset()

    def log_message(self, fmt: str, *args) -> None:  # sessiz
        return

    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Expose-Headers", "Retry-After")

    def _json(self, payload, status: int = 200, headers: dict[str, str] | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _error(self, status: int, detail: str, retry_after: int | None = None) -> None:
        headers = {"Retry-After": str(retry_after)} if retry_after is not None else None
        self._json({"detail": detail}, status, headers=headers)

    def _rejected(self, what: str) -> bool:
        """--reject ile istenen v1.5 hata yanıtını üretir (backend api.py metinleriyle)."""
        if "post-403" in Handler.reject:
            self._error(403, "Başka bir siteden gelen istek reddedildi (CSRF koruması).")
            return True
        if what == "ingest" and "ingest-429" in Handler.reject:
            self._error(429, "Şu anda çok fazla veri çekme işi var (en fazla 2 çalışan, toplam 10 iş). "
                             "Mevcut işler bitince tekrar deneyin.", retry_after=30)
            return True
        if what == "ingest" and "ingest-503" in Handler.reject:
            self._error(503, "Veritabanı şu anda meşgul (başka bir işlem yazıyor). Birkaç saniye sonra "
                             "tekrar deneyin.", retry_after=5)
            return True
        if what == "ask" and "ask-429" in Handler.reject:
            self._error(429, "Çok fazla soru gönderildi; lütfen biraz bekleyip tekrar deneyin.",
                        retry_after=42)
            return True
        return False

    def _delay(self, factor: float = 1.0) -> None:
        if self.latency_ms > 0:
            time.sleep(self.latency_ms * factor / 1000)

    def _body(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0:
            return {}
        try:
            data = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    # ------------------------------------------------------------ HTTP
    def do_OPTIONS(self) -> None:
        self.send_response(HTTPStatus.NO_CONTENT)
        self._cors()
        self.end_headers()

    def do_GET(self) -> None:
        url = urlparse(self.path)
        if url.path.startswith("/api/"):
            self._delay()
            self._api_get(url.path, parse_qs(url.query))
            return
        # SPA: bilinmeyen yollar index.html'e düşer (hash yönlendirme kullanıldığı için nadiren gerekir)
        target = DIST_DIR / unquote(url.path).lstrip("/")
        if url.path == "/" or not target.exists():
            self.path = "/index.html"
        super().do_GET()

    def end_headers(self) -> None:
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def do_POST(self) -> None:
        url = urlparse(self.path)
        parts = [p for p in url.path.split("/") if p]
        self._delay()
        if len(parts) == 4 and parts[:2] == ["api", "companies"] and parts[3] in ("ingest", "ask") \
                and self._rejected(parts[3]):
            return
        if len(parts) == 4 and parts[:2] == ["api", "companies"] and parts[3] == "ingest":
            ticker = parts[2].upper()
            if not TICKER_RE.match(ticker):
                self._error(400, "Geçersiz ticker: yalnızca harf, rakam, nokta ve tire kullanılabilir "
                                 "(en fazla 10 karakter).")
                return
            if company_record(ticker) is None:
                self._error(404, f"'{ticker}' SEC şirket listesinde bulunamadı.")
                return
            body = self._body()
            analyze = body.get("analyze", True) is not False
            # v1.8: force yalnızca analyze ile anlamlı; analyze: false iken yok sayılır.
            force = analyze and body.get("force") is True
            with STATE_LOCK:
                for job in JOBS.values():
                    if job["ticker"] == ticker and job_view(job)["status"] in ("queued", "running"):
                        self._json({"job_id": job["id"], "status": "running"}, 202)
                        return
                jid = NEXT_JOB[0]
                NEXT_JOB[0] += 1
                if ticker in JOB_ANALYZE_FALSE:
                    # Senaryo: sunucu analyze=false işi döndürür (çalışan iş istekten farklı olabilir)
                    analyze, force = False, False
                JOBS[jid] = {"id": jid, "ticker": ticker, "t0": time.time(), "started_at": now_iso(),
                             "analyze": analyze, "force": force,
                             # analiz edilmemiş şirkette analyze=false işi skor aşamasına girmez
                             "was_full": STATE.get(ticker, "none") == "full"}
            self._json({"job_id": jid, "status": "queued"}, 202)
            return
        if len(parts) == 4 and parts[:2] == ["api", "companies"] and parts[3] == "ask":
            self._ask(parts[2].upper(), self._body())
            return
        self._error(404, "Uç nokta bulunamadı.")

    # ------------------------------------------------------------ API
    def _api_get(self, path: str, query: dict[str, list[str]]) -> None:
        parts = [p for p in path.split("/") if p]
        q = {k: v[0] for k, v in query.items() if v}

        if parts == ["api", "health"]:
            sec = {"user_agent_configured": Handler.search_reason != "sec_user_agent_missing",
                   "json_ttl_seconds": 3600}
            self._json({**META["health"], "sec": sec, "auto_refresh_minutes": 0})
            return
        if parts == ["api", "companies"]:
            out = []
            with STATE_LOCK:
                listed = sorted(t for t, st in STATE.items() if st != "none")
            for tk in listed:
                st = state_of(tk)
                d = DATA.get(tk)
                c = company_obj(tk)
                sc = score_of(tk)
                hidden = pending_of(tk)
                visible = [f for f in d["filings"] if f["accession_no"] not in hidden] if (d and st != "empty") else []
                periodic = next((f for f in visible if f["form"] in ("10-K", "10-Q")), None)
                out.append({"ticker": tk, "cik": c["cik"], "name": c["name"],
                            "sic_description": c["sic_description"], "analyzed": st == "full",
                            # 8-K dahil en son başvuru / v1.12: en son 10-K/10-Q (değişiklikler hariç)
                            "last_filing_date": visible[0]["filing_date"] if visible else None,
                            "last_periodic_filing_date": periodic["filing_date"] if periodic else None,
                            "score": None if sc["total"] is None else {"total": sc["total"], "band": sc["band"]}})
            self._json(out)
            return
        if parts == ["api", "companies", "search"]:
            needle = (q.get("q") or "").strip().lower()
            limit = max(1, min(50, int(q.get("limit") or 10)))
            res = []
            local = Handler.search_reason is not None  # --search-local: SEC listesi yok
            for c in search_index():
                if local and state_of(c["ticker"]) == "none":
                    continue
                hay = f"{c['ticker']} {c['name']} {c['cik']} {c['cik'].lstrip('0')}".lower()
                if not needle or needle in hay:
                    res.append({"ticker": c["ticker"], "cik": c["cik"], "name": c["name"],
                                "ingested": state_of(c["ticker"]) != "none"})
            res.sort(key=lambda r: (not r["ticker"].lower().startswith(needle), r["ticker"]))
            scope = {"X-FinSight-Search-Scope": "local" if local else "sec"}
            if local:
                scope["X-FinSight-Search-Reason"] = Handler.search_reason
            self._json(res[:limit], headers=scope)
            return
        if len(parts) == 3 and parts[:2] == ["api", "jobs"]:
            try:
                job = JOBS[int(parts[2])]
            except (ValueError, KeyError):
                self._error(404, "İş bulunamadı.")
                return
            self._json(job_view(job))
            return
        if parts == ["api", "compare"]:
            self._compare(q.get("tickers", ""))
            return
        if len(parts) == 4 and parts[:2] == ["api", "companies"]:
            self._company(parts[2].upper(), parts[3], q)
            return
        self._error(404, "Uç nokta bulunamadı.")

    def _check_company(self, ticker: str) -> bool:
        """Backend company_or_404 davranışı: geçersiz ticker 400, işlenmemiş şirket 404."""
        if not TICKER_RE.match(ticker):
            self._error(400, "Geçersiz ticker: yalnızca harf, rakam, nokta ve tire kullanılabilir "
                             "(en fazla 10 karakter).")
            return False
        if company_record(ticker) is None or state_of(ticker) == "none":
            self._error(404, f"{ticker} henüz işlenmedi. Önce verisini çekin: "
                             f"POST /api/companies/{ticker}/ingest")
            return False
        return True

    def _company(self, ticker: str, what: str, q: dict[str, str]) -> None:
        if not self._check_company(ticker):
            return
        company = company_obj(ticker)
        st = state_of(ticker)
        d = DATA.get(ticker)
        full = st == "full" and d is not None
        has_fin = st in ("full", "fin") and d is not None

        if what == "freshness":
            if Handler.no_freshness:
                self._error(404, "Not Found")
                return
            self._delay(2.0)  # SEC'e tek istek
            self._json(freshness_of(ticker))
            return
        if what == "overview":
            if has_fin:
                ov = d["overview"] if full else d["overview_fin"]
                hidden = pending_of(ticker)
                visible = [f for f in d["filings"] if f["accession_no"] not in hidden][:5]
                keys = ("accession_no", "form", "filing_date", "report_date", "url")
                self._json({**ov, "latest_filings": [{k: f[k] for k in keys} for f in visible]})
            else:
                self._json({"company": company, "analyzed": False, "score": None, "key_metrics": [],
                            "latest_filings": [], "sentiment_summary": None, "risk_summary": None,
                            "analysis_updated_at": None, "disclaimer": DISCLAIMER})
            return
        if what == "facts":
            metrics = (d["facts"]["metrics"] + _context_facts(d["facts"]["metrics"])) if has_fin else []
            if q.get("metric"):
                metrics = [m for m in metrics if m["metric"] == q["metric"]]
            self._json({"company": company, "metrics": metrics, "disclaimer": DISCLAIMER})
            return
        if what == "ratios":
            if has_fin:
                self._json(d["ratios"])
            else:
                self._json({"company": company, "periods": [], "ratios": [], "disclaimer": DISCLAIMER})
            return
        if what == "score":
            self._json(score_of(ticker))
            return
        if what == "filings":
            filings = d["filings"] if has_fin else []
            hidden = pending_of(ticker)
            filings = [f for f in filings if f["accession_no"] not in hidden]
            if not full:
                filings = [{**f, "analyzed": False} for f in filings]
            form = q.get("form")
            if form:
                filings = [f for f in filings if f["form"] == form or f["form"] == f"{form}/A"]
            limit = int(q.get("limit") or 50)
            self._json({"company": company, "filings": filings[:limit], "disclaimer": DISCLAIMER})
            return
        if what == "sentiment":
            if full:
                self._json(d["sentiment"])
            else:
                self._json({"model": META["health"]["models"]["sentiment"], "sections": [],
                            "disclaimer": DISCLAIMER})
            return
        if what == "risk-changes":
            rc = d["risk_changes"] if full else None
            if rc and rc["old_filing"] is not None:
                self._json(rc)
            else:
                # v1.1: karşılaştırma yoksa old/new null, sayılar 0, değişiklik yok
                self._json({"old_filing": None, "new_filing": None,
                            "counts": {"added": 0, "removed": 0, "modified": 0, "unchanged": 0},
                            "changes": [], "disclaimer": DISCLAIMER})
            return
        if what == "export.csv":
            self._csv(ticker, d if has_fin else None, with_score=full or st == "fin")
            return
        self._error(404, "Uç nokta bulunamadı.")

    def _csv(self, ticker: str, d: dict | None, with_score: bool) -> None:
        buf = io.StringIO()
        w = csv.writer(buf, lineterminator="\r\n")
        w.writerow(["ticker", "cik", "section", "key", "label", "period_start", "period_end", "value",
                    "unit", "status", "xbrl_tag", "form", "accession_no", "filed"])
        cik = company_obj(ticker)["cik"]
        for m in (d["facts"]["metrics"] if d else []):
            for v in m["values"]:
                s = v["source"]
                w.writerow([ticker, cik, "fact", m["metric"], m["label"], v["period_start"] or "",
                            v["period_end"], v["value"], "USD", "ok", s["xbrl_tag"], s["form"],
                            s["accession_no"], s["filed"]])
        for r in (d["ratios"]["ratios"] if d else []):
            for v in r["values"]:
                w.writerow([ticker, cik, "ratio", r["key"], r["label"], "", v["period_end"],
                            "" if v["value"] is None else v["value"], r["unit"], v["status"], "",
                            "10-Q" if v.get("basis") == "ttm" else "10-K",
                            (v["inputs"][0]["accession_no"] if v["inputs"] else ""), ""])
        sc = score_of(ticker)
        if with_score and sc["total"] is not None:
            w.writerow([ticker, cik, "score", "total", "Toplam skor", "", sc["as_of_period"], sc["total"],
                        "points", "ok", "", "", "", ""])
        for c in (sc["components"] if with_score else []):
            w.writerow([ticker, cik, "score", c["key"], c["label"], "", sc["as_of_period"],
                        "" if c["score"] is None else c["score"], "points",
                        "ok" if c["available"] else "missing", "", "", "", ""])
        body = ("﻿" + buf.getvalue()).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/csv; charset=utf-8")
        self.send_header("Content-Disposition", f'attachment; filename="{ticker}-finsight.csv"')
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def _ask(self, ticker: str, body: dict) -> None:
        question = str(body.get("question") or "").strip()
        if not 1 <= len(question) <= 500:
            self._error(422, "Soru 1–500 karakter olmalıdır.")
            return
        if not self._check_company(ticker):
            return
        t0 = time.time()
        self._delay(3.0)  # yükleniyor animasyonu görünsün
        low = question.lower()
        advice = bool(ADVICE_RE.search(question))
        llm_model = META["health"]["models"]["llm"]["model"]
        emb_model = META["health"]["models"]["embedding"]

        def reply(answer: str, found: bool, sources: list, mode: str, model, extra_ms: int = 0,
                  warning: str | None = None, compatible: bool = True,
                  absence_claim: bool = False) -> None:
            scope = searched_scope(ticker, compatible)
            if mode == "not_found" and scope["chunks"] == 0:
                # v1.13 (Ö1): hiç parça aranmadıysa kapsam iddiası yok
                answer = ADVICE_NO_TEXT_ANSWER if advice else NO_TEXT_ANSWER
            elif advice:
                # v1.13: tavsiye niyetli + bulunamadı → tek sabit cümle (ret + kapsamlı bulunamadı)
                answer = (ADVICE_NOT_FOUND_ANSWER if mode == "not_found"
                          else f"{META['advice_refusal']}\n\n{answer}")
            out = {"question": question, "answer": answer, "found": found, "sources": sources,
                   "mode": mode, "model": model,
                   "latency_ms": int((time.time() - t0) * 1000) + extra_ms,
                   "advice_refused": advice, "disclaimer": DISCLAIMER,
                   "searched": scope,
                   # v1.15: yalnızca found=true ve mode="llm" iken true olabilir
                   "absence_claim": bool(absence_claim and found and mode == "llm")}
            if warning:
                out["warning"] = warning
            self._json(out)

        if state_of(ticker) != "full" or ticker not in DATA:
            # Metin analizi yok → parça yok → bulunamadı (backend answer_question ile aynı)
            reply(META["not_found_answer"], False, [], "not_found", emb_model)
            return
        if "gömme" in low:
            reply(META["not_found_answer"], False, [], "not_found", emb_model,
                  warning=META["embedding_mismatch_warning"], compatible=False)
            return
        if "bulunamadı" in low or "kripto" in low or "crypto" in low:
            reply(META["not_found_answer"], False, [], "not_found", emb_model)
            return
        entries = DATA[ticker]["ask"]
        chosen = next((e for e in entries if any(k in low for k in e["keywords"])), entries[0])
        if "alıntı" in low:
            # LLM yok: en ilgili alıntılar sırayla verilir; model = gömme modeli
            sources = chosen["sources"]
            answer = "\n".join(f"[{s['n']}] {s['text']}" for s in sources)
            # "alıntı hata": LLM açık ama cevap alınamadı (warning nedeni yazar)
            reply(answer, True, sources, "extractive", emb_model,
                  warning="LLM'den cevap alınamadı; bunun yerine en ilgili alıntılar "
                          "gösteriliyor." if "hata" in low else None)
            return
        if "temettü" in low or "dividend" in low:
            # v1.15: atıflı içerik + atıfsız yokluk iddiası → absence_claim: true
            answer = (f"{chosen['answer']} Kaynaklarda temettü politikasına ilişkin bilgi "
                      "bulunamadı.")
            reply(answer, True, chosen["sources"], "llm", llm_model, extra_ms=1400,
                  absence_claim=True)
            return
        reply(chosen["answer"], True, chosen["sources"], "llm", llm_model, extra_ms=1400)

    def _compare(self, raw: str) -> None:
        tickers = [t.strip().upper() for t in raw.split(",") if t.strip()]
        tickers = list(dict.fromkeys(tickers))
        if not 2 <= len(tickers) <= 4:
            self._error(400, "Karşılaştırma için 2–4 şirket seçin.")
            return
        for t in tickers:
            if not TICKER_RE.match(t) or company_record(t) is None or state_of(t) == "none":
                self._error(404, f"{t} henüz işlenmedi. Önce verisini çekin: POST /api/companies/{t}/ingest")
                return
        # v1.1: metin analizi gerekmez; finansal verisi olan her şirket karşılaştırılır
        ref_ratios = DATA[next(iter(DATA))]["ratios"]["ratios"]
        ratio_meta = [{"key": r["key"], "label": r["label"], "unit": r["unit"],
                       "higher_is_better": r["higher_is_better"]} for r in ref_ratios]
        companies = []
        for t in tickers:
            d = DATA.get(t)
            has_fin = d is not None and state_of(t) in ("full", "fin")
            sc = score_of(t)
            period_end = d["ratios"]["periods"][-1] if has_fin else None
            info = d["ratios"].get("period_info") if has_fin else None
            companies.append({
                "ticker": t, "name": company_obj(t)["name"],
                "period_end": period_end,
                # v1.4: son sütunun dayanağı ve dönemi (backend views.compare_view)
                "basis": info[-1]["basis"] if info else "annual", "as_of_period": period_end,
                "score": None if sc["total"] is None else {"total": sc["total"], "band": sc["band"]},
                "ratios": ({r["key"]: r["values"][-1]["value"] for r in d["ratios"]["ratios"]} if has_fin
                           else {m["key"]: None for m in ratio_meta}),
            })
        self._json({"ratio_meta": ratio_meta, "companies": companies, "disclaimer": DISCLAIMER})


def main() -> None:
    ap = argparse.ArgumentParser(description="FinSight AI demo sunucusu (sahte API + dist/)")
    ap.add_argument("port", nargs="?", type=int, default=8765)
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--latency", type=int, default=250, help="yapay gecikme (ms)")
    ap.add_argument("--empty", action="store_true",
                    help="hiç işlenmiş şirket olmadan başla (boş ana sayfa durumu)")
    ap.add_argument("--search-local", choices=["sec_user_agent_missing", "sec_unavailable"],
                    help="SEC şirket listesi alınamamış gibi davran (yalnızca yerel arama)")
    ap.add_argument("--no-freshness", action="store_true",
                    help="/freshness uç noktası yokmuş gibi davran (v1.3 öncesi sunucu)")
    ap.add_argument("--reject", default="",
                    help="v1.5 hata yanıtları: ingest-429, ingest-503, ask-429, post-403 (virgülle)")
    ap.add_argument("--job-analyze-false", default="",
                    help="v1.13: bu tickerların işi analyze=false çalışır (\"atlandı\" senaryosu; virgülle)")
    ap.add_argument("--queued-error", default="",
                    help="v1.13: bu tickerların işi kuyruktayken hata ile kapanır (Ö2; virgülle)")
    ap.add_argument("--foreign-filer", default="",
                    help="v1.14: listedeki ticker'ların işi foreign_filer (20-F + 6-K) ile biter (virgülle)")
    ap.add_argument("--no-score", default="",
                    help="v1.12: bu şirketler analiz edilmiş ama toplam skoru yok gibi döner (virgülle)")
    args = ap.parse_args()
    NO_SCORE.update(x.strip().upper() for x in args.no_score.split(",") if x.strip())
    JOB_ANALYZE_FALSE.update(x.strip().upper() for x in args.job_analyze_false.split(",") if x.strip())
    for tk in (x.strip().upper() for x in args.foreign_filer.split(",") if x.strip()):
        FOREIGN_FILERS[tk] = ("20-F", ["20-F", "6-K"])
    QUEUED_ERROR.update(x.strip().upper() for x in args.queued_error.split(",") if x.strip())
    Handler.reject = frozenset(x.strip() for x in args.reject.split(",") if x.strip())
    Handler.no_freshness = args.no_freshness
    Handler.search_reason = args.search_local
    if args.empty:
        with STATE_LOCK:
            for tk in STATE:
                STATE[tk] = "none"
    Handler.latency_ms = args.latency
    mimetypes.add_type("application/javascript", ".js")
    mimetypes.add_type("text/css", ".css")
    if not (DIST_DIR / "index.html").exists():
        print(f"Uyarı: {DIST_DIR}/index.html yok. Önce 'npm run build' (veya 'node build.mjs') çalıştırın.")
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"FinSight AI demo sunucusu: http://{args.host}:{args.port}  (kurgusal veri, Ctrl+C ile durdurun)")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
