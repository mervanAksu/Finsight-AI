// Yöntem duyarlılığı kartı (eski adı "Skor güvenilirliği"; api-contract v1.9 + v1.12, FR-11,
// NFR-06, NFR-12): ağırlık / eşik seçimine duyarlılık aralığı (Monte Carlo, Paket A), bant
// kararlılığı, en yakın bant sınırı, tanımlı uyarı kontrolleri (Paket D) ve v1.12 kontrol listesi
// (`checks`). "Güven aralığı değildir" notu her zaman görünür. Yalnızca ölçer ve uyarır; yatırım
// tavsiyesi dili kullanılmaz.
import { useId, useState } from "react";
import { LuChevronDown, LuCircleAlert, LuCircleCheck, LuCircleMinus, LuExternalLink, LuInfo } from "react-icons/lu";
import { edgarFilingUrl } from "../api";
import { fmtDate, fmtMoneyShort, fmtNumber, fmtPercent, fmtScore } from "../format";
import type { Tone } from "../format";
import {
  bandLabel,
  caveatMessage,
  checkLabel,
  componentLabel,
  indicatorLabel,
  metricLabel,
  reliabilityExplanation,
  reliabilityReason,
  serverReason,
  useI18n,
} from "../i18n";
import type { Lang, MsgKey } from "../i18n";
import {
  CAPITAL_CHECK_CODE,
  comparatorSymbol,
  contextRows,
  formatContextValue,
  formatThreshold,
  hasContext,
  capitalCheckNote,
  checklistCounts,
  countNotEvaluated,
  OUT_OF_SCOPE_REASONS,
  yearOf,
} from "../lib/capitalContext";
import type { ContextKey, ContextRow } from "../lib/capitalContext";
import type { CapitalContext, ReliabilityCaveat, ReliabilityCheck, ScoreComponent, ScoreReliability } from "../types";
import { FormBadge, Panel, cx } from "./ui";

/** Bantlar düşükten yükseğe; sınırlar 45 / 60 / 75 (financial-analysis §3). */
const BANDS: Array<{ name: string; tone: Tone }> = [
  { name: "Zayıf", tone: "negative" },
  { name: "İzlenmeli", tone: "warning" },
  { name: "Dengeli", tone: "accent" },
  { name: "Güçlü", tone: "positive" },
];
const EDGES = [45, 60, 75];

const LEVEL_TONE: Record<"high" | "medium" | "low", Tone> = { high: "positive", medium: "warning", low: "negative" };
const SEVERITY_ORDER: Record<string, number> = { high: 0, medium: 1, info: 2 };

/**
 * rel.noCaveats: parantez içi yalnızca değerlendirilemeyen kontrol varken yazılır (sözleşme v1.12).
 * v1.16: veri eksikliği ve kapsam dışı (finansal sektör / özkaynak ≤ 0) ayrı ifade edilir.
 */
function noCaveatsText(template: string, n: number, details: string[]): string {
  const body = details.length ? template.replace("{detail}", details.join("; ")) : template.replace(/\s*\(\{detail\}\)/, "");
  return body.replace("{n}", fmtNumber(n, 0));
}

/** v1.16: bağlam göstergesinin eşiği (kanıttaki `thresholds` nesnesi veya düz eşik anahtarı). */
const EVIDENCE_THRESHOLD_KEY: Record<string, string> = {
  equity_to_assets: "equity_to_assets_q20",
  shareholder_distributions_3y_to_equity: "distributions_to_equity",
  interest_coverage: "interest_coverage",
};
function evidenceThreshold(evidence: Record<string, unknown>, key: string): number | null {
  const tk = EVIDENCE_THRESHOLD_KEY[key];
  if (!tk) return null;
  const nested = evidence.thresholds;
  const v = nested && typeof nested === "object" ? (nested as Record<string, unknown>)[tk] : undefined;
  if (typeof v === "number" && Number.isFinite(v)) return v;
  const flat = tk !== key ? evidence[tk] : undefined; // düz "interest_coverage" göstergenin kendisidir
  return typeof flat === "number" && Number.isFinite(flat) ? flat : null;
}

/** Kanıt değerinde para birimli kalemler (sözleşme tablosundaki koşulların girdileri). */
// Kanıt anahtarları ve birimleri: docs/api-contract.md v1.9 "evidence anahtarları" tablosu.
const MONEY_KEYS = new Set([
  "revenue",
  "net_income",
  "operating_income",
  "operating_cash_flow",
  "total_assets",
  "total_liabilities",
  "stockholders_equity",
]);
type Unit = "money" | "ratio" | "pp" | "points" | "text" | "times";
const EVIDENCE: Record<string, { unit: Unit; tr: string; en: string }> = {
  prior_total_assets: { unit: "money", tr: "Bir yıl önceki toplam varlık", en: "Total assets a year earlier" },
  net_margin: { unit: "ratio", tr: "Net kâr marjı", en: "Net margin" },
  operating_margin: { unit: "ratio", tr: "Faaliyet kâr marjı", en: "Operating margin" },
  difference: { unit: "pp", tr: "Marj farkı", en: "Margin gap" },
  accrual_ratio: { unit: "ratio", tr: "Tahakkuk / toplam varlık", en: "Accruals / total assets" },
  change: { unit: "ratio", tr: "Yıllık değişim", en: "Year-over-year change" },
  coverage: { unit: "ratio", tr: "Kapsam", en: "Coverage" },
  used_weight: { unit: "points", tr: "Kullanılan ağırlık", en: "Used weight" },
  total_weight: { unit: "points", tr: "Toplam ağırlık", en: "Total weight" },
  total: { unit: "points", tr: "Toplam skor", en: "Total score" },
  edge: { unit: "points", tr: "Bant sınırı", en: "Band edge" },
  distance: { unit: "points", tr: "Sınıra uzaklık", en: "Distance to edge" },
  period_end: { unit: "text", tr: "Dönem sonu", en: "Period end" },
  prior_period_end: { unit: "text", tr: "Önceki dönem sonu", en: "Prior period end" },
  sic: { unit: "text", tr: "SIC", en: "SIC" },
  tone_model: { unit: "text", tr: "Ton modeli", en: "Tone model" },
  // v1.16 capital_return_low_equity: üç gösterge ve eşikleri (düz anahtar veya `thresholds` nesnesi)
  equity_to_assets: { unit: "ratio", tr: "Özkaynak / varlık", en: "Equity / assets" },
  shareholder_distributions_3y_to_equity: { unit: "times", tr: "3 yıllık dağıtım / özkaynak", en: "3-year payouts / equity" },
  interest_coverage: { unit: "times", tr: "Faiz karşılama", en: "Interest coverage" },
  equity_to_assets_q20: { unit: "ratio", tr: "özkaynak / varlık eşiği", en: "equity / assets threshold" },
  distributions_to_equity: { unit: "times", tr: "dağıtım eşiği", en: "payout threshold" },
  cumulative_net_income_3y: { unit: "money", tr: "Son 3 yıl toplam net kâr", en: "3-year cumulative net income" },
};
/** `thresholds` nesnesi içindeki anahtarlar eşik olarak etiketlenir (interest_coverage burada eşiktir). */
const THRESHOLD_EVIDENCE: Record<string, { unit: "ratio" | "times"; tr: string; en: string }> = {
  equity_to_assets_q20: { unit: "ratio", tr: "özkaynak / varlık", en: "equity / assets" },
  distributions_to_equity: { unit: "times", tr: "dağıtım", en: "payouts" },
  interest_coverage: { unit: "times", tr: "faiz karşılama", en: "interest coverage" },
};

function evidenceItems(
  lang: Lang,
  evidence: ReliabilityCaveat["evidence"],
  compLabels?: Map<string, string>,
): string[] {
  if (!evidence) return [];
  const out: string[] = [];
  for (const [key, raw] of Object.entries(evidence)) {
    if (raw === null || raw === undefined) continue;
    const def = EVIDENCE[key];
    const label = def ? (lang === "en" ? def.en : def.tr) : key;
    if (key === "missing_components" && Array.isArray(raw)) {
      // Bileşen anahtarları (ör. "growth") etiketle gösterilir; TR etiketi bileşenlerden gelir.
      const names = raw.map((k) => {
        const key = String(k);
        return componentLabel(lang, key, compLabels?.get(key) ?? key);
      });
      if (names.length) out.push(`${lang === "en" ? "Missing" : "Eksik"}: ${names.join(", ")}`);
    } else if (key === "items" && Array.isArray(raw)) {
      // restated_data: ilk raporlanan → en son raporlanan değer.
      for (const it of raw as Array<Record<string, unknown>>) {
        const m = String(it.metric ?? "");
        const v = typeof it.value === "number" ? fmtMoneyShort(it.value) : "—";
        const o = typeof it.original_value === "number" ? fmtMoneyShort(it.original_value) : "—";
        const pe = typeof it.period_end === "string" ? fmtDate(it.period_end) : "—";
        out.push(`${metricLabel(lang, m, m)} (${pe}): ${o} → ${v}`);
      }
    } else if (key === "thresholds" && raw && typeof raw === "object" && !Array.isArray(raw)) {
      const parts: string[] = [];
      for (const [tk, tv] of Object.entries(raw as Record<string, unknown>)) {
        const td = THRESHOLD_EVIDENCE[tk];
        if (!td || typeof tv !== "number" || !Number.isFinite(tv)) continue;
        parts.push(`${lang === "en" ? td.en : td.tr} ${formatThreshold(tv, td.unit, lang)}`);
      }
      if (parts.length) out.push(`${lang === "en" ? "Thresholds" : "Eşikler"}: ${parts.join(", ")}`);
    } else if (typeof raw === "string") {
      out.push(`${label}: ${def?.unit === "text" && key.endsWith("period_end") ? fmtDate(raw) : raw}`);
    } else if (typeof raw !== "number") {
      continue; // tanımsız yapı: gösterilmez (ham nesne yazdırılmaz)
    } else if (MONEY_KEYS.has(key)) {
      out.push(`${metricLabel(lang, key, key)} ${fmtMoneyShort(raw)}`);
    } else if (def?.unit === "money") {
      out.push(`${label} ${fmtMoneyShort(raw)}`);
    } else if (def?.unit === "ratio" && key in EVIDENCE_THRESHOLD_KEY) {
      // Eşiğe yuvarlanıp eşit görünmesin (0,2755 → %27,55; eşik %27,6).
      out.push(`${label} ${formatContextValue(raw, "ratio", lang, evidenceThreshold(evidence, key))}`);
    } else if (def?.unit === "ratio") {
      out.push(`${label} ${fmtPercent(raw)}`);
    } else if (def?.unit === "times") {
      out.push(`${label} ${formatContextValue(raw, "times", lang, evidenceThreshold(evidence, key))}`);
    } else if (def?.unit === "pp") {
      // Marj farkı: yüzde puanı (ör. 0.07 → "7,0 yüzde puanı").
      out.push(`${label} ${fmtNumber(raw * 100, 1)} ${lang === "en" ? "percentage points" : "yüzde puanı"}`);
    } else if (def?.unit === "points") {
      out.push(`${label} ${fmtNumber(raw, Number.isInteger(raw) ? 0 : 1)}`);
    } else {
      out.push(`${label} ${fmtNumber(raw, Number.isInteger(raw) ? 0 : 2)}`);
    }
  }
  return out;
}

export function ReliabilityCard({
  reliability,
  band,
  components,
  cik,
}: {
  reliability: ScoreReliability | null | undefined;
  band: string | null;
  components: ScoreComponent[];
  cik: string;
}) {
  const { t, lang } = useI18n();
  // Eski sunucu (v1.9 öncesi): alan hiç yok → kart gösterilmez.
  if (!reliability) return null;

  if (reliability.status === "unavailable") {
    return (
      <Panel className="rel-card" title={t("rel.title")}>
        <div className="rel-unavailable" role="note">
          <LuInfo aria-hidden="true" />
          <div>
            <p className="rel-unavailable-title">{t("rel.unavailableTitle")}</p>
            <p>{reliability.reason ? reliabilityReason(lang, reliability.reason) : t("rel.unavailableDefault")}</p>
          </div>
        </div>
      </Panel>
    );
  }

  return <ReliabilityBody r={reliability} band={band} components={components} cik={cik} />;
}

function ReliabilityBody({
  r,
  band,
  components,
  cik,
}: {
  r: ScoreReliability;
  band: string | null;
  components: ScoreComponent[];
  cik: string;
}) {
  const { t, lang } = useI18n();
  const [howOpen, setHowOpen] = useState(false);
  const howId = useId();
  const checks = Array.isArray(r.checks) ? r.checks : null;
  const level = r.level;
  const notEval = countNotEvaluated(checks);
  const notEvalDetails = [
    ...(notEval.lackOfData ? [t("rel.noCaveatsSkipped", { m: fmtNumber(notEval.lackOfData, 0) })] : []),
    ...(notEval.outOfScope ? [t("rel.noCaveatsScope", { o: fmtNumber(notEval.outOfScope, 0) })] : []),
  ];
  const caveats = [...r.caveats].sort((a, b) => (SEVERITY_ORDER[a.severity] ?? 3) - (SEVERITY_ORDER[b.severity] ?? 3));

  // Doygun gösterge anahtarı → etiket (skor bileşenlerindeki göstergelerden).
  const indLabel = new Map<string, string>();
  const compLabels = new Map<string, string>(components.map((c) => [c.key, c.label]));
  for (const c of components) for (const ind of c.indicators) indLabel.set(ind.key, ind.label);
  const saturated = r.saturated_indicators.map((k) =>
    lang === "en" ? indicatorLabel(lang, k, indLabel.get(k) ?? k) : (indLabel.get(k) ?? k),
  );

  const edge = r.nearest_band_edge;
  const edgeIdx = edge ? EDGES.indexOf(edge.edge) : -1;
  const dist = r.band_distribution;
  const distList = dist
    ? BANDS.filter((b) => (dist[b.name] ?? 0) > 0).map((b) => `${bandLabel(lang, b.name)} ${fmtPercent(dist[b.name], 0)}`)
    : [];

  return (
    <Panel
      className="rel-card"
      title={t("rel.title")}
      subtitle={t("rel.lead")}
      actions={
        level ? (
          <span className={cx("rel-level", `tone-border-${LEVEL_TONE[level]}`)}>
            <span className="rel-level-k">{t("rel.level")}</span>
            <span className={cx("rel-level-v", `tone-text-${LEVEL_TONE[level]}`)}>{t(`rel.level.${level}` as MsgKey)}</span>
          </span>
        ) : undefined
      }
    >
      <p className="rel-hownot" role="note">
        <LuInfo aria-hidden="true" />
        <span>{t("rel.howNot")}</span>
      </p>

      <dl className="rel-facts">
        {r.interval && (
          <div className="rel-fact">
            <dt>{t("rel.interval")}</dt>
            <dd className="rel-fact-num">
              {fmtScore(r.interval.low)}–{fmtScore(r.interval.high)}
            </dd>
            <dd className="rel-fact-note">
              {t("rel.intervalNote", { n: fmtNumber(r.samples, 0), pct: fmtNumber(r.interval.level * 100, 0) })}
            </dd>
          </div>
        )}
        {r.band_stability !== null && (
          <div className="rel-fact">
            <dt>{t("rel.stability")}</dt>
            <dd className="rel-fact-num">{fmtPercent(r.band_stability, 0)}</dd>
            <dd className="rel-fact-note">
              {t("rel.stabilityNote", { band: bandLabel(lang, band) })}
            </dd>
          </div>
        )}
        {edge && (
          <div className="rel-fact">
            <dt>{t("rel.edge")}</dt>
            <dd className="rel-fact-num">{fmtNumber(edge.edge, 0)}</dd>
            <dd className="rel-fact-note">
              {t("rel.edgeNote", {
                d: fmtNumber(edge.distance, 1),
                lower: edgeIdx >= 0 ? bandLabel(lang, BANDS[edgeIdx].name) : "—",
                upper: edgeIdx >= 0 ? bandLabel(lang, BANDS[edgeIdx + 1].name) : "—",
              })}
            </dd>
          </div>
        )}
      </dl>

      {dist && distList.length > 0 && (
        <div className="rel-dist">
          <p className="rel-sub">{t("rel.distribution")}</p>
          <div className="rel-dist-bar" role="img" aria-label={t("rel.distributionLabel", { list: distList.join(", ") })}>
            {BANDS.map((b) =>
              (dist[b.name] ?? 0) > 0 ? (
                <span key={b.name} className={`rel-dist-seg tone-bg-${b.tone}`} style={{ flexGrow: dist[b.name], flexBasis: 0 }} />
              ) : null,
            )}
          </div>
          <ul className="rel-dist-legend" aria-hidden="true">
            {BANDS.filter((b) => (dist[b.name] ?? 0) > 0).map((b) => (
              <li key={b.name}>
                <span className={`rel-swatch tone-bg-${b.tone}`} />
                {bandLabel(lang, b.name)} <span className="tnum">{fmtPercent(dist[b.name], 0)}</span>
              </li>
            ))}
          </ul>
        </div>
      )}

      <div className="rel-caveats">
        <p className="rel-sub">{t("rel.caveats")}</p>
        {caveats.length === 0 ? (
          <p className="rel-none">
            {checks ? noCaveatsText(t("rel.noCaveats"), checks.length, notEvalDetails) : t("rel.noCaveatsLegacy")}
          </p>
        ) : (
          <ul className="rel-caveat-list">
            {caveats.map((c, i) => (
              <CaveatItem key={`${c.code}-${i}`} caveat={c} cik={cik} compLabels={compLabels} />
            ))}
          </ul>
        )}
      </div>

      {checks && checks.length > 0 && <CheckList checks={checks} context={r.context} />}

      {hasContext(r.context) && <CapitalContextSection ctx={r.context!} checks={checks} cik={cik} />}

      {saturated.length > 0 && <p className="rel-saturated">{t("rel.saturated", { list: saturated.join(", ") })}</p>}

      <div className="rel-how">
        <button
          type="button"
          className="comp-toggle rel-how-toggle"
          aria-expanded={howOpen}
          aria-controls={howId}
          onClick={() => setHowOpen(!howOpen)}
        >
          <LuChevronDown aria-hidden="true" className="comp-chev" />
          {t("rel.how")}
        </button>
        {/* Yazdırmada (FR-16) kapalı olsa da açık basılır: bkz. styles.css @media print .rel-how-body */}
        <div id={howId} className="rel-how-body" hidden={!howOpen}>
          {r.explanation && <p>{reliabilityExplanation(lang, r, band)}</p>}
          <p>
            {t("rel.howFixed", {
              n: fmtNumber(r.samples, 0),
              w: fmtNumber(r.perturbation.weight_points, 0),
              s: fmtNumber(r.perturbation.threshold_share * 100, 0),
            })}
          </p>
          <p className="rel-meta">
            {t("rel.meta", {
              method: r.method,
              n: fmtNumber(r.samples, 0),
              seed: String(r.seed),
              k: r.used_indicators === null ? "—" : fmtNumber(r.used_indicators, 0),
            })}
            {r.computed_with ? ` · ${t("score.weights")} ${r.computed_with.weights_version} · ${t("score.method")} ${r.computed_with.method_version}` : ""}
          </p>
        </div>
      </div>
    </Panel>
  );
}

/** v1.12: tanımlı kontrollerin tamamı (açılır); her kod tek satır tanım + durum (ikon + metin). */
function CheckList({ checks, context }: { checks: ReliabilityCheck[]; context?: CapitalContext | null }) {
  const { t, lang } = useI18n();
  // v1.16: sermaye kontrolü değerlendirilemediyse nedeni satırın altında (göstergelerden türetilir).
  const capitalNote = noteText(t, lang, capitalCheckNote(context, checks));
  const [open, setOpen] = useState(false);
  const id = useId();
  // v1.16: kapsam dışı (finansal sektör / özkaynak ≤ 0) "değerlendirilemedi"den ayrı sayılır
  // (sunucu açıklamasıyla tutarlı).
  const { n, k, s, o } = checklistCounts(checks);
  const isOutOfScope = (c: ReliabilityCheck) =>
    c.status === "not_evaluated" && typeof c.reason === "string" && OUT_OF_SCOPE_REASONS.has(c.reason.trim());
  const icon = (status: string) =>
    status === "triggered" ? (
      <LuCircleAlert aria-hidden="true" />
    ) : status === "clear" ? (
      <LuCircleCheck aria-hidden="true" />
    ) : (
      <LuCircleMinus aria-hidden="true" />
    );
  const statusKey = (status: string): MsgKey =>
    status === "triggered" ? "rel.check.triggered" : status === "clear" ? "rel.check.clear" : "rel.check.not_evaluated";
  return (
    <div className="rel-checks">
      <button
        type="button"
        className="comp-toggle rel-how-toggle"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
      >
        <LuChevronDown aria-hidden="true" className="comp-chev" />
        {o > 0 ? t("rel.checksScope", { n, k, s, o }) : t("rel.checks", { n, k, s })}
      </button>
      <ul id={id} className="rel-check-list" hidden={!open} aria-label={t("rel.checksLabel")}>
        {checks.map((c) => (
          <li key={c.code} className={cx("rel-check", `is-${c.status}`)}>
            <span className="rel-check-def">
              {checkLabel(lang, c.code)}
              {c.code === CAPITAL_CHECK_CODE && capitalNote && (
                <span className="rel-check-note">{capitalNote}</span>
              )}
            </span>
            <span className="rel-check-status">
              {icon(c.status)}
              {isOutOfScope(c) ? t("rel.check.out_of_scope") : t(statusKey(c.status))}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

function CaveatItem({
  caveat: c,
  cik,
  compLabels,
}: {
  caveat: ReliabilityCaveat;
  cik: string;
  compLabels: Map<string, string>;
}) {
  const { t, lang } = useI18n();
  const sevTone: Tone = c.severity === "high" ? "negative" : c.severity === "medium" ? "warning" : "accent";
  const ev = evidenceItems(lang, c.evidence, compLabels);
  return (
    <li className={cx("rel-caveat", `sev-${c.severity}`)}>
      <span className={cx("rel-sev", `tone-text-${sevTone}`)}>{t(`rel.sev.${c.severity}` as MsgKey)}</span>
      <p className="rel-caveat-msg">{caveatMessage(lang, c, c.message)}</p>
      {c.severity === "info" && <p className="rel-caveat-info">{t("rel.infoNote")}</p>}
      {ev.length > 0 && (
        <p className="rel-caveat-ev">
          {t("rel.evidence")}: <span className="tnum">{ev.join(" · ")}</span>
        </p>
      )}
      {c.source && (
        <p className="rel-caveat-src">
          <FormBadge form={c.source.form} />
          <span>{fmtDate(c.source.filing_date)}</span>
          <span className="tnum rel-acc">{c.source.accession_no}</span>
          <a
            className="icon-link"
            href={edgarFilingUrl(cik, c.source.accession_no)}
            target="_blank"
            rel="noreferrer"
            aria-label={t("rel.openEdgar", { form: c.source.form })}
          >
            <LuExternalLink aria-hidden="true" />
          </a>
        </p>
      )}
    </li>
  );
}

/**
 * v1.16: sermaye yapısı bağlamı (katlanır). Üç gösterge, eşik ve sade açıklama; skoru değiştirmez.
 * Eşiklerin kaynağı "Teknik ayrıntılar" altında düz metinle (dosya yolu gösterilmez).
 */
function CapitalContextSection({
  ctx,
  checks,
  cik,
}: {
  ctx: CapitalContext;
  checks: ReliabilityCheck[] | null;
  cik: string;
}) {
  const { t, lang } = useI18n();
  const [open, setOpen] = useState(false);
  const [techOpen, setTechOpen] = useState(false);
  const id = useId();
  const techId = useId();
  const rows = contextRows(ctx);
  // Eşikler sunucunun `thresholds` alanından (yoksa ön kayıttaki değerler; contextRows yedeği).
  const thr = Object.fromEntries(rows.map((r) => [r.key, r.threshold])) as Record<ContextKey, number>;
  const check = checks?.find((c) => c.code === CAPITAL_CHECK_CODE) ?? null;
  const note = noteText(t, lang, capitalCheckNote(ctx, checks));
  const sources = Array.isArray(ctx.sources) ? ctx.sources : [];
  const statusKey = (status: string): MsgKey =>
    status === "triggered" ? "rel.check.triggered" : status === "clear" ? "rel.check.clear" : "rel.check.not_evaluated";
  return (
    <div className="rel-ctx">
      <button
        type="button"
        className="comp-toggle rel-how-toggle"
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
      >
        <LuChevronDown aria-hidden="true" className="comp-chev" />
        {t("ctx.title")}
      </button>
      <div id={id} className="rel-ctx-body" hidden={!open}>
        <p className="rel-ctx-lead">
          {ctx.as_of_period ? t("ctx.lead", { date: fmtDate(ctx.as_of_period) }) : t("ctx.leadNoDate")}
        </p>
        <ul className="rel-ctx-list">
          {rows.map((row) => (
            <ContextIndicatorRow
              key={row.key}
              row={row}
              cumulativeNetIncome={
                row.key === "shareholder_distributions_3y_to_equity" ? (ctx.cumulative_net_income_3y ?? null) : undefined
              }
            />
          ))}
        </ul>
        <p className="rel-ctx-rule">
          {t("ctx.rule")}
          {check && (
            <>
              {" "}
              <span className="rel-ctx-status">{t("ctx.status", { status: t(statusKey(check.status)) })}</span>
              {note ? ` ${note}` : ""}
            </>
          )}
        </p>
        <p className="rel-ctx-footer" role="note">
          <LuInfo aria-hidden="true" />
          <span>{t("ctx.footer")}</span>
        </p>
        <div className="rel-ctx-tech">
          <button
            type="button"
            className="comp-toggle rel-how-toggle"
            aria-expanded={techOpen}
            aria-controls={techId}
            onClick={() => setTechOpen(!techOpen)}
          >
            <LuChevronDown aria-hidden="true" className="comp-chev" />
            {t("ctx.tech")}
          </button>
          <div id={techId} className="rel-how-body" hidden={!techOpen}>
            <p>
              {t("ctx.techThresholds", {
                cov: formatThreshold(thr.interest_coverage, "times", lang),
                eta: formatThreshold(thr.equity_to_assets, "ratio", lang),
                dist: formatThreshold(thr.shareholder_distributions_3y_to_equity, "times", lang),
              })}
            </p>
            {sources.length > 0 && (
              <>
                <p className="rel-ctx-srchead">{t("ctx.sources")}</p>
                <ul className="rel-ctx-sources">
                  {sources.map((src) => (
                    <li key={src.accession_no} className="rel-ctx-source">
                      <span className="rel-caveat-src">
                      <FormBadge form={src.form} />
                      <span>{fmtDate(src.filed ?? src.filing_date ?? null)}</span>
                      <span className="tnum rel-acc">{src.accession_no}</span>
                      <a
                        className="icon-link"
                        href={safeSecUrl(src.url) ?? edgarFilingUrl(cik, src.accession_no)}
                        target="_blank"
                        rel="noreferrer"
                        aria-label={t("rel.openEdgar", { form: src.form })}
                      >
                        <LuExternalLink aria-hidden="true" />
                      </a>
                      </span>
                      <SourceItems items={src.items} />
                    </li>
                  ))}
                </ul>
              </>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

/** Değerlendirilemedi notu: sunucu nedeni (çevrilmiş) veya yedek olarak türetilmiş neden. */
function noteText(
  t: (key: MsgKey, vars?: Record<string, string | number>) => string,
  lang: Lang,
  note: ReturnType<typeof capitalCheckNote>,
): string | null {
  if (!note) return null;
  if (note.kind === "derived") return t(`ctx.cause.${note.cause}` as MsgKey);
  let reason = serverReason(lang, note.reason).replace(/\.$/, "");
  // financial_sector kontrolü SIC 6000–6799 der; bağlam kapsamı 6000–6999'dur (çelişki görünmesin).
  if (note.reason.trim() === "finansal sektörde değerlendirilmez") reason += ` (${t("ctx.sicRange")})`;
  return t("ctx.reason", { reason });
}

/** Sunucu bağlantısı yalnızca SEC sitesindeyse kullanılır; değilse null (EDGAR yedeği kurulur). */
function safeSecUrl(url: string | null | undefined): string | null {
  return typeof url === "string" && url.startsWith("https://www.sec.gov/") ? url : null;
}

/** derived_from: etiket listesi (metin) veya {xbrl_tag | tag | metric} nesneleri. */
function derivedList(raw: unknown): string {
  if (!Array.isArray(raw)) return typeof raw === "string" ? raw : "";
  return raw
    .map((p) => (typeof p === "string" ? p : p && typeof p === "object" ? String((p as Record<string, unknown>).xbrl_tag ?? (p as Record<string, unknown>).tag ?? (p as Record<string, unknown>).metric ?? "") : ""))
    .filter(Boolean)
    .join(", ");
}

/** Kaynak başvurudan alınan kalemler: kalem adı, dönem sonu ve XBRL etiketi (NFR-06). */
function SourceItems({
  items,
}: {
  items?: Array<{ metric: string; period_end?: string | null; xbrl_tag?: string | null; derived_from?: unknown }> | null;
}) {
  const { t } = useI18n();
  const list = Array.isArray(items) ? items.filter((it) => it && typeof it.metric === "string") : [];
  if (!list.length) return null;
  return (
    <ul className="rel-ctx-items">
      {list.map((it, i) => (
        <li key={`${it.metric}-${it.period_end ?? ""}-${i}`}>
          <span>{INPUT_KEYS.has(it.metric) ? t(`ctx.in.${it.metric}` as MsgKey) : it.metric}</span>
          {it.period_end && <span className="tnum">{fmtDate(it.period_end)}</span>}
          {it.xbrl_tag === "derived" ? (
            <span className="rel-ctx-tag">{t("ctx.derived", { list: derivedList(it.derived_from) || "—" })}</span>
          ) : (
            it.xbrl_tag && <code className="rel-ctx-tag">{it.xbrl_tag}</code>
          )}
        </li>
      ))}
    </ul>
  );
}

const INPUT_KEYS = new Set([
  "net_income",
  "stockholders_equity",
  "total_assets",
  "share_repurchases",
  "dividends_paid",
  "operating_income",
  "interest_expense",
]);

function ContextIndicatorRow({ row, cumulativeNetIncome }: { row: ContextRow; cumulativeNetIncome?: number | null }) {
  const { t, lang } = useI18n();
  const value = formatContextValue(row.value, row.unit, lang, row.threshold);
  const thr = t("ctx.threshold", { op: comparatorSymbol(row.cmp), t: formatThreshold(row.threshold, row.unit, lang) });
  // Kanıt değerleri: kısaltılmış USD; dizide (3 yıl) toplam yalnızca bütün yıllar biliniyorsa.
  // Etiketi tanımlı olmayan girdi anahtarı gösterilmez (ham anahtar adı jargon olur).
  const inputs = row.inputs.filter((it) => INPUT_KEYS.has(it.key)).map((it) => {
    const label = t(`ctx.in.${it.key}` as MsgKey);
    if (it.notReported) return `${label}: ${t("ctx.notReported")}`;
    if (it.perYear) {
      if (it.value !== null) return t("ctx.inSum", { label, n: it.perYear.length, v: fmtMoneyShort(it.value) });
      // Hiçbir yıl bilinmiyorsa tek "—" (yıl yıl tire tekrarı gürültü olur).
      if (it.perYear.every((v) => v === null)) return `${label} —`;
      return `${label}: ${it.perYear.map((v) => fmtMoneyShort(v)).join(" · ")}`;
    }
    return `${label} ${fmtMoneyShort(it.value)}`;
  });
  // K2'nin ikinci koşulu: son 3 yılın toplam net kârı pozitif olmalı (yalnızca dağıtım satırında).
  if (cumulativeNetIncome !== undefined) {
    inputs.push(t("ctx.cumNetIncome", { v: fmtMoneyShort(cumulativeNetIncome) }));
  }
  const years = row.years.length ? t("ctx.years", { list: row.years.map(yearOf).join(", ") }) : null;
  return (
    <li className="rel-ctx-row">
      <div className="rel-ctx-def">
        <p className="rel-ctx-name">{t(`ctx.ind.${row.key}` as MsgKey)}</p>
        <p className="rel-ctx-desc">{t(`ctx.desc.${row.key}` as MsgKey)}</p>
        {(inputs.length > 0 || years) && (
          <p className="rel-ctx-inputs tnum">{[...inputs, ...(years ? [years] : [])].join(" · ")}</p>
        )}
      </div>
      <div className="rel-ctx-val">
        {row.value !== null ? (
          <>
            <span className="rel-ctx-num tnum">{value}</span>
            <span className="rel-ctx-thr tnum">{thr}</span>
            <span className={cx("rel-ctx-meets", row.meets ? "is-met" : "is-unmet")}>
              {row.meets === null
                ? t("ctx.netIncomeUnknown")
                : row.meets
                  ? t("ctx.meets")
                  : row.netIncome === "not_positive" && row.value > row.threshold
                    ? `${t("ctx.notMeets")}: ${t("ctx.netIncomeNotPositive")}`
                    : t("ctx.notMeets")}
            </span>
          </>
        ) : (
          <>
            <span className="rel-ctx-na">
              {row.reason ? t("ctx.naReason", { reason: serverReason(lang, row.reason) }) : t("ctx.na")}
            </span>
            <span className="rel-ctx-thr tnum">{thr}</span>
          </>
        )}
      </div>
    </li>
  );
}
