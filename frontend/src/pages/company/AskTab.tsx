// Soru-Cevap sekmesi (FR-12, NFR-07): kaynak gösteren RAG cevapları.
// Cevaptaki [n] atıfları tıklanabilir rozettir; ilgili kaynak kartını vurgular.
import { useEffect, useRef, useState } from "react";
import type { FormEvent, KeyboardEvent, ReactNode } from "react";
import {
  LuCircleAlert,
  LuExternalLink,
  LuInfo,
  LuSearchX,
  LuSendHorizontal,
  LuShieldAlert,
  LuTrash2,
  LuTriangleAlert,
} from "react-icons/lu";
import { api } from "../../api";
import { Panel, cx, errorHint, errorMessage, errorTitle } from "../../components/ui";
import { fmtDate, fmtNumber, fmtPercent } from "../../format";
import { sectionLabel, sectionShortLabel, serverReason, useI18n } from "../../i18n";
import { isNotFound, showAbsenceNote } from "../../lib/askNotes";
import type { AskResponse, AskSearched, AskSource } from "../../types";

const MAX_LEN = 500;

type Turn =
  | { id: number; kind: "pending"; question: string }
  | { id: number; kind: "answer"; question: string; response: AskResponse }
  | { id: number; kind: "error"; question: string; message: string; title: string; hint: string | null };

export function AskTab({ ticker, analyzed }: { ticker: string; analyzed: boolean }) {
  const { t } = useI18n();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const nextId = useRef(1);
  const endRef = useRef<HTMLDivElement | null>(null);
  const busy = turns.some((x) => x.kind === "pending");

  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }, [turns]);

  const send = (question: string) => {
    const q = question.trim();
    if (!q || q.length > MAX_LEN || busy) return;
    const id = nextId.current++;
    setTurns((prev) => [...prev, { id, kind: "pending", question: q }]);
    setDraft("");
    api.ask(ticker, q).then(
      (response) =>
        setTurns((prev) => prev.map((x) => (x.id === id ? { id, kind: "answer", question: q, response } : x))),
      (err: unknown) =>
        setTurns((prev) =>
          prev.map((x) =>
            x.id === id
              ? {
                  id,
                  kind: "error",
                  question: q,
                  message: errorMessage(err, t),
                  title: errorTitle(err, t, t("ask.error")),
                  hint: errorHint(err, t),
                }
              : x,
          ),
        ),
    );
  };

  const onSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    send(draft);
  };
  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      send(draft);
    }
  };

  const examples = [t("ask.ex1"), t("ask.ex2"), t("ask.ex3")];
  const tooLong = draft.length > MAX_LEN;

  return (
    <div className="grid-12">
      <Panel
        className="span-12 ask-panel"
        title={t("ask.title")}
        subtitle={t("ask.lead")}
        actions={
          turns.length > 0 ? (
            <button type="button" className="btn btn-ghost" onClick={() => setTurns([])} disabled={busy}>
              <LuTrash2 aria-hidden="true" />
              {t("ask.clear")}
            </button>
          ) : undefined
        }
      >
        {!analyzed && (
          <p className="msg-note is-warning ask-unanalyzed" role="note">
            <LuTriangleAlert aria-hidden="true" />
            <span>{t("ask.notAnalyzedNote")}</span>
          </p>
        )}
        <div className="chat" aria-live="polite">
          {turns.length === 0 && (
            <div className="chat-empty">
              <p className="sub-title">{t("ask.examples")}</p>
              <p className="muted">{t("ask.examplesLead")}</p>
              <ul className="example-list">
                {examples.map((ex) => (
                  <li key={ex}>
                    <button type="button" className="example-btn" onClick={() => send(ex)}>
                      {ex}
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}
          {turns.map((turn) => (
            <article key={turn.id} className="turn">
              <h3 className="qa-q">
                <span className="qa-label">{t("ask.question")}</span>
                <span>{turn.question}</span>
              </h3>
              {turn.kind === "pending" && (
                <div className="msg msg-bot is-pending" role="status">
                  <span className="qa-label">{t("ask.answer")}</span>
                  <p className="thinking">
                    {t("ask.thinking")}
                    <span className="dots" aria-hidden="true">
                      <i />
                      <i />
                      <i />
                    </span>
                  </p>
                </div>
              )}
              {turn.kind === "error" && (
                <div className="msg msg-bot is-error" role="alert">
                  <span className="qa-label">{t("ask.answer")}</span>
                  <p className="err-title">
                    <LuCircleAlert aria-hidden="true" /> {turn.title}
                  </p>
                  <p className="err-detail">{turn.message}</p>
                  {turn.hint && <p className="state-hint">{turn.hint}</p>}
                </div>
              )}
              {turn.kind === "answer" && <Answer response={turn.response} turnId={turn.id} />}
            </article>
          ))}
          <div ref={endRef} />
        </div>

        <form className="ask-form" onSubmit={onSubmit}>
          <label className="sr-only" htmlFor="ask-input">
            {t("ask.inputLabel")}
          </label>
          <textarea
            id="ask-input"
            className="ask-input"
            rows={2}
            value={draft}
            placeholder={t("ask.placeholder")}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={onKeyDown}
            aria-invalid={tooLong}
            aria-describedby="ask-hint"
          />
          <div className="ask-form-foot">
            <span id="ask-hint" className={cx("ask-hint", tooLong && "is-error")}>
              {tooLong ? t("ask.tooLong") : t("ask.hint")}
              <span className="ask-count">
                {fmtNumber(draft.length)}/{MAX_LEN}
              </span>
            </span>
            <button type="submit" className="btn btn-primary" disabled={busy || !draft.trim() || tooLong}>
              <LuSendHorizontal aria-hidden="true" />
              {t("ask.send")}
            </button>
          </div>
        </form>
      </Panel>
    </div>
  );
}

function Answer({ response, turnId }: { response: AskResponse; turnId: number }) {
  const { t, lang } = useI18n();
  const [highlight, setHighlight] = useState<number | null>(null);
  const sourceIds = new Set(response.sources.map((s) => s.n));
  const anchor = (n: number) => `src-${turnId}-${n}`;

  const focusSource = (n: number) => {
    setHighlight(n);
    const el = document.getElementById(anchor(n));
    if (el) {
      el.scrollIntoView({ block: "nearest", behavior: "smooth" });
      el.focus({ preventScroll: true });
    }
    window.setTimeout(() => setHighlight((h) => (h === n ? null : h)), 2200);
  };

  // "[1]" atıflarını rozete çevir; kaynağı olmayan numaralar düz metin kalır.
  const parts: ReactNode[] = [];
  const re = /\[(\d+)\]/g;
  let last = 0;
  let m: RegExpExecArray | null;
  while ((m = re.exec(response.answer)) !== null) {
    const n = Number(m[1]);
    if (m.index > last) parts.push(response.answer.slice(last, m.index));
    if (sourceIds.has(n)) {
      parts.push(
        <button
          key={`c-${m.index}`}
          type="button"
          className="cite"
          onClick={() => focusSource(n)}
          aria-label={t("ask.citation", { n })}
        >
          {n}
        </button>,
      );
    } else {
      parts.push(m[0]);
    }
    last = m.index + m[0].length;
  }
  if (last < response.answer.length) parts.push(response.answer.slice(last));

  const notFound = isNotFound(response);

  return (
    <div className={cx("msg msg-bot", notFound && "is-notfound")}>
      <span className="qa-label">{t("ask.answer")}</span>
      {response.advice_refused && (
        <p className="msg-note is-advice" role="note">
          <LuShieldAlert aria-hidden="true" />
          {t("ask.adviceNote")}
        </p>
      )}
      {response.warning && (
        <p className="msg-note is-warning" role="note">
          <LuTriangleAlert aria-hidden="true" />
          <span>
            <b>{t("ask.warningLabel")}:</b> {response.warning}
          </span>
        </p>
      )}
      {response.mode === "extractive" && !response.warning && (
        <p className="msg-note">
          <LuInfo aria-hidden="true" />
          {t("ask.extractiveNote")}
        </p>
      )}
      {notFound ? (
        <div className="notfound">
          <LuSearchX aria-hidden="true" />
          <div>
            <p className="notfound-title">
              {/* Sabit sunucu cümleleri (v1.13); tavsiye reddi ayrı paragraf olabilir. */}
              {response.answer
                .split(PARA)
                .map((p) => serverReason(lang, p))
                .join(PARA)}
            </p>
            <p className="muted">{t("ask.notFoundNote")}</p>
          </div>
        </div>
      ) : (
        <p className={cx("answer", response.mode === "extractive" && "is-extractive")}>{parts}</p>
      )}
      {/* v1.15: yokluk iddiası yalnızca aranan pasajlar için geçerlidir; cevap metninin hemen altında. */}
      {showAbsenceNote(response) && (
        <p className="msg-note absence-note" role="note">
          <LuInfo aria-hidden="true" />
          <span>{t("ask.absenceNote")}</span>
        </p>
      )}
      {notFound && response.searched && <SearchedScope searched={response.searched} prominent />}
      {response.sources.length > 0 && (
        <div className="sources">
          <p className="sub-title">{t("ask.sources")}</p>
          <ol className="source-list footnotes">
            {response.sources.map((s) => (
              <SourceCard key={s.n} source={s} id={anchor(s.n)} active={highlight === s.n} />
            ))}
          </ol>
        </div>
      )}
      {!notFound && response.searched && <SearchedScope searched={response.searched} />}
      <p className="msg-meta">
        {response.model ?? response.mode} · {t("ask.latency", { sec: fmtNumber(response.latency_ms / 1000, 1) })}
      </p>
    </div>
  );
}

const MAX_DOCS = 4;
/** Sunucu cevabındaki paragraf ayırıcı (tavsiye reddi + cevap). */
const PARA = "\n\n";

/**
 * v1.13 (FR-10, NFR-07): aranan bölümler ve belgeler. `prominent` (bulunamadı) iken cevabın hemen
 * altında belirgin bir satır; diğer modlarda kaynak listesinin altında sakin bir dipnot.
 */
function SearchedScope({ searched, prominent = false }: { searched: AskSearched; prominent?: boolean }) {
  const { t, lang } = useI18n();
  // Hiç parça aranmadıysa cevap cümlesi bunu zaten söyler ("aranabilecek ... metin yok");
  // kapsam satırı gösterilmez (Ö1: yanlış kapsam iddiası olmasın).
  if (searched.chunks <= 0) return null;
  // Aynı kısa ad (Item 7 ve Item 2 → MD&A) tek gösterilir; sunucu sırası korunur. Boş ad atlanır.
  const sections = [
    ...new Set(searched.sections.map((s) => sectionShortLabel(lang, s.code, s.title)).filter((x) => x.trim() !== "")),
  ];
  const docs = searched.documents.slice(0, MAX_DOCS);
  const more = searched.documents.length - docs.length;
  const shown = Math.min(searched.top_k, searched.chunks);
  const docParts = docs.map((d) => ({ key: d.accession_no, title: d.accession_no, text: `${d.form} ${fmtDate(d.filing_date)}` }));
  if (more > 0) docParts.push({ key: "more", title: "", text: t("ask.searchedMore", { n: more }) });
  return (
    <div className={cx("searched", prominent && "is-prominent")} role="note" aria-label={t("ask.searchedLabel")}>
      {(sections.length > 0 || docParts.length > 0) && (
        <p>
          {sections.length > 0 && (
            <span className="searched-item">
              <span className="searched-label">{t("ask.searchedSections")}:</span> {sections.join(", ")}
            </span>
          )}
          {sections.length > 0 && docParts.length > 0 && (
            <span className="searched-sep" aria-hidden="true">
              {" · "}
            </span>
          )}
          {docParts.length > 0 && (
            <span className="searched-item">
              <span className="searched-label">{t("ask.searchedDocs")}:</span>{" "}
              {docParts.map((d, i) => (
                <span key={d.key} title={d.title || undefined}>
                  {i > 0 && ", "}
                  {d.text}
                </span>
              ))}
            </span>
          )}
        </p>
      )}
      <p className="searched-chunks">
        {t("ask.searchedChunks", { n: fmtNumber(searched.chunks), k: fmtNumber(shown) })}
      </p>
    </div>
  );
}

function SourceCard({ source: s, id, active }: { source: AskSource; id: string; active: boolean }) {
  const { t, lang } = useI18n();
  const [expanded, setExpanded] = useState(false);
  const long = s.text.length > 340;
  return (
    <li id={id} tabIndex={-1} className={cx("source-card", active && "is-highlight")}>
      <div className="source-head">
        <span className="cite is-static" aria-hidden="true">
          {s.n}
        </span>
        <span className="source-title">
          {sectionLabel(lang, s.section, s.section_title)} <span className="muted">(Item {s.section})</span>
        </span>
        <span className="source-meta">
          {s.form}, {fmtDate(s.filing_date)}. {t("ask.similarity", { pct: fmtPercent(s.similarity, 0) })}
        </span>
      </div>
      <blockquote className={cx("source-text", long && !expanded && "is-clamped")} lang="en">
        {s.text}
      </blockquote>
      <div className="source-foot">
        {long && (
          <button type="button" className="text-btn" onClick={() => setExpanded((v) => !v)} aria-expanded={expanded}>
            {expanded ? t("ask.showLess") : t("ask.showMore")}
          </button>
        )}
        <span className="source-acc">{s.accession_no}</span>
        <a className="text-link" href={s.url} target="_blank" rel="noreferrer">
          {t("ask.openEdgar")}
          <LuExternalLink aria-hidden="true" />
        </a>
      </div>
    </li>
  );
}
