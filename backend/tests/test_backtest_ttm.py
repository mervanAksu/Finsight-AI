"""E3 — TTM dayanaklı skor doğrulaması (FR-11, NFR-06; ön kayıt docs/dogrulama-plani-e3.md).

Sentetik companyfacts ("Example … Corp"); ağa çıkılmaz, ML kütüphanesi gerekmez.
Ön kayıttaki asgari testler: TTM gözlem noktası seçimi, Q1 sansürü, PIT süzgecinin bir yıl
sonraki değeri sızdırmadığı; ek olarak basis düşen noktanın ayrılması, karar kuralının üç
dalı, bootstrap'in deterministik olması ve CLI'nin kayıtlardan yeniden analizi.
"""

from __future__ import annotations

import calendar
import copy
import json
from datetime import date, timedelta

from validation_support import TAGS, FakeValidationClient, make_cf, standard_years

from finsight import backtest_ttm as bt
from finsight.pit import filter_companyfacts

FLOW = ("revenue", "net_income", "operating_income", "ocf", "capex", "gross_profit")
INSTANT = ("total_assets", "current_assets", "current_liabilities", "total_liabilities",
           "equity", "retained_earnings", "ltd_total")


def _month_end(year: int, month: int) -> date:
    return date(year, month, calendar.monthrange(year, month)[1])


def _quarter_end(fy: int, q: int, month: int = 12) -> date:
    """Mali yılı ``month`` ayında biten şirketin ``fy`` yılının q. çeyrek sonu."""
    m = month + 3 * q
    y = fy - 1 + (m - 1) // 12
    return _month_end(y, (m - 1) % 12 + 1)


def _fy_end(fy: int, month: int = 12) -> date:
    return _month_end(fy, month)


def add_10q(cf: dict, years: dict, fy: int, q: int, *, filed: date | None = None,
            form: str = "10-Q", accn: str | None = None, month: int = 12,
            ytd: dict | None = None, prior_ytd: dict | None = None,
            metrics: tuple | None = None, lag_days: int = 40) -> dict:
    """``fy`` yılının q. çeyrek 10-Q'sunu ekler: süreli kalemlerde YTD (mali yıl başı → çeyrek
    sonu) ve önceki yılın aynı YTD'si (karşılaştırma), anlık kalemlerde çeyrek sonu bilançosu.
    Varsayılan YTD = yıllık değer · q/4 (önceki yıl için önceki yılın yıllık değeri)."""
    us_gaap = cf["facts"]["us-gaap"]
    end = _quarter_end(fy, q, month)
    start = _fy_end(fy - 1, month) + timedelta(days=1)
    p_end = _quarter_end(fy - 1, q, month)
    p_start = _fy_end(fy - 2, month) + timedelta(days=1)
    filed = filed or end + timedelta(days=lag_days)
    accn = accn or f"0000000{cf['cik']}-{fy % 100:02d}-Q{q}{form[-1]}"
    ytd, prior_ytd = ytd or {}, prior_ytd or {}

    def put(metric, fact):
        tag, _, unit = TAGS[metric]
        us_gaap.setdefault(tag, {"units": {unit: []}})["units"].setdefault(unit, []).append(
            {**fact, "accn": accn, "form": form, "filed": filed.isoformat(), "fy": fy,
             "fp": f"Q{q}"})

    for metric in metrics or (FLOW + INSTANT):
        if metric in FLOW:
            cur = ytd.get(metric, years.get(fy, {}).get(metric))
            if cur is not None:
                put(metric, {"start": start.isoformat(), "end": end.isoformat(),
                             "val": cur * q / 4 if metric not in ytd else cur})
            prev = prior_ytd.get(metric, years.get(fy - 1, {}).get(metric))
            if prev is not None:
                put(metric, {"start": p_start.isoformat(), "end": p_end.isoformat(),
                             "val": prev * q / 4 if metric not in prior_ytd else prev})
        elif metric in INSTANT:
            val = years.get(fy, {}).get(metric)
            if val is not None:
                put(metric, {"end": end.isoformat(), "val": val})
    return cf


def company(first: int = 2014, last: int = 2020, q_years=range(2015, 2021), *, cik: int = 931,
            month: int = 12, **overrides) -> tuple[dict, dict]:
    years = standard_years(first, last, **overrides)
    cf = make_cf(years, cik=cik, name=f"Example Quarter {cik} Corp", month=month,
                 day=calendar.monthrange(2001, month)[1])
    for fy in q_years:
        for q in (1, 2, 3):
            add_10q(cf, years, fy, q, month=month)
    return cf, years


def records_for(cf, **kw):
    kw.setdefault("data_date", date(2026, 12, 2))
    kw.setdefault("first_fy", 2015)
    kw.setdefault("last_fy", 2020)
    return bt.build_firm_quarters(cf, cik="0000000931", name="Example", **kw)


# --------------------------------------------------------------------------- gözlem noktaları


def test_observation_points_originals_only_after_a_10k():
    """10-Q/A yeni nokta değil; t_Q orijinal 10-Q'nun tarihi; 10-K'dan önceki 10-Q yok."""
    years = standard_years(2015, 2018)
    cf = make_cf(years, cik=932, filed={2017: date(2018, 6, 15)})  # FY2017 10-K gecikmiş
    add_10q(cf, years, 2015, 3)               # FY2015 10-K'sından (2016-02-19) önce: nokta değil
    for q in (1, 2, 3):
        add_10q(cf, years, 2016, q)
    # 2016 Q2 için sonradan 10-Q/A (aynı dönem): yeni nokta değil, t_Q değişmez
    add_10q(cf, years, 2016, 2, form="10-Q/A", filed=date(2016, 12, 1))
    # 2017 Q1 yalnızca 10-Q/A ile raporlanmış
    add_10q(cf, years, 2017, 1, form="10-Q/A")
    add_10q(cf, years, 2017, 2)
    # 2018 Q1 10-Q'su (2018-05-10), FY2017 10-K'sından (2018-06-15) önce
    add_10q(cf, years, 2018, 1)
    points, excluded = bt.ttm_observation_points(cf)
    got = [(p["fiscal_year"], p["fiscal_quarter"], p["t_q"]) for p in points]
    assert got == [(2016, 1, date(2016, 5, 10)), (2016, 2, date(2016, 8, 9)),
                   (2016, 3, date(2016, 11, 9)), (2017, 2, date(2017, 8, 9))]
    q2 = points[1]
    assert q2["accession_no"].endswith("Q2Q") and q2["annual_period_end"] == date(2015, 12, 31)
    reasons = {e["period_end"]: e["reason"] for e in excluded}
    assert reasons[date(2015, 9, 30)] == bt.EXCL_NO_10K
    assert reasons[date(2017, 3, 31)] == bt.EXCL_AMEND_ONLY
    assert reasons[date(2018, 3, 31)] == bt.EXCL_10K_LATE


def test_non_december_fiscal_year_quarters_and_names():
    """Mali yılı Haziran'da biten şirket: çeyrekler Eylül/Aralık/Mart; FY adı Compustat."""
    cf, _ = company(2014, 2018, q_years=[2017], cik=933, month=6)
    points, _ = bt.ttm_observation_points(cf)
    assert [(p["fiscal_year"], p["fiscal_quarter"], p["period_end"]) for p in points] == [
        (2017, 1, date(2016, 9, 30)), (2017, 2, date(2016, 12, 31)),
        (2017, 3, date(2017, 3, 31))]


def test_records_use_production_ttm_path_and_annual_score_side_by_side():
    cf, years = company()
    recs, summary = records_for(cf)
    assert summary["observation_points"] == len(recs) == 18  # FY2015–FY2020 × 3
    assert all(r["ttm_status"] == bt.TTM_OK for r in recs)
    r = next(x for x in recs if x["fiscal_year"] == 2017 and x["fiscal_quarter"] == 2)
    assert r["basis"] == "ttm" and r["ttm_as_of_period"] == "2017-06-30"
    assert r["annual_period_end"] == "2016-12-31" and r["annual_score_period"] == "2016-12-31"
    assert r["score_ttm"] is not None and r["score_ann"] is not None
    # TTM net kâr = A + YTD_cur − YTD_prior (sabit yıllar: = yıllık değer)
    assert r["net_income_ttm"] == years[2016]["net_income"]
    assert r["roa_ttm"] is not None


# --------------------------------------------------------------------------- Q1 ve sansür


def test_q1_label_from_next_year_same_quarter_and_q1b():
    # FY2018 zarar: 2018 çeyreklerinin TTM net kârı negatif olur
    cf, _ = company(y2018={"net_income": -400.0})
    recs, _ = records_for(cf)
    by = {(r["fiscal_year"], r["fiscal_quarter"]): r for r in recs}
    r = by[(2017, 2)]
    assert r["next_period_end"] == "2018-06-30" and r["next_t_q"] == "2018-08-09"
    # 2018 Q2 TTM = 100 + (−400·2/4) − (100·2/4) = −150 < 0
    assert r["next_net_income_ttm"] == -150.0 and r["q1"] == 1 and r["q1b"] == 1
    # t_Q'da TTM zarar olan nokta Q1b'ye girmez
    assert by[(2018, 2)]["net_income_ttm"] < 0 and by[(2018, 2)]["q1b"] is None


def test_q1_censored_without_next_year_quarter_or_after_data_date():
    cf, _ = company(q_years=range(2015, 2019))  # 10-Q'lar FY2018'de biter
    recs, _ = records_for(cf)
    by = {(r["fiscal_year"], r["fiscal_quarter"]): r for r in recs}
    last = by[(2018, 3)]
    assert last["q1"] is None and last["q1_censor"] == bt.CENSOR_Q1_NO_NEXT
    assert by[(2017, 3)]["q1"] == 0
    # Veri tarihi bir yıl sonraki 10-Q'dan önce: sansür
    recs2, _ = records_for(cf, data_date=date(2018, 1, 1))
    r = next(x for x in recs2 if x["fiscal_year"] == 2017 and x["fiscal_quarter"] == 3)
    assert r["q1"] is None and r["q1_censor"] == bt.CENSOR_Q1_AFTER_DATA


def test_q1_censored_when_next_quarter_has_no_ttm_net_income():
    cf, years = company(q_years=range(2015, 2018))
    add_10q(cf, years, 2018, 1, metrics=INSTANT)  # bir yıl sonraki 10-Q'da akış kalemi yok
    recs, _ = records_for(cf)
    r = next(x for x in recs if x["fiscal_year"] == 2017 and x["fiscal_quarter"] == 1)
    assert r["q1"] is None and r["q1_censor"] == bt.CENSOR_Q1_NO_TTM_NI


def test_pit_view_does_not_leak_next_year_or_later_restatements():
    """t_Q noktası, sonraki başvurular hiç olmasa da aynı sonucu verir; Q1 bir yıl sonraki
    10-Q'nun İLK raporlanan TTM'sini kullanır (sonraki yeniden düzenleme sızmaz)."""
    cf, years = company(q_years=range(2015, 2018))
    # 2018 Q1 10-Q, 2017 Q1 YTD karşılaştırmasını büyük zarara yeniden düzenliyor
    add_10q(cf, years, 2018, 1, prior_ytd={"net_income": -5000.0})
    recs, _ = records_for(cf)
    r = next(x for x in recs if x["fiscal_year"] == 2016 and x["fiscal_quarter"] == 1)
    # Q1 kaynağı 2017 Q1 10-Q'su (2017-05-10): TTM = 100 + 25 − 25 = 100 (ilk raporlanan)
    assert r["next_t_q"] == "2017-05-10"
    assert r["next_net_income_ttm"] == 100.0 and r["q1"] == 0
    # t_Q görünümü: yalnızca t_Q'ya kadar verilmiş kayıtlarla aynı sonuç
    t_q = date.fromisoformat(r["t_q"])
    truncated = filter_companyfacts(cf, t_q)
    recs_t, _ = records_for(truncated, data_date=t_q)
    rt = next(x for x in recs_t if x["fiscal_year"] == 2016 and x["fiscal_quarter"] == 1)
    for key in ("score_ttm", "score_ann", "roa_ttm", "net_income_ttm", "band_ttm",
                "ttm_status"):
        assert rt[key] == r[key], key
    # Kesik veride bir yıl sonraki 10-Q yok: Q1 sansürlü (sızıntı yok)
    assert rt["q1"] is None


# --------------------------------------------------------------------------- basis düşüşü (M4)


def test_points_without_flow_ttm_are_flagged_and_excluded_from_primary():
    cf, years = company(q_years=range(2015, 2016))          # FY2016 çeyrekleri yok
    add_10q(cf, years, 2017, 1, metrics=INSTANT)            # yalnızca bilanço
    add_10q(cf, years, 2017, 2, ytd={"revenue": 500.0, "net_income": 50.0},
            prior_ytd={"revenue": None, "net_income": None},
            metrics=("revenue", "net_income", *INSTANT))     # önceki YTD yok
    recs, summary = records_for(cf, last_fy=2017)
    by = {(r["fiscal_year"], r["fiscal_quarter"]): r for r in recs}
    assert by[(2017, 1)]["ttm_status"] == bt.DROP_FLOW
    assert by[(2017, 1)]["score_ttm"] is None and by[(2017, 1)]["score_ann"] is not None
    d2 = by[(2017, 2)]
    assert d2["ttm_status"] == bt.DROP_PARTS or d2["ttm_status"] == bt.DROP_FLOW
    assert d2["flow_reason_categories"]["net_income"] == "önceki yılın aynı YTD dönemi yok"
    assert summary["ttm_dropped"] == 2
    cov = bt.coverage(recs)
    assert cov["dropped"] == 2 and cov["ttm_ok"] == len(recs) - 2
    assert all(r["ttm_status"] == bt.TTM_OK for r in bt.primary_records(recs))


def test_eq_mismatch_when_later_quarter_already_in_view():
    """Q2 10-Q'su Q1'den önce verilmiş: Q1 görünümünde TTM dönem sonu Q2 → nokta TTM sayılmaz."""
    cf, years = company(q_years=range(2015, 2017))
    add_10q(cf, years, 2017, 2, filed=date(2017, 8, 1))
    add_10q(cf, years, 2017, 1, filed=date(2017, 9, 1))
    recs, _ = records_for(cf, last_fy=2017)
    by = {(r["fiscal_year"], r["fiscal_quarter"]): r for r in recs}
    assert by[(2017, 1)]["ttm_status"] == bt.DROP_EQ_MISMATCH
    assert by[(2017, 1)]["ttm_as_of_period"] == "2017-06-30"
    assert by[(2017, 2)]["ttm_status"] == bt.TTM_OK


def test_bankruptcy_points_and_q3_follow_section8_rules():
    cf, _ = company()
    recs, summary = records_for(cf, events=[date(2018, 6, 1), date(2010, 1, 1)],
                                last_filing=date(2026, 11, 1))
    assert max(r["t_q"] for r in recs) < "2018-06-01"
    assert summary["excluded_post_event"] > 0
    r = next(x for x in recs if x["fiscal_year"] == 2017 and x["fiscal_quarter"] == 1)
    assert r["q3"] == 1 and r["q3_event_date"] == "2018-06-01"
    early = next(x for x in recs if x["fiscal_year"] == 2015 and x["fiscal_quarter"] == 1)
    assert early["q3"] == 0 and early["q3_censor"] is None


# --------------------------------------------------------------------------- karar kuralı


def _auc(lo, est=0.7, status="ok"):
    return {"status": status, "auc": est, "ci_low": lo, "ci_high": 0.9}


def _delta(lo, est=0.0, status="ok"):
    return {"status": status, "delta_auc": est, "ci_low": lo, "ci_high": 0.05}


def test_decision_validated():
    d = bt.decide(_auc(0.55), _delta(-0.04))
    assert d["decision"] == bt.DECISION_VALIDATED and d["basis_tested"] == "annual+ttm"
    assert "0,5" in d["rule"] and "−0,05" in d["rule"]


def test_decision_not_validated_on_either_condition_and_bounds_are_strict():
    d = bt.decide(_auc(0.55), _delta(-0.08))
    assert d["decision"] == bt.DECISION_NOT_VALIDATED and d["basis_tested"] == "annual"
    assert "zayıf ayırt etti" in d["basis_note_suggestion"]
    assert bt.decide(_auc(0.5), _delta(0.01))["decision"] == bt.DECISION_NOT_VALIDATED
    assert bt.decide(_auc(0.6), _delta(-0.05))["decision"] == bt.DECISION_NOT_VALIDATED


def test_decision_insufficient():
    few = {"status": "olay sayısı yetersiz", "auc": None, "ci_low": None, "ci_high": None}
    assert bt.decide(few, _delta(0.0))["decision"] == bt.DECISION_INSUFFICIENT
    assert bt.decide(_auc(0.6), None)["decision"] == bt.DECISION_INSUFFICIENT
    assert bt.decide(_auc(None), _delta(0.0))["decision"] == bt.DECISION_INSUFFICIENT


# --------------------------------------------------------------------------- bootstrap / analiz


def synthetic_records(n_companies: int = 30) -> list[dict]:
    """Analiz için yapay firma-çeyrekler: düşük skor → Q1 olayı daha olası (belirlenimci)."""
    recs = []
    for c in range(n_companies):
        for k in range(6):
            s = (c * 7 + k * 3) % 100
            event = int(s < 30 and (c + k) % 2 == 0)
            recs.append({"cik": f"{c:010d}", "ttm_status": bt.TTM_OK, "fiscal_quarter": k % 3 + 1,
                         "score_ttm": float(s), "score_ann": float((s + 11 * k) % 100),
                         "roa_ttm": s / 1000, "band_ttm": "Güçlü" if s > 50 else "Zayıf",
                         "band_ann": "Güçlü" if (s + 11 * k) % 100 > 50 else "Zayıf",
                         "q1": event, "q1b": event if k % 2 else None, "q1_censor": None,
                         "q3": 0, "q3_censor": None, "net_income_ttm": 1.0})
    recs.append({"cik": "9999999999", "ttm_status": bt.DROP_FLOW, "fiscal_quarter": 1,
                 "score_ttm": None, "score_ann": 50.0, "q1": 1,
                 "flow_reason_categories": {"net_income": "veri yok"}})
    return recs


def test_bootstrap_is_deterministic_and_primary_sample_only():
    recs = synthetic_records()
    a = bt.analyze_records(recs, n_boot=50, seed=bt.SEED)
    b = bt.analyze_records(copy.deepcopy(recs), n_boot=50, seed=bt.SEED)
    assert json.dumps(a, sort_keys=True, default=str) == json.dumps(b, sort_keys=True,
                                                                    default=str)
    assert a["primary_firm_quarters"] == len(recs) - 1
    q1 = next(o for o in a["m2_m3_outcomes"] if o["key"] == "q1")
    auc_ttm = next(r for r in q1["auc"] if r["measure"] == "score_ttm")
    assert auc_ttm["status"] == "ok" and auc_ttm["n_boot_valid"] > 0
    assert a["decision"]["auc_score_ttm"] is auc_ttm or a["decision"]["auc_score_ttm"] == auc_ttm
    q3 = next(o for o in a["m2_m3_outcomes"] if o["key"] == "q3")
    assert q3["interpretable"] is False  # olaylı şirket < 10
    assert a["m4_coverage"]["drop_reasons"] == {bt.DROP_LABELS[bt.DROP_FLOW]: 1}
    m1 = a["m1_agreement"]
    assert m1["n"] == len(recs) - 1 and 0 <= m1["band_agreement"] <= 1
    c = bt.analyze_records(recs, n_boot=50, seed=bt.SEED + 1)
    assert c["m1_agreement"]["spearman_ci_low"] != a["m1_agreement"]["spearman_ci_low"] or \
        c["m1_agreement"]["spearman_ci_high"] != a["m1_agreement"]["spearman_ci_high"]


def test_too_few_events_gives_insufficient_decision():
    recs = [r for r in synthetic_records(3)]
    res = bt.analyze_records(recs, n_boot=20)
    assert res["decision"]["decision"] == bt.DECISION_INSUFFICIENT


# --------------------------------------------------------------------------- CLI


def test_cli_fake_client_records_roundtrip(tmp_path):
    cf, _ = company(cik=931)
    subs = {"cik": "0000000931", "name": "Example Quarter 931 Corp", "sic": "3711",
            "filings": {"recent": {"accessionNumber": ["0000000931-26-000001"],
                                   "filingDate": ["2026-11-01"], "form": ["10-Q"],
                                   "items": [""]}, "files": []}}
    client = FakeValidationClient(submissions={"0000000931": subs},
                                  companyfacts={"0000000931": cf})
    universe = tmp_path / "evren.json"
    universe.write_text(json.dumps({"year": 2016, "companies": [
        {"cik": "0000000931", "name": "Example Quarter 931 Corp"}]}), encoding="utf-8")
    out, recs = tmp_path / "e3.json", tmp_path / "kayit.json"
    code = bt.main(["--data-date", "2026-12-02", "--universe-in", str(universe), "--json",
                    str(out), "--records-out", str(recs), "--n-boot", "20"],
                   client_factory=lambda: client)
    assert code == 0
    res = json.loads(out.read_text(encoding="utf-8"))
    assert res["plan"] == bt.PLAN and res["data_date"] == "2026-12-02"
    assert res["decision"]["rule"] == bt.DECISION_RULE
    assert res["decision"]["decision"] == bt.DECISION_INSUFFICIENT  # tek şirket, olay yok
    assert res["companyfacts_from_network"] == 1  # sahte istemci: sayaç arttı
    assert res["incomplete"] is False and res["bootstrap"]["seed"] == bt.SEED
    assert "disclaimer" in res
    # FY2016–FY2020 çeyrekleri (FY2015 aralık dışı)
    assert res["results"]["m4_coverage"]["observation_points"] == 15
    out2 = tmp_path / "e3b.json"
    assert bt.main(["--records-in", str(recs), "--json", str(out2), "--n-boot", "20"]) == 0
    res2 = json.loads(out2.read_text(encoding="utf-8"))
    assert res2["results"] == res["results"]


def test_cli_reports_incomplete_when_company_fails(tmp_path):
    client = FakeValidationClient(submissions={}, companyfacts={})
    universe = tmp_path / "evren.json"
    universe.write_text(json.dumps({"companies": [{"cik": "0000000999"}]}), encoding="utf-8")
    out = tmp_path / "e3.json"
    code = bt.main(["--universe-in", str(universe), "--json", str(out), "--n-boot", "5",
                    "--data-date", "2026-12-02"], client_factory=lambda: client)
    assert code == bt.EXIT_INCOMPLETE
    res = json.loads(out.read_text(encoding="utf-8"))
    assert res["incomplete"] is True and res["decision"]["valid_for_decision"] is False
    assert res["errors"][0]["cik"] == "0000000999"


# --------------------------------------------------------------------------- inceleme düzeltmeleri


def _event_records(event_companies: int, events_per_company: int,
                   clean_companies: int = 20) -> list[dict]:
    recs = []
    for c in range(event_companies + clean_companies):
        for k in range(6):
            ev = int(c < event_companies and k < events_per_company)
            recs.append({"cik": f"{c:010d}", "ttm_status": bt.TTM_OK, "fiscal_quarter": 1,
                         "score_ttm": 10.0 + k if ev else 60.0 + c, "score_ann": 50.0 + k,
                         "roa_ttm": 0.01 * (k + 1), "band_ttm": "Dengeli",
                         "band_ann": "Dengeli", "q1": ev, "q1b": None, "q1_censor": None,
                         "q3": 0, "q3_censor": None})
    return recs


def test_k1_many_event_quarters_but_few_event_companies_is_insufficient():
    """≥ 10 olaylı firma-çeyrek (4 şirket × 3) ama < 10 olaylı şirket → insufficient."""
    res = bt.analyze_records(_event_records(4, 3), n_boot=20)
    q1 = next(o for o in res["m2_m3_outcomes"] if o["key"] == "q1")
    assert q1["events"] == 12 and q1["event_companies"] == 4
    assert q1["interpretable"] is False
    assert all(r["status"] == bt.REASON_FEW_EVENTS for r in q1["auc"])
    assert all(d["status"] == bt.REASON_FEW_EVENTS for d in q1["delta_auc"])
    assert res["decision"]["decision"] == bt.DECISION_INSUFFICIENT
    assert "ŞİRKET" in bt.DECISION_RULE
    # 10 olaylı şirketle aynı satırlar hesaplanır
    res10 = bt.analyze_records(_event_records(10, 2), n_boot=20)
    q1b = next(o for o in res10["m2_m3_outcomes"] if o["key"] == "q1")
    assert q1b["interpretable"] is True and q1b["auc"][0]["status"] == "ok"


def test_o1_selection_bias_report_by_band_and_primary_vs_dropped():
    recs = [
        {"cik": "1", "ttm_status": bt.TTM_OK, "band_ann": "Güçlü", "score_ann": 80.0, "q1": 0},
        {"cik": "1", "ttm_status": bt.TTM_OK, "band_ann": "Güçlü", "score_ann": 70.0,
         "q1": None},
        {"cik": "2", "ttm_status": bt.TTM_OK, "band_ann": "Zayıf", "score_ann": 20.0, "q1": 1},
        {"cik": "3", "ttm_status": bt.DROP_FLOW, "band_ann": "Zayıf", "score_ann": 10.0,
         "q1": 1},
        {"cik": "3", "ttm_status": bt.DROP_EQ_MISMATCH, "band_ann": None, "score_ann": None,
         "q1": None},
    ]
    sb = bt.selection_bias(recs)
    prim = {b["band"]: b for b in sb["q1_censoring_by_ann_band"]["primary"]}
    assert prim["Güçlü"] == {"band": "Güçlü", "n": 2, "censored": 1, "rate": 0.5}
    assert prim["Zayıf"]["rate"] == 0.0 and prim["Dengeli"]["rate"] is None
    allb = {b["band"]: b for b in sb["q1_censoring_by_ann_band"]["all"]}
    assert allb[bt.NO_BAND] == {"band": bt.NO_BAND, "n": 1, "censored": 1, "rate": 1.0}
    pv = sb["primary_vs_dropped"]
    assert pv["primary"]["n"] == 3 and pv["primary"]["q1_event_rate"] == 0.5
    assert pv["primary"]["score_ann_median"] == 70.0
    assert pv["dropped"]["n"] == 2 and pv["dropped"]["q1_known"] == 1
    assert pv["dropped"]["q1_event_rate"] == 1.0 and pv["dropped"]["score_ann_median"] == 10.0
    assert "selection_bias" in bt.analyze_records(recs, n_boot=5)


def test_o2_events_after_data_date_ignored_and_last_filing_capped():
    cf, _ = company()
    data_date = date(2019, 1, 1)
    recs, summary = records_for(cf, data_date=data_date, events=[date(2019, 6, 1)],
                                last_filing=date(2026, 11, 1))
    assert summary["excluded_post_event"] == 0
    r = next(x for x in recs if x["fiscal_year"] == 2017 and x["fiscal_quarter"] == 3)
    assert r["q3"] is None and r["q3_event_date"] is None
    early = next(x for x in recs if x["fiscal_year"] == 2015 and x["fiscal_quarter"] == 1)
    assert early["q3"] == 0
    # Son başvuru veri tarihinden sonra: en çok veri tarihi alınır (olaysız 24 ay dolmuşsa 0)
    recs2, _ = records_for(cf, data_date=data_date, last_filing=date(2030, 1, 1))
    assert next(x for x in recs2 if x["fiscal_year"] == 2016
                and x["fiscal_quarter"] == 3)["q3"] == 0


def test_o2_collect_company_filters_submissions_events(tmp_path):
    cf, _ = company(cik=931)
    subs = {"cik": "0000000931", "name": "Example Quarter 931 Corp", "sic": "3711",
            "filings": {"recent": {"accessionNumber": ["0000000931-27-000001",
                                                       "0000000931-27-000002"],
                                   "filingDate": ["2027-01-15", "2027-02-01"],
                                   "form": ["8-K", "10-Q"], "items": ["1.03", ""]},
                        "files": []}}
    client = FakeValidationClient(submissions={"0000000931": subs},
                                  companyfacts={"0000000931": cf})
    got = bt.collect_company(client, "931", None, data_date=date(2026, 12, 2))
    assert got["bankruptcy_events"] == [] and got["excluded_post_event"] == 0
    assert got["bankruptcy_events_after_data_date"] == ["2027-01-15"]
    assert got["last_filing_date"] == "2026-12-02"


def test_k1_limit_run_is_not_valid_for_decision(tmp_path):
    cf, _ = company(cik=931)
    subs = {"cik": "0000000931", "name": "Example", "sic": "3711",
            "filings": {"recent": {"accessionNumber": [], "filingDate": [], "form": []},
                        "files": []}}
    client = FakeValidationClient(submissions={"0000000931": subs},
                                  companyfacts={"0000000931": cf})
    universe = tmp_path / "evren.json"
    universe.write_text(json.dumps({"companies": [{"cik": "0000000931"},
                                                  {"cik": "0000000932"}]}), encoding="utf-8")
    out, recs = tmp_path / "e3.json", tmp_path / "k.json"
    assert bt.main(["--universe-in", str(universe), "--json", str(out), "--limit", "1",
                    "--records-out", str(recs), "--n-boot", "5", "--data-date", "2026-12-02"],
                   client_factory=lambda: client) == 0
    res = json.loads(out.read_text(encoding="utf-8"))
    assert res["limited_run"] is True and res["decision"]["valid_for_decision"] is False
    # Kayıtlardan yeniden analizde de sınırlı çalıştırma bilgisi korunur
    out2 = tmp_path / "e3b.json"
    assert bt.main(["--records-in", str(recs), "--json", str(out2), "--n-boot", "5"]) == 0
    assert json.loads(out2.read_text(encoding="utf-8"))["decision"]["valid_for_decision"] \
        is False


def test_k2_roa_ttm_withheld_when_net_income_not_ttm():
    cf, years = company(q_years=range(2015, 2016))
    add_10q(cf, years, 2017, 2, ytd={"revenue": 500.0, "net_income": 50.0},
            prior_ytd={"revenue": 500.0, "net_income": None},
            metrics=("revenue", "net_income", *INSTANT))
    recs, _ = records_for(cf, last_fy=2017)
    r = next(x for x in recs if x["fiscal_year"] == 2017 and x["fiscal_quarter"] == 2)
    assert r["ttm_status"] == bt.TTM_OK and r["net_income_ttm"] is None
    assert r["roa_ttm"] is None and r["roa_ttm_withheld"] is True
    assert bt.coverage(recs)["ok_roa_ttm_withheld_ni_not_ttm"] == 1
    other = next(x for x in recs if x["fiscal_year"] == 2015 and x["fiscal_quarter"] == 2)
    assert other["roa_ttm"] is not None and other["roa_ttm_withheld"] is False


def test_k4_drop_code_uses_xbrl_reason_constants():
    from finsight import xbrl

    assert bt._drop_code({"reason": xbrl.REASON_TTM_NO_ANNUAL_DATA}, {}) == bt.DROP_NO_ANNUAL
    assert bt._drop_code({"reason": xbrl.REASON_TTM_NO_QUARTER}, {}) == bt.DROP_NO_QUARTER
    assert bt._drop_code({"reason": xbrl.REASON_TTM_PARTS_MISSING}, {}) == bt.DROP_PARTS
    assert bt._drop_code({"reason": None}, {"note": xbrl.NOTE_NO_FLOW_TTM}) == bt.DROP_FLOW
    # Metinler API'de görünür: değişmedi
    assert xbrl.extract_ttm({"facts": {}})["reason"] == "yıllık veri yok"
    cf, _ = company(q_years=[])
    assert xbrl.extract_ttm(cf)["reason"] == "son 10-K'dan sonra yayımlanmış 10-Q verisi yok"


def test_k5_s_ttm_matches_production_score_company_chain():
    """S_ttm = jobs.compute_and_save_score zinciri: pipeline.collect'in saklanan serisi
    (extract_all(years=0)[-4:]) + extract_ttm → build_dynamic → analyze.score_company."""
    import pytest

    pytest.importorskip("numpy")
    from finsight.analyze import score_company
    from finsight.xbrl import build_dynamic, extract_all, extract_ttm

    cf, _ = company(y2016={"net_income": 40.0, "revenue": 900.0})
    points, _ = bt.ttm_observation_points(cf)
    checked = 0
    for p in points:
        view = filter_companyfacts(cf, p["t_q"])
        mine = bt.ttm_score_at(view, expected_eq=p["period_end"],
                               expected_ea=p["annual_period_end"])
        if mine["status"] != bt.TTM_OK:
            continue
        all_annual = extract_all(view, years=0)
        facts = {m: s[-4:] for m, s in all_annual.items()}  # pipeline.collect(years=3)
        ttm = extract_ttm(view, all_annual)
        dynamic = build_dynamic(facts, ttm["facts"], ttm["reasons"])
        _, prod = score_company(facts, None, dynamic=dynamic)
        assert prod["basis"] == "ttm"
        assert mine["total"] == prod["total"] and mine["band"] == prod["band"]
        assert mine["components"] == prod["components"]
        checked += 1
    assert checked >= 10


def test_k6_later_10k_amendment_does_not_enter_earlier_point():
    """t_Q'dan sonra verilen 10-K/A, o noktanın S_ann'ine ve S_ttm'in yıllık parçasına girmez."""
    years = standard_years(2014, 2020)

    def build(amend: bool) -> dict:
        cf = make_cf(years, cik=934, amendments=[(2016, date(2017, 9, 1),
                                                  {"net_income": -900.0})] if amend else None)
        for fy in range(2015, 2021):
            for q in (1, 2, 3):
                add_10q(cf, years, fy, q)
        return cf

    plain = {(r["fiscal_year"], r["fiscal_quarter"]): r for r in records_for(build(False))[0]}
    amended = {(r["fiscal_year"], r["fiscal_quarter"]): r for r in records_for(build(True))[0]}
    before = (2017, 1)  # t_Q = 2017-05-10 < 10-K/A (2017-09-01)
    for key in ("score_ttm", "score_ann", "net_income_ttm", "roa_ttm", "band_ttm", "band_ann"):
        assert amended[before][key] == plain[before][key], key
    # Duyarlılık: 10-K/A'dan sonraki noktada yıllık parça (A) düzeltilmiş değeri kullanır
    after = (2017, 3)  # t_Q = 2017-11-09
    assert amended[after]["net_income_ttm"] == -900.0 + 75.0 - 75.0
    assert plain[after]["net_income_ttm"] == 100.0
