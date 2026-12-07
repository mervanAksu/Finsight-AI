// Sermaye yapısı bağlam katmanı (api-contract v1.16; ön kayıt docs/dogrulama-plani-baglam.md §3–§4;
// FR-11, NFR-06, NFR-07, NFR-11). Üç gösterge yalnızca kaldıraç sonucunu yorumlamaya yardım eder;
// skoru değiştirmez.
//
// Bu modül saf yardımcılardır (React, i18n ve format.ts içe aktarmaz; `npm test` ile doğrudan
// sınanır). Hangi göstergenin hangi sırayla, hangi eşik ve karşılaştırmayla gösterileceğini, değer
// biçimini ve "değerlendirilemedi" nedeninin türünü belirler. Metinler `i18n.ts` içindedir.

/** Yalnızca bu modülün okuduğu alanlar (types.CapitalContext ile uyumlu). */
export interface ContextIndicatorLike {
  key: string;
  value: number | null;
  unit?: string;
  reason?: string | null;
  years?: string[] | null;
  inputs?: Record<string, unknown> | null;
}
export interface CapitalContextLike {
  as_of_period?: string | null;
  cumulative_net_income_3y?: number | null;
  indicators?: ContextIndicatorLike[] | null;
  thresholds?: Record<string, number | null | undefined> | null;
}
export interface CheckLike {
  code: string;
  status: string;
  reason?: string | null;
}

export type ContextKey = "equity_to_assets" | "shareholder_distributions_3y_to_equity" | "interest_coverage";
export type Comparator = "lt" | "gt" | "gte";
export type ContextUnit = "ratio" | "times";

export const CAPITAL_CHECK_CODE = "capital_return_low_equity";

/** Gösterim sırası (sözleşmedeki arayüz listesiyle aynı). */
export const CONTEXT_ORDER: readonly ContextKey[] = [
  "equity_to_assets",
  "shareholder_distributions_3y_to_equity",
  "interest_coverage",
];

/** Gösterge → eşik anahtarı, karşılaştırma ve birim (ön kayıt §4, K1–K3). */
const SPEC: Record<ContextKey, { threshold: string; cmp: Comparator; unit: ContextUnit; fallback: number }> = {
  // K1: 0 < özkaynak/varlık < Q20
  equity_to_assets: { threshold: "equity_to_assets_q20", cmp: "lt", unit: "ratio", fallback: 0.276 },
  // K2: 3 yıllık dağıtım / özkaynak > 1,0
  shareholder_distributions_3y_to_equity: { threshold: "distributions_to_equity", cmp: "gt", unit: "times", fallback: 1.0 },
  // K3: faiz karşılama ≥ 8,5
  interest_coverage: { threshold: "interest_coverage", cmp: "gte", unit: "times", fallback: 8.5 },
};

/** Kanıt girdisinin gösterimi: dizide toplam yalnızca bütün yıllar biliniyorsa (eksik yıl 0 değildir). */
export interface InputItem {
  key: string;
  /** Tek değer veya bütün yıllar biliniyorsa toplam; aksi halde null. */
  value: number | null;
  /** Yıl başına değerler (yalnızca dizi girdide). */
  perYear: Array<number | null> | null;
  /** XBRL geçmişinde hiç raporlanmamış, pencere boyunca 0 sayılmış kalem (`inputs.not_reported`). */
  notReported: boolean;
}

export interface ContextRow {
  key: ContextKey;
  value: number | null;
  unit: ContextUnit;
  reason: string | null;
  threshold: number;
  cmp: Comparator;
  /**
   * Koşul sağlanıyor mu? Değer yoksa null. Dağıtım satırında K2'nin iki şartı birlikte: oran > eşik
   * VE son 3 yılın toplam net kârı > 0; net kâr bilinmiyorsa (ve oran eşiği aşıyorsa) null.
   */
  meets: boolean | null;
  /** Yalnızca dağıtım satırı: 3 yıllık net kâr şartı (K2'nin ikinci şartı). Diğer satırlarda null. */
  netIncome: "positive" | "not_positive" | "unknown" | null;
  years: string[];
  inputs: InputItem[];
}

const finite = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

function meetsCondition(key: ContextKey, value: number, threshold: number): boolean {
  switch (SPEC[key].cmp) {
    case "lt":
      // K1 ayrıca özkaynak > 0 ister (≤ 0 durumu negative_equity_profitable kontrolündedir).
      return key === "equity_to_assets" ? value > 0 && value < threshold : value < threshold;
    case "gt":
      return value > threshold;
    case "gte":
      return value >= threshold;
  }
}

function inputItems(inputs: Record<string, unknown> | null | undefined): InputItem[] {
  if (!inputs || typeof inputs !== "object") return [];
  const nr = inputs.not_reported;
  const notReported = new Set(Array.isArray(nr) ? nr.filter((k): k is string => typeof k === "string") : []);
  const out: InputItem[] = [];
  for (const [key, raw] of Object.entries(inputs)) {
    if (key === "not_reported") continue; // işaret listesi; girdi değil
    if (notReported.has(key)) {
      out.push({ key, value: null, perYear: null, notReported: true });
    } else if (Array.isArray(raw)) {
      const perYear = raw.map((v) => (finite(v) ? v : null));
      const total = perYear.length > 0 && perYear.every((v) => v !== null)
        ? perYear.reduce<number>((s, v) => s + (v as number), 0)
        : null;
      out.push({ key, value: total, perYear, notReported: false });
    } else if (raw === null || finite(raw)) {
      out.push({ key, value: raw, perYear: null, notReported: false });
    }
    // Tanımsız yapı (nesne, metin): gösterilmez.
  }
  return out;
}

/** Bilinen üç gösterge, sabit sırayla. Bilinmeyen anahtar gösterilmez; eksik gösterge "hesaplanamadı" olur. */
export function contextRows(ctx: CapitalContextLike | null | undefined): ContextRow[] {
  if (!ctx) return [];
  const list = Array.isArray(ctx.indicators) ? ctx.indicators : [];
  const thresholds = ctx.thresholds ?? {};
  return CONTEXT_ORDER.map((key) => {
    const spec = SPEC[key];
    const ind = list.find((i) => i && i.key === key);
    const t = thresholds[spec.threshold];
    const threshold = finite(t) ? t : spec.fallback;
    const value = ind && finite(ind.value) ? ind.value : null;
    let meets = value === null ? null : meetsCondition(key, value, threshold);
    let netIncome: ContextRow["netIncome"] = null;
    if (key === "shareholder_distributions_3y_to_equity") {
      const ni = ctx.cumulative_net_income_3y;
      netIncome = !finite(ni) ? "unknown" : ni > 0 ? "positive" : "not_positive";
      // Oran eşiği aşmıyorsa koşul zaten sağlanmaz; aşıyorsa net kâr şartı belirleyicidir.
      if (meets === true) meets = netIncome === "positive" ? true : netIncome === "unknown" ? null : false;
    }
    return {
      key,
      value,
      unit: spec.unit,
      reason: value === null ? (ind?.reason ?? null) : null,
      threshold,
      cmp: spec.cmp,
      meets,
      netIncome,
      years: Array.isArray(ind?.years) ? ind!.years!.filter((y): y is string => typeof y === "string") : [],
      inputs: inputItems(ind?.inputs),
    };
  });
}

/** Bağlam bölümü gösterilir mi? Eski kayıtta (`context` yok) gösterilmez. */
export function hasContext(ctx: CapitalContextLike | null | undefined): boolean {
  return !!ctx && Array.isArray(ctx.indicators);
}

export type NotEvaluatedCause = "missing_inputs" | "nonpositive_equity" | "financial_sector";

/**
 * `capital_return_low_equity` değerlendirilemediyse gösterilecek not. Sözleşme v1.16: sunucu nedeni
 * `checks[].reason` alanında yollar (Türkçe, kapalı küme); arayüz onu okur. Alan yoksa (sunucunun
 * eski bir ara sürümü) neden göstergelerden türetilir (yedek). Değerlendirildiyse null.
 */
export function capitalCheckNote(
  ctx: CapitalContextLike | null | undefined,
  checks: CheckLike[] | null | undefined,
): { kind: "server"; reason: string } | { kind: "derived"; cause: NotEvaluatedCause } | null {
  const check = (checks ?? []).find((c) => c.code === CAPITAL_CHECK_CODE);
  if (!check || check.status !== "not_evaluated") return null;
  if (typeof check.reason === "string" && check.reason.trim()) return { kind: "server", reason: check.reason };
  const cause = notEvaluatedCause(ctx, checks);
  return cause ? { kind: "derived", cause } : null;
}

/**
 * YEDEK: `checks[].reason` yoksa (v1.16 öncesi ara sunucu) `capital_return_low_equity` neden
 * değerlendirilemediğinin türü. Sıra backend `capital_context.evaluate_check` ile aynıdır:
 * K0 finansal sektör → özkaynak ≤ 0 → girdi eksik. Arayüz SIC'i görmez; finansal sektör yalnızca
 * `financial_sector` kontrolü tetiklenmişse (SIC 6000–6799) kesin bilinir. Özkaynak > 0 ve bütün
 * girdiler varken değerlendirilemediyse kalan tek kapsam nedeni finansal sektördür (SIC 6800–6999).
 * Kontrol değerlendirilmişse (veya listede yoksa) null.
 */
export function notEvaluatedCause(
  ctx: CapitalContextLike | null | undefined,
  checks: CheckLike[] | null | undefined,
): NotEvaluatedCause | null {
  const list = checks ?? [];
  const check = list.find((c) => c.code === CAPITAL_CHECK_CODE);
  if (!check || check.status !== "not_evaluated") return null;
  if (list.some((c) => c.code === "financial_sector" && c.status === "triggered")) return "financial_sector";
  const indicators = Array.isArray(ctx?.indicators) ? ctx!.indicators! : [];
  const eqInd = indicators.find((i) => i && i.key === "equity_to_assets");
  const eqInput = eqInd?.inputs && typeof eqInd.inputs === "object" ? (eqInd.inputs as Record<string, unknown>).stockholders_equity : null;
  const equity = finite(eqInput) ? eqInput : eqInd && finite(eqInd.value) ? eqInd.value : null;
  if (equity !== null && equity <= 0) return "nonpositive_equity";
  const rows = contextRows(ctx);
  if (rows.length === 0 || rows.some((r) => r.value === null) || !finite(ctx?.cumulative_net_income_3y)) {
    return "missing_inputs";
  }
  return "financial_sector";
}

/** Kapsam dışı nedenler (veri eksikliği değil; açıklamada ayrı sayılır). Backend OUT_OF_SCOPE_REASONS. */
export const OUT_OF_SCOPE_REASONS: ReadonlySet<string> = new Set([
  "finansal sektörde değerlendirilmez",
  "özkaynak negatif veya sıfır; oran anlamlı değil",
]);

/** Kontrol listesi başlığı sayıları: toplam, tetiklenen, veri eksikliği, kapsam dışı. */
export function checklistCounts(checks: Array<{ status: string; reason?: string | null }> | null | undefined): {
  n: number;
  k: number;
  s: number;
  o: number;
} {
  const list = checks ?? [];
  const { lackOfData, outOfScope } = countNotEvaluated(list);
  return { n: list.length, k: list.filter((c) => c.status === "triggered").length, s: lackOfData, o: outOfScope };
}

/** Değerlendirilemeyen kontrolleri ikiye ayırır: veri eksikliği ve kapsam dışı (`reason` ile). */
export function countNotEvaluated(checks: Array<{ status: string; reason?: string | null }> | null | undefined): { lackOfData: number; outOfScope: number } {
  let lackOfData = 0;
  let outOfScope = 0;
  for (const c of checks ?? []) {
    if (c.status !== "not_evaluated") continue;
    if (typeof c.reason === "string" && OUT_OF_SCOPE_REASONS.has(c.reason.trim())) outOfScope++;
    else lackOfData++;
  }
  return { lackOfData, outOfScope };
}

// ---- Biçim (tr-TR / en-US; format.ts ile aynı yerel ayar kuralları) ----
function nf(lang: string, opts: Intl.NumberFormatOptions): Intl.NumberFormat {
  return new Intl.NumberFormat(lang === "en" ? "en-US" : "tr-TR", opts);
}

function formatAt(value: number, unit: ContextUnit, lang: string, digits: number): string {
  if (unit === "ratio") {
    return nf(lang, { style: "percent", minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value);
  }
  return `${nf(lang, { minimumFractionDigits: digits, maximumFractionDigits: digits }).format(value)}x`;
}

/** Eşik: oran 1 ondalıklı yüzde (%27,6), kat 1 ondalıklı "x" (8,5x · 1,0x). */
export function formatThreshold(value: number, unit: ContextUnit, lang: string): string {
  return formatAt(value, unit, lang, 1);
}

/**
 * Gösterge değeri: oran 1 ondalıklı yüzde; kat 10'un altında 2, üstünde 1 ondalık. Yuvarlanmış değer
 * eşikle aynı görünüyorsa ama değer eşik değilse (ör. 0,2755 → "%27,6" iken eşik %27,6) ondalık
 * artırılır; böylece "eşiğin altında" sonucu ekranda eşitmiş gibi görünmez. Değer yoksa "—".
 */
export function formatContextValue(
  value: number | null | undefined,
  unit: ContextUnit,
  lang: string,
  threshold?: number | null,
): string {
  if (!finite(value)) return "—";
  let digits = unit === "ratio" ? 1 : Math.abs(value) < 10 ? 2 : 1;
  if (finite(threshold) && value !== threshold) {
    while (digits < 4 && formatAt(value, unit, lang, digits) === formatAt(threshold, unit, lang, digits)) digits++;
  }
  return formatAt(value, unit, lang, digits);
}

/** Karşılaştırma işareti (dil bağımsız). */
export function comparatorSymbol(cmp: Comparator): string {
  return cmp === "lt" ? "<" : cmp === "gt" ? ">" : "≥";
}

/** Yıl etiketi: "2025-09-27" → "2025". */
export function yearOf(iso: string): string {
  return /^\d{4}/.test(iso) ? iso.slice(0, 4) : iso;
}
