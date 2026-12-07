// Metinsel risk görünümünün sözlü bantları (FR-08, FR-09; api-contract "Metinsel risk görünümü",
// sözlü dil betimlemesi). Eşikler TEK YERDE burada tutulur. Bantlar *dilin* nasıl yazıldığını
// betimler; risk veya kalite yargısı değildir ve arayüzde nötr mürekkeple gösterilir.
//
// Bant, arayüzde GÖSTERİLEN değerden (2 ondalığa yuvarlanmış) hesaplanır; böylece "0,05" yazan
// bir değer "nötr" etiketi almaz. Sonlu olmayan değer (null, NaN, ±∞) için bant yoktur (null).
//
// Ton (net ton, −1 … +1; FinBERT veya yedek sözlük modeli):
//   |x| < 0,05         → nötr
//   0,05 ≤ |x| ≤ 0,20  → hafif olumlu / hafif olumsuz
//   |x| > 0,20         → belirgin olumlu / belirgin olumsuz
// Bölüm benzerliği (TF-IDF kosinüs, 0 … 1; `tfidf-cosine-v1`):
//   s ≥ 0,80           → büyük ölçüde benzer
//   0,50 ≤ s < 0,80    → kısmen değişmiş
//   s < 0,50           → büyük ölçüde değişmiş
// Eşikler sabit ve yuvarlaktır; doğrulanmış değildir (metin göstergeleri finansal sonuçlara karşı
// test edilmedi), yalnızca okumayı kolaylaştırır.

export const TONE_NEUTRAL_MAX = 0.05;
export const TONE_MILD_MAX = 0.2;
export const SIMILARITY_HIGH_MIN = 0.8;
export const SIMILARITY_PARTIAL_MIN = 0.5;
/** Arayüzde gösterilen ondalık basamak (fmtTone, benzerlik). */
export const DISPLAY_DIGITS = 2;

export type ToneBand = "neutral" | "mildPos" | "mildNeg" | "markedPos" | "markedNeg";
export type SimilarityBand = "high" | "partial" | "low";

const roundFmt = new Map<number, Intl.NumberFormat>();

/**
 * Gösterilen değere yuvarlama. Arayüzdeki biçimlendirme (fmtTone, fmtNumber) Intl.NumberFormat
 * kullanır; Intl sayının kısa ondalık yazımını yarımda sıfırdan uzağa yuvarlar (0,045 → 0,05).
 * `toFixed` ise ikilik değeri yuvarlar (0,045 → 0,04) ve ekrandakiyle çelişebilir; bu yüzden
 * aynı Intl yuvarlaması kullanılır.
 */
export function displayed(x: number, digits = DISPLAY_DIGITS): number {
  let f = roundFmt.get(digits);
  if (!f) {
    f = new Intl.NumberFormat("en-US", { maximumFractionDigits: digits, useGrouping: false });
    roundFmt.set(digits, f);
  }
  return Number(f.format(x));
}

export function toneBand(x: number | null | undefined): ToneBand | null {
  if (x === null || x === undefined || !Number.isFinite(x)) return null;
  const v = displayed(x);
  const a = Math.abs(v);
  if (a < TONE_NEUTRAL_MAX) return "neutral";
  if (a <= TONE_MILD_MAX) return v > 0 ? "mildPos" : "mildNeg";
  return v > 0 ? "markedPos" : "markedNeg";
}

export function similarityBand(s: number | null | undefined): SimilarityBand | null {
  if (s === null || s === undefined || !Number.isFinite(s)) return null;
  const v = displayed(s);
  if (v >= SIMILARITY_HIGH_MIN) return "high";
  if (v >= SIMILARITY_PARTIAL_MIN) return "partial";
  return "low";
}

/**
 * Tam sayı yüzdeleri en büyük kalan yöntemiyle 100'e tamamlar (Hamilton). Toplam 0 ise
 * her pay için null döner. Eşit kalanlarda önce gelen öğe kazanır (kararlı).
 */
export function largestRemainderPercents(counts: number[]): Array<number | null> {
  const total = counts.reduce((a, b) => a + b, 0);
  if (!(total > 0)) return counts.map(() => null);
  const raw = counts.map((c) => (c / total) * 100);
  const floors = raw.map(Math.floor);
  let rest = 100 - floors.reduce((a, b) => a + b, 0);
  const order = raw
    .map((r, i) => ({ i, rem: r - Math.floor(r) }))
    .sort((a, b) => b.rem - a.rem || a.i - b.i);
  for (const { i } of order) {
    if (rest <= 0) break;
    floors[i] += 1;
    rest -= 1;
  }
  return floors;
}
