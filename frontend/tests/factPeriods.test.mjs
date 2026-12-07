// factPeriods.ts birim testleri (v1.16: bağlam kalemleri Finansallar'da boş sütun açmaz; FR-04).
// Çalıştırma: cd frontend && npm test
import { test } from "node:test";
import assert from "node:assert/strict";
import { displayPeriods } from "../src/lib/factPeriods.ts";

const m = (metric, ends, latest = null) => ({
  metric,
  values: ends.map((period_end) => ({ period_end })),
  latest: latest ? { period_end: latest } : null,
});
const SHOWN = ["revenue", "net_income", "total_assets"];

test("gösterilmeyen bağlam kalemlerinin eski dönemleri sütun olmaz (AAPL faiz 2020–2023 örneği)", () => {
  const metrics = [
    m("revenue", ["2023-09-30", "2024-09-28", "2025-09-27"], "2026-06-28"),
    m("total_assets", ["2023-09-30", "2024-09-28", "2025-09-27"]),
    m("interest_expense", ["2020-09-26", "2021-09-25", "2022-09-24", "2023-09-30"]),
    m("share_repurchases", ["2019-09-28", "2025-09-27"]),
  ];
  const r = displayPeriods(metrics, SHOWN);
  assert.deepEqual(r.periods, ["2023-09-30", "2024-09-28", "2025-09-27"]);
  assert.equal(r.latestPeriod, "2026-06-28");
});

test("en son nokta yalnızca gösterilen kalemden ve yıllık son dönemden sonraysa", () => {
  const metrics = [
    m("revenue", ["2024-12-31", "2025-12-31"], "2025-12-31"), // TTM yok (yıllıkla aynı)
    m("dividends_paid", ["2024-12-31"], "2026-09-30"), // gösterilmiyor → yok sayılır
  ];
  assert.equal(displayPeriods(metrics, SHOWN).latestPeriod, null);
});

test("sıralı, tekrarsız; boş / eksik girdi", () => {
  const metrics = [m("net_income", ["2025-12-31", "2024-12-31"]), m("revenue", ["2024-12-31", ""])];
  assert.deepEqual(displayPeriods(metrics, SHOWN).periods, ["2024-12-31", "2025-12-31"]);
  assert.deepEqual(displayPeriods(undefined, SHOWN), { periods: [], latestPeriod: null });
  assert.deepEqual(displayPeriods([m("interest_expense", ["2020-01-01"])], SHOWN), { periods: [], latestPeriod: null });
});
