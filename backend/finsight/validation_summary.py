"""Skorun tarihsel testinin sabit özeti: ``/score.validation`` (sözleşme v1.12; FR-11, NFR-06).

Değerler ``docs/olcumler/dogrulama-c.json`` (ana evren, geriye dönük test C) ve
``docs/olcumler/README.md`` §8 ile aynıdır; ``tests/test_validation_summary.py`` JSON'u okuyup
eşitliği denetler. İstek anında hesaplanmaz; deney sonuçları değişirse yalnızca bu özet
güncellenir. Altman Z″ ve Piotroski karşılaştırmaları yanıta girmez (keşifsel; çoklu
karşılaştırma için düzeltilmedi; ayrıntı ``doc``'ta).

Test metin bileşenleri HARİÇ finansal skorla yapıldı: §8 yıllık 10-K verisiyle, §12 (E3) aynı
skorun TTM dayanağıyla firma-çeyrek düzeyinde. Bu yüzden özet
yalnızca v3 (yalnızca finansal bileşenli) skorlara uygulanır. Eski (v1 / v2.x, metin
bileşenli) kayıtlarda ``applies: false`` + neden döner.

Saf modüldür (ağ / veritabanı yok). Yatırım tavsiyesi değildir; skor bir kredi derecelendirme
modeli değildir.
"""

from __future__ import annotations

import copy

from .scoring import applicability, is_financial_only
from .xbrl import BASIS_TTM

DOC = "docs/olcumler/README.md §8, §12"
# E3 (ön kayıt docs/dogrulama-plani-e3.md; sonuç docs/olcumler/dogrulama-e3.json, README §12)
# birincil kararı "ttm_validated" verdi: Q1 AUC(S_ttm) 0,799 [0,758; 0,838],
# ΔAUC(S_ttm − S_ann) 0,015 [0,001; 0,030]. Bu yüzden TTM dayanaklı skorlarda basis_note yok.
BASIS_TESTED = "annual+ttm"  # "annual" | "annual+ttm"

NOTE_VALIDATION_TESTED_DEFINITION = ("Finansal bileşenler; tablodaki sonuçlar yıllık dayanakla "
                                     "(yöntem v2.1-2026-12-ttm); TTM dayanağı ayrı bir çeyreklik "
                                     "testte doğrulandı (yöntem v3-2026-12-ttm)")
NOTE_VALIDATION_SAMPLE = ("150 şirket rastgele seçildi, 149'unun gözlemi var; finans sektörü "
                          "hariç; mikro ölçekli şirket ağırlıklı.")
NOTE_VALIDATION_SUMMARY = ("Skor sonraki yıl zararı ve iflası rastgeleden belirgin biçimde iyi "
                           "ayırt ediyor. Sonraki yıl zararında tek başına ROA'dan zayıf; kârdan "
                           "zarara geçiş ve iflasta ROA'dan ayırt edilemiyor (iflas sonucu 16 "
                           "şirketteki 27 olaya dayanıyor).")
NOTE_VALIDATION_BASIS_TTM = ("Test yıllık 10-K verileriyle yapıldı; bu skor TTM dayanaklı ve TTM "
                             "ayrıca test edilmedi.")
REASON_VALIDATION_LEGACY = ("Bu skor metin bileşenleri içeren eski yöntemle hesaplandı; tarihsel "
                            "test yalnızca finansal bileşenleri kapsar.")
REASON_VALIDATION_NO_TOTAL = ("Toplam skor üretilmedi; tarihsel test sonuçları bu şirkete "
                              "uygulanmaz.")
REASON_VALIDATION_FINANCIAL = ("Tarihsel test finans, sigorta ve gayrimenkul şirketlerini (SIC "
                               "6000–6799) kapsamadı; sonuçlar bu şirkete uygulanmaz.")

VERDICT_BETTER = "better"
VERDICT_WORSE = "worse"
VERDICT_NOT_DISTINGUISHABLE = "not_distinguishable"

SAMPLE = {"companies": 149, "firm_years": 887, "period": "FY2016–FY2023",
          "note": NOTE_VALIDATION_SAMPLE}

# (yanıt anahtarı, etiket, dogrulama-c.json main.outcomes[].key, AUC, AUC GA,
#  olaylı firma-yılı, olaylı şirket, ΔAUC (skor − ROA), ΔAUC GA). Değerler 3 ondalık.
OUTCOMES: tuple[dict, ...] = (
    {"key": "loss_next_year", "label": "Sonraki yıl zarar", "source_key": "o1",
     "auc": 0.824, "auc_ci": (0.781, 0.863), "events_firm_years": 377, "events_companies": 97,
     "delta_auc": -0.059, "delta_ci": (-0.094, -0.028)},
    {"key": "profit_to_loss", "label": "Kârdan zarara geçiş", "source_key": "o1b",
     "auc": 0.645, "auc_ci": (0.550, 0.728), "events_firm_years": 69, "events_companies": 54,
     "delta_auc": 0.046, "delta_ci": (-0.051, 0.138)},
    {"key": "bankruptcy_24m", "label": "24 ay içinde iflas", "source_key": "o3",
     "auc": 0.775, "auc_ci": (0.685, 0.850), "events_firm_years": 27, "events_companies": 16,
     "delta_auc": 0.070, "delta_ci": (-0.008, 0.164)},
)


def verdict(ci_low: float, ci_high: float) -> str:
    """ΔAUC güven aralığı tamamen 0'ın üstündeyse "better", tamamen altındaysa "worse",
    0'ı içeriyorsa (sınır dahil) "not_distinguishable" (sözleşme v1.12)."""
    if ci_low > 0:
        return VERDICT_BETTER
    if ci_high < 0:
        return VERDICT_WORSE
    return VERDICT_NOT_DISTINGUISHABLE


def outcomes() -> list[dict]:
    """Yanıttaki ``outcomes`` listesi (sözleşme şekli; ``verdict`` kuraldan türetilir)."""
    out = []
    for o in OUTCOMES:
        low, high = o["delta_ci"]
        out.append({"key": o["key"], "label": o["label"], "auc": o["auc"],
                    "auc_ci": list(o["auc_ci"]), "events_firm_years": o["events_firm_years"],
                    "events_companies": o["events_companies"],
                    "vs_roa": {"delta_auc": o["delta_auc"], "ci": [low, high],
                               "verdict": verdict(low, high)}})
    return out


def validation_view(score: dict | None, company: dict | None = None) -> dict:
    """``/score.validation``: sabit özet + bu skora uygulanabilirlik.

    ``applies`` yalnızca v3 (finansal tanımlı), toplamı üretilmiş ve finans sektörü dışındaki
    (SIC 6000–6799 değil; test evreni bu sektörü dışladı) skorlarda ``true``. Neden önceliği:
    eski kayıt > toplam yok > finans sektörü. ``company`` verilmezse sektör denetlenmez.
    ``basis_note`` skorun dayanağı test edilen dayanaktan (yıllık) farklıysa (TTM) doludur.
    """
    score = score or {}
    sic = (company or {}).get("sic")
    if not is_financial_only(score.get("method_version")) and score:
        applies, reason = False, REASON_VALIDATION_LEGACY
    elif score.get("total") is None:
        applies, reason = False, REASON_VALIDATION_NO_TOTAL
    elif applicability(sic)["status"] == "limited":
        applies, reason = False, REASON_VALIDATION_FINANCIAL
    else:
        applies, reason = True, None
    basis_note = (NOTE_VALIDATION_BASIS_TTM
                  if score.get("basis") == BASIS_TTM and BASIS_TESTED != "annual+ttm" else None)
    return {"applies": applies, "reason": reason,
            "tested_definition": NOTE_VALIDATION_TESTED_DEFINITION,
            "basis_tested": BASIS_TESTED, "basis_note": basis_note,
            "sample": copy.deepcopy(SAMPLE), "outcomes": outcomes(),
            "summary": NOTE_VALIDATION_SUMMARY, "doc": DOC}
