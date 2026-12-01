"""Doğrulama istatistikleri: AUC, Spearman, küme bootstrap, bant oranları (FR-11, plan §5)."""

import random

import pytest

from finsight import validation_stats as vs


def test_auc_known_values():
    assert vs.auc([1, 2, 3, 4], [0, 1, 0, 1]) == pytest.approx(0.75)
    # bağ 0,5 sayılır: (1 + 0,5 + 1 + 1) / 4
    assert vs.auc([1, 2, 2, 3], [0, 1, 0, 1]) == pytest.approx(0.875)
    assert vs.auc([1, 2, 3, 4], [0, 0, 1, 1]) == 1.0
    assert vs.auc([5, 5, 5, 5], [0, 1, 0, 1]) == 0.5


def test_auc_direction_and_missing():
    # yüksek skor = olay az yönü: 1 − AUC(yüksek = olay)
    assert vs.auc([1, 2, 3, 4], [1, 1, 0, 0], higher_is_event=False) == 1.0
    assert vs.auc([1, 2, 3, 4], [0, 1, 0, 1], higher_is_event=False) == pytest.approx(0.25)
    assert vs.auc([None, 2, float("nan"), 4, 1], [1, 1, 0, 0, None]) == 0.0
    assert vs.auc([1, 2], [0, 0]) is None
    assert vs.auc([], []) is None


def test_spearman_known_values_and_ties():
    assert vs.spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
    assert vs.spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)
    # bağlar: ortalama sıra → sıralar üzerinde Pearson
    # x sıraları [1, 2,5, 2,5, 4], y sıraları [1, 2, 3, 4] → ρ = 4,5 / sqrt(4,5 · 5)
    assert vs.spearman([1, 2, 2, 3], [1, 2, 3, 4]) == pytest.approx(4.5 / (4.5 * 5) ** 0.5)
    assert vs.spearman([1, 1, 1], [1, 2, 3]) is None
    assert vs.spearman([1, 2], [1, 2]) is None
    assert vs.spearman([1, None, 3, 4, 5], [2, 9, 1, 4, 3]) == pytest.approx(
        vs.spearman([1, 3, 4, 5], [2, 1, 4, 3]))


def test_average_ranks():
    assert vs.average_ranks([10, 20, 20, 5]) == [2.0, 3.5, 3.5, 1.0]


def test_matches_scipy_when_available():
    stats = pytest.importorskip("scipy.stats")
    rng = random.Random(7)
    x = [rng.choice([1, 2, 3, 4, 5]) + rng.random() * (i % 3 == 0) for i in range(200)]
    y = [xi * 0.5 + rng.gauss(0, 1) for xi in x]
    y = [round(v, 1) for v in y]  # bağ üret
    assert vs.spearman(x, y) == pytest.approx(stats.spearmanr(x, y).statistic, abs=1e-12)
    labels = [1 if rng.random() < 0.3 else 0 for _ in x]
    pos = [s for s, lab in zip(x, labels) if lab]
    neg = [s for s, lab in zip(x, labels) if not lab]
    u = stats.mannwhitneyu(pos, neg, alternative="two-sided").statistic
    assert vs.auc(x, labels) == pytest.approx(u / (len(pos) * len(neg)), abs=1e-12)


def test_percentile_matches_numpy_when_available():
    np = pytest.importorskip("numpy")
    vals = sorted([3.1, 0.5, 9.9, 4.4, 4.4, 7.0, 1.2])
    for q in (0.0, 0.025, 0.5, 0.975, 1.0):
        assert vs.percentile(vals, q) == pytest.approx(float(np.percentile(vals, q * 100)))
    with pytest.raises(ValueError):
        vs.percentile([], 0.5)


def _records(n_firms=30, years=4, seed=1):
    rng = random.Random(seed)
    out = []
    for f in range(n_firms):
        quality = rng.random()
        for _y in range(years):
            score = quality * 100 + rng.gauss(0, 10)
            out.append({"cik": f"{f:010d}", "score": score, "roa": quality + rng.gauss(0, 0.3),
                        "o1": int(rng.random() < 0.7 - 0.6 * quality)})
    return out


def test_cluster_bootstrap_deterministic_and_paired():
    recs = _records()
    stats = {"auc": vs.auc_stat("score", "o1"), "roa": vs.auc_stat("roa", "o1"),
             "diff": vs.auc_diff_stat("score", "roa", "o1")}
    a = vs.cluster_bootstrap(recs, stats, n_boot=200, seed=5)
    b = vs.cluster_bootstrap(recs, stats, n_boot=200, seed=5)
    c = vs.cluster_bootstrap(recs, stats, n_boot=200, seed=6)
    assert a == b
    assert a["auc"]["ci_low"] != c["auc"]["ci_low"] or a["auc"]["ci_high"] != c["auc"]["ci_high"]
    assert a["auc"]["ci_low"] <= a["auc"]["estimate"] <= a["auc"]["ci_high"]
    assert a["auc"]["estimate"] > 0.5  # yüksek skor = olay az
    assert a["diff"]["estimate"] == pytest.approx(a["auc"]["estimate"] - a["roa"]["estimate"])
    assert a["auc"]["n_boot"] == 200 and a["auc"]["n_valid"] == 200


def test_cluster_bootstrap_resamples_whole_companies():
    recs = [{"cik": "A", "v": 1}] + [{"cik": "B", "v": 1}] * 3
    sizes = []

    def stat(rows):
        sizes.append(len(rows))
        return float(len(rows))

    vs.cluster_bootstrap(recs, {"n": stat}, n_boot=100, seed=1)
    # iki küme çekilir: A+A=2, A+B=4, B+B=6 (tam örnek 4 de bir kez hesaplanır)
    assert set(sizes) <= {2, 4, 6} and {2, 6} & set(sizes)


def test_cluster_bootstrap_none_stat_and_empty():
    out = vs.cluster_bootstrap([], {"x": lambda rows: None}, n_boot=10)
    assert out["x"] == {"estimate": None, "ci_low": None, "ci_high": None, "n_boot": 10,
                        "n_valid": 0}


def test_ci_contains_zero():
    assert vs.ci_contains_zero({"ci_low": -0.1, "ci_high": 0.2}) is True
    assert vs.ci_contains_zero({"ci_low": 0.01, "ci_high": 0.2}) is False
    assert vs.ci_contains_zero({"ci_low": None, "ci_high": 0.2}) is None


def test_count_events_with_require():
    recs = [{"o1": 1, "score": 1}, {"o1": 0, "score": None}, {"o1": None, "score": 3},
            {"o1": 1, "score": 2}]
    assert vs.count_events(recs, "o1") == (3, 2)
    assert vs.count_events(recs, "o1", require=("score",)) == (2, 2)


def test_band_rates_monotonic():
    recs = ([{"band": "Zayıf", "o1": 1}] * 3 + [{"band": "Zayıf", "o1": 0}]
            + [{"band": "İzlenmeli", "o1": 1}, {"band": "İzlenmeli", "o1": 0}]
            + [{"band": "Güçlü", "o1": 0}] * 4 + [{"band": "Güçlü", "o1": None}])
    r = vs.band_rates(recs)
    rates = {b["band"]: b["rate"] for b in r["bands"]}
    assert rates == {"Zayıf": 0.75, "İzlenmeli": 0.5, "Dengeli": None, "Güçlü": 0.0}
    assert r["monotonic_decreasing"] is True and r["strictly_decreasing"] is True
    recs.append({"band": "Güçlü", "o1": 1})
    recs.extend([{"band": "Güçlü", "o1": 1}] * 5)
    assert vs.band_rates(recs)["monotonic_decreasing"] is False
    assert vs.band_rates([])["monotonic_decreasing"] is None


def test_band_means_and_crosstab():
    recs = [{"band": "Zayıf", "o2": -0.1, "z": "sıkıntı"}, {"band": "Zayıf", "o2": 0.1,
                                                            "z": "gri"},
            {"band": "Güçlü", "o2": 0.3, "z": "güvenli"}, {"band": None, "o2": 1, "z": "gri"}]
    means = {m["band"]: m for m in vs.band_means(recs)}
    assert means["Zayıf"]["mean"] == pytest.approx(0.0) and means["Zayıf"]["n"] == 2
    assert means["Dengeli"]["mean"] is None
    ct = vs.crosstab(recs, "band", "z", vs.BAND_ORDER, ("sıkıntı", "gri", "güvenli"))
    assert ct["n"] == 3 and ct["counts"]["Zayıf"]["gri"] == 1
    assert ct["counts"]["Güçlü"]["güvenli"] == 1
