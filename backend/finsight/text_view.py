"""Metinsel risk görünümü: puansız, skora girmeyen ``text_view`` (sözleşme v1.12 "Model C").

FR-08 (duygu analizi) ve FR-09 (risk karşılaştırması) sonuçlarını skordan AYRI, betimleyici
olarak özetler (FR-11 sapma notu: docs/geri-bildirim-arastirma-raporu.md §1.4, §2). Metin
göstergeleri finansal sonuçlara karşı doğrulanmadı (``validated: false``); bu yüzden toplam
skora girmez (``in_score: false``) ve iyi / kötü yorumu, bant veya puan içermez.

Her değer kaynağına izlenebilir (NFR-06): ton değerleri hangi başvurunun bölümünden geldiğini
(``mdna_filing`` / ``risk_filing``), risk değişimi karşılaştırılan iki 10-K'yı taşır.

Saf modüldür (ağ / veritabanı yok). ``jobs.compute_and_save_score`` analiz sırasında hesaplar
ve skor kaydında saklar (v1.9'daki ``reliability`` gibi; istek anında hesaplanmaz, NFR-04).
Bölüm metinleri veritabanındaki ``filing_section.text``'ten gelir (SEC'e gidilmez).
Yatırım tavsiyesi değildir.
"""

from __future__ import annotations

import math

from .risk_diff import SECTION_SIMILARITY_METHOD, section_similarity

STATUS_OK = "ok"
STATUS_UNAVAILABLE = "unavailable"

NOTE_TEXT_VIEW = ("Metin göstergeleri skora dahil değildir. Rapor dilini betimler; riskin "
                  "arttığını veya azaldığını tek başına göstermez.")
REASON_TEXT_VIEW_NO_ANALYSIS = ("Metin analizi yok: MD&A veya risk bölümü tonu ve risk "
                                "karşılaştırması bulunamadı.")
# Hesaplama hatasında neden "<önek>: <hata özeti>" biçimindedir (jobs.compute_and_save_score).
REASON_TEXT_VIEW_ERROR_PREFIX = "Metinsel risk görünümü hesaplanamadı"


def unavailable(reason: str) -> dict:
    """Görünüm üretilemediğinde sözleşmedeki şekil (tone ve risk_change null)."""
    return {"status": STATUS_UNAVAILABLE, "reason": reason, "in_score": False,
            "validated": False, "note": NOTE_TEXT_VIEW, "tone": None, "risk_change": None}


def _filing_brief(filing: dict | None) -> dict | None:
    if not filing:
        return None
    return {"form": filing.get("form"), "accession_no": filing.get("accession_no"),
            "filing_date": filing.get("filing_date")}


def _float(value) -> float | None:
    if value is None:
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _share(part: int, whole: int) -> float | None:
    """Pay (3 ondalık); payda 0 ise None (sıfıra bölme yok)."""
    return round(part / whole, 3) if whole > 0 else None


def tone_view(signals: dict | None) -> dict | None:
    """Ton özeti: MD&A net tonu (en son analiz edilen başvurunun MD&A'sı) ve risk bölümü net
    tonu (en son 10-K Item 1A). İkisi de yoksa None. ``signals``: ``jobs.text_signals_for``."""
    signals = signals or {}
    mdna = _float(signals.get("mdna_net_tone"))
    risk = _float(signals.get("risk_net_tone"))
    if mdna is None and risk is None:
        return None
    return {"model": signals.get("tone_model"),
            "mdna_net_tone": mdna,
            "mdna_filing": _filing_brief(signals.get("mdna_filing")) if mdna is not None
            else None,
            "risk_net_tone": risk,
            "risk_filing": _filing_brief(signals.get("risk_filing")) if risk is not None
            else None}


def _count(counts: dict, key: str) -> int:
    try:
        return max(0, int(counts.get(key) or 0))
    except (TypeError, ValueError):
        return 0


def risk_change_view(risk: dict | None, old_text: str | None = None,
                     new_text: str | None = None) -> dict | None:
    """Son iki 10-K'nın risk bölümü karşılaştırması (puansız). Karşılaştırma yoksa (iki 10-K
    yok) None.

    risk: ``repository.load_risk`` çıktısı ({old_filing, new_filing, counts, …}).
    old_text / new_text: iki başvurunun Item 1A metni (``filing_section.text``); yoksa
    ``section_similarity`` None olur.
    """
    if not risk or not risk.get("old_filing") or not risk.get("new_filing"):
        return None
    counts = risk.get("counts") or {}
    added, removed = _count(counts, "added"), _count(counts, "removed")
    modified, unchanged = _count(counts, "modified"), _count(counts, "unchanged")
    new_paragraphs = added + modified + unchanged
    old_paragraphs = removed + modified + unchanged
    similarity = section_similarity(old_text, new_text)
    return {
        "old_filing": _filing_brief(risk.get("old_filing")),
        "new_filing": _filing_brief(risk.get("new_filing")),
        "counts": {"added": added, "removed": removed, "modified": modified,
                   "unchanged": unchanged},
        "new_paragraphs": new_paragraphs,
        "old_paragraphs": old_paragraphs,
        "shares": {"added": _share(added, new_paragraphs),
                   "modified": _share(modified, new_paragraphs),
                   "removed": _share(removed, old_paragraphs)},
        "section_similarity": round(similarity, 3) if similarity is not None else None,
        "similarity_method": SECTION_SIMILARITY_METHOD,
    }


def build_text_view(signals: dict | None, risk: dict | None, old_text: str | None = None,
                    new_text: str | None = None) -> dict:
    """Sözleşme v1.12 ``text_view``. Ne ton ne risk karşılaştırması varsa ``unavailable``;
    iki 10-K yoksa ``risk_change: null`` (ton varsa görünüm yine ``ok``)."""
    tone = tone_view(signals)
    change = risk_change_view(risk, old_text, new_text)
    if tone is None and change is None:
        return unavailable(REASON_TEXT_VIEW_NO_ANALYSIS)
    return {"status": STATUS_OK, "reason": None, "in_score": False, "validated": False,
            "note": NOTE_TEXT_VIEW, "tone": tone, "risk_change": change}
