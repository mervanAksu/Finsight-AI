// foreignFiler.ts birim testleri (api-contract v1.14, "Yabancı özel ihraççı"; FR-01, FR-02, NFR-11).
// Ek bağımlılık yok: Node'un yerleşik test koşucusu ve TypeScript tip ayıklaması (Node ≥ 22.18).
// Çalıştırma: cd frontend && npm test
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  edgarFilingsUrl,
  foreignFilerInfo,
  foreignFilerParagraphs,
  foreignFilerSubject,
} from "../src/lib/foreignFiler.ts";

const TSMC = {
  cik: "0001046179",
  name: "TAIWAN SEMICONDUCTOR MANUFACTURING CO LTD",
  annual_form: "20-F",
  forms: ["20-F", "6-K"],
};
const job = (over) => ({ status: "error", error: "Türkçe yedek metin", error_code: "foreign_filer", error_info: TSMC, ...over });

test("EDGAR bağlantısı: type yıllık forma göre, yıllık form yoksa 6-K", () => {
  const base = "https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK=0001046179&type=";
  assert.equal(edgarFilingsUrl("0001046179", "20-F"), `${base}20-F`);
  assert.equal(edgarFilingsUrl("0001046179", "40-F"), `${base}40-F`);
  assert.equal(edgarFilingsUrl("0001046179", null), `${base}6-K`);
});

test("EDGAR bağlantısı: CIK rakam değilse bağlantı kurulmaz", () => {
  assert.equal(edgarFilingsUrl("", "20-F"), null);
  assert.equal(edgarFilingsUrl("12&type=x", "20-F"), null);
  assert.equal(edgarFilingsUrl("javascript:alert(1)", null), null);
  assert.equal(edgarFilingsUrl("00010461791", "20-F"), null); // 10 haneden uzun
});

test("foreignFilerInfo: yalnızca error_code = foreign_filer ve geçerli error_info", () => {
  assert.deepEqual(foreignFilerInfo(job({})), TSMC);
  assert.equal(foreignFilerInfo(null), null);
  assert.equal(foreignFilerInfo(job({ error_code: null })), null); // diğer hatalar
  assert.equal(foreignFilerInfo(job({ error_code: undefined })), null); // eski sunucu
  assert.equal(foreignFilerInfo(job({ error_code: "other" })), null);
  // Beklenmedik biçim → genel hata görünümüne düşülür
  assert.equal(foreignFilerInfo(job({ error_info: null })), null);
  assert.equal(foreignFilerInfo(job({ error_info: "x" })), null);
  assert.equal(foreignFilerInfo(job({ error_info: { ...TSMC, cik: 1046179 } })), null);
  assert.equal(foreignFilerInfo(job({ error_info: { ...TSMC, cik: "x1" } })), null);
  // Bilinmeyen yıllık form null sayılır; forms dizi değilse boş
  assert.equal(foreignFilerInfo(job({ error_info: { ...TSMC, annual_form: "10-K" } })).annual_form, null);
  assert.deepEqual(foreignFilerInfo(job({ error_info: { ...TSMC, forms: "6-K" } })).forms, []);
});

test("D1: ad null / boş olsa da tespit edilir; özne ad → ticker → genel ifade", () => {
  for (const name of [null, "", "   ", undefined]) {
    const info = foreignFilerInfo(job({ error_info: { ...TSMC, name } }));
    assert.ok(info, `name=${JSON.stringify(name)}`);
    assert.equal(info.name, null);
    assert.equal(foreignFilerSubject(info, "TSM", "Bu şirket"), "TSM");
    assert.equal(foreignFilerSubject(info, null, "Bu şirket"), "Bu şirket");
    assert.equal(foreignFilerSubject(info, "  ", "This company"), "This company");
    assert.equal(foreignFilerParagraphs(info, "TSM")[0].vars.name, "TSM");
  }
  const named = foreignFilerInfo(job({}));
  assert.equal(foreignFilerSubject(named, "TSM", "Bu şirket"), TSMC.name);
});

test("D2: yıllık form yok VE 6-K yok → null (genel hata görünümü)", () => {
  assert.equal(foreignFilerInfo(job({ error_info: { ...TSMC, annual_form: null, forms: [] } })), null);
  assert.equal(foreignFilerInfo(job({ error_info: { ...TSMC, annual_form: null, forms: ["20-F"] } })), null);
  assert.equal(foreignFilerInfo(job({ error_info: { ...TSMC, annual_form: null } })) !== null, true); // 6-K var
  assert.ok(foreignFilerInfo(job({ error_info: { ...TSMC, forms: [] } }))); // yıllık var, 6-K yok → geçerli
});

test("paragraflar: 20-F + 6-K → yıllık ve ara dönem cümlesi, sonra kapsam ve 'hata değil'", () => {
  const ps = foreignFilerParagraphs(TSMC, TSMC.name);
  assert.deepEqual(
    ps.map((p) => p.key),
    ["ingest.foreign.formsAnnualInterim", "ingest.foreign.scope", "ingest.foreign.notAnError"],
  );
  assert.deepEqual(ps[0].vars, { name: TSMC.name, annual: "20-F" });
});

test("paragraflar: 40-F → annual = 40-F", () => {
  const ps = foreignFilerParagraphs({ ...TSMC, annual_form: "40-F", forms: ["40-F", "6-K"] }, TSMC.name);
  assert.equal(ps[0].key, "ingest.foreign.formsAnnualInterim");
  assert.equal(ps[0].vars.annual, "40-F");
});

test("paragraflar: annual_form null (yalnızca 6-K) → yıllık cümlesi yazılmaz", () => {
  const ps = foreignFilerParagraphs({ ...TSMC, annual_form: null, forms: ["6-K"] }, TSMC.name);
  assert.equal(ps[0].key, "ingest.foreign.formsInterimOnly");
  assert.deepEqual(ps[0].vars, { name: TSMC.name });
});

test("paragraflar: 6-K yoksa 6-K'dan söz edilmez", () => {
  const ps = foreignFilerParagraphs({ ...TSMC, forms: ["20-F"] }, TSMC.name);
  assert.equal(ps[0].key, "ingest.foreign.formsAnnualOnly");
});

test("i18n: kullanılan her anahtar TR ve EN sözlükte var; yıllık olmayan metinde 10-K yerine geçmez", () => {
  const src = readFileSync(new URL("../src/i18n.ts", import.meta.url), "utf8");
  const dict = (name) => {
    const m = src.match(new RegExp(`const ${name}\\b[^=]*=\\s*\\{([\\s\\S]*?)\\n\\}(?: as const)?;`));
    assert.ok(m, name);
    const out = {};
    for (const x of m[1].matchAll(/^\s*"([A-Za-z0-9_.\-]+)"\s*:\s*\n?\s*"((?:[^"\\]|\\.)*)"/gm)) out[x[1]] = x[2];
    return out;
  };
  const tr = dict("tr");
  const en = dict("en");
  const keys = [
    "ingest.foreign.title",
    "ingest.foreign.formsAnnualInterim",
    "ingest.foreign.formsAnnualOnly",
    "ingest.foreign.formsInterimOnly",
    "ingest.foreign.scope",
    "ingest.foreign.notAnError",
    "ingest.foreign.edgarLink",
    "ingest.foreign.newTab",
    "ingest.foreign.thisCompany",
    "ingest.foreign.keptData",
    "home.scopeNote",
  ];
  for (const k of keys) {
    assert.ok(tr[k], `tr ${k}`);
    assert.ok(en[k], `en ${k}`);
    assert.notEqual(tr[k], en[k], k);
  }
  assert.equal(tr["ingest.foreign.title"], "Bu şirket FinSight'ın kapsamı dışında");
  assert.equal(en["ingest.foreign.title"], "This company is outside FinSight's scope");
  for (const d of [tr, en]) {
    assert.match(d["ingest.foreign.formsAnnualInterim"], /\{name\}.*\{annual\}/);
    assert.doesNotMatch(d["ingest.foreign.formsInterimOnly"], /\{annual\}|10-K/);
    assert.doesNotMatch(d["ingest.foreign.formsAnnualOnly"], /6-K/);
  }
});
