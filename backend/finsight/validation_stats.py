"""Skor doğrulama istatistikleri (FR-11; ``docs/dogrulama-plani.md`` §5). Saf Python.

- ``auc``: Mann–Whitney U ile ROC eğrisi altındaki alan; bağlar 0,5 sayılır.
- ``spearman``: bağ düzeltmeli (ortalama sıra) Spearman sıra korelasyonu.
- ``cluster_bootstrap``: şirket (küme) düzeyinde yeniden örnekleme; aynı yeniden örnek üzerinde
  birden çok istatistik hesaplanır (farklar eşleşmiş olur). Sabit tohum, yüzdelik güven
  aralığı (doğrusal ara değer; numpy ``percentile`` varsayılanıyla aynı).
- ``band_rates``: bant başına olay oranı ve tekdüzelik.

Rastgelelik yalnızca ``random.Random(seed)`` ile; aynı girdi ve tohum aynı sonucu verir.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Iterable, Sequence

SEED = 20261202
N_BOOT = 1000
ALPHA = 0.05
MIN_EVENTS = 10  # olay sayısı bundan azsa AUC raporlanmaz (plan §5)
REASON_FEW_EVENTS = "olay sayısı yetersiz"
BAND_ORDER = ("Zayıf", "İzlenmeli", "Dengeli", "Güçlü")


def _finite(x) -> bool:
    return x is not None and not isinstance(x, bool) and isinstance(x, (int, float)) \
        and math.isfinite(x)


def average_ranks(values: Sequence[float]) -> list[float]:
    """Artan sıra (1 = en küçük); eşit değerlere ortalama sıra."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def auc(scores: Sequence[float], labels: Sequence[int | bool], *,
        higher_is_event: bool = True) -> float | None:
    """ROC AUC = P(olaylı skor > olaysız skor) + 0,5·P(eşit) (Mann–Whitney U / (n1·n0)).

    higher_is_event=False: "skor yüksekse olay daha az beklenir" yönü; dönen değer
    P(olaysız skor > olaylı skor) + 0,5·P(eşit) = 1 − AUC(yüksek = olay). Plan §5'teki
    "1 − AUC yönü düzeltilmiş" ayırt etme gücü budur (0,5 = rastgele, 1 = tam ayırım).
    Skoru veya etiketi eksik (None/NaN) olan gözlem atlanır. Olaylı veya olaysız gözlem
    yoksa None.
    """
    pairs = [(float(s), 1 if lab else 0) for s, lab in zip(scores, labels)
             if _finite(s) and lab is not None]
    n1 = sum(lab for _, lab in pairs)
    n0 = len(pairs) - n1
    if n1 == 0 or n0 == 0:
        return None
    ranks = average_ranks([s for s, _ in pairs])
    r1 = sum(r for r, (_, lab) in zip(ranks, pairs) if lab)
    u1 = r1 - n1 * (n1 + 1) / 2
    a = u1 / (n1 * n0)
    return a if higher_is_event else 1.0 - a


def spearman(x: Sequence[float], y: Sequence[float]) -> float | None:
    """Spearman ρ: ortalama sıralar üzerinde Pearson (bağ düzeltmeli). İki değerden biri eksik
    olan çift atlanır; n < 3 veya bir değişken sabitse None."""
    pairs = [(float(a), float(b)) for a, b in zip(x, y) if _finite(a) and _finite(b)]
    n = len(pairs)
    if n < 3:
        return None
    rx = average_ranks([a for a, _ in pairs])
    ry = average_ranks([b for _, b in pairs])
    mx, my = sum(rx) / n, sum(ry) / n
    cov = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    vx = sum((a - mx) ** 2 for a in rx)
    vy = sum((b - my) ** 2 for b in ry)
    if vx == 0 or vy == 0:
        return None
    return cov / math.sqrt(vx * vy)


def percentile(sorted_values: Sequence[float], q: float) -> float:
    """Doğrusal ara değerli yüzdelik (q ∈ [0, 1]); numpy ``percentile`` (linear) ile aynı."""
    if not sorted_values:
        raise ValueError("boş dizi")
    pos = q * (len(sorted_values) - 1)
    lo = math.floor(pos)
    hi = min(lo + 1, len(sorted_values) - 1)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


Stat = Callable[[list[dict]], float | None]


def cluster_bootstrap(records: Sequence[dict], stats: dict[str, Stat], *,
                      cluster_key: str = "cik", n_boot: int = N_BOOT, seed: int = SEED,
                      alpha: float = ALPHA) -> dict[str, dict]:
    """Şirket kümesi bootstrap'ı.

    Her tekrarda kümeler (``cluster_key``) yerine koyarak eşit sayıda çekilir; seçilen kümenin
    TÜM kayıtları alınır. Her istatistik aynı yeniden örnek üzerinde hesaplanır (farklar için
    eşleşmiş tasarım). None dönen tekrar o istatistiğin dağılımına girmez (``n_valid``).

    Dönüş: {ad: {"estimate", "ci_low", "ci_high", "n_boot", "n_valid"}}; tahmin tam örnekte.
    """
    clusters: dict = {}
    for r in records:
        clusters.setdefault(r.get(cluster_key), []).append(r)
    keys = sorted(clusters, key=lambda k: str(k))
    rng = random.Random(seed)
    draws: dict[str, list[float]] = {name: [] for name in stats}
    for _ in range(n_boot if keys else 0):
        sample: list[dict] = []
        for _k in range(len(keys)):
            sample.extend(clusters[keys[rng.randrange(len(keys))]])
        for name, fn in stats.items():
            v = fn(sample)
            if _finite(v):
                draws[name].append(float(v))
    out = {}
    for name, fn in stats.items():
        est = fn(list(records))
        vals = sorted(draws[name])
        out[name] = {
            "estimate": est,
            "ci_low": percentile(vals, alpha / 2) if vals else None,
            "ci_high": percentile(vals, 1 - alpha / 2) if vals else None,
            "n_boot": n_boot,
            "n_valid": len(vals),
        }
    return out


def ci_contains_zero(entry: dict) -> bool | None:
    lo, hi = entry.get("ci_low"), entry.get("ci_high")
    if lo is None or hi is None:
        return None
    return lo <= 0 <= hi


# --------------------------------------------------------------------------- istatistik üreticiler


def auc_stat(score_key: str, outcome_key: str, *, higher_is_event: bool = False,
             require: Iterable[str] = ()) -> Stat:
    """Kayıt listesinden AUC hesaplayan fonksiyon. require: bu anahtarlar da dolu olmalı
    (karşılaştırmalarda ortak örneklem)."""
    req = tuple(require)

    def fn(rows: list[dict]) -> float | None:
        use = [r for r in rows if _finite(r.get(score_key)) and r.get(outcome_key) is not None
               and all(_finite(r.get(k)) for k in req)]
        return auc([r[score_key] for r in use], [r[outcome_key] for r in use],
                   higher_is_event=higher_is_event)
    return fn


def auc_diff_stat(a_key: str, b_key: str, outcome_key: str) -> Stat:
    """AUC(a) − AUC(b), ikisinin de dolu olduğu ortak örneklemde (yüksek skor = olay az)."""
    fa = auc_stat(a_key, outcome_key, require=(b_key,))
    fb = auc_stat(b_key, outcome_key, require=(a_key,))

    def fn(rows: list[dict]) -> float | None:
        a, b = fa(rows), fb(rows)
        return a - b if a is not None and b is not None else None
    return fn


def spearman_stat(x_key: str, y_key: str) -> Stat:
    def fn(rows: list[dict]) -> float | None:
        return spearman([r.get(x_key) for r in rows], [r.get(y_key) for r in rows])
    return fn


def count_events(records: Sequence[dict], outcome_key: str, *,
                 require: Iterable[str] = ()) -> tuple[int, int]:
    """(gözlem, olay) — sonucu dolu ve ``require`` anahtarları sayı olan kayıtlarda."""
    req = tuple(require)
    use = [r for r in records if r.get(outcome_key) is not None
           and all(_finite(r.get(k)) for k in req)]
    return len(use), sum(1 for r in use if r[outcome_key])


def event_companies(records: Sequence[dict], outcome_key: str, *,
                    require: Iterable[str] = (), cluster_key: str = "cik") -> tuple[int, int]:
    """(şirket, olaylı şirket) — ``count_events`` ile aynı süzgeçte, şirket düzeyinde."""
    req = tuple(require)
    use = [r for r in records if r.get(outcome_key) is not None
           and all(_finite(r.get(k)) for k in req)]
    return (len({r.get(cluster_key) for r in use}),
            len({r.get(cluster_key) for r in use if r[outcome_key]}))


def band_rates(records: Sequence[dict], *, band_key: str = "band",
               outcome_key: str = "o1", order: Sequence[str] = BAND_ORDER) -> dict:
    """Bant başına (n, olay, oran) ve tekdüzelik.

    ``monotonic_decreasing``: olay oranı Zayıf → Güçlü sırasında hiç artmıyor mu (gözlemi olan
    bantlar arasında; en az iki bant gerekir, yoksa None). ``strictly``: her adımda azalıyor mu.
    """
    rows = []
    for b in order:
        use = [r for r in records if r.get(band_key) == b and r.get(outcome_key) is not None]
        n = len(use)
        ev = sum(1 for r in use if r[outcome_key])
        rows.append({"band": b, "n": n, "events": ev, "rate": ev / n if n else None})
    rates = [r["rate"] for r in rows if r["rate"] is not None]
    if len(rates) < 2:
        mono = strict = None
    else:
        mono = all(b <= a for a, b in zip(rates, rates[1:]))
        strict = all(b < a for a, b in zip(rates, rates[1:]))
    return {"bands": rows, "monotonic_decreasing": mono, "strictly_decreasing": strict}


def band_means(records: Sequence[dict], *, band_key: str = "band", value_key: str = "o2",
               order: Sequence[str] = BAND_ORDER) -> list[dict]:
    """Bant başına sürekli sonucun ortalaması ve medyanı."""
    out = []
    for b in order:
        vals = sorted(float(r[value_key]) for r in records
                      if r.get(band_key) == b and _finite(r.get(value_key)))
        out.append({"band": b, "n": len(vals),
                    "mean": sum(vals) / len(vals) if vals else None,
                    "median": percentile(vals, 0.5) if vals else None})
    return out


def crosstab(records: Sequence[dict], row_key: str, col_key: str,
             rows: Sequence[str], cols: Sequence[str]) -> dict:
    """İki kategorik değişkenin çapraz tablosu (ikisi de dolu kayıtlar)."""
    table = {r: {c: 0 for c in cols} for r in rows}
    n = 0
    for rec in records:
        r, c = rec.get(row_key), rec.get(col_key)
        if r in table and c in table[r]:
            table[r][c] += 1
            n += 1
    return {"rows": list(rows), "cols": list(cols), "counts": table, "n": n}
