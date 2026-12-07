// Finansallar sekmesinin dönem sütunları (FR-04, NFR-07). Saf yardımcı (React içe aktarmaz;
// `npm test` ile sınanır).
//
// v1.16: /facts bağlam kalemlerini de (share_repurchases, dividends_paid, interest_expense) döndürür.
// Bu kalemler tabloda / grafiklerde gösterilmez ve dönemleri temel kalemlerden eski olabilir (ör.
// faiz gideri 2020–2023). Sütunlar tüm kalemlerin birleşiminden kurulursa yalnızca bu kalemlerden
// gelen dönemler boş sütun olur. Bu yüzden dönemler yalnızca gösterilen kalemlerden kurulur.

interface MetricLike {
  metric: string;
  values: Array<{ period_end: string }>;
  latest?: { period_end: string } | null;
}

/**
 * Gösterilen kalemlerin (`shown`) yıllık dönemleri (artan sıra, tekrarsız) ve yıllık son dönemden
 * sonraki en son nokta (TTM / son çeyrek bilançosu) dönemi. Gösterilmeyen kalemler yok sayılır.
 */
export function displayPeriods(
  metrics: MetricLike[] | null | undefined,
  shown: Iterable<string>,
): { periods: string[]; latestPeriod: string | null } {
  const keys = new Set(shown);
  const list = (metrics ?? []).filter((m) => m && keys.has(m.metric));
  const periods = Array.from(
    new Set(list.flatMap((m) => (Array.isArray(m.values) ? m.values : []).map((v) => v.period_end))),
  )
    .filter((p): p is string => typeof p === "string" && p !== "")
    .sort();
  const lastAnnual = periods[periods.length - 1] ?? "";
  const latestPeriod =
    list.map((m) => m.latest?.period_end).find((p): p is string => !!p && p > lastAnnual) ?? null;
  return { periods, latestPeriod };
}
