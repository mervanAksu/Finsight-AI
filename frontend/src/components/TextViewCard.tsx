// Metinsel risk görünümü (api-contract v1.12 `text_view`; FR-08, FR-09, FR-11 sapma notu, NFR-06).
// Puansızdır ve skora girmez: ton değerleri ve risk bölümü değişimi yalnızca betimlenir.
// Kartın başında `text_view` verisinden üretilen 2–3 cümlelik sade özet vardır; sözlü bantlar
// (`lib/textBands.ts`) iyi / kötü yargısı taşımaz, nötr mürekkeple yazılır. Risk değişimi yeni
// bölümün paragraf bileşimini gösteren yığılmış yatay çubukla verilir (etiketler görünür).
// Kaynak izlenebilirliği (NFR-06): ton değerinin ipucunda accession; form, tarih ve EDGAR
// bağlantıları, model, yöntem ve ölçek katlanır "Kaynak ve yöntem" bölümündedir. `note` her
// zaman görünür.
import { useId, useState } from "react";
import { scaleLinear } from "d3-scale";
import { LuArrowRight, LuChevronDown, LuExternalLink, LuInfo } from "react-icons/lu";
import { edgarFilingUrl } from "../api";
import { fmtDate, fmtNumber, fmtPercent, fmtTone } from "../format";
import { serverReason, useI18n } from "../i18n";
import type { MsgKey, TFunc } from "../i18n";
import { useElementWidth } from "../lib/useElementWidth";
import { largestRemainderPercents, similarityBand, toneBand } from "../lib/textBands";
import { hrefFor } from "../router";
import type { TextView, TextViewFiling, TextViewRiskChange, TextViewTone } from "../types";
import { FormBadge, Panel, Tip } from "./ui";

/** Ton modelinin FinBERT olup olmadığı (reliability: adında "finbert" geçmiyorsa yedek). */
function isFallbackModel(model: string | null | undefined): boolean {
  return !!model && !/finbert/i.test(model);
}

function FilingLink({ filing, cik }: { filing: TextViewFiling | null; cik: string }) {
  const { t } = useI18n();
  if (!filing || !filing.form) return <span className="muted">—</span>;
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

/** Ton bandının sözlü karşılığı; sonlu olmayan değerde bant yazılmaz (null). */
function toneWord(t: TFunc, x: number | null | undefined): string | null {
  const b = toneBand(x);
  return b ? t(`tv.band.${b}` as MsgKey) : null;
}

/**
 * Kartın başındaki sade özet cümleleri (yalnızca veriden; eksik alan cümleyi düşürür).
 * Benzerlik (metnin bütünü) ile paragraf sayıları (paragraf düzeyi) iki ayrı ölçüdür; cümle
 * bunu ayrı ayrı söyler. Bantlar gösterilen (2 ondalık) değerden hesaplanır (textBands).
 */
function summarySentences(t: TFunc, tone: TextViewTone | null, rc: TextViewRiskChange | null): string[] {
  const out: string[] = [];
  if (rc) {
    const sb = similarityBand(rc.section_similarity);
    const head =
      sb === null
        ? t("tv.sum.simNull")
        : t(`tv.sum.sim.${sb}` as MsgKey, { s: fmtNumber(rc.section_similarity, 2) });
    const counts = t("tv.sum.counts", {
      a: fmtNumber(rc.counts.added),
      m: fmtNumber(rc.counts.modified),
      r: fmtNumber(rc.counts.removed),
    });
    out.push(`${head} ${counts}`);
  }
  if (tone) {
    const m = toneWord(t, tone.mdna_net_tone);
    const r = toneWord(t, tone.risk_net_tone);
    let s = "";
    if (m && r) s = t("tv.sum.toneBoth", { m, r });
    else if (m) s = t("tv.sum.toneMdna", { m });
    else if (r) s = t("tv.sum.toneRisk", { r });
    // Yalnızca risk tonu bandı hafif veya belirgin olumsuzken eklenir.
    const rb = toneBand(tone.risk_net_tone);
    if (rb === "mildNeg" || rb === "markedNeg") s += ` ${t("tv.sum.riskNature")}`;
    if (s) out.push(s.trim());
  }
  return out;
}

/** Yeni risk bölümünün paragraf bileşimi: değişmeyen / değişen / eklenen (yığılmış yatay çubuk). */
function RiskMix({ rc }: { rc: TextViewRiskChange }) {
  const { t } = useI18n();
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const total = rc.new_paragraphs;
  const parts = [
    { key: "unchanged", label: t("overview.unchanged"), n: rc.counts.unchanged, cls: "seg-unch" },
    { key: "modified", label: t("overview.modified"), n: rc.counts.modified, cls: "seg-mod" },
    { key: "added", label: t("overview.added"), n: rc.counts.added, cls: "seg-add" },
  ];
  // Yüzdeler en büyük kalan yöntemiyle 100'e tamamlanır (yuvarlama toplamı 99/101 yapmasın).
  const pcts = largestRemainderPercents(parts.map((p) => p.n));
  const pct = (i: number) => {
    const v = pcts[i];
    return v === null || v === undefined ? "—" : fmtPercent(v / 100, 0);
  };
  const h = 18;
  const x = scaleLinear()
    .domain([0, Math.max(1, total)])
    .range([0, Math.max(1, width)]);
  let acc = 0;
  const segs = parts.map((p) => {
    const s = { ...p, x0: x(acc), w: x(acc + p.n) - x(acc) };
    acc += p.n;
    return s;
  });
  const aria = t("tv.mixAria", {
    n: fmtNumber(total),
    list: parts.map((p, i) => `${p.label} ${fmtNumber(p.n)} (${pct(i)})`).join(", "),
  });

  return (
    <figure className="tv-mix">
      <figcaption className="tv-mix-cap">{t(total === 1 ? "tv.mixCaption1" : "tv.mixCaption", { n: fmtNumber(total) })}</figcaption>
      {/* Ekran okuyucu için bileşim her zaman metin olarak da verilir (genişlik henüz ölçülmemişken de). */}
      <p className="sr-only">{aria}</p>
      <div className="tv-mix-bar" ref={ref} style={{ height: h }}>
        {width > 0 && total > 0 && (
          <svg width={width} height={h} viewBox={`0 0 ${width} ${h}`} aria-hidden="true">
            {segs
              .filter((s) => s.n > 0)
              .map((s) => (
                <rect key={s.key} className={`tv-seg ${s.cls}`} x={s.x0} y={0} width={Math.max(0, s.w - 1)} height={h} rx={1} />
              ))}
          </svg>
        )}
      </div>
      <ul className="tv-mix-legend" aria-hidden="true">
        {parts.map((p, i) => (
          <li key={p.key}>
            <span className={`tv-swatch ${p.cls}`} />
            <span className="tv-mix-label">{p.label}</span>
            <span className="tv-mix-n">{fmtNumber(p.n)}</span>
            <span className="tv-mix-pct">{pct(i)}</span>
          </li>
        ))}
      </ul>
    </figure>
  );
}

export function TextViewCard({ view, cik, ticker }: { view: TextView; cik: string; ticker: string }) {
  const { t, lang } = useI18n();
  const [open, setOpen] = useState(false);
  const srcId = useId();
  const tone = view.tone;
  const rc = view.risk_change;
  const ok = view.status !== "unavailable";
  const sentences = ok ? summarySentences(t, tone, rc) : [];
  const toneRows: Array<{ key: string; label: string; value: number | null; filing: TextViewFiling | null }> = tone
    ? [
        { key: "mdna", label: t("overview.mdnaTone"), value: tone.mdna_net_tone, filing: tone.mdna_filing },
        { key: "risk", label: t("overview.riskTone"), value: tone.risk_net_tone, filing: tone.risk_filing },
      ]
    : [];

  return (
    <Panel className="tv-card" title={t("tv.title")}>
      <div className="tv-summary">
        <p className="tv-note" role="note">
          <LuInfo aria-hidden="true" />
          <span>
            {serverReason(lang, view.note)}
            {view.validated === false && <> {t("tv.notValidated")}</>}
          </span>
        </p>
        {sentences.map((s) => (
          <p key={s} className="tv-sum">
            {s}
          </p>
        ))}
      </div>

      {!ok ? (
        <div className="rel-unavailable" role="note">
          <LuInfo aria-hidden="true" />
          <div>
            <p className="rel-unavailable-title">{t("tv.unavailableTitle")}</p>
            {view.reason && <p>{serverReason(lang, view.reason)}</p>}
          </div>
        </div>
      ) : (
        <>
          <section className="tv-section" aria-labelledby={`${srcId}-tone`}>
            <h3 id={`${srcId}-tone`} className="rel-sub">
              {t("tv.tone")}
            </h3>
            {tone ? (
              <>
                <dl className="tv-rows">
                  {toneRows.map((r) => (
                    <div className="tv-row" key={r.key}>
                      <dt>{r.label}</dt>
                      <dd className="tv-band">{toneWord(t, r.value) ?? ""}</dd>
                      <dd className="tv-val">
                        <ToneValue value={r.value} filing={r.filing} />
                      </dd>
                    </div>
                  ))}
                </dl>
                {isFallbackModel(tone.model) && (
                  <p className="tv-fallback" role="note">
                    {t("tv.fallbackModel", { m: tone.model ?? "" })}
                  </p>
                )}
                <a className="text-link tv-more" href={hrefFor({ name: "company", ticker, tab: "tone" })}>
                  {t("tv.toneLink")}
                  <LuArrowRight aria-hidden="true" />
                </a>
              </>
            ) : (
              <p className="muted-note">{t("tv.noTone")}</p>
            )}
          </section>

          <section className="tv-section" aria-labelledby={`${srcId}-risk`}>
            <h3 id={`${srcId}-risk`} className="rel-sub">
              {t("tv.riskChange")}
            </h3>
            {rc ? (
              <>
                {rc.old_filing?.filing_date && rc.new_filing?.filing_date && (
                  <p className="tv-compared-line">
                    {t("tv.comparedLine", {
                      old: fmtDate(rc.old_filing.filing_date),
                      of: rc.old_filing.form ?? "10-K",
                      new: fmtDate(rc.new_filing.filing_date),
                      nf: rc.new_filing.form ?? "10-K",
                    })}
                  </p>
                )}
                <RiskMix rc={rc} />
                <p className="tv-removed">
                  {t("tv.removedNote", { r: fmtNumber(rc.counts.removed), m: fmtNumber(rc.old_paragraphs) })}
                </p>
                <a className="text-link tv-more" href={hrefFor({ name: "company", ticker, tab: "risk" })}>
                  {t("tv.riskLink")}
                  <LuArrowRight aria-hidden="true" />
                </a>
              </>
            ) : (
              <p className="muted-note">{t("overview.noRisk")}</p>
            )}
          </section>

          {(tone || rc) && (
            <div className="tv-srcwrap">
              <button
                type="button"
                className="comp-toggle rel-how-toggle"
                aria-expanded={open}
                aria-controls={srcId}
                onClick={() => setOpen(!open)}
              >
                <LuChevronDown aria-hidden="true" className="comp-chev" />
                {t("tv.srcToggle")}
              </button>
              <div id={srcId} className="tv-src-body" hidden={!open}>
                {tone && (
                  <>
                    <h4 className="tv-src-title">{t("tv.tone")}</h4>
                    <dl className="tv-meta">
                      <div>
                        <dt>{t("overview.mdnaTone")}</dt>
                        <dd>
                          <FilingLink filing={tone.mdna_filing} cik={cik} />
                        </dd>
                      </div>
                      <div>
                        <dt>{t("overview.riskTone")}</dt>
                        <dd>
                          <FilingLink filing={tone.risk_filing} cik={cik} />
                        </dd>
                      </div>
                      {tone.model && (
                        <div>
                          <dt>{t("tv.model")}</dt>
                          <dd className="tnum">{tone.model}</dd>
                        </div>
                      )}
                      <div>
                        <dt>{t("tv.scale")}</dt>
                        <dd>{t("overview.toneScale")}.</dd>
                      </div>
                      <div>
                        <dt>{t("tv.bands")}</dt>
                        <dd>{t("tv.toneBandsNote")}</dd>
                      </div>
                    </dl>
                  </>
                )}
                {rc && (
                  <>
                    <h4 className="tv-src-title">{t("tv.riskChange")}</h4>
                    <dl className="tv-meta">
                      <div>
                        <dt>{t("tv.compared")}</dt>
                        <dd className="tv-compared">
                          <FilingLink filing={rc.old_filing} cik={cik} />
                          <span aria-hidden="true">→</span>
                          <FilingLink filing={rc.new_filing} cik={cik} />
                        </dd>
                      </div>
                      <div>
                        <dt>{t("tv.paragraphsTerm")}</dt>
                        <dd>{t("tv.paragraphs", { n: fmtNumber(rc.new_paragraphs), m: fmtNumber(rc.old_paragraphs) })}</dd>
                      </div>
                      <div>
                        <dt>{t("tv.similarity")}</dt>
                        <dd>
                          <span className="tnum">{rc.section_similarity === null ? "—" : fmtNumber(rc.section_similarity, 2)}</span>
                          {rc.similarity_method ? ` · ${rc.similarity_method}` : ""}. {t("tv.similarityNote")}
                        </dd>
                      </div>
                      <div>
                        <dt>{t("tv.bands")}</dt>
                        <dd>{t("tv.simBandsNote")}</dd>
                      </div>
                    </dl>
                  </>
                )}
              </div>
            </div>
          )}
        </>
      )}
    </Panel>
  );
}
