"""Skor doğrulama verisi: evren (U2016), firma-yılları ve sonuç değişkenleri (FR-11).

``docs/dogrulama-plani.md`` §1–§4'ün uygulaması. Saf kısım (ayrıştırma, süzgeç, örnekleme,
firma-yılı ve sonuç etiketleri) ağsız test edilir; SEC'e erişen ince kabuk yalnızca
``SecClient`` (veya aynı arayüzde sahte istemci) kullanır (NFR-01…03: User-Agent, ≤ 8 istek/sn,
geri çekilme ve disk önbelleği SecClient'tadır). Veritabanı kullanılmaz.

Evren oluşturma (survivorship bias önlemi):
  1. 2016 ``full-index/2016/QTR{1..4}/company.idx`` dosyalarında formu tam olarak "10-K"
     olan başvuruların tekil CIK'leri = aday listesi.
  2. Adaylar CIK'e göre sıralanır ve ``random.Random(seed).shuffle`` ile karıştırılır.
  3. Karışık sırada her aday süzgeçlerden geçirilir (submissions'ta SIC var ve 6000–6799
     dışında; companyfacts'te FY2015 ve FY2016 için gelir, net kâr ve toplam varlık var);
     geçen ilk ``target`` aday örneklemdir. Rastgele permütasyonda süzgeçten geçen ilk k
     aday, süzgeçten geçenler kümesinden basit rastgele örnekle aynı dağılımdadır; böylece
     ~7000 adayın tamamı indirilmez. İncelenen aday ve süzgeç sayıları kaydedilir.
  Not: SIC, submissions'ın GÜNCEL değeridir (EDGAR geçmiş SIC tutmaz); sınırlılık olarak
  raporlanır.

Sonuçlar (plan §4), gözlem noktası ``t_FY`` için yalnızca sonraki başvurulardan:
  O1  FY+1 net kâr < 0 (FY+1 10-K'sının ``t_{FY+1}`` PIT görünümünde, "ilk raporlanan")
  O1b O1, yalnızca FY net kârı > 0 olan firma-yıllarda
  O2  ROA(FY+1) − ROA(FY) (her biri kendi PIT görünümünden)
  O3  ``t_FY``'den sonraki 24 ay içinde 8-K Item 1.03 (iflas)
FY+1 10-K yoksa O1/O2 sansürlüdür. ``t_FY + 24 ay`` veri tarihinden sonraysa veya şirket
olaysız biçimde o tarihten önce SEC'e başvuruyu bırakmışsa (son ``filingDate``) O3 sansürlüdür.
Olay = 2016-01-01 ve sonrasındaki ilk 8-K Item 1.03 (8-K/A hariç); daha eskiler "önceki iflas"
olarak kaydedilir, firma-yılı dışlamaz. İlk olaydan önce veya aynı gün t_FY'si olmayan
(yani olaydan sonraki) firma-yılları kullanılmaz (plan "Sapmalar", 1. inceleme).
Evren belirlenimcidir: geçici hata alan aday yeniden denenir, yine alınamazsa evren
oluşturma ``UniverseIncompleteError`` ile durur (CLI çıkış kodu 3).
"""

from __future__ import annotations

import random
import sys
from collections.abc import Callable, Iterable
from datetime import date

from .academic_scores import altman_z2, piotroski_f
from .edgar import older_filing_files, pad_cik, parse_filings, split_items
from .pit import (
    extra_items,
    filter_companyfacts,
    financial_score_at,
    fiscal_year_name,
    observation_points,
    prior_period_end,
    value_at,
)
from .ratios import is_prior_fiscal_year
from .scoring import FINANCIAL_SIC_RANGE
from .xbrl import extract_all

UNIVERSE_YEAR = 2016
SAMPLE_SIZE = 150
SEED = 20261202
REQUIRED_FISCAL_YEARS = (2015, 2016)
FIRST_OBS_FY = 2016
LAST_OBS_FY = 2023
O3_HORIZON_YEARS = 2  # 24 ay
BANKRUPTCY_ITEM = "1.03"
EVENTS_SINCE = date(2016, 1, 1)
INDEX_URL = "https://www.sec.gov/Archives/edgar/full-index/{year}/QTR{q}/company.idx"
UNIVERSE_FORM = "10-K"
SAMPLE_MAIN = "main"
SAMPLE_BANKRUPT = "bankrupt"
EXIT_INCOMPLETE = 3  # CLI: evren veya şirket verisi eksik
BASE_ITEMS = ("revenue", "net_income", "total_assets")

CENSOR_NO_NEXT = "FY+1 10-K yok (şirket raporlamayı bırakmış olabilir)"
CENSOR_NEXT_AFTER_DATA = "FY+1 10-K veri tarihinden sonra"
CENSOR_NEXT_NO_NI = "FY+1 net kâr değeri yok"
CENSOR_NO_ROA = "ROA hesaplanamadı"
CENSOR_O3_WINDOW = "24 aylık pencere veri tarihinden sonra bitiyor"
CENSOR_O3_STOPPED = "şirket 24 aylık pencere bitmeden SEC'e başvuruyu bıraktı (olaysız)"
EXCL_POST_EVENT = "iflas olayından sonraki firma-yılı"

FILTER_SIC_MISSING = "sic_missing"
FILTER_FINANCIAL = "financial_sic"
FILTER_XBRL = "xbrl_missing"


# --------------------------------------------------------------------------- company.idx


def parse_company_idx(text: str) -> list[dict]:
    """EDGAR ``company.idx`` → [{name, form, cik, date_filed, file_name}].

    Şirket adı sabit genişliklidir (başlıktaki "Form Type" sütununa kadar). Başlığın diğer
    sütun konumları veriyle HİZALI DEĞİLDİR (gerçek 2016 dosyasında CIK başlıkta 74., veride
    79. karakterde), bu yüzden satırın geri kalanı sağdan okunur: son üç alan CIK, tarih ve
    dosya adıdır; öncesi form türüdür (form türünde boşluk olabilir: "NT 10-K").
    Ayraç (---) satırından sonraki satırlar veridir; CIK'i sayı olmayan veya tarihi
    okunamayan satır atlanır."""
    lines = text.splitlines()
    header_idx = next((i for i, ln in enumerate(lines) if ln.startswith("Company Name")), None)
    if header_idx is None:
        raise ValueError("company.idx başlık satırı bulunamadı")
    form_col = lines[header_idx].index("Form Type")
    start = header_idx + 1
    while start < len(lines) and set(lines[start].strip()) <= {"-"} and lines[start].strip():
        start += 1
    out = []
    for ln in lines[start:]:
        if not ln.strip():
            continue
        name = ln[:form_col].strip()
        tokens = ln[form_col:].split()
        if len(tokens) < 4:
            continue
        form = " ".join(tokens[:-3])
        cik, filed, file_name = tokens[-3], tokens[-2], tokens[-1]
        if not cik.isdigit():
            continue
        try:
            filed_date = date.fromisoformat(filed)
        except ValueError:
            continue
        out.append({"name": name, "form": form, "cik": pad_cik(cik),
                    "date_filed": filed_date, "file_name": file_name})
    return out


def ten_k_candidates(rows: Iterable[dict], form: str = UNIVERSE_FORM) -> list[dict]:
    """Formu tam olarak ``form`` olan satırların tekil CIK'leri (CIK sıralı; ad ve ilk başvuru
    tarihi ilk görülen 10-K'dan)."""
    seen: dict[str, dict] = {}
    for r in rows:
        if r["form"] != form:
            continue
        prev = seen.get(r["cik"])
        if prev is None or r["date_filed"] < prev["date_filed"]:
            seen[r["cik"]] = {"cik": r["cik"], "name": r["name"],
                              "date_filed": r["date_filed"]}
    return [seen[k] for k in sorted(seen)]


def is_financial_sic(sic) -> bool:
    try:
        code = int(str(sic).strip())
    except (TypeError, ValueError):
        return False
    return FINANCIAL_SIC_RANGE[0] <= code <= FINANCIAL_SIC_RANGE[1]


def sic_code(submissions: dict) -> str | None:
    sic = str(submissions.get("sic") or "").strip()
    return sic if sic.isdigit() and int(sic) > 0 else None


def base_xbrl_years(cf: dict) -> dict[int, list[str]]:
    """{mali yıl: [eksik temel kalemler]} — tüm başvurular (yıllık seri, üretim kuralları)."""
    facts = extract_all(cf, years=0)
    years: dict[int, set] = {}
    for metric in BASE_ITEMS:
        for item in facts.get(metric) or []:
            years.setdefault(fiscal_year_name(item["period_end"]), set()).add(metric)
    return {fy: [m for m in BASE_ITEMS if m not in have] for fy, have in years.items()}


def has_base_xbrl(cf: dict, fiscal_years: Iterable[int] = REQUIRED_FISCAL_YEARS
                  ) -> tuple[bool, str | None]:
    """Verilen her mali yıl için gelir, net kâr ve toplam varlık var mı (plan §2)."""
    years = base_xbrl_years(cf)
    problems = []
    for fy in fiscal_years:
        missing = years.get(fy, list(BASE_ITEMS))
        if missing:
            problems.append(f"FY{fy}: {', '.join(missing)}")
    return (not problems), ("; ".join(problems) or None)


def sample_order(candidates: list[dict], seed: int = SEED) -> list[dict]:
    """Tohumlu permütasyon (CIK sıralı listeden; aynı aday listesi + tohum = aynı sıra)."""
    order = sorted(candidates, key=lambda c: c["cik"])
    random.Random(seed).shuffle(order)
    return order


# --------------------------------------------------------------------------- iflas olayları


def submission_pages(client, submissions: dict, since: date = EVENTS_SINCE) -> list[dict]:
    """filings.recent + ``since``'e uzanan filings.files sayfaları (sütunlu diziler)."""
    pages = [(submissions.get("filings") or {}).get("recent") or {}]
    for name in older_filing_files(submissions, since):
        pages.append(client.submissions_file(name))
    return pages


def _item_filings(pages: Iterable[dict], item: str) -> list[tuple[date, str]]:
    """Formu tam olarak "8-K" olan (8-K/A HARİÇ) ve ``items`` alanında ``item`` geçen
    başvurular: [(tarih, accession)] artan sırada."""
    out = set()
    for arrays in pages:
        if not arrays or not arrays.get("accessionNumber"):
            continue
        for f in parse_filings(arrays, forms={"8-K"}):
            if f["form"] == "8-K" and item in split_items(f["items"]):
                out.add((f["filing_date"], f["accession_no"]))
    return sorted(out)


def bankruptcy_events(pages: Iterable[dict], item: str = BANKRUPTCY_ITEM,
                      since: date = EVENTS_SINCE) -> list[date]:
    """Olay sayılan Item 1.03 8-K tarihleri: yalnızca ``filing_date ≥ since`` (2016-01-01;
    plan "Sapmalar", 1. inceleme). Artan, tekil. Daha eskiler ``prior_bankruptcies``."""
    return sorted({d for d, _ in _item_filings(pages, item) if d >= since})


def prior_bankruptcies(pages: Iterable[dict], item: str = BANKRUPTCY_ITEM,
                       since: date = EVENTS_SINCE) -> list[date]:
    """``since`` öncesindeki Item 1.03 8-K tarihleri ("önceki iflas"): yalnızca kayda geçer,
    firma-yılı dışlamaz ve O3 olayı sayılmaz."""
    return sorted({d for d, _ in _item_filings(pages, item) if d < since})


def first_bankruptcy_event(pages: Iterable[dict], item: str = BANKRUPTCY_ITEM,
                           since: date = EVENTS_SINCE) -> dict | None:
    """``since`` sonrasındaki ilk Item 1.03 8-K'sı: {"date", "accession_no"} (aynı gün birden
    çoksa accession sırası)."""
    hits = [(d, a) for d, a in _item_filings(pages, item) if d >= since]
    return {"date": hits[0][0], "accession_no": hits[0][1]} if hits else None


def last_filing_date(pages: Iterable[dict]) -> date | None:
    """Submissions sayfalarındaki (tüm formlar) en geç ``filingDate``; O3 sansürü için."""
    best = None
    for arrays in pages:
        for raw in (arrays or {}).get("filingDate") or []:
            try:
                d = date.fromisoformat(raw)
            except (TypeError, ValueError):
                continue
            if best is None or d > best:
                best = d
    return best


def cross_check(researcher_date: str | None, researcher_accession: str | None,
                sec_event: dict | None) -> dict:
    """Araştırmacı listesindeki 8-K tarihi ↔ SEC submissions'taki ilk Item 1.03 (uyarı; çalışmayı
    durdurmaz). status: "uyumlu" | "tarih farklı" | "SEC'te Item 1.03 yok" | "liste tarihi yok"."""
    sec_date = sec_event["date"].isoformat() if sec_event else None
    sec_accn = sec_event["accession_no"] if sec_event else None
    if sec_event is None:
        status = "SEC'te Item 1.03 yok"
    elif not researcher_date:
        status = "liste tarihi yok"
    elif researcher_date == sec_date:
        status = "uyumlu"
    else:
        status = "tarih farklı"
    return {"researcher_8k_date": researcher_date, "researcher_8k_accession": researcher_accession,
            "sec_first_8k_date": sec_date, "sec_first_8k_accession": sec_accn,
            "status": status, "warning": status not in ("uyumlu",)}


# --------------------------------------------------------------------------- firma-yılları


def _add_years(d: date, years: int) -> date:
    try:
        return d.replace(year=d.year + years)
    except ValueError:
        return d.replace(year=d.year + years, day=28)


def _val(item: dict | None) -> float | None:
    return float(item["value"]) if item is not None else None


def _piotroski_inputs(facts: dict, end: date, extra: dict) -> dict:
    begin = prior_period_end(facts, end)
    return {
        "net_income": value_at(facts, "net_income", end),
        "operating_cash_flow": value_at(facts, "operating_cash_flow", end),
        "total_assets": value_at(facts, "total_assets", end),
        "total_assets_begin": value_at(facts, "total_assets", begin),
        "long_term_debt": _val(extra.get("long_term_debt")),
        "long_term_debt_tag": (extra.get("long_term_debt") or {}).get("tag"),
        "equity_issuance": _val(extra.get("equity_issuance")),
        "current_assets": value_at(facts, "current_assets", end),
        "current_liabilities": value_at(facts, "current_liabilities", end),
        "gross_profit": value_at(facts, "gross_profit", end),
        "revenue": value_at(facts, "revenue", end),
    }


def academic_measures(cf_pit: dict, facts: dict, end: date) -> dict:
    """Altman Z″ ve Piotroski F (aynı PIT görünümünden; ``end`` = gözlem yılı dönem sonu)."""
    extra = extra_items(cf_pit, end)
    z = altman_z2(
        current_assets=value_at(facts, "current_assets", end),
        current_liabilities=value_at(facts, "current_liabilities", end),
        total_assets=value_at(facts, "total_assets", end),
        retained_earnings=_val(extra["retained_earnings"]),
        ebit=value_at(facts, "operating_income", end),
        book_equity=value_at(facts, "stockholders_equity", end),
        total_liabilities=value_at(facts, "total_liabilities", end),
    )
    prev_end = prior_period_end(facts, end)
    cur_in = _piotroski_inputs(facts, end, extra)
    prev_in = (_piotroski_inputs(facts, prev_end, extra_items(cf_pit, prev_end))
               if prev_end is not None else {})
    f = piotroski_f(cur_in, prev_in)
    return {"z2": z["z"], "z2_zone": z["zone"], "z2_missing": z["missing"],
            "z2_reason": z["reason"],
            # birincil F8 (EQ_OFFER hariç, ölçeklenmiş); F9 ham yalnızca 9 sinyal tamsa
            "f_score": f["f8"], "f9_raw": f["f9_raw"], "f_available": f["available"],
            "f_available8": f["available8"], "f_missing": f["missing"],
            "f_signals": f["signals"],
            "f_lever_tags": [cur_in.get("long_term_debt_tag"),
                             prev_in.get("long_term_debt_tag")]}


def _point_view(cf: dict, point: dict) -> dict:
    pit = filter_companyfacts(cf, point["t_fy"])
    res = financial_score_at(cf, point["t_fy"], point["period_end"], cf_pit=pit)
    res["cf_pit"] = pit
    return res


def build_firm_years(cf: dict, *, cik: str, name: str | None, sample: str = SAMPLE_MAIN,
                     events: Iterable[date] = (), data_date: date,
                     last_filing: date | None = None,
                     first_fy: int = FIRST_OBS_FY, last_fy: int = LAST_OBS_FY
                     ) -> tuple[list[dict], dict]:
    """Bir şirketin firma-yılı kayıtları (saf). Dönüş: (kayıtlar, özet sayımlar).

    events: Item 1.03 tarihleri; ``EVENTS_SINCE`` öncesi olanlar burada da yok sayılır
    (önceki iflas firma-yılı dışlamaz). İlk olaydan sonra / aynı gün t_FY'si olan firma-yılı
    dışlanır; O3 = (t, t + 24 ay] içindeki ilk olay. last_filing: şirketin SEC'e son başvuru
    tarihi (tüm formlar); olaysız ve last_filing < t + 24 ay ise O3 sansürlü."""
    events = sorted({e for e in events if e >= EVENTS_SINCE})
    first_event = events[0] if events else None
    points = observation_points(cf)
    summary = {"observation_points": 0, "excluded_post_event": 0, "excluded_after_data": 0,
               "score_unavailable": 0}
    views: dict[date, dict] = {}

    def view(p: dict) -> dict:
        if p["period_end"] not in views:
            views[p["period_end"]] = _point_view(cf, p)
        return views[p["period_end"]]

    records = []
    for p in points:
        if not first_fy <= p["fiscal_year"] <= last_fy:
            continue
        summary["observation_points"] += 1
        if p["t_fy"] > data_date:
            summary["excluded_after_data"] += 1
            continue
        if first_event is not None and first_event <= p["t_fy"]:
            summary["excluded_post_event"] += 1
            continue
        v = view(p)
        end = v["period_end"] if v["reason"] is None else p["period_end"]
        facts = v["facts"]
        ni = value_at(facts, "net_income", end) if v["reason"] is None else None
        roa = v["ratios"].get("roa")
        rec = {
            "cik": cik, "name": name, "sample": sample, "fiscal_year": p["fiscal_year"],
            "period_end": p["period_end"].isoformat(), "t_fy": p["t_fy"].isoformat(),
            "accession_no": p["accession_no"], "form": p["form"],
            "amendment_only": p["amendment_only"],
            "score": v["total"], "band": v["band"], "coverage": v["coverage"],
            "score_reason": v["reason"], "missing_components": v["missing_components"],
            "roa": roa, "net_margin": v["ratios"].get("net_margin"), "net_income": ni,
        }
        if v["total"] is None:
            summary["score_unavailable"] += 1
        if v["reason"] is None:
            rec.update(academic_measures(v["cf_pit"], facts, end))
        else:
            rec.update({"z2": None, "z2_zone": None, "z2_missing": [], "z2_reason": v["reason"],
                        "f_score": None, "f9_raw": None, "f_available": 0,
                        "f_available8": 0, "f_missing": [], "f_signals": {},
                        "f_lever_tags": [None, None]})
        rec.update(_outcomes(cf, p, points, v, ni, roa, events, data_date, view,
                             last_filing))
        records.append(rec)
    return records, summary


def _outcomes(cf: dict, p: dict, points: list[dict], v: dict, ni: float | None,
              roa: float | None, events: list[date], data_date: date,
              view: Callable[[dict], dict], last_filing: date | None = None) -> dict:
    nxt = next((q for q in points if is_prior_fiscal_year(p["period_end"], q["period_end"])),
               None)
    out: dict = {"next_t_fy": None, "next_net_income": None, "next_roa": None,
                 "o1": None, "o1b": None, "o2": None, "o1_censor": None, "o2_censor": None}
    if nxt is None:
        out["o1_censor"] = out["o2_censor"] = CENSOR_NO_NEXT
    elif nxt["t_fy"] > data_date:
        out["o1_censor"] = out["o2_censor"] = CENSOR_NEXT_AFTER_DATA
    else:
        nv = view(nxt)
        out["next_t_fy"] = nxt["t_fy"].isoformat()
        if nv["reason"] is None:
            out["next_net_income"] = value_at(nv["facts"], "net_income", nv["period_end"])
            out["next_roa"] = nv["ratios"].get("roa")
        if out["next_net_income"] is None:
            out["o1_censor"] = CENSOR_NEXT_NO_NI
        else:
            out["o1"] = int(out["next_net_income"] < 0)
            if ni is not None and ni > 0:
                out["o1b"] = out["o1"]
        if out["next_roa"] is None or roa is None:
            out["o2_censor"] = CENSOR_NO_ROA
        else:
            out["o2"] = out["next_roa"] - roa
    out.update(o3_outcome(p["t_fy"], events, data_date, last_filing))
    return out


def o3_outcome(t: date, events: Iterable[date], data_date: date,
               last_filing: date | None = None) -> dict:
    """O3 etiketi (plan §4): (t, t + 24 ay] içindeki ilk Item 1.03 olayı → 1; pencere veri
    tarihinden sonra bitiyorsa veya şirket olaysız biçimde pencere bitmeden başvuruyu
    bıraktıysa sansürlü (None + neden); aksi halde 0. ``events`` artan sırada olmalı.
    Dönüş: {"o3", "o3_event_date", "o3_censor"}. E3 (``finsight.backtest_ttm``) aynı kuralı
    gözlem noktası t_Q ile kullanır."""
    horizon = _add_years(t, O3_HORIZON_YEARS)
    hit = [e for e in events if t < e <= horizon]
    if hit:
        return {"o3": 1, "o3_event_date": hit[0].isoformat(), "o3_censor": None}
    if horizon > data_date:
        return {"o3": None, "o3_event_date": None, "o3_censor": CENSOR_O3_WINDOW}
    if last_filing is not None and last_filing < horizon:
        return {"o3": None, "o3_event_date": None, "o3_censor": CENSOR_O3_STOPPED}
    return {"o3": 0, "o3_event_date": None, "o3_censor": None}


# --------------------------------------------------------------------------- SEC kabuğu


def _status(exc: Exception) -> int | None:
    return getattr(exc, "status", None)


def _is_transient(exc: Exception) -> bool:
    """Yeniden denemeye değer hata: 429 / 5xx, 403 (SEC hız sınırını 403 ile de bildirir), 200
    (JSON yerine bakım sayfası) veya durum kodu olmayan ağ hatası (SecClient httpx istisnalarını
    sarmaz). Diğer 4xx ve programlama / veri hataları (ValueError, KeyError…) belirlenimcidir."""
    from .sec_client import SecError

    status = _status(exc)
    if status is not None:
        return status in (200, 403, 429, 500, 502, 503, 504)
    try:
        from httpx import TransportError
    except ImportError:
        return isinstance(exc, (SecError, OSError))
    return isinstance(exc, (SecError, OSError, TransportError))


def _progress(stream, text: str) -> None:
    if stream is not None:
        print(text, file=stream, flush=True)


def load_candidates(client, year: int = UNIVERSE_YEAR) -> list[dict]:
    rows: list[dict] = []
    for q in (1, 2, 3, 4):
        body = client.get_bytes(INDEX_URL.format(year=year, q=q))
        rows.extend(parse_company_idx(body.decode("latin-1")))
    return ten_k_candidates(rows)


class UniverseIncompleteError(RuntimeError):
    """Evren oluşturma tamamlanmadı: geçici hata alan adaylar yeniden denemeden sonra da
    alınamadı (plan "Sapmalar": aday sessizce atlanmaz). ``failed``: [{cik, error}]."""

    def __init__(self, failed: list[dict]) -> None:
        ciks = ", ".join(f["cik"] for f in failed)
        super().__init__(f"evren oluşturma tamamlanmadı; SEC'ten alınamayan aday(lar): {ciks}")
        self.failed = failed


def _classify(client, cand: dict, required_years: tuple[int, ...]) -> dict:
    """Tek aday: {"reason": None | FILTER_*, "detail", "sic", "name"}. 404 kalıcıdır
    (submissions yok → SIC yok; companyfacts yok → XBRL yok); diğer hatalar yükselir."""
    cik = cand["cik"]
    try:
        subs = client.submissions(cik)
    except Exception as exc:  # noqa: BLE001
        if _status(exc) == 404:
            return {"reason": FILTER_SIC_MISSING, "detail": "submissions yok"}
        raise
    sic = sic_code(subs)
    if sic is None:
        return {"reason": FILTER_SIC_MISSING, "detail": None}
    if is_financial_sic(sic):
        return {"reason": FILTER_FINANCIAL, "detail": None, "sic": sic}
    try:
        cf = client.companyfacts(cik)
    except Exception as exc:  # noqa: BLE001
        if _status(exc) == 404:
            return {"reason": FILTER_XBRL, "detail": "companyfacts yok"}
        raise
    ok, detail = has_base_xbrl(cf, required_years)
    if not ok:
        return {"reason": FILTER_XBRL, "detail": detail}
    return {"reason": None, "sic": sic, "name": subs.get("name") or cand["name"]}


UNIVERSE_RETRIES = 3          # SecClient'ın kendi geri çekilmesine ek, aday düzeyinde
UNIVERSE_RETRY_WAIT = 5.0     # sn; 5, 10, 20


def build_universe(client, *, target: int = SAMPLE_SIZE, seed: int = SEED,
                   year: int = UNIVERSE_YEAR,
                   required_years: Iterable[int] = REQUIRED_FISCAL_YEARS,
                   candidates: list[dict] | None = None, progress=sys.stderr,
                   retries: int = UNIVERSE_RETRIES, retry_wait: float = UNIVERSE_RETRY_WAIT,
                   sleep: Callable[[float], None] | None = None) -> dict:
    """Ana evreni oluşturur (modül belgesindeki yöntem). Dönüş JSON'a yazılabilir sözlüktür.

    Belirlenimcilik: geçici hata alan aday ``retries`` kez (artan bekleme) yeniden denenir;
    yine alınamazsa yürüyüş hedefe kadar sürdürülür ve sonunda ``UniverseIncompleteError``
    yükselir (hatalı CIK'ler listelenir). Eksik bir evren döndürülmez."""
    import time

    sleep = sleep or time.sleep
    required_years = tuple(required_years)
    if candidates is None:
        candidates = load_candidates(client, year)
    order = sample_order(candidates, seed)
    counts = {FILTER_SIC_MISSING: 0, FILTER_FINANCIAL: 0, FILTER_XBRL: 0}
    selected, rejected, failed = [], [], []
    examined = retried = 0
    for cand in order:
        if len(selected) >= target:
            break
        examined += 1
        cik = cand["cik"]
        result, last_exc = None, None
        for attempt in range(retries + 1):
            try:
                result = _classify(client, cand, required_years)
                break
            except Exception as exc:  # noqa: BLE001 - geçici hata: yeniden dene
                last_exc = exc
                if attempt < retries:
                    retried += 1
                    _progress(progress, f"  evren: {cik} alınamadı ({exc}); yeniden "
                                        f"deneniyor ({attempt + 1}/{retries})")
                    sleep(retry_wait * (2 ** attempt))
        if result is None:
            failed.append({"cik": cik, "error": str(last_exc)[:200]})
            continue
        if result["reason"] is not None:
            counts[result["reason"]] += 1
            rejected.append({"cik": cik, "reason": result["reason"],
                             **({"detail": result["detail"]} if result.get("detail") else {}),
                             **({"sic": result["sic"]} if result.get("sic") else {})})
            continue
        selected.append({"cik": cik, "name": result["name"], "sic": result["sic"],
                         "first_10k_filed": cand["date_filed"].isoformat()})
        _progress(progress, f"  evren: {len(selected)}/{target} seçildi "
                            f"({examined} aday incelendi)")
    if failed:
        raise UniverseIncompleteError(failed)
    return {
        "year": year, "form": UNIVERSE_FORM, "seed": seed, "target": target,
        "required_fiscal_years": list(required_years),
        "method": ("CIK sıralı aday listesinin tohumlu permütasyonunda sırayla süzgeç; "
                   "geçen ilk 'target' aday (süzgeçten geçenlerden basit rastgele örnekle "
                   "eşdeğer dağılım)"),
        "candidates_total": len(candidates), "examined": examined,
        "filter_counts": counts, "passed": len(selected), "retries_used": retried,
        "short_of_target": len(selected) < target,
        "companies": selected, "rejected": rejected,
    }


def collect_company(client, cik: str, name: str | None, sample: str, *, data_date: date,
                    first_fy: int = FIRST_OBS_FY, last_fy: int = LAST_OBS_FY,
                    listed: dict | None = None) -> dict:
    """Bir şirket için companyfacts + submissions (+ ek sayfalar) → firma-yılları.

    listed: iflas listesi satırı (researcher_8k_date / researcher_8k_accession) verilirse
    SEC'ten bulunan ilk Item 1.03 ile çapraz kontrol (``cross_check``) eklenir."""
    subs = client.submissions(cik)
    cf = client.companyfacts(cik)
    pages = submission_pages(client, subs)
    events = bankruptcy_events(pages)
    first = first_bankruptcy_event(pages)
    last = last_filing_date(pages)
    sic = sic_code(subs)
    records, summary = build_firm_years(cf, cik=pad_cik(cik), name=name or subs.get("name"),
                                        sample=sample, events=events, data_date=data_date,
                                        last_filing=last, first_fy=first_fy, last_fy=last_fy)
    return {"cik": pad_cik(cik), "name": name or subs.get("name"), "sample": sample,
            "sic": sic, "financial_sic": is_financial_sic(sic),
            "bankruptcy_events": [d.isoformat() for d in events],
            "prior_bankruptcies": [d.isoformat() for d in prior_bankruptcies(pages)],
            "last_filing_date": last.isoformat() if last else None,
            "first_bankruptcy_event": first["date"].isoformat() if first else None,
            **({"cross_check": cross_check(listed.get("researcher_8k_date"),
                                           listed.get("researcher_8k_accession"), first)}
               if listed is not None else {}),
            "firm_years": len(records), **summary, "records": records}


def collect_all(client, companies: list[dict], sample: str, *, data_date: date,
                progress=sys.stderr, exclude_financial: bool = False,
                retries: int = UNIVERSE_RETRIES, retry_wait: float = UNIVERSE_RETRY_WAIT,
                sleep: Callable[[float], None] | None = None) -> dict:
    """Şirket listesini toplar; hata şirket başına yakalanır ve kayda geçer.

    Yalnızca geçici hatada (``_is_transient``) şirket ``retries`` kez (artan bekleme) yeniden denenir.
    Yine alınamazsa ``errors``'a yazılır; CLI bunu ``report_errors`` ile bildirir (kod 3)."""
    import time

    sleep = sleep or time.sleep
    records, infos, errors = [], [], []
    for i, c in enumerate(companies, 1):
        cik = c.get("cik")
        got, last_exc = None, None
        for attempt in range(retries + 1):
            try:
                got = collect_company(client, cik, c.get("name"), sample, data_date=data_date,
                                      listed=c if "researcher_8k_date" in c else None)
                break
            except Exception as exc:  # noqa: BLE001 - tek şirket tüm çalışmayı düşürmez
                last_exc = exc
                if not _is_transient(exc):
                    break
                if attempt < retries:
                    _progress(progress, f"  [{sample}] {cik} alınamadı ({exc}); yeniden "
                                        f"deneniyor ({attempt + 1}/{retries})")
                    sleep(retry_wait * (2 ** attempt))
        if got is None:
            errors.append({"cik": str(cik), "name": c.get("name"),
                           "error": str(last_exc)[:300]})
            _progress(progress, f"  [{sample}] {i}/{len(companies)} {cik}: HATA {last_exc}")
            continue
        recs = got.pop("records")
        cc = got.get("cross_check")
        if cc and cc["warning"]:
            _progress(progress, f"  UYARI çapraz kontrol {cik}: {cc['status']} (liste "
                                f"{cc['researcher_8k_date']}, SEC {cc['sec_first_8k_date']})")
        if exclude_financial and got["financial_sic"]:
            got["excluded"] = "finans SIC (6000–6799)"
            got["firm_years"] = 0
            recs = []
        infos.append(got)
        records.extend(recs)
        _progress(progress, f"  [{sample}] {i}/{len(companies)} {cik} "
                            f"{(got['name'] or '')[:40]}: {len(recs)} firma-yılı")
    return {"records": records, "companies": infos, "errors": errors}


def report_errors(dataset: dict, stream=None) -> int:
    """Alınamayan şirketleri yazar (plan "Sapmalar": hata sonuçların başında belirtilir).

    Dönüş: CLI çıkış kodu; hata yoksa 0, veri eksikse ``EXIT_INCOMPLETE``."""
    stream = stream or sys.stderr
    failed = [(sample, e) for sample in (SAMPLE_MAIN, SAMPLE_BANKRUPT)
              for e in (dataset.get(sample) or {}).get("errors") or []]
    if not failed:
        return 0
    print(f"UYARI: veri eksik; SEC'ten alınamayan şirket: {len(failed)}", file=stream)
    for sample, e in failed:
        print(f"  [{sample}] {e['cik']}: {e['error']}", file=stream)
    return EXIT_INCOMPLETE


# --------------------------------------------------------------------------- ortak CLI


DEFAULT_JSON_TTL = 7 * 24 * 3600  # doğrulama çalışması: companyfacts / submissions 7 gün


def add_common_args(parser) -> None:
    """``bench_validity`` ve ``backtest`` için ortak seçenekler."""
    parser.add_argument("--universe-in", help="Önceden oluşturulmuş evren JSON'u (SEC'e "
                        "evren için gidilmez)")
    parser.add_argument("--universe-out", help="Oluşturulan evreni bu JSON'a yaz")
    parser.add_argument("--target", type=int, default=SAMPLE_SIZE,
                        help=f"Ana evren örneklem büyüklüğü (varsayılan {SAMPLE_SIZE})")
    parser.add_argument("--seed", type=int, default=SEED, help=f"Tohum (varsayılan {SEED})")
    parser.add_argument("--limit", type=int, help="Duman testi: ana evrenden ve iflas "
                        "listesinden en fazla N şirket")
    parser.add_argument("--bankrupt-list", help="İflas ek örneği JSON'u: [{cik, name}]")
    parser.add_argument("--records-in", help="Toplanmış firma-yılı JSON'u (SEC'e gidilmez)")
    parser.add_argument("--records-out", help="Toplanan firma-yıllarını bu JSON'a yaz")
    parser.add_argument("--json", help="Sonuç metriklerini bu JSON'a yaz")
    parser.add_argument("--cache-dir", help="SEC disk önbelleği klasörü (varsayılan "
                        "SEC_CACHE_DIR / backend/.sec_cache)")
    parser.add_argument("--json-ttl", type=int, default=DEFAULT_JSON_TTL,
                        help="submissions/companyfacts önbellek süresi, sn (en az 300)")
    parser.add_argument("--data-date", type=date.fromisoformat,
                        help="Veri tarihi (YYYY-AA-GG; sansür için; varsayılan bugün)")
    parser.add_argument("--n-boot", type=int, default=1000, help="Bootstrap tekrar sayısı")


def make_client(cache_dir: str | None, json_ttl: int):
    """SecClient: tanımlayıcı User-Agent, paylaşılan ≤ 8 istek/sn sınırı, disk önbelleği
    (NFR-01…03). Ağ yalnızca bu istemciyle."""
    from .config import get_cache_dir, get_max_rps, get_user_agent
    from .rate_limiter import shared_file_limiter
    from .sec_client import FileCache, SecClient

    directory = cache_dir or get_cache_dir()
    return SecClient(get_user_agent(), limiter=shared_file_limiter(directory, get_max_rps()),
                     cache=FileCache(directory, json_ttl_seconds=max(300, json_ttl)))


def _read_json(path: str):
    import json

    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path: str, data) -> None:
    import json
    import os

    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, default=str)


def load_bankrupt_list(path: str) -> list[dict]:
    """İflas ek örneği listesi: ``{"companies": [{name, cik, sic?, researcher_8k_date?,
    researcher_8k_accession?}]}`` (docs/olcumler/dogrulama-iflas-listesi.json) veya düz dizi
    ``[{cik, name}]``. CIK sayı veya metin; geçersiz satır ValueError. Araştırmacı tarihi
    yalnızca çapraz kontrol içindir; olay etiketi SEC submissions'tan alınır."""
    data = _read_json(path)
    rows = data.get("companies") if isinstance(data, dict) else data
    if not isinstance(rows, list):
        raise ValueError("iflas listesi {\"companies\": [...]} veya JSON dizisi olmalı")
    out = []
    for r in rows:
        if not isinstance(r, dict) or r.get("cik") in (None, ""):
            raise ValueError(f"iflas listesinde geçersiz satır: {r!r}"[:200])
        out.append({"cik": pad_cik(r["cik"]), "name": r.get("name"),
                    "researcher_8k_date": r.get("researcher_8k_date"),
                    "researcher_8k_accession": r.get("researcher_8k_accession")})
    return out


def gather(args, *, client_factory: Callable[[], object] | None = None,
           progress=sys.stderr) -> dict:
    """Ortak adım: evren → ana örnek ve iflas ek örneği firma-yılları.

    ``--records-in`` verilirse SEC'e gidilmez. client_factory: testte sahte istemci.
    Dönüş: {"data_date", "universe", "main": {records, companies, errors},
    "bankrupt": {...} | None}.
    """
    if args.records_in:
        data = _read_json(args.records_in)
        if args.data_date and args.data_date.isoformat() != data.get("data_date"):
            _progress(progress, f"UYARI: --data-date {args.data_date.isoformat()} verildi ama "
                                f"kayıtlar {data.get('data_date')} veri tarihiyle toplanmış; "
                                "kayıttaki tarih geçerlidir.")
        return data
    data_date = args.data_date or date.today()
    source = "--data-date" if args.data_date else "bugün (varsayılan; tekrarlanabilirlik için "        "--data-date verin)"
    _progress(progress, f"Veri tarihi: {data_date.isoformat()} ({source})")
    client = (client_factory or (lambda: make_client(args.cache_dir, args.json_ttl)))()
    target = args.target if args.limit is None else min(args.target, args.limit)
    if args.universe_in:
        universe = _read_json(args.universe_in)
    else:
        _progress(progress, "Evren oluşturuluyor (2016 company.idx, 10-K)…")
        universe = build_universe(client, target=target, seed=args.seed, progress=progress)
        if args.universe_out:
            write_json(args.universe_out, universe)
    companies = list(universe.get("companies") or [])
    if args.limit is not None:
        companies = companies[:args.limit]
    _progress(progress, f"Ana evren: {len(companies)} şirket toplanıyor…")
    main_part = collect_all(client, companies, SAMPLE_MAIN, data_date=data_date,
                            progress=progress)
    bankrupt_part = None
    if args.bankrupt_list:
        bl = load_bankrupt_list(args.bankrupt_list)
        if args.limit is not None:
            bl = bl[:args.limit]
        _progress(progress, f"İflas ek örneği: {len(bl)} şirket toplanıyor…")
        bankrupt_part = collect_all(client, bl, SAMPLE_BANKRUPT, data_date=data_date,
                                    progress=progress, exclude_financial=True)
    summary = {k: v for k, v in universe.items() if k != "rejected"}
    dataset = {"data_date": data_date.isoformat(), "data_date_source": source,
               "universe": summary,
               "main": main_part, "bankrupt": bankrupt_part,
               "sec_requests": getattr(client, "request_count", None)}
    if args.records_out:
        write_json(args.records_out, dataset)
    return dataset


def cross_check_table(part: dict | None) -> list[dict]:
    """İflas ek örneği için çapraz kontrol satırları (araştırmacı tarihi ↔ SEC ilk Item 1.03)."""
    rows = []
    for info in (part or {}).get("companies") or []:
        cc = info.get("cross_check")
        if cc is not None:
            rows.append({"cik": info["cik"], "name": info.get("name"), **cc})
    return rows


def print_cross_check(rows: list[dict]) -> None:
    if not rows:
        return
    bad = [r for r in rows if r["warning"]]
    print(f"  Çapraz kontrol (liste 8-K tarihi ↔ SEC ilk Item 1.03): {len(rows) - len(bad)}/"
          f"{len(rows)} uyumlu")
    for r in bad:
        print(f"    UYARI {r['cik']} {(r.get('name') or '')[:30]}: {r['status']} "
              f"(liste {r['researcher_8k_date']}, SEC {r['sec_first_8k_date']})")
