// Skor kartının üstündeki "Tarihler" satırı (api-contract v1.12 Arayüz; NFR-06):
// - Finansal dönem: as_of_period + basis; kaynak as_of_filing.form ve filing_date
// - Hesaplandı: computed_at (eski kayıtta / eski sunucuda yoksa gösterilmez)
// - SEC'teki son periyodik rapor: /freshness sec_latest (yalnızca 10-K/10-Q); 8-K'lar skoru etkilemez.
import { LuCircleAlert, LuCircleCheck, LuFileClock } from "react-icons/lu";
import { fmtBasisLine, fmtDate, fmtDateTime } from "../format";
import { useI18n } from "../i18n";
import type { ScoreSummary } from "../types";
import type { FreshnessState } from "./Freshness";
import { FormBadge, cx } from "./ui";

export function ScoreDates({ score, fresh }: { score: ScoreSummary | null; fresh?: FreshnessState }) {
  const { t } = useI18n();
  if (!score || (!score.as_of_period && !score.computed_at)) return null;
  const period = score.data_through ?? score.as_of_period;
  const filing = score.as_of_filing;

  // Tazelik: eski sunucuda (uç nokta yok → data null) öğe gösterilmez.
  const showSec = fresh !== undefined && !(fresh.status === "success" && fresh.data === null);
  let secBody = <span className="muted">{t("fresh.checking")}</span>;
  if (fresh?.status === "error" || (fresh?.status === "success" && fresh.data && fresh.data.stale === null)) {
    const latest = fresh.status === "success" ? fresh.data?.sec_latest : null;
    secBody = (
      <>
        {latest && (
          <span className="dates-val">
            <FormBadge form={latest.form} /> {fmtDate(latest.filing_date)}
          </span>
        )}
        <span className="dates-status tone-text-warning">
          <LuCircleAlert aria-hidden="true" />
          {t("fresh.unknown")}
        </span>
      </>
    );
  } else if (fresh?.status === "success" && fresh.data) {
    const f = fresh.data;
    secBody = (
      <>
        {f.sec_latest ? (
          <span className="dates-val">
            <FormBadge form={f.sec_latest.form} /> {fmtDate(f.sec_latest.filing_date)}
          </span>
        ) : (
          <span className="muted">—</span>
        )}
        <span className={cx("dates-status", f.stale ? "tone-text-warning" : "tone-text-positive")}>
          {f.stale ? <LuFileClock aria-hidden="true" /> : <LuCircleCheck aria-hidden="true" />}
          {f.stale ? t("fresh.stale") : t("fresh.current")}
        </span>
      </>
    );
  }

  return (
    <dl className="score-dates" aria-label={t("dates.label")}>
      {period && (
        <div className="dates-item">
          <dt>{t("dates.period")}</dt>
          <dd className="dates-val">{fmtBasisLine(score.basis, period)}</dd>
          {filing && (
            <dd className="dates-sub">
              {t("dates.periodSource", { form: filing.form, date: fmtDate(filing.filing_date) })}
            </dd>
          )}
        </div>
      )}
      {score.computed_at && (
        <div className="dates-item">
          <dt>{t("dates.computed")}</dt>
          <dd className="dates-val">{fmtDateTime(score.computed_at)}</dd>
        </div>
      )}
      {showSec && (
        <div className="dates-item">
          <dt>{t("dates.secLatest")}</dt>
          <dd className="dates-line">{secBody}</dd>
          <dd className="dates-sub">{t("dates.no8k")}</dd>
        </div>
      )}
    </dl>
  );
}
