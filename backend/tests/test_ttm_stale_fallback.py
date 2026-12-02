"""TTM geri düşüş dönem uyumu (sözleşme v1.9.1, yöntem v2.1-2026-12-ttm; FR-11, NFR-06).

Kural: TTM'si olmayan kalemde yıllık değere yalnızca o değer son mali yılın dönem sonu E_A ile
(±7 gün) eşleşiyorsa düşülür. Kalemin en son yıllık değeri E_A'dan eskiyse dinamik seride
``latest``/``prior`` None olur, neden yazılır; TTM sütunundaki oran None + neden, skor göstergesi
o kalemsiz hesaplanır. Başka etikete geçilmez.

Taban: tests/fixtures/companyfacts_ttm_example.json ("Example Quarterly Corp", mali yıl
30 Haziran; E_A = 2026-06-30, E_Q = 2026-12-31). Beklenen değerler fixture sayılarından elle:
    net kâr TTM 131, gelir TTM 1290, varlık 2100 / 1950, özkaynak 850 / 750.
"""

from __future__ import annotations

import copy
from datetime import date

import pytest
from conftest import load

from finsight.ratios import NOTE_MIXED_BASIS, REASON_MIXED_BASIS, compute_ratios
from finsight.scoring import compute_score, lin
from finsight.xbrl import build_dynamic, extract_all, extract_ttm

E_A = date(2026, 6, 30)
E_Q = date(2026, 12, 31)
FY24 = date(2024, 6, 30)
ACC_K24 = "0000000002-24-000010"


def _base() -> dict:
    return copy.deepcopy(load("companyfacts_ttm_example.json"))


def _set(cf: dict, tag: str, rows: list[dict]) -> None:
    cf["facts"]["us-gaap"][tag] = {"units": {"USD": rows}}


def _k(start: str | None, end: str, val: float, accn: str = ACC_K24, fy: int = 2024,
       filed: str = "2024-08-01") -> dict:
    f = {"end": end, "val": val, "accn": accn, "fy": fy, "fp": "FY", "form": "10-K",
         "filed": filed}
    if start:
        f["start"] = start
    return f


def _cohr_like() -> dict:
    """Faaliyet kârı yalnızca FY2024'e kadar raporlanmış (son iki 10-K'da etiket yok)."""
    cf = _base()
    _set(cf, "OperatingIncomeLoss", [_k("2022-07-01", "2023-06-30", 250, fy=2024),
                                     _k("2023-07-01", "2024-06-30", 300)])
    return cf


def _pipeline(cf: dict) -> tuple[dict, dict, dict]:
    facts = extract_all(cf, years=4)
    annual = extract_all(cf, years=0)
    t = extract_ttm(cf, annual)
    dyn = build_dynamic(annual, t["facts"], t["reasons"])
    return facts, dyn, compute_ratios(facts, periods=3, dynamic=dyn)


def _ratio(res: dict, key: str, end: date) -> dict:
    r = next(r for r in res["ratios"] if r["key"] == key)
    return next(v for v in r["values"] if v["period_end"] == end)


def _component(score: dict, key: str) -> dict:
    return next(c for c in score["components"] if c["key"] == key)


def _indicator(comp: dict, key: str) -> dict:
    return next(i for i in comp["indicators"] if i["key"] == key)


# --------------------------------------------------------------------------- (a) E_A'da değer var


def test_fallback_kept_when_latest_annual_is_at_e_a():
    """(a) TTM'si olmayan, son yıllık değeri E_A'da olan kalem: eskisi gibi yıllık değer."""
    _, dyn, res = _pipeline(_base())
    ocf = dyn["latest"]["operating_cash_flow"]
    assert ocf["value"] == 150 and ocf["period_end"] == E_A
    assert dyn["prior"]["operating_cash_flow"]["value"] == 130
    assert "; yalnızca yıllık değer var" in dyn["reasons"]["operating_cash_flow"]
    # v2.2: yıllık OCF ile TTM net kâr bölünmez
    q = _ratio(res, "ocf_to_net_income", E_Q)
    assert q["value"] is None and q["reason"] == REASON_MIXED_BASIS + "operating_cash_flow"


# --------------------------------------------------------------------------- (b) süreli kalem eski


def test_stale_duration_item_not_used_in_ttm_column():
    """(b) Faaliyet kârının en son yıllık değeri FY2024: TTM sütununda kullanılmaz (NFR-06)."""
    facts, dyn, res = _pipeline(_cohr_like())
    assert dyn["basis"] == "ttm" and dyn["annual_period"] == E_A
    assert dyn["latest"]["operating_income"] is None
    assert dyn["prior"]["operating_income"] is None
    reason = dyn["reasons"]["operating_income"]
    assert reason.startswith("TTM hesaplanamadı (")
    assert reason.endswith("; son mali yıl (2026-06-30) yıllık değeri yok, en son yıllık "
                           "değer 2024-06-30 (kullanılmadı)")
    assert "OperatingIncomeLoss" in reason  # TTM nedeninde birincil etiket anılır

    om = _ratio(res, "operating_margin", E_Q)
    assert om["value"] is None and om["status"] == "missing"
    assert om["reason"] == "eksik veri: operating_income"
    assert om["note"] is None  # yıllık değere düşülmedi: "karışık dayanak" notu yok
    # Yıllık sütunlar değişmez: FY2024 oranı hâlâ hesaplanır, 2025/2026 eksik
    assert _ratio(res, "operating_margin", FY24)["value"] == pytest.approx(300 / 800)
    assert _ratio(res, "operating_margin", E_A)["reason"] == "eksik veri: operating_income"
    # TTM'si olan kalemlere dokunulmaz
    assert dyn["latest"]["revenue"]["value"] == 1290
    assert _ratio(res, "net_margin", E_Q)["value"] == pytest.approx(131 / 1290)


def test_stale_item_score_component_without_indicator():
    """(b) Kârlılık bileşeni faaliyet marjı olmadan, kalan üç göstergenin ortalaması (FR-11)."""
    facts, dyn, res = _pipeline(_cohr_like())
    score = compute_score(res, facts, None, dynamic=dyn)
    prof = _component(score, "profitability")
    om = _indicator(prof, "operating_margin")
    assert om["value"] is None and om["points"] is None
    expected = (lin(131 / 1290, 0.0, 0.20) + lin(131 / ((2100 + 1950) / 2), 0.0, 0.15)
                + lin(131 / ((850 + 750) / 2), 0.0, 0.25)) / 3
    assert prof["score"] == pytest.approx(round(expected, 1))
    assert any(n.startswith("operating_income: ") and "kullanılmadı" in n
               for n in score["basis_notes"])


# --------------------------------------------------------------------------- (c) bilanço kalemi


def test_stale_balance_item_not_used_in_ttm_column():
    """(c) Dönen varlık yalnızca FY2025 10-K'sında: E_A ve E_Q'da yok → None + neden."""
    cf = _base()
    _set(cf, "AssetsCurrent", [_k(None, "2025-06-30", 870, accn="0000000002-25-000010",
                                  fy=2025, filed="2025-07-31")])
    facts, dyn, res = _pipeline(cf)
    assert dyn["latest"]["current_assets"] is None and dyn["prior"]["current_assets"] is None
    assert "son mali yıl (2026-06-30) yıllık değeri yok, en son yıllık değer 2025-06-30" \
        in dyn["reasons"]["current_assets"]
    cr = _ratio(res, "current_ratio", E_Q)
    assert cr["value"] is None and cr["reason"] == "eksik veri: current_assets"
    liq = _component(compute_score(res, facts, None, dynamic=dyn), "liquidity")
    assert liq["available"] is False and liq["score"] is None
    # TTM'si olan bilanço kalemi (kısa vadeli yükümlülük) değişmedi
    assert dyn["latest"]["current_liabilities"]["value"] == 500


def test_balance_item_at_e_a_within_tolerance_still_falls_back():
    """52–53 hafta toleransı: E_A'dan 3 gün sapan yıllık bilanço değeri E_A sayılır."""
    cf = _base()
    rows = [r for r in cf["facts"]["us-gaap"]["AssetsCurrent"]["units"]["USD"]
            if r["form"] == "10-K"]
    rows[0] = {**rows[0], "end": "2026-07-03"}
    _set(cf, "AssetsCurrent", rows)
    _, dyn, _ = _pipeline(cf)
    assert dyn["latest"]["current_assets"]["value"] == 900
    assert "; yalnızca yıllık değer var" in dyn["reasons"]["current_assets"]


# --------------------------------------------------------------------------- (d) COHR benzeri skor


def test_cohr_like_total_differs_from_buggy_value_and_matches_no_indicator():
    """(d) Eski hata: FY2024 faaliyet kârı / TTM gelir TTM sütununa giriyordu. Düzeltilmiş
    toplam, faaliyet kârı etiketi hiç olmayan şirketle aynıdır ve hatalı toplamdan farklıdır."""
    facts, dyn, res = _pipeline(_cohr_like())
    fixed = compute_score(res, facts, None, dynamic=dyn)

    # Hatalı (v2-2026-11-ttm) davranışın yeniden kurgusu: eski yıllık nokta E_Q sütununa konur
    old_item = next(i for i in extract_all(_cohr_like(), years=0)["operating_income"]
                    if i["period_end"] == FY24)
    buggy_dyn = {**dyn, "latest": {**dyn["latest"], "operating_income": old_item}}
    buggy_res = compute_ratios(facts, periods=3, dynamic=buggy_dyn)
    entry = _ratio(buggy_res, "operating_margin", E_Q)
    assert entry["reason"].startswith(REASON_MIXED_BASIS)  # v2.2: bu yol da kapalı
    entry.update(value=300 / 1290, status="ok", reason=None)
    buggy = compute_score(buggy_res, facts, None, dynamic=buggy_dyn)

    ref_facts, ref_dyn, ref_res = _pipeline(_base())  # etiket hiç yok
    reference = compute_score(ref_res, ref_facts, None, dynamic=ref_dyn)

    assert fixed["total"] is not None and buggy["total"] is not None
    assert fixed["total"] != buggy["total"]
    assert fixed["total"] == reference["total"]
    assert fixed["method_version"] == "v2.2-2026-12-ttm"


# --------------------------------------------------------------------------- büyüme geri düşüşü


def test_growth_annual_fallback_ignores_stale_year():
    """Net kâr E_A'da yoksa büyüme göstergesi eski yılların YoY'una düşmez (None + neden)."""
    cf = _base()
    rows = cf["facts"]["us-gaap"]["NetIncomeLoss"]["units"]["USD"]
    _set(cf, "NetIncomeLoss", [r for r in rows
                               if r["form"] == "10-K" and r["end"] != "2026-06-30"])
    facts, dyn, res = _pipeline(cf)
    assert dyn["basis"] == "ttm"  # gelir TTM'si var
    assert dyn["latest"]["net_income"] is None
    growth = _component(compute_score(res, facts, None, dynamic=dyn), "growth")
    ni = _indicator(growth, "net_income_yoy")
    assert ni["value"] is None and ni["reason"] == "eksik veri: net_income"
    assert ni["note"] is None  # değer kullanılmadı: "yıllık YoY kullanıldı" notu verilmez
    rev = _indicator(growth, "revenue_yoy")
    assert rev["value"] == pytest.approx((1290 - 1090) / 1090)


def test_annual_basis_company_unaffected():
    """Yıllık dayanaklı şirkette (10-Q yok) reasons boş kalır; skor yolu yıllık seridir."""
    cf = load("companyfacts_full_example.json")
    annual = extract_all(cf, years=0)
    t = extract_ttm(cf, annual)
    dyn = build_dynamic(annual, t["facts"], t["reasons"])
    assert dyn["basis"] == "annual" and dyn["reasons"] == {}


def test_point_after_e_a_does_not_hide_value_at_e_a():
    """Serinin son noktası E_A'dan sonraysa E_A'daki değer yine kullanılır (NFR-06)."""
    def item(metric, end, value):
        return {"metric": metric, "period_start": None, "period_end": end, "value": value,
                "accession_no": ACC_K24, "form": "10-K", "filed": date(2026, 8, 1),
                "tag": "Test"}
    e_a = date(2026, 6, 30)
    annual = {m: [item(m, e_a, 100.0)] for m in ("revenue", "net_income", "total_assets")}
    annual["current_assets"] = [item("current_assets", e_a, 50.0),
                                item("current_assets", date(2026, 12, 31), 70.0)]
    dyn = build_dynamic(annual)
    assert dyn["annual_period"] == e_a
    assert dyn["latest"]["current_assets"]["value"] == 50.0


# --------------------------------------------------------------------------- v2.2: karışık dayanak


def _growing() -> dict:
    """Faaliyet kârı yalnızca 10-K'da (E_A = 2026-06-30: 200); gelir TTM'si var."""
    cf = _base()
    _set(cf, "OperatingIncomeLoss", [_k("2025-07-01", "2026-06-30", 200, fy=2026,
                                        accn="0000000002-26-000010", filed="2026-07-31")])
    return cf


def test_mixed_basis_ratio_not_computed_and_not_scored():
    """Yıllık faaliyet kârı (E_A) ÷ TTM gelir (E_Q) üretilmez, skora girmez (FR-06, FR-11)."""
    facts, dyn, res = _pipeline(_growing())
    assert dyn["latest"]["operating_income"]["value"] == 200
    om = _ratio(res, "operating_margin", E_Q)
    assert om["value"] is None and om["status"] == "missing"
    assert om["reason"] == REASON_MIXED_BASIS + "operating_income"
    assert _ratio(res, "operating_margin", E_A)["value"] == pytest.approx(200 / 1200)
    ind = _indicator(_component(compute_score(res, facts, None, dynamic=dyn), "profitability"),
                     "operating_margin")
    assert ind["points"] is None and ind["reason"] == om["reason"]


def test_all_annual_inputs_keep_ratio_with_note():
    """Pay ve payda ikisi de yıllıksa oran tutarlıdır: değer + note."""
    cf = _base()
    for tag in ("AssetsCurrent", "LiabilitiesCurrent"):
        rows = cf["facts"]["us-gaap"][tag]["units"]["USD"]
        _set(cf, tag, [r for r in rows if r["form"] == "10-K"])
    _, dyn, res = _pipeline(cf)
    cr = _ratio(res, "current_ratio", E_Q)
    assert cr["value"] == pytest.approx(dyn["latest"]["current_assets"]["value"]
                                        / dyn["latest"]["current_liabilities"]["value"])
    assert cr["note"] == NOTE_MIXED_BASIS + "current_assets, current_liabilities"


def test_loss_rule_needs_cash_flow_of_same_period():
    """Net kâr TTM ≤ 0 iken yıllık (E_A) nakit akışının işareti puan vermez."""
    facts, dyn, res = _pipeline(_base())
    loss = {**dyn["latest"]["net_income"], "value": -10.0}
    dyn2 = {**dyn, "latest": {**dyn["latest"], "net_income": loss}}
    score = compute_score(compute_ratios(facts, periods=3, dynamic=dyn2), facts, None,
                          dynamic=dyn2)
    ind = _indicator(_component(score, "cash_quality"), "ocf_to_net_income")
    assert ind["points"] is None
    assert ind["reason"] == REASON_MIXED_BASIS + "operating_cash_flow"


def test_gross_profit_component_carries_restatement_flag():
    """Türetilmiş brüt kârın bileşeni, alt parçası düzenlenmişse restated: true taşır (NFR-06)."""
    from finsight.xbrl import _component as ttm_component

    item = {"metric": "revenue", "tag": "Revenues", "accession_no": "a", "form": "10-Q",
            "period_end": E_Q, "value": 1.0,
            "derived_from": [{"restated": True, "original_value": 2.0}, {"restated": False}]}
    assert ttm_component(item)["restated"] is True
    assert ttm_component({**item, "derived_from": []})["restated"] is False
