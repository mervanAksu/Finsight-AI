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
  useI18n,
} from "../i18n";
import type { Lang, MsgKey } from "../i18n";
import type { ReliabilityCaveat, ReliabilityCheck, ScoreComponent, ScoreReliability } from "../types";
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

/** rel.noCaveats: "({m} …)" parantezi yalnızca m > 0 iken yazılır (sözleşme v1.12). */
function noCaveatsText(template: string, n: number, m: number): string {
  const body = m > 0 ? template : template.replace(/\s*\([^()]*\{m\}[^()]*\)/, "");
  return body.replace("{n}", fmtNumber(n, 0)).replace("{m}", fmtNumber(m, 0));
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
type Unit = "money" | "ratio" | "pp" | "points" | "text";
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
    } else if (typeof raw === "string") {
      out.push(`${label}: ${def?.unit === "text" && key.endsWith("period_end") ? fmtDate(raw) : raw}`);
    } else if (typeof raw !== "number") {
      continue; // tanımsız yapı: gösterilmez (ham nesne yazdırılmaz)
    } else if (MONEY_KEYS.has(key)) {
      out.push(`${metricLabel(lang, key, key)} ${fmtMoneyShort(raw)}`);
    } else if (def?.unit === "money") {
      out.push(`${label} ${fmtMoneyShort(raw)}`);
    } else if (def?.unit === "ratio") {
      out.push(`${label} ${fmtPercent(raw)}`);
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
            {checks
              ? noCaveatsText(
                  t("rel.noCaveats"),
                  checks.length,
                  checks.filter((c) => c.status === "not_evaluated").length,
                )
              : t("rel.noCaveatsLegacy")}
          </p>
        ) : (
          <ul className="rel-caveat-list">
            {caveats.map((c, i) => (
              <CaveatItem key={`${c.code}-${i}`} caveat={c} cik={cik} compLabels={compLabels} />
            ))}
          </ul>
        )}
      </div>

      {checks && checks.length > 0 && <CheckList checks={checks} />}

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
function CheckList({ checks }: { checks: ReliabilityCheck[] }) {
  const { t, lang } = useI18n();
  const [open, setOpen] = useState(false);
  const id = useId();
  const k = checks.filter((c) => c.status === "triggered").length;
  const s = checks.filter((c) => c.status === "not_evaluated").length;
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
        {t("rel.checks", { n: checks.length, k, s })}
      </button>
      <ul id={id} className="rel-check-list" hidden={!open} aria-label={t("rel.checksLabel")}>
        {checks.map((c) => (
          <li key={c.code} className={cx("rel-check", `is-${c.status}`)}>
            <span className="rel-check-def">{checkLabel(lang, c.code)}</span>
            <span className="rel-check-status">
              {icon(c.status)}
              {t(statusKey(c.status))}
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
