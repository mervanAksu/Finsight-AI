import json
from datetime import date

from conftest import UA, FakeFetcher, load

from finsight.edgar import build_ticker_map
from finsight.pipeline import collect, company_tickers
from finsight.rate_limiter import RateLimiter
from finsight.sec_client import SecClient


def test_collect_end_to_end_with_fake_sec(fake_clock):
    fetcher = FakeFetcher({
        "https://data.sec.gov/submissions/CIK0000000001.json":
            (200, json.dumps(load("submissions_example.json")).encode()),
        "https://data.sec.gov/api/xbrl/companyfacts/CIK0000000001.json":
            (200, json.dumps(load("companyfacts_example.json")).encode()),
    })
    client = SecClient(UA, fetcher=fetcher,
                       limiter=RateLimiter(8, clock=fake_clock, sleep=fake_clock.sleep))
    tmap = build_ticker_map(load("company_tickers_example.json"))

    data = collect(client, "EXMP", tmap, years=3, today=date(2026, 10, 10))

    assert data["company"]["name"] == "Example Corp"
    assert len(data["filings"]) == 4
    # Kalemler years+1 dönem çekilir (ROA/ROE ortalaması için bir önceki mali yıl sonu).
    assert [s["value"] for s in data["facts"]["revenue"]] == [905, 1000, 1100, 1210]
    assert data["company"]["exchanges"] == ["Nasdaq"]
    assert data["company"]["tickers"] == ["EXMP"]
    assert client.request_count == 2  # eski başvuru dosyasına gerek yok
    assert all(h["User-Agent"] == UA for _, h in fetcher.calls)


def test_company_tickers_collects_all_tickers_of_same_cik():
    """K3: aynı CIK'li ticker'lar (GOOGL/GOOG benzeri) tek listede; istenen ticker önce."""
    tmap = {"EXA": {"cik": "0000000007", "name": "Example Alpha"},
            "EXB": {"cik": "0000000007", "name": "Example Alpha"},
            "OTHR": {"cik": "0000000008", "name": "Other"}}
    subs = {"tickers": ["exa", "EXC"]}
    assert company_tickers("0000000007", "EXB", subs, tmap) == ["EXB", "EXA", "EXC"]
    assert company_tickers("0000000007", None, {}, {}) == []


def test_cli_csv_neutralizes_formula_cells(tmp_path):
    """SEC-08: CLI CSV'si de formül önekli metni etkisizleştirir; sayılar değişmez."""
    import csv

    from finsight.ingest import write_csv

    item = {"period_start": None, "period_end": "2025-12-31", "value": -5.0, "unit": "USD",
            "tag": "=cmd()", "form": "10-K", "accession_no": "a", "filed": "2026-02-01"}
    path = tmp_path / "o.csv"
    write_csv(str(path), [{"company": {"ticker": "@X", "cik": "0000000001"},
                           "facts": {"revenue": [item]}}])
    row = list(csv.DictReader(path.open(encoding="utf-8")))[0]
    assert row["ticker"] == "'@X" and row["xbrl_tag"] == "'=cmd()" and row["value"] == "-5.0"
