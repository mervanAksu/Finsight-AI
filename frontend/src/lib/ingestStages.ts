// IngestPanel aşama listesi mantığı (api-contract v1.13 "IngestPanel", v1.14; FR-15, NFR-11).
// Hangi aşamanın tamamlandı / sürüyor / hata / bekliyor / atlandı gösterileceğini ve listenin
// görünüp görünmeyeceğini belirler.
//
// Bu modül saf yardımcılardır (React ve i18n içe aktarmaz; `npm test` ile doğrudan sınanır).
// Aşama adlarının metni `i18n.ts` içindedir (`ingest.stage.<anahtar>`).

/** v1.13: /jobs/{id}.stage sırası; "queued" listede satır değildir (hiçbiri başlamadı). */
export const STAGES = ["sec_fetch", "financials", "documents", "text_analysis", "risk", "score", "done"] as const;
export type StageKey = (typeof STAGES)[number];
/** Sunucu analyze=false iken kesin atlanan aşamalar. */
export const TEXT_STAGES: readonly StageKey[] = ["documents", "text_analysis", "risk"];
export type StageState = "done" | "current" | "error" | "pending" | "skipped";
/** IngestPanel'in yerel durum türü (`Phase.kind`). */
export type PhaseKind = "idle" | "starting" | "polling" | "done" | "error";

/** Yalnızca bu modülün okuduğu iş alanları (types.Job ile uyumlu). */
export interface StageJobLike {
  status?: string;
  stage?: string | null;
  analyze?: boolean;
  skipped_stages?: string[];
}

export interface StageView {
  /** Sunucunun `stage` değeri; yoksa (eski iş) null. */
  stage: string | null;
  /** `stage`'in STAGES içindeki sırası; queued / bilinmeyen / null ise -1. */
  stageIdx: number;
  /** Kuyrukta (veya bilinmeyen aşamada) hata: liste gösterilmez, yalnızca hata metni (Ö2). */
  queuedError: boolean;
  /** Aşama listesi gösterilsin mi (kapsam dışı sonuçta hiç gösterilmez; v1.14). */
  showStages: boolean;
  /** Tek bir aşama satırının durumu. */
  stateOf: (key: StageKey, i: number) => StageState;
}

/**
 * IngestPanel'in aşama görünümü.
 * - `phaseKind`: panelin yerel durumu; `job`: son yoklanan iş (yoksa null).
 * - `outOfScope`: v1.14 yabancı özel ihraççı sonucu (`foreignFilerInfo(job) !== null`); o zaman
 *   aşama listesi gösterilmez.
 */
export function ingestStageView(
  phaseKind: PhaseKind,
  job: StageJobLike | null | undefined,
  outOfScope = false,
): StageView {
  // v1.13: "Atlandı" yalnızca sunucunun `skipped_stages` listesindekiler (arayüz tahmin etmez).
  // Mevcut aşamadan öncekiler, yoklamada görülmemiş olsalar da tamamlanmış sayılır.
  const stage = job?.stage ?? null;
  const stageIdx = stage ? STAGES.indexOf(stage as StageKey) : -1;
  const skipped = new Set(job?.skipped_stages ?? []);
  const queuedError = phaseKind === "error" && stageIdx < 0;
  const showStages =
    job !== null && job !== undefined && stage !== null && (stage === "queued" || stageIdx >= 0) && !queuedError && !outOfScope;
  const stateOf = (key: StageKey, i: number): StageState => {
    const finished = phaseKind === "done" || job?.status === "done";
    // Done: `skipped_stages` kesin kaynak.
    if (finished) return skipped.has(key) ? "skipped" : "done";
    // Sürerken: sunucunun analyze=false değeri metin aşamalarının atlanacağını kesin söyler
    // (panel prop'u değil). Skor belirsiz kalır; aşağıdaki genel kurala uyar.
    if (job?.analyze === false && TEXT_STAGES.includes(key)) return "skipped";
    if (skipped.has(key)) return "skipped";
    if (i < stageIdx) return "done";
    if (i === stageIdx) return phaseKind === "error" ? "error" : "current";
    return "pending";
  };
  return { stage, stageIdx, queuedError, showStages, stateOf };
}

/** Kolaylık: bütün satırların durumu, STAGES sırasıyla. */
export function ingestStageStates(view: StageView): StageState[] {
  return STAGES.map((key, i) => view.stateOf(key, i));
}
