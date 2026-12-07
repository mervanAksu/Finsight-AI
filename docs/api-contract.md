# FinSight AI — API Sözleşmesi (v1, son ek v1.11; v1.12; v1.13; v1.14; v1.15; v1.16)

Backend ile frontend arasındaki tek doğruluk kaynağıdır. Alan eklemek serbesttir; alan adı
değiştirmek veya silmek bu dosya güncellenmeden yapılmaz.

- Tüm uç noktalar `/api` önekiyle sunulur. Derlenmiş arayüz (`frontend/dist`) aynı sunucuda `/` altından sunulur.
- Tarihler ISO 8601 (`"2025-06-30"`), parasal değerler USD cinsinden ham sayı (ölçeklenmemiş).
- Oranlar ham orandır (`0.253` = %25,3); `unit` alanı `"percent"` veya `"times"`.
- Eksik değer `null` ve mümkünse `reason` alanıyla döner; hiçbir zaman `0` ile doldurulmaz.
- Analiz içeren her yanıtta `disclaimer` (string) bulunur.
- Hata yanıtı: HTTP 4xx/5xx ve `{"detail": "Türkçe açıklama"}`.
- Bilinmeyen şirket: 404. Şirket var ama analiz yapılmamışsa ilgili alanlar `null` / boş liste.

Ortak nesneler:

```jsonc
// Company
{"ticker": "MSFT", "cik": "0000789019", "name": "MICROSOFT CORP", "sic": "7372",
 "sic_description": "Services-Prepackaged Software", "fiscal_year_end": "0630",
 "exchanges": ["Nasdaq"]}

// FilingRef
{"accession_no": "0000950170-25-100235", "form": "10-K", "filing_date": "2025-07-30",
 "report_date": "2025-06-30", "url": "https://www.sec.gov/Archives/edgar/data/789019/..."}

// Source (sayısal değerin kaynağı)
{"xbrl_tag": "us-gaap:NetIncomeLoss", "form": "10-K", "accession_no": "0000950170-25-100235",
 "filed": "2025-07-30", "derived_from": null,   // türetilmişse xbrl_tag "derived" ve etiket listesi
 "url": "https://www.sec.gov/Archives/edgar/data/789019/000095017025100235/"}  // başvuru klasörü
```

### Netleştirmeler (v1.1)
- Company alanlarından `sic`, `sic_description`, `fiscal_year_end` `null` olabilir; `exchanges` boş liste olabilir.
- `/overview` yanıtında `analyzed: bool` alanı vardır (metin analizi yapılmış mı). `/companies`
  listesinde de `analyzed` vardır. Arama sonuçlarında yalnızca `ingested` (finansal veri
  çekilmiş) bulunur.
- `/facts`: değeri olmayan dönem listede yer almaz (`value: null` gönderilmez).
- `/score` hesaplanamamışsa: `total`, `band`, `as_of_period`, `explanation` `null`; `components` boş.
  Gösterge anahtarları: oran anahtarları + `revenue_yoy`, `net_income_yoy`, `mdna_net_tone`,
  `risk_net_tone`, `risk_added`. Göstergelerde ek alanlar: `reason`, `threshold`.
- `/ask`: `model` LLM modunda LLM model adı, diğer modlarda gömme modeli adıdır.
  Soru gövdesi geçersizse 422 (FastAPI doğrulama hatası, `detail` bir dizi olabilir).
- `/compare`: finansal verisi çekilmiş her şirket karşılaştırılabilir (metin analizi gerekmez);
  bilinmeyen ticker 404, 2–4 dışı sayıda ticker 400. Şirketlerin `period_end` değerleri farklı olabilir.
- `/risk-changes`: karşılaştırma yoksa `old_filing` ve `new_filing` `null`, `counts` değerleri 0, `changes` boş.
- `/export.csv`: bilinmeyen şirket 404; analiz yoksa yalnızca `fact` ve `ratio` satırları.
- `/jobs`: `status = "error"` iken `progress` hatanın oluştuğu andaki değerdir.
- Sunucu tarafı metinler (etiketler, açıklamalar, uyarı) Türkçedir; arayüz bilinen anahtarları kendi çevirir.

### Netleştirmeler (v1.2)
- Aynı CIK'e bağlı birden fazla ticker (ör. GOOGL / GOOG) aynı şirketi gösterir: `{ticker}` alan
  tüm uç noktalar şirketin bilinen her ticker'ıyla çalışır. `company.ticker` şirketin ilk
  kaydedildiği birincil ticker'dır (istekteki ticker'dan farklı olabilir).
- `POST /ingest`: aynı şirket (CIK) için başka bir ticker'la başlatılmış çalışan iş varsa yeni iş
  açılmaz, onun kimliği döner.
- `/jobs`: hiçbir başvuru analiz edilemezse (ör. belgeler indirilemedi) iş `done` olur, uyarı
  eklenir; skor ve `analysis_updated_at` güncellenmez.
- `/ask`: `sources` içinde metni birebir aynı parçalar (eski ve yeni 10-K'da değişmeyen paragraf)
  tekrarlanmaz; yalnızca en yeni başvurununki yer alır. Çıkarımsal cevapta aynı cümle bir kez
  alıntılanır, bölüm alt başlıkları alıntılanmaz.
- `/ask`: şirketin parçaları yalnızca başka bir gömme modeliyle oluşturulmuşsa `mode: "not_found"`
  ile birlikte `warning` döner (yeniden analiz önerisi).
- `/ask`: `advice_refused: true` ve `mode: "not_found"` birlikteyse `answer` sabit tavsiye
  reddi + bulunamadı cümlesidir (metni v1.13'te). Diğer modlarda ret cümlesi cevabın başına
  eklenir.
- `/export.csv`: CSV'de uyarı yanıt başlığındadır: `X-FinSight-Disclaimer` (URL kodlu UTF-8,
  `decodeURIComponent` ile çözülür). CSV gövdesine yorum satırı eklenmez (Excel'de ilk satır
  sütun başlıklarıdır). Başlık CORS ile tarayıcıya açılmıştır (`Access-Control-Expose-Headers`).

## GET /api/health
```json
{"status": "ok", "version": "0.3.0",
 "models": {"sentiment": "ProsusAI/finbert", "embedding": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
            "llm": {"provider": "anthropic", "model": "claude-haiku-5-5", "enabled": true}}}
```
v1.3: yanıtta `"sec": {"user_agent_configured": true}` alanı da bulunur. `false` ise
`SEC_USER_AGENT` tanımlı değildir; arama yalnızca işlenmiş şirketlerde çalışır ve yeni şirket
çekilemez.
Yedek modeller kullanılıyorsa adlar `"lexicon-fallback"`, `"hashing-fallback"`; LLM yoksa `{"provider": "none", "model": null, "enabled": false}`.
FinBERT doğruluğu etkileyebilecek bir ayarla çalışıyorsa duygu modeli adına ek gelir: `"ProsusAI/finbert+int8"` (int8 kuantizasyon), `"ProsusAI/finbert+len256"` (max_length 256). Varsayılan ayarlarda ad `"ProsusAI/finbert"`dir. Bu, `/sentiment` ve `sentiment_summary` içindeki `model` alanı için de geçerlidir.

## GET /api/companies
İşlenmiş şirketler, ticker sırasıyla.
```json
[{"ticker": "MSFT", "cik": "0000789019", "name": "MICROSOFT CORP", "sic_description": "...",
  "analyzed": true, "last_filing_date": "2025-07-30",
  "score": {"total": 78.4, "band": "Güçlü"}}]
```
`score` analiz yoksa `null`.

## GET /api/companies/search?q=micro&limit=10
SEC ticker listesinde (önbellekteki `company_tickers.json`) ticker, ad veya CIK araması (FR-01).
```json
[{"ticker": "MSFT", "cik": "0000789019", "name": "MICROSOFT CORP", "ingested": true}]
```
Liste henüz indirilmemişse ve SEC'e erişilemiyorsa yalnızca işlenmiş şirketlerde arar.

v1.3: aramanın kapsamı yanıt başlıklarında bildirilir (gövde değişmez, CORS ile açıktır):

| Başlık | Değer |
| --- | --- |
| `X-FinSight-Search-Scope` | `sec` (SEC ticker listesi + işlenmiş şirketler) veya `local` (yalnızca işlenmiş şirketler) |
| `X-FinSight-Search-Reason` | Yalnızca `local` iken: `sec_user_agent_missing` (`SEC_USER_AGENT` tanımlı değil) veya `sec_unavailable` (ağ / SEC hatası; 5 dk sonra yeniden denenir) |

Arayüz `local` kapsamında sonuç listesinin altında nedenini gösterir; sessiz düşüş olmaz.

## POST /api/companies/{ticker}/ingest
Gövde: `{"analyze": true}` (varsayılan true). Arka planda veri çekme + analiz başlatır (FR-15).
Yanıt 202: `{"job_id": 7, "status": "queued"}`. Aynı şirket için çalışan iş varsa onun kimliği döner.

## GET /api/jobs/{job_id}
```json
{"id": 7, "ticker": "MSFT", "status": "running", "step": "Duygu analizi (10-K 2025)",
 "progress": 0.6, "error": null, "started_at": "2026-11-18T13:00:00Z", "finished_at": null,
 "request_count": 14}
```
`status`: `queued | running | done | error`. `progress` 0–1. v1.13: sabit aşama anahtarı `stage`.

## GET /api/companies/{ticker}/overview
```json
{"company": {Company},
 "score": {"total": 78.4, "band": "Güçlü", "as_of_period": "2025-06-30"},
 "key_metrics": [
   {"metric": "revenue", "label": "Gelir", "value": 281724000000, "period_end": "2025-06-30",
    "yoy": 0.149, "source": {Source}}
 ],
 "latest_filings": [{FilingRef}],
 "sentiment_summary": {"filing": {FilingRef}, "mdna_net_tone": 0.08, "risk_net_tone": -0.52, "model": "ProsusAI/finbert"},
 "risk_summary": {"added": 4, "removed": 1, "modified": 9, "unchanged": 120},
 "analysis_updated_at": "2026-11-18T13:05:00Z",
 "disclaimer": "..."}
```
`key_metrics` sırası: revenue, net_income, operating_cash_flow, total_assets, total_liabilities, stockholders_equity.
`sentiment_summary`, `risk_summary` analiz yoksa `null`.

## GET /api/companies/{ticker}/facts?metric=revenue
```json
{"company": {Company},
 "metrics": [
   {"metric": "revenue", "label": "Gelir", "kind": "duration",
    "values": [{"period_start": "2024-07-01", "period_end": "2025-06-30", "value": 281724000000,
                "yoy": 0.149, "source": {Source}}]}
 ],
 "disclaimer": "..."}
```
`metric` verilmezse tüm kalemler (bkz. `.claude/skills/financial-analysis`). `values` eskiden yeniye. `kind`: `duration | instant`.

## GET /api/companies/{ticker}/ratios
```json
{"company": {Company},
 "periods": ["2023-06-30", "2024-06-30", "2025-06-30"],
 "ratios": [
   {"key": "net_margin", "label": "Net kâr marjı", "formula": "Net kâr / Gelir",
    "unit": "percent", "higher_is_better": true,
    "values": [{"period_end": "2025-06-30", "value": 0.361, "status": "ok", "reason": null, "note": null,
                "inputs": [{"metric": "net_income", "value": 101832000000, "accession_no": "..."}]}]}
 ],
 "disclaimer": "..."}
```
`status`: `ok | missing`. `values` her dönem için bir öğe, `periods` sırasıyla.

## GET /api/companies/{ticker}/score
```json
{"total": 78.4, "band": "Güçlü", "as_of_period": "2025-06-30", "weights_version": "v1-2026-11",
 "components": [
   {"key": "profitability", "label": "Kârlılık", "weight": 25, "score": 92.5, "available": true,
    "indicators": [{"key": "net_margin", "label": "Net kâr marjı", "value": 0.361, "display": "%36,1", "points": 100.0}],
    "explanation": "Net kâr marjı %36,1 (eşik %0–%20 → 100 puan) ..."}
 ],
 "missing_components": [],
 "explanation": "Toplam skor 7 bileşenin ağırlıklı ortalamasıdır ...",
 "disclaimer": "..."}
```
Skor hesaplanamamışsa 200 ile `{"total": null, "components": [], ...}`.

## GET /api/companies/{ticker}/filings?form=10-K&limit=50
```json
{"company": {Company},
 "filings": [{"accession_no": "...", "form": "8-K", "filing_date": "2025-07-30", "report_date": "2025-07-30",
              "items": ["2.02", "9.01"], "item_labels": ["Faaliyet sonuçları ve finansal durum", "Finansal tablolar ve ekler"],
              "url": "...", "analyzed": false}],
 "disclaimer": "..."}
```
`form` verildiğinde değişiklik başvuruları (`10-K/A`) da dahildir. Yeniden eskiye sıralı.

## GET /api/companies/{ticker}/sentiment
```json
{"model": "ProsusAI/finbert",
 "sections": [
   {"filing": {FilingRef}, "item_code": "7", "title": "Yönetimin Değerlendirmesi (MD&A)",
    "sentence_count": 812, "positive": 210, "negative": 140, "neutral": 462,
    "net_tone": 0.086,
    "top_negative": [{"sentence": "...", "score": 0.97}],
    "top_positive": [{"sentence": "...", "score": 0.95}]}
 ],
 "disclaimer": "..."}
```
`item_code`: `"1A"` (risk faktörleri) veya `"7"` (MD&A); 10-Q için `"2"` (MD&A) ve `"1A"`.
Bölümler başvuru tarihine göre eskiden yeniye. `top_*` en fazla 5 cümle.

## GET /api/companies/{ticker}/risk-changes
```json
{"old_filing": {FilingRef}, "new_filing": {FilingRef},
 "counts": {"added": 4, "removed": 1, "modified": 9, "unchanged": 120},
 "changes": [{"change_type": "added", "old_text": null, "new_text": "...", "similarity": null},
             {"change_type": "modified", "old_text": "...", "new_text": "...", "similarity": 0.71}],
 "disclaimer": "..."}
```
`changes` yalnızca `added | removed | modified` içerir (önce added, sonra modified, sonra removed).
Karşılaştırılacak iki 10-K yoksa `old_filing: null`, `changes: []`.

## POST /api/companies/{ticker}/ask
Gövde: `{"question": "Tedarik zinciri riskleri nasıl değişti?"}` (1–500 karakter).
```json
{"question": "...", "answer": "Şirket ... belirtmektedir [1]. ... [2]",
 "found": true,
 "sources": [{"n": 1, "chunk_id": 412, "section": "1A", "section_title": "Risk Faktörleri",
              "form": "10-K", "filing_date": "2025-07-30", "accession_no": "...", "url": "...",
              "text": "alıntılanan parça ...", "similarity": 0.62}],
 "mode": "llm",
 "model": "claude-haiku-5-5", "latency_ms": 2140, "disclaimer": "..."}
```
`mode`: `llm` (LLM cevabı) | `extractive` (LLM yok veya cevabı kullanılamadı; en ilgili alıntılar) | `not_found`.
`advice_refused` (bool, her zaman var): soru yatırım tavsiyesi niyeti taşıyorsa `true`; cevabın
başına sabit ret cümlesi eklenir, yalnızca rapor olguları verilir. `warning` (isteğe bağlı
string): ör. parçalar farklı bir gömme modeliyle oluşturulmuşsa yeniden analiz uyarısı.
LLM açıkken `extractive` dönerse `warning` nedeni yazar (cevap alınamadı / doğrulanabilir ifade
kalmadı / günlük sınır doldu); `extractive` ve `warning` yoksa LLM yapılandırılmamıştır.
`mode: "llm"` iken cevap uzunluk sınırında kesildiyse `warning` bunu bildirir.
LLM cevabındaki tavsiye cümleleri ve atıfsız sayısal cümleler sunucuda ayıklanır.
`found=false` iken `answer` "bulunamadı" anlamında sabit bir cümledir ve `sources` boştur.
v1.13'ten itibaren cümle kapsamlıdır ve yanıtta `searched` vardır (bkz. v1.13).

## GET /api/compare?tickers=AAPL,MSFT
2–4 şirket (FR-13).
```json
{"ratio_meta": [{"key": "net_margin", "label": "Net kâr marjı", "unit": "percent", "higher_is_better": true}],
 "companies": [{"ticker": "MSFT", "name": "...", "period_end": "2025-06-30",
                "score": {"total": 78.4, "band": "Güçlü"},
                "ratios": {"net_margin": 0.361, "roe": null}}],
 "disclaimer": "..."}
```

## GET /api/companies/{ticker}/export.csv
FR-16. `text/csv; charset=utf-8`, UTF-8 BOM ile (Excel uyumu). Sütunlar:
`ticker,cik,section,key,label,period_start,period_end,value,unit,status,xbrl_tag,form,accession_no,filed`.
`section`: `fact | ratio | score`. Uyarı metni `X-FinSight-Disclaimer` yanıt başlığındadır
(bkz. Netleştirmeler v1.2); CSV'nin ilk satırı her zaman sütun başlıklarıdır.

## v1.4 — Güncel (TTM) veri ve tazelik (Aşama 4, yalnızca ekleme)

Kaynak: `docs/asama4-sozlesme.md`. Mevcut alanların adı ve anlamı değişmez.

**Dayanak (`basis`).** Son 10-K'dan sonra yayımlanmış bir 10-Q varsa son dönem **TTM**'dir
(`"ttm"`): süreli kalemler `A + YTD_cur − YTD_prior`, anlık kalemler o 10-Q'nun bilançosu
(dönem sonu `E_Q`). Yoksa `"annual"`. Bir kalemin TTM parçası eksikse o kalem için yıllık
değer kullanılır ve nedeni yazılır (uydurma/oranlama yok).

Source nesnesine TTM noktalarında ek alanlar (NFR-06):
```jsonc
{"xbrl_tag": "us-gaap:Revenues", "form": "10-Q", "accession_no": "...", "filed": "2026-10-28",
 "derived_from": null, "url": "...",
 "basis": "ttm",
 "parts": [{"role": "annual", "metric": null, "xbrl_tag": "us-gaap:Revenues", "form": "10-K",
            "accession_no": "...", "period_start": "2025-07-01", "period_end": "2026-06-30",
            "value": 1200, "url": "..."},
           {"role": "ytd_current", ...}, {"role": "ytd_prior", ...}]}
```
`role`: `annual | ytd_current | ytd_prior | component`. Her parçada ayrıca `restated` (bool)
ve `original_value`: aynı dönem için daha önce farklı değer raporlanmışsa (yeniden düzenlenmiş
karşılaştırma, 10-Q/A) `restated: true` ve ilk raporlanan değer; hesapta en son raporlanan
değer kullanılır. Türetilmiş TTM'de (`xbrl_tag: "derived"`, ör. brüt kâr = gelir TTM − maliyet
TTM, toplam yükümlülük = LSE − özkaynak) `parts` öğeleri `role: "component"` ve `metric`
doludur; `derived_from` yine etiket listesidir. Anlık (bilanço) TTM noktasında `parts` boştur
(doğrudan 10-Q değeri). TTM yalnızca yıllık serinin birincil XBRL etiketinden üretilir.
`basis: "ttm"` ancak gelir veya net kâr TTM ise; yalnızca bilanço 10-Q'ya geçtiyse dayanak
`"annual"` kalır.

### /score ve /overview.score
Ek alanlar: `basis` (`"ttm" | "annual"`), `as_of_filing` (`{"form", "accession_no",
"filing_date"}` — skorun dayandığı başvuru), `data_through` (= `as_of_period`),
`method_version` (`"v2.2-2026-12-ttm"` — v1.10; önceki kayıtlarda `"v2.1-2026-12-ttm"`, `"v2-2026-11-ttm"`; Aşama 4 öncesi kayıtlı skorlarda `"v1-2026-11"` ve
`basis: "annual"`). `/score`'da ayrıca `basis_notes` (TTM'si hesaplanamayıp yıllığa düşen
kalemler, Türkçe). `weights_version` `"v1-2026-11"` kalır (ağırlık ve eşikler değişmedi).
Göstergelerde ek `note` (ör. büyüme: "TTM büyümesi hesaplanamadı; yıllık YoY kullanıldı") ve
metin tonu göstergesinde `source` (`{form, accession_no, filing_date}`): MD&A tonu en son
analiz edilen başvurudan (10-K Item 7 veya daha yeni 10-Q Part I Item 2), risk tonu en son
10-K'dan. Büyüme göstergeleri TTM ↔ önceki TTM (`A_önceki + YTD_prior − YTD_prior2`).

### /overview
- `key_metrics[]` ek alanlar: `basis` (`"ttm" | "annual"`), `ttm` (`{"value", "period_start",
  "period_end", "yoy", "source"}` veya `null`), TTM şirketinde TTM'si olmayan kalemde
  `ttm_reason`. `value` / `period_end` / `yoy` son **yıllık** değer olarak kalır.
- `latest_filing`: en son analiz edilen 10-K/10-Q (FilingRef) veya `null`.

### /ratios
- `periods` listesinin sonuna TTM dönemi eklenir (`E_Q`, ör. `"2026-09-30"`).
- `period_info`: `[{"period_end", "basis", "label"}]` (`label` yıllıkta `"2026-06-30"`, TTM'de
  `"TTM 2026-09-30"`).
- Her oranda `basis` (en son noktanın dayanağı); her değerde `basis`. TTM sütununda
  girdilerin yalnızca bir kısmı yıllık değere düşmüşse oran hesaplanmaz (v1.10); tümü yıllıksa
  `note`: `"TTM yok, yıllık değer kullanıldı: current_assets, current_liabilities"`.
  Ortalamalı oranlarda (ROA/ROE) önceki değer `E_Q − 1 yıl` bilançosudur.
- `/compare` ve `/export.csv` aynı (TTM dahil) dönem listesini kullanır. `/compare`
  `companies[]` öğelerinde ek: `basis` (`"ttm" | "annual"`, son sütunun dayanağı) ve
  `as_of_period` (= `period_end`).

### /facts
`metrics[].values` yalnızca yıllık seridir (değişmedi). Ek alan `metrics[].latest`: dinamik
seriden TTM (süreli) veya E_Q 10-Q bilanço (anlık) noktası —
`{"period_start", "period_end", "value", "yoy", "source", "basis": "ttm"}`; TTM yoksa `null`.

### GET /api/companies/{ticker}/freshness (yeni)
```json
{"checked_at": "2026-11-23T09:30:00Z",
 "sec_latest": {"form": "10-Q", "filing_date": "2026-10-28", "report_date": "2026-09-30",
                "accession_no": "0000950170-26-000123"},
 "analyzed_latest": {"form": "10-K", "filing_date": "2026-07-30", "report_date": "2026-06-30",
                     "accession_no": "..."},
 "new_filings": [{"form": "10-Q", "filing_date": "2026-10-28", "report_date": "2026-09-30",
                  "accession_no": "..."}],
 "stale": true, "error": null, "disclaimer": "..."}
```
- Yalnızca kayıtlı şirketler: kayıtsız ticker 404 (SEC'e istek gitmez); geçersiz ticker 400.
- `stale`: SEC'te veritabanında olmayan, en son kayıtlı 10-K/10-Q'dan eski olmayan bir
  10-K/10-Q (/A) varsa `true`. 8-K'lar `new_filings`'te listelenir ama `stale` yapmaz.
- `analyzed_latest`: analiz edilmiş en son 10-K/10-Q (yoksa kayıtlı en son 10-K/10-Q).
- SEC sonucu şirket başına süreç içinde 15 dk tutulur (**hata sonuçları dahil**); küresel
  "fresh" istek bütçesi dakikada 10'dur. SEC'e ulaşılamazsa veya bütçe doluysa HTTP 200,
  `stale: null`, `error`: Türkçe neden.
- `xbrl_pending` (bool) ve `xbrl_note`: en son kayıtlı 10-Q (son 10-K'dan yeni) TTM
  noktalarında görünmüyorsa `true` + Türkçe açıklama (SEC companyfacts gecikmesi; skor
  şimdilik önceki döneme dayanır). `stale` hesabını etkilemez.
- "Güncelle" düğmesi `POST /ingest` çağırır (artımlı; submissions/companyfacts önbelleği
  atlanarak taze alınır). Aynı şirket (CIK) için etkin iş varsa — başka süreçte (refresh CLI,
  otomatik yenileyici) açılmış olsa da — **202** ve mevcut işin kimliği döner. Yalnızca başka
  bir süreç kilidi tam o anda almış ve işini henüz oluşturmamışsa (≤ 1 dk aralık) **409**
  (`detail`: "Bu şirket için başka bir süreç iş başlatıyor; biraz sonra tekrar deneyin.").

### /health
`sec.json_ttl_seconds` (submissions/companyfacts önbellek süresi, `FINSIGHT_SEC_JSON_TTL`,
varsayılan 3600, en az 300) ve üst düzeyde `auto_refresh_minutes` (`FINSIGHT_AUTO_REFRESH_MINUTES`;
0 = kapalı, açıksa en az 30). Geçersiz değerde uygulama `ConfigError` ile başlamaz.

## v1.6 — Skor kapsamı ve karşılaştırılabilirlik (P1, yalnızca ekleme)

Amaç: iki skorun farklı gösterge kümeleriyle hesaplanıp hesaplanmadığı ve yöntemin şirkete
uygun olup olmadığı yanıtta yapılandırılmış alan olarak görünsün (önceden yalnızca
`explanation` metnindeydi). Puan hesabı, ağırlıklar ve eşikler değişmedi (`weights_version`
`"v1-2026-11"`, `method_version` `"v2-2026-11-ttm"`).

### /score, /overview.score ve /compare.companies[].score — ek alanlar

```jsonc
{"coverage": 0.85,          // kullanılan ağırlık / toplam ağırlık (0–1); skor üretilmediyse de dolu
 "used_weight": 85,         // hesaplanabilen bileşenlerin ağırlık toplamı
 "total_weight": 100,
 "applicability": {"status": "standard",   // "standard" | "limited"
                   "note": null}}          // "limited" ise Türkçe açıklama
```

- `coverage`, v1.6 öncesinde kaydedilmiş skorlarda bileşenlerin `weight` ve `available`
  alanlarından türetilir (yeniden analiz gerekmez). Bileşen listesi boşsa (skor yok) `null`.
- `applicability.status = "limited"`: şirketin SIC kodu 6000–6799 (finans, sigorta, gayrimenkul).
  Bu kuruluşlarda dönen varlık / kısa vadeli yükümlülük ayrımı ve kaldıraç ölçütleri genel
  sanayi şirketleriyle aynı anlamı taşımaz; skor yine hesaplanır ama uyarıyla döner. SIC yoksa
  veya bu aralıkta değilse `"standard"`. Şirket bilgisi olmadan üretilen görünümde `null`
  (API'deki üç uç nokta her zaman şirketle üretir).
- `/compare.companies[].score` yalnızca `total`, `band`, kapsam alanları (`coverage`, `used_weight`,
  `total_weight`), `applicability`, `basis`,
  `as_of_period`, `method_version` taşır (ScoreBrief genişletildi). `/companies` listesindeki `score` değişmedi.

### /compare — ek alan

```jsonc
{"score_notes": ["Skorlar farklı gösterge kapsamıyla hesaplandı (kullanılan ağırlık: MSFT %100, JPM %70); eksik bileşenlerin ağırlığı kalanlara dağıtıldığı için toplamlar doğrudan kıyaslanamaz.",
                 "JPM: finans, sigorta veya gayrimenkul sektöründe (SIC 6000–6799); skor yöntemi bu kuruluşlar için tasarlanmadı."]}
```

Skorlar doğrudan karşılaştırılamıyorsa nedenler (Türkçe, sıralı; karşılaştırılabilirse `[]`).
Üretildiği durumlar: kapsam (`coverage`) farklı, dayanak (`basis`) farklı, `as_of_period`
farkı 45 günden fazla (farklı çeyrek sonları; 52–53 haftalık mali yıl kaymaları değil; bir
aylık mali yıl sonu farkı da not almaz, ör. Ocak sonu ↔ Aralık sonu),
`method_version` farklı, bir şirketin `applicability` değeri `"limited"` (bu not skoru olan
tek şirket olsa da verilir). Skoru olmayan şirket nota girmez.

## v1.9 — Skor güvenilirliği (Paket A + D, yalnızca ekleme)

Amaç: "Bu puanın güvenilirliği nasıl test edildi, hangi koşullarda yanıltıcı olabilir?"
sorusuna her şirket için ölçülmüş bir cevap. Puan hesabı, ağırlıklar ve eşikler **değişmez**
(`weights_version` `"v1-2026-11"`, `method_version` `"v2-2026-11-ttm"`); bu ek yalnızca ölçer ve
uyarır. Modül: `backend/finsight/reliability.py`. FR-11, NFR-06, NFR-12.

### /score ve /overview.score — ek alan `reliability`

```jsonc
{"reliability": {
  "status": "ok",                 // "ok" | "unavailable"
  "reason": null,                 // unavailable ise Türkçe neden
  "level": "high",                // "high" | "medium" | "low" (aşağıdaki kural); unavailable → null
  "method": "mc-v2",
  "samples": 1000, "seed": 20261201,
  "perturbation": {"weight_points": 5, "threshold_share": 0.2},
  "interval": {"low": 78.4, "high": 86.1, "level": 0.9},   // 5. ve 95. yüzdelik, 1 ondalık
  "band_stability": 0.94,         // örneklerin taban bantla aynı bantta kalma oranı (0–1)
  "band_distribution": {"Güçlü": 0.94, "Dengeli": 0.06, "İzlenmeli": 0.0, "Zayıf": 0.0},
  "nearest_band_edge": {"edge": 75, "distance": 7.7},       // 45 / 60 / 75 sınırlarından en yakını
  "saturated_indicators": ["fcf_margin"],   // değeri eşik aralığının dışında kalan (puan 0/100'e takılan) göstergeler
  "used_indicators": 12,          // değerle puanlanan gösterge sayısı (kural tabanlı puanlar hariç)
  "caveats": [
    {"code": "negative_equity_profitable", "severity": "high",   // "high" | "medium" | "info"
     "message": "Türkçe açıklama",
     "evidence": {"stockholders_equity": -1200000000, "net_income": 8100000000},
     "source": {"form": "10-K", "accession_no": "…", "filing_date": "2025-02-20"}}   // yoksa null
  ],
  "explanation": "Türkçe özet: aralık, bant kararlılığı, uyarı sayısı ve ölçümün ne olmadığı",
  "computed_with": {"weights_version": "v1-2026-11", "method_version": "v2-2026-11-ttm"}}}
```

**Paket A — yöntem belirsizliği (Monte Carlo).** Aynı veri, oran ve metin sinyalleriyle
`scoring.compute_score(components_spec=…)` 1000 kez çağrılır (sabit tohum → aynı girdi her zaman
aynı sonucu verir). Her örnekte bağımsız olarak:
- her bileşenin ağırlığı `U(w − d, w + d)`, `d = min(5, w − 1)` (bench_score'daki ±5 puan
  sınırı; simetrik. `mc-v1` kayıtlarında alt sınır `max(1, w − 5)` idi);
- her göstergenin eşikleri `a' = a + U(−0,2; 0,2)·(b − a)`, `b' = b + U(−0,2; 0,2)·(b − a)`
  (bench_score'daki aralığın %20'si; ters yönlü göstergede de geçerli).

Kural tabanlı puanlar (net kâr ≤ 0 iken nakit akışı kuralı, negatif özkaynakta kaldıraç = 0) ve
hesaplanamayan bileşenler örneklerde de aynı kalır (bunlar `compute_score` içindeki kurallardır).
Bu aralık **istatistiksel güven aralığı değildir**: yalnızca ağırlık ve eşik seçiminin skora
etkisini ölçer; veri hatasını, sektör farkını ve geleceği öngörme gücünü kapsamaz (bunu
`explanation` da söyler). Toplam üretilemeyen örnek (kullanılan ağırlık < 50) yüzdeliklere
girmez; böyle örnek varsa `explanation`'da sayısı belirtilir.

**Paket D — yanıltıcı olabilecek koşullar (`caveats`).** Kurallar skorun dayandığı dönem
(`as_of_period`, TTM varsa TTM) için değerlendirilir; her uyarı kanıt değerleri ve mümkünse
kaynak başvuruyla döner. Uyarı eşikleri skor eşiği değildir, yalnızca dikkat çeker:

| `code` | Koşul | `severity` |
| --- | --- | --- |
| `financial_sector` | SIC 6000–6799 (`applicability.status = "limited"`) | high |
| `low_coverage` | `coverage < 1` (eksik bileşen ağırlığı kalanlara dağıtıldı) | `coverage < 0,85` → high, değilse medium |
| `negative_equity_profitable` | özkaynak ≤ 0 **ve** net kâr > 0 **ve** faaliyet nakit akışı > 0 (kaldıraç kural gereği 0; geri alım / temettü birikimi olabilir) | high |
| `nonoperating_gain` | net kâr marjı > 0 ve net kâr marjı − faaliyet kâr marjı > 0,05 (faaliyet dışı / tek seferlik kazanç kârlılığı şişirmiş olabilir; zarar eden şirkette uygulanmaz) | medium |
| `nonoperating_loss` | faaliyet kâr marjı > 0 ve faaliyet kâr marjı − net kâr marjı > 0,15 (olağandışı gider, değer düşüklüğü olabilir) | medium |
| `high_accruals` | net kâr > 0 ve (net kâr − faaliyet nakit akışı) / toplam varlık > 0,10 (Sloan, 1996) | medium |
| `small_revenue_base` | gelir < 100 milyon USD (yüzde büyüme oynak) | medium |
| `large_asset_change` | toplam varlık bir yılda > %50 arttı veya > %33 azaldı (hızlı büyüme, birleşme / satın alma veya elden çıkarma olabilir; oranlar ve büyüme önceki dönemle doğrudan karşılaştırılamayabilir) | medium |
| `fallback_tone_model` | metin tonu bileşeni kullanıldı ve duygu modeli FinBERT değil (yedek sözlük) | medium |
| `restated_data` | skorun kullandığı temel kalemlerden biri sonradan düzeltilmiş (`restated`) | info |
| `near_band_edge` | `nearest_band_edge.distance < 2,5` | medium |

**`level` kuralı** (açık ve sabit):
- `"low"`: `band_stability < 0,70` **veya** severity `high` olan bir uyarı var **veya** `coverage < 0,85`;
- `"high"`: `band_stability ≥ 0,90` **ve** `coverage = 1` **ve** `high`/`medium` uyarı yok;
- diğer durumlar `"medium"`.

**Uygulama netleştirmeleri (backend, v1.9).**
- Hiçbir örnekte toplam üretilemezse `interval`, `band_distribution`, `band_stability` `null`
  olur ve `level = "low"`; `band_distribution` değerleri ve `band_stability` 3 ondalığa yuvarlanır
  (`band_stability` = taban bandın payı).
- `restated_data` yalnızca TTM dayanağında değerlendirilebilir (ilk raporlanan değer TTM
  parçalarında, `derived_from[].original_value`); yıllık dayanakta bu bilgi tutulmadığı için
  uyarı üretilmez. Kaynak başvurunun tarihi bu uyarıda `null` olabilir.
- `high_accruals` paydası dönem sonu toplam varlıktır (Sloan ortalama varlık kullanır).
- `fallback_tone_model` yalnızca tonu üreten model adı biliniyorsa verilir (adında "finbert"
  geçmiyorsa yedek sayılır).
- `low_coverage` ve `near_band_edge` uyarılarının `source` alanı skorun `as_of_filing`'idir;
  `financial_sector` için `null`.
- `evidence` anahtarları ve birimleri (sayılar ham; para USD, oranlar ham oran `0.12` = %12):
  | Anahtar | Birim | Uyarı |
  | --- | --- | --- |
  | `revenue`, `net_income`, `operating_cash_flow`, `total_assets`, `prior_total_assets`, `stockholders_equity` | USD | ilgili kurallar |
  | `net_margin`, `operating_margin`, `difference`, `accrual_ratio`, `change`, `coverage` | oran | marj, tahakkuk, varlık değişimi, kapsam |
  | `used_weight`, `total_weight`, `total`, `edge`, `distance` | puan | `low_coverage`, `near_band_edge` |
  | `period_end`, `prior_period_end` | ISO tarih | `large_asset_change` |
  | `missing_components` | bileşen anahtarı listesi | `low_coverage` |
  | `sic`, `tone_model` | metin | `financial_sector`, `fallback_tone_model` |
  | `items` | `[{metric, role, period_end, value, original_value, accession_no, form}]` | `restated_data` |
- `saturated_indicators` bilgi amaçlıdır: değeri eşik aralığının dışında kalan göstergelerin
  puanı 0 veya 100'e takılır, bu göstergelerde eşik kaydırması skoru değiştirmez. Çok sayıda
  doygun gösterge, yüksek bant kararlılığının bir kısmının bu tavan / taban etkisinden geldiğini
  gösterir (ayırt etme gücü sınırlı).
- `level` kuralı **ham** (yuvarlanmamış) bant kararlılığıyla değerlendirilir; yanıttaki
  `band_stability` 3 ondalığa yuvarlanmış gösterimdir (ör. ham 0,6996 → `0.7` gösterilir ama
  `level = "low"`).
- Uyarı kurallarında kullanılan her kalemin (akış ve bilanço) dönem sonu skorun `as_of_period`'u
  ile ±7 gün eşleşmelidir (oranlarla aynı kural). TTM dayanağında TTM'si olmayıp yıllık değere
  düşen kalem bu kurallara girmez; o kural sessizce atlanır (farklı dönemler karıştırılmaz).
  Marj kuralları için net kâr, faaliyet kârı ve gelir aynı dönemde olmalıdır.
- `restated_data` yalnızca önemli düzeltmeleri alır (ilk ve son değer arasındaki göreli fark
  > %0,1; `xbrl._materially_restated`, birim yuvarlamaları sayılmaz); `items` (kalem,
  accession_no, dönem) üçlüsüne göre tekildir.
- Kural gereği puanı sabitlenen bileşenin (negatif özkaynakta kaldıraç = 0) göstergeleri
  `used_indicators` ve `saturated_indicators`'a girmez. Bunun için `/score.components[]`'e
  bilgi alanı `override` (bool; puan kural gereği sabitlendi) eklendi; puan ve toplam değişmez.
  v1.9 öncesi kayıtlı skorlarda bu alan yoktur.
- Taban skor `interval` dışında kalabilir: ağırlık aralığı küçük ağırlıklarda asimetriktir
  (ör. 5 puanlık bileşen `U(1, 10)`) ve doygun göstergeler eşik kaydırmasına tek yönlü tepki
  verir; bu bir hata değildir. `financial_sector` uyarısı, hesaplama anındaki SIC kodunu kullanır
  (sonradan değişen SIC kayıtlı uyarıyı güncellemez; `applicability` ise isteğe göre hesaplanır).
- `jobs.compute_and_save_score` içinde güvenilirlik hesabı hata verirse skor yine kaydedilir ve
  `reliability` `{"status": "unavailable", "reason": "Güvenilirlik hesaplanamadı: …"}` olur.

**Kayıt ve eski skorlar.** `reliability` analiz sırasında (`jobs.compute_and_save_score`)
hesaplanır ve skor kaydının içinde saklanır; istek anında hesaplanmaz (NFR-04). v1.9 öncesi
kayıtlı skorlarda ve toplamı üretilmemiş skorlarda `{"status": "unavailable", "reason": "…",
"level": null, "interval": null, "band_stability": null, "band_distribution": null,
"nearest_band_edge": null, "saturated_indicators": [], "used_indicators": null, "caveats": [],
"explanation": null, "computed_with": null, …}` döner (`method`, `samples`, `seed`, `perturbation` dolu).
Eski skorlar SEC'e gitmeden `python -m finsight.reliability [TICKER …]` ile yeniden hesaplanır
(veritabanındaki veriden skor + güvenilirlik; yeni skor kaydı yazılır, toplam değişmez).
`/compare` ve `/companies` değişmez.

**Arayüz.** Genel bakış sekmesinde skorun altında "Skor güvenilirliği" kartı: seviye
(Yüksek / Orta / Düşük), aralık ("78,4–86,1; yöntem belirsizliği, %90"), bant kararlılığı,
en yakın bant sınırı, uyarı listesi (önem sırasıyla) ve "Nasıl ölçüldü?" açıklaması. PDF
çıktısında da görünür. `unavailable` ise nedeni gösterilir.

### v1.9.1 — TTM geri düşüş dönem uyumu (davranış düzeltmesi, şekil aynı)

- TTM'si hesaplanamayan kalemde yıllık değere **yalnızca son mali yılın dönem sonu (`E_A`,
  ±7 gün) değeri** varsa düşülür. Kalemin en son yıllık değeri `E_A`'dan eskiyse (ör. etiket
  son 10-K'larda artık raporlanmıyor) TTM sütununda o kalem yoktur: oran `value: null`,
  `reason: "eksik veri: <kalem>"`; skor göstergesi o kalemsiz hesaplanır (FR-11, NFR-06).
  Başka etikete geçilmez.
- `basis_notes` / `ttm_reason` bu kalem için: "TTM hesaplanamadı (…); son mali yıl
  (2026-06-30) yıllık değeri yok, en son yıllık değer 2024-06-30 (kullanılmadı)".
- Büyüme göstergesinin yıllık YoY'a geri düşüşü de aynı kurala uyar (güncel değer `E_A`'da
  değilse `null` + "eksik veri: <kalem>").
- Yıllık sütunlar ve TTM'si olan kalemler değişmez. `method_version` `"v2.1-2026-12-ttm"`
  (`weights_version` `"v1-2026-11"` aynı); `reliability.computed_with.method_version` de
  aynıdır. Daha önce `"v2-2026-11-ttm"` ile kaydedilmiş skorlar olduğu gibi döner;
  `/compare` sürüm farkı notu mevcut kuralla gösterilir. Yeniden hesaplama:
  `python -m finsight.reliability`.

## v1.16 — Sermaye yapısı bağlam katmanı ve `capital_return_low_equity` (yalnızca ekleme; skor aynı)

Durum: **uygulandı (iki tur inceleme; 7 Aralık 2026)**. Tanımların ve eşiklerin tek kaynağı ön kayıttır:
`docs/dogrulama-plani-baglam.md` (commit f1946eb; Q20 = 0,276, commit cd4676e). Bu bölüm
yalnızca API şeklini ve arayüzü tanımlar. Ön kayıtla çelişen bir şey varsa ön kayıt geçerlidir.

**Skor, ağırlıklar, eşikler, bant ve Monte Carlo değişmez.** Yöntem sürümü artmaz.

### Yeni XBRL kalemleri (FR-03)

`xbrl.METRICS`'e eklenir (yıllık, süreli kalemler; ön kayıt §2'deki okuma sırası, ilk bulunan
alınır): `share_repurchases`, `dividends_paid`, `interest_expense`. Veritabanına diğer kalemler
gibi kaydedilir ve `/facts`'te görünür. "Temel kalemler" ve Finansallar tablosunda
**gösterilmez** (arayüz yalnızca bilinen anahtarları listeler). TTM ve çeyreklik seri üretilmez.
Geri alım ve temettü değerleri negatif işaretli gelirse (bazı şirketler çıkışı eksi yazar) mutlak
değer alınır. Faiz gideri mutlak değere çevrilmez: ≤ 0 ise `interest_coverage` `null` ("faiz
gideri yok veya raporlanmadı").
- "İlk bulunan": her mali yıl için ön kayıttaki sırayla ilk etiketin değeri alınır (diğer
  kalemlerdeki "birincil etiket" kuralı bu üç kalemde uygulanmaz; toplama yok).
- `/export.csv` (FR-16) bu üç kalemi de diğer kalemler gibi `section = "fact"` satırları olarak
  içerir (kaynaklı ham değer: etiket, form, accession).

Var olan şirketlerde yeni kalemler, şirket yeniden çekilince (`POST /ingest`, `analyze=false`
yeterli) dolar. O zamana kadar göstergeler `None` + neden ("yeni kalemler için veriler yeniden
çekilmeli") ve kontrol `not_evaluated` olur.

### `/score.reliability.context` (yeni nesne; eski kayıtta yok)

```jsonc
{"context": {
  "as_of_period": "2025-09-27",          // son yıllık (10-K) dönem sonu
  "indicators": [
    {"key": "equity_to_assets", "value": 0.214, "unit": "ratio", "reason": null,
     "inputs": {"stockholders_equity": 7.4e10, "total_assets": 3.6e11}},
    {"key": "shareholder_distributions_3y_to_equity", "value": 3.92, "unit": "times",
     "reason": null, "years": ["2023-09-30", "2024-09-28", "2025-09-27"],
     "inputs": {"share_repurchases": [7.7e10, 9.5e10, 9.0e10], "dividends_paid": [0, 0, 0],
                "stockholders_equity": 7.4e10,
                "not_reported": ["dividends_paid"]}},   // yalnızca varsa: geçmişte hiç raporlanmamış → 0 sayıldı (§7)
    {"key": "interest_coverage", "value": 33.1, "unit": "times", "reason": null,
     "inputs": {"operating_income": 1.2e11, "interest_expense": 3.6e9}}],
  "thresholds": {"equity_to_assets_q20": 0.276, "distributions_to_equity": 1.0,
                 "interest_coverage": 8.5},
  "cumulative_net_income_3y": 2.9e11,   // K2 kanıtı: son 3 mali yıl net kâr toplamı (eksik yıl → null)
  "sources": [{"form": "10-K", "accession_no": "…", "filed": "2025-10-31", "url": "…",
               "items": [{"metric": "stockholders_equity", "period_end": "2025-09-27",
                          "xbrl_tag": "us-gaap:StockholdersEquity", "derived_from": null}]}]}}
```

(Değerler örnektir.) Kurallar:
- Her gösterge hesaplanamazsa `value: null`, `reason` Türkçe metin (NFR-07). "Sonsuz" yazılmaz.
- `inputs` kanıt değerleridir (USD, ham sayı). Eksik yıl kalemi `null`'dır, 0 değildir.
- Finansal sektörde (SIC 6000–6999) göstergeler yine hesaplanır ama kontrol `not_evaluated`
  ("finansal sektörde değerlendirilmez") olur.

### `checks` ve `caveats`

- `CHECK_CODES` sonuna 11. kod eklenir: `capital_return_low_equity`. Sıra değişmez; eski 10 kod
  aynı yerde.
- Tetiklenince `caveats`'e şiddeti `"info"` olan kayıt eklenir. `message` ön kayıt §4'teki metin;
  `evidence` üç gösterge değeri ve eşikler. `level` hesabına **katılmaz** (bilgi uyarısı skorun
  güvenilirlik seviyesini düşürmez).
- `not_evaluated` nedenleri: finansal sektör, gösterge girdisi eksik, özkaynak ≤ 0 (bu durum
  `negative_equity_profitable` kapsamındadır).
- `checks` içindeki 11. kayıt, `not_evaluated` iken ek alan `reason` (Türkçe, kapalı küme) taşır.
  Kapalı küme (`capital_context.REASONS`): "veri yok", "yeni kalemler için veriler yeniden
  çekilmeli", "faiz gideri yok veya raporlanmadı", "finansal sektörde değerlendirilmez",
  "özkaynak negatif veya sıfır; oran anlamlı değil", "toplam varlık sıfır veya negatif; oran
  anlamlı değil", "sektör kodu (SIC) yok" (SIC bilinmiyor; EN "no industry code (SIC)").
  Diğer 10 kayıt `{code, status}` olarak kalır. Arayüz nedeni bu alandan okur, tahmin etmez.
- `context.sources[]` öğesi: `{form, accession_no, filed, url, items: [{metric, period_end,
  xbrl_tag, derived_from}]}` (kalem ve dönem izlenebilirliği, NFR-06). `context` ayrıca
  `cumulative_net_income_3y` taşır (K2 koşulu için kanıt).
- Kalemi şirketin XBRL geçmişinde hiç raporlanmamış temettü/geri alım, pencere boyunca 0 sayılır ve
  `inputs` içinde `"not_reported": ["dividends_paid"]` gibi işaretlenir (ön kayıt §7 düzeltmesi).
  Arayüz bunu "raporlanmamış (0 sayıldı)" diye gösterir.

### Arayüz (TR / EN)

- Güvenilirlik kartındaki kontrol listesi 11 kontrolü gösterir. Sayı metinde sabit yazılıysa
  listeden türetilir.
- Yeni kontrolün etiketi: "Düşük özkaynak hissedar dağıtımından mı?" / "Is low equity due to
  shareholder payouts?". Tetiklenmişse açıklama ön kayıttaki mesaj (EN karşılığıyla).
- Kartta katlanır küçük bir bölüm: "Sermaye yapısı bağlamı" / "Capital structure context". Üç
  göstergenin değeri (veya "hesaplanamadı: neden"), yanında eşik ve sade dille ne anlama geldiği:
  - Özkaynak / varlık: "Varlıkların ne kadarının özkaynakla finanse edildiği."
  - Son 3 yıl hissedar dağıtımı / özkaynak: "Son üç yılda hisse geri alımı ve temettüyle
    dağıtılan tutarın bugünkü özkaynağa oranı."
  - Faiz karşılama: "Faaliyet kârının faiz giderini kaç kez karşıladığı."
  - Altta tek cümle: "Bu göstergeler skoru değiştirmez; yalnızca kaldıraç sonucunu yorumlamaya
    yardım eder."
- Eşiklerin kaynağı (Damodaran, evren yüzdeliği) "Teknik ayrıntılar" altında düz metinle; dosya
  yolu gösterilmez.

### Kabul ölçütleri

1. Birim testleri: her koşulun sınır değerleri (Q20 tam sınırda, dağıtım 1,0, karşılama 8,5),
   `None` girdiler, eksik yıl, negatif işaretli nakit çıkışı, faiz gideri 0, finansal SIC 6800,
   özkaynak ≤ 0, 3 yıl kümülatif net kâr ≤ 0.
2. Skor ve güvenilirlik sonucu (toplam, aralık, bant kararlılığı, `level`) değişmez: mevcut
   veritabanındaki şirketlerde `python -m finsight.reliability` öncesi/sonrası aynı toplamlar
   (test veya rapor).
3. `checks` 11 kod, sıra testli; eski kayıtlarda `context` yok, arayüz kırılmaz.
4. Uygulamadan sonra veritabanındaki şirketlerde tetiklenen / `not_evaluated` olanlar raporlanır
   (ön kayıt §6). Eşikler sonuca göre değiştirilmez.
5. Arayüz TR/EN, ekran görüntüsü (tetiklenmiş, temiz, değerlendirilemedi; açık ve koyu tema).

## v1.15 — Cevap içindeki yokluk iddialarının kapsamı (yalnızca ekleme)

Durum: **uygulandı (7 Aralık 2026; iki bağımsız inceleme turu)**. Gerekçe: `docs/geri-bildirim-arastirma-raporu.md` §6.3 madde 3.
v1.13 `found=false` cümlesini kapsamlı yaptı. Ama `found=true` bir LLM cevabı, cevabın bir kısmını
verip başka bir kısmı için kendi sözleriyle yokluk iddiası ekleyebiliyor: "Kaynaklarda Çin'deki
tesislere ilişkin bilgi bulunamadı." / "The filing does not mention a dividend policy." Bu
cümleler atıfsız olsa da `_ALLOWED_UNCITED` izin listesinden geçiyor ve "raporun tamamında yok"
gibi okunuyor. Oysa yalnızca Risk Faktörleri ve MD&A'dan soruya en yakın `top_k` pasaj arandı.

### Karar: işaretle ve açıkla, LLM metnini yeniden yazma

- LLM cümlesi yeniden yazılmaz. Konu bilgisini ("Çin'deki tesisler") ve cümle–atıf ilişkisini
  bozma riski var. Sistem istemi de **değişmez** (M-03 ölçümü geçerli kalır; kural 4 SHA testi).
- Son işlemde, kullanıcıya gösterilecek `answer` içinde yokluk iddiası taşıyan cümle varsa
  yanıtta `absence_claim: true` döner. Arayüz cevap metninin hemen altında (kaynaklardan önce)
  yerelleştirilmiş bir kapsam notu gösterir.

### `/ask`: `absence_claim` (bool, her modda, her zaman var)

- `true` yalnızca `found=true` VE `mode="llm"` VE gösterilen `answer`'ın (filtre sonrası) en az bir
  cümlesi yokluk iddiası kalıbına uyuyorsa. `extractive` ve `not_found` modlarında her zaman
  `false` (`not_found` cümlesi zaten kapsamlı).
- Yokluk iddiası kalıbı (`rag._ABSENCE_CLAIM`, TR + EN, büyük/küçük harf duyarsız). Örnek
  biçimler:
  - TR: "bulunamadı / bulunmamaktadır / bulunmuyor", "yer almıyor / yer almamaktadır",
    "bahsedilmiyor / bahsedilmemiş / bahsedilmemektedir", "değinilmiyor / değinilmemiş",
    "belirtilmiyor / belirtilmemiş", "açıklanmıyor / açıklanmamış", "bilgi yok / bilgi
    verilmemiş".
  - EN: "not found", "not / n't (been) mentioned / disclosed / discussed / addressed / specified /
    provided" (kısaltmalar dahil: isn't, aren't, wasn't, weren't, haven't been), "does not / do not /
    did not (mention|contain|include|disclose|discuss|address|provide|specify|say)", "no
    (information|mention|disclosure|details?|reference|indication)" (edat şartı yok), "none of the …
    mention", "nothing in the … addresses", "is silent (on)", "could not find".
  - TR ek biçimler: "bahsi geçmiyor / geçmemektedir", "bilgiye ulaşılamadı", "tespit edilemedi",
    "mevcut değil(dir)", "-mış değildir", "bulunmaz", "yer almaz".
  - "not merely / simply / just / only … but" kalıpları eşleşmez.
  - Olumsuzluk taşımayan cümleler eşleşmez: "Şirket risklerini açıkladı.", "The company
    disclosed …". "not only … but also" gibi kalıplar eşleşmez.
- Değerlendirme filtre SONRASI `answer` üzerindedir. Atıfsız bir yokluk cümlesi yalnızca
  `_ALLOWED_UNCITED` izin listesindeyse ("bulunamad", "not found", "does not contain|include|
  mention") gösterilir. Atıfsız "yer almıyor / bahsedilmiyor / not disclosed" cümleleri v1.13'teki
  gibi filtrede atılır; bunlar yalnızca atıflı hâlleriyle `absence_claim=true` üretir.
- Raporun kendisindeki olgusal olumsuzluklar ("The company did not disclose …", "… bulunmamaktadır [1]")
  de işaretlenir; not bu durumda da doğrudur (yokluk yine yalnızca aranan pasajlar için söylenmiştir).
- **Değişmez kural:** `_ALLOWED_UNCITED` izin listesinin yokluk dallarına uyan (atıfsız
  gösterilebilen) her cümle `has_absence_claim` ile `true` döner (test). Atıflı yokluk cümleleri
  için kalıp en iyi çabadır; listede olmayan biçimler kaçabilir.
- Olgusal SEC ifadeleri ("not found to be material", "not covered by insurance", "not provided
  for") mümkün olduğunca eşleşmez.
- Ölçüt yanlış pozitife eğilimlidir. Fazladan not göstermek zararsızdır; kaçırmak ise "raporda
  yok" yanılgısını bırakır.

### Arayüz (`AskTab`, TR / EN)

`absence_claim === true` iken cevap metninin hemen altında (kaynak listesinden önce; cevaptan
uzak kalmasın) sakin not (`role="note"`)
(bilgi simgesi, ikincil metin rengi):

- TR: "Cevaptaki "bulunamadı / yer almıyor" ifadeleri yalnızca aranan bölümlerde soruya en yakın
  bulunan pasajlar için geçerlidir. Bilginin raporun başka bir bölümünde olmadığı anlamına gelmez."
- EN: "Statements in this answer that something was "not found" or "not mentioned" apply only to
  the passages closest to the question in the searched sections. They do not mean the information
  is absent from other parts of the filing."
- Alan yoksa (eski sunucu) not gösterilmez.

### Kabul ölçütleri

1. Kalıp TR ve EN örneklerinde (her biçimden en az biri) `true`; olumsuzluk taşımayan benzer
   cümlelerde `false` (birim test).
2. Sahte LLM: atıflı içerik + atıfsız "… bilgi bulunamadı." cümlesi → `found=true`, `mode="llm"`,
   `absence_claim=true`, cümle `answer`'da aynen duruyor. Yokluk cümlesi yok → `false`.
3. `extractive` ve `not_found` yanıtlarında (tavsiye niyetli `not_found` dahil) `false`; tavsiye
   reddi + LLM cevabında yalnızca LLM kısmı değerlendirilir (ret cümlesi sayılmaz); filtre yokluk cümlesini attıysa
   (gösterilmiyorsa) `false`.
4. Sistem istemi değişmedi (mevcut SHA testi geçer). Mevcut RAG testlerinin hepsi geçer.
5. Arayüz notu TR / EN, eski sunucuda yok; ekran görüntüsü.

## v1.14 — Yabancı özel ihraççı: açık "kapsam dışı" sonucu (yalnızca ekleme + bir davranış değişikliği)

Durum: **uygulandı (7 Aralık 2026; bağımsız inceleme, bulgular kapatıldı)**. Gerekçe: TSM (TSMC) analiz edilmek istendiğinde iş `done`
oluyor, iki genel uyarı ("Analiz edilecek 10-K / 10-Q başvurusu bulunamadı.") veriyor ve boş
bir şirket kaydı bırakıyordu. Kullanıcı bunun bir hata mı, şirketin rapor yayımlamaması mı
olduğunu anlayamıyor. Gerçek neden: TSMC SEC'e **yabancı özel ihraççı** (foreign private
issuer) olarak rapor verir. Yıllık raporu 20-F, ara dönem ve olay bildirimleri 6-K'dır. XBRL
verisi `ifrs-full` taksonomisindedir. FinSight yalnızca 10-K / 10-Q / 8-K ve `us-gaap` işler.

### Tespit kuralı (FR-01, FR-02)

`collect` başvuru listesini (`recent` + pencereye giren eski dosyalar, aynı `since` penceresi)
taradıktan sonra:

- Pencerede hiç `10-K`, `10-Q` (veya `/A` değişikliği) **yoksa** ve
- pencerede en az bir `20-F`, `40-F` veya `6-K` (veya `/A` değişikliği) **varsa**

şirket **yabancı özel ihraççı** sayılır ve `UnsupportedFilerError` (ValueError alt sınıfı)
yükseltilir. Bu, `companyfacts` isteğinden **önce** olur (gereksiz SEC isteği yok) ve
veritabanına **hiçbir şey yazılmaz** (boş şirket kaydı oluşmaz). Pencerede en az bir 10-K veya
10-Q varsa (ör. 20-F'den 10-K'ya geçmiş şirket) davranış değişmez.

**v1.14 öncesinden kalan boş kayıtlar:** eski sürüm yabancı ihraççı için başvurusu ve finansal
verisi olmayan boş bir şirket satırı bırakmış olabilir. `foreign_filer` tespit edilince aynı
CIK'li şirket satırı **yalnızca hiç başvurusu, finansal kalemi ve skoru yoksa** silinir (veri
taşıyan kayda dokunulmaz). Böylece şirket aramada "işlenmiş" görünmez ve sayfası
`NotIngested` görünümüne döner.

Arayüz, verisi olan bir şirket sayfasındaki (yeniden analiz / boş durum) panellerde de
`foreign_filer` sonucunu bilgi bloğuyla gösterir; veri varsa bloğa "Daha önce kaydedilmiş
veriler sayfada gösterilmeye devam ediyor." cümlesi eklenir ve `onCancel` olmayan panelde
bir Kapat düğmesi bulunur.

Pencerede ne ABD ne yabancı form yoksa (ör. yalnızca S-1 vermiş şirket) davranış v1.2'deki
gibidir (`done` + uyarı). Bu sürümün kapsamı dışındadır.

### `/jobs/{id}`: `error_code`, `error_info`

```jsonc
{"id": 12, "ticker": "TSM", "status": "error", "stage": "sec_fetch", "progress": 0.02,
 "error": "TAIWAN SEMICONDUCTOR MANUFACTURING CO LTD, SEC'e yabancı özel ihraççı olarak rapor veriyor (yıllık rapor 20-F, ara dönem ve olay bildirimleri 6-K). FinSight yalnızca 10-K, 10-Q ve 8-K veren şirketleri analiz edebiliyor.",
 "error_code": "foreign_filer",
 "error_info": {"cik": "0001046179", "name": "TAIWAN SEMICONDUCTOR MANUFACTURING CO LTD",
                "annual_form": "20-F", "forms": ["20-F", "6-K"]},
 "warnings": [], ...}
```

- `error_code` (string | null): makine tarafından okunan hata türü. Şu an tek değer
  `"foreign_filer"`. Diğer bütün hatalarda ve hata olmayan işlerde `null`.
- `error_info` (object | null): yalnızca `error_code` doluyken dolu.
  - `cik`: 10 haneli CIK. `name`: SEC'teki şirket adı (submissions `name`); SEC adı vermezse
    `null` (arayüz o zaman ticker'ı, o da yoksa "Bu şirket" / "This company" kullanır).
  - `annual_form`: pencerede bulunan yıllık yabancı form, `"20-F"` veya `"40-F"`. İkisi de
    yoksa (yalnızca 6-K) `null`.
  - `forms`: pencerede bulunan yabancı formların taban adları (`/A` atılmış), tekrarsız,
    sabit sırada: `20-F`, `40-F`, `6-K`.
- `error` Türkçe yedek metindir (eski arayüz için). Yeni arayüz `error_code` doluysa kendi
  çevrilmiş metnini `error_info`'dan kurar. `error`'u göstermez.
- `stage` `sec_fetch` kalır (hata o aşamada oluştu). `status = "error"`.
- Veritabanı: `ingestion_job.error_code` (String(32)) ve `ingestion_job.error_info` (Text, JSON),
  ikisi de nullable. Mevcut veritabanına başlangıçta otomatik eklenir. Eski işlerde ikisi `null`.
- CLI (`python -m finsight.ingest TSM`): Türkçe açıklama yazılır, şirket atlanır, çıkış kodu
  diğer hatalardaki gibi sıfırdan farklıdır. Diğer ticker'lar işlenmeye devam eder.

### Arayüz (TR / EN)

**IngestPanel**, `job.error_code === "foreign_filer"` iken (kırmızı hata kartı değil, sakin
bilgi bloğu; bu bir sistem arızası değildir):

- Aşama listesi ve ilerleme çubuğu gösterilmez. **Yeniden dene düğmesi gösterilmez** (tekrar
  denemek sonucu değiştirmez).
- Başlık: "Bu şirket FinSight'ın kapsamı dışında" / "This company is outside FinSight's scope".
- Gövde (adım adım, sade dil; `{name}`, `{annual}` `error_info`'dan; `annual_form` null ise
  yıllık cümlesi yazılmaz):
  1. "{name}, SEC'e yabancı şirket (yabancı özel ihraççı) olarak rapor veriyor. Yıllık
     raporunu 10-K yerine {annual}, ara dönem ve önemli olay bildirimlerini 6-K olarak yayımlıyor."
  2. "FinSight şu an yalnızca ABD şirketlerinin kullandığı 10-K, 10-Q ve 8-K raporlarını ve
     ABD muhasebe standartlarıyla (US GAAP) verilen finansal verileri okuyabiliyor."
  3. "Yani şirketin raporları yayımlanıyor; analiz edilememesinin nedeni veride bir hata
     değil, FinSight'ın kapsamı."
- Dış bağlantı: "Şirketin SEC başvurularını EDGAR'da görüntüle" →
  `https://www.sec.gov/cgi-bin/browse-edgar?action=getcompany&CIK={cik}&type=20-F` (yeni sekme,
  `rel="noopener noreferrer"`). `annual_form` `40-F` ise `type=40-F`, null ise `type=6-K`.
- EN metinleri anlam olarak birebir (EN'de "Form 20-F" / "Form 6-K" yazılır).
- Birinci cümle `forms`'a göre kurulur: 6-K yoksa yalnızca yıllık rapor cümlesi ("Yıllık
  raporunu 10-K yerine {annual} olarak yayımlıyor."), `annual_form` null ise yalnızca 6-K
  cümlesi. Sunucunun TR `error` metni de aynı kurala uyar (parantezde yalnızca bulunan formlar).
- Pencerede hem 20-F hem 40-F varsa `annual_form` en son verilen yıllık formdur.
- Şirket sayfasındaki "henüz işlenmedi" görünümünde (`NotIngested`), sonuç `foreign_filer` ise
  sayfa başlığı "Bu şirket analiz edilemiyor" / "This company cannot be analyzed" olur ve
  "veriler çekilip analiz edilebilir" cümlesi gizlenir (bilgi bloğuyla çelişmesin).

**Ana sayfa** arama ipucunun altına kapsam notu (TR / EN):
"FinSight, SEC'e 10-K ve 10-Q veren şirketleri analiz eder. Yıllık raporunu 20-F veya 40-F ile
veren yabancı şirketler (ör. TSMC, ASML, Toyota) şu an kapsam dışıdır."

### Kabul ölçütleri

1. Sahte submissions ile: yalnızca 20-F + 6-K → `UnsupportedFilerError`; `companyfacts`
   çağrılmaz; veritabanında şirket satırı yok; iş `error`, `error_code="foreign_filer"`,
   `error_info` doğru (`annual_form`, `forms` sırası). Yalnızca 6-K → `annual_form` null.
   40-F → `annual_form="40-F"`.
2. 10-K + 20-F karışık pencere → eski davranış (hata yok).
3. Ne ABD ne yabancı form → eski davranış (`done` + uyarı).
4. Diğer hatalarda `error_code`/`error_info` `null`; eski işte `null` (test).
5. CLI: TSM benzeri sahte durumda açıklama yazılır, çıkış kodu ≠ 0, sonraki ticker işlenir.
6. Arayüz: bilgi bloğu TR / EN, yeniden dene yok, aşama listesi yok, EDGAR bağlantısı doğru;
   ana sayfa kapsam notu. Ekran görüntüsü.
7. Gerçek SEC ile yerelde: TSM işi `foreign_filer` ile biter (kullanıcının bilgisayarında
   doğrulanır).

## v1.13 — Kapsamlı "bulunamadı", aranan kapsam ve iş aşaması (P0, yalnızca ekleme + bir metin değişikliği)

Durum: **uygulandı (4 Aralık 2026; iki bağımsız inceleme turu)**. Gerekçe:
`docs/geri-bildirim-arastirma-raporu.md` §6.1, §6.3. Ekran görüntüleri: `docs/ekran-goruntuleri/v1-13/`.
Yeni alanlar eklemedir. Tek kırıcı olmayan değişiklik `found=false` cevap cümlesinin metnidir.

### `/ask`: kapsamlı "bulunamadı" cümlesi (FR-10, NFR-07)

Eski cümle "Bu bilgi işlenen raporlarda bulunamadı." raporun tamamında arama yapılmış gibi
okunuyordu. Oysa yalnızca risk faktörleri ve MD&A parçaları gömülür ve soruya en yakın `top_k`
parça getirilir. Yeni cümleler (sabit; arayüz tam eşleşmeyle çevirir):

| Durum | `answer` |
| --- | --- |
| `found=false` | "Bu bilgi, aranan bölümlerde soruya en yakın bulunan pasajlarda yer almıyor. Raporun diğer bölümlerinde olmadığı anlamına gelmez." |
| `found=false` + `advice_refused` | "FinSight AI yatırım tavsiyesi vermez. Bu soruyla ilgili bilgi, aranan bölümlerde soruya en yakın bulunan pasajlarda yer almıyor." |
| aranabilecek uyumlu parça yok (`searched.chunks == 0`: analiz yok veya başka gömme modeli) | "Bu şirket için aranabilecek analiz edilmiş rapor metni yok." |
| aynısı + `advice_refused` | "FinSight AI yatırım tavsiyesi vermez. Bu şirket için aranabilecek analiz edilmiş rapor metni yok." |

Hiç parça aranmadıysa "aranan bölümlerde … yer almıyor" denmez; bu yanlış bir kapsam iddiası olur
(inceleme bulgusu Ö1). Uyumsuz gömmede `warning` (yeniden analiz önerisi) aynen kalır.

- LLM sistem isteminin 4. kuralındaki iç cümle ("Bu bilgi işlenen raporlarda bulunamadı.") ve
  onu tanıyan kurallar (v1.10, v1.11) **değişmez**. Bu cümle yalnızca modelin "bulunamadı"
  sinyalidir; kullanıcıya her durumda yeni cümle gösterilir.
- M-03 sonuçları eski cümleyle kaydedildi. Sınıflandırma `mode`'a dayandığı için etkilenmez.
- Bu sürümde yapılmayan: LLM'in kaynaklı bir cevabın içinde kendi sözleriyle yazdığı genel
  yokluk iddialarının ("raporda bahsedilmiyor") son işlemde değiştirilmesi (rapor §6.3 madde 3).

### `/ask`: `searched` (her modda, her zaman var)

```jsonc
"searched": {
  "sections": [                               // aranan bölümler, sabit sıra: 1A, 7, 2
    {"code": "1A", "title": "Risk Faktörleri"},
    {"code": "7",  "title": "Yönetimin Değerlendirmesi (MD&A)"}],
  "documents": [                              // parçaları aranan başvurular, yeniden eskiye
    {"form": "10-Q", "filing_date": "2026-10-28", "report_date": "2026-09-30",
     "accession_no": "0000950170-26-000123"},
    {"form": "10-K", "filing_date": "2026-07-30", "report_date": "2026-06-30",
     "accession_no": "0000950170-26-000077"}],
  "chunks": 812,                              // aranan (gömme modeliyle uyumlu) parça sayısı
  "top_k": 5                                  // istenen en yakın parça sayısı (üst sınır)
}
```

- Kapsam, gömme modeliyle uyumlu parçalardır (`answer_question`'daki uyumluluk süzgecinden
  sonra, tekilleştirmeden önce). Uyumlu parça yoksa `sections` ve `documents` boş, `chunks` 0.
- `section` / `title` parçanın kaydındaki değerdir. Başlık yoksa `SECTION_TITLES` kullanılır.
  Kodu bilinmeyen bölüm sona eklenir.
- `report_date` bilinmiyorsa `null`. `title` de `null` olabilir (bilinmeyen kod, başlıksız
  parça); arayüz o zaman kodu gösterir.
- Arayüz "N parça arasında soruya en yakın K parça" derken K = min(`top_k`, `chunks`).
- Arayüz cevap kutusunun altında gösterir: "Aranan bölümler: Risk Faktörleri, MD&A ·
  Aranan belgeler: 10-Q 28 Eki 2026, 10-K 30 Tem 2026" (tarih arayüzün genel biçimiyle). `found=false` iken bu satır cevabın hemen
  altında ve belirgindir.
- Soru günlüğü (`log_qa`) değişmez.

### `/jobs/{id}`: `stage`

```jsonc
{"id": 7, "status": "running", "stage": "text_analysis",
 "step": "Bölümler ve duygu analizi (10-K 2025)", "progress": 0.52, ...}
```

| `stage` | Ne zaman |
| --- | --- |
| `queued` | İş kuyrukta |
| `sec_fetch` | SEC verisi çekiliyor |
| `financials` | Finansal veriler kaydediliyor |
| `documents` | Modeller yükleniyor / belge indiriliyor |
| `text_analysis` | Bölümler, duygu analizi, gömme; ya da başvuru önceden analiz edilmiş, atlandı (metin analizi zaten var) |
| `risk` | Risk karşılaştırması |
| `score` | Skor hesaplanıyor |
| `done` | Tamamlandı |

- `step` (Türkçe serbest metin) ve `progress` aynen kalır. `stage` sabit anahtardır; arayüz
  çevirir.
- `status = "error"` iken `stage` hatanın oluştuğu aşamada kalır (`progress` gibi).
- `analyze=false` işte `documents`, `text_analysis`, `risk` atlanır.
- Bu alandan önce oluşturulmuş işlerde `stage` `null` olabilir. Arayüz o zaman yalnızca `step`'i
  gösterir.
- Veritabanı: `ingestion_job.stage` ve `ingestion_job.stages_reached` (ikisi de nullable).
  Mevcut veritabanına başlangıçta otomatik eklenir.
- `analyze` (bool): işin gerçek `analyze` değeri. Çalışan iş döndürüldüğünde istekteki değerden
  farklı olabilir.
- `skipped_stages` (string listesi): yalnızca `status = "done"` iken dolu. İş boyunca hiç
  girilmemiş aşamalardır (`sec_fetch` … `score`; `queued` ve `done` hariç). Örnekler:
  - `analyze=false`: `["documents", "text_analysis", "risk"]`; analiz edilmemiş şirkette `"score"`
    de eklenir.
  - Hiç başvuru analiz edilemedi (K2): `["risk", "score"]` (ve girilmediyse `text_analysis`).

  Diğer durumlarda `[]`. Sunucu girilen aşamaları `stages_reached` sütununda tutar (iç alan,
  yanıtta yok). Eski işte `skipped_stages` `[]`, `analyze` kayıttaki değer.

Arayüz (`IngestPanel`): yedi aşamalı dikey liste (SEC verisi → Finansallar → Belgeler → Metin
analizi → Risk karşılaştırması → Skor → Tamamlandı). Tamamlanan ✓, süren aşamanın yanında `step`
metni. Mevcut aşamadan öncekiler, yoklamada görülmemiş olsalar da tamamlanmış sayılır.
- "Atlandı" yalnızca sunucunun `skipped_stages` listesindeki aşamalar için gösterilir. Arayüz
  tahmin etmez; panelin kendi `analyze` değerine bakmaz.
  - İstisna: iş sürerken sunucunun `analyze` değeri `false` ise `documents`, `text_analysis` ve
    `risk` baştan "atlandı" gösterilir.
  - İş bitince her durumda `skipped_stages` kesin kaynaktır.
- Hata durumunda hata o aşamanın satırında gösterilir.
- `stage` `queued` iken hata gelirse (iş kuyrukta kapatıldı) liste gösterilmez; hata metni
  gösterilir.

### Kabul ölçütleri

1. `found=false` yanıtlarının hepsi (eşik altı, uyumsuz gömme, LLM "bulunamadı", tavsiye
   niyetli) yeni cümleyi döndürür. Eski cümle hiçbir `answer`'da görünmez (test).
2. LLM'in iç cümleyi yazdığı durumlar v1.11'deki gibi `not_found` olur (mevcut testler geçer).
3. `searched` her modda var. Bölüm sırası, belge sırası, `chunks`, `top_k` ve boş kapsam testli.
4. `stage` her `update` çağrısında doğru değeri alır. Hata durumunda son aşama korunur. Eski
   işte `null` (test).
5. Yeni sunucu metinlerinin EN karşılığı `SERVER_TEXT_EN`'de (i18n testi).
6. Ekran görüntüsü: bulunamadı cevabı + aranan kapsam (TR/EN), ilerleme listesi (sürüyor /
   hata / tamam).

## v1.12 — Model C: finansal sağlık skoru + ayrı metinsel risk görünümü (onaylandı 4 Aralık 2026)

Durum: **uygulandı (backend)**. Gerekçe:
`docs/geri-bildirim-arastirma-raporu.md` §1–§3.

Özet:
- Toplam skor yalnızca finansal bileşenlerden hesaplanır. Bu tanım, tarihsel olarak test edilen
  skordur (`docs/olcumler/README.md` §8; metin bileşenleri hariç).
- Metin tonu ve risk değişimi skordan çıkar. Ayrı, puansız bir `text_view` alanında betimleyici
  olarak döner.
- Kullanıcı arayüzündeki "güvenilirlik" dili, ölçülen şeyi (yöntem seçimine duyarlılık)
  söyleyecek biçimde değişir. Alan adları değişmez.

Bu sürümde **değişmeyenler:**
- finansal bileşenlerin göstergeleri, eşikleri ve ağırlıkları (25 / 20 / 15 / 15 / 10)
- `lin` eşlemesi
- bant sınırları (45 / 60 / 75)
- kural tabanlı puanlar
- TTM dayanağı (v2.2 kuralları)
- `MIN_AVAILABLE_WEIGHT = 50` (mutlak; doğrulanan hesapla aynı)

### Gerekçe ve FR eşlemesi

- **FR-11** ("bileşenleri ve ağırlıkları görünür 100 puanlık finansal sağlık ve risk skoru"):
  - Finansal sağlık bölümü 100 puanlık skor olarak kalır.
  - Risk bölümü puansız metinsel risk görünümüne taşınır.
  - Kabul ölçütü ("her alt bileşen ayrı puan ve gerekçeyle") skor bileşenleri için aynen geçerlidir.
- Aşama 1 tasarım tablosundaki 7 bileşenli ağırlık dağılımından **bilinçli sapmadır**:
  - Risk değişimi göstergesi yerel 10 şirketin 8'inde tabana (0 puan) yığılıyor.
  - Metin bileşenleri finansal sonuçlara karşı doğrulanmadı.
  - Ayrıntı: araştırma raporu §1.2 ve §2.1.
- FR-08 (duygu analizi) ve FR-09 (risk karşılaştırması) değişmez. Sonuçları `text_view`'de ve
  kendi sekmelerinde gösterilmeye devam eder.

### Sürümler

- `method_version`: `"v3-2026-12-ttm"`.
- `weights_version`: `"v2-2026-12"`. Bileşen kümesi değişti, ağırlık değerleri değişmedi.
- `reliability.method`: `"mc-v2"` (örnekleme kuralı aynı, yalnızca 5 bileşen üzerinde).
  - Ad aynı kalsa da örneklenen bileşen kümesi 5'tir. Bu yüzden v3 aralıkları ve bant
    kararlılığı v2.x kayıtlarıyla karşılaştırılmaz; ayrım `reliability.computed_with`
    (skorun `method_version` / `weights_version` değeri) üzerinden yapılır.

### /score ve /overview.score

- `components` yalnızca 5 bileşen içerir: `profitability`, `leverage`, `liquidity`,
  `cash_quality`, `growth`.
- `text_tone` ve `risk_change` bileşenleri ile `mdna_net_tone`, `risk_net_tone`, `risk_added`
  göstergeleri v3 skorlarında **yoktur**.
- `total_weight`: `85`. `used_weight`: hesaplanabilen bileşenlerin ham ağırlık toplamı.
  `coverage = used_weight / 85`.
  - Arayüz ağırlığı pay olarak gösterir: 25 / 85 = %29,4.
  - Ağırlıklar 100'e yeniden ölçeklenip yuvarlanmaz. Yuvarlama, doğrulanan hesaptan küçük
    sapmalar üretirdi.
- `explanation`: toplamın 5 finansal bileşenden geldiğini ve metin göstergelerinin skora
  girmediğini söyler.

Yeni alanlar:

```jsonc
{"computed_at": "2026-12-02T13:05:00Z",   // skorun hesaplandığı an (kayıt zamanı, UTC)

 "validation": {                          // tarihsel testin bu skora uygulanabilirliği
   "applies": true,                       // false: eski kayıt, toplam yok veya finans sektörü (aşağıda)
   "reason": null,                        // applies=false ise Türkçe neden
   "tested_definition": "Finansal bileşenler; tablodaki sonuçlar yıllık dayanakla (yöntem v2.1-2026-12-ttm); TTM dayanağı ayrı bir çeyreklik testte doğrulandı (yöntem v3-2026-12-ttm)",
   "basis_tested": "annual+ttm",          // "annual" | "annual+ttm"; E3 (4 Ara 2026, README §12) TTM'i doğruladı
   "basis_note": null,                    // skor basis'i test edilmediyse dolu ("Test yıllık 10-K verileriyle yapıldı; bu skor TTM dayanaklı ve TTM ayrıca test edilmedi."); E3 sonrası her iki dayanakta null
   "sample": {"companies": 149, "firm_years": 887, "period": "FY2016–FY2023",
              "note": "150 şirket rastgele seçildi, 149'unun gözlemi var; finans sektörü hariç; mikro ölçekli şirket ağırlıklı."},
   "outcomes": [
     {"key": "loss_next_year", "label": "Sonraki yıl zarar",
      "auc": 0.824, "auc_ci": [0.781, 0.863], "events_firm_years": 377, "events_companies": 97,
      "vs_roa": {"delta_auc": -0.059, "ci": [-0.094, -0.028],
                 "verdict": "worse"}},         // "better" | "worse" | "not_distinguishable"
     {"key": "profit_to_loss", "label": "Kârdan zarara geçiş",
      "auc": 0.645, "auc_ci": [0.550, 0.728], "events_firm_years": 69, "events_companies": 54,
      "vs_roa": {"delta_auc": 0.046, "ci": [-0.051, 0.138], "verdict": "not_distinguishable"}},
     {"key": "bankruptcy_24m", "label": "24 ay içinde iflas",
      "auc": 0.775, "auc_ci": [0.685, 0.850], "events_firm_years": 27, "events_companies": 16,
      "vs_roa": {"delta_auc": 0.070, "ci": [-0.008, 0.164], "verdict": "not_distinguishable"}}],
   "summary": "Skor sonraki yıl zararı ve iflası rastgeleden belirgin biçimde iyi ayırt ediyor. Sonraki yıl zararında tek başına ROA'dan zayıf; kârdan zarara geçiş ve iflasta ROA'dan ayırt edilemiyor (iflas sonucu 16 şirketteki 27 olaya dayanıyor).",
   "doc": "docs/olcumler/README.md §8, §12"},

 "text_view": {                           // puansız; skora girmez
   "status": "ok",                        // "ok" | "unavailable"
   "reason": null,                        // unavailable ise Türkçe neden
   "in_score": false,                     // her zaman false (v3)
   "validated": false,                    // metin göstergeleri finansal sonuçlara karşı test edilmedi
   "note": "Metin göstergeleri skora dahil değildir. Rapor dilini betimler; riskin arttığını veya azaldığını tek başına göstermez.",
   "tone": {                              // yoksa null
     "model": "ProsusAI/finbert",
     "mdna_net_tone": 0.08, "mdna_filing": {"form": "10-Q", "accession_no": "…", "filing_date": "2026-10-28"},
     "risk_net_tone": -0.52, "risk_filing": {"form": "10-K", "accession_no": "…", "filing_date": "2026-07-30"}},
   "risk_change": {                       // iki 10-K yoksa null
     "old_filing": {"form": "10-K", "accession_no": "…", "filing_date": "2025-07-30"},
     "new_filing": {"form": "10-K", "accession_no": "…", "filing_date": "2026-07-30"},
     "counts": {"added": 24, "removed": 6, "modified": 43, "unchanged": 64},
     "new_paragraphs": 131,               // added + modified + unchanged
     "old_paragraphs": 113,               // removed + modified + unchanged
     "shares": {"added": 0.183,           // added / new_paragraphs
                "modified": 0.328,        // modified / new_paragraphs
                "removed": 0.053},        // removed / old_paragraphs
     "section_similarity": 0.81,          // iki risk bölümünün bütün olarak benzerliği (0–1); hesaplanamadıysa null
     "similarity_method": "tfidf-cosine-v1"}}}
```

`validation`:
- Sunucuda sabit bir özetten üretilir. Değerler `docs/olcumler/dogrulama-c.json` ile aynıdır;
  bir test bunu denetler.
- İstek anında hesaplanmaz; deney sonuçları değişirse yalnızca bu özet güncellenir.
- `applies` yalnızca finansal tanımlı (v3) skorlarda `true` olur. `false` nedenleri, öncelik
  sırasıyla:
  1. eski (v2.x, metin bileşenli) kayıt: "Bu skor metin bileşenleri içeren eski yöntemle
     hesaplandı; tarihsel test yalnızca finansal bileşenleri kapsar."
  2. toplam hesaplanamadı (`total: null`) veya skor yok;
  3. finans sektörü (SIC 6000–6799, `scoring.applicability` → `"limited"`): "Tarihsel test
     finans, sigorta ve gayrimenkul şirketlerini (SIC 6000–6799) kapsamadı; sonuçlar bu
     şirkete uygulanmaz." SIC bilinmiyorsa bu neden uygulanmaz.
- `outcomes[].events_firm_years` sonuç düzeyindeki olay sayısıdır. Her AUC kendi kullanılabilir
  örnekleminde (o göstergenin hesaplanabildiği firma-yıllarında) hesaplanır; bu yüzden olay sayısı
  karşılaştırmaya göre biraz değişebilir (ör. `loss_next_year` için skor-ROA karşılaştırmasında
  376 olay).
- `verdict` kuralı: güven aralığı tamamen 0'ın üstündeyse `"better"`, tamamen altındaysa
  `"worse"`, 0'ı içeriyorsa `"not_distinguishable"`.
- Altman Z″ ve Piotroski karşılaştırmaları yanıta girmez; ayrıntı `doc`'tadır. Bu karşılaştırmalar
  keşifseldir ve çoklu karşılaştırma için düzeltilmedi.

`text_view.risk_change.section_similarity`:
- Eski ve yeni risk bölümleri, `risk_diff`'teki belirteçleme ile (1–2 gram TF-IDF, L2) tek
  vektöre çevrilir; değer iki vektörün kosinüs benzerliğidir.
- 1'e yakın değer metnin büyük ölçüde aynı kaldığını gösterir. Değer riskin yönünü göstermez.
- Kaynak: Cohen, Malloy ve Nguyen (2020) benzerlik ölçüsü yaklaşımı (künye doğrulanacak).
- Bölüm metinleri veritabanında (`filing_section.text`) saklandığı için SEC'e gitmeden hesaplanır.

`text_view` analizde skorla birlikte hesaplanır ve skor kaydında saklanır (v1.9'daki
`reliability` gibi, NFR-04).

### /score.reliability (v1.9 alanları; değişiklikler)

- Monte Carlo yalnızca 5 finansal bileşen üzerinde çalışır.
- `fallback_tone_model` uyarısı v3 skorlarında üretilmez, çünkü ton skora girmez. Yedek modelle
  ölçüldüğü `text_view.tone.model`'den görülür.
- Yeni alan `checks`: tanımlı uyarı kontrollerinin tamamı, sabit sırayla.

```jsonc
{"checks": [
  {"code": "financial_sector", "status": "clear"},          // "triggered" | "clear" | "not_evaluated"
  {"code": "low_coverage", "status": "clear"},
  {"code": "negative_equity_profitable", "status": "clear"},
  {"code": "nonoperating_gain", "status": "clear"},
  {"code": "nonoperating_loss", "status": "clear"},
  {"code": "high_accruals", "status": "clear"},
  {"code": "small_revenue_base", "status": "clear"},
  {"code": "large_asset_change", "status": "not_evaluated"},  // girdisi yok / dönemi tutmuyor
  {"code": "restated_data", "status": "clear"},
  {"code": "near_band_edge", "status": "clear"}]}
```

`checks` kuralları:
- `not_evaluated`: kuralın girdilerinden biri yok veya skorun dönemiyle eşleşmiyor (v1.9
  netleştirmesi: "o kural sessizce atlanır"). Artık sessiz değildir, listede görünür.
- `restated_data` yıllık dayanakta değerlendirilemez ve `not_evaluated` olur.
- `restated_data: "clear"` yalnızca "skorun TTM parçalarında yeniden düzenleme bulunmadı"
  demektir. Çekirdek kalemlerden hiçbirinin TTM parçası (`derived_from`) incelenemediyse (TTM
  kurulamamış veya yıllığa düşmüş kalemler) durum `not_evaluated` olur. Kısmi inceleme
  (bazı kalemlerin parçaları) `clear` sayılabilir.
- `low_coverage`: kapsam skorun kendi 85 ağırlığına göredir ve `COVERAGE_HIGH = 0.85` korunur.
  Bu yüzden 15 ağırlıklı tek bir bileşenin eksikliği bile 70 / 85 ≈ 0,82 kapsam verir;
  `low_coverage` önem derecesi `"high"`, `level` `"low"` olur.
- `caveats` aynen kalır (tetiklenenlerin ayrıntısı); `checks` yalnızca kapsamı gösterir.
- Eski kayıtlarda `checks` yoktur.

`level` kuralı ve alan adı değişmez. Değişen yalnızca arayüz metinleridir (aşağıda).

### GET /api/companies — ek alan

```jsonc
{"last_periodic_filing_date": "2026-10-31"}   // en son 10-K / 10-Q (değişiklik başvuruları hariç); yoksa null
```

`last_filing_date` aynen kalır (8-K dahil en son başvuru).

### /freshness — anlam netleştirmesi (şekil aynı)

"Güncel" (`stale: false`), "analiz edilen en son 10-K/10-Q'dan yeni bir 10-K/10-Q yok" demektir.
8-K'lar skoru etkilemez ve `stale` yapmaz (v1.4 kuralı). Arayüz bunu böyle yazar.

### Eski skor kayıtları

- v2.x yöntemiyle kaydedilmiş skorlar olduğu gibi döner (7 bileşen, `text_view: null`,
  `validation.applies: false`). Neden: "Bu skor metin bileşenleri içeren eski yöntemle
  hesaplandı; tarihsel test yalnızca finansal bileşenleri kapsar."
- `/compare.score_notes` mevcut sürüm farkı notunu verir.
- Yeniden hesaplama SEC'e gitmeden yapılır: `python -m finsight.reliability [TICKER …]`.
  Veritabanındaki veriden v3 skor, `text_view` ve güvenilirlik hesaplanır; yeni kayıt yazılır.
  Hugging Face paketi hazırlanmadan önce bu komut çalıştırılır.

### /export.csv

`section = score` satırları yalnızca 5 bileşeni içerir. `text_view` CSV'ye bu sürümde girmez.

### Arayüz (TR / EN metinleri; alan adları değişmez)

**Skor kartı.**
- Başlık: "Finansal sağlık skoru" / "Financial health score".
- Ağırlık sütunu = `w / total_weight` (ör. 25 / 85 = %29,4).
- Yeni "kaybedilen puan" sütunu = `w / used_weight × (100 − puan)`; böylece bileşen katkıları
  ile kayıpların toplamı 100 olur. En çok puan kaybettiren bileşen vurgulanır.
- Kapsam < 1 iken kartta görünür not: kayıp hesaplanabilen ağırlığa göredir; eksik bileşenin
  ağırlığı kalanlara dağıtıldı.
- Toplam üretilmediyse (`total: null`) kayıp sütunu ve "en çok kaybettiren" vurgusu gösterilmez.
- Toplam açıklamasının son cümlesi v3'te "Ağırlıklar ve eşikler (sürüm …) optimize edilmiş bir
  model değil, başlangıç önerisidir; bant gösterim içindir, derecelendirme veya yatırım tavsiyesi
  değildir." olur (eski kayıtlardaki "doğrulanmış bir model değil" cümlesi olduğu gibi kalır).

**Tarihler satırı** (skor kartının üstünde):
- Finansal dönem: `as_of_period` + `basis`, kaynak `as_of_filing.form` ve `filing_date`.
- Hesaplandı: `computed_at`.
- SEC'teki son periyodik rapor: freshness `sec_latest`. 8-K'lar için "skoru etkilemez" notu.

**"Bu skor nasıl test edildi?"** (`validation`):
- Tek satır özet ve açılır tablo: 3 sonuç, AUC ve ROA karşılaştırması.
- `validation.basis_note` doluysa `applies` değerinden bağımsız gösterilir.
- `validation.doc` (iç belge yolu) arayüzde gösterilmez; yalnızca izlenebilirlik için yanıtta
  durur. Sunum: sade açıklama + sonuç başına 50 (yazı-tura) – 100 (kusursuz) ölçeği; AUC ve
  aralıklar katlanır "Teknik ayrıntılar"da (4 Aralık 2026 kullanıcı geri bildirimi).

**Metinsel risk görünümü** (skor kartının yanında ayrı kart, puansız):
- Başlık: "Metinsel risk görünümü — skora dahil değil".
- `note` her zaman görünür.
- Ton değerleri ve risk değişimi payları gösterilir. Renkli iyi/kötü yorumu ve puan yoktur.
- **Sözlü dil betimlemesi (4 Aralık 2026, kullanıcı geri bildirimi; v1.12'den bilinçli sapma).**
  Ham sayılar uzman olmayan okur için anlaşılmıyordu. Bu yüzden arayüz, sayının yanında *dilin*
  nasıl yazıldığını betimleyen sabit bir etiket gösterir. Bu bir risk veya kalite yargısı değildir;
  nötr mürekkeple yazılır. Eşikler `frontend/src/lib/textBands.ts`'te tek yerdedir ve
  gösterilen (2 ondalığa yuvarlanmış) değere uygulanır.
  - Ton: |x| < 0,05 nötr; 0,05 ≤ |x| ≤ 0,20 hafif olumlu / olumsuz; > 0,20 belirgin olumlu / olumsuz.
  - Bölüm benzerliği: ≥ 0,80 büyük ölçüde benzer; 0,50–0,80 kısmen değişmiş; < 0,50 büyük ölçüde
    değişmiş.
  - Eşikler doğrulanmış değildir (metin göstergeleri finansal sonuçlara karşı test edilmedi). Bu
    durum kartta `note` ile söylenir.
- Uyarı (NFR-12): API'nin `disclaimer` alanı arayüzde metin olarak gösterilmez. Arayüz kendi iki
  dilli sabit uyarısını her ekranda bir kez (alt bilgi) ve baskıda sayfa içinde bir kez gösterir.

**Yöntem duyarlılığı kartı** (eski "Skor güvenilirliği"):

| Anahtar | TR | EN |
| --- | --- | --- |
| `rel.title` | Skorun yöntem seçimine duyarlılığı | Sensitivity to method choices |
| `rel.lead` | Ağırlıklar ve eşikler farklı seçilseydi skor ne kadar değişirdi? Skorun doğru olma olasılığını göstermez. | How much would the score change under other weights and thresholds? This is not the probability that the score is correct. |
| `rel.level` | Kararlılık ve kapsam | Stability and coverage |
| `rel.interval` | Duyarlılık aralığı | Sensitivity range |
| `rel.intervalNote` | {n} alternatif ağırlık / eşik seçiminin %{pct}'ı bu aralıkta; güven aralığı değildir | {pct}% of {n} alternative weight/threshold choices fall here; not a confidence interval |
| `rel.stabilityNote` | alternatif seçimlerde bant '{band}' olarak kaldı | of alternative choices kept the '{band}' band |
| `rel.caveats` | Tanımlı uyarı kontrolleri | Defined warning checks |
| `rel.noCaveats` | Tanımlı {n} kontrolün hiçbiri tetiklenmedi ({m} kontrol veri yetersizliğinden değerlendirilemedi). Bu, skorun yanıltıcı olamayacağı anlamına gelmez: sektör, değerleme ve iş modeli farkları kontrol edilmez. | None of the {n} defined checks was triggered ({m} could not be evaluated for lack of data). This does not mean the score cannot mislead: sector, valuation and business-model differences are not checked. |

- `rel.howNot` (güven aralığı değildir) kapalı bölümden çıkar ve kartın üstünde her zaman görünür.
- Kontrol listesi açılır biçimde gösterilir: her kod için tek satır tanım ve durum.
- `({m} …)` kısmı yalnızca m > 0 iken yazılır.
- Sunucudaki `reliability.explanation` metni de "güven aralığı değildir" cümlesiyle başlar.

### Kabul ölçütleri (uygulama için)

1. **Doğrulanan hesapla birebir eşitlik.** Aynı girdiyle, v3 toplamı ile v2.2 `compute_score`'un
   metin sinyalleri olmadan ürettiği toplam eşittir. Test, sentetik veriyle ve yerel
   veritabanındaki 10 şirketle (salt okunur) yapılır.
2. **Backtest çıktıları değişmez.** `backtest` / `bench_validity` kodu v3 bileşen listesiyle
   aynı skoru üretir (§8 JSON'ları yeniden üretilmez; örnek firma-yıllarında eşitlik testi).
3. `text_view`, metin analizi yoksa `status: "unavailable"` ve neden döner; iki 10-K yoksa
   `risk_change: null`. `section_similarity` sentetik metinlerde: aynı metin 1,0, ortak kelimesi
   olmayan metin 0.
4. `validation` değerleri `dogrulama-c.json` ile eşittir (test). `verdict` kuralı testlidir.
5. `checks` 10 kodu sabit sırayla içerir. Girdisi olmayan kural `not_evaluated` olur (test).
6. Eski (v2.x) kayıt: 7 bileşen aynen, `text_view: null`, `validation.applies: false` (test).
7. `ruff` temiz, tüm testler geçer. Yeni i18n metinleri `test_i18n_server_texts` kapsamında.
   Arayüz ekran görüntüsüyle kontrol edilir (TR ve EN).
8. İki bağımsız `code-reviewer` turu (finansal hesap, CLAUDE.md).

## v1.11 — Getirme ve "bulunamadı" (M-03 bulguları; davranış, yanıt şekli aynı)

- **Pencereli gömme (FR-10).** MiniLM girdinin yalnızca ilk 128 jetonunu okuduğundan parçanın
  büyük kısmı aramada görünmüyordu. Sentence-transformers gömücüsünde parça 90 kelimelik (20
  örtüşmeli) pencerelere bölünür; `similarity` en iyi pencerenin benzerliğidir. Şema değişmez:
  `chunk_embedding.vector` satırı bir veya daha çok `dim` uzunluklu vektör taşır. Önceki kayıtlar
  çalışmaya devam eder; iyileşme için şirket yeniden analiz edilir (`--force`). **Yeni biçimli
  veritabanı v1.10 koduyla okunamaz.** Hashing yedeği değişmedi.
- **`mode: "not_found"`.** Modelin kendi sözleriyle "kaynaklarda … ilişkin bilgi bulunmamaktadır"
  demesi de (tek yargı buysa) `not_found` sayılır. Yanıt sabit "Bu bilgi işlenen raporlarda
  bulunamadı." cümlesiyle başlıyorsa, ardından atıflı cümle gelse de sonuç `not_found`'dur
  (ek cümle ve kaynaklar dönmez; kesik yanıtta uygulanmaz).
- **LLM istemi.** Soru dönem belirtmiyorsa en yeni tarihli kaynak esas alınır; yalnızca eski
  raporda geçen bilgi tarihiyle verilir.

## v1.10 — Dış inceleme düzeltmeleri (davranış; yanıt şekli aynı)

- **Karışık dayanak (FR-06, FR-11, NFR-06).** TTM sütununda pay ve payda girdilerinin bir kısmı
  TTM (`E_Q`), bir kısmı yıllık (`E_A`) ise oran `value: null`, `status: "missing"`,
  `reason: "TTM ve yıllık dönem aynı oranda kullanılmaz; TTM'si olmayan kalem: <kalem>"` olur
  ve skora girmez. Tüm girdiler yıllıksa oran ve `note` döner. Net kâr ≤ 0 kuralındaki nakit
  akışı da net kârla aynı dönemden (±7 gün) olmalıdır. `basis_notes` / `ttm_reason` metni:
  "TTM hesaplanamadı (…); yalnızca yıllık değer var, TTM değerleriyle aynı oranda kullanılmaz".
  `method_version` `"v2.2-2026-12-ttm"`; ağırlık ve eşikler değişmedi. Kayıtlı skorlar
  olduğu gibi döner; yeniden hesaplama `python -m finsight.reliability`.
- **Güvenilirlik `mc-v2`.** Ağırlık örneklemesi simetriktir (w = 5 → `U(1, 9)`).
- **Çeyrek türetme.** İki parça da yeniden düzenlenmişse göreli düzeltmeler 5 puandan fazla
  ayrışıyorsa çeyrek türetilmez (sezgisel sınır: altındaki fark küçük çeyrekte yine büyük göreli
  hata olabilir). Türetilmiş toplam yükümlülüğün parçalarında da `restated` /
  `original_value` doludur.
- **`/ask`.** Yüzde ve adet birbiriyle eşleşmez; tarih ve yıllar tablo ölçeğiyle çarpılmaz;
  bitişik ekli sayılar ("999x", "500USD") doğrulanır; küçük harfle başlayan cümle ayrı
  değerlendirilir; yalnızca "bilgi bulunamadı" diyen atıflı cevap `mode: "not_found"` döner.
- **`/freshness`.** Arayüz `xbrl_pending` durumunda "SEC ile güncel" yerine uyarı gösterir.

## v1.8 — Zorla yeniden analiz (yalnızca ekleme)

`POST /api/companies/{ticker}/ingest` gövdesine isteğe bağlı `force` alanı eklenir:

```json
{"analyze": true, "force": true}
```

- `force` varsayılan `false`: mevcut artımlı davranış (aynı modellerle analiz edilmiş başvuru
  atlanır). `true`: analize seçilen başvurular (son iki 10-K + son 10-K'dan sonraki en son
  10-Q) aynı modellerle analiz edilmiş olsa bile belgeden (disk önbelleğinden; SEC'e yeniden
  gidilmez) **yeniden** ayıklanır; duygu, gömme ve risk karşılaştırması yeniden yazılır (duygu
  sonuçları aynı cümle için cümle önbelleğinden yeniden kullanılabilir); skor yeniden
  hesaplanır. Seçim dışında kalan eski analizler silinir ve `analyzed: false` olur; risk
  karşılaştırması yapılamazsa (Item 1A yok) şirketin eski karşılaştırmaları silinir. Kullanım: bölüm
  ayıklayıcı düzeltildikten sonra eski sonuçları yenilemek, eski yöntemle (v1) hesaplanmış
  skoru güncellemek.
- `analyze: false` ile `force: true` birlikte gelirse `force` yok sayılır (yalnızca veri çekilir).
- Çalışan iş, 429 / 409 / 503 kuralları ve yanıt şekli (`{"job_id", "status"}`) değişmez.
  Aynı şirket için çalışan iş varsa onun kimliği döner; `force` o işi değiştirmez.
- Arayüz: şirket sayfası başlığında, yeni rapor olsun olmasın her zaman görünen
  "Yeniden analiz et" düğmesi (onay metniyle: birkaç dakika sürebilir). Tazelik bandındaki
  "Güncelle" (artımlı, `force: false`) aynen kalır.

## v1.7 — Çeyreklik seri ve çeyrekten çeyreğe değişim (FR-05, yalnızca ekleme)

### GET /api/companies/{ticker}/quarters?limit=8

```jsonc
{"company": {Company},
 "available": true,                 // false: çeyreklik veri yok (bkz. reason)
 "reason": null,                    // ör. "Çeyreklik veri henüz çekilmedi; şirketi güncelleyin."
 "quarters": [                      // eskiden yeniye, en fazla `limit` (1–12, varsayılan 8)
   {"period_start": "2026-07-01", "period_end": "2026-09-30",
    "fiscal_year": 2027, "fiscal_quarter": 1}],
 "metrics": [
   {"metric": "revenue", "label": "Gelir", "kind": "duration",   // duration | instant
    "tag": "us-gaap:RevenueFromContractWithCustomerExcludingAssessedTax",
    "values": [                     // `quarters` ile aynı sıra ve uzunlukta
      {"period_end": "2026-09-30", "value": 92279000000,
       "qoq": 0.025, "yoy": 0.188,   // ham oran; hesaplanamazsa null
       "method": "reported",         // reported | ytd_difference | annual_minus_ytd | derived
       "source": {Source},           // değerin başvurusu; türetilmişse ilk parçanın (bu çeyrek
                                     //   sonuna kadar YTD, 10-K yıllık ya da yükümlülük+özkaynak)
       "parts": null,                // türetilmiş / yeniden düzenlenmişse TTM parçası
                                     //   biçimi + restated, original_value: [{role, metric,
                                     //   xbrl_tag, form, accession_no, period_start,
                                     //   period_end, value, url, restated, original_value}]
       "reason": null}]}],           // value null ise Türkçe neden
 "disclaimer": "..."}
```

- **Kalemler:** süreli `revenue`, `operating_income`, `net_income`, `operating_cash_flow`;
  anlık `total_assets`, `total_liabilities`, `stockholders_equity`.
- **Çeyrek değeri (süreli kalem):** yıllık serinin birincil XBRL etiketinden (TTM kuralı; başka
  etikete geçilmez).
  - `reported`: başvuruda doğrudan raporlanan 80–100 günlük değer.
  - `ytd_difference`: mali yıl başından bugüne (YTD) değer − bir önceki çeyrek sonundaki YTD.
  - `annual_minus_ytd`: 4. çeyrek = 10-K yıllık değeri − 9 aylık YTD (4. çeyrek için 10-Q yoktur).
  - Aynı dönemi raporlayan birden çok başvuruda en son `filed`; daha önce farklı değer
    raporlanmışsa parçada `restated: true` ve `original_value`. Türetmede parçalardan yalnızca
    biri önemli ölçüde (göreli fark > %0,1) yeniden düzenlenmişse (ör. sonraki 10-K yıllığı
    düzeltmiş, 9 aylık YTD düzeltilmemiş) değer üretilmez: fark, düzeltmenin tamamını o çeyreğe
    yükler; `reason` dolu, `parts` görünür. Birim yuvarlaması (%0,1 ve altı) düzeltme sayılmaz.
  - `reported` değer, önceki çeyrek hiç raporlanmamış olsa da kullanılır (başlangıç kaydın
    kendisinden). Türetmede önceki çeyrek sonu yoksa (iki çeyreklik boşluk) değer üretilmez.
  - Parça rolleri: `annual` (10-K yıllık), `ytd_current` (bu çeyrek sonuna kadar YTD),
    `ytd_previous` (önceki çeyrek sonuna kadar YTD), `reported` (yeniden düzenlenmiş raporlanan
    değer), `component` (türetilmiş anlık kalemin bileşeni; `metric` dolu:
    `liabilities_and_equity`, `total_equity` — TTM türetmesiyle aynı adlar). `metric` diğer
    rollerde `null`.
- **Anlık kalem:** çeyrek sonu bilançosu (10-Q veya 10-K), birincil etiketten; `method: "reported"`.
  `total_liabilities` etiketi o çeyrek sonunda yoksa yıllık seriyle aynı kural:
  `LiabilitiesAndStockholdersEquity − özkaynak` (azınlık payları dahil olan öncelikli),
  `method: "derived"`, kaynak etiketi `derived`, bileşenler `parts`'ta.
- **Değişim:** `qoq` = (değer − önceki ardışık çeyrek) / |önceki ardışık çeyrek| (80–100 gün
  önce biten); `yoy` = önceki yılın aynı çeyreğine göre (330–400 gün önce biten). Önceki değer
  yok veya 0 ise `null`. `/facts` yıllık `yoy` ile aynı kural (negatif tabanda mutlak değer).
  İlk gösterilen çeyreğin değişimi, gösterilmeyen daha eski çeyrekten hesaplanabilir.
- **Mali dönem:** mali yıllar yalnızca 10-K'daki 330–400 günlük dönemlerden kurulur (10-Q'daki
  "son on iki ay" sütunları mali yıl değildir). `fiscal_year` = bitiş yılı + şirketin
  adlandırma farkı (0 veya −1). Fark bir kez, en son yılın kendi 10-K'sındaki SEC `fy`
  alanından belirlenir ve tüm yıllara uygulanır (ör. MSFT Haziran 2026'da biten yıl → 2026;
  Şubat başında yıl kapatan perakendecide 2025-02-01'de biten yıl → 2024). Yıl yıl `fy`
  kullanılmaz: yılın kendi 10-K'sı etikette olmayabilir ve SEC `fy` tek tek yıllarda hatalı
  olabilir; ardışık yıllar asla aynı adı almaz. `fiscal_quarter` 1–4, mali yıl başından gün
  sayısıyla. Sınırlılık: mali yıl sonu değişikliği (10-KT) desteklenmez; yeni dönemin ilk
  10-K'sı gelene kadar açık yıldaki numaralama eski takvime göredir (değerler etkilenmez).
- Çeyreklik seri veri çekme (ingest) sırasında hesaplanıp saklanır; v1.7 öncesinde çekilmiş
  şirkette `available: false` ve `quarters` / `metrics` boştur. Bilinmeyen şirket 404.

## v1.5 — Güvenlik sertleştirmesi (yalnızca ekleme; `docs/guvenlik/duzeltmeler.md`)

Başarılı yanıtların JSON şekli değişmedi. Yeni hata durumları ve başlıklar:

| Durum | Ne zaman | Yanıt |
| --- | --- | --- |
| **400** | `Host` başlığı `127.0.0.1`, `localhost`, `::1` (+ `FINSIGHT_ALLOWED_HOSTS`) değil (DNS rebinding, SEC-03) — **tüm uç noktalar** | `{"detail": "Geçersiz Host başlığı: ..."}` |
| **403** | Durum değiştiren istek (POST/PUT/PATCH/DELETE) başka siteden: `Sec-Fetch-Site: cross-site` veya izinli olmayan `Origin` (`null` dahil). İzinli: API'nin kendi kökeni (Host'tan), `http://127.0.0.1:8000`, `http://localhost:8000`, geliştirme arayüzü `:5173` ve `FINSIGHT_CORS_ORIGINS`. `Origin` başlığı olmayan istemciler (curl, betikler) etkilenmez (SEC-01) | `{"detail": "Başka bir siteden gelen istek reddedildi (CSRF koruması)."}` |
| **400** | Ticker harf/rakamla başlamıyor (`..`, `-`) veya satır sonu içeriyor (`AAPL%0A`) (SEC-18) | mevcut "Geçersiz ticker" mesajı |
| **429** `POST /ingest` | Eşzamanlı iş kapasitesi dolu: en fazla `FINSIGHT_MAX_CONCURRENT_JOBS` (2) çalışan + `FINSIGHT_MAX_QUEUED_JOBS` (8) kuyrukta. Aynı şirket için çalışan iş varsa 429 yerine o iş döner (SEC-02) | `Retry-After: 30`, Türkçe `detail` |
| **503** `POST /ingest` | Veritabanı meşgul (SQLite "database is locked") | `Retry-After: 5`, `{"detail": "Veritabanı şu anda meşgul ..."}` |
| **429** `POST /ask` | Dakikada `FINSIGHT_ASK_PER_MINUTE` (20) sorudan fazlası (SEC-03) | `Retry-After: <sn>`, Türkçe `detail` |

- `POST /ask`: LLM'li günlük soru sınırı (`FINSIGHT_LLM_DAILY_LIMIT`, varsayılan 300, 0 = sınırsız)
  dolarsa hata yerine LLM'siz (`mode: "extractive"`) cevap döner ve `warning` alanında
  "Günlük LLM soru sınırına ulaşıldı ..." yazar.
- `POST /ask` `answer` (`mode: "llm"`): tavsiye cümleleri (genişletilmiş TR/EN sözlük) ve
  **atıf yaptığı kaynakta geçmeyen sayı içeren** cümleler çıkarılır (SEC-04/05). Kalan cümle
  yoksa çıkarımsal moda düşülür (mevcut davranış).
- `FINSIGHT_QA_LOG=0`: soru-cevaplar veritabanına yazılmaz (SEC-19).
- Tüm yanıtlarda: `Content-Security-Policy` (`frame-ancestors 'none'`; arayüzün satır içi
  betiğine SHA-256 özetiyle izin; `/docs`, `/redoc` için Swagger CDN'ine izin veren ayrı
  politika), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`,
  `Referrer-Policy: no-referrer`, `Cross-Origin-Opener-Policy: same-origin` (SEC-12).
- `POST /ingest` gövdesi isteğe bağlı kalır (geriye uyumluluk; tarayıcı kaynaklı CSRF yukarıdaki
  403 kuralıyla engellenir).

### v1.5.1 — 2. güvenlik inceleme turu (yalnızca davranış netleştirmesi; şekil aynı)

- `POST /ask` (`mode: "llm"`): atıf (`[n]`) içermeyen içerik cümleleri de çıkarılır; yalnızca
  kısa bağlaç / başlık ("Özet:") ve yatırım tavsiyesi / "bulunamadı" uyarı cümleleri atıfsız
  kalabilir. Sayı ve tarih doğrulaması biçim farklarını (TR/EN ondalık, ölçek ekleri, tarih
  biçimleri, gösterilen hassasiyete yuvarlama) tolere eder; ölçekli cevap sayısı yalnızca ölçekli
  kaynak sayısıyla eşleşir; başvuru tarihi yalnızca tam tarih olarak kaynak sayılır.
- Günlük LLM bütçesi (`FINSIGHT_LLM_DAILY_LIMIT`) yalnızca LLM gerçekten çağrıldığında, soru
  başına bir birim düşer (ilgili parça bulunamayan sorular bütçe harcamaz).
- Host reddi (400) mesajı `http://127.0.0.1:8000` adresini önerir (`0.0.0.0` tarayıcı adresi
  değildir).
