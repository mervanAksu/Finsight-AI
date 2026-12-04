// textBands.ts birim testleri (api-contract "Metinsel risk görünümü", sözlü dil betimlemesi).
// Ek bağımlılık yok: Node'un yerleşik test koşucusu ve TypeScript tip ayıklaması (Node ≥ 22.18).
// Çalıştırma: cd frontend && npm test
import { test } from "node:test";
import assert from "node:assert/strict";
import {
  displayed,
  largestRemainderPercents,
  similarityBand,
  toneBand,
} from "../src/lib/textBands.ts";

const fmt2 = (x) => new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(x);

test("ton bantları: sözleşmedeki eşitlik sınırları", () => {
  assert.equal(toneBand(0), "neutral");
  assert.equal(toneBand(0.044), "neutral");
  assert.equal(toneBand(-0.044), "neutral");
  assert.equal(toneBand(0.05), "mildPos"); // 0,05 ≤ |x|
  assert.equal(toneBand(-0.05), "mildNeg");
  assert.equal(toneBand(0.2), "mildPos"); // |x| ≤ 0,20
  assert.equal(toneBand(-0.2), "mildNeg");
  assert.equal(toneBand(0.21), "markedPos");
  assert.equal(toneBand(-0.4), "markedNeg");
  assert.equal(toneBand(1), "markedPos");
});

test("ton bandı gösterilen (2 ondalık) değerden hesaplanır", () => {
  // 0,0496 ekranda "0,05" yazar → nötr değil, hafif olumlu.
  assert.equal(fmt2(0.0496), "0.05");
  assert.equal(toneBand(0.0496), "mildPos");
  assert.equal(toneBand(-0.0496), "mildNeg");
  // 0,2049 ekranda "0,20" → hafif; 0,2051 ekranda "0,21" → belirgin.
  assert.equal(toneBand(0.2049), "mildPos");
  assert.equal(toneBand(0.2051), "markedPos");
  // 0,0449 ekranda "0,04" → nötr; 0,045 ekranda "0,05" (Intl yarımda yukarı) → hafif.
  assert.equal(toneBand(0.045), "mildPos");
  assert.equal(toneBand(0.0449), "neutral");
});

test("sonlu olmayan değer için bant yok", () => {
  for (const v of [null, undefined, NaN, Infinity, -Infinity]) {
    assert.equal(toneBand(v), null);
    assert.equal(similarityBand(v), null);
  }
});

test("benzerlik bantları: ≥ 0,80 / 0,50–0,80 / < 0,50", () => {
  assert.equal(similarityBand(1), "high");
  assert.equal(similarityBand(0.8), "high");
  assert.equal(similarityBand(0.799), "high"); // ekranda 0,80
  assert.equal(similarityBand(0.794), "partial"); // ekranda 0,79
  assert.equal(similarityBand(0.5), "partial");
  assert.equal(similarityBand(0.496), "partial"); // ekranda 0,50
  assert.equal(similarityBand(0.494), "low");
  assert.equal(similarityBand(0), "low");
});

test("displayed: Intl biçimlendirmesiyle aynı yuvarlama", () => {
  for (const v of [0.045, -0.045, 0.125, -0.125, 0.0496, 0.835, 0.005, -0.995, 0.2049]) {
    assert.equal(fmt2(displayed(v)), fmt2(v), String(v));
  }
});

test("en büyük kalan yöntemiyle yüzdeler 100'e tamamlanır", () => {
  assert.deepEqual(largestRemainderPercents([1, 1, 1]), [34, 33, 33]);
  assert.deepEqual(largestRemainderPercents([52, 25, 25]), [51, 25, 24]);
  for (const c of [[52, 25, 25], [41, 3, 4], [64, 43, 24], [1, 0, 0], [7, 7, 7], [305, 40, 23]]) {
    const p = largestRemainderPercents(c);
    assert.equal(p.reduce((a, b) => a + b, 0), 100, JSON.stringify(c));
  }
  assert.deepEqual(largestRemainderPercents([0, 0, 0]), [null, null, null]);
});
