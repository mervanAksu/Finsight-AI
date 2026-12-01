"""Akademik karşılaştırma ölçütleri: Altman Z″ ve Piotroski F (FR-11 doğrulama, Paket B).

Saf fonksiyonlar; ağ ve veritabanı yok. Eksik girdi sıfır sayılmaz: bileşen ``None`` olur ve
``missing`` listesinde adıyla belirtilir. Katsayılar ve eşikler TEK YERDE (aşağıdaki sabitler)
tanımlıdır; künyeler araştırmacı tarafından doğrulanır (``docs/dogrulama-plani.md`` §3).

Künyeler:
- Altman, E. I. (1968). Financial ratios, discriminant analysis and the prediction of corporate
  bankruptcy. *The Journal of Finance, 23*(4), 589–609.
- Altman, E. I., Hartzell, J., & Peck, M. (1998). Emerging market corporate bonds—A scoring
  system. In R. M. Levich (Ed.), *Emerging market capital flows* (pp. 391–400). Springer.
  https://doi.org/10.1007/978-1-4615-6197-2_25 (ilk yayın: Salomon Brothers, 1995)
- Altman, E. I. (2002). *Corporate distress prediction models in a turbulent economic and
  Basel II environment* [Working paper]. NYU Stern School of Business.
  — Z″ (üretici olmayan şirketler, SABİT TERİMSİZ sürüm): Z″ = 6,56·X1 + 3,26·X2 + 6,72·X3 +
  1,05·X4; +3,25 sabitli gelişmekte olan piyasa (EM) sürümü KULLANILMAZ.
- Piotroski, J. D. (2000). Value investing: The use of historical financial statement
  information to separate winners from losers. *Journal of Accounting Research, 38*
  (Supplement), 1–41.

Bu ölçütler yatırım tavsiyesi değildir; yalnızca FinSight skorunun yakınsak geçerliliğini
ölçmek için hesaplanır.
"""

from __future__ import annotations

import math

# --- Altman Z″ (Altman 2000, üretici olmayan şirketler) --------------------------------------
Z2_COEFFICIENTS = {"x1": 6.56, "x2": 3.26, "x3": 6.72, "x4": 1.05}
Z2_DISTRESS_BELOW = 1.10   # z < 1,10 → sıkıntı (birincil kaynakta doğrulandı)
# z > 2,60 → güvenli; arası gri bölge. NOT: yaygın kullanılan 2,60 eşiği birincil kaynakta
# doğrulanamadı (araştırmacı, 2 Aralık 2026); raporda bu not düşülür.
Z2_SAFE_ABOVE = 2.60
Z2_SAFE_THRESHOLD_NOTE = ("Z″ güvenli bölge eşiği 2,60 yaygın kullanımdır; birincil kaynakta "
                          "doğrulanamadı.")
ZONE_DISTRESS = "sıkıntı"
ZONE_GREY = "gri"
ZONE_SAFE = "güvenli"
ZONE_ORDER = (ZONE_DISTRESS, ZONE_GREY, ZONE_SAFE)

# --- Piotroski F (Piotroski 2000) ----------------------------------------------------------
F_SIGNALS = ("roa", "cfo", "delta_roa", "accrual", "delta_lever", "delta_liquid",
             "eq_offer", "delta_margin", "delta_turn")
# Birincil ölçüt F8 (plan "Sapmalar", 1. inceleme): EQ_OFFER hariç 8 sinyal. EQ_OFFER etiketi
# (ProceedsFromIssuanceOfCommonStock) ihraç olmayan yıllarda çoğunlukla hiç raporlanmadığı
# için eksikliği rastgele değildir. F8 = toplam × 8 / mevcut sinyal (en az F8_MIN_SIGNALS).
F8_SIGNALS = tuple(k for k in F_SIGNALS if k != "eq_offer")
F8_MIN_SIGNALS = 6
# Duyarlılık: ham F9 yalnızca dokuz sinyalin HEPSİ varsa.


def _num(x) -> float | None:
    if x is None or isinstance(x, bool):
        return None
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _div(a, b) -> float | None:
    a, b = _num(a), _num(b)
    if a is None or b is None or b == 0:
        return None
    return a / b


def z2_zone(z: float | None) -> str | None:
    if z is None:
        return None
    if z < Z2_DISTRESS_BELOW:
        return ZONE_DISTRESS
    if z > Z2_SAFE_ABOVE:
        return ZONE_SAFE
    return ZONE_GREY


def altman_z2(*, current_assets=None, current_liabilities=None, total_assets=None,
              retained_earnings=None, ebit=None, book_equity=None,
              total_liabilities=None) -> dict:
    """Altman Z″.

    X1 = (dönen varlık − kısa vadeli yükümlülük) / toplam varlık
    X2 = birikmiş kârlar / toplam varlık
    X3 = EBIT / toplam varlık (EBIT yaklaşığı: faaliyet kârı, OperatingIncomeLoss)
    X4 = özkaynak (defter değeri) / toplam yükümlülük

    Toplam varlık ≤ 0 ise X1–X3, toplam yükümlülük ≤ 0 ise X4 hesaplanmaz. Dört bileşenden biri
    eksikse ``z`` None. Dönüş: {"z", "zone", "components": {x1..x4}, "missing": [..],
    "reason"}.
    """
    ta, tl = _num(total_assets), _num(total_liabilities)
    ta_ok = ta is not None and ta > 0
    missing: list[str] = []
    reasons: list[str] = []

    def need(name: str, value) -> float | None:
        v = _num(value)
        if v is None:
            missing.append(name)
        return v

    ca, cl = need("current_assets", current_assets), need("current_liabilities",
                                                           current_liabilities)
    re_ = need("retained_earnings", retained_earnings)
    ebit_ = need("ebit", ebit)
    be = need("book_equity", book_equity)
    if ta is None:
        missing.append("total_assets")
    if tl is None:
        missing.append("total_liabilities")
    if ta is not None and not ta_ok:
        reasons.append("toplam varlık sıfır veya negatif")
    if tl is not None and tl <= 0:
        reasons.append("toplam yükümlülük sıfır veya negatif")

    comps = {
        "x1": (ca - cl) / ta if ta_ok and ca is not None and cl is not None else None,
        "x2": re_ / ta if ta_ok and re_ is not None else None,
        "x3": ebit_ / ta if ta_ok and ebit_ is not None else None,
        "x4": be / tl if tl is not None and tl > 0 and be is not None else None,
    }
    if all(v is not None for v in comps.values()):
        z = sum(Z2_COEFFICIENTS[k] * v for k, v in comps.items())
    else:
        z = None
        if missing:
            reasons.insert(0, "eksik veri: " + ", ".join(missing))
    return {"z": z, "zone": z2_zone(z), "components": comps, "missing": missing,
            "reason": "; ".join(reasons) or None}


def _ratio_change(cur: float | None, prev: float | None) -> float | None:
    return cur - prev if cur is not None and prev is not None else None


def piotroski_f(cur: dict, prev: dict) -> dict:
    """Piotroski F (9 ikili sinyal; Piotroski 2000 tanımları, docs/dogrulama-plani.md §3).

    cur / prev: mali yıl t ve t−1 kalemleri (değerler sayı veya None):
      net_income, operating_cash_flow, total_assets (dönem sonu), total_assets_begin (yıl başı
      = önceki mali yıl sonu), long_term_debt (toplam uzun vadeli borç), current_assets,
      current_liabilities, gross_profit, revenue, equity_issuance (yıl içinde adi hisse
      ihracından nakit; yalnızca cur için kullanılır).

    Sinyaller (1 = olumlu):
      roa          ROA = net kâr / yıl başı TA > 0
      cfo          CFO / yıl başı TA > 0
      delta_roa    ROA_t − ROA_{t−1} > 0 (ikisi de yıl başı TA ile)
      accrual      CFO > net kâr (XBRL'de olağanüstü kalem ayrımı yok; net kâr kullanılır)
      delta_lever  Δ(toplam uzun vadeli borç / ortalama TA) < 0 (değişmezse 0)
      delta_liquid Δcari oran > 0
      eq_offer     yıl içinde adi hisse ihracı yok: ihraç = 0 → 1, > 0 → 0; etiket yoksa None
                   (eksik veri sıfır değildir)
      delta_margin Δbrüt marj > 0
      delta_turn   Δ(satış / yıl başı TA) > 0

    delta_lever yalnızca iki yılın borç etiketi aynıysa hesaplanır (``long_term_debt_tag``
    verilmişse karşılaştırılır; farklıysa None).

    Dönüş: {"f8", "f9_raw", "signals": {ad: 0|1|None}, "available" (9 üzerinden),
    "available8", "missing": [ad], "reason"}.
    f8 (birincil): EQ_OFFER hariç 8 sinyal; en az ``F8_MIN_SIGNALS`` varsa toplam × 8 /
    mevcut (ondalıklı olabilir), yoksa None. f9_raw (duyarlılık): 9 sinyalin hepsi varsa ham
    toplam, yoksa None.
    """
    def g(d: dict, key: str) -> float | None:
        return _num((d or {}).get(key))

    def pos_div(a, b) -> float | None:  # payda pozitif olmalı
        b = _num(b)
        return _div(a, b) if b is not None and b > 0 else None

    def avg(a, b) -> float | None:
        a, b = _num(a), _num(b)
        return (a + b) / 2 if a is not None and b is not None else None

    ni = g(cur, "net_income")
    cfo = g(cur, "operating_cash_flow")
    roa_cur = pos_div(ni, g(cur, "total_assets_begin"))
    cfo_scaled = pos_div(cfo, g(cur, "total_assets_begin"))
    roa_prev = pos_div(g(prev, "net_income"), g(prev, "total_assets_begin"))
    lever_cur = pos_div(g(cur, "long_term_debt"), avg(g(cur, "total_assets"),
                                                      g(cur, "total_assets_begin")))
    tag_cur, tag_prev = (cur or {}).get("long_term_debt_tag"), (prev or {}).get(
        "long_term_debt_tag")
    if tag_cur is not None and tag_prev is not None and tag_cur != tag_prev:
        lever_cur = None  # iki yılda farklı borç etiketi: Δ anlamlı değil
    lever_prev = pos_div(g(prev, "long_term_debt"), avg(g(prev, "total_assets"),
                                                        g(prev, "total_assets_begin")))
    liq_cur = pos_div(g(cur, "current_assets"), g(cur, "current_liabilities"))
    liq_prev = pos_div(g(prev, "current_assets"), g(prev, "current_liabilities"))
    gm_cur = pos_div(g(cur, "gross_profit"), g(cur, "revenue"))
    gm_prev = pos_div(g(prev, "gross_profit"), g(prev, "revenue"))
    turn_cur = pos_div(g(cur, "revenue"), g(cur, "total_assets_begin"))
    turn_prev = pos_div(g(prev, "revenue"), g(prev, "total_assets_begin"))
    issuance = g(cur, "equity_issuance")

    def flag(cond: bool | None) -> int | None:
        return None if cond is None else int(bool(cond))

    d_roa = _ratio_change(roa_cur, roa_prev)
    d_lever = _ratio_change(lever_cur, lever_prev)
    d_liq = _ratio_change(liq_cur, liq_prev)
    d_gm = _ratio_change(gm_cur, gm_prev)
    d_turn = _ratio_change(turn_cur, turn_prev)
    signals = {
        "roa": flag(roa_cur > 0 if roa_cur is not None else None),
        "cfo": flag(cfo_scaled > 0 if cfo_scaled is not None else None),
        "delta_roa": flag(d_roa > 0 if d_roa is not None else None),
        "accrual": flag(cfo > ni if cfo is not None and ni is not None else None),
        "delta_lever": flag(d_lever < 0 if d_lever is not None else None),
        "delta_liquid": flag(d_liq > 0 if d_liq is not None else None),
        "eq_offer": flag(issuance <= 0 if issuance is not None else None),
        "delta_margin": flag(d_gm > 0 if d_gm is not None else None),
        "delta_turn": flag(d_turn > 0 if d_turn is not None else None),
    }
    missing = [k for k in F_SIGNALS if signals[k] is None]
    available = len(F_SIGNALS) - len(missing)
    avail8 = [k for k in F8_SIGNALS if signals[k] is not None]
    f8 = (sum(signals[k] for k in avail8) * len(F8_SIGNALS) / len(avail8)
          if len(avail8) >= F8_MIN_SIGNALS else None)
    f9 = sum(signals.values()) if not missing else None
    reason = None
    if f8 is None:
        reason = (f"F8: yalnızca {len(avail8)}/8 sinyal hesaplanabildi "
                  f"(en az {F8_MIN_SIGNALS} gerekli)")
    return {"f8": f8, "f9_raw": f9, "signals": signals, "available": available,
            "available8": len(avail8), "missing": missing, "reason": reason}
