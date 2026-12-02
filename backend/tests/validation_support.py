"""Skor doğrulama testleri için sentetik companyfacts üreticisi ve sahte SEC istemcisi.

Şirketler gerçek değildir ("Example … Corp"); ağa çıkılmaz.
"""

from __future__ import annotations

from datetime import date, timedelta

# kalem -> (us-gaap etiketi, anlık mı, birim)
TAGS = {
    "revenue": ("Revenues", False, "USD"),
    "net_income": ("NetIncomeLoss", False, "USD"),
    "total_assets": ("Assets", True, "USD"),
    "current_assets": ("AssetsCurrent", True, "USD"),
    "current_liabilities": ("LiabilitiesCurrent", True, "USD"),
    "total_liabilities": ("Liabilities", True, "USD"),
    "equity": ("StockholdersEquity", True, "USD"),
    "operating_income": ("OperatingIncomeLoss", False, "USD"),
    "ocf": ("NetCashProvidedByUsedInOperatingActivities", False, "USD"),
    "capex": ("PaymentsToAcquirePropertyPlantAndEquipment", False, "USD"),
    "gross_profit": ("GrossProfit", False, "USD"),
    "retained_earnings": ("RetainedEarningsAccumulatedDeficit", True, "USD"),
    "ltd": ("LongTermDebtNoncurrent", True, "USD"),
    "ltd_total": ("LongTermDebt", True, "USD"),
    "issuance": ("ProceedsFromIssuanceOfCommonStock", False, "USD"),
}


def base_year(scale: float = 1.0, ni: float = 100.0) -> dict:
    """Sağlıklı bir sanayi şirketi yılı (milyon USD ölçeğinde ham sayılar)."""
    s = scale
    return {"revenue": 1000 * s, "net_income": ni * s, "total_assets": 2000 * s,
            "current_assets": 800 * s, "current_liabilities": 400 * s,
            "total_liabilities": 1000 * s, "equity": 1000 * s, "operating_income": 150 * s,
            "ocf": 160 * s, "capex": 40 * s, "gross_profit": 400 * s,
            "retained_earnings": 600 * s, "ltd_total": 300 * s, "issuance": 0.0}


def fy_end(fy: int, month: int = 12, day: int = 31) -> date:
    return date(fy, month, day)


def make_cf(years: dict[int, dict], *, cik: int = 901, name: str = "Example Validity Corp",
            month: int = 12, day: int = 31, lag_days: int = 50,
            restated: dict | None = None, amendments: list | None = None,
            amendment_only: set | None = None, dei: dict | None = None,
            skip_filing: set | None = None, filed: dict | None = None) -> dict:
    """years: {mali yıl: {kalem: değer}} (dönem sonu ``fy_end(fy, month, day)``).

    Her yılın 10-K'sı (dönem sonu + lag_days'te) o yılın ve önceki yılın (karşılaştırma)
    değerlerini içerir. restated: {(rapor_fy, değer_fy, kalem): değer} — rapor_fy 10-K'sındaki
    karşılaştırma değeri farklı (yeniden düzenlenmiş). amendments: [(fy, filed_date, {kalem:
    değer})] — sonradan 10-K/A. amendment_only: bu yılların 10-K'sı 10-K/A formunda.
    filed: {fy: başvuru tarihi} — o yılın 10-K tarihini ezer (aynı gün iki 10-K vb.).
    dei: {fy: (kapak_tarihi, değer)} — dei:EntityCommonStockSharesOutstanding (yalnızca PIT
    süzgecinin dei'yi de süzdüğünü sınamak için). skip_filing: bu yılların 10-K'sı hiç yok.
    """
    restated = restated or {}
    amendment_only = amendment_only or set()
    skip_filing = skip_filing or set()
    us_gaap: dict = {}
    dei_facts: dict = {}

    def add(metric: str, fy: int, value, accn: str, form: str, filed: date, report_fy: int):
        tag, instant, unit = TAGS[metric]
        end = fy_end(fy, month, day)
        fact = {"end": end.isoformat(), "val": value, "accn": accn, "fy": report_fy,
                "fp": "FY", "form": form, "filed": filed.isoformat()}
        if not instant:
            fact["start"] = (fy_end(fy - 1, month, day) + timedelta(days=1)).isoformat()
        us_gaap.setdefault(tag, {"units": {unit: []}})["units"].setdefault(unit, []).append(fact)

    def filing(report_fy: int, accn: str, form: str, filed: date, overrides: dict):
        for fy in (report_fy - 1, report_fy):
            if fy not in years:
                continue
            for metric, value in years[fy].items():
                if value is None:
                    continue
                if fy == report_fy and metric in overrides:
                    value = overrides[metric]
                value = restated.get((report_fy, fy, metric), value)
                add(metric, fy, value, accn, form, filed, report_fy)

    for i, fy in enumerate(sorted(years)):
        if fy in skip_filing:
            continue
        filed_on = (filed or {}).get(fy, fy_end(fy, month, day) + timedelta(days=lag_days))
        accn = f"{cik:010d}-{(fy + 1) % 100:02d}-{i + 1:06d}"
        form = "10-K/A" if fy in amendment_only else "10-K"
        filing(fy, accn, form, filed_on, {})
    for j, (fy, amended_on, overrides) in enumerate(amendments or []):
        accn = f"{cik:010d}-{amended_on.year % 100:02d}-{900 + j:06d}"
        filing(fy, accn, "10-K/A", amended_on, overrides)
    for fy, (cover, value) in (dei or {}).items():
        dei_filed = fy_end(fy, month, day) + timedelta(days=lag_days)
        dei_facts.setdefault("EntityCommonStockSharesOutstanding", {"units": {"shares": []}})[
            "units"]["shares"].append({"end": cover.isoformat(), "val": value,
                                       "accn": f"{cik:010d}-{(fy + 1) % 100:02d}-dei",
                                       "fy": fy, "fp": "FY", "form": "10-K",
                                       "filed": dei_filed.isoformat()})
    return {"cik": cik, "entityName": name, "facts": {"dei": dei_facts, "us-gaap": us_gaap}}


def standard_years(first: int = 2014, last: int = 2020, **overrides) -> dict[int, dict]:
    years = {fy: base_year() for fy in range(first, last + 1)}
    for fy, values in overrides.items():
        years[int(fy.lstrip("y"))].update(values)
    return years


class FakeSecError(RuntimeError):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


class FakeValidationClient:
    """SecClient arayüzünün doğrulama araçlarının kullandığı kısmı (ağsız)."""

    def __init__(self, *, submissions=None, companyfacts=None, files=None, index=None,
                 fail=None, fail_times=None):
        self.subs = submissions or {}
        self.cf = companyfacts or {}
        self.files = files or {}
        self.index = index or {}
        self.fail = set(fail or ())
        self.fail_times = dict(fail_times or {})  # CIK -> kaç kez geçici hata (503)
        self.calls: list[str] = []
        self.request_count = 0

    def _hit(self, what: str):
        self.calls.append(what)
        self.request_count += 1

    def submissions(self, cik):
        key = f"{int(cik):010d}"
        self._hit(f"subs:{key}")
        if key in self.fail:
            raise FakeSecError("SEC isteği başarısız (503)", 503)
        if self.fail_times.get(key, 0) > 0:
            self.fail_times[key] -= 1
            raise FakeSecError("SEC isteği başarısız (503)", 503)
        if key not in self.subs:
            raise FakeSecError("yok (404)", 404)
        return self.subs[key]

    def companyfacts(self, cik):
        key = f"{int(cik):010d}"
        self._hit(f"cf:{key}")
        if key not in self.cf:
            raise FakeSecError("companyfacts yok (404)", 404)
        return self.cf[key]

    def submissions_file(self, name):
        self._hit(f"file:{name}")
        return self.files[name]

    def get_bytes(self, url):
        self._hit(f"get:{url}")
        return self.index.get(url, self.index.get("*", b""))
