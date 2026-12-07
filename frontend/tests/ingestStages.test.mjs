// ingestStages.ts birim testleri (api-contract v1.13 "IngestPanel" ve v1.14; FR-15, NFR-11).
// Ek bağımlılık yok: Node'un yerleşik test koşucusu ve TypeScript tip ayıklaması (Node ≥ 22.18).
// Çalıştırma: cd frontend && npm test
import { test } from "node:test";
import assert from "node:assert/strict";
import { STAGES, TEXT_STAGES, ingestStageStates, ingestStageView } from "../src/lib/ingestStages.ts";
import { foreignFilerInfo } from "../src/lib/foreignFiler.ts";

// Sentetik iş kaydı (gerçek bir şirketi taklit etmez).
const job = (over) => ({
  id: 1,
  ticker: "ZZZT",
  status: "running",
  step: "Adım",
  progress: 0.4,
  error: null,
  request_count: 0,
  stage: "sec_fetch",
  analyze: true,
  skipped_stages: [],
  ...over,
});

// Durumları aşama adına göre okunur nesneye çevirir.
const statesOf = (phaseKind, j, outOfScope) => {
  const v = ingestStageView(phaseKind, j, outOfScope);
  const arr = ingestStageStates(v);
  return Object.fromEntries(STAGES.map((k, i) => [k, arr[i]]));
};

test("aşama sırası sözleşmedeki yedi satırdır; queued satır değildir", () => {
  assert.deepEqual(
    [...STAGES],
    ["sec_fetch", "financials", "documents", "text_analysis", "risk", "score", "done"],
  );
  assert.ok(!STAGES.includes("queued"));
  assert.deepEqual([...TEXT_STAGES], ["documents", "text_analysis", "risk"]);
});

test("sürüyor: her aşamada öncekiler tamam, kendisi current, sonrakiler pending", () => {
  STAGES.forEach((stage, idx) => {
    const v = ingestStageView("polling", job({ stage }));
    assert.equal(v.showStages, true, stage);
    assert.equal(v.stageIdx, idx);
    assert.equal(v.queuedError, false);
    const states = ingestStageStates(v);
    states.forEach((st, i) => {
      const want = i < idx ? "done" : i === idx ? "current" : "pending";
      assert.equal(st, want, `stage=${stage} satır=${STAGES[i]}`);
    });
  });
});

test("sürüyor: yoklamada görülmemiş önceki aşamalar da tamam sayılır (atlama tahmini yok)", () => {
  // Sunucu doğrudan score'a atlamış görünse de sürerken skipped_stages boş: hepsi done.
  const s = statesOf("polling", job({ stage: "score" }));
  for (const k of ["sec_fetch", "financials", "documents", "text_analysis", "risk"]) assert.equal(s[k], "done", k);
  assert.equal(s.score, "current");
  assert.equal(s.done, "pending");
});

test("kuyrukta (stage=queued) sürerken liste görünür ve tüm satırlar bekliyor", () => {
  const v = ingestStageView("polling", job({ status: "queued", stage: "queued" }));
  assert.equal(v.showStages, true);
  assert.equal(v.stageIdx, -1);
  assert.deepEqual(ingestStageStates(v), Array(7).fill("pending"));
});

test("hata: hata o aşamanın satırında, öncekiler tamam, sonrakiler bekliyor", () => {
  for (const stage of ["sec_fetch", "financials", "documents", "text_analysis", "risk", "score"]) {
    const v = ingestStageView("error", job({ status: "error", stage, error: "x" }));
    assert.equal(v.showStages, true, stage);
    assert.equal(v.queuedError, false);
    const states = ingestStageStates(v);
    const idx = STAGES.indexOf(stage);
    assert.equal(states.filter((s) => s === "error").length, 1, stage);
    states.forEach((st, i) => {
      const want = i < idx ? "done" : i === idx ? "error" : "pending";
      assert.equal(st, want, `stage=${stage} satır=${STAGES[i]}`);
    });
  }
});

test("queued iken hata: liste gizli (queuedError), yalnızca hata metni", () => {
  const v = ingestStageView("error", job({ status: "error", stage: "queued", error: "kapatıldı" }));
  assert.equal(v.queuedError, true);
  assert.equal(v.showStages, false);
});

test("bilinmeyen aşamada hata: liste gizli", () => {
  const v = ingestStageView("error", job({ status: "error", stage: "yeni_asama" }));
  assert.equal(v.queuedError, true);
  assert.equal(v.showStages, false);
});

test("bilinmeyen aşama sürerken: liste gösterilmez (yalnızca step)", () => {
  const v = ingestStageView("polling", job({ stage: "yeni_asama" }));
  assert.equal(v.showStages, false);
  assert.equal(v.queuedError, false);
});

test("istek hatası (iş yok, job=null): liste gösterilmez", () => {
  assert.equal(ingestStageView("error", null).showStages, false);
  assert.equal(ingestStageView("starting", null).showStages, false);
  assert.equal(ingestStageView("idle", null).showStages, false);
  assert.equal(ingestStageView("polling", undefined).showStages, false);
});

test("bitti + analyze=false: skipped_stages ['documents','text_analysis','risk'] atlandı, kalanı tamam", () => {
  const j = job({ status: "done", stage: "done", analyze: false, skipped_stages: ["documents", "text_analysis", "risk"] });
  const v = ingestStageView("done", j);
  assert.equal(v.showStages, true);
  assert.deepEqual(statesOf("done", j), {
    sec_fetch: "done",
    financials: "done",
    documents: "skipped",
    text_analysis: "skipped",
    risk: "skipped",
    score: "done",
    done: "done",
  });
});

test("bitti + analyze=false, analiz edilmemiş şirket: score da atlandı", () => {
  const j = job({
    status: "done",
    stage: "done",
    analyze: false,
    skipped_stages: ["documents", "text_analysis", "risk", "score"],
  });
  const s = statesOf("done", j);
  assert.equal(s.score, "skipped");
  assert.equal(s.done, "done");
});

test("bitti + K2 (hiç başvuru analiz edilemedi): ['risk','score'] atlandı, text_analysis tamam", () => {
  const j = job({ status: "done", stage: "done", analyze: true, skipped_stages: ["risk", "score"] });
  assert.deepEqual(statesOf("done", j), {
    sec_fetch: "done",
    financials: "done",
    documents: "done",
    text_analysis: "done",
    risk: "skipped",
    score: "skipped",
    done: "done",
  });
});

test("bitti: skipped_stages kesin kaynak; analyze=false olsa da listede olmayan metin aşaması tamam", () => {
  // Sözleşme: "İş bitince her durumda skipped_stages kesin kaynaktır" (analyze istisnası yalnızca sürerken).
  const j = job({ status: "done", stage: "done", analyze: false, skipped_stages: ["risk"] });
  const s = statesOf("done", j);
  assert.equal(s.documents, "done");
  assert.equal(s.text_analysis, "done");
  assert.equal(s.risk, "skipped");
});

test("bitti, skipped_stages boş: hiçbir satır atlandı değil, hepsi tamam", () => {
  const j = job({ status: "done", stage: "done", skipped_stages: [] });
  assert.deepEqual(ingestStageStates(ingestStageView("done", j)), Array(7).fill("done"));
});

test("bitti, skipped_stages alanı yok (eski sunucu): hepsi tamam", () => {
  const j = job({ status: "done", stage: "done" });
  delete j.skipped_stages;
  assert.deepEqual(ingestStageStates(ingestStageView("done", j)), Array(7).fill("done"));
});

test("iş status=done ama panel hâlâ polling: bitti kuralı uygulanır", () => {
  const j = job({ status: "done", stage: "done", skipped_stages: ["risk", "score"] });
  const s = statesOf("polling", j);
  assert.equal(s.risk, "skipped");
  assert.equal(s.score, "skipped");
  assert.equal(s.done, "done");
});

test("sürerken analyze=false: metin aşamaları baştan atlandı, score genel kurala uyar", () => {
  const s1 = statesOf("polling", job({ stage: "financials", analyze: false }));
  assert.deepEqual(s1, {
    sec_fetch: "done",
    financials: "current",
    documents: "skipped",
    text_analysis: "skipped",
    risk: "skipped",
    score: "pending",
    done: "pending",
  });
  const s2 = statesOf("polling", job({ stage: "score", analyze: false }));
  assert.equal(s2.documents, "skipped");
  assert.equal(s2.risk, "skipped");
  assert.equal(s2.score, "current");
  // Kuyrukta analyze=false: metin aşamaları atlandı, diğerleri bekliyor.
  const s3 = statesOf("polling", job({ status: "queued", stage: "queued", analyze: false }));
  assert.equal(s3.sec_fetch, "pending");
  assert.equal(s3.text_analysis, "skipped");
});

test("sürerken analyze=true veya alan yok: metin aşamaları atlandı tahmin edilmez", () => {
  const s = statesOf("polling", job({ stage: "financials", analyze: true }));
  for (const k of TEXT_STAGES) assert.equal(s[k], "pending", k);
  const j = job({ stage: "financials" });
  delete j.analyze;
  const s2 = statesOf("polling", j);
  for (const k of TEXT_STAGES) assert.equal(s2[k], "pending", k);
});

test("hata + analyze=false: metin aşamaları atlandı, hata kendi satırında", () => {
  const s = statesOf("error", job({ status: "error", stage: "score", analyze: false }));
  assert.equal(s.documents, "skipped");
  assert.equal(s.score, "error");
  assert.equal(s.financials, "done");
});

test("eski iş (stage=null veya alan yok): liste gösterilmez, yalnızca step", () => {
  for (const phaseKind of ["polling", "done", "error"]) {
    const v = ingestStageView(phaseKind, job({ stage: null }));
    assert.equal(v.showStages, false, phaseKind);
    assert.equal(v.stage, null);
    assert.equal(v.stageIdx, -1);
    const j = job({});
    delete j.stage;
    assert.equal(ingestStageView(phaseKind, j).showStages, false, phaseKind);
  }
});

test("boş dize stage eski iş gibi davranır (liste yok)", () => {
  const v = ingestStageView("polling", job({ stage: "" }));
  assert.equal(v.showStages, false);
  assert.equal(v.stageIdx, -1);
});

test("foreign_filer (v1.14): aşama listesi gizli; hata satırı üretilmez", () => {
  const j = job({
    status: "error",
    stage: "sec_fetch",
    error: "Türkçe yedek metin",
    error_code: "foreign_filer",
    error_info: { cik: "0009999999", name: "ORNEK YABANCI SIRKET", annual_form: "20-F", forms: ["20-F", "6-K"] },
  });
  const outOfScope = foreignFilerInfo(j) !== null;
  assert.equal(outOfScope, true);
  const v = ingestStageView("error", j, outOfScope);
  assert.equal(v.showStages, false);
  // Kapsam dışı bilgisi olmadan aynı iş normal hata gibi sec_fetch satırında gösterilirdi.
  assert.equal(ingestStageView("error", j, false).showStages, true);
});

test("foreign_filer kodu ama error_info bozuk: genel hata görünümü (liste sec_fetch satırında hata)", () => {
  const j = job({ status: "error", stage: "sec_fetch", error_code: "foreign_filer", error_info: "bozuk" });
  const outOfScope = foreignFilerInfo(j) !== null;
  assert.equal(outOfScope, false);
  const v = ingestStageView("error", j, outOfScope);
  assert.equal(v.showStages, true);
  assert.equal(v.stateOf("sec_fetch", 0), "error");
});

test("girdi nesnesi değiştirilmez (skipped_stages dizisi aynen kalır)", () => {
  const skipped = ["risk", "score"];
  const j = job({ status: "done", stage: "done", skipped_stages: skipped });
  ingestStageStates(ingestStageView("done", j));
  assert.deepEqual(skipped, ["risk", "score"]);
  assert.equal(j.stage, "done");
});
