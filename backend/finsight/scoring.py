"""100 puanlık açıklanabilir finansal sağlık skoru (FR-11; NFR-06, NFR-12).

Kurallar .claude/skills/financial-analysis/SKILL.md §3 ile birebir aynıdır.

**v3 (sözleşme v1.12 "Model C"; yöntem v3-2026-12-ttm, ağırlık sürümü v2-2026-12).** Toplam
yalnızca 5 finansal bileşenden hesaplanır: kârlılık 25, kaldıraç 20, likidite 15, nakit akışı
kalitesi 15, büyüme 10 (toplam ağırlık 85). Göstergeler, eşikler, kural tabanlı puanlar ve
``MIN_AVAILABLE_WEIGHT = 50`` (mutlak) v2.2 ile aynıdır; bu tanım tarihsel olarak test edilen
skordur (docs/olcumler/README.md §8, metin bileşenleri hariç). Metin tonu ve risk değişimi
skora GİRMEZ: puansız, betimleyici ``text_view`` alanında ayrıca gösterilir
(``finsight.text_view``). Aşama 1 tasarımındaki 7 bileşenli dağılımdan bilinçli sapmadır
(docs/geri-bildirim-arastirma-raporu.md §1–§2). Aynı girdiyle v3 toplamı, v2.2'nin metin
sinyalleri olmadan ürettiği toplama eşittir (tests/test_scoring_v3.py).

Veri dayanağı v2.2 ile aynıdır: skor en son başvuruya dayanan dinamik seri üzerinde — son
10-K'dan sonra 10-Q varsa TTM, yoksa yıllık (docs/asama4-sozlesme.md §3). TTM'si olmayan
kalemde yalnızca son mali yılın (E_A) yıllık değerine düşülür (v2.1); TTM (E_Q) ve yıllık (E_A)
girdiler aynı oranda bölünmez (v2.2). Eski yöntemle (v1 / v2.x, 7 bileşen) kaydedilmiş skorlar
olduğu gibi gösterilir.
Skor bir özet göstergedir; derecelendirme veya yatırım tavsiyesi değildir. Ağırlıklar ve
eşikler optimize edilmiş bir model değil, başlangıç önerisidir.

- Her bileşen 0–100; bileşen puanı, kullanılabilen göstergelerin ortalamasıdır.
- Toplam = Σ(ağırlık × puan) / Σ(kullanılabilen ağırlık); kullanılabilen ağırlık < 50 → None.
- Tüm göstergeler son dönem (ratios["periods"][-1]; TTM varsa E_Q) içindir.
"""

from datetime import date

from .formatting import MISSING, fmt_decimal, fmt_percent, fmt_times, fmt_usd_short
from .ratios import (
    RATIO_DEFS,
    REASON_EQUITY,
    REASON_NET_INCOME,
    is_prior_fiscal_year,
    match_period,
)
from .xbrl import BASIS_ANNUAL, BASIS_TTM, _near, build_dynamic, yoy_ratio

# v2-2026-12 (sözleşme v1.12): bileşen kümesi değişti (metin bileşenleri çıktı); ağırlık
# değerleri değişmedi. Önceki: v1-2026-11 (7 bileşen, toplam ağırlık 100).
WEIGHTS_VERSION = "v2-2026-12"
# Yöntem sürümü geçmişi (eski kayıtlar bu sürümlerle saklanır ve olduğu gibi gösterilir):
# v2.1-2026-12-ttm (sözleşme v1.9.1): TTM'si olmayan kalemde yıllık geri düşüş yalnızca son
# mali yılın (E_A) değeriyle; daha eski yılın değeri son dönem sayılmaz (NFR-06).
# v2.2-2026-12-ttm (sözleşme v1.10): pay ve paydası farklı dönemden (E_Q / E_A) gelen oran
# hesaplanmaz; net kâr ≤ 0 kuralında nakit akışının işareti aynı dönemden olmalıdır.
# v3-2026-12-ttm (sözleşme v1.12, Model C): yalnızca 5 finansal bileşen; metin tonu ve risk
# değişimi skordan çıktı (text_view'de puansız). Veri dayanağı ve puan kuralları v2.2 ile aynı.
METHOD_VERSION = "v3-2026-12-ttm"
# Yalnızca finansal bileşenli (v3) yöntem sürümlerinin öneki. v1 / v2.x kayıtları metin
# bileşenlerini içerir (7 bileşen) ve olduğu gibi döner.
FINANCIAL_ONLY_METHOD_PREFIX = "v3"
NOTE_GROWTH_ANNUAL_FALLBACK = "TTM büyümesi hesaplanamadı; yıllık YoY kullanıldı"
MIN_AVAILABLE_WEIGHT = 50
# Toplam açıklamasındaki sabit cümle (v3): metin göstergeleri skora girmez.
NOTE_TEXT_EXCLUDED = ("Metin göstergeleri (MD&A ve risk bölümü tonu, risk değişimi) skora "
                      "girmez; ayrı ve puansız metinsel risk görünümünde betimlenir.")

_RATIO_LABELS = {d["key"]: d["label"] for d in RATIO_DEFS}

# Gösterge: (key, label, gösterim türü, a, b) — puan = lin(değer, a, b).
# v3: yalnızca finansal bileşenler (toplam ağırlık 85). Ağırlıklar 100'e yeniden ölçeklenmez:
# toplam zaten Σ(ağırlık × puan) / Σ(kullanılan ağırlık) olduğundan pay olarak aynıdır, yuvarlama
# ise doğrulanan hesaptan sapma üretirdi (sözleşme v1.12).
COMPONENTS: list[dict] = [
    {"key": "profitability", "label": "Kârlılık", "weight": 25, "indicators": [
        ("net_margin", _RATIO_LABELS["net_margin"], "percent", 0.0, 0.20),
        ("operating_margin", _RATIO_LABELS["operating_margin"], "percent", 0.0, 0.25),
        ("roa", _RATIO_LABELS["roa"], "percent", 0.0, 0.15),
        ("roe", _RATIO_LABELS["roe"], "percent", 0.0, 0.25),
    ]},
    {"key": "leverage", "label": "Kaldıraç ve borç", "weight": 20, "indicators": [
        ("debt_to_equity", _RATIO_LABELS["debt_to_equity"], "times", 3.0, 0.5),
        ("liabilities_to_assets", _RATIO_LABELS["liabilities_to_assets"], "percent", 0.9, 0.3),
    ]},
    {"key": "liquidity", "label": "Likidite", "weight": 15, "indicators": [
        ("current_ratio", _RATIO_LABELS["current_ratio"], "times", 0.5, 2.0),
    ]},
    {"key": "cash_quality", "label": "Nakit akışı kalitesi", "weight": 15, "indicators": [
        ("ocf_to_net_income", _RATIO_LABELS["ocf_to_net_income"], "times", 0.0, 1.2),
        ("fcf_margin", _RATIO_LABELS["fcf_margin"], "percent", -0.05, 0.15),
    ]},
    {"key": "growth", "label": "Büyüme", "weight": 10, "indicators": [
        ("revenue_yoy", "Gelir büyümesi (YoY)", "percent", -0.10, 0.15),
        ("net_income_yoy", "Net kâr büyümesi (YoY)", "percent", -0.20, 0.20),
    ]},
]


def is_financial_only(method_version: str | None) -> bool:
    """Skor kaydı v3 (yalnızca finansal bileşen) yöntemiyle mi hesaplandı (sözleşme v1.12)."""
    return str(method_version or "").startswith(FINANCIAL_ONLY_METHOD_PREFIX)


def lin(x: float | None, a: float, b: float) -> float | None:
    """Doğrusal eşleme: x ≤ a → 0, x ≥ b → 100, arası doğrusal; a > b ise ters yön."""
    if x is None:
        return None
    t = (x - a) / (b - a)
    return 100.0 * min(1.0, max(0.0, t))


# Bant sınırları (band() ile aynı; skor güvenilirliği "en yakın sınır" için okur, v1.9).
BAND_EDGES = (45, 60, 75)


def band(total: float | None) -> str | None:
    """Gösterim bandı (derecelendirme değildir)."""
    if total is None:
        return None
    if total >= 75:
        return "Güçlü"
    if total >= 60:
        return "Dengeli"
    if total >= 45:
        return "İzlenmeli"
    return "Zayıf"


# ---- gösterim yardımcıları ----

def _fmt(kind: str, x, threshold: bool = False) -> str:
    if x is None:
        return MISSING
    if kind == "percent":
        return fmt_percent(x, 0 if threshold else 1)
    if kind == "times":
        return fmt_times(x, 1 if threshold else 2)
    if kind == "decimal":
        return fmt_decimal(x, 2)
    return f"{x:g}" if threshold else f"{x} paragraf"


def _pts(p: float) -> str:
    s = fmt_decimal(p, 1)
    return s[:-2] if s.endswith(",0") else s


def _threshold(kind: str, a, b) -> str:
    return f"{_fmt(kind, a, True)}–{_fmt(kind, b, True)}"


def _indicator(spec: tuple, value, points: float | None, reason: str | None = None,
               display: str | None = None) -> dict:
    key, label, kind, a, b = spec
    return {"key": key, "label": label, "value": value,
            "display": display if display is not None else _fmt(kind, value),
            "points": points, "reason": reason, "threshold": _threshold(kind, a, b),
            "note": None}


def _from_value(spec: tuple, value, reason: str | None = None) -> dict:
    _, _, _, a, b = spec
    if value is None:
        return _indicator(spec, None, None, reason or "veri yok")
    return _indicator(spec, value, lin(value, a, b))


def _describe(ind: dict) -> str:
    if ind["points"] is None:
        return f"{ind['label']} hesaplanamadı ({ind['reason']})"
    if ind["value"] is None:  # kural tabanlı puan (ör. net kâr ≤ 0)
        return f"{ind['label']}: {ind['reason']} → {_pts(ind['points'])} puan"
    return (f"{ind['label']} {ind['display']} (eşik {ind['threshold']} → "
            f"{_pts(ind['points'])} puan)")


# ---- veri erişimi ----

def _fact_at(facts: dict, metric: str, end: date | None) -> dict | None:
    """`end` dönemine ait kayıt (oranlarla aynı kural: ±7 gün toleransla en yakın)."""
    if end is None:
        return None
    return match_period({i["period_end"]: i for i in facts.get(metric) or []}, end)


def _fact_prior(facts: dict, metric: str, end: date | None) -> dict | None:
    if end is None:
        return None
    prior = [i for i in facts.get(metric) or [] if is_prior_fiscal_year(i["period_end"], end)]
    return max(prior, key=lambda i: i["period_end"]) if prior else None


class _FactView:
    """Skorun kalem erişimi: as_of dinamik serinin (TTM) dönemiyse build_dynamic'in latest /
    prior noktaları, değilse yıllık seri (oranlarla aynı ±7 gün kuralı)."""

    def __init__(self, facts: dict, dynamic: dict | None, as_of: date | None) -> None:
        self.facts = facts
        self.dynamic: dict = dynamic or {}
        self.as_of = as_of
        self.use_dynamic = (dynamic is not None and dynamic.get("basis") == BASIS_TTM
                            and as_of is not None and dynamic.get("as_of_period") == as_of)

    def at(self, metric: str) -> dict | None:
        if self.use_dynamic:
            return (self.dynamic.get("latest") or {}).get(metric)
        return _fact_at(self.facts, metric, self.as_of)

    def growth_pair(self, metric: str) -> tuple[dict | None, dict | None, str | None]:
        """(güncel, önceki, not). TTM varsa TTM ↔ önceki TTM; önceki TTM yoksa yıllık YoY'a
        düşülür ve not döner (sözleşme §2 "Önceki TTM")."""
        if not self.use_dynamic:
            cur = _fact_at(self.facts, metric, self.as_of)
            prev = _fact_prior(self.facts, metric, cur["period_end"]) if cur else None
            return cur, prev, None
        cur = (self.dynamic.get("latest") or {}).get(metric)
        prev = (self.dynamic.get("prior") or {}).get(metric)
        if cur is not None and cur.get("basis") == BASIS_TTM and prev is not None \
                and prev.get("basis") == BASIS_TTM:
            return cur, prev, None
        series = sorted(self.facts.get(metric) or [], key=lambda i: i["period_end"])
        a_cur = series[-1] if series else None
        # v2.1 (NFR-06): yıllık YoY'a yalnızca son mali yılın (E_A) değeri varsa düşülür.
        e_a = self.dynamic.get("annual_period")
        if a_cur is not None and e_a is not None and not _near(a_cur["period_end"], e_a):
            a_cur = None
        if a_cur is None:  # yıllık değer de yok: "yıllık YoY kullanıldı" denmez
            return None, None, None
        a_prev = _fact_prior(self.facts, metric, a_cur["period_end"])
        return a_cur, a_prev, NOTE_GROWTH_ANNUAL_FALLBACK


def _latest_ratios(ratios: dict, as_of: date | None) -> dict[str, dict]:
    out = {}
    for r in (ratios or {}).get("ratios", []):
        for v in r.get("values", []):
            if v["period_end"] == as_of:
                out[r["key"]] = v
    return out


def _ratio_indicator(spec: tuple, latest: dict[str, dict]) -> dict:
    entry = latest.get(spec[0])
    if entry is None:
        return _from_value(spec, None, "veri yok")
    return _from_value(spec, entry["value"], entry["reason"])


# ---- bileşenler ----

def _growth_indicator(spec: tuple, view: _FactView, metric: str) -> dict:
    cur, prev, note = view.growth_pair(metric)
    ind = _growth_value(spec, metric, cur, prev)
    ind["note"] = note
    return ind


def _growth_value(spec: tuple, metric: str, cur: dict | None, prev: dict | None) -> dict:
    if cur is None:
        return _from_value(spec, None, f"eksik veri: {metric}")
    if prev is None:
        return _from_value(spec, None, f"eksik veri: önceki mali yıl {metric}")
    if metric == "net_income" and prev["value"] <= 0:
        return _from_value(spec, None,
                           "önceki yıl net kârı sıfır veya negatif; büyüme anlamlı değil")
    change = yoy_ratio([prev, cur])[1]
    return _from_value(spec, change, None if change is not None else "payda sıfır")


def _build_component(comp: dict, latest: dict, view: _FactView) -> tuple[dict, float | None]:
    key, specs = comp["key"], comp["indicators"]
    override: float | None = None
    note: str | None = None

    if key in ("profitability", "liquidity"):
        indicators = [_ratio_indicator(s, latest) for s in specs]
    elif key == "leverage":
        indicators = [_ratio_indicator(s, latest) for s in specs]
        equity = view.at("stockholders_equity")
        de = latest.get("debt_to_equity") or {}
        if (equity is not None and equity["value"] <= 0) or de.get("reason") == REASON_EQUITY:
            override = 0.0
            shown = fmt_usd_short(equity["value"]) if equity is not None else MISSING
            note = f"özkaynak negatif veya sıfır ({shown}), kural gereği puan 0"
    elif key == "cash_quality":
        ocf_spec, fcf_spec = specs
        ni = view.at("net_income")
        ocf = view.at("operating_cash_flow")
        if ni is not None and ni["value"] <= 0 and ocf is not None \
                and _near(ni["period_end"], ocf["period_end"]):
            positive = ocf["value"] > 0
            reason = (REASON_NET_INCOME + "; faaliyetlerden nakit akışı "
                      + ("pozitif" if positive else "pozitif değil"))
            first = _indicator(ocf_spec, None, 50.0 if positive else 0.0, reason, MISSING)
        else:
            first = _ratio_indicator(ocf_spec, latest)
        indicators = [first, _ratio_indicator(fcf_spec, latest)]
    elif key == "growth":
        rev_spec, ni_spec = specs
        indicators = [_growth_indicator(rev_spec, view, "revenue"),
                      _growth_indicator(ni_spec, view, "net_income")]
        notes = sorted({i["note"] for i in indicators if i["note"]})
        note = "; ".join(notes) or None
    else:
        # v3: metin bileşenleri (text_tone, risk_change) skor yolunda yoktur (sözleşme v1.12).
        raise ValueError(f"bilinmeyen skor bileşeni: {key}")

    points = [i["points"] for i in indicators if i["points"] is not None]
    if override is not None:
        score = override
    elif points:
        score = sum(points) / len(points)
    else:
        score = None

    parts = [_describe(i) for i in indicators]
    if note:
        parts.append(note)
    if score is None:
        explanation = "Hesaplanamadı: " + "; ".join(parts) + "; bileşen skora katılmadı."
    else:
        explanation = "; ".join(parts) + f" → bileşen puanı {_pts(score)}."
        explanation = explanation[0].upper() + explanation[1:]

    for ind in indicators:
        if ind["points"] is not None:
            ind["points"] = round(ind["points"], 1)
    out = {"key": key, "label": comp["label"], "weight": comp["weight"],
           "score": round(score, 1) if score is not None else None,
           "available": score is not None, "indicators": indicators,
           "explanation": explanation,
           # v1.9: bileşen puanı kural gereği sabitlendi mi (negatif özkaynakta kaldıraç = 0);
           # yalnızca bilgi alanı, puanı değiştirmez.
           "override": override is not None}
    return out, score


def _as_of_filing(view: _FactView) -> dict | None:
    """Skorun dayandığı başvuru: dinamik serinin kaynağı; yoksa as_of dönemindeki temel
    kalemlerin (gelir, net kâr, toplam varlık) en son başvurusu."""
    if view.use_dynamic:
        return view.dynamic.get("as_of_filing")
    items = [i for m in ("revenue", "net_income", "total_assets")
             if (i := _fact_at(view.facts, m, view.as_of)) is not None and i.get("accession_no")]
    if not items:
        return None
    best = max(items, key=lambda i: (i.get("filed") or date.min, i["accession_no"]))
    return {"form": best.get("form"), "accession_no": best["accession_no"],
            "filing_date": best.get("filed")}


# ---- kapsam ve uygulanabilirlik (sözleşme v1.6) ----

# SEC SIC bölümü "Finance, Insurance, and Real Estate": 6000–6799.
FINANCIAL_SIC_RANGE = (6000, 6799)
NOTE_FINANCIAL = ("Bu şirket finans, sigorta veya gayrimenkul sektöründe (SIC 6000–6799). "
                  "Skor genel sanayi şirketleri için tasarlandı: bu kuruluşlarda dönen varlık / "
                  "kısa vadeli yükümlülük ayrımı ve kaldıraç ölçütleri aynı anlamı taşımaz. Skor "
                  "bilgi amaçlı hesaplandı; yorumlanırken dikkat edilmeli.")


def applicability(sic: str | int | None) -> dict:
    """Skor yönteminin şirkete uygunluğu: finans sektöründe (SIC 6000–6799) "limited"."""
    try:
        code = int(str(sic).strip()) if sic not in (None, "") else None
    except ValueError:
        code = None
    if code is not None and FINANCIAL_SIC_RANGE[0] <= code <= FINANCIAL_SIC_RANGE[1]:
        return {"status": "limited", "note": NOTE_FINANCIAL}
    return {"status": "standard", "note": None}


def coverage_fields(score: dict | None) -> dict:
    """``coverage`` / ``used_weight`` / ``total_weight``: skorda varsa aynen, yoksa (v1.6 öncesi
    kayıtlı skor) bileşenlerin ``weight`` ve ``available`` alanlarından türetilir."""
    score = score or {}
    used, total = score.get("used_weight"), score.get("total_weight")
    if used is None or total is None:
        components = score.get("components") or []
        if not components:
            return {"coverage": None, "used_weight": None, "total_weight": None}
        total = sum(c.get("weight") or 0 for c in components)
        used = sum(c.get("weight") or 0 for c in components if c.get("available"))
    return {"coverage": (used / total) if total else None, "used_weight": used,
            "total_weight": total}


def compute_score(ratios: dict, facts: dict[str, list[dict]],
                  text_signals: dict | None = None, dynamic: dict | None = None,
                  components_spec: list[dict] | None = None) -> dict:
    """Skoru hesaplar; çıktı API /score şeklidir (disclaimer hariç).

    ratios: ratios.compute_ratios çıktısı (dinamik seri için ``dynamic`` ile çağrılmış).
    facts: xbrl.extract_all çıktısı (yıllık seri). dynamic: xbrl.build_dynamic çıktısı;
    verilmezse yıllık seriden kurulur (basis "annual").
    text_signals: v3'te KULLANILMAZ (metin göstergeleri skora girmez, sözleşme v1.12); eski
    çağıranlarla uyum için kabul edilir. Metin sinyalleri ``finsight.text_view`` ile ayrı,
    puansız görünümde sunulur.
    Toplam 1 ondalığa yuvarlanır; bant yuvarlanmış toplamdan belirlenir.

    v1.4 alanları: ``basis`` ("ttm" | "annual"), ``as_of_filing`` ({form, accession_no,
    filing_date}), ``data_through`` (= as_of_period), ``method_version``, ``basis_notes``
    (TTM'si hesaplanamayıp yıllık değere düşen kalemler).
    v1.6 alanları: ``coverage`` (kullanılan / toplam ağırlık), ``used_weight``, ``total_weight``.

    components_spec: bileşen tanımları (varsayılan ``COMPONENTS``). Yalnızca duyarlılık analizi
    (``finsight.bench_score``) ağırlık / eşik değiştirmek için verir; uygulama vermez.
    """
    del text_signals  # v3: skor metin bilgisi içermez
    spec = COMPONENTS if components_spec is None else components_spec
    periods = (ratios or {}).get("periods") or []
    as_of = periods[-1] if periods else None
    latest = _latest_ratios(ratios, as_of)
    facts = facts or {}
    if dynamic is None:
        dynamic = build_dynamic(facts)
    view = _FactView(facts, dynamic, as_of)
    basis = BASIS_TTM if view.use_dynamic else BASIS_ANNUAL
    basis_notes = ([f"{m}: {r}" for m, r in sorted((dynamic.get("reasons") or {}).items())]
                   if view.use_dynamic else [])

    components, weighted, used_weight = [], 0.0, 0
    for comp in spec:
        out, raw = _build_component(comp, latest, view)
        components.append(out)
        if raw is not None:
            weighted += comp["weight"] * raw
            used_weight += comp["weight"]

    missing = [c["key"] for c in components if not c["available"]]
    total = round(weighted / used_weight, 1) if used_weight >= MIN_AVAILABLE_WEIGHT else None
    total_weight = sum(c["weight"] for c in spec)
    missing_labels = ", ".join(c["label"] for c in components if not c["available"])

    if total is None:
        explanation = (
            f"Kullanılabilen bileşenlerin ağırlık toplamı {used_weight}/{total_weight}; "
            f"{MIN_AVAILABLE_WEIGHT}'nin altında olduğu için toplam skor üretilmedi."
        )
    else:
        explanation = (
            f"Toplam skor, kullanılabilen {len(components) - len(missing)} finansal bileşenin "
            f"ağırlıklı ortalamasıdır (kullanılan ağırlık {used_weight}/{total_weight}"
            + (f"; eksik bileşenler: {missing_labels}; kalan ağırlıklar yeniden oranlandı"
               if missing else "")
            + ")."
        )
    filing = _as_of_filing(view) if as_of is not None else None
    if as_of is not None:
        source = (f" ({filing['form']}, {_iso_text(filing.get('filing_date'))})"
                  if filing else "")
        explanation += (f" Veri dayanağı: {_iso_text(as_of)} tarihinde biten son on iki ay "
                        f"(TTM){source}." if basis == BASIS_TTM else
                        f" Veri dayanağı: {_iso_text(as_of)} tarihinde biten mali yıl"
                        f"{source}.")
    explanation += " " + NOTE_TEXT_EXCLUDED
    explanation += (f" Ağırlıklar ve eşikler (sürüm {WEIGHTS_VERSION}) optimize edilmiş bir model "
                    "değil, başlangıç önerisidir; bant gösterim içindir, derecelendirme "
                    "veya yatırım tavsiyesi değildir.")

    return {
        "total": total,
        "band": band(total),
        "as_of_period": as_of,
        "weights_version": WEIGHTS_VERSION,
        "components": components,
        "missing_components": missing,
        "explanation": explanation,
        "basis": basis,
        "as_of_filing": filing,
        "data_through": as_of,
        "method_version": METHOD_VERSION,
        "basis_notes": basis_notes,
        "coverage": used_weight / total_weight if total_weight else None,
        "used_weight": used_weight,
        "total_weight": total_weight,
    }


def _iso_text(value) -> str:
    return value.isoformat() if isinstance(value, date) else str(value or "")
