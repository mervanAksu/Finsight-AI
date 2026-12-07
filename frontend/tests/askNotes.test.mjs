// askNotes.ts birim testleri (api-contract v1.15 "Cevap içindeki yokluk iddialarının kapsamı"; FR-10, NFR-07).
// Ek bağımlılık yok: Node'un yerleşik test koşucusu ve TypeScript tip ayıklaması (Node ≥ 22.18).
// Çalıştırma: cd frontend && npm test
import { test } from "node:test";
import assert from "node:assert/strict";
import { isNotFound, showAbsenceNote } from "../src/lib/askNotes.ts";

const llm = (over) => ({ mode: "llm", found: true, ...over });

test("absence_claim true ve bulunan LLM cevabı → not gösterilir", () => {
  assert.equal(showAbsenceNote(llm({ absence_claim: true })), true);
});

test("absence_claim false → not gösterilmez", () => {
  assert.equal(showAbsenceNote(llm({ absence_claim: false })), false);
});

test("eski sunucu: alan yok (undefined) → not gösterilmez", () => {
  assert.equal(showAbsenceNote(llm({})), false);
});

test("yalnızca boolean true kabul edilir (truthy değerler değil)", () => {
  assert.equal(showAbsenceNote(llm({ absence_claim: "true" })), false);
  assert.equal(showAbsenceNote(llm({ absence_claim: 1 })), false);
  assert.equal(showAbsenceNote(llm({ absence_claim: null })), false);
});

test("not_found modunda absence_claim true gelse bile not gösterilmez", () => {
  assert.equal(showAbsenceNote({ mode: "not_found", found: false, absence_claim: true }), false);
  assert.equal(showAbsenceNote({ mode: "llm", found: false, absence_claim: true }), false);
});

test("extractive bulunan cevap: koşul yalnızca alana bakar (sunucu orada her zaman false döner)", () => {
  assert.equal(showAbsenceNote({ mode: "extractive", found: true, absence_claim: false }), false);
});

test("isNotFound: not_found modu veya found=false", () => {
  assert.equal(isNotFound({ mode: "not_found", found: false }), true);
  assert.equal(isNotFound({ mode: "llm", found: false }), true);
  assert.equal(isNotFound({ mode: "llm", found: true }), false);
  assert.equal(isNotFound({ mode: "extractive", found: true }), false);
});
