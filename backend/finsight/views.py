"""API yanıtlarını düz sözlüklerden kuran SAF katman (docs/api-contract.md).

fastapi/sqlalchemy içe aktarılmaz; ``repository.py`` veritabanı satırlarını düz sözlüklere
çevirir, bu modül sözleşmedeki JSON şekillerini üretir. Bütün çıktılar ``json_safe`` ile
JSON'a hazır hale getirilir: tarih → ISO 8601, numpy/Decimal → float/int, NaN → None.

Girdi sözlükleri:
- company: ``{ticker, cik, name, sic, sic_description, fiscal_year_end, exchanges,
  analysis_updated_at}``
- filing: ``{accession_no, form, filing_date, report_date, url, items, analyzed}``
- facts: ``dict[metric, list[FactItem]]`` (bkz. docs/modul-arayuzleri.md)
- score: ``scoring.compute_score`` çıktısı (veya onun JSON'dan okunmuş hali)
- sentiment bölümleri: ``{filing, item_code, title, char_start, model, sentences:
  [{sentence, label, score}]}``
- risk: ``{old_filing, new_filing, counts, changes}``
"""

from __future__ import annotations

import csv
import io
import math
from collections.abc import Sequence
from typing import Any
from datetime import date, datetime
from decimal import Decimal

import numpy as np

from . import DISCLAIMER
from .analyze import latest_annual_summaries
from .edgar import item_label, pad_cik, split_items
from .ratios import RATIO_DEFS
from .reliability import reliability_for_view
from .scoring import (METHOD_VERSION, WEIGHTS_VERSION, applicability, coverage_fields,
                      is_financial_only)
from .sentiment import summarize
from .validation_summary import validation_view
from .xbrl import BASIS_ANNUAL, BASIS_TTM, DERIVED_TAG, METRIC_LABELS, METRICS, yoy_ratio

KEY_METRICS = ("revenue", "net_income", "operating_cash_flow", "total_assets",
               "total_liabilities", "stockholders_equity")
LATEST_FILINGS = 5
EXPORT_COLUMNS = ("ticker", "cik", "section", "key", "label", "period_start", "period_end",
                  "value", "unit", "status", "xbrl_tag", "form", "accession_no", "filed")
ZERO_RISK_COUNTS = {"added": 0, "removed": 0, "modified": 0, "unchanged": 0}
# Aşama 4 öncesi (yalnızca yıllık, 7 bileşen) skor kayıtlarının yöntem sürümü.
LEGACY_V1_METHOD_VERSION = "v1-2026-11"


# --------------------------------------------------------------------------- JSON güvenliği


def _iso_datetime(value: datetime) -> str:
    if value.tzinfo is None:  # veritabanında UTC saklanır
        return value.replace(microsecond=0).isoformat() + "Z"
    return value.isoformat(timespec="seconds")


def json_safe(obj) -> Any:
    """JSON'a güvenli dönüşüm: date→ISO, numpy→float/int, Decimal→float, NaN/inf→None."""
    if obj is None or isinstance(obj, (str, bool)):
        return obj
    if isinstance(obj, (bool, np.bool_)):
        return bool(obj)
    if isinstance(obj, (int, np.integer)):
        return int(obj)
    if isinstance(obj, (float, np.floating, Decimal)):
        value = float(obj)
        return value if math.isfinite(value) else None
    if isinstance(obj, datetime):
        return _iso_datetime(obj)
    if isinstance(obj, date):
        return obj.isoformat()
    if isinstance(obj, np.ndarray):
        return [json_safe(x) for x in obj.tolist()]
    if isinstance(obj, dict):
        return {str(k): json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set, frozenset)):
        return [json_safe(x) for x in obj]
    return str(obj)


def _num(value) -> float | None:
    """Sayısal değer → float (None, NaN → None)."""
    if value is None:
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _iso(value) -> str | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return _iso_datetime(value)
    if isinstance(value, date):
        return value.isoformat()
    return str(value)


# --------------------------------------------------------------------------- ortak nesneler


def company_view(company: dict) -> dict:
    exchanges = company.get("exchanges") or []
    return {
        "ticker": company.get("ticker"),
        "cik": company.get("cik"),
        "name": company.get("name"),
        "sic": company.get("sic"),
        "sic_description": company.get("sic_description"),
        "fiscal_year_end": company.get("fiscal_year_end"),
        "exchanges": [str(e) for e in exchanges],
    }


def filing_ref(filing: dict | None) -> dict | None:
    if not filing:
        return None
    return {
        "accession_no": filing.get("accession_no"),
        "form": filing.get("form"),
        "filing_date": _iso(filing.get("filing_date")),
        "report_date": _iso(filing.get("report_date")),
        "url": filing.get("url"),
    }


def filing_folder_url(cik, accession_no: str | None) -> str | None:
    """Başvuru klasörü: https://www.sec.gov/Archives/edgar/data/{cik sıfırsız}/{accession tiresiz}/"""
    if cik is None or not accession_no:
        return None
    try:
        cik_int = int(pad_cik(cik))
    except ValueError:
        return None
    return f"https://www.sec.gov/Archives/edgar/data/{cik_int}/{accession_no.replace('-', '')}/"


def _part_view(part: dict, cik=None) -> dict:
    return {"role": part.get("role"), "metric": part.get("metric"),
            "xbrl_tag": f"us-gaap:{part.get('tag')}", "form": part.get("form"),
            "accession_no": part.get("accession_no"),
            "period_start": _iso(part.get("period_start")),
            "period_end": _iso(part.get("period_end")), "value": _num(part.get("value")),
            "restated": bool(part.get("restated")),
            "original_value": _num(part.get("original_value")),
            "url": filing_folder_url(cik, part.get("accession_no"))}


def source_view(item: dict, cik=None) -> dict:
    """Bir FactItem'in kaynağı (NFR-06). Türetilmiş değerde xbrl_tag "derived".

    url: başvuru klasörü (cik verilmişse; sözleşme v1.1).
    v1.4: TTM noktasında ``basis: "ttm"`` ve ``parts`` (hesaba giren her parça: role annual /
    ytd_current / ytd_prior, etiket, accession, dönem, değer); ``derived_from`` yine etiket
    listesidir (türetilmiş TTM'de kullanılan etiketler).
    """
    tag = item.get("tag")
    derived = tag == DERIVED_TAG
    basis = item.get("basis") or BASIS_ANNUAL
    raw = list(item.get("derived_from") or [])
    parts = [p for p in raw if isinstance(p, dict)]
    tags = [p for p in raw if not isinstance(p, dict)]
    if parts and derived:
        tags = sorted({str(p["tag"]) for p in parts if p.get("tag")})
    out = {
        "xbrl_tag": DERIVED_TAG if derived else f"us-gaap:{tag}",
        "form": item.get("form"),
        "accession_no": item.get("accession_no"),
        "filed": _iso(item.get("filed")),
        "derived_from": tags if derived else None,
        "url": filing_folder_url(cik, item.get("accession_no")),
    }
    if basis == BASIS_TTM:
        out["basis"] = BASIS_TTM
        out["parts"] = [_part_view(p, cik) for p in parts]
    return out


# --------------------------------------------------------------------------- finansal


def _valued(series: Sequence[dict]) -> list[dict]:
    """Değeri olan dönemler, eskiden yeniye (değersiz dönem listelenmez; sözleşme v1.1)."""
    return sorted((i for i in series if _num(i.get("value")) is not None),
                  key=lambda i: i["period_end"])


def _fact_values(series: Sequence[dict], cik=None) -> list[dict]:
    ordered = _valued(series)
    changes = yoy_ratio(ordered)
    return [{
        "period_start": _iso(item.get("period_start")),
        "period_end": _iso(item["period_end"]),
        "value": _num(item.get("value")),
        "yoy": _num(change),
        "source": source_view(item, cik),
    } for item, change in zip(ordered, changes)]


QUARTERS_DEFAULT = 8
QUARTERS_MAX = 12
REASON_NO_QUARTERLY = ("Çeyreklik veri henüz çekilmedi; şirketi güncelleyin (veri çekme "
                       "çeyreklik seriyi de hesaplar).")


def _quarter_value_view(v: dict, cik) -> dict:
    """Sözleşme v1.7 değer öğesi: değer, QoQ / YoY, yöntem, kaynak ve türetme parçaları."""
    has_source = v.get("accession_no") is not None
    parts = v.get("parts")
    return {
        "period_end": _iso(v.get("period_end")),
        "value": _num(v.get("value")),
        "qoq": _num(v.get("qoq")),
        "yoy": _num(v.get("yoy")),
        "method": v.get("method"),
        "source": source_view(v, cik) if has_source else None,
        "parts": ([_part_view(p, cik) for p in parts]
                  if parts else None),
        "reason": v.get("reason"),
    }


def quarters_view(company: dict, data: dict | None, limit: int = QUARTERS_DEFAULT) -> dict:
    """GET /quarters (FR-05, sözleşme v1.7). data: repository.load_quarterly çıktısı; None ise
    (v1.7 öncesi çekim) available False. Değerler eskiden yeniye, son ``limit`` çeyrek."""
    base = {"company": company_view(company), "disclaimer": DISCLAIMER}
    if data is None:
        return {**base, "available": False, "reason": REASON_NO_QUARTERLY, "quarters": [],
                "metrics": []}
    quarters = list(data.get("quarters") or [])
    if not quarters:
        return {**base, "available": False, "reason": data.get("reason"), "quarters": [],
                "metrics": []}
    limit = max(1, min(QUARTERS_MAX, int(limit)))
    drop = max(0, len(quarters) - limit)
    cik = company.get("cik")
    metrics = []
    for metric, m in (data.get("metrics") or {}).items():
        metrics.append({
            "metric": metric, "label": METRIC_LABELS.get(metric, metric), "kind": m.get("kind"),
            "tag": f"us-gaap:{m['tag']}" if m.get("tag") else None,
            "values": [_quarter_value_view(v, cik) for v in (m.get("values") or [])[drop:]],
        })
    return json_safe({**base, "available": True, "reason": None,
                      "quarters": [{"period_start": _iso(q.get("period_start")),
                                    "period_end": _iso(q.get("period_end")),
                                    "fiscal_year": q.get("fiscal_year"),
                                    "fiscal_quarter": q.get("fiscal_quarter")}
                                   for q in quarters[drop:]],
                      "metrics": metrics})


def facts_view(company: dict, facts: dict[str, list[dict]], metric: str | None = None,
               dynamic: dict | None = None) -> dict:
    """GET /facts: kalemler METRICS sırasıyla, değerler eskiden yeniye, yoy ham oran.

    v1.4: dynamic (xbrl.build_dynamic) verilirse her kalemde ``latest``: TTM (süreli) veya
    E_Q 10-Q bilanço (anlık) noktası — {period_start, period_end, value, yoy, source, basis};
    TTM yoksa None. ``values`` yalnızca yıllık seri olarak kalır.
    """
    keys = [metric] if metric else list(METRICS)
    metrics = []
    for key in keys:
        if key not in METRICS:
            continue
        entry = {
            "metric": key,
            "label": METRIC_LABELS.get(key, key),
            "kind": "instant" if METRICS[key][1] else "duration",
            "values": _fact_values(facts.get(key) or [], company.get("cik")),
        }
        if dynamic is not None:
            ttm = _ttm_metric(dynamic, key, company.get("cik"))
            entry["latest"] = {**ttm, "basis": BASIS_TTM} if ttm is not None else None
        metrics.append(entry)
    return json_safe({"company": company_view(company), "metrics": metrics,
                      "disclaimer": DISCLAIMER})


def ratios_view(company: dict, ratios: dict) -> dict:
    """GET /ratios: compute_ratios çıktısı + company + disclaimer.

    v1.4: compute_ratios ``dynamic`` ile çağrıldıysa ``period_info`` ([{period_end, basis,
    label}]; TTM dönemi etiketi "TTM 2026-09-30"), oranlarda ``basis`` ve değerlerde ``basis``.
    """
    out = {
        "company": company_view(company),
        "periods": [_iso(p) for p in ratios.get("periods") or []],
        "ratios": ratios.get("ratios") or [],
        "disclaimer": DISCLAIMER,
    }
    if "period_info" in ratios:
        out["period_info"] = ratios["period_info"]
    return json_safe(out)


def score_brief(score: dict | None) -> dict | None:
    if not score:
        return None
    return {"total": _num(score.get("total")), "band": score.get("band")}


def score_quality(score: dict | None, company: dict | None) -> dict:
    """Sözleşme v1.6: ``coverage`` / ``used_weight`` / ``total_weight`` ve ``applicability``
    (şirketin güncel SIC kodundan; kayıtlı eski skorlarda da çalışır). Şirket bilinmiyorsa
    ``applicability`` None'dır: finans şirketine yanlışlıkla "standard" denmesin."""
    return {**coverage_fields(score),
            "applicability": applicability(company.get("sic")) if company is not None else None}


def compare_score_brief(score: dict | None, company: dict | None) -> dict | None:
    """/compare için genişletilmiş ScoreBrief (v1.6): kıyas için gereken kapsam ve dayanak."""
    if not score:
        return None
    basis = score_basis(score)
    return {"total": _num(score.get("total")), "band": score.get("band"),
            **score_quality(score, company), "basis": basis["basis"],
            "as_of_period": _iso(score.get("as_of_period")),
            "method_version": basis["method_version"]}


# Bundan uzak dönem sonları "farklı dönem" sayılır: farklı çeyrek sonları (≥ 89 gün) not alır,
# 52–53 haftalık mali yıl kaymaları (birkaç gün) almaz.
SCORE_PERIOD_GAP_DAYS = 45


def _pct(x: float) -> str:
    return f"%{round(x * 100):d}"


def score_notes(companies: Sequence[dict]) -> list[str]:
    """/compare ``score_notes`` (v1.6): skorlar doğrudan karşılaştırılamıyorsa Türkçe nedenler.

    companies: [{"ticker", "score": compare_score_brief(...)}]; skoru olmayan (total None)
    şirket değerlendirmeye girmez.
    """
    scored = [(c["ticker"], c["score"]) for c in companies
              if c.get("score") and c["score"].get("total") is not None]
    notes: list[str] = []
    limited = [t for t, s in scored if (s.get("applicability") or {}).get("status") == "limited"]
    limited_note = (f"{', '.join(limited)}: finans, sigorta veya gayrimenkul sektöründe "
                    "(SIC 6000–6799); skor yöntemi bu kuruluşlar için tasarlanmadı."
                    if limited else None)
    if len(scored) < 2:  # kıyas yok; ama sınırlı yöntem uyarısı yine verilir
        return [limited_note] if limited_note else notes
    coverages = {t: s.get("coverage") for t, s in scored}
    if len({round(v, 4) for v in coverages.values() if v is not None}) > 1:
        parts = ", ".join(f"{t} {_pct(v)}" for t, v in coverages.items() if v is not None)
        notes.append(f"Skorlar farklı gösterge kapsamıyla hesaplandı (kullanılan ağırlık: "
                     f"{parts}); eksik bileşenlerin ağırlığı kalanlara dağıtıldığı için toplamlar "
                     "doğrudan kıyaslanamaz.")
    bases = {t: s.get("basis") for t, s in scored}
    if len(set(bases.values())) > 1:
        parts = ", ".join(f"{t} {'son on iki ay (TTM)' if b == BASIS_TTM else 'yıllık'}"
                          for t, b in bases.items())
        notes.append(f"Skorların veri dayanağı farklı ({parts}).")
    dates = {}
    for t, s in scored:
        try:
            dates[t] = date.fromisoformat(str(s.get("as_of_period") or "")[:10])
        except ValueError:  # dönemi okunamayan skor dönem karşılaştırmasına girmez
            continue
    if len(dates) > 1:
        if (max(dates.values()) - min(dates.values())).days > SCORE_PERIOD_GAP_DAYS:
            parts = ", ".join(f"{t} {d.isoformat()}" for t, d in dates.items())
            notes.append(f"Skorlar farklı dönemlere ait (dönem sonu: {parts}).")
    methods = {t: s.get("method_version") for t, s in scored}
    if len(set(methods.values())) > 1:
        parts = ", ".join(f"{t} {m}" for t, m in methods.items())
        notes.append(f"Skorlar farklı yöntem sürümüyle hesaplandı ({parts}); yeniden analiz "
                     "edilen şirketler aynı sürümü kullanır.")
    if limited_note:
        notes.append(limited_note)
    return notes


def text_view_for_view(score: dict | None) -> dict | None:
    """v1.12 ``text_view``: kayıtlı v3 skordaki puansız metinsel risk görünümü. Eski (v1 / v2.x,
    metin bileşenli) kayıtlarda ve skor yokken None (sözleşme "Eski skor kayıtları")."""
    if not score or not is_financial_only(score.get("method_version")):
        return None
    tv = score.get("text_view")
    return tv if isinstance(tv, dict) else None


def score_extras(score: dict | None, company: dict | None = None) -> dict:
    """v1.12 ek alanları: ``computed_at`` (skor kaydının oluşturulma anı, ISO UTC),
    ``validation`` (tarihsel testin uygulanabilirliği) ve ``text_view`` (FR-11, NFR-06)."""
    return {"computed_at": _iso((score or {}).get("computed_at")),
            "validation": validation_view(score, company),
            "text_view": text_view_for_view(score)}


def score_view(score: dict | None, company: dict | None = None) -> dict:
    """GET /score: skor yoksa 200 ile total=None, components=[]. v1.6: kapsam ve
    uygulanabilirlik alanları (company verilirse SIC'e göre). v1.9: ``reliability`` kayıtlı
    skordan okunur; v1.9 öncesi kayıtta veya toplam None ise ``unavailable`` (FR-11, NFR-06).
    v1.12: ``computed_at``, ``validation``, ``text_view`` (eski kayıtta text_view null)."""
    if not score:
        return json_safe({"total": None, "band": None, "as_of_period": None,
                          "weights_version": WEIGHTS_VERSION, "components": [],
                          "missing_components": [], "explanation": None,
                          "basis": None, "as_of_filing": None, "data_through": None,
                          "method_version": METHOD_VERSION, "basis_notes": [],
                          **score_quality(None, company),
                          "reliability": reliability_for_view(None),
                          **score_extras(None, company),
                          "disclaimer": DISCLAIMER})
    out = {
        "total": score.get("total"),
        "band": score.get("band"),
        "as_of_period": _iso(score.get("as_of_period")),
        "weights_version": score.get("weights_version") or WEIGHTS_VERSION,
        "components": score.get("components") or [],
        "missing_components": score.get("missing_components") or [],
        "explanation": score.get("explanation"),
        **score_basis(score),
        **score_quality(score, company),
        "reliability": reliability_for_view(score),
        **score_extras(score, company),
        "disclaimer": DISCLAIMER,
    }
    return json_safe(out)


def score_basis(score: dict) -> dict:
    """v1.4 skor dayanağı alanları. v1 (Aşama 4 öncesi) kayıtlı skorlarda method_version
    "v1-2026-11" ve basis "annual" sayılır (o sürüm yalnızca yıllık veriyle çalışıyordu)."""
    filing = score.get("as_of_filing")
    return {
        "basis": score.get("basis") or BASIS_ANNUAL,
        "as_of_filing": ({"form": filing.get("form"), "accession_no": filing.get("accession_no"),
                          "filing_date": _iso(filing.get("filing_date"))} if filing else None),
        "data_through": _iso(score.get("data_through") or score.get("as_of_period")),
        # Aşama 4 öncesi kayıtta method_version yoktur; o kaydın sürümü ağırlık sürümüdür
        # (v1-2026-11). Güncel WEIGHTS_VERSION'a düşülmez (v1.12'de ağırlık sürümü değişti).
        "method_version": (score.get("method_version") or score.get("weights_version")
                           or LEGACY_V1_METHOD_VERSION),
        "basis_notes": list(score.get("basis_notes") or []),
    }


def _ttm_metric(dynamic: dict | None, key: str, cik=None) -> dict | None:
    """Kalemin TTM (veya 10-Q bilanço) noktası: {value, period_start, period_end, yoy,
    source}; yoy önceki TTM'ye (anlık kalemde E_Q − 1 yıl bilançosuna) göre ham oran."""
    if not dynamic or dynamic.get("basis") != BASIS_TTM:
        return None
    item = (dynamic.get("latest") or {}).get(key)
    if item is None or (item.get("basis") or BASIS_ANNUAL) != BASIS_TTM \
            or _num(item.get("value")) is None:
        return None
    prior = (dynamic.get("prior") or {}).get(key)
    yoy = None
    if prior is not None and (prior.get("basis") or BASIS_ANNUAL) == BASIS_TTM:
        yoy = yoy_ratio([prior, item])[1]
    return {"value": _num(item.get("value")), "period_start": _iso(item.get("period_start")),
            "period_end": _iso(item["period_end"]), "yoy": _num(yoy),
            "source": source_view(item, cik)}


def key_metrics(facts: dict[str, list[dict]], cik=None,
                dynamic: dict | None = None) -> list[dict]:
    """Genel bakıştaki ana kalemler (sözleşmedeki sıra), son YILLIK dönem değeri ve YoY.

    v1.4: ``basis`` ("ttm" | "annual") ve ``ttm`` (son 10-K'dan sonra 10-Q varsa TTM / 10-Q
    bilanço noktası, yoksa None). Mevcut value/period_end/yoy alanlarının anlamı değişmez
    (son yıllık değer).
    """
    out = []
    for key in KEY_METRICS:
        series = _valued(facts.get(key) or [])
        entry = {"metric": key, "label": METRIC_LABELS.get(key, key), "value": None,
                 "period_end": None, "yoy": None, "source": None, "reason": "veri yok"}
        if series:
            latest = series[-1]
            entry.update({
                "value": _num(latest.get("value")),
                "period_end": _iso(latest["period_end"]),
                "yoy": _num(yoy_ratio(series)[-1]),
                "source": source_view(latest, cik),
                "reason": None,
            })
        if dynamic is not None:
            ttm = _ttm_metric(dynamic, key, cik)
            entry["ttm"] = ttm
            entry["basis"] = BASIS_TTM if ttm is not None else BASIS_ANNUAL
            if ttm is None and dynamic.get("basis") == BASIS_TTM:
                entry["ttm_reason"] = (dynamic.get("reasons") or {}).get(key)
        out.append(entry)
    return out


# --------------------------------------------------------------------------- metin analizi


def _section_model(section: dict) -> str | None:
    return section.get("model")


def _sorted_sections(sections: Sequence[dict]) -> list[dict]:
    def key(s: dict):
        f = s.get("filing") or {}
        return (_iso(f.get("filing_date")) or "", str(f.get("accession_no") or ""),
                int(s.get("char_start") or 0))
    return sorted(sections, key=key)


def current_sentiment_model(sections: Sequence[dict], default: str | None = None) -> str | None:
    """En yeni başvurunun bölümlerindeki model adı (yoksa default)."""
    ordered = _sorted_sections(sections)
    for s in reversed(ordered):
        if _section_model(s):
            return _section_model(s)
    return default


def sentiment_sections(sections: Sequence[dict], model: str | None = None) -> list[dict]:
    """Bölüm başına özet (summarize) — yalnızca `model` ile üretilmiş bölümler (verilmişse)."""
    out = []
    for s in _sorted_sections(sections):
        if model is not None and _section_model(s) not in (None, model):
            continue
        sentences = s.get("sentences") or []
        texts = [x["sentence"] for x in sentences]
        preds = [{"label": x["label"], "score": float(x["score"])} for x in sentences]
        out.append({
            "filing": filing_ref(s.get("filing")),
            "item_code": s.get("item_code"),
            "title": s.get("title"),
            **summarize(texts, preds),
        })
    return out


def sentiment_view(sections: Sequence[dict], default_model: str | None = None) -> dict:
    """GET /sentiment: bölümler başvuru tarihine göre eskiden yeniye."""
    model = current_sentiment_model(sections, default_model)
    return json_safe({"model": model, "sections": sentiment_sections(sections, model),
                      "disclaimer": DISCLAIMER})


def sentiment_summary_view(sections: Sequence[dict]) -> dict | None:
    """Genel bakış: son 10-K'nın MD&A ve risk bölümü net tonu (yoksa None)."""
    model = current_sentiment_model(sections)
    summarized = sentiment_sections(sections, model)
    # latest_annual_summaries filing sözlüğünde form/filing_date/accession_no bekler.
    filing, by_code = latest_annual_summaries(summarized)
    if filing is None:
        return None
    mdna, risk = by_code.get("7"), by_code.get("1A")
    return {
        "filing": filing,
        "mdna_net_tone": _num(mdna.get("net_tone")) if mdna else None,
        "risk_net_tone": _num(risk.get("net_tone")) if risk else None,
        "model": model,
    }


def risk_counts(risk: dict | None) -> dict | None:
    """Genel bakış risk özeti: karşılaştırma yoksa None (sayılar uydurulmaz)."""
    if not risk or not risk.get("counts"):
        return None
    c = risk["counts"]
    return {k: int(c.get(k) or 0) for k in ("added", "removed", "modified", "unchanged")}


_CHANGE_ORDER = {"added": 0, "modified": 1, "removed": 2}


def risk_view(risk: dict | None) -> dict:
    """GET /risk-changes: karşılaştırma yoksa old/new_filing None, counts 0, changes []
    (sözleşme v1.1; arayüz old_filing null kontrolüyle "karşılaştırma yok" gösterir)."""
    if not risk:
        return {"old_filing": None, "new_filing": None, "counts": dict(ZERO_RISK_COUNTS),
                "changes": [], "disclaimer": DISCLAIMER}
    changes = [c for c in risk.get("changes") or [] if c.get("change_type") in _CHANGE_ORDER]
    # Kararlı sıralama: tür sırası (added → modified → removed), tür içinde kayıt sırası.
    changes = sorted(changes, key=lambda c: _CHANGE_ORDER[c["change_type"]])
    return json_safe({
        "old_filing": filing_ref(risk.get("old_filing")),
        "new_filing": filing_ref(risk.get("new_filing")),
        "counts": risk_counts(risk) or dict(ZERO_RISK_COUNTS),
        "changes": [{"change_type": c["change_type"], "old_text": c.get("old_text"),
                     "new_text": c.get("new_text"), "similarity": _num(c.get("similarity"))}
                    for c in changes],
        "disclaimer": DISCLAIMER,
    })


# --------------------------------------------------------------------------- sayfalar


def overview_view(company: dict, facts: dict[str, list[dict]], score: dict | None,
                  filings: Sequence[dict], sentiment: Sequence[dict],
                  risk: dict | None, analyzed: bool | None = None, *,
                  dynamic: dict | None = None,
                  latest_filing: dict | None = None) -> dict:
    """GET /overview. `filings` yeniden eskiye sıralı olmalıdır (ilk 5'i gösterilir).

    analyzed: metin analizi yapılmış mı (verilmezse duygu bölümü varlığından çıkarılır).
    v1.4: dynamic (xbrl.build_dynamic) verilirse key_metrics'e basis/ttm eklenir;
    ``latest_filing`` en son analiz edilen başvurudur (verilmezse `filings` içinde analiz
    edilmiş ilk başvuru); score'a basis / as_of_filing / data_through / method_version.
    """
    if analyzed is None:
        analyzed = bool(sentiment) or any(f.get("analyzed") for f in filings)
    score_part = None
    if score:
        score_part = {"total": _num(score.get("total")), "band": score.get("band"),
                      "as_of_period": _iso(score.get("as_of_period")),
                      **{k: v for k, v in score_basis(score).items() if k != "basis_notes"},
                      **score_quality(score, company),
                      "reliability": reliability_for_view(score),
                      **score_extras(score, company)}
    if latest_filing is None:
        latest_filing = next((f for f in filings if f.get("analyzed")), None)
    return json_safe({
        "company": company_view(company),
        "analyzed": bool(analyzed),
        "score": score_part,
        "key_metrics": key_metrics(facts, company.get("cik"), dynamic),
        "latest_filing": filing_ref(latest_filing),
        "latest_filings": [filing_ref(f) for f in list(filings)[:LATEST_FILINGS]],
        "sentiment_summary": sentiment_summary_view(sentiment),
        "risk_summary": risk_counts(risk),
        "analysis_updated_at": _iso(company.get("analysis_updated_at")),
        "disclaimer": DISCLAIMER,
    })


def filing_view(filing: dict) -> dict:
    items = split_items(filing.get("items"))
    return {**(filing_ref(filing) or {}), "items": items,
            "item_labels": [item_label(i) for i in items],
            "analyzed": bool(filing.get("analyzed"))}


def filings_view(company: dict, filings: Sequence[dict]) -> dict:
    """GET /filings: `filings` yeniden eskiye sıralı verilir; items listeye çevrilir."""
    return json_safe({"company": company_view(company),
                      "filings": [filing_view(f) for f in filings],
                      "disclaimer": DISCLAIMER})


def company_list_item(company: dict, analyzed: bool, last_filing_date,
                      score: dict | None, last_periodic_filing_date=None) -> dict:
    """GET /companies öğesi. v1.12: ``last_periodic_filing_date`` (en son 10-K / 10-Q,
    değişiklik başvuruları hariç; yoksa None); ``last_filing_date`` 8-K dahil en son başvuru."""
    return json_safe({
        "ticker": company.get("ticker"), "cik": company.get("cik"), "name": company.get("name"),
        "sic_description": company.get("sic_description"), "analyzed": bool(analyzed),
        "last_filing_date": _iso(last_filing_date),
        "last_periodic_filing_date": _iso(last_periodic_filing_date),
        "score": score_brief(score),
    })


# v1.13: `skipped_stages` için denetlenen aşamalar (queued ve done hariç; jobs.JOB_STAGES sırası).
SKIPPABLE_STAGES = ("sec_fetch", "financials", "documents", "text_analysis", "risk", "score")


def skipped_stages(job: dict) -> list[str]:
    """v1.13: yalnızca status=done iken iş boyunca hiç girilmemiş aşamalar; aksi halde veya
    girilen aşamalar kaydedilmemişse (eski iş) []."""
    reached = job.get("stages_reached")
    if job.get("status") != "done" or reached is None:
        return []
    return [st for st in SKIPPABLE_STAGES if st not in reached]


def job_view(job: dict) -> dict:
    """GET /jobs/{id}. `warnings`: işi durdurmayan adım hataları (sözleşmeye ek alan).
    v1.13 (FR-15): `stage` sabit aşama anahtarı (sütundan önceki işlerde None); `analyze` işin
    gerçek değeri; `skipped_stages` bitmiş işte girilmemiş aşamalar (`stages_reached` iç alandır,
    yanıta girmez). v1.14: `error_code` / `error_info` (yalnızca error_code doluyken dolu)."""
    return json_safe({
        "id": job.get("id"), "ticker": job.get("ticker"), "status": job.get("status"),
        "stage": job.get("stage"),  # v1.13; eski işte None
        "step": job.get("step"), "progress": float(job.get("progress") or 0.0),
        "error": job.get("error"),
        # v1.14: makine tarafından okunan hata türü ("foreign_filer") ve ayrıntısı; aksi hâlde None
        "error_code": job.get("error_code"),
        "error_info": job.get("error_info") if job.get("error_code") else None,
        "started_at": job.get("started_at"),
        "finished_at": job.get("finished_at"), "request_count": int(job.get("request_count") or 0),
        "warnings": list(job.get("warnings") or []),
        "analyze": bool(job.get("analyze", True)),
        "skipped_stages": skipped_stages(job),
    })


def _latest_ratio_values(ratios: dict) -> tuple[str | None, dict[str, float | None]]:
    periods = ratios.get("periods") or []
    last = periods[-1] if periods else None
    values: dict[str, float | None] = {}
    for r in ratios.get("ratios") or []:
        match = [v for v in r.get("values") or [] if v.get("period_end") == last]
        values[r["key"]] = _num(match[0].get("value")) if match else None
    return _iso(last), values


def compare_view(entries: Sequence[dict]) -> dict:
    """GET /compare. entries: [{"company", "ratios" (compute_ratios), "score"}] istek sırasıyla."""
    companies = []
    for e in entries:
        period_end, values = _latest_ratio_values(e.get("ratios") or {})
        company = e["company"]
        info = (e.get("ratios") or {}).get("period_info") or []
        companies.append({"ticker": company.get("ticker"), "name": company.get("name"),
                          "period_end": period_end,
                          # v1.6: kapsam, uygulanabilirlik ve skor dayanağı
                          "score": compare_score_brief(e.get("score"), company),
                          "ratios": values,
                          # v1.4: son sütunun dayanağı (TTM / yıllık) ve dönemi
                          "basis": info[-1]["basis"] if info else BASIS_ANNUAL,
                          "as_of_period": period_end})
    meta = [{k: d[k] for k in ("key", "label", "unit", "higher_is_better")} for d in RATIO_DEFS]
    return json_safe({"ratio_meta": meta, "companies": companies,
                      "score_notes": score_notes(companies), "disclaimer": DISCLAIMER})


# --------------------------------------------------------------------------- CSV dışa aktarım


def export_rows(company: dict, facts: dict[str, list[dict]], ratios: dict,
                score: dict | None) -> list[dict]:
    """FR-16: kalemler, oranlar ve skor satırları (EXPORT_COLUMNS anahtarlarıyla).

    Eksik değer boş hücre olarak yazılır (0 değil); status "missing". Skor yalnızca analiz
    edilmiş şirkette bulunur; score None ise yalnızca fact + ratio satırları üretilir.
    """
    base = {"ticker": company.get("ticker"), "cik": company.get("cik")}
    rows: list[dict] = []
    for metric in METRICS:
        for item in _valued(facts.get(metric) or []):
            src = source_view(item)
            rows.append({**base, "section": "fact", "key": metric,
                         "label": METRIC_LABELS.get(metric, metric),
                         "period_start": _iso(item.get("period_start")),
                         "period_end": _iso(item["period_end"]),
                         "value": _num(item.get("value")), "unit": item.get("unit") or "USD",
                         "status": "ok", "xbrl_tag": src["xbrl_tag"], "form": src["form"],
                         "accession_no": src["accession_no"], "filed": src["filed"]})
    for r in (ratios or {}).get("ratios") or []:
        for v in r.get("values") or []:
            accessions = sorted({i["accession_no"] for i in v.get("inputs") or []
                                 if i.get("accession_no")})
            rows.append({**base, "section": "ratio", "key": r["key"], "label": r["label"],
                         "period_start": None, "period_end": _iso(v.get("period_end")),
                         "value": _num(v.get("value")), "unit": r.get("unit"),
                         "status": v.get("status") or ("ok" if v.get("value") is not None
                                                       else "missing"),
                         "xbrl_tag": None, "form": None,
                         "accession_no": ";".join(accessions) or None, "filed": None})
    if score:
        as_of = _iso(score.get("as_of_period"))
        total = _num(score.get("total"))
        rows.append({**base, "section": "score", "key": "total", "label": "Toplam skor",
                     "period_start": None, "period_end": as_of, "value": total,
                     "unit": "points", "status": "ok" if total is not None else "missing",
                     "xbrl_tag": None, "form": None, "accession_no": None, "filed": None})
        for comp in score.get("components") or []:
            value = _num(comp.get("score"))
            rows.append({**base, "section": "score", "key": comp.get("key"),
                         "label": comp.get("label"), "period_start": None, "period_end": as_of,
                         "value": value, "unit": "points",
                         "status": "ok" if value is not None else "missing",
                         "xbrl_tag": None, "form": None, "accession_no": None, "filed": None})
    return rows


# CSV/formül enjeksiyonu (CWE-1236, denetim §3 "CSV-DID"): bu karakterlerle başlayan METİN
# hücreleri Excel/LibreOffice'te formül olarak çalışabilir; başına ' eklenir. Sayılar
# (int/float, ör. -1250) değişmez — aksi halde Excel'de sayı metne dönerdi.
CSV_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def neutralize_csv_text(text: str) -> str:
    """Formül önekli metni ``'`` ile etkisizleştirir; diğer metinleri değiştirmez."""
    return "'" + text if text.startswith(CSV_FORMULA_PREFIXES) else text


def _csv_cell(value) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if value.is_integer() and abs(value) < 1e15:
            return str(int(value))
        return repr(value)
    if isinstance(value, (int, np.integer, np.floating, Decimal)):
        return str(value)
    return neutralize_csv_text(str(value))


def export_csv(rows: Sequence[dict]) -> str:
    """CSV metni, UTF-8 BOM ile başlar (Excel'in Türkçe karakterleri doğru açması için)."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(EXPORT_COLUMNS)
    for row in rows:
        writer.writerow([_csv_cell(row.get(col)) for col in EXPORT_COLUMNS])
    return "\ufeff" + buf.getvalue()  # UTF-8 BOM (U+FEFF)


# --------------------------------------------------------------------------- tazelik (v1.4)


def freshness_view(freshness: dict) -> dict:
    """GET /freshness: refresh.compute_freshness çıktısı + disclaimer (HTTP 200; SEC'e
    ulaşılamazsa stale None ve Türkçe error)."""
    keys = ("checked_at", "sec_latest", "analyzed_latest", "new_filings", "stale", "error",
            "xbrl_pending", "xbrl_note")
    out = {k: freshness.get(k) for k in keys}
    out["new_filings"] = list(out["new_filings"] or [])
    out["xbrl_pending"] = bool(out["xbrl_pending"])
    out["disclaimer"] = DISCLAIMER
    return json_safe(out)
