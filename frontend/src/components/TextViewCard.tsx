// Metinsel risk görünümü (api-contract v1.12 `text_view`; FR-08, FR-09, FR-11 sapma notu, NFR-06).
// Puansızdır ve skora girmez: ton değerleri ve risk bölümü değişimi yalnızca betimlenir. Bilinçli
// olarak iyi / kötü rengi, bant veya puan YOKTUR (nötr mürekkep). `note` her zaman görünür; her
// değer kaynak başvurusuyla (form, tarih, accession, EDGAR bağlantısı) gösterilir.
import { LuArrowRight, LuExternalLink, LuInfo } from "react-icons/lu";
import { edgarFilingUrl } from "../api";
import { fmtDate, fmtNumber, fmtPercent, fmtTone } from "../format";
import { serverReason, useI18n } from "../i18n";
import { hrefFor } from "../router";
import type { TextView, TextViewFiling } from "../types";
import { FormBadge, Panel, Tip } from "./ui";

/** Ton modelinin FinBERT olup olmadığı (reliability: adında "finbert" geçmiyorsa yedek). */
function isFallbackModel(model: string | null | undefined): boolean {
  return !!model && !/finbert/i.test(model);
}

function FilingLink({ filing, cik }: { filing: TextViewFiling | null; cik: string }) {
  const { t } = useI18n();
  if (!filing || !filing.form) return null;
  return (
    <span className="tv-src">
      <FormBadge form={filing.form} />
      <span className="tnum">{fmtDate(filing.filing_date)}</span>
      {filing.accession_no && (
        <a
          className="icon-link"
          href={edgarFilingUrl(cik, filing.accession_no)}
          target="_blank"
          rel="noreferrer"
          aria-label={t("common.openEdgar", { form: filing.form })}
          title={filing.accession_no}
        >
          <LuExternalLink aria-hidden="true" />
        </a>
      )}
    </span>
  );
}

/** Ton değeri: nötr mürekkep, kaynak ipucuyla (accession). */
function ToneValue({ value, filing }: { value: number | null; filing: TextViewFiling | null }) {
  const { t } = useI18n();
  if (value === null) return <span className="muted">—</span>;
  if (!filing?.accession_no) return <span className="tv-num">{fmtTone(value)}</span>;
  return (
    <Tip
      mark
      align="end"
      className="tv-num"
      content={
        <span className="src-tip">
          <span className="src-tip-value">{fmtTone(value)}</span>
          <span className="src-tip-grid">
            <span>{t("score.filing")}</span>
            <span>{filing.form}</span>
            <span>{t("filings.accession")}</span>
            <span className="tnum">{filing.accession_no}</span>
            <span>{t("score.filed")}</span>
            <span>{fmtDate(filing.filing_date)}</span>
          </span>
        </span>
      }
    >
      {fmtTone(value)}
    </Tip>
  );
}

export function TextViewCard({ view, cik, ticker }: { view: TextView; cik: string; ticker: string }) {
  const { t, lang } = useI18n();
  const tone = view.tone;
  const rc = view.risk_change;

  return (
    <Panel className="tv-card" title={t("tv.title")}>
      <p className="tv-note" role="note">
        <LuInfo aria-hidden="true" />
        <span>
          {serverReason(lang, view.note)}
          {view.validated === false && <> {t("tv.notValidated")}</>}
        </span>
      </p>

      {view.status === "unavailable" ? (
        <div className="rel-unavailable" role="note">
          <LuInfo aria-hidden="true" />
          <div>
            <p className="rel-unavailable-title">{t("tv.unavailableTitle")}</p>
            {view.reason && <p>{serverReason(lang, view.reason)}</p>}
          </div>
        </div>
      ) : (
        <>
          <section className="tv-section" aria-labelledby="tv-tone-title">
            <div className="tv-section-head">
              <h3 id="tv-tone-title" className="rel-sub">
                {t("tv.tone")}
              </h3>
              {tone && (
                <a className="text-link" href={hrefFor({ name: "company", ticker, tab: "tone" })}>
                  {t("overview.viewDetails")}
                  <LuArrowRight aria-hidden="true" />
                </a>
              )}
            </div>
            {tone ? (
              <>
                <dl className="tv-rows">
                  <div className="tv-row">
                    <dt>{t("overview.mdnaTone")}</dt>
                    <dd className="tv-val">
                      <ToneValue value={tone.mdna_net_tone} filing={tone.mdna_filing} />
                    </dd>
                    <dd className="tv-from">
                      <FilingLink filing={tone.mdna_filing} cik={cik} />
                    </dd>
                  </div>
                  <div className="tv-row">
                    <dt>{t("overview.riskTone")}</dt>
                    <dd className="tv-val">
                      <ToneValue value={tone.risk_net_tone} filing={tone.risk_filing} />
                    </dd>
                    <dd className="tv-from">
                      <FilingLink filing={tone.risk_filing} cik={cik} />
                    </dd>
                  </div>
                </dl>
                <p className="panel-foot tv-foot">
                  {t("overview.toneScale")}.{" "}
                  {tone.model && t("overview.toneModel", { m: tone.model })}
                </p>
                {isFallbackModel(tone.model) && (
                  <p className="tv-fallback" role="note">
                    {t("tv.fallbackModel", { m: tone.model ?? "" })}
                  </p>
                )}
              </>
            ) : (
              <p className="muted-note">{t("tv.noTone")}</p>
            )}
          </section>

          <section className="tv-section" aria-labelledby="tv-risk-title">
            <div className="tv-section-head">
              <h3 id="tv-risk-title" className="rel-sub">
                {t("tv.riskChange")}
              </h3>
              {rc && (
                <a className="text-link" href={hrefFor({ name: "company", ticker, tab: "risk" })}>
                  {t("overview.viewDetails")}
                  <LuArrowRight aria-hidden="true" />
                </a>
              )}
            </div>
            {rc ? (
              <>
                <p className="tv-between">
                  <span>
                    {t("tv.riskBetween", {
                      old: fmtDate(rc.old_filing?.filing_date),
                      new: fmtDate(rc.new_filing?.filing_date),
                    })}
                  </span>
                  <FilingLink filing={rc.old_filing} cik={cik} />
                  <FilingLink filing={rc.new_filing} cik={cik} />
                </p>
                <dl className="tv-rows tv-counts">
                  <div className="tv-row">
                    <dt>{t("overview.added")}</dt>
                    <dd className="tv-val">{fmtNumber(rc.counts.added)}</dd>
                    <dd className="tv-from">
                      {rc.shares.added !== null && t("tv.ofNew", { pct: fmtPercent(rc.shares.added, 1) })}
                    </dd>
                  </div>
                  <div className="tv-row">
                    <dt>{t("overview.modified")}</dt>
                    <dd className="tv-val">{fmtNumber(rc.counts.modified)}</dd>
                    <dd className="tv-from">
                      {rc.shares.modified !== null && t("tv.ofNew", { pct: fmtPercent(rc.shares.modified, 1) })}
                    </dd>
                  </div>
                  <div className="tv-row">
                    <dt>{t("overview.removed")}</dt>
                    <dd className="tv-val">{fmtNumber(rc.counts.removed)}</dd>
                    <dd className="tv-from">
                      {rc.shares.removed !== null && t("tv.ofOld", { pct: fmtPercent(rc.shares.removed, 1) })}
                    </dd>
                  </div>
                  <div className="tv-row">
                    <dt>{t("overview.unchanged")}</dt>
                    <dd className="tv-val">{fmtNumber(rc.counts.unchanged)}</dd>
                    <dd className="tv-from" />
                  </div>
                  <div className="tv-row tv-sim">
                    <dt>{t("tv.similarity")}</dt>
                    <dd className="tv-val">{rc.section_similarity === null ? "—" : fmtNumber(rc.section_similarity, 2)}</dd>
                    <dd className="tv-from">{t("tv.similarityNote")}</dd>
                  </div>
                </dl>
                <p className="panel-foot tv-foot">
                  {t("tv.paragraphs", { n: fmtNumber(rc.new_paragraphs), m: fmtNumber(rc.old_paragraphs) })}
                  {rc.similarity_method ? ` · ${rc.similarity_method}` : ""}
                </p>
              </>
            ) : (
              <p className="muted-note">{t("overview.noRisk")}</p>
            )}
          </section>
        </>
      )}
    </Panel>
  );
}
