// "Bu skor nasıl test edildi?" (api-contract v1.12 `validation`; FR-11, NFR-06, NFR-12).
// Hiç bilmeyen bir okur için sade anlatım önce gelir: testin nasıl yapıldığı (sayılar
// `validation.sample`'dan), her sonuç için AUC'nin sezgisel karşılığı ("100 denemede yaklaşık
// 82 kez") ve 50 (yazı-tura) – 100 (kusursuz) ölçeğinde nokta + %95 aralık çizgisi, yalnızca
// kârlılığa (ROA) bakmakla karşılaştırma cümlesi, küçük örneklem uyarısı, TTM cümlesi ve
// "bu ne anlama gelmez" satırı. AUC, aralıklar, ΔAUC, yöntem tanımı ve sunucu özeti katlanır
// "Teknik ayrıntılar" bölümündedir. `validation.doc` (dosya yolu) arayüzde gösterilmez.
// `applies=false` ise neden öne çıkar; sonuçlar soluk ve "bu skora uygulanmaz" diye işaretlenir.
// Renk tek başına anlam taşımaz: her değer metinle de verilir, grafiklerde aria-label vardır.
import { useId, useState } from "react";
import { scaleLinear } from "d3-scale";
import { LuChevronDown, LuInfo } from "react-icons/lu";
import { fmtNumber } from "../format";
import { serverReason, useI18n } from "../i18n";
import type { MsgKey } from "../i18n";
import { useElementWidth } from "../lib/useElementWidth";
import type { ScoreValidation as Validation, ValidationOutcome } from "../types";
import { cx } from "./ui";

const VERDICTS = new Set(["better", "worse", "not_distinguishable"]);
const OUTCOMES = new Set(["loss_next_year", "profit_to_loss", "bankruptcy_24m"]);

/** Olaylı şirket sayısı bunun altındaysa sonuç "kesin değildir" uyarısı taşır. */
export const SMALL_SAMPLE_COMPANIES = 30;

function signed(v: number, digits: number): string {
  const s = fmtNumber(Math.abs(v), digits);
  return v > 0 ? `+${s}` : v < 0 ? `−${s}` : s;
}

/** AUC → "100 denemede kaç kez" (yuvarlanmış tam sayı). */
const per100 = (auc: number) => Math.round(auc * 100);

/**
 * 50 (yazı-tura) – 100 (kusursuz) yatay ölçek: nokta = AUC, kalın çizgi = %95 aralık,
 * 50'de kesikli "yazı-tura" çizgisi. Alt sınır 50'nin altına düşerse ölçek sola genişler.
 */
function ChanceScale({ o, muted }: { o: ValidationOutcome; muted: boolean }) {
  const { t } = useI18n();
  const [ref, width] = useElementWidth<HTMLDivElement>();
  const n = per100(o.auc);
  const lo = per100(o.auc_ci[0]);
  const hi = per100(o.auc_ci[1]);
  const min = Math.min(50, Math.floor(Math.min(lo, n) / 10) * 10);
  const h = 64;
  const padX = 10;
  const x = scaleLinear()
    .domain([min, 100])
    .range([padX, Math.max(padX + 1, width - padX)])
    .clamp(true);
  const trackY = 24;
  const ticks = min < 50 ? [min, 50, 75, 100] : [50, 75, 100];
  const label = t("val.scaleAria", { n: fmtNumber(n), lo: fmtNumber(lo), hi: fmtNumber(hi) });

  return (
    <div className={cx("val-scale", muted && "is-na")} ref={ref} style={{ height: h }}>
      {width > 0 && (
        <svg width={width} height={h} viewBox={`0 0 ${width} ${h}`} role="img" aria-label={label}>
          <line className="val-track" x1={x(min)} x2={x(100)} y1={trackY} y2={trackY} />
          <line className="val-chance" x1={x(50)} x2={x(50)} y1={trackY - 12} y2={trackY + 8} />
          {ticks.map((v) => (
            <g key={v}>
              <line className="scale-tick" x1={x(v)} x2={x(v)} y1={trackY + 4} y2={trackY + 8} />
              <text
                className="scale-label"
                x={x(v)}
                y={trackY + 22}
                textAnchor={v === min ? "start" : v === 100 ? "end" : "middle"}
              >
                {String(v)}
              </text>
            </g>
          ))}
          {/* Sözlü uç etiketleri ayrı satırda: 50'nin altına genişleyen ölçekte sayılarla çakışmaz. */}
          <text className="scale-label" x={x(50)} y={trackY + 36} textAnchor={min < 50 ? "middle" : "start"}>
            {t("val.chance")}
          </text>
          <text className="scale-label" x={x(100)} y={trackY + 36} textAnchor="end">
            {t("val.perfect")}
          </text>
          <line className="val-ci-bar" x1={x(lo)} x2={x(hi)} y1={trackY} y2={trackY} />
          <circle className="val-dot" cx={x(n)} cy={trackY} r={5.5} />
          <text className="val-dot-label" x={x(n)} y={trackY - 10} textAnchor="middle">
            {fmtNumber(n)}
          </text>
        </svg>
      )}
    </div>
  );
}

function OutcomeResult({ o, applies }: { o: ValidationOutcome; applies: boolean }) {
  const { t } = useI18n();
  const known = OUTCOMES.has(o.key);
  const title = known ? t(`val.outcome.${o.key}` as MsgKey) : o.label;
  const vars = {
    n: fmtNumber(per100(o.auc)),
    lo: fmtNumber(per100(o.auc_ci[0])),
    hi: fmtNumber(per100(o.auc_ci[1])),
    label: o.label,
  };
  const verdict = String(o.vs_roa.verdict);
  const small = o.events_companies < SMALL_SAMPLE_COMPANIES;
  return (
    <li className="val-res">
      <h4 className="val-res-title">{title}</h4>
      <p className="val-plain">
        {t((known ? `val.plain.${o.key}` : "val.plain.other") as MsgKey, vars)} {t("val.range", vars)}{" "}
        {per100(o.auc) < 50 ? t("val.coinWorse") : t("val.coin")}
      </p>
      <ChanceScale o={o} muted={!applies} />
      {VERDICTS.has(verdict) && <p className="val-roa">{t(`val.roa.${verdict}` as MsgKey)}</p>}
      {small && (
        <p className="val-small" role="note">
          <LuInfo aria-hidden="true" />
          <span>
            {t((known ? `val.small.${o.key}` : "val.small.other") as MsgKey, {
              c: fmtNumber(o.events_companies),
              fy: fmtNumber(o.events_firm_years),
            })}
          </span>
        </p>
      )}
    </li>
  );
}

export function ScoreValidation({ validation: v }: { validation: Validation | null | undefined }) {
  const { t, lang } = useI18n();
  const [open, setOpen] = useState(false);
  const id = useId();
  if (!v) return null;

  const outcomeLabel = (o: ValidationOutcome) =>
    OUTCOMES.has(o.key) ? t(`val.outcome.${o.key}` as MsgKey) : o.label;
  const verdictLabel = (verdict: string) =>
    VERDICTS.has(verdict) ? t(`val.verdict.${verdict}` as MsgKey) : verdict;

  return (
    <section className={cx("val", !v.applies && "is-na")} aria-labelledby={`${id}-title`}>
      <h3 id={`${id}-title`} className="val-title">
        {t("val.title")}
      </h3>
      {!v.applies && (
        <p className="val-na" role="note">
          <LuInfo aria-hidden="true" />
          <span>
            <strong>{t("val.notApplies")}.</strong> {v.reason ? serverReason(lang, v.reason) : ""}
          </span>
        </p>
      )}

      <p className="val-lead">
        {t("val.lead", {
          companies: fmtNumber(v.sample.companies),
          period: v.sample.period,
        })}
        {v.sample.note && <> {t("val.sampleLimits", { note: serverReason(lang, v.sample.note) })}</>}
      </p>

      <div className={cx("val-results-wrap", !v.applies && "is-na")}>
        {!v.applies && <p className="val-na-tag">{t("val.notAppliesLead")}</p>}
        <ul className="val-results">
          {v.outcomes.map((o) => (
            <OutcomeResult key={o.key} o={o} applies={v.applies} />
          ))}
        </ul>
      </div>

      {v.basis_note ? (
        <p className="val-note">{serverReason(lang, v.basis_note)}</p>
      ) : (
        v.basis_tested === "annual+ttm" && <p className="val-note">{t("val.ttm")}</p>
      )}
      <p className="val-meaning">
        <strong>{t("val.meaningTitle")}</strong> {t("val.meaning")}
      </p>

      <button
        type="button"
        className="comp-toggle rel-how-toggle"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
      >
        <LuChevronDown aria-hidden="true" className="comp-chev" />
        {t("val.toggle")}
      </button>
      <div id={id} className="val-body" hidden={!open}>
        <p className="val-note">{serverReason(lang, v.summary)}</p>
        <div className="table-wrap">
          <table className={cx("data-table val-table", !v.applies && "is-na")}>
            <caption className="sr-only">
              {t("val.tableCaption")}
              {!v.applies ? ` (${t("val.notApplies")})` : ""}
            </caption>
            <thead>
              <tr>
                <th scope="col">{t("val.colOutcome")}</th>
                <th scope="col" className="num">
                  {t("val.colAuc")}
                </th>
                <th scope="col" className="num">
                  {t("val.colEvents")}
                </th>
                <th scope="col">{t("val.colRoa")}</th>
              </tr>
            </thead>
            <tbody>
              {v.outcomes.map((o) => (
                <tr key={o.key}>
                  <th scope="row">{outcomeLabel(o)}</th>
                  <td className="num">
                    <span className="val-auc">{fmtNumber(o.auc, 3)}</span>
                    <span className="val-ci">
                      {fmtNumber(o.auc_ci[0], 3)} – {fmtNumber(o.auc_ci[1], 3)}
                    </span>
                  </td>
                  <td className="num val-events">
                    {t("val.events", { fy: fmtNumber(o.events_firm_years), c: fmtNumber(o.events_companies) })}
                  </td>
                  <td>
                    <span className="val-verdict">{verdictLabel(String(o.vs_roa.verdict))}</span>
                    <span className="val-ci">
                      {t("val.delta", {
                        d: signed(o.vs_roa.delta_auc, 3),
                        lo: signed(o.vs_roa.ci[0], 3),
                        hi: signed(o.vs_roa.ci[1], 3),
                      })}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="panel-foot">
          {t("val.sample", {
            companies: fmtNumber(v.sample.companies),
            fy: fmtNumber(v.sample.firm_years),
            period: v.sample.period,
          })}{" "}
          {v.sample.note ? serverReason(lang, v.sample.note) : ""}
        </p>
        <p className="panel-foot">
          {t("val.tested", { d: serverReason(lang, v.tested_definition) })} {t("val.aucNote")}
        </p>
        <p className="panel-foot val-cite">{t(v.basis_tested === "annual+ttm" ? "val.cite" : "val.citeAnnual")}</p>
      </div>
    </section>
  );
}
