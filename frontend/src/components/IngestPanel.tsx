// Analiz başlatma ve ilerleme (FR-15): POST /ingest → /api/jobs/{id} yoklama.
// v1.8: `force` ile zorla yeniden analiz; `onCancel` verilirse başlamadan önce "Vazgeç" düğmesi
// (satır içi onay olarak kullanılır).
// v1.14: `error_code = "foreign_filer"` (yabancı özel ihraççı) → hata kartı yerine sakin kapsam
// bilgisi (aşama listesi, ilerleme çubuğu ve Yeniden dene yok; sunucunun `error` metni gösterilmez).
import { useEffect, useId, useRef, useState } from "react";
import type { ReactNode } from "react";
import {
  LuCheck,
  LuCircle,
  LuCircleAlert,
  LuExternalLink,
  LuInfo,
  LuMinus,
  LuPlay,
  LuRefreshCw,
  LuTriangleAlert,
  LuX,
} from "react-icons/lu";
import { fmtNumber, fmtPercent } from "../format";
import { serverReason, useI18n } from "../i18n";
import type { MsgKey } from "../i18n";
import type { Job } from "../types";
import { edgarFilingsUrl, foreignFilerInfo, foreignFilerParagraphs, foreignFilerSubject } from "../lib/foreignFiler";
import type { ForeignFilerInfo } from "../lib/foreignFiler";
import { ApiError, api } from "../api";
import { cx, errorHint, errorMessage, errorTitle } from "./ui";

const POLL_MS = 900;

// v1.13 (FR-15): /jobs/{id}.stage sırası; "queued" listede satır değildir (hiçbiri başlamadı).
const STAGES = ["sec_fetch", "financials", "documents", "text_analysis", "risk", "score", "done"] as const;
type StageKey = (typeof STAGES)[number];
/** Sunucu analyze=false iken kesin atlanan aşamalar. */
const TEXT_STAGES: readonly StageKey[] = ["documents", "text_analysis", "risk"];
type StageState = "done" | "current" | "error" | "pending" | "skipped";

type Phase =
  | { kind: "idle" }
  | { kind: "starting" }
  | { kind: "polling"; job: Job | null; jobId: number }
  | { kind: "done"; job: Job }
  | { kind: "error"; message: string; job: Job | null; title?: string; hint?: string | null; retryAt?: number | null };

const STAGE_STATE_KEY: Record<Exclude<StageState, "skipped">, MsgKey> = {
  done: "ingest.stageStateDone",
  current: "ingest.stageStateCurrent",
  error: "ingest.stageStateError",
  pending: "ingest.stageStatePending",
};

export function IngestPanel({
  ticker,
  name,
  onDone,
  autoStart = false,
  analyze = true,
  force = false,
  onCancel,
  heading,
  explain,
  startLabel,
  className,
  onOutOfScope,
  keptData = false,
  onClose,
}: {
  ticker: string;
  /** Şirket adı; bilinmiyorsa yalnızca ticker gösterilir. */
  name?: string | null;
  onDone: () => void;
  autoStart?: boolean;
  /** POST /ingest gövdesi: {"analyze": true} = finansal veri + metin analizi. */
  analyze?: boolean;
  /** v1.8: {"analyze": true, "force": true} = analiz edilmiş başvuruları da baştan analiz et. */
  force?: boolean;
  /** Başlamadan önce (idle) ve hata sonrası "Vazgeç" düğmesi; verilmezse gösterilmez. */
  onCancel?: () => void;
  /** Başlık satırı (varsayılan: ticker + ad). */
  heading?: ReactNode;
  /** Başlamadan önceki açıklama (varsayılan: ingest.explain). */
  explain?: ReactNode;
  /** Başlat düğmesi metni (varsayılan: "Analiz et"). */
  startLabel?: string;
  className?: string;
  /** v1.14: iş "kapsam dışı" (foreign_filer) sonucuyla bittiğinde bir kez çağrılır. */
  onOutOfScope?: () => void;
  /**
   * v1.14: sayfada daha önce kaydedilmiş veri var (yeniden analiz / metin analizi panelleri);
   * kapsam dışı bilgisine "veriler gösterilmeye devam ediyor" cümlesi eklenir.
   */
  keptData?: boolean;
  /**
   * v1.14: kapsam dışı sonuçta "Kapat" düğmesi bunu çağırır (`onCancel` verilmişse o kullanılır).
   * İkisi de yoksa düğme gösterilmez.
   */
  onClose?: () => void;
}) {
  const { t, lang } = useI18n();
  const [phase, setPhase] = useState<Phase>({ kind: "idle" });
  const onDoneRef = useRef(onDone);
  onDoneRef.current = onDone;
  const onCancelRef = useRef(onCancel);
  onCancelRef.current = onCancel;

  // v1.5: 429 / 503 / 403 yanıtlarında sunucunun `detail` metni + ne yapılacağı + bekleme süresi.
  const failure = (err: unknown): Phase => ({
    kind: "error",
    message: errorMessage(err, t),
    job: null,
    title: errorTitle(err, t, t("ingest.failed")),
    hint: errorHint(err, t),
    retryAt: err instanceof ApiError && err.retryAfter !== null ? Date.now() + err.retryAfter * 1000 : null,
  });

  const [now, setNow] = useState(() => Date.now());
  const retryAt = phase.kind === "error" ? (phase.retryAt ?? null) : null;
  useEffect(() => {
    if (retryAt === null) return undefined;
    const timer = window.setInterval(() => {
      setNow(Date.now());
      if (Date.now() >= retryAt) window.clearInterval(timer);
    }, 1000);
    return () => window.clearInterval(timer);
  }, [retryAt]);
  const waitSec = retryAt !== null ? Math.max(0, Math.ceil((retryAt - now) / 1000)) : 0;

  const start = () => {
    setPhase({ kind: "starting" });
    api.ingest(ticker, analyze, force).then(
      (res) => setPhase({ kind: "polling", job: null, jobId: res.job_id }),
      (err: unknown) => setPhase(failure(err)),
    );
  };

  useEffect(() => {
    if (autoStart) start();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const jobId = phase.kind === "polling" ? phase.jobId : null;
  useEffect(() => {
    if (jobId === null) return undefined;
    let cancelled = false;
    let timer = 0;
    const controller = new AbortController();
    const tick = () => {
      api.job(jobId, controller.signal).then(
        (job) => {
          if (cancelled) return;
          if (job.status === "done") {
            setPhase({ kind: "done", job });
            // Kapatılabilir panelde uyarı varsa (ör. "bölüm bulunamadı") otomatik kapanmaz;
            // kullanıcı uyarıyı okuyup "Kapat" ile kapatır.
            const hold = onCancelRef.current !== undefined && (job.warnings?.length ?? 0) > 0;
            if (!hold) window.setTimeout(() => onDoneRef.current(), 700);
          } else if (job.status === "error") {
            setPhase({ kind: "error", message: job.error ?? t("ingest.failed"), job });
          } else {
            setPhase({ kind: "polling", job, jobId });
            timer = window.setTimeout(tick, POLL_MS);
          }
        },
        (err: unknown) => {
          if (cancelled || (err instanceof DOMException && err.name === "AbortError")) return;
          setPhase(failure(err));
        },
      );
    };
    tick();
    return () => {
      cancelled = true;
      controller.abort();
      window.clearTimeout(timer);
    };
  }, [jobId, t]);

  const job = phase.kind === "polling" || phase.kind === "done" || phase.kind === "error" ? phase.job : null;
  const progress = phase.kind === "done" ? 1 : (job?.progress ?? 0);
  const busy = phase.kind === "starting" || phase.kind === "polling";
  const statusText =
    phase.kind === "done"
      ? t("ingest.done")
      : phase.kind === "error"
        ? (phase.title ?? t("ingest.failed"))
        : job?.status === "queued" || phase.kind === "starting"
          ? t("ingest.queued")
          : t("ingest.running");

  const warnings = job?.warnings ?? [];
  // v1.14: yabancı özel ihraççı; error_info beklenmedik biçimdeyse null → genel hata görünümü.
  const foreign = phase.kind === "error" ? foreignFilerInfo(phase.job) : null;
  const onOutOfScopeRef = useRef(onOutOfScope);
  onOutOfScopeRef.current = onOutOfScope;
  const isForeign = foreign !== null;
  useEffect(() => {
    if (isForeign) onOutOfScopeRef.current?.();
  }, [isForeign]);

  // v1.13: "Atlandı" yalnızca sunucunun `skipped_stages` listesindekiler (arayüz tahmin etmez).
  // Mevcut aşamadan öncekiler, yoklamada görülmemiş olsalar da tamamlanmış sayılır.
  const stage = job?.stage ?? null;
  const stageIdx = stage ? STAGES.indexOf(stage as StageKey) : -1;
  const skipped = new Set(job?.skipped_stages ?? []);
  // Kuyrukta (veya bilinmeyen aşamada) hata: liste gösterilmez, yalnızca hata metni (Ö2).
  const queuedError = phase.kind === "error" && stageIdx < 0;
  const showStages = job !== null && stage !== null && (stage === "queued" || stageIdx >= 0) && !queuedError;
  const stageState = (key: StageKey, i: number): StageState => {
    const finished = phase.kind === "done" || job?.status === "done";
    // Done: `skipped_stages` kesin kaynak.
    if (finished) return skipped.has(key) ? "skipped" : "done";
    // Sürerken: sunucunun analyze=false değeri metin aşamalarının atlanacağını kesin söyler
    // (panel prop'u değil). Skor belirsiz kalır; aşağıdaki genel kurala uyar.
    if (job?.analyze === false && TEXT_STAGES.includes(key)) return "skipped";
    if (skipped.has(key)) return "skipped";
    if (i < stageIdx) return "done";
    if (i === stageIdx) return phase.kind === "error" ? "error" : "current";
    return "pending";
  };

  return (
    <div className={cx("ingest", phase.kind !== "idle" && "is-active", className)}>
      <div className="ingest-head">
        <div>
          <p className="ingest-name">
            {heading ?? (
              <>
                <span className="ticker">{ticker}</span> {name ?? ""}
              </>
            )}
          </p>
          {phase.kind === "idle" && <p className="ingest-explain">{explain ?? t("ingest.explain")}</p>}
        </div>
        {foreign && (onCancel ?? onClose) && (
          <div className="ingest-actions">
            <button type="button" className="btn btn-secondary" onClick={onCancel ?? onClose}>
              <LuX aria-hidden="true" />
              {t("common.close")}
            </button>
          </div>
        )}
        {(phase.kind === "idle" || (phase.kind === "error" && !foreign)) && (
          <div className="ingest-actions">
            {onCancel && (
              <button type="button" className="btn btn-ghost" onClick={onCancel}>
                <LuX aria-hidden="true" />
                {t("common.cancel")}
              </button>
            )}
            {phase.kind === "idle" && (
              <button type="button" className="btn btn-primary" onClick={start}>
                <LuPlay aria-hidden="true" />
                {startLabel ?? t("ingest.start")}
              </button>
            )}
            {phase.kind === "error" && !foreign && (
              <button type="button" className="btn btn-secondary" onClick={start} disabled={waitSec > 0}>
                <LuRefreshCw aria-hidden="true" />
                {waitSec > 0 ? t("ingest.retryIn", { sec: waitSec }) : t("ingest.retry")}
              </button>
            )}
          </div>
        )}
        {phase.kind === "done" && onCancel && warnings.length > 0 && (
          <div className="ingest-actions">
            <button type="button" className="btn btn-secondary" onClick={() => onDoneRef.current()}>
              <LuX aria-hidden="true" />
              {t("common.close")}
            </button>
          </div>
        )}
      </div>

      {/* O2: tek ve her zaman DOM'da duran canlı bölge; ilerleme ile kapsam bilgisi bunun içinde
          yer değiştirir, böylece ekran okuyucu sonucu duyurur. */}
      <div className="ingest-live" aria-live="polite">
        {foreign && <ForeignFilerNotice info={foreign} ticker={ticker} keptData={keptData} />}

        {phase.kind !== "idle" && !foreign && (
          <div className="ingest-progress">
            <div className="ingest-status">
              <span className={cx("ingest-state", `is-${phase.kind}`)}>
                {phase.kind === "done" && <LuCheck aria-hidden="true" />}
                {phase.kind === "error" && <LuCircleAlert aria-hidden="true" />}
                {busy && <span className="pulse-dot" aria-hidden="true" />}
                {statusText}
              </span>
              <span className="ingest-pct">{fmtPercent(progress, 0)}</span>
            </div>
            <div
              className="progress"
              role="progressbar"
              aria-label={t("ingest.progressLabel")}
              aria-valuemin={0}
              aria-valuemax={100}
              aria-valuenow={Math.round(progress * 100)}
            >
              <span
                className={cx("progress-fill", phase.kind === "error" && "is-error", busy && "is-busy")}
                style={{ width: `${Math.max(2, progress * 100)}%` }}
              />
            </div>
            {showStages && (
              <ol className="ingest-stages" aria-label={t("ingest.stagesLabel")}>
                {STAGES.map((key, i) => {
                  const st = stageState(key, i);
                  const detail =
                    st === "error"
                      ? phase.kind === "error"
                        ? serverReason(lang, phase.message)
                        : null
                      : st === "current" && job?.step
                        ? serverReason(lang, job.step)
                        : null;
                  return (
                    <li
                      key={key}
                      className={cx("ingest-stage", `is-${st}`)}
                      aria-current={st === "current" ? "step" : undefined}
                    >
                      <span className="ingest-stage-mark" aria-hidden="true">
                        {st === "done" && <LuCheck />}
                        {st === "error" && <LuCircleAlert />}
                        {st === "current" && <span className="pulse-dot" />}
                        {st === "pending" && <LuCircle />}
                        {st === "skipped" && <LuMinus />}
                      </span>
                      <span className="ingest-stage-name">{t(`ingest.stage.${key}` as MsgKey)}</span>
                      {st === "skipped" ? (
                        <span className="ingest-stage-detail">{t("ingest.stageSkipped")}</span>
                      ) : (
                        <span className="sr-only">{t(STAGE_STATE_KEY[st])}</span>
                      )}
                      {detail && <span className="ingest-stage-detail">{detail}</span>}
                    </li>
                  );
                })}
              </ol>
            )}
            <div className="ingest-meta">
              {/* Aşama listesi varken step / hata metni ilgili satırda gösterilir. */}
              <span>
                {showStages ? "" : phase.kind === "error" ? serverReason(lang, phase.message) : (job?.step ?? "…")}
              </span>
              {job && job.request_count > 0 && <span>{t("ingest.requests", { n: fmtNumber(job.request_count) })}</span>}
            </div>
            {phase.kind === "error" && phase.hint && <p className="state-hint ingest-hint">{phase.hint}</p>}
            {warnings.length > 0 && (
              <ul className="ingest-warnings" aria-label={t("ingest.warnings")}>
                {warnings.map((w) => (
                  <li key={w}>
                    <LuTriangleAlert aria-hidden="true" />
                    <span>{w}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </div>
  );
}

/**
 * v1.14: yabancı özel ihraççı (20-F / 40-F / 6-K) için sakin kapsam bilgisi. Bir sistem arızası
 * değildir: kırmızı hata kartı, aşama listesi ve Yeniden dene yoktur. Metin `error_info`'dan
 * arayüz dilinde kurulur; sunucunun Türkçe `error` metni gösterilmez.
 */
function ForeignFilerNotice({ info, ticker, keptData }: { info: ForeignFilerInfo; ticker: string; keptData: boolean }) {
  const { t } = useI18n();
  const titleId = useId();
  const url = edgarFilingsUrl(info.cik, info.annual_form);
  const subject = foreignFilerSubject(info, ticker, t("ingest.foreign.thisCompany"));
  return (
    <section className="scope-note" aria-labelledby={titleId}>
      <LuInfo className="scope-note-icon" aria-hidden="true" />
      <div className="scope-note-body">
        <h2 id={titleId} className="scope-note-title">
          {t("ingest.foreign.title")}
        </h2>
        {foreignFilerParagraphs(info, subject).map((p) => (
          <p key={p.key}>{t(p.key, p.vars)}</p>
        ))}
        {keptData && <p>{t("ingest.foreign.keptData")}</p>}
        {url && (
          <p className="scope-note-link">
            <a href={url} target="_blank" rel="noopener noreferrer">
              {t("ingest.foreign.edgarLink")}
              <LuExternalLink aria-hidden="true" />
              <span className="sr-only"> {t("ingest.foreign.newTab")}</span>
            </a>
          </p>
        )}
      </div>
    </section>
  );
}
