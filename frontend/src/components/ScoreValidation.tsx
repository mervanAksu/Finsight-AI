// "Bu skor nasıl test edildi?" (api-contract v1.12 `validation`; FR-11, NFR-06, NFR-12).
// Tek satır özet her zaman görünür; ayrıntılı tablo (3 sonuç, AUC ve %95 aralık, olay sayısı,
// ROA karşılaştırması) açılır. `applies=false` (eski yöntemle hesaplanmış veya toplamı olmayan
// skor) ise neden öne çıkar ve sonuçlar "bu skora uygulanmaz" diye işaretlenir. ROA karşılaştırma
// yargısı renk değil metinle verilir.
import { useId, useState } from "react";
import { LuChevronDown, LuInfo } from "react-icons/lu";
import { fmtNumber } from "../format";
import { serverReason, useI18n } from "../i18n";
import type { MsgKey } from "../i18n";
import type { ScoreValidation as Validation, ValidationOutcome } from "../types";
import { cx } from "./ui";

const VERDICTS = new Set(["better", "worse", "not_distinguishable"]);
const OUTCOMES = new Set(["loss_next_year", "profit_to_loss", "bankruptcy_24m"]);

function signed(v: number, digits: number): string {
  const s = fmtNumber(Math.abs(v), digits);
  return v > 0 ? `+${s}` : v < 0 ? `−${s}` : s;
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
      <h3 id={`${id}-title`} className="rel-sub">
        {t("val.title")}
      </h3>
      {v.applies ? (
        <p className="val-summary">{serverReason(lang, v.summary)}</p>
      ) : (
        <p className="val-na" role="note">
          <LuInfo aria-hidden="true" />
          <span>
            <strong>{t("val.notApplies")}.</strong> {v.reason ? serverReason(lang, v.reason) : ""}
          </span>
        </p>
      )}
      {v.applies && v.basis_note && <p className="val-note">{serverReason(lang, v.basis_note)}</p>}

      <button
        type="button"
        className="comp-toggle rel-how-toggle"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
      >
        <LuChevronDown aria-hidden="true" className="comp-chev" />
        {t("val.toggle")}
        {!v.applies && <span className="val-na-tag">{t("val.notApplies")}</span>}
      </button>
      <div id={id} className="val-body" hidden={!open}>
        {!v.applies && (
          <p className="val-note">
            {t("val.notAppliesLead")} {serverReason(lang, v.summary)}
          </p>
        )}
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
          {t("val.tested", { d: serverReason(lang, v.tested_definition) })} {t("val.aucNote")}{" "}
          {t("val.doc", { doc: v.doc })}
        </p>
      </div>
    </section>
  );
}
