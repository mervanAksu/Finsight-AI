"""Doğrulama verisi: company.idx, evren süzgeçleri, örnekleme, iflas olayları, firma-yılları ve
sonuç etiketleri (FR-11; docs/dogrulama-plani.md §1–§4; NFR-01…03 sahte istemciyle, ağsız)."""

import json
from argparse import Namespace
from datetime import date

import httpx
import pytest

from finsight import validation_data as vd
from finsight.sec_client import SecError
from finsight import pit
from finsight.pit import observation_points

from conftest import FIXTURES
from validation_support import FakeValidationClient, make_cf, standard_years

VAL = FIXTURES / "validation"


def _subs(cik, sic="3711", name=None, recent=None, files=None):
    return {"cik": f"{cik:010d}", "name": name or f"Example {cik} Corp", "sic": sic,
            "filings": {"recent": recent or {"accessionNumber": [], "filingDate": [],
                                             "form": []}, "files": files or []}}


# --------------------------------------------------------------------------- company.idx


def test_parse_company_idx_misaligned_header_and_spaced_forms():
    rows = vd.parse_company_idx((VAL / "company_2016_qtr.idx").read_text(encoding="latin-1"))
    assert len(rows) == 10
    first = rows[0]
    assert first["name"] == "" and first["form"] == "485BPOS" and first["cik"] == "0001593547"
    nt = next(r for r in rows if r["form"] == "NT 10-K")
    assert nt["cik"] == "0000000903" and nt["date_filed"] == date(2016, 3, 30)
    assert rows[1]["name"] == "Example Alpha Manufacturing Corp"
    assert rows[1]["file_name"].startswith("edgar/data/901/")


def test_parse_company_idx_requires_header():
    with pytest.raises(ValueError):
        vd.parse_company_idx("no header here\n")


def test_ten_k_candidates_unique_exact_form():
    rows = vd.parse_company_idx((VAL / "company_2016_qtr.idx").read_text(encoding="latin-1"))
    cands = vd.ten_k_candidates(rows)
    assert [c["cik"] for c in cands] == ["0000000901", "0000000902", "0000000903",
                                          "0000000905"]  # 10-K/A, NT 10-K, 10-K405 hariç
    eps = next(c for c in cands if c["cik"] == "0000000905")
    assert eps["date_filed"] == date(2016, 2, 20)  # ilk 10-K


def test_load_candidates_reads_four_quarters():
    text = (VAL / "company_2016_qtr.idx").read_bytes()
    client = FakeValidationClient(index={"*": text})
    cands = vd.load_candidates(client)
    assert len(cands) == 4
    assert [c for c in client.calls if c.startswith("get:")] == [
        f"get:https://www.sec.gov/Archives/edgar/full-index/2016/QTR{q}/company.idx"
        for q in (1, 2, 3, 4)]


# --------------------------------------------------------------------------- süzgeçler


@pytest.mark.parametrize("sic,expected", [("6022", True), ("6000", True), ("6799", True),
                                          ("5999", False), ("6800", False), ("", False),
                                          (None, False), ("abc", False)])
def test_is_financial_sic(sic, expected):
    assert vd.is_financial_sic(sic) is expected


def test_sic_code():
    assert vd.sic_code({"sic": "3711"}) == "3711"
    assert vd.sic_code({"sic": ""}) is None
    assert vd.sic_code({"sic": "0000"}) is None
    assert vd.sic_code({}) is None


def test_has_base_xbrl_requires_both_years():
    ok, detail = vd.has_base_xbrl(make_cf(standard_years(2015, 2016)))
    assert ok and detail is None
    years = standard_years(2015, 2016, y2015={"net_income": None})
    ok, detail = vd.has_base_xbrl(make_cf(years))
    assert not ok and detail == "FY2015: net_income"
    ok, detail = vd.has_base_xbrl(make_cf(standard_years(2016, 2017)))
    assert not ok and "FY2015" in detail


def test_sample_order_deterministic_and_input_order_independent():
    cands = [{"cik": f"{i:010d}"} for i in range(50)]
    a = vd.sample_order(cands, 20261202)
    b = vd.sample_order(list(reversed(cands)), 20261202)
    assert a == b and a != sorted(cands, key=lambda c: c["cik"])
    assert vd.sample_order(cands, 1) != a


def _universe_client():
    good = make_cf(standard_years(2014, 2018))
    no2015 = make_cf(standard_years(2016, 2018))
    subs = {f"{c:010d}": _subs(c, sic) for c, sic in
            [(901, "3711"), (902, "6022"), (903, ""), (905, "7372"), (907, "2834"),
             (909, "3711"), (910, "5311"), (911, "4813")]}
    cfs = {f"{c:010d}": cf for c, cf in [(901, good), (905, no2015), (910, good), (911, good),
                                          (909, good)]}
    # 909 iki kez geçici hata (503) verir, üçüncü denemede gelir
    return FakeValidationClient(submissions=subs, companyfacts=cfs,
                                fail_times={"0000000909": 2})


def _no_sleep(waits=None):
    return (lambda s: waits.append(s)) if waits is not None else (lambda s: None)


def _cands():
    return [{"cik": f"{c:010d}", "name": f"Example {c}", "date_filed": date(2016, 3, 1)}
            for c in (901, 902, 903, 905, 907, 909, 910, 911)]


def test_build_universe_filters_counts_and_retries():
    waits: list[float] = []
    u = vd.build_universe(_universe_client(), target=10, candidates=_cands(), progress=None,
                          sleep=_no_sleep(waits))
    assert sorted(c["cik"] for c in u["companies"]) == ["0000000901", "0000000909",
                                                         "0000000910", "0000000911"]
    assert u["filter_counts"] == {vd.FILTER_SIC_MISSING: 1, vd.FILTER_FINANCIAL: 1,
                                  vd.FILTER_XBRL: 2}
    assert u["retries_used"] == 2 and waits == [5.0, 10.0]  # artan bekleme
    assert u["candidates_total"] == 8 and u["examined"] == 8 and u["short_of_target"]
    reasons = {r["cik"]: r for r in u["rejected"]}
    assert reasons["0000000907"]["detail"] == "companyfacts yok"
    assert "FY2015" in reasons["0000000905"]["detail"]
    assert u["seed"] == vd.SEED and u["required_fiscal_years"] == [2015, 2016]


def test_build_universe_persistent_error_stops_with_ciks():
    client = _universe_client()
    client.fail = {"0000000909", "0000000910"}
    with pytest.raises(vd.UniverseIncompleteError) as exc:
        vd.build_universe(client, target=10, candidates=_cands(), progress=None,
                          retries=3, sleep=_no_sleep())
    assert sorted(f["cik"] for f in exc.value.failed) == ["0000000909", "0000000910"]
    assert "0000000909" in str(exc.value)
    assert client.calls.count("subs:0000000909") == 4  # 1 + 3 yeniden deneme


def test_build_universe_submissions_404_is_permanent_filter():
    client = _universe_client()
    del client.subs["0000000911"]
    u = vd.build_universe(client, target=10, candidates=_cands(), progress=None,
                          sleep=_no_sleep())
    r = next(r for r in u["rejected"] if r["cik"] == "0000000911")
    assert r["reason"] == vd.FILTER_SIC_MISSING and r["detail"] == "submissions yok"
    assert client.calls.count("subs:0000000911") == 1  # 404 yeniden denenmez


def test_build_universe_sequential_sampling_is_deterministic():
    u1 = vd.build_universe(_universe_client(), target=2, candidates=_cands(), progress=None,
                           sleep=_no_sleep())
    u2 = vd.build_universe(_universe_client(), target=2, candidates=_cands(), progress=None,
                           sleep=_no_sleep())
    assert u1 == u2 and u1["passed"] == 2 and not u1["short_of_target"]
    passing = {"0000000901", "0000000909", "0000000910", "0000000911"}
    expected = [c["cik"] for c in vd.sample_order(_cands(), vd.SEED)
                if c["cik"] in passing][:2]
    assert [c["cik"] for c in u1["companies"]] == expected


# --------------------------------------------------------------------------- iflas olayları


def _bankrupt_pages():
    subs = json.loads((VAL / "submissions_bankrupt_example.json").read_text(encoding="utf-8"))
    older = json.loads((VAL / "submissions_bankrupt_example_001.json").read_text(
        encoding="utf-8"))
    client = FakeValidationClient(files={"CIK0000000907-submissions-001.json": older})
    return client, subs, vd.submission_pages(client, subs)


def test_bankruptcy_events_recent_and_older_pages_ignore_amendments():
    client, subs, pages = _bankrupt_pages()
    # 2011'de biten eski sayfa istenmez (EVENTS_SINCE = 2016)
    assert [c for c in client.calls if c.startswith("file:")] == [
        "file:CIK0000000907-submissions-001.json"]
    assert vd.bankruptcy_events(pages) == [date(2017, 9, 1), date(2020, 6, 15)]  # 8-K/A yok
    first = vd.first_bankruptcy_event(pages)
    assert first == {"date": date(2017, 9, 1), "accession_no": "0000000907-17-000030"}
    assert vd.first_bankruptcy_event([subs["filings"]["recent"]])["date"] == date(2020, 6, 15)
    assert vd.bankruptcy_events([{}]) == [] and vd.first_bankruptcy_event([]) is None


def _arrays(rows):
    """[(tarih, form, items, accession)] → sütunlu submissions dizileri."""
    return {"accessionNumber": [r[3] for r in rows], "filingDate": [r[0] for r in rows],
            "form": [r[1] for r in rows], "items": [r[2] for r in rows]}


def test_pre_2016_bankruptcy_is_prior_not_event():
    """recent sayfasında 2012 (önceki iflas) ve 2019 olayı: olay 2019, 2012 yalnızca kayıt."""
    pages = [_arrays([("2019-05-01", "8-K", "1.03", "b"), ("2012-03-01", "8-K", "1.03", "a"),
                      ("2015-12-31", "8-K", "1.03,9.01", "c")])]
    assert vd.bankruptcy_events(pages) == [date(2019, 5, 1)]
    assert vd.prior_bankruptcies(pages) == [date(2012, 3, 1), date(2015, 12, 31)]
    assert vd.first_bankruptcy_event(pages) == {"date": date(2019, 5, 1), "accession_no": "b"}
    # firma-yılları kaybolmuyor: 2012 olayı t_FY'den önce ama dışlamaz
    recs, summary = vd.build_firm_years(
        _company(), cik="1", name=None, events=[date(2012, 3, 1), date(2019, 5, 1)],
        data_date=date(2026, 12, 1))
    assert [r["fiscal_year"] for r in recs] == [2016, 2017, 2018]
    assert summary["excluded_post_event"] == 2
    assert [r["o3"] for r in recs] == [0, 1, 1]


def test_bankruptcy_events_mixed_pages():
    pages = [_arrays([("2021-01-05", "8-K/A", "1.03", "x"), ("2020-02-01", "10-K", "", "y")]),
             _arrays([("2017-06-01", "8-K", "1.01,1.03", "z"),
                      ("2014-06-01", "8-K", "1.03", "w")]),
             {}]
    assert vd.bankruptcy_events(pages) == [date(2017, 6, 1)]
    assert vd.prior_bankruptcies(pages) == [date(2014, 6, 1)]
    assert vd.last_filing_date(pages) == date(2021, 1, 5)
    assert vd.last_filing_date([{}]) is None


def test_o3_censored_when_company_stops_filing():
    recs, _ = vd.build_firm_years(_company(), cik="1", name=None, events=[],
                                  data_date=date(2026, 12, 1), last_filing=date(2019, 9, 30))
    by = {r["fiscal_year"]: r for r in recs}
    # t_FY2016 = 2017-02-19, pencere sonu 2019-02-19 ≤ son başvuru → 0 (gözlendi)
    assert by[2016]["o3"] == 0 and by[2016]["o3_censor"] is None
    # t_FY2017 = 2018-02-19, pencere sonu 2020-02-19 > son başvuru (2019-09-30) → sansürlü
    assert by[2017]["o3"] is None and by[2017]["o3_censor"] == vd.CENSOR_O3_STOPPED
    # olay varsa sansür yok
    recs, _ = vd.build_firm_years(_company(), cik="1", name=None, events=[date(2019, 9, 1)],
                                  data_date=date(2026, 12, 1), last_filing=date(2019, 9, 30))
    assert {r["fiscal_year"]: r["o3"] for r in recs}[2017] == 1


def test_cross_check_statuses():
    ev = {"date": date(2017, 9, 1), "accession_no": "a"}
    assert vd.cross_check("2017-09-01", "a", ev)["status"] == "uyumlu"
    bad = vd.cross_check("2017-09-05", "b", ev)
    assert bad["status"] == "tarih farklı" and bad["warning"] is True
    assert vd.cross_check("2017-09-01", None, None)["status"] == "SEC'te Item 1.03 yok"
    assert vd.cross_check(None, None, ev)["status"] == "liste tarihi yok"


# --------------------------------------------------------------------------- firma-yılları


def _company():
    """FY2018 net kârı ilk raporda −20, FY2019 10-K'sında +5'e düzeltiliyor."""
    years = standard_years(2014, 2020, y2018={"net_income": -20.0})
    return make_cf(years, restated={(2019, 2018, "net_income"): 5.0})


def test_firm_years_outcomes_first_reported_and_post_event_exclusion():
    cf = _company()
    recs, summary = vd.build_firm_years(cf, cik="0000000901", name="Example Validity Corp",
                                        events=[date(2019, 6, 1), date(2021, 1, 1)],
                                        data_date=date(2026, 12, 1))
    by = {r["fiscal_year"]: r for r in recs}
    assert sorted(by) == [2016, 2017, 2018]
    assert summary["excluded_post_event"] == 2  # FY2019, FY2020 (t_FY olaydan sonra)
    # O1: FY2018 net kârı ilk raporlanan (−20) → zarar; sonraki düzeltme (+5) kullanılmaz
    assert by[2017]["next_net_income"] == -20.0 and by[2017]["o1"] == 1
    assert by[2017]["o1b"] == 1  # FY2017 net kârı > 0
    assert by[2016]["o1"] == 0 and by[2016]["o1b"] == 0
    assert by[2018]["net_income"] == -20.0 and by[2018]["o1b"] is None
    assert by[2018]["o1"] == 0  # FY2019 net kârı 100
    # O2: ROA(FY+1) − ROA(FY), her biri kendi PIT görünümünden
    assert by[2016]["o2"] == pytest.approx(0.0)
    assert by[2017]["o2"] == pytest.approx(-20 / 2000 - 100 / 2000)
    # O3: t_FY'den sonraki 24 ay
    assert by[2016]["t_fy"] == "2017-02-19" and by[2016]["o3"] == 0
    assert by[2017]["o3"] == 1 and by[2017]["o3_event_date"] == "2019-06-01"
    assert by[2018]["o3"] == 1
    # skor ve akademik ölçütler doldu
    assert by[2016]["score"] is not None and by[2016]["z2_zone"] is not None
    sig = by[2017]["f_signals"]
    assert by[2017]["f_available8"] >= 6
    assert by[2017]["f_score"] == pytest.approx(
        8 * sum(v for k, v in sig.items() if k != "eq_offer" and v is not None)
        / by[2017]["f_available8"])
    assert by[2017]["f9_raw"] is not None  # sentetik şirkette ihraç etiketi var (0)
    assert by[2017]["f_lever_tags"] == ["LongTermDebt", "LongTermDebt"]
    assert by[2016]["sample"] == vd.SAMPLE_MAIN


def test_firm_years_only_first_event_counts():
    recs, _ = vd.build_firm_years(_company(), cik="1", name=None,
                                  events=[date(2025, 6, 1), date(2030, 1, 1)],
                                  data_date=date(2026, 12, 1))
    assert {r["fiscal_year"] for r in recs} == {2016, 2017, 2018, 2019, 2020}


def test_firm_years_censoring():
    recs, summary = vd.build_firm_years(_company(), cik="1", name=None, events=[],
                                        data_date=date(2019, 1, 1))
    by = {r["fiscal_year"]: r for r in recs}
    assert sorted(by) == [2016, 2017]
    assert summary["excluded_after_data"] == 3
    assert by[2017]["o1"] is None and by[2017]["o1_censor"] == vd.CENSOR_NEXT_AFTER_DATA
    assert by[2016]["o3"] is None and by[2016]["o3_censor"] == vd.CENSOR_O3_WINDOW
    # son yıl: FY+1 10-K hiç yok
    recs, _ = vd.build_firm_years(_company(), cik="1", name=None, events=[],
                                  data_date=date(2026, 12, 1))
    last = max(recs, key=lambda r: r["fiscal_year"])
    assert last["fiscal_year"] == 2020 and last["o1"] is None and last["o2"] is None
    assert last["o1_censor"] == vd.CENSOR_NO_NEXT and last["o3"] == 0


def test_firm_years_skipped_year_breaks_next_link():
    """FY2018 10-K'sı yoksa FY2017'nin FY+1'i yoktur (FY2019'a atlanmaz)."""
    cf = make_cf(standard_years(2014, 2020), skip_filing={2018})
    recs, _ = vd.build_firm_years(cf, cik="1", name=None, data_date=date(2026, 12, 1))
    by = {r["fiscal_year"]: r for r in recs}
    # FY2018 yalnızca FY2019 10-K'sında karşılaştırma sütunu: gözlem noktası değil
    assert sorted(by) == [2016, 2017, 2019, 2020]
    assert by[2017]["o1"] is None and by[2017]["o1_censor"] == vd.CENSOR_NO_NEXT
    assert by[2017]["next_t_fy"] is None


def test_firm_years_same_day_two_10ks_period_mismatch():
    """Gecikmiş şirket FY2016 ve FY2017 10-K'larını aynı gün veriyor: t_FY2016 görünümünde son
    dönem FY2017 → skor kullanılmaz (REASON_PERIOD_MISMATCH), ölçütler hesaplanmaz."""
    cf = make_cf(standard_years(2014, 2019),
                 filed={2016: date(2018, 3, 1), 2017: date(2018, 3, 1)})
    recs, summary = vd.build_firm_years(cf, cik="1", name=None, data_date=date(2026, 12, 1))
    by = {r["fiscal_year"]: r for r in recs}
    assert by[2016]["t_fy"] == by[2017]["t_fy"] == "2018-03-01"
    assert by[2016]["score"] is None
    assert by[2016]["score_reason"] == pit.REASON_PERIOD_MISMATCH
    assert by[2016]["z2"] is None and by[2016]["f_score"] is None
    assert by[2017]["score"] is not None and by[2017]["score_reason"] is None
    assert summary["score_unavailable"] == 1
    # FY2016'nın FY+1'i (FY2017) kendi görünümünde geçerli → O1 hesaplanır
    assert by[2016]["o1"] == 0


def test_firm_years_june_fiscal_year():
    cf = make_cf(standard_years(2014, 2018), month=6, day=30)
    pts = observation_points(cf)
    assert pts[-1]["fiscal_year"] == 2018
    recs, _ = vd.build_firm_years(cf, cik="1", name=None, data_date=date(2026, 12, 1))
    assert [r["fiscal_year"] for r in recs] == [2016, 2017, 2018]
    assert recs[0]["period_end"] == "2016-06-30" and recs[0]["o1"] == 0


def test_firm_years_negative_equity_and_missing_tags():
    years = standard_years(2014, 2018, y2017={"equity": -10.0, "total_liabilities": 2010.0})
    for y in years.values():
        y["retained_earnings"] = None
    recs, _ = vd.build_firm_years(make_cf(years), cik="1", name=None,
                                  data_date=date(2026, 12, 1))
    r17 = next(r for r in recs if r["fiscal_year"] == 2017)
    assert r17["z2"] is None and r17["z2_missing"] == ["retained_earnings"]
    assert r17["score"] is not None


# --------------------------------------------------------------------------- toplama kabuğu


def _collect_client():
    _, subs907, _ = _bankrupt_pages()
    older = json.loads((VAL / "submissions_bankrupt_example_001.json").read_text(
        encoding="utf-8"))
    return FakeValidationClient(
        submissions={"0000000901": _subs(901), "0000000907": subs907,
                     "0000000902": _subs(902, "6022")},
        companyfacts={"0000000901": _company(), "0000000907": _company(),
                      "0000000902": _company()},
        files={"CIK0000000907-submissions-001.json": older},
        fail={"0000000903"})


def test_collect_all_isolates_errors_and_cross_checks():
    client = _collect_client()
    waits: list[float] = []
    out = vd.collect_all(client, [{"cik": "901"}, {"cik": "903", "name": "Example Broken"},
                                  {"cik": "907", "name": "Example Omega",
                                   "researcher_8k_date": "2020-06-15",
                                   "researcher_8k_accession": "x"}],
                         vd.SAMPLE_BANKRUPT, data_date=date(2026, 12, 1), progress=None,
                         sleep=_no_sleep(waits))
    assert [e["cik"] for e in out["errors"]] == ["903"]
    assert client.calls.count("subs:0000000903") == 4 and waits == [5.0, 10.0, 20.0]
    infos = {i["cik"]: i for i in out["companies"]}
    assert infos["0000000907"]["first_bankruptcy_event"] == "2017-09-01"
    assert infos["0000000907"]["prior_bankruptcies"] == []
    assert infos["0000000907"]["last_filing_date"] == "2021-03-01"
    cc = infos["0000000907"]["cross_check"]
    assert cc["status"] == "tarih farklı" and cc["warning"]
    assert "cross_check" not in infos["0000000901"]
    # 907: ilk olay 2017-09-01 → t_FY2016 (2017-02-19) için O3 = 1; sonraki yıllar dışlanır
    r907 = [r for r in out["records"] if r["cik"] == "0000000907"]
    assert [(r["fiscal_year"], r["o3"]) for r in r907] == [(2016, 1)]
    assert all(r["sample"] == vd.SAMPLE_BANKRUPT for r in out["records"])


def test_collect_all_retries_transient_error_without_losing_company():
    client = _collect_client()
    client.fail_times = {"0000000901": 2}
    waits: list[float] = []
    out = vd.collect_all(client, [{"cik": "901"}], vd.SAMPLE_MAIN,
                         data_date=date(2026, 12, 1), progress=None, sleep=_no_sleep(waits))
    clean = vd.collect_all(_collect_client(), [{"cik": "901"}], vd.SAMPLE_MAIN,
                           data_date=date(2026, 12, 1), progress=None)
    assert out["errors"] == [] and waits == [5.0, 10.0]
    assert out["records"] and out["records"] == clean["records"]  # yinelenen kayıt yok


def test_collect_all_404_is_not_retried():
    client = _collect_client()
    waits: list[float] = []
    out = vd.collect_all(client, [{"cik": "999"}], vd.SAMPLE_MAIN,
                         data_date=date(2026, 12, 1), progress=None, sleep=_no_sleep(waits))
    assert [e["cik"] for e in out["errors"]] == ["999"] and waits == []
    assert client.calls == ["subs:0000000999"]


@pytest.mark.parametrize("exc", [ValueError("hata"), KeyError("x"),
                                 SecError("yok", 404), SecError("istek", 400)])
def test_collect_all_does_not_retry_deterministic_errors(monkeypatch, exc):
    def boom(*a, **k):
        raise exc
    monkeypatch.setattr(vd, "collect_company", boom)
    waits: list[float] = []
    out = vd.collect_all(None, [{"cik": "901"}], vd.SAMPLE_MAIN, data_date=date(2026, 12, 1),
                         progress=None, sleep=_no_sleep(waits))
    assert len(out["errors"]) == 1 and waits == []


@pytest.mark.parametrize("exc", [
    SecError("ağ"), SecError("çok istek", 429), SecError("Request Rate Threshold", 403),
    SecError("JSON değil", 200), TimeoutError("t"), httpx.ConnectError("c"),
    httpx.ReadTimeout("r"), httpx.RemoteProtocolError("p")])
def test_collect_all_retries_transient_errors(monkeypatch, exc):
    def boom(*a, **k):
        raise exc
    monkeypatch.setattr(vd, "collect_company", boom)
    waits: list[float] = []
    vd.collect_all(None, [{"cik": "901"}], vd.SAMPLE_MAIN, data_date=date(2026, 12, 1),
                   progress=None, sleep=_no_sleep(waits))
    assert waits == [5.0, 10.0, 20.0]


def test_collect_all_excludes_financial_when_asked():
    out = vd.collect_all(_collect_client(), [{"cik": "902"}], vd.SAMPLE_BANKRUPT,
                         data_date=date(2026, 12, 1), progress=None, exclude_financial=True)
    assert out["records"] == [] and out["companies"][0]["excluded"]
    assert out["companies"][0]["firm_years"] == 0


def test_load_bankrupt_list_formats(tmp_path):
    p = tmp_path / "liste.json"
    p.write_text(json.dumps({"description": "x", "companies": [
        {"name": "Example Omega", "cik": "907", "sic": "3711",
         "researcher_8k_date": "2017-09-01", "researcher_8k_accession": "a"}]}),
        encoding="utf-8")
    rows = vd.load_bankrupt_list(str(p))
    assert rows == [{"cik": "0000000907", "name": "Example Omega",
                     "researcher_8k_date": "2017-09-01", "researcher_8k_accession": "a"}]
    p.write_text(json.dumps([{"cik": 907}]), encoding="utf-8")
    assert vd.load_bankrupt_list(str(p))[0]["cik"] == "0000000907"
    p.write_text(json.dumps([{"name": "no cik"}]), encoding="utf-8")
    with pytest.raises(ValueError):
        vd.load_bankrupt_list(str(p))


def test_project_bankrupt_list_parses():
    path = FIXTURES.parents[2] / "docs" / "olcumler" / "dogrulama-iflas-listesi.json"
    if not path.exists():
        pytest.skip("iflas listesi yok")
    rows = vd.load_bankrupt_list(str(path))
    assert len(rows) >= 20 and all(len(r["cik"]) == 10 for r in rows)


def _args(tmp_path, **kw):
    base = dict(records_in=None, data_date=date(2026, 12, 1), cache_dir=None, json_ttl=300,
                target=150, limit=None, universe_in=None, universe_out=None, seed=vd.SEED,
                bankrupt_list=None, records_out=None)
    base.update(kw)
    return Namespace(**base)


def test_gather_with_universe_file_and_bankrupt_list(tmp_path, monkeypatch):
    monkeypatch.setattr("time.sleep", _no_sleep())  # 903 kalıcı 503: yeniden denenir
    uni = tmp_path / "evren.json"
    uni.write_text(json.dumps({"year": 2016, "companies": [{"cik": "0000000901"},
                                                           {"cik": "0000000903"}],
                               "rejected": [{"cik": "x"}]}), encoding="utf-8")
    bl = tmp_path / "iflas.json"
    bl.write_text(json.dumps({"companies": [{"cik": "907", "name": "Example Omega",
                                             "researcher_8k_date": "2017-09-01"}]}),
                  encoding="utf-8")
    out = tmp_path / "kayit.json"
    data = vd.gather(_args(tmp_path, universe_in=str(uni), bankrupt_list=str(bl),
                           records_out=str(out), limit=5),
                     client_factory=_collect_client, progress=None)
    assert "rejected" not in data["universe"]
    assert len(data["main"]["errors"]) == 1 and data["main"]["records"]
    assert data["bankrupt"]["companies"][0]["cross_check"]["status"] == "uyumlu"
    saved = json.loads(out.read_text(encoding="utf-8"))
    assert saved["data_date"] == "2026-12-01" and saved["data_date_source"] == "--data-date"
    again = vd.gather(_args(tmp_path, records_in=str(out)), client_factory=None)
    assert again == saved


def test_gather_limit_caps_universe(tmp_path):
    uni_out = tmp_path / "u.json"
    client = _universe_client()
    client.index = {"*": (VAL / "company_2016_qtr.idx").read_bytes()}
    data = vd.gather(_args(tmp_path, limit=1, universe_out=str(uni_out)),
                     client_factory=lambda: client, progress=None)
    u = json.loads(uni_out.read_text(encoding="utf-8"))
    assert u["target"] == 1 and u["passed"] == 1
    assert u["companies"][0]["cik"] == "0000000901"  # tek geçerli aday
    assert len(data["main"]["companies"]) == 1
