// Yabancı özel ihraççı (foreign private issuer) sonucu (api-contract v1.14; FR-01, FR-02, NFR-11).
// 20-F / 40-F / 6-K veren şirketler FinSight'ın kapsamı dışındadır. Sunucu işi
// `error_code: "foreign_filer"` + `error_info` ile bitirir; arayüz açıklamayı kendi çevrilmiş
// metniyle `error_info`'dan kurar ve sunucunun `error` metnini göstermez.
//
// Bu modül saf yardımcılardır (React ve i18n içe aktarmaz; `npm test` ile doğrudan sınanır).
// Metinlerin kendisi `i18n.ts` içindedir; burada yalnızca hangi anahtarın hangi değişkenlerle
// kullanılacağı belirlenir.

/** `/jobs/{id}.error_info` (yalnızca `error_code = "foreign_filer"` iken dolu). */
export interface ForeignFilerInfo {
  cik: string;
  /** SEC adı vermezse null (sözleşme v1.14); gösterimde ticker'a, o da yoksa genel ifadeye düşülür. */
  name: string | null;
  annual_form: "20-F" | "40-F" | null;
  forms: string[];
}

/** Yalnızca bu modülün okuduğu iş alanları (types.Job ile uyumlu). */
interface JobLike {
  status?: string;
  error_code?: string | null;
  error_info?: unknown;
}

export const FOREIGN_FILER_CODE = "foreign_filer";
const CIK_RE = /^\d{1,10}$/;

/**
 * İş yabancı özel ihraççı sonucuyla bittiyse doğrulanmış `error_info`, değilse null.
 * Tespit `error_code` + geçerli CIK'e dayanır; ad zorunlu değildir (null olabilir).
 * null döndüğü durumlar (arayüz genel hata görünümüne düşer): `error_info` nesne değil, CIK
 * 1–10 haneli rakam değil, ya da açıklanacak form yok (yıllık form yok VE `forms` içinde 6-K yok).
 */
export function foreignFilerInfo(job: JobLike | null | undefined): ForeignFilerInfo | null {
  if (!job || job.error_code !== FOREIGN_FILER_CODE) return null;
  const raw = job.error_info;
  if (raw === null || typeof raw !== "object") return null;
  const r = raw as Record<string, unknown>;
  const cik = typeof r.cik === "string" ? r.cik.trim() : "";
  if (!CIK_RE.test(cik)) return null;
  const name = typeof r.name === "string" && r.name.trim() ? r.name.trim() : null;
  const annual = r.annual_form === "20-F" || r.annual_form === "40-F" ? r.annual_form : null;
  const forms = Array.isArray(r.forms) ? r.forms.filter((f): f is string => typeof f === "string") : [];
  if (annual === null && !forms.includes("6-K")) return null;
  return { cik, name, annual_form: annual, forms };
}

/**
 * EDGAR başvuru listesi bağlantısı. `type` yıllık forma göre (20-F / 40-F), yıllık form yoksa 6-K.
 * CIK yalnızca rakamsa bağlantı kurulur; aksi halde null (bağlantı gösterilmez).
 */
export function edgarFilingsUrl(cik: string, annualForm: "20-F" | "40-F" | null): string | null {
  if (!CIK_RE.test(cik)) return null;
  const type = annualForm ?? "6-K";
  return `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=${cik}&type=${type}`;
}

/** Gövde paragraflarının i18n anahtarları (`i18n.ts` → MsgKey ile aynı dizgeler). */
export type ForeignFilerKey =
  | "ingest.foreign.formsAnnualInterim"
  | "ingest.foreign.formsAnnualOnly"
  | "ingest.foreign.formsInterimOnly"
  | "ingest.foreign.scope"
  | "ingest.foreign.notAnError";

export interface ForeignFilerParagraph {
  key: ForeignFilerKey;
  vars: Record<string, string>;
}

/**
 * Üç paragraflık sade açıklama (sözleşmedeki 1–3. maddeler). İlk paragraf formlara göre değişir:
 * - yıllık form + 6-K (ör. TSMC): "Yıllık raporunu 10-K yerine 20-F, … 6-K olarak yayımlıyor."
 * - yalnızca yıllık form (`forms` içinde 6-K yok): 6-K'dan söz edilmez (görülmeyen bir başvuru
 *   iddia edilmez).
 * - yıllık form yok (`annual_form` null, yalnızca 6-K): yıllık cümlesi yazılmaz (sözleşme kuralı).
 */
/**
 * Cümledeki özne: SEC adı, yoksa ticker, o da yoksa `generic` ("Bu şirket" / "This company").
 */
export function foreignFilerSubject(info: ForeignFilerInfo, ticker: string | null | undefined, generic: string): string {
  if (info.name) return info.name;
  const tk = (ticker ?? "").trim();
  return tk || generic;
}

export function foreignFilerParagraphs(info: ForeignFilerInfo, subject: string): ForeignFilerParagraph[] {
  const has6k = info.forms.includes("6-K");
  const name = subject;
  let first: ForeignFilerParagraph;
  if (info.annual_form === null) {
    first = { key: "ingest.foreign.formsInterimOnly", vars: { name } };
  } else if (has6k) {
    first = { key: "ingest.foreign.formsAnnualInterim", vars: { name, annual: info.annual_form } };
  } else {
    first = { key: "ingest.foreign.formsAnnualOnly", vars: { name, annual: info.annual_form } };
  }
  return [first, { key: "ingest.foreign.scope", vars: {} }, { key: "ingest.foreign.notAnError", vars: {} }];
}
