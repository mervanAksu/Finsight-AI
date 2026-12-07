// docs/api-contract.md (v1, v1.1 netleştirmeleriyle) ile birebir tipler. Aşama 4 (v1.4,
// docs/asama4-sozlesme.md) alanları isteğe bağlıdır (?): eski sunucu bu alanları göndermez. Alan adları sözleşmeden kopyalanmıştır;
// değiştirmeden önce sözleşme güncellenmelidir.

export type ISODate = string; // "2025-06-30"
export type ISODateTime = string; // "2026-11-18T13:00:00Z"

export interface Company {
  ticker: string;
  cik: string;
  name: string;
  sic: string | null;
  sic_description: string | null;
  fiscal_year_end: string | null; // "0630"
  exchanges: string[];
}

export interface FilingRef {
  accession_no: string;
  form: string;
  filing_date: ISODate;
  report_date: ISODate | null;
  url: string;
}

/** Değerin dönem tabanı (Aşama 4 §2): son on iki ay ya da yıllık (10-K). Alan yoksa annual. */
export type Basis = "ttm" | "annual";

/** TTM hesabına giren parça (Aşama 4 §2: A + YTD_cur − YTD_prior). api-contract v1.4
 * `Source.parts` öğesi (xbrl_tag, form, metric, url); asama4-sozlesme §2 sözlüğünde `tag`. */
export interface DerivedPart {
  role: "annual" | "ytd_current" | "ytd_prior" | string;
  accession_no: string;
  xbrl_tag?: string;
  tag?: string;
  form?: string;
  metric?: string | null;
  period_start: ISODate | null;
  period_end: ISODate;
  value: number | null;
  url?: string;
}

export interface Source {
  xbrl_tag: string;
  form: string;
  accession_no: string;
  filed: ISODate;
  /** v1: türetilmiş kalemde etiket listesi; v1.4 TTM noktasında hesaba giren parçalar. */
  derived_from: Array<string | DerivedPart> | null;
  /** Başvuru klasörü (sözleşme v1.1): .../edgar/data/{cik}/{accession tiresiz}/ */
  url: string;
  /** v1.4 */
  basis?: Basis;
  /** v1.4 (api-contract): TTM noktasının parçaları; anlık kalemde boş. */
  parts?: DerivedPart[];
  period_start?: ISODate | null;
  period_end?: ISODate;
}

/** v1.4: skorun dayandığı başvuru. */
export interface FilingStamp {
  form: string;
  accession_no: string;
  filing_date: ISODate;
}

export interface ApiErrorBody {
  detail: string;
}

// GET /api/health
export interface LlmInfo {
  provider: string;
  model: string | null;
  enabled: boolean;
}
export interface Health {
  status: string;
  version: string;
  models: { sentiment: string; embedding: string; llm: LlmInfo };
  /** v1.3: SEC erişim ayarı (eski sunucularda yok) */
  sec?: { user_agent_configured: boolean; json_ttl_seconds?: number };
  /** v1.4: arka planda otomatik güncelleme aralığı (0 = kapalı) */
  auto_refresh_minutes?: number;
}

// GET /api/companies
export interface ScoreBrief {
  total: number | null;
  band: string | null;
}
export interface CompanyListItem {
  ticker: string;
  cik: string;
  name: string;
  sic_description: string | null;
  analyzed: boolean;
  /** 8-K dahil en son başvuru. */
  last_filing_date: ISODate | null;
  /** v1.12: en son 10-K / 10-Q (değişiklik başvuruları hariç); eski sunucuda yok. */
  last_periodic_filing_date?: ISODate | null;
  score: ScoreBrief | null;
}

// GET /api/companies/search
export interface SearchResult {
  ticker: string;
  cik: string;
  name: string;
  ingested: boolean;
}
/** v1.3: yanıt başlıklarından okunur (X-FinSight-Search-Scope / -Reason) */
export type SearchScope = "sec" | "local";
export type SearchReason = "sec_user_agent_missing" | "sec_unavailable";
export interface SearchPage {
  results: SearchResult[];
  scope: SearchScope | null;
  reason: SearchReason | null;
}

// POST /api/companies/{ticker}/ingest
/** İstek gövdesi. v1.8: `force` = analize seçilen başvuruları (son iki 10-K + son 10-Q) daha önce
 *  analiz edilmiş olsalar bile baştan analiz et; `analyze: false` iken sunucu yok sayar. */
export interface IngestRequest {
  analyze: boolean;
  force?: boolean;
}
export interface IngestResponse {
  job_id: number;
  status: JobStatus;
}

// GET /api/jobs/{job_id}
export type JobStatus = "queued" | "running" | "done" | "error";
export interface Job {
  id: number;
  ticker: string;
  status: JobStatus;
  step: string | null;
  progress: number;
  error: string | null;
  started_at: ISODateTime | null;
  finished_at: ISODateTime | null;
  request_count: number;
  /** İşi durdurmayan adım uyarıları (sözleşmeye ek alan). */
  warnings?: string[];
  /**
   * v1.13: sabit aşama anahtarı (queued, sec_fetch, financials, documents, text_analysis, risk,
   * score, done). Hata durumunda hatanın oluştuğu aşamada kalır. Eski işlerde null / yok.
   */
  stage?: JobStage | null;
  /** v1.13: işin gerçek analyze değeri (çalışan iş döndürüldüyse istekten farklı olabilir). */
  analyze?: boolean;
  /** v1.13: yalnızca status="done" iken dolu; iş boyunca hiç girilmemiş aşamalar. */
  skipped_stages?: string[];
  /**
   * v1.14: makine tarafından okunan hata türü; şu an tek değer "foreign_filer" (yabancı özel
   * ihraççı: 20-F / 40-F / 6-K). Diğer hatalarda, hata olmayan işlerde ve eski sunucuda null / yok.
   */
  error_code?: string | null;
  /** v1.14: yalnızca error_code doluyken dolu. */
  error_info?: JobErrorInfo | null;
}

/** v1.14: `error_code = "foreign_filer"` ayrıntısı (sözleşmedeki alanlar). */
export interface JobErrorInfo {
  /** 10 haneli CIK. */
  cik: string;
  /** SEC'teki şirket adı (submissions `name`); SEC adı vermezse null. */
  name: string | null;
  /** Pencerede bulunan yıllık yabancı form; yalnızca 6-K varsa null. */
  annual_form: "20-F" | "40-F" | null;
  /** Yabancı formların taban adları, tekrarsız, sabit sıra: 20-F, 40-F, 6-K. */
  forms: string[];
}

/** v1.13: /jobs/{id}.stage değerleri; bilinmeyen anahtar gelirse string olarak kalır. */
export type JobStage =
  | "queued"
  | "sec_fetch"
  | "financials"
  | "documents"
  | "text_analysis"
  | "risk"
  | "score"
  | "done"
  | (string & {});

// GET /api/companies/{ticker}/freshness (v1.4, Aşama 4 §4)
export interface FilingBrief {
  form: string;
  filing_date: ISODate;
  report_date: ISODate | null;
  accession_no: string;
}
export interface Freshness {
  checked_at: ISODateTime;
  sec_latest: FilingBrief | null;
  analyzed_latest: FilingBrief | null;
  new_filings: FilingBrief[];
  /** true: analizden sonra yeni 10-K/10-Q var; null: SEC'e ulaşılamadı (error dolu). */
  stale: boolean | null;
  error: string | null;
  /** true: en son 10-Q'nun XBRL verisi henüz TTM'ye girmedi (refresh.xbrl_pending). */
  xbrl_pending?: boolean;
  xbrl_note?: string | null;
  disclaimer?: string;
}

// GET /api/companies/{ticker}/overview
export type MetricKey =
  | "revenue"
  | "cost_of_revenue"
  | "gross_profit"
  | "operating_income"
  | "net_income"
  | "operating_cash_flow"
  | "capex"
  | "total_assets"
  | "current_assets"
  | "current_liabilities"
  | "total_liabilities"
  | "stockholders_equity";

export interface KeyMetric {
  metric: MetricKey | string;
  label: string;
  value: number | null;
  /** Kalemin hiç değeri yoksa null (backend views.key_metrics). */
  period_end: ISODate | null;
  yoy: number | null;
  source: Source | null;
  /** Değer yoksa neden (ör. "veri yok"). */
  reason?: string | null;
  /** v1.4: şirketin en son dönem tabanı; `value`/`period_end`/`yoy` yıllık kalır. */
  basis?: Basis;
  /** v1.4: TTM noktası (anlık kalemde son 10-Q bilançosu) veya null */
  ttm?: { value: number | null; period_start: ISODate | null; period_end: ISODate; yoy: number | null; source: Source | null } | null;
  /** v1.4: TTM şirketinde bu kalemin TTM'si yoksa nedeni */
  ttm_reason?: string | null;
}
/** v1.4 skor dayanağı: dönem tabanı, başvuru ve veri tarihi. */
export interface ScoreBasisFields {
  basis?: Basis | null;
  as_of_filing?: FilingStamp | null;
  data_through?: ISODate | null;
}
/** v1.6: skorun yöntem uygunluğu; "limited" = finans sektörü (SIC 6000–6799). */
export interface ScoreApplicability {
  status: "standard" | "limited";
  note: string | null;
}
/** v1.6: skor kapsamı (kullanılan / toplam ağırlık) ve uygulanabilirlik; eski sunucuda yok. */
export interface ScoreQualityFields {
  coverage?: number | null;
  used_weight?: number | null;
  total_weight?: number | null;
  applicability?: ScoreApplicability | null;
}
/** v1.9: skor güvenilirliği uyarısı (Paket D). `code` sözleşmedeki tablodan; bilinmeyen kod da gösterilir. */
export interface ReliabilityCaveat {
  code: string;
  severity: "high" | "medium" | "info";
  message: string;
  evidence?: Record<string, unknown> | null;
  source: FilingStamp | null;
}
/** v1.9: skor güvenilirliği (Paket A Monte Carlo + Paket D uyarılar). `unavailable` iken ölçüm alanları null. */
export interface ScoreReliability {
  status: "ok" | "unavailable";
  reason: string | null;
  level: "high" | "medium" | "low" | null;
  method: string;
  samples: number;
  seed: number;
  perturbation: { weight_points: number; threshold_share: number };
  /** 5. ve 95. yüzdelik; `level` 0,9 */
  interval: { low: number; high: number; level: number } | null;
  band_stability: number | null;
  /** Bant adı (Türkçe, ör. "Güçlü") → örnek payı (0–1) */
  band_distribution: Record<string, number> | null;
  nearest_band_edge: { edge: number; distance: number } | null;
  saturated_indicators: string[];
  used_indicators: number | null;
  caveats: ReliabilityCaveat[];
  explanation: string | null;
  computed_with: { weights_version: string; method_version: string } | null;
  /** v1.12: tanımlı kontrollerin tamamı, sabit sırayla; eski kayıtlarda yok. */
  checks?: ReliabilityCheck[] | null;
  /** v1.16: sermaye yapısı bağlam göstergeleri (skoru değiştirmez); eski kayıtlarda yok. */
  context?: CapitalContext | null;
}
/**
 * v1.16 bağlam göstergesi. `value` hesaplanamazsa null ve `reason` Türkçe metin. `inputs` kanıt
 * değerleridir (USD, ham sayı); dağıtım göstergesinde yıl başına dizi, eksik yıl null (0 değil).
 */
export interface CapitalContextIndicator {
  key: string;
  value: number | null;
  unit: "ratio" | "times";
  reason: string | null;
  years?: ISODate[] | null;
  /** `not_reported`: XBRL geçmişinde hiç raporlanmamış, 0 sayılan kalemler (ör. ["dividends_paid"]). */
  inputs?: Record<string, number | null | Array<number | null> | string[]> | null;
}
/** v1.16: `reliability.context`. Eşikler ön kayıttan (Q20 0,276; dağıtım 1,0; karşılama 8,5). */
export interface CapitalContext {
  as_of_period: ISODate | null;
  indicators: CapitalContextIndicator[];
  thresholds: {
    equity_to_assets_q20?: number | null;
    distributions_to_equity?: number | null;
    interest_coverage?: number | null;
  } | null;
  /** v1.16: son 3 mali yılın toplam net kârı (K2'nin ikinci koşulu için kanıt). */
  cumulative_net_income_3y?: number | null;
  /** Kullanılan 10-K başvuruları (accession, form, filed) ve kalem / dönem izlenebilirliği. */
  sources?: Array<{
    form: string;
    accession_no: string;
    filed?: ISODate | null;
    filing_date?: ISODate | null;
    url?: string | null;
    items?: Array<{
      metric: string;
      period_end?: ISODate | null;
      xbrl_tag?: string | null;
      derived_from?: unknown;
    }> | null;
  }> | null;
}
/** v1.12: tanımlı uyarı kontrolünün durumu (`checks`); eski kayıtlarda alan yoktur. */
export type ReliabilityCheckStatus = "triggered" | "clear" | "not_evaluated";
export interface ReliabilityCheck {
  code: string;
  status: ReliabilityCheckStatus;
  /** v1.16: yalnızca capital_return_low_equity `not_evaluated` iken; Türkçe, kapalı küme. */
  reason?: string | null;
}
/** v1.9: eski sunucuda alan hiç yoktur (kart gösterilmez). */
export interface ScoreReliabilityField {
  reliability?: ScoreReliability | null;
}

/** v1.12: tarihsel testin bir sonucu (AUC ve ROA karşılaştırması). */
export type ValidationVerdict = "better" | "worse" | "not_distinguishable";
export interface ValidationOutcome {
  key: string; // "loss_next_year" | "profit_to_loss" | "bankruptcy_24m"
  label: string;
  auc: number;
  auc_ci: [number, number];
  events_firm_years: number;
  events_companies: number;
  vs_roa: { delta_auc: number; ci: [number, number]; verdict: ValidationVerdict | string };
}
/** v1.12: skorun tarihsel testinin özeti ve bu skora uygulanabilirliği. */
export interface ScoreValidation {
  applies: boolean;
  reason: string | null;
  tested_definition: string;
  basis_tested: "annual" | "annual+ttm" | string;
  basis_note: string | null;
  sample: { companies: number; firm_years: number; period: string; note: string | null };
  outcomes: ValidationOutcome[];
  summary: string;
  doc: string;
}
/** v1.12: metin görünümünde kaynak başvuru. */
export interface TextViewFiling {
  form: string | null;
  accession_no: string | null;
  filing_date: ISODate | null;
}
export interface TextViewTone {
  model: string | null;
  mdna_net_tone: number | null;
  mdna_filing: TextViewFiling | null;
  risk_net_tone: number | null;
  risk_filing: TextViewFiling | null;
}
export interface TextViewRiskChange {
  old_filing: TextViewFiling | null;
  new_filing: TextViewFiling | null;
  counts: RiskCounts;
  new_paragraphs: number;
  old_paragraphs: number;
  shares: { added: number | null; modified: number | null; removed: number | null };
  section_similarity: number | null;
  similarity_method?: string;
}
/** v1.12: puansız metinsel risk görünümü (skora girmez). */
export interface TextView {
  status: "ok" | "unavailable";
  reason: string | null;
  in_score: boolean;
  validated: boolean;
  note: string;
  tone: TextViewTone | null;
  risk_change: TextViewRiskChange | null;
}
/** v1.12 (Model C) ek alanları; eski sunucuda yok, eski (v2.x) kayıtta text_view null. */
export interface ScoreModelCFields {
  /** Skorun hesaplandığı an (UTC). */
  computed_at?: ISODateTime | null;
  validation?: ScoreValidation | null;
  text_view?: TextView | null;
}
export interface ScoreSummary extends ScoreBasisFields, ScoreQualityFields, ScoreReliabilityField, ScoreModelCFields {
  total: number | null;
  band: string | null;
  as_of_period: ISODate | null;
}
export interface SentimentSummary {
  filing: FilingRef;
  mdna_net_tone: number | null;
  risk_net_tone: number | null;
  model: string;
}
export interface RiskCounts {
  added: number;
  removed: number;
  modified: number;
  unchanged: number;
}
export interface Overview {
  company: Company;
  /** Metin analizi yapılmış mı (sözleşme v1.1). false: yalnızca finansal veri çekilmiş. */
  analyzed: boolean;
  score: ScoreSummary | null;
  key_metrics: KeyMetric[];
  latest_filings: FilingRef[];
  sentiment_summary: SentimentSummary | null;
  risk_summary: RiskCounts | null;
  analysis_updated_at: ISODateTime | null;
  disclaimer: string;
  /** v1.4: en son analiz edilen başvuru */
  latest_filing?: FilingRef | null;
}

// GET /api/companies/{ticker}/facts
export interface FactValue {
  period_start: ISODate | null;
  period_end: ISODate;
  value: number | null;
  yoy: number | null;
  source: Source | null;
  basis?: Basis;
}
export interface FactMetric {
  metric: MetricKey | string;
  label: string;
  kind: "duration" | "instant";
  values: FactValue[];
  /** v1.4: en son nokta (TTM veya son 10-Q bilançosu); yıllık seri ayrı kalır. */
  latest?: FactValue | null;
}
export interface FactsResponse {
  company: Company;
  metrics: FactMetric[];
  disclaimer: string;
}

// GET /api/companies/{ticker}/ratios
export type RatioUnit = "percent" | "times";
export interface RatioInput {
  metric: string;
  value: number | null;
  accession_no: string;
}
export interface RatioValue {
  period_end: ISODate;
  value: number | null;
  status: "ok" | "missing";
  reason: string | null;
  note: string | null;
  inputs: RatioInput[];
  /** v1.4: en son dönem TTM ise "ttm" */
  basis?: Basis;
}
export interface Ratio {
  key: string;
  label: string;
  formula: string;
  unit: RatioUnit;
  higher_is_better: boolean;
  values: RatioValue[];
  /** v1.4: en son noktanın dayanağı */
  basis?: Basis;
}
export interface PeriodInfo {
  period_end: ISODate;
  basis: Basis;
  label: string;
}
export interface RatiosResponse {
  company: Company;
  periods: ISODate[];
  /** v1.4: dönem tabanı ve etiketi ("TTM 2026-09-30") */
  period_info?: PeriodInfo[];
  ratios: Ratio[];
  disclaimer: string;
}

// GET /api/companies/{ticker}/score
export interface ScoreIndicator {
  key: string;
  label: string;
  value: number | null;
  display: string;
  points: number | null;
  reason?: string | null;
  threshold?: string;
  /** v1.4: ör. "TTM büyümesi hesaplanamadı; yıllık YoY kullanıldı" */
  note?: string | null;
  /** v1.4: metin tonu göstergesinin başvurusu */
  source?: FilingStamp | null;
}
export interface ScoreComponent {
  key: string;
  label: string;
  weight: number;
  score: number | null;
  available: boolean;
  indicators: ScoreIndicator[];
  explanation: string;
  /** v1.9: bileşen puanı kural gereği sabitlendi mi (negatif özkaynakta kaldıraç = 0). */
  override?: boolean;
}
export interface ScoreResponse extends ScoreBasisFields, ScoreQualityFields, ScoreReliabilityField, ScoreModelCFields {
  total: number | null;
  band: string | null;
  as_of_period: ISODate | null;
  weights_version: string;
  /** v1.4: yöntem sürümü (ör. "v2-2026-11-ttm"; v1.12 "v3-2026-12-ttm") */
  method_version?: string;
  /** v1.4: TTM'si hesaplanamayıp yıllığa düşen kalemler (Türkçe) */
  basis_notes?: string[] | string | null;
  components: ScoreComponent[];
  missing_components: string[];
  explanation: string | null;
  disclaimer: string;
}

// GET /api/companies/{ticker}/filings
export interface Filing extends FilingRef {
  items: string[];
  item_labels: string[];
  analyzed: boolean;
}
export interface FilingsResponse {
  company: Company;
  filings: Filing[];
  disclaimer: string;
}

// GET /api/companies/{ticker}/sentiment
export interface ScoredSentence {
  sentence: string;
  score: number;
}
export interface SentimentSection {
  filing: FilingRef;
  item_code: string; // "1A" | "7" | "2"
  title: string;
  sentence_count: number;
  positive: number;
  negative: number;
  neutral: number;
  /** Bölümde cümle yoksa null (sentiment.summarize). */
  net_tone: number | null;
  top_negative: ScoredSentence[];
  top_positive: ScoredSentence[];
}
export interface SentimentResponse {
  model: string;
  sections: SentimentSection[];
  disclaimer: string;
}

// GET /api/companies/{ticker}/risk-changes
export type ChangeType = "added" | "removed" | "modified";
export interface RiskChange {
  change_type: ChangeType;
  old_text: string | null;
  new_text: string | null;
  similarity: number | null;
}
export interface RiskChangesResponse {
  old_filing: FilingRef | null;
  new_filing: FilingRef | null;
  counts: RiskCounts;
  changes: RiskChange[];
  disclaimer: string;
}

// POST /api/companies/{ticker}/ask
export type AskMode = "llm" | "extractive" | "not_found";
export interface AskSource {
  n: number;
  chunk_id: number;
  section: string;
  section_title: string;
  form: string;
  filing_date: ISODate;
  accession_no: string;
  url: string;
  text: string;
  similarity: number;
}
export interface AskResponse {
  question: string;
  answer: string;
  found: boolean;
  sources: AskSource[];
  mode: AskMode;
  model: string | null;
  latency_ms: number;
  disclaimer: string;
  /** Soru yatırım tavsiyesi niyeti taşıyorsa true; cevabın başında sabit ret cümlesi vardır (v1.1). */
  advice_refused: boolean;
  /** Ör. farklı gömme modeli (yeniden analiz), LLM cevabı alınamadı / kesildi, günlük sınır. */
  warning?: string | null;
  /** v1.13: aranan kapsam (bölümler, belgeler, parça sayısı); eski sunucuda yok. */
  searched?: AskSearched | null;
  /**
   * v1.15 (FR-10, NFR-07): gösterilen LLM cevabında yokluk iddiası ("bulunamadı", "not mentioned")
   * varsa true; yalnızca aranan pasajlar için geçerli olduğunu belirten not gösterilir. Eski sunucuda yok.
   */
  absence_claim?: boolean;
}

/** v1.13 (FR-10, NFR-07): /ask yanıtında aranan bölümler ve belgeler. */
export interface AskSearched {
  /** Sabit sıra: 1A, 7, 2; bilinmeyen kod sonda. */
  sections: { code: string; title: string | null }[];
  /** Parçaları aranan başvurular, yeniden eskiye. */
  documents: FilingBrief[];
  /** Aranan (gömme modeliyle uyumlu) parça sayısı. */
  chunks: number;
  /** Soruya en yakın kaç parçanın getirildiği. */
  top_k: number;
}

// GET /api/compare
export interface RatioMeta {
  key: string;
  label: string;
  unit: RatioUnit;
  higher_is_better: boolean;
}
/** v1.6: /compare skor özeti, kıyas için kapsam ve dayanakla. */
export interface CompareScoreBrief extends ScoreBrief, ScoreQualityFields {
  basis?: Basis | null;
  as_of_period?: ISODate | null;
  method_version?: string | null;
}
export interface CompareCompany {
  ticker: string;
  name: string;
  period_end: ISODate | null;
  score: CompareScoreBrief | null;
  ratios: Record<string, number | null>;
  /** v1.4: son sütunun dayanağı ve dönemi (= period_end) */
  basis?: Basis;
  as_of_period?: ISODate | null;
}
// GET /api/companies/{ticker}/quarters (FR-05, sözleşme v1.7)
export type QuarterMethod = "reported" | "ytd_difference" | "annual_minus_ytd" | "derived";
export interface QuarterRef {
  period_start: ISODate | null;
  period_end: ISODate;
  fiscal_year: number | null;
  fiscal_quarter: number | null;
}
export interface QuarterPart extends DerivedPart {
  restated?: boolean;
  original_value?: number | null;
}
export interface QuarterValue {
  period_end: ISODate;
  value: number | null;
  qoq: number | null;
  yoy: number | null;
  method: QuarterMethod | null;
  source: Source | null;
  parts: QuarterPart[] | null;
  reason: string | null;
}
export interface QuarterMetric {
  metric: string;
  label: string;
  kind: "duration" | "instant";
  tag: string | null;
  values: QuarterValue[];
}
export interface QuartersResponse {
  company: Company;
  available: boolean;
  reason: string | null;
  quarters: QuarterRef[];
  metrics: QuarterMetric[];
  disclaimer: string;
}
export interface CompareResponse {
  ratio_meta: RatioMeta[];
  companies: CompareCompany[];
  /** v1.6: skorlar doğrudan kıyaslanamıyorsa nedenler (Türkçe); eski sunucuda yok. */
  score_notes?: string[];
  disclaimer: string;
}
