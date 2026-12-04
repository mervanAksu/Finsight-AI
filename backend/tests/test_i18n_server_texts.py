"""Sunucu neden / not metinlerinin arayüz çevirisiyle eşitliği (NFR-11).

Sunucu ``reason`` / ``note`` alanlarını Türkçe yollar; arayüz İngilizce modda bu metinleri
``frontend/src/i18n.ts`` içindeki ``serverReason`` sözlüğüyle çevirir (tam eşleşme). Bir sabitin
Türkçe metni sunucuda değişip i18n.ts'de güncellenmezse EN arayüzde Türkçe kalır; bu test o
kaymayı yakalar. Saf Python; ağa çıkmaz, kod çalıştırmaz (yalnızca modül sabitleri okunur).

Kapsam: arayüzde gösterilen yanıtları üreten modüller (ratios, xbrl, views, scoring,
reliability; sözleşme v1.12 ile text_view ve validation_summary). Bilinçli olarak dışarıda
bırakılanlar:
- ``finsight.pit`` (REASON_NO_PERIOD, REASON_PERIOD_MISMATCH): yalnızca geçmişe dönük
  (point-in-time) geri test betiklerinde kullanılır; API yanıtına girmez.
- ``finsight.validation_stats`` (REASON_FEW_EVENTS): doğrulama istatistikleri raporu içindir;
  arayüzde gösterilmez.
"""

from __future__ import annotations

import importlib
import pathlib

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
I18N = REPO / "frontend" / "src" / "i18n.ts"

MODULES = ("finsight.ratios", "finsight.xbrl", "finsight.views", "finsight.scoring",
           "finsight.reliability", "finsight.text_view", "finsight.validation_summary")

# Sabit adı olmayan ama arayüze ulaşan literal nedenler: (modül, metin). Metnin hem sunucu
# kaynağında hem i18n.ts'de geçmesi beklenir (sunucuda değişirse test kırılır).
# v1.12: "MD&A tonu yok", "risk bölümü tonu yok", "karşılaştırılacak iki 10-K yok" artık
# sunucuda üretilmiyor (metin bileşenleri skordan çıktı); eski (v2.x) kayıtlı skorlarda
# göründükleri için i18n.ts çevirileri korunur, burada denetlenmez.
LITERAL_REASONS = (
    ("scoring", "veri yok"),
    ("scoring", "önceki yıl net kârı sıfır veya negatif; büyüme anlamlı değil"),
    ("scoring", "faaliyetlerden nakit akışı "),
    ("scoring", "pozitif değil"),
    ("xbrl", "yıllık veri yok"),
    ("xbrl", "son 10-K'dan sonra yayımlanmış 10-Q verisi yok"),
    ("xbrl", "TTM parçaları eksik"),
    ("views", "veri yok"),
)


def _server_constants() -> dict[str, str]:
    """Modüllerdeki REASON_* / NOTE_* str sabitleri: {"modül.AD": metin}."""
    out: dict[str, str] = {}
    for name in MODULES:
        mod = importlib.import_module(name)
        for attr in dir(mod):
            value = getattr(mod, attr)
            if attr.startswith(("REASON_", "NOTE_")) and isinstance(value, str):
                out[f"{name}.{attr}"] = value
    return out


def _i18n_text() -> str:
    return I18N.read_text(encoding="utf-8")


def test_constants_found() -> None:
    """NFR-11: tarama boş dönmemeli (modül adları / önekler değişirse test anlamsızlaşır)."""
    consts = _server_constants()
    assert len(consts) >= 20, sorted(consts)


@pytest.mark.parametrize("name,text", sorted(_server_constants().items()))
def test_server_constant_in_i18n(name: str, text: str) -> None:
    """NFR-11: her sunucu neden / not sabiti i18n.ts'de birebir (Türkçe metniyle) geçer."""
    assert text in _i18n_text(), (
        f"{name} metni frontend/src/i18n.ts içinde yok; EN arayüzde Türkçe kalır: {text!r}")


RAG_USER_TEXTS = ("NOT_FOUND_ANSWER", "ADVICE_NOT_FOUND_ANSWER", "ADVICE_REFUSAL",
                  "NO_TEXT_ANSWER", "ADVICE_NO_TEXT_ANSWER")


@pytest.mark.parametrize("attr", RAG_USER_TEXTS)
def test_rag_user_sentences_in_i18n(attr: str) -> None:
    """NFR-11, FR-10 (sözleşme v1.13): /ask'in kullanıcıya dönen sabit cümleleri i18n.ts'de
    birebir geçer. İç LLM sinyali (PROMPT_NOT_FOUND_SENTENCE) arayüze ulaşmaz, denetlenmez."""
    text = getattr(importlib.import_module("finsight.rag"), attr)
    assert text in _i18n_text(), f"finsight.rag.{attr} metni i18n.ts içinde yok: {text!r}"


@pytest.mark.parametrize("module,text", LITERAL_REASONS)
def test_literal_reason_in_server_and_i18n(module: str, text: str) -> None:
    """NFR-11: literal nedenler sunucu kaynağında ve i18n.ts'de aynı metinle geçer."""
    source = (REPO / "backend" / "finsight" / f"{module}.py").read_text(encoding="utf-8")
    assert text in source, f"{module}.py artık {text!r} üretmiyor; listeyi güncelleyin"
    assert text in _i18n_text(), f"i18n.ts içinde {text!r} çevirisi yok"
