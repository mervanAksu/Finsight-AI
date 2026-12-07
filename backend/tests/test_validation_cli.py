"""Paket B (bench_validity) ve Paket C (backtest) analizleri ve CLI'leri (FR-11; plan §3–§5).

Ağa çıkılmaz: CLI'ler ``--records-in`` ile sentetik firma-yıllarından çalışır.
"""

import json
import random

import pytest

from finsight import DISCLAIMER, backtest, bench_validity
from finsight.scoring import WEIGHTS_VERSION
from finsight.validation_stats import REASON_FEW_EVENTS


def _records(n_firms=40, years=3, seed=3, o3_events=4):
    rng = random.Random(seed)
    out = []
    for f in range(n_firms):
        q = rng.random()
        for y in range(years):
            score = q * 100 + rng.gauss(0, 8)
            band = ("Güçlü" if score >= 75 else "Dengeli" if score >= 60
                    else "İzlenmeli" if score >= 45 else "Zayıf")
            o1 = int(rng.random() < 0.8 - 0.75 * q)
            ni = rng.gauss(q - 0.3, 0.2)
            out.append({
                "cik": f"{f:010d}", "fiscal_year": 2016 + y, "score": score, "band": band,
                "roa": q * 0.2 - 0.05 + rng.gauss(0, 0.03),
                "net_margin": q * 0.3 - 0.05 + rng.gauss(0, 0.05),
                "z2": q * 5 - 1 + rng.gauss(0, 0.5),
                "z2_zone": "sıkıntı" if q < 0.4 else ("gri" if q < 0.7 else "güvenli"),
                "f_score": min(9, max(0, round(q * 9 + rng.gauss(0, 1)))),
                "net_income": ni, "o1": o1, "o1b": o1 if ni > 0 else None,
                "o2": rng.gauss(0, 0.02), "o3": int(f < o3_events and y == 0),
                "o1_censor": None, "o2_censor": None, "o3_censor": None,
                "z2_missing": [] if f % 5 else ["retained_earnings"],
                "f_missing": [], "f_available": 9,
            })
    out[0]["o1"] = None
    out[0]["o1_censor"] = "FY+1 10-K yok (şirket raporlamayı bırakmış olabilir)"
    return out


def test_analyze_backtest_auc_diffs_and_insufficient_events():
    res = backtest.analyze_backtest(_records(), n_boot=100, seed=1)
    o1 = next(o for o in res["outcomes"] if o["key"] == "o1")
    assert o1["events"] >= 10
    fin = next(r for r in o1["auc"] if r["measure"] == "score")
    assert fin["status"] == "ok" and 0.5 < fin["auc"] <= 1
    assert fin["ci_low"] <= fin["auc"] <= fin["ci_high"]
    diff = next(d for d in o1["delta_auc"] if d["b"] == "roa")
    assert diff["status"] == "ok" and diff["interpretation"]
    o3 = next(o for o in res["outcomes"] if o["key"] == "o3")
    assert o3["events"] == 4
    assert all(r["status"] == REASON_FEW_EVENTS and r["auc"] is None for r in o3["auc"])
    assert all(d["status"] == REASON_FEW_EVENTS for d in o3["delta_auc"])
    assert res["censoring"]["o1"]["censored"] == 1
    assert res["o1_band_rates"]["bands"][0]["band"] == "Zayıf"
    assert len(res["o2_spearman"]) == 3


def test_diff_interpretation_text():
    assert "daha iyi ayırt etmiyor" in backtest._diff_text("ROA", {"ci_low": -0.1,
                                                                   "ci_high": 0.1})
    assert "daha iyi ayırt ediyor" in backtest._diff_text("ROA", {"ci_low": 0.01,
                                                                  "ci_high": 0.1})
    assert "daha kötü" in backtest._diff_text("Z″", {"ci_low": -0.2, "ci_high": -0.01})


def test_o3_needs_ten_event_companies_not_just_firm_years():
    """Plan "Sapmalar": O3 için en az 10 olaylı ŞİRKET (12 olaylı firma-yılı, 4 şirket yetmez)."""
    recs = _records()
    for r in recs:
        r["o3"] = int(int(r["cik"]) < 4)
    o3 = next(o for o in backtest.analyze_backtest(recs, n_boot=20, seed=1)["outcomes"]
              if o["key"] == "o3")
    assert o3["events"] == 12 and o3["event_companies"] == 4
    assert all(r["status"] == REASON_FEW_EVENTS for r in o3["auc"] + o3["delta_auc"])


def test_analyze_backtest_empty():
    res = backtest.analyze_backtest([], n_boot=10)
    assert res["firm_years"] == 0
    assert all(o["events"] == 0 for o in res["outcomes"])


def test_analyze_validity_spearman_and_crosstab():
    recs = _records()
    res = bench_validity.analyze_validity(recs, n_boot=100, seed=1)
    assert len(res["spearman"]) == 15  # 6 ölçüt (F8 birincil + F9 duyarlılık)
    assert all(c["n_boot_valid"] is not None for c in res["spearman"])
    pair = next(c for c in res["spearman"] if c["x"] == "score" and c["y"] == "z2")
    assert pair["rho"] > 0.5 and pair["ci_low"] <= pair["rho"] <= pair["ci_high"]
    ct = res["band_by_z2_zone"]
    assert ct["n"] == len(recs) and ct["cols"] == ["sıkıntı", "gri", "güvenli"]
    assert res["z2_missing_components"]["retained_earnings"] > 0
    assert res["companies"] == 40


def _dataset(tmp_path):
    data = {"data_date": "2026-12-01", "universe": {"year": 2016, "form": "10-K"},
            "main": {"records": _records(), "companies": [], "errors": []},
            "bankrupt": {"records": _records(n_firms=12, seed=9, o3_events=12),
                         "companies": [{"cik": "0000000907", "name": "Example Omega",
                                        "bankruptcy_events": ["2017-09-01"],
                                        "excluded_post_event": 2,
                                        "cross_check": {"status": "tarih farklı",
                                                        "warning": True,
                                                        "researcher_8k_date": "2017-09-05",
                                                        "researcher_8k_accession": None,
                                                        "sec_first_8k_date": "2017-09-01",
                                                        "sec_first_8k_accession": "a"}}],
                         "errors": []}}
    path = tmp_path / "kayit.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


@pytest.mark.parametrize("module", [backtest, bench_validity])
def test_cli_records_in_writes_json(tmp_path, capsys, module):
    path = _dataset(tmp_path)
    out = tmp_path / "sonuc.json"
    rc = module.main(["--records-in", str(path), "--json", str(out), "--n-boot", "50"])
    assert rc == 0
    result = json.loads(out.read_text(encoding="utf-8"))
    assert result["disclaimer"] == DISCLAIMER
    assert result["weights_version"] == WEIGHTS_VERSION
    assert "metin" in result["scope_note"]
    assert result["bankrupt"] is not None and result["main"]["firm_years"] == 120
    assert result["bankrupt_cross_check"][0]["status"] == "tarih farklı"
    text = capsys.readouterr().out
    assert DISCLAIMER in text and "UYARI" in text and "ayrı raporlanır" in text


def test_backtest_bankrupt_sample_reported_separately(tmp_path):
    result = backtest.analyze_dataset(json.loads(_dataset(tmp_path).read_text("utf-8")),
                                      n_boot=50)
    assert result["main"]["firm_years"] == 120
    assert result["bankrupt"]["firm_years"] == 36
    o3 = next(o for o in result["bankrupt"]["outcomes"] if o["key"] == "o3")
    assert o3["events"] == 12 and o3["auc"][0]["status"] == "ok"
    assert result["bankrupt_exclusions"]["excluded_post_event"] == 2


def test_cli_config_error_returns_2(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("SEC_USER_AGENT", raising=False)
    rc = backtest.main(["--limit", "1", "--cache-dir", str(tmp_path / "c")])
    assert rc == 2
    assert "Veri toplanamadı" in capsys.readouterr().err


def test_backtest_reports_event_companies_and_boot_validity():
    res = backtest.analyze_backtest(_records(), n_boot=60, seed=1)
    o1 = next(o for o in res["outcomes"] if o["key"] == "o1")
    assert 0 < o1["event_companies"] <= o1["companies"] == 40
    fin = next(r for r in o1["auc"] if r["measure"] == "score")
    assert fin["n_boot_valid"] == 60 and 0 < fin["event_companies"] <= fin["events"]
    diff = o1["delta_auc"][0]
    assert diff["n_boot_valid"] == 60 and diff["event_companies"] > 0
    assert all(r["n_boot_valid"] is not None for r in res["o2_spearman"])
    measures = [r["measure"] for r in o1["auc"]]
    assert "f_score" in measures and "f9_raw" in measures


@pytest.mark.parametrize("module", [backtest, bench_validity])
def test_cli_prints_data_date(tmp_path, capsys, module):
    path = _dataset(tmp_path)
    out = tmp_path / "s.json"
    assert module.main(["--records-in", str(path), "--json", str(out), "--n-boot", "20"]) == 0
    assert "Veri tarihi (--data-date): 2026-12-01" in capsys.readouterr().out
    assert json.loads(out.read_text(encoding="utf-8"))["data_date"] == "2026-12-01"


@pytest.mark.parametrize("module", [backtest, bench_validity])
def test_cli_incomplete_universe_exit_code(monkeypatch, capsys, module):
    from finsight.validation_data import UniverseIncompleteError

    def boom(args):
        raise UniverseIncompleteError([{"cik": "0000000909", "error": "503"}])

    monkeypatch.setattr(module, "gather", boom)
    assert module.main(["--limit", "1"]) == 3
    err = capsys.readouterr().err
    assert "tamamlanmadı" in err and "0000000909" in err


@pytest.mark.parametrize("sample", ["main", "bankrupt"])
@pytest.mark.parametrize("module", [backtest, bench_validity])
def test_cli_missing_company_reported_and_nonzero_exit(tmp_path, capsys, module, sample):
    """Alınamayan şirket varsa sonuç yazılır ama çıkış kodu 3'tür ve şirket listelenir."""
    path = _dataset(tmp_path)
    data = json.loads(path.read_text(encoding="utf-8"))
    data[sample]["errors"] = [{"cik": "0000000903", "name": "Example Broken", "error": "503"}]
    path.write_text(json.dumps(data), encoding="utf-8")
    out = tmp_path / "s.json"
    assert module.main(["--records-in", str(path), "--json", str(out), "--n-boot", "20"]) == 3
    assert f"[{sample}] 0000000903: 503" in capsys.readouterr().err
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved[f"{sample}_errors"][0]["error"] == "503" and saved["incomplete"] is True
