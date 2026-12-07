"""Skor güvenilirliği (API sözleşmesi v1.9, Paket A + D; FR-11, NFR-06, NFR-12).

Soru: "Bu puanın güvenilirliği nasıl test edildi, hangi koşullarda yanıltıcı olabilir?"

- **Paket A — yöntem belirsizliği (Monte Carlo).** Aynı veri, oran ve metin sinyalleriyle
  üretimdeki ``scoring.compute_score(components_spec=…)`` ``SAMPLES`` kez çağrılır. Her örnekte
  bileşen ağırlığı ``U(w − d, w + d)``, d = min(5, w − 1), gösterge eşikleri ``a' = a + U(−0,2; 0,2)·(b − a)``,
  ``b' = b + U(−0,2; 0,2)·(b − a)``. Sabit tohumlu ``random.Random`` → aynı girdi her zaman aynı
  sonucu verir. Aralık 5. ve 95. yüzdeliktir (doğrusal enterpolasyon, numpy varsayılanı).
  Bu aralık istatistiksel güven aralığı DEĞİLDİR; yalnızca ağırlık / eşik seçiminin etkisidir.
- **Paket D — yanıltıcı olabilecek koşullar (``caveats``).** Skorun dayandığı dönem (TTM varsa
  TTM) için kural tabanlı uyarılar; her biri kanıt değerleri ve mümkünse kaynak başvuruyla döner.
- **Kontrol listesi (``checks``, sözleşme v1.12).** Tanımlı kontrollerin tamamı sabit sırayla
  ``triggered | clear | not_evaluated`` durumuyla döner; girdisi olmayan veya dönemi skorla
  eşleşmeyen kural artık sessizce atlanmaz, ``not_evaluated`` olarak görünür.
- **Sermaye yapısı bağlamı (``context``, sözleşme v1.16).** 11. kontrol
  ``capital_return_low_equity`` (şiddet ``info``; ``level``'a katılmaz) ve üç bağlam göstergesi
  (``capital_context`` modülü; ön kayıt ``docs/dogrulama-plani-baglam.md``). Skoru değiştirmez.

v3 (sözleşme v1.12, Model C): Monte Carlo yalnızca 5 finansal bileşen üzerinde çalışır (metin
tonu ve risk değişimi skora girmez); bu yüzden ``fallback_tone_model`` uyarısı üretilmez (duygu
modeli ``text_view.tone.model``'den görülür).

Puan hesabı, ağırlıklar ve eşikler DEĞİŞMEZ; bu modül yalnızca ölçer ve uyarır. Saf modüldür
(ağ / veritabanı yok); CLI kısmı (``main``) veritabanını yalnızca çağrıldığında içe aktarır.

Kullanım (SEC'e gitmeden, veritabanındaki veriden v3 skor + ``text_view`` + güvenilirlik; yeni
skor kaydı yazılır)::

    python -m finsight.reliability                 # analiz edilmiş tüm şirketler
    python -m finsight.reliability MSFT AAPL --json sonuc.json

Skor ve güvenilirlik ölçümü yatırım tavsiyesi değildir.
"""

from __future__ import annotations

import argparse
import json
import math
import random
import sys
import time
from collections.abc import Sequence
from datetime import date

from .scoring import (
    BAND_EDGES,
    COMPONENTS,
    METHOD_VERSION,
    WEIGHTS_VERSION,
    _FactView,
    _fact_prior,
    _latest_ratios,
    applicability,
    band,
    compute_score,
)
from . import capital_context
from .ratios import MATCH_TOLERANCE_DAYS
from .xbrl import _materially_restated, build_dynamic

METHOD = "mc-v2"  # v2: ağırlık aralığı simetrik (w = 5 → U(1, 9))
SAMPLES = 1000
SEED = 20261201
WEIGHT_POINTS = 5
THRESHOLD_SHARE = 0.2
INTERVAL_LEVEL = 0.9
BAND_NAMES = ("Güçlü", "Dengeli", "İzlenmeli", "Zayıf")

# Uyarı eşikleri (sözleşme v1.9 tablosu; skor eşiği değildir, yalnızca dikkat çeker).
COVERAGE_HIGH = 0.85
NONOP_GAIN_GAP = 0.05
NONOP_LOSS_GAP = 0.15
ACCRUAL_RATIO = 0.10  # Sloan (1996)
SMALL_REVENUE_USD = 100_000_000
ASSET_GROWTH_UP = 0.50
ASSET_GROWTH_DOWN = -0.33
NEAR_EDGE_POINTS = 2.5
STABILITY_LOW = 0.70
STABILITY_HIGH = 0.90

SEVERITY_ORDER = {"high": 0, "medium": 1, "info": 2}

# Sözleşme v1.12 ``checks``: tanımlı uyarı kontrolleri, sabit sırayla.
CHECK_CODES = ("financial_sector", "low_coverage", "negative_equity_profitable",
               "nonoperating_gain", "nonoperating_loss", "high_accruals", "small_revenue_base",
               "large_asset_change", "restated_data", "near_band_edge",
               capital_context.CHECK_CODE)  # v1.16: 11. kod sona eklendi, sıra değişmez
TRIGGERED, CLEAR, NOT_EVALUATED = "triggered", "clear", "not_evaluated"
# restated_data için bakılan temel kalemler (skorun oranları ve büyüme göstergeleri).
CORE_METRICS = ("revenue", "net_income", "operating_income", "operating_cash_flow", "capex",
                "total_assets", "total_liabilities", "stockholders_equity", "current_assets",
                "current_liabilities")

REASON_NO_TOTAL = ("Toplam skor üretilmediği için (kullanılabilen ağırlık 50'nin altında) "
                   "güvenilirlik ölçülemedi.")
REASON_LEGACY = ("Bu skor güvenilirlik ölçümünden (v1.9) önce kaydedildi. Şirketi yeniden analiz "
                 "edin veya sunucuda `python -m finsight.reliability TICKER` çalıştırın.")
REASON_NO_SCORE = "Skor yok; güvenilirlik ölçülemedi."


def perturbation() -> dict:
    return {"weight_points": WEIGHT_POINTS, "threshold_share": THRESHOLD_SHARE}


def unavailable(reason: str, *, samples: int = SAMPLES, seed: int = SEED) -> dict:
    """Ölçüm yapılamadığında sözleşmedeki şekil (yöntem alanları dolu, ölçüm alanları boş)."""
    return {"status": "unavailable", "reason": reason, "level": None, "method": METHOD,
            "samples": samples, "seed": seed, "perturbation": perturbation(),
            "interval": None, "band_stability": None, "band_distribution": None,
            "nearest_band_edge": None, "saturated_indicators": [], "used_indicators": None,
            "caveats": [], "explanation": None, "computed_with": None}


# --------------------------------------------------------------------------- Paket A


def sample_specs(samples: int = SAMPLES, seed: int = SEED,
                 base: Sequence[dict] = COMPONENTS) -> list[list[dict]]:
    """Monte Carlo örneklerinin bileşen tanımları (deterministik; ``base`` değiştirilmez).

    Sıra sabittir: her örnekte bileşen sırasıyla önce ağırlık, sonra her gösterge için a ve b
    kaydırması çekilir. Ters yönlü göstergede (a > b) w = b − a negatiftir; kaydırmalar en çok
    0,4·|w| farklı olabildiği için a' ≠ b' ve yön korunur.
    """
    rng = random.Random(seed)
    out: list[list[dict]] = []
    for _ in range(samples):
        spec = []
        for comp in base:
            w = comp["weight"]
            delta = min(WEIGHT_POINTS, w - 1)  # simetrik: ortalama ağırlık w kalır
            weight = rng.uniform(w - delta, w + delta)
            indicators = []
            for key, label, kind, a, b in comp["indicators"]:
                width = b - a
                da = rng.uniform(-THRESHOLD_SHARE, THRESHOLD_SHARE) * width
                db = rng.uniform(-THRESHOLD_SHARE, THRESHOLD_SHARE) * width
                indicators.append((key, label, kind, a + da, b + db))
            spec.append({"key": comp["key"], "label": comp["label"], "weight": weight,
                         "indicators": indicators})
        out.append(spec)
    return out


def percentile(sorted_values: Sequence[float], q: float) -> float:
    """Doğrusal enterpolasyonlu yüzdelik (numpy ``percentile`` varsayılanı ile aynı); q 0–1."""
    n = len(sorted_values)
    if n == 0:
        raise ValueError("boş dizi")
    pos = q * (n - 1)
    lo = math.floor(pos)
    hi = min(lo + 1, n - 1)
    frac = pos - lo
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * frac


def simulate(ratios: dict, facts: dict, text_signals: dict | None, dynamic: dict | None,
             samples: int = SAMPLES, seed: int = SEED) -> list[float | None]:
    """Her örnek için üretimdeki ``compute_score``'un toplamı (None: kullanılan ağırlık < 50)."""
    if dynamic is None:  # compute_score'un kendi varsayılanı; bir kez kurulur (hız)
        dynamic = build_dynamic(facts or {})
    return [compute_score(ratios, facts, text_signals, dynamic=dynamic, components_spec=spec
                          )["total"] for spec in sample_specs(samples, seed)]


def nearest_band_edge(total: float) -> dict:
    """45 / 60 / 75 sınırlarından en yakını (eşit uzaklıkta küçük sınır)."""
    edge = min(BAND_EDGES, key=lambda e: (abs(total - e), e))
    return {"edge": edge, "distance": round(abs(total - edge), 1)}


def _distribution(totals: list[float]) -> dict[str, float]:
    counts = {name: 0 for name in BAND_NAMES}
    for t in totals:
        counts[band(t)] += 1
    n = len(totals)
    return {name: round(c / n, 3) for name, c in counts.items()}


# --------------------------------------------------------------------------- göstergeler


def _indicator_specs() -> dict[str, tuple]:
    return {ind[0]: ind for comp in COMPONENTS for ind in comp["indicators"]}


def indicator_usage(score: dict) -> tuple[list[str], int]:
    """(eşik aralığı dışında kalan göstergeler, değerle puanlanan gösterge sayısı).

    Değeri olan ve puanı hesaplanan göstergeler sayılır; kural tabanlı puanlar (değer None,
    ör. net kâr ≤ 0 iken nakit akışı kuralı) ve kural gereği puanı sabitlenen bileşenin
    (``override``: negatif özkaynakta kaldıraç = 0) göstergeleri hariçtir. Doygunluk ham
    değerden belirlenir (puanın yuvarlanmış 0 / 100 olmasından değil): x ≤ a veya x ≥ b.
    """
    specs = _indicator_specs()
    saturated: list[str] = []
    used = 0
    for comp in score.get("components") or []:
        if comp.get("override"):
            continue
        for ind in comp.get("indicators") or []:
            value, key = ind.get("value"), ind.get("key")
            if value is None or ind.get("points") is None or key not in specs:
                continue
            used += 1
            _, _, _, a, b = specs[key]
            t = (value - a) / (b - a)
            if t <= 0 or t >= 1:
                saturated.append(key)
    return saturated, used


# --------------------------------------------------------------------------- Paket D


def _num(value) -> float | None:
    if value is None:
        return None
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    return out if math.isfinite(out) else None


def _as_date(value) -> date | None:
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10]) if value else None
    except ValueError:
        return None


def _at_as_of(view: _FactView, metric: str, as_of: date | None) -> dict | None:
    """Kalem yalnızca dönemi skorun dönemiyle (±7 gün, oranlarla aynı kural) eşleşiyorsa.

    TTM kipinde ``_FactView.at`` TTM'si olmayan kalem için yıllık (E_A) değeri döndürebilir;
    farklı dönemlerin kalemleri bir uyarıda karıştırılmaz, kural sessizce atlanır."""
    item = view.at(metric)
    end = _as_date((item or {}).get("period_end"))
    if item is None or end is None or as_of is None:
        return None
    return item if abs((end - as_of).days) <= MATCH_TOLERANCE_DAYS else None


def _value(item: dict | None) -> float | None:
    return _num(item.get("value")) if item else None


def _source(item: dict | None) -> dict | None:
    """Kalem veya başvuru özetinden {form, accession_no, filing_date}; accession yoksa None."""
    if not item or not item.get("accession_no"):
        return None
    return {"form": item.get("form"), "accession_no": item["accession_no"],
            "filing_date": item.get("filing_date", item.get("filed"))}


def _caveat(code: str, severity: str, message: str, evidence: dict,
            source: dict | None = None) -> dict:
    return {"code": code, "severity": severity, "message": message, "evidence": evidence,
            "source": source}


def _pct(x: float) -> str:
    return f"%{x * 100:.1f}".replace(".", ",")


def _inspectable_parts(item: dict | None) -> int:
    """Kalemin incelenebilen TTM parçası sayısı (``derived_from`` içindeki sözlükler)."""
    return sum(isinstance(p, dict) for p in (item or {}).get("derived_from") or [])


def _restated_parts(item: dict | None, metric: str) -> list[dict]:
    """TTM noktasının (derived_from) sonradan yeniden düzenlenmiş parçaları. Yıllık kayıtlar
    ilk değeri taşımaz (bu kontrol yalnızca TTM dayanağında yapılabilir)."""
    out = []
    for part in (item or {}).get("derived_from") or []:
        # Yalnızca önemli düzeltme (göreli fark > %0,1; yuvarlama farkı uyarı üretmez).
        if isinstance(part, dict) and _materially_restated(part):
            out.append({"metric": metric, "role": part.get("role"),
                        "period_end": part.get("period_end"), "value": _num(part.get("value")),
                        "original_value": _num(part.get("original_value")),
                        "accession_no": part.get("accession_no"), "form": part.get("form")})
    return out


def _cond(value: float | None, predicate) -> bool | None:
    """Üç değerli koşul: girdi yoksa None (bilinmiyor), varsa predicate sonucu."""
    return None if value is None else bool(predicate(value))


def _all(*conditions: bool | None) -> bool | None:
    """Üç değerli VE (Kleene): biri kesin yanlışsa False, hepsi doğruysa True, değilse None.

    Böylece girdilerden biri eksik olsa da sonucu kesinleşen kural ``clear`` sayılır (ör.
    özkaynak pozitifse ``negative_equity_profitable`` net kâr bilinmeden de tetiklenemez);
    sonucu bilinemeyen kural ``not_evaluated`` olur."""
    if any(c is False for c in conditions):
        return False
    if all(c is True for c in conditions):
        return True
    return None


def _status(fired: bool | None) -> str:
    return NOT_EVALUATED if fired is None else (TRIGGERED if fired else CLEAR)


def _has_sic(sic) -> bool:
    try:
        int(str(sic).strip())
    except (TypeError, ValueError):
        return False
    return sic not in (None, "")


def evaluate(score: dict, ratios: dict, facts: dict, text_signals: dict | None,
             dynamic: dict | None, sic=None, *, context: dict | None = None, cik=None,
             reported: dict | None = None) -> tuple[list[dict], list[dict]]:
    """Paket D kuralları: (``caveats``, ``checks``).

    ``caveats``: tetiklenen uyarılar, önem sırasıyla (high → medium → info), kural sırası
    korunur (sözleşme v1.9). ``checks``: ``CHECK_CODES`` sırasıyla her kontrolün durumu
    ``triggered | clear | not_evaluated`` (sözleşme v1.12). Kalem erişimi skorla aynıdır
    (``scoring._FactView``: TTM varsa TTM, ±7 gün); girdisi olmayan veya dönemi skorun dönemiyle
    eşleşmeyen kural ``not_evaluated`` olur. ``text_signals`` v3'te kullanılmaz (ton skora
    girmez; ``fallback_tone_model`` üretilmez), eski çağıranlarla uyum için kabul edilir.

    v1.16: ``capital_return_low_equity`` yıllık (10-K) bağlam göstergeleriyle değerlendirilir
    (``context``: ``capital_context.build_context(facts, cik, reported)``; verilmezse burada
    aynı parametrelerle kurulur, ``assess`` ile tutarlı).
    ``not_evaluated`` ise check kaydında ek ``reason`` alanı bulunur."""
    del text_signals
    facts = facts or {}
    if dynamic is None:
        dynamic = build_dynamic(facts)
    periods = (ratios or {}).get("periods") or []
    as_of = periods[-1] if periods else None
    view = _FactView(facts, dynamic, as_of)
    latest = _latest_ratios(ratios, as_of)
    out: list[dict] = []
    status: dict[str, str] = {}
    score_source = _source(score.get("as_of_filing"))

    # financial_sector (SIC yoksa değerlendirilemez)
    if not _has_sic(sic):
        status["financial_sector"] = NOT_EVALUATED
    elif applicability(sic)["status"] == "limited":
        status["financial_sector"] = TRIGGERED
        out.append(_caveat(
            "financial_sector", "high",
            "Şirket finans, sigorta veya gayrimenkul sektöründe (SIC 6000–6799); skor yöntemi "
            "bu kuruluşlar için tasarlanmadı (cari oran ve kaldıraç ölçütleri aynı anlamı "
            "taşımaz).", {"sic": str(sic)}))
    else:
        status["financial_sector"] = CLEAR

    # low_coverage
    coverage = _num(score.get("coverage"))
    status["low_coverage"] = _status(_cond(coverage, lambda c: c < 1))
    if status["low_coverage"] == TRIGGERED:
        out.append(_caveat(
            "low_coverage", "high" if coverage < COVERAGE_HIGH else "medium",
            f"Skor eksik bileşenlerle hesaplandı (kullanılan ağırlık {_pct(coverage)}); eksik "
            "bileşenlerin ağırlığı kalanlara dağıtıldı.",
            {"coverage": coverage, "used_weight": score.get("used_weight"),
             "total_weight": score.get("total_weight"),
             "missing_components": list(score.get("missing_components") or [])},
            score_source))

    # Yalnızca skorun dönemine (as_of, ±7 gün) ait kalemler; dönemi tutmayan kalem None.
    as_of_date = _as_date(as_of)
    equity_item = _at_as_of(view, "stockholders_equity", as_of_date)
    ni_item = _at_as_of(view, "net_income", as_of_date)
    ocf_item = _at_as_of(view, "operating_cash_flow", as_of_date)
    assets_item = _at_as_of(view, "total_assets", as_of_date)
    revenue_item = _at_as_of(view, "revenue", as_of_date)
    op_item = _at_as_of(view, "operating_income", as_of_date)
    equity, ni, ocf = _value(equity_item), _value(ni_item), _value(ocf_item)
    assets, revenue = _value(assets_item), _value(revenue_item)

    # negative_equity_profitable
    fired = _all(_cond(equity, lambda v: v <= 0), _cond(ni, lambda v: v > 0),
                 _cond(ocf, lambda v: v > 0))
    status["negative_equity_profitable"] = _status(fired)
    if fired:
        out.append(_caveat(
            "negative_equity_profitable", "high",
            "Özkaynak negatif veya sıfır, ama şirket kârlı ve faaliyet nakit akışı pozitif. "
            "Kaldıraç bileşeni kural gereği 0 puan aldı; bu durum zayıflıktan değil hisse geri "
            "alımı / temettü birikiminden kaynaklanıyor olabilir.",
            {"stockholders_equity": equity, "net_income": ni, "operating_cash_flow": ocf},
            _source(equity_item)))

    net_margin = _num((latest.get("net_margin") or {}).get("value"))
    op_margin = _num((latest.get("operating_margin") or {}).get("value"))
    # Marjlar oranlardan; girdileri (net kâr, faaliyet kârı, gelir) aynı dönemde olmalı. Dönemi
    # tutmayan girdi varsa iki marj kuralı da değerlendirilemez.
    if None in (ni_item, op_item, revenue_item):
        net_margin = op_margin = None
    gap = (net_margin - op_margin) if None not in (net_margin, op_margin) else None
    # nonoperating_gain: yalnızca kârlı şirkette (zararda fark faiz geliri vb. olabilir,
    # kârlılığı şişirmez)
    fired = _all(_cond(net_margin, lambda v: v > 0), _cond(gap, lambda v: v > NONOP_GAIN_GAP))
    status["nonoperating_gain"] = _status(fired)
    if fired:
        out.append(_caveat(
            "nonoperating_gain", "medium",
            f"Net kâr marjı ({_pct(net_margin)}) faaliyet kâr marjını ({_pct(op_margin)}) "
            "belirgin biçimde aşıyor; faaliyet dışı veya tek seferlik bir kazanç kârlılığı "
            "olduğundan yüksek gösteriyor olabilir.",
            {"net_margin": net_margin, "operating_margin": op_margin,
             "difference": net_margin - op_margin}, _source(ni_item)))
    # nonoperating_loss
    fired = _all(_cond(op_margin, lambda v: v > 0),
                 _cond(gap, lambda v: -v > NONOP_LOSS_GAP))
    status["nonoperating_loss"] = _status(fired)
    if fired:
        out.append(_caveat(
            "nonoperating_loss", "medium",
            f"Faaliyet kâr marjı ({_pct(op_margin)}) net kâr marjının ({_pct(net_margin)}) "
            "çok üzerinde; olağandışı gider, değer düşüklüğü veya vergi etkisi net kârı "
            "düşürmüş olabilir.",
            {"net_margin": net_margin, "operating_margin": op_margin,
             "difference": op_margin - net_margin}, _source(ni_item)))

    # high_accruals (Sloan, 1996): dönem sonu toplam varlıkla; varlık ≤ 0 ise oran anlamsız
    accruals = ((ni - ocf) / assets if None not in (ni, ocf, assets) and assets > 0 else None)
    fired = _all(_cond(ni, lambda v: v > 0), _cond(accruals, lambda v: v > ACCRUAL_RATIO))
    status["high_accruals"] = _status(fired)
    if fired:
        out.append(_caveat(
            "high_accruals", "medium",
            f"Net kâr faaliyet nakit akışını toplam varlıkların {_pct(accruals)}'i kadar "
            "aşıyor (tahakkuk oranı yüksek); kârın nakde dönüşmeyen kısmı büyük (Sloan, "
            "1996).",
            {"net_income": ni, "operating_cash_flow": ocf, "total_assets": assets,
             "accrual_ratio": accruals}, _source(ni_item)))

    # small_revenue_base
    status["small_revenue_base"] = _status(_cond(revenue, lambda v: v < SMALL_REVENUE_USD))
    if status["small_revenue_base"] == TRIGGERED:
        out.append(_caveat(
            "small_revenue_base", "medium",
            "Gelir 100 milyon USD'nin altında; küçük tabanda yüzde değişimler ve marjlar oynak "
            "olabilir.", {"revenue": revenue}, _source(revenue_item)))

    # large_asset_change: bir yıl önceki bilanço (TTM'de E_Q − 1 yıl, yıllıkta önceki mali yıl)
    prev_item, prev, change = None, None, None
    if assets_item is not None and assets is not None:
        if view.use_dynamic:
            prev_item = (dynamic.get("prior") or {}).get("total_assets")
        else:
            prev_item = _fact_prior(facts, "total_assets", assets_item["period_end"])
        prev = _value(prev_item)
        if prev is not None and prev > 0:
            change = assets / prev - 1
    fired = _cond(change, lambda v: v > ASSET_GROWTH_UP or v < ASSET_GROWTH_DOWN)
    status["large_asset_change"] = _status(fired)
    if fired:
        out.append(_caveat(
            "large_asset_change", "medium",
            f"Toplam varlıklar bir yılda {_pct(change)} değişti; hızlı büyüme, "
            "birleşme / satın alma veya elden çıkarma olabilir; oranlar ve büyüme önceki "
            "dönemle doğrudan karşılaştırılamayabilir.",
            {"total_assets": assets, "prior_total_assets": prev, "change": change,
             "period_end": assets_item.get("period_end"),
             "prior_period_end": prev_item.get("period_end")},
            _source(assets_item)))

    # restated_data: skorun kullandığı temel kalemlerin TTM parçaları. Yıllık dayanakta ilk
    # raporlanan değer tutulmadığı için değerlendirilemez (sözleşme v1.12). TTM'de hiçbir
    # kalemin parçası (derived_from) incelenemediyse (TTM kurulamamış / yıllığa düşmüş) de
    # not_evaluated; kısmi inceleme "skorun TTM parçalarında yeniden düzenleme bulunmadı"
    # anlamında clear olabilir.
    if not view.use_dynamic:
        status["restated_data"] = NOT_EVALUATED
    else:
        restated: list[dict] = []
        seen: set[tuple] = set()
        inspected = 0
        for metric in CORE_METRICS:
            items = [_at_as_of(view, metric, as_of_date)]
            if metric in ("revenue", "net_income"):  # büyüme göstergesinin önceki dönemi
                items.append(view.growth_pair(metric)[1])
            parts = []
            for item in items:
                inspected += _inspectable_parts(item)
                parts += _restated_parts(item, metric)
            for part in parts:  # (kalem, başvuru, dönem) üçlüsüne göre tekil
                key = (part["metric"], part["accession_no"], str(part["period_end"]))
                if key not in seen:
                    seen.add(key)
                    restated.append(part)
        status["restated_data"] = (TRIGGERED if restated else
                                   CLEAR if inspected else NOT_EVALUATED)
        if restated:
            first = restated[0]
            out.append(_caveat(
                "restated_data", "info",
                "Skorun kullandığı kalemlerden bazıları sonradan yeniden düzenlenmiş "
                "(restated); en son raporlanan değer kullanıldı, ilk değer kanıtta gösterildi.",
                {"items": restated},
                {"form": first["form"], "accession_no": first["accession_no"],
                 "filing_date": None} if first.get("accession_no") else None))

    # near_band_edge
    total = _num(score.get("total"))
    edge = nearest_band_edge(total) if total is not None else None
    status["near_band_edge"] = _status(
        _cond(edge["distance"] if edge else None, lambda v: v < NEAR_EDGE_POINTS))
    if status["near_band_edge"] == TRIGGERED:
        out.append(_caveat(
            "near_band_edge", "medium",
            f"Toplam skor ({_dec(total)}) {edge['edge']} bant sınırına "
            f"{_dec(edge['distance'])} puan uzaklıkta; ağırlık veya eşiklerdeki küçük bir "
            "değişiklik bandı değiştirebilir.",
            {"total": total, **edge}, score_source))

    # capital_return_low_equity (v1.16, ön kayıt §4): bilgi uyarısı, level'a katılmaz.
    if context is None:
        context = capital_context.build_context(facts, cik, reported)
    cap = capital_context.evaluate_check(context, sic)
    status[capital_context.CHECK_CODE] = cap["status"]
    if cap["status"] == TRIGGERED:
        out.append(_caveat(capital_context.CHECK_CODE, capital_context.SEVERITY,
                           capital_context.MESSAGE, capital_context.caveat_evidence(context),
                           capital_context.caveat_source(context)))

    out.sort(key=lambda c: SEVERITY_ORDER[c["severity"]])  # kararlı sıralama
    check_list = [{"code": code, "status": status[code]} for code in CHECK_CODES]
    if cap["status"] == NOT_EVALUATED:
        check_list[-1]["reason"] = cap["reason"]
    return out, check_list


def caveats(score: dict, ratios: dict, facts: dict, text_signals: dict | None,
            dynamic: dict | None, sic=None, *, cik=None,
            reported: dict | None = None) -> list[dict]:
    """Sözleşme v1.9 Paket D: tetiklenen uyarılar (``evaluate``'in ilk öğesi)."""
    return evaluate(score, ratios, facts, text_signals, dynamic, sic, cik=cik,
                    reported=reported)[0]


def checks(score: dict, ratios: dict, facts: dict, text_signals: dict | None,
           dynamic: dict | None, sic=None, *, cik=None,
           reported: dict | None = None) -> list[dict]:
    """Sözleşme v1.12 ``checks`` (v1.16: 11 kontrol): her kontrolün durumu, sabit sırayla."""
    return evaluate(score, ratios, facts, text_signals, dynamic, sic, cik=cik,
                    reported=reported)[1]


# --------------------------------------------------------------------------- seviye ve özet


def level(band_stability: float | None, coverage: float | None, caveat_list: list[dict]) -> str:
    """Sözleşme v1.9 ``level`` kuralı (açık ve sabit)."""
    severities = {c["severity"] for c in caveat_list}
    if band_stability is None or band_stability < STABILITY_LOW or "high" in severities \
            or coverage is None or coverage < COVERAGE_HIGH:
        return "low"
    if band_stability >= STABILITY_HIGH and coverage == 1 \
            and not ({"high", "medium"} & severities):
        return "high"
    return "medium"


def _dec(x: float, digits: int = 1) -> str:
    return f"{x:.{digits}f}".replace(".", ",")


NOTE_INTERVAL_DISCLAIMER = ("Bu aralık istatistiksel güven aralığı değildir: yalnızca ağırlık "
                            "ve eşik seçiminin skora etkisini ölçer; veri hatasını, sektör "
                            "farkını ve geleceği öngörme gücünü kapsamaz.")


def _explanation(samples: int, valid: int, interval: dict | None, base_band: str,
                 stability: float | None, caveat_list: list[dict],
                 check_list: list[dict] | None = None) -> str:
    """Türkçe özet. v1.12: "güven aralığı değildir" cümlesiyle BAŞLAR (sözleşme v1.12)."""
    parts = [NOTE_INTERVAL_DISCLAIMER,
             f"Ağırlıklar ±{WEIGHT_POINTS} puan, eşikler aralık genişliğinin ±%"
             f"{round(THRESHOLD_SHARE * 100)}'si kadar rastgele değiştirilerek skor {samples} "
             "kez yeniden hesaplandı."]
    if interval is not None and stability is not None:
        parts.append(f"Örneklerin %90'ı {_dec(interval['low'])}–{_dec(interval['high'])} "
                     f"aralığında kaldı; taban bantta ({base_band}) kalma oranı "
                     f"%{round(stability * 100)}.")
    else:
        parts.append("Hiçbir örnekte toplam skor üretilemedi; aralık ölçülemedi.")
    if valid < samples:
        parts.append(f"{samples - valid} örnekte kullanılan ağırlık 50'nin altına düştüğü için "
                     "toplam üretilmedi; bu örnekler aralığa girmedi.")
    high = sum(c["severity"] == "high" for c in caveat_list)
    medium = sum(c["severity"] == "medium" for c in caveat_list)
    info = len(caveat_list) - high - medium
    if check_list is not None:
        # v1.16: kapsam dışı (finansal sektör / özkaynak ≤ 0) olan bağlam kontrolü veri
        # yetersizliği sayılmaz, ayrı belirtilir.
        out_of_scope = sum(c["status"] == NOT_EVALUATED
                           and c.get("reason") in capital_context.OUT_OF_SCOPE_REASONS
                           for c in check_list)
        skipped = sum(c["status"] == NOT_EVALUATED for c in check_list) - out_of_scope
        text = (f"Tanımlı uyarı kontrolleri: {len(check_list)} kontrolden "
                f"{len(caveat_list)} tetiklendi (yüksek {high}, orta {medium}, bilgi "
                f"{info}); {skipped} kontrol veri yetersizliğinden değerlendirilemedi")
        if out_of_scope:
            text += (f"; {out_of_scope} kontrol kapsam dışı olduğu için (finansal sektör veya "
                     "sıfır / negatif özkaynak) uygulanmadı")
        parts.append(text + ".")
    else:
        parts.append(f"Yanıltıcı olabilecek koşul: {len(caveat_list)} uyarı (yüksek {high}, "
                     f"orta {medium}, bilgi {info}).")
    parts.append("Yatırım tavsiyesi değildir.")
    return " ".join(parts)


def assess(score: dict | None, ratios: dict, facts: dict, text_signals: dict | None,
           dynamic: dict | None = None, sic=None, *, samples: int = SAMPLES,
           seed: int = SEED, cik=None, reported: dict | None = None) -> dict:
    """Skorun güvenilirliği (sözleşme v1.9 ``reliability``; v1.12 ``checks``). Saf ve
    deterministiktir.

    score: ``compute_score`` çıktısı (aynı ratios / facts / dynamic ile). ``text_signals`` v3'te
    skoru etkilemez (uyum için kabul edilir). Toplam None ise ``unavailable``.
    ``cik`` (v1.16, isteğe bağlı) yalnızca ``context.sources[].url`` için kullanılır.
    ``reported`` (v1.16, ön kayıt §7): ``xbrl.context_items_reported`` çıktısı (şirket kaydı).
    """
    if not score:
        return unavailable(REASON_NO_SCORE, samples=samples, seed=seed)
    total = _num(score.get("total"))
    if total is None:
        return unavailable(REASON_NO_TOTAL, samples=samples, seed=seed)
    facts = facts or {}
    if dynamic is None:
        dynamic = build_dynamic(facts)
    base_band = band(total)

    totals = simulate(ratios, facts, text_signals, dynamic, samples, seed)
    valid = sorted(t for t in totals if t is not None)
    if valid:
        interval = {"low": round(percentile(valid, 0.05), 1),
                    "high": round(percentile(valid, 0.95), 1), "level": INTERVAL_LEVEL}
        distribution = _distribution(valid)
        stability = distribution[base_band]
        # level ham (yuvarlanmamış) oranla: 0,6996 → 0,700'e yuvarlanıp "low"dan kaçmasın.
        raw_stability = sum(band(t) == base_band for t in valid) / len(valid)
    else:  # tüm örneklerde kullanılan ağırlık < 50 (yalnızca sınırdaki kapsamda olası)
        interval, distribution, stability, raw_stability = None, None, None, None

    context = capital_context.build_context(facts, cik, reported)
    caveat_list, check_list = evaluate(score, ratios, facts, text_signals, dynamic, sic,
                                       context=context, cik=cik, reported=reported)
    saturated, used = indicator_usage(score)
    coverage = _num(score.get("coverage"))
    return {
        "status": "ok", "reason": None,
        "level": level(raw_stability, coverage, caveat_list),
        "method": METHOD, "samples": samples, "seed": seed, "perturbation": perturbation(),
        "interval": interval,
        "band_stability": stability,
        "band_distribution": distribution,
        "nearest_band_edge": nearest_band_edge(total),
        "saturated_indicators": saturated,
        "used_indicators": used,
        "caveats": caveat_list,
        "checks": check_list,
        "explanation": _explanation(samples, len(valid), interval, base_band, stability,
                                    caveat_list, check_list),
        "computed_with": {"weights_version": WEIGHTS_VERSION, "method_version": METHOD_VERSION},
        "context": capital_context.public_context(context),  # v1.16; eski kayıtlarda yok
    }


def reliability_for_view(score: dict | None) -> dict:
    """API görünümü: kayıtlı skordaki ``reliability``; yoksa / toplam None ise ``unavailable``."""
    if not score:
        return unavailable(REASON_NO_SCORE)
    if score.get("total") is None:
        return unavailable(REASON_NO_TOTAL)
    rel = score.get("reliability")
    if not isinstance(rel, dict) or not rel.get("status"):
        return unavailable(REASON_LEGACY)
    return rel


# --------------------------------------------------------------------------- CLI


def _fmt(x, digits: int = 1) -> str:
    return "—" if x is None else _dec(float(x), digits)


def _iso(value) -> str | None:
    return value.isoformat() if isinstance(value, date) else (str(value) if value else None)


def main(argv: list[str] | None = None) -> int:
    from .console import safe_stdio

    safe_stdio()  # Windows'ta yönlendirilen çıktıda cp1254 çökmesi
    parser = argparse.ArgumentParser(
        description="Skoru (v3), metinsel risk görünümünü (text_view) ve güvenilirlik ölçümünü "
                    "veritabanındaki veriden yeniden hesaplar (SEC'e gitmez; yeni skor kaydı "
                    "yazar).")
    parser.add_argument("tickers", nargs="*", help="Şirketler (varsayılan: analiz edilmiş tümü)")
    parser.add_argument("--json", dest="json_path", help="Sonucu JSON olarak bu dosyaya yaz")
    args = parser.parse_args(argv)

    from sqlalchemy import select

    from . import DISCLAIMER
    from . import repository as repo
    from .db import init_db, make_engine, make_session_factory
    from .jobs import compute_and_save_score
    from .models import Company
    from .views import json_safe

    wanted = {t.upper() for t in args.tickers} if args.tickers else None
    engine = make_engine()
    init_db(engine)
    rows: list[dict] = []
    with make_session_factory(engine)() as session:
        companies = session.scalars(select(Company).order_by(Company.ticker)).all()
        for company in companies:
            ticker = (company.ticker or "").upper()
            if wanted is not None and ticker not in wanted:
                continue
            if not repo.is_company_analyzed(session, company.id):
                continue
            old = repo.load_latest_score(session, company.id)
            timings: dict = {}
            started = time.perf_counter()
            score = compute_and_save_score(session, company.id, timings=timings)
            rel = score["reliability"]
            old_total = _num((old or {}).get("total"))
            rows.append({
                "ticker": ticker, "previous_total": old_total, "total": score.get("total"),
                "previous_method_version": (old or {}).get("method_version"),
                "method_version": score.get("method_version"),
                "band": score.get("band"), "as_of_period": _iso(score.get("as_of_period")),
                "total_unchanged": old is None or old_total == _num(score.get("total")),
                "reliability_seconds": round(timings.get("reliability_s", 0.0), 3),
                "seconds": round(time.perf_counter() - started, 3),
                "reliability": json_safe(rel),
                "text_view": json_safe(score.get("text_view"))})
    if wanted is not None:
        missing = sorted(wanted - {r["ticker"] for r in rows})
        if missing:
            print(f"Analiz edilmiş şirket bulunamadı: {', '.join(missing)}", file=sys.stderr)
    if not rows:
        print("Analiz edilmiş şirket yok.", file=sys.stderr)
        return 2

    print(f"Skor güvenilirliği ({METHOD}, {SAMPLES} örnek, tohum {SEED}): {len(rows)} şirket\n")
    print(f"{'Şirket':8s} {'Önceki':>7s} {'Toplam':>7s} {'Aynı':5s} {'Seviye':7s} "
          f"{'Aralık (%90)':>14s} {'Bant kar.':>9s} {'Sınır':>11s} {'Süre sn':>8s} "
          f"{'Metin':11s}  Uyarılar")
    for r in rows:
        rel = r["reliability"]
        iv = rel.get("interval")
        edge = rel.get("nearest_band_edge")
        print(f"{r['ticker']:8s} {_fmt(r['previous_total']):>7s} {_fmt(r['total']):>7s} "
              f"{'evet' if r['total_unchanged'] else 'HAYIR':5s} {rel.get('level') or '—':7s} "
              f"{(_fmt(iv['low']) + '–' + _fmt(iv['high'])) if iv else '—':>14s} "
              f"{_fmt(rel.get('band_stability'), 2):>9s} "
              f"{(str(edge['edge']) + ' / ' + _fmt(edge['distance'])) if edge else '—':>11s} "
              f"{_fmt(r['reliability_seconds'], 2):>8s} "
              f"{(r['text_view'] or {}).get('status') or '—':11s}  "
              f"{', '.join(c['code'] for c in rel.get('caveats') or []) or '—'}")
    changed = [r["ticker"] for r in rows if not r["total_unchanged"]]
    if changed:
        methods = sorted({str(r["previous_method_version"]) for r in rows
                          if not r["total_unchanged"]
                          and r["previous_method_version"] != r["method_version"]})
        why = (f"yöntem sürümü değişti ({', '.join(methods)} → {METHOD_VERSION}) ya da veri "
               "önceki skordan sonra güncellenmiş olabilir" if methods else
               "veri önceki skordan sonra güncellenmiş olabilir; puan kuralları değişmedi")
        print(f"\nUyarı: toplamı önceki kayıttan farklı şirketler: {', '.join(changed)} "
              f"({why}).")
    print(f"\n{DISCLAIMER}")
    if args.json_path:
        with open(args.json_path, "w", encoding="utf-8") as fh:
            json.dump({"tool": "finsight.reliability", "method": METHOD, "samples": SAMPLES,
                       "seed": SEED, "companies": rows, "disclaimer": DISCLAIMER},
                      fh, ensure_ascii=False, indent=1)
        print(f"JSON: {args.json_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
