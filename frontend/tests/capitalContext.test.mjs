// capitalContext.ts birim testleri (api-contract v1.16, "Sermaye yapısı bağlam katmanı";
// ön kayıt docs/dogrulama-plani-baglam.md §3–§4; FR-11, NFR-07, NFR-11).
// Çalıştırma: cd frontend && npm test
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  CAPITAL_CHECK_CODE,
  CONTEXT_ORDER,
  comparatorSymbol,
  contextRows,
  formatContextValue,
  formatThreshold,
  hasContext,
  notEvaluatedCause,
  yearOf,
} from "../src/lib/capitalContext.ts";

const THRESHOLDS = { equity_to_assets_q20: 0.276, distributions_to_equity: 1.0, interest_coverage: 8.5 };
const ctx = (eta, dist, cov, over = {}) => ({
  as_of_period: "2025-09-27",
  indicators: [
    { key: "interest_coverage", value: cov, unit: "times", reason: cov === null ? "faiz gideri yok veya raporlanmadı" : null,
      inputs: { operating_income: 1.2e11, interest_expense: cov === null ? null : 3.6e9 } },
    { key: "equity_to_assets", value: eta, unit: "ratio", reason: null,
      inputs: { stockholders_equity: 7.4e10, total_assets: 3.6e11 } },
    { key: "shareholder_distributions_3y_to_equity", value: dist, unit: "times", reason: null,
      years: ["2023-09-30", "2024-09-28", "2025-09-27"],
      inputs: { share_repurchases: [7.7e10, 9.5e10, 9.0e10], dividends_paid: [1.5e10, null, 1.5e10] } },
  ],
  thresholds: THRESHOLDS,
  cumulative_net_income_3y: 2.9e11,
  sources: [],
  ...over,
});
const checks = (status) => [
  { code: "financial_sector", status: "clear" },
  { code: CAPITAL_CHECK_CODE, status },
];

test("satırlar sözleşmedeki sabit sırada; eşik ve karşılaştırma ön kayıttan", () => {
  const rows = contextRows(ctx(0.214, 3.92, 33.1));
  assert.deepEqual(rows.map((r) => r.key), [...CONTEXT_ORDER]);
  assert.deepEqual(rows.map((r) => [r.threshold, r.cmp, r.unit]), [
    [0.276, "lt", "ratio"],
    [1.0, "gt", "times"],
    [8.5, "gte", "times"],
  ]);
  assert.deepEqual(rows.map((r) => r.meets), [true, true, true]);
});

test("koşul sınırları: Q20 tam sınırda sağlanmaz, dağıtım 1,0 sağlanmaz, karşılama 8,5 sağlanır", () => {
  const rows = contextRows(ctx(0.276, 1.0, 8.5));
  assert.deepEqual(rows.map((r) => r.meets), [false, false, true]);
  const below = contextRows(ctx(0.2759, 1.0001, 8.4999));
  assert.deepEqual(below.map((r) => r.meets), [true, true, false]);
});

test("özkaynak/varlık ≤ 0 düşük özkaynak koşulunu sağlamaz (negative_equity_profitable kapsamı)", () => {
  assert.equal(contextRows(ctx(0, 2, 10))[0].meets, false);
  assert.equal(contextRows(ctx(-0.05, 2, 10))[0].meets, false);
});

test("değer yoksa meets null ve neden korunur; 'sonsuz' yazılmaz", () => {
  const row = contextRows(ctx(0.2, 2, null))[2];
  assert.equal(row.value, null);
  assert.equal(row.meets, null);
  assert.equal(row.reason, "faiz gideri yok veya raporlanmadı");
  assert.equal(formatContextValue(null, "times", "tr"), "—");
  assert.equal(formatContextValue(Infinity, "times", "tr"), "—");
});

test("eksik gösterge 'hesaplanamadı' satırı olur; bilinmeyen anahtar gösterilmez", () => {
  const rows = contextRows({ as_of_period: null, thresholds: null,
    indicators: [{ key: "something_else", value: 1, unit: "times", reason: null }] });
  assert.equal(rows.length, 3);
  assert.ok(rows.every((r) => r.value === null && r.meets === null));
  // Sunucu eşik yollamazsa ön kayıttaki eşikler kullanılır.
  assert.deepEqual(rows.map((r) => r.threshold), [0.276, 1.0, 8.5]);
});

test("girdiler: eksik yıl null kalır, toplam yalnızca bütün yıllar biliniyorsa", () => {
  const row = contextRows(ctx(0.2, 2, 10))[1];
  const buy = row.inputs.find((i) => i.key === "share_repurchases");
  const div = row.inputs.find((i) => i.key === "dividends_paid");
  assert.equal(buy.value, 7.7e10 + 9.5e10 + 9.0e10);
  assert.deepEqual(div.perYear, [1.5e10, null, 1.5e10]);
  assert.equal(div.value, null); // eksik yıl 0 sayılmaz
  assert.deepEqual(row.years.map(yearOf), ["2023", "2024", "2025"]);
});

test("eski kayıt: context yoksa bölüm gösterilmez", () => {
  assert.equal(hasContext(undefined), false);
  assert.equal(hasContext(null), false);
  assert.equal(hasContext({ indicators: null }), false);
  assert.equal(hasContext(ctx(0.2, 2, 10)), true);
  assert.deepEqual(contextRows(undefined), []);
});

test("yedek neden sırası backend ile aynı: finansal sektör → özkaynak ≤ 0 → girdi eksik", () => {
  assert.equal(notEvaluatedCause(ctx(0.2, 2, null), checks("not_evaluated")), "missing_inputs");
  // 3 yıllık net kâr eksikse de girdi eksik sayılır (backend: "veri yok").
  assert.equal(notEvaluatedCause(ctx(0.2, 2, 10, { cumulative_net_income_3y: null }), checks("not_evaluated")), "missing_inputs");
  // Bütün girdiler var, özkaynak > 0: kalan tek kapsam nedeni finansal sektör (SIC 6800–6999).
  assert.equal(notEvaluatedCause(ctx(0.2, 2, 10), checks("not_evaluated")), "financial_sector");
  // financial_sector kontrolü tetiklenmişse (SIC 6000–6799) girdi eksik olsa bile önce o.
  assert.equal(
    notEvaluatedCause(ctx(0.2, 2, null), [{ code: "financial_sector", status: "triggered" }, { code: CAPITAL_CHECK_CODE, status: "not_evaluated" }]),
    "financial_sector",
  );
  assert.equal(notEvaluatedCause(undefined, checks("not_evaluated")), "missing_inputs");
  // Değerlendirildiyse veya kontrol listede yoksa neden yok.
  assert.equal(notEvaluatedCause(ctx(0.2, 2, null), checks("triggered")), null);
  assert.equal(notEvaluatedCause(ctx(0.2, 2, null), checks("clear")), null);
  assert.equal(notEvaluatedCause(ctx(0.2, 2, null), [{ code: "near_band_edge", status: "clear" }]), null);
  assert.equal(notEvaluatedCause(ctx(0.2, 2, null), undefined), null);
});

test("biçim: oran yüzde, kat 'x'; Türkçe ve İngilizce yerel ayar", () => {
  assert.equal(formatContextValue(0.214, "ratio", "tr"), "%21,4");
  assert.equal(formatContextValue(0.214, "ratio", "en"), "21.4%");
  assert.equal(formatContextValue(3.92, "times", "tr"), "3,92x");
  assert.equal(formatContextValue(33.1, "times", "en"), "33.1x");
  assert.equal(formatThreshold(0.276, "ratio", "tr"), "%27,6");
  assert.equal(formatThreshold(8.5, "times", "tr"), "8,5x");
  assert.equal(formatThreshold(1, "times", "en"), "1.0x");
  assert.deepEqual(["lt", "gt", "gte"].map(comparatorSymbol), ["<", ">", "≥"]);
});

test("biçim: eşiğe yuvarlanıp eşit görünen değer daha hassas yazılır", () => {
  // 0,2755 → "%27,6" eşikle aynı görünürdü; koşul sağlandığı halde eşit sanılmasın.
  assert.equal(formatContextValue(0.2755, "ratio", "tr", 0.276), "%27,55");
  assert.equal(formatContextValue(0.276, "ratio", "tr", 0.276), "%27,6");
  assert.equal(formatContextValue(1.004, "times", "tr", 1.0), "1,004x");
  assert.equal(formatContextValue(1.04, "times", "tr", 1.0), "1,04x");
});

test("i18n: kontrol etiketi, bağlam başlıkları ve dipnot TR + EN; sayı sabit yazılmaz", () => {
  const src = readFileSync(new URL("../src/i18n.ts", import.meta.url), "utf8");
  for (const s of [
    "Düşük özkaynak hissedar dağıtımından mı?",
    "Is low equity due to shareholder payouts?",
    "Sermaye yapısı bağlamı",
    "Capital structure context",
    "Bu göstergeler skoru değiştirmez; yalnızca kaldıraç sonucunu yorumlamaya yardım eder.",
    "Varlıkların ne kadarının özkaynakla finanse edildiği.",
    "Son üç yılda hisse geri alımı ve temettüyle dağıtılan tutarın bugünkü özkaynağa oranı.",
    "Faaliyet kârının faiz giderini kaç kez karşıladığı.",
    "yeni kalemler için veriler yeniden çekilmeli",
  ]) {
    assert.ok(src.includes(s), s);
  }
  // Kontrol sayısı metinde sabit değil, değişkenle ({n}) gelir.
  assert.ok(!/\b1[01] kontrol/.test(src));
  assert.ok(!/\b(?:ten|eleven|1[01]) checks\b/.test(src));
  // Teknik ayrıntılarda dosya yolu yok.
  const tech = src.match(/"ctx\.techThresholds":\s*"([^"]+)"/g) ?? [];
  assert.equal(tech.length, 2);
  for (const t of tech) assert.ok(!/docs\/|\.md\b/.test(t), t);
});

test("v1.16 ek: değerlendirilemedi nedeni önce checks[].reason'dan okunur; yoksa türetilir", async () => {
  const { capitalCheckNote } = await import("../src/lib/capitalContext.ts");
  const withReason = [{ code: CAPITAL_CHECK_CODE, status: "not_evaluated", reason: "finansal sektörde değerlendirilmez" }];
  // Göstergeler eksik olsa bile sunucu nedeni esastır (tahmin edilmez).
  assert.deepEqual(capitalCheckNote(ctx(0.2, 2, null), withReason), { kind: "server", reason: "finansal sektörde değerlendirilmez" });
  // reason yok / boş → yedek türetme
  assert.deepEqual(capitalCheckNote(ctx(0.2, 2, null), checks("not_evaluated")), { kind: "derived", cause: "missing_inputs" });
  assert.deepEqual(
    capitalCheckNote(ctx(0.2, 2, 10), [{ code: CAPITAL_CHECK_CODE, status: "not_evaluated", reason: "  " }]),
    { kind: "derived", cause: "financial_sector" },
  );
  assert.equal(capitalCheckNote(ctx(0.2, 2, 10), [{ code: CAPITAL_CHECK_CODE, status: "clear", reason: "x" }]), null);
});

test("v1.16 ek: inputs.not_reported girdi değildir; işaretli kalem 'raporlanmamış' olur", () => {
  const c = ctx(0.2, 2, 10);
  c.indicators[2].inputs = { share_repurchases: [1e9, 2e9, 3e9], dividends_paid: [0, 0, 0], not_reported: ["dividends_paid"] };
  const row = contextRows(c)[1];
  assert.deepEqual(row.inputs.map((i) => i.key), ["share_repurchases", "dividends_paid"]);
  const div = row.inputs.find((i) => i.key === "dividends_paid");
  assert.equal(div.notReported, true);
  assert.equal(div.value, null);
  assert.equal(row.inputs[0].notReported, false);
  assert.equal(row.inputs[0].value, 6e9);
});

test("v1.16 ek: kapalı küme neden metinlerinin EN karşılığı var", () => {
  const src = readFileSync(new URL("../src/i18n.ts", import.meta.url), "utf8");
  for (const s of [
    "veri yok",
    "yeni kalemler için veriler yeniden çekilmeli",
    "faiz gideri yok veya raporlanmadı",
    "finansal sektörde değerlendirilmez",
    "özkaynak negatif veya sıfır; oran anlamlı değil",
    "toplam varlık sıfır veya negatif; oran anlamlı değil",
    "sektör kodu (SIC) yok",
  ]) {
    assert.ok(src.includes(`"${s}": "`), s); // SERVER_TEXT_EN anahtarı (TR) → EN değeri
  }
  assert.ok(src.includes("raporlanmamış (0 sayıldı)") && src.includes("not reported (counted as 0)"));
});


test("yedek neden: gerçekçi özkaynak ≤ 0 girdisi (dağıtım null) → nonpositive_equity, missing_inputs değil", () => {
  // Backend özkaynak ≤ 0 iken dağıtımı null + "özkaynak negatif veya sıfır…" ile döndürür;
  // özkaynak/varlık değeri negatif hesaplanır.
  const c = ctx(-0.035, null, 12, {});
  c.indicators[1].inputs = { stockholders_equity: -1.2e9, total_assets: 3.4e10 };
  c.indicators[2].reason = "özkaynak negatif veya sıfır; oran anlamlı değil";
  assert.equal(notEvaluatedCause(c, checks("not_evaluated")), "nonpositive_equity");
  // Değer null ama girdi negatif → yine özkaynak nedeni
  c.indicators[1].value = null;
  assert.equal(notEvaluatedCause(c, checks("not_evaluated")), "nonpositive_equity");
});

test("K2 dağıtım satırı: oran > 1,0 VE 3 yıllık net kâr > 0 birlikte", () => {
  const row = (dist, ni) => contextRows(ctx(0.2, dist, 10, { cumulative_net_income_3y: ni }))[1];
  assert.equal(row(2, 1e9).meets, true);
  assert.equal(row(2, 1e9).netIncome, "positive");
  assert.equal(row(2, 0).meets, false); // net kâr ≤ 0 → sağlanmaz
  assert.equal(row(2, -5e8).netIncome, "not_positive");
  assert.equal(row(2, null).meets, null); // net kâr bilinmiyor → belirsiz
  assert.equal(row(2, null).netIncome, "unknown");
  assert.equal(row(0.5, null).meets, false); // oran eşiği aşmıyorsa net kâr fark etmez
  assert.equal(row(0.5, 1e9).meets, false);
  // Diğer satırlarda netIncome yok
  assert.equal(contextRows(ctx(0.2, 2, 10))[0].netIncome, null);
});

test("v1.16 ek: değerlendirilemeyenler veri eksikliği ve kapsam dışı olarak ayrı sayılır", async () => {
  const { countNotEvaluated, OUT_OF_SCOPE_REASONS } = await import("../src/lib/capitalContext.ts");
  const list = [
    { code: "large_asset_change", status: "not_evaluated" },
    { code: "near_band_edge", status: "clear" },
    { code: CAPITAL_CHECK_CODE, status: "not_evaluated", reason: "finansal sektörde değerlendirilmez" },
  ];
  assert.deepEqual(countNotEvaluated(list), { lackOfData: 1, outOfScope: 1 });
  list[2].reason = "özkaynak negatif veya sıfır; oran anlamlı değil";
  assert.deepEqual(countNotEvaluated(list), { lackOfData: 1, outOfScope: 1 });
  list[2].reason = "yeni kalemler için veriler yeniden çekilmeli";
  assert.deepEqual(countNotEvaluated(list), { lackOfData: 2, outOfScope: 0 });
  assert.deepEqual(countNotEvaluated(undefined), { lackOfData: 0, outOfScope: 0 });
  assert.equal(OUT_OF_SCOPE_REASONS.size, 2);
  // EN açıklama ve kart metinleri kapsam dışını ayrı cümleyle yazar.
  const src = readFileSync(new URL("../src/i18n.ts", import.meta.url), "utf8");
  assert.ok(src.includes("out of scope (financial sector or zero / negative equity)"));
  assert.ok(src.includes("kontrol kapsam dışı olduğu için uygulanmadı"));
  assert.ok(src.includes("Bilgi uyarısıdır; kararlılık ve kapsam seviyesini etkilemez."));
  assert.ok(src.includes("Informational caveat; it does not change the stability and coverage level."));
  // Teknik ayrıntılarda eşikler sabit yazılmaz, değişkenle gelir.
  for (const m of src.match(/"ctx\.techThresholds":\s*"[^"]+"/g)) {
    assert.ok(m.includes("{cov}") && m.includes("{eta}") && m.includes("{dist}"), m);
  }
});

test("kontrol listesi başlığı: kapsam dışı 'değerlendirilemedi'den ayrı sayılır (TR/EN)", async () => {
  const { checklistCounts } = await import("../src/lib/capitalContext.ts");
  const list = [
    { code: "financial_sector", status: "triggered" },
    { code: "large_asset_change", status: "not_evaluated" },
    { code: "near_band_edge", status: "clear" },
    { code: CAPITAL_CHECK_CODE, status: "not_evaluated", reason: "finansal sektörde değerlendirilmez" },
  ];
  assert.deepEqual(checklistCounts(list), { n: 4, k: 1, s: 1, o: 1 });
  list[3].reason = "sektör kodu (SIC) yok"; // veri eksikliği gibi sayılır (kapsam dışı değil)
  assert.deepEqual(checklistCounts(list), { n: 4, k: 1, s: 2, o: 0 });
  assert.deepEqual(checklistCounts(undefined), { n: 0, k: 0, s: 0, o: 0 });
  const src = readFileSync(new URL("../src/i18n.ts", import.meta.url), "utf8");
  assert.ok(src.includes("{s} değerlendirilemedi, {o} kapsam dışı)"));
  assert.ok(src.includes("{s} not evaluated, {o} out of scope)"));
});
