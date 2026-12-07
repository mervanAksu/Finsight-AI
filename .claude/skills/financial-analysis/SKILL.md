---
name: financial-analysis
description: FinSight AI'de XBRL kalemleri, finansal oranlar, dönemsel değişim ve 100 puanlık açıklanabilir skor hesaplanırken okunur. Etiket eşlemeleri, türetme kuralları, oran formülleri ve skor eşikleri bu dosyadaki tanımla birebir uygulanır.
---

# Finansal analiz kuralları

Bu dosya hesaplamaların **tek doğruluk kaynağıdır**. Kod ve testler bununla tutarlı olmalı.
Değişiklik gerekiyorsa önce bu dosya güncellenir.

## 1. Kalemler ve XBRL etiketleri (us-gaap, birim USD)

| metric | Tür | Öncelik sıralı etiketler | Yedek türetme |
| --- | --- | --- | --- |
| revenue | süreli | RevenueFromContractWithCustomerExcludingAssessedTax, Revenues, SalesRevenueNet, RevenueFromContractWithCustomerIncludingAssessedTax | — |
| cost_of_revenue | süreli | CostOfGoodsAndServicesSold, CostOfRevenue, CostOfGoodsSold | — |
| gross_profit | süreli | GrossProfit | revenue − cost_of_revenue |
| operating_income | süreli | OperatingIncomeLoss | — |
| net_income | süreli | NetIncomeLoss, ProfitLoss | — |
| operating_cash_flow | süreli | NetCashProvidedByUsedInOperatingActivities, NetCashProvidedByUsedInOperatingActivitiesContinuingOperations | — |
| capex | süreli | PaymentsToAcquirePropertyPlantAndEquipment, PaymentsToAcquireProductiveAssets | — |
| total_assets | anlık | Assets | — |
| current_assets | anlık | AssetsCurrent | — |
| current_liabilities | anlık | LiabilitiesCurrent | — |
| total_liabilities | anlık | Liabilities | LiabilitiesAndStockholdersEquity − (StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest, yoksa StockholdersEquity) |
| stockholders_equity | anlık | StockholdersEquity, StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest | — |
| share_repurchases | süreli (yalnızca yıllık) | PaymentsForRepurchaseOfCommonStock, PaymentsForRepurchaseOfEquity | — |
| dividends_paid | süreli (yalnızca yıllık) | PaymentsOfDividendsCommonStock, PaymentsOfDividends | — |
| interest_expense | süreli (yalnızca yıllık) | InterestExpenseNonoperating, InterestExpense, InterestExpenseDebt | — |

**Bağlam kalemleri (v1.16; ön kayıt `docs/dogrulama-plani-baglam.md` §2).** Son üç kalem
yalnızca sermaye yapısı bağlam katmanı (`capital_context.py`, `reliability.context`) için
okunur: her dönemde ön kayıttaki sırayla ilk bulunan etiket alınır (birincil etiket kuralı
bu üç kalemde UYGULANMAZ), toplanmaz; geri alım ve temettüde eksi işaretli değer mutlak değere
çevrilir (faiz gideri çevrilmez: ≤ 0 → karşılama `None`); TTM, çeyreklik seri ve dinamik görünüm üretilmez (`xbrl.CONTEXT_METRICS`,
`xbrl.TTM_METRICS`). Skora, oranlara, `key_metrics`'e girmez. Nakit ödenen faiz
(`InterestPaidNet`) kullanılmaz. Eksik yıl 0 değildir (gösterge `None`, neden "veri yok").
İstisna (ön kayıt §7): geri alım veya temettü şirketin companyfacts geçmişinde **hiç**
raporlanmamışsa (`xbrl.context_items_reported`, çekimde `company.context_reporting`'e yazılır)
pencere boyunca 0 sayılır ve `inputs.not_reported` ile işaretlenir.

- Yalnızca `form ∈ {10-K, 10-K/A}` kayıtları; süreli kalemde 330–400 gün; anlık kalemde `start` yok.
- **Birincil etiket kuralı:** her kalem için birincil etiket, adaylar arasında en son
  `period_end`'e sahip etikettir (eşitlikte tablodaki öncelik sırası). Önce birincil etiketin
  tüm dönemleri alınır; birincilde olmayan dönemler için öncelik sırasıyla diğer etiketlere
  düşülür. (Gerekçe: etiket geçişinde şirket eski yılı yeni etiketle yeniden düzenlenmiş
  karşılaştırma değeri olarak raporlar; eski etiketteki farklı tanımlı değer yerine aynı
  tanımlı değer kullanılır ve YoY tutarlı olur.)
- Aynı dönem için: önce birincil etiket, sonra öncelik sırası, aynı etikette en son `filed`.
- Türetilmiş değerler `tag = "derived"` ve `derived_from` (kullanılan etiketler) ile işaretlenir;
  kaynak accession, türetmede kullanılan **en son** başvurununkidir.
- Ortalama hesapları için bilanço kalemleri bir yıl fazla (son 4 dönem sonu) çekilir.

## 2. Oranlar

Değerler **ham oran** olarak saklanır (0.253 = %25,3). `unit`: `"percent"` veya `"times"`.
Dönemler: revenue ∪ net_income ∪ total_assets mali yıl sonlarının birleşimi; birbirine 30
günden yakın tarihler tek dönemdir (en son tarih tutulur), son `periods` dönem alınır.
Her kalem dönemin `period_end`'ine ±7 gün toleransla (en yakın) eşlenir (52–53 haftalık yıl,
gelir 28 Aralık / bilanço 31 Aralık). Ortalama = (dönem sonu + bir önceki mali yıl sonu) / 2
(önceki = 330–400 gün önce); önceki dönem yoksa dönem sonu değeri kullanılır ve `note`
alanına "ortalama yerine dönem sonu değeri" yazılır. ROE'de önceki dönem özkaynağı ≤ 0 ise
ortalama yerine dönem sonu değeri kullanılır; `note`: "önceki dönem özkaynağı negatif;
ortalama yerine dönem sonu değeri".

| key | Ad | Formül | unit | Yüksek iyi mi |
| --- | --- | --- | --- | --- |
| gross_margin | Brüt kâr marjı | gross_profit / revenue | percent | evet |
| operating_margin | Faaliyet kâr marjı | operating_income / revenue | percent | evet |
| net_margin | Net kâr marjı | net_income / revenue | percent | evet |
| roa | Aktif kârlılığı (ROA) | net_income / ort. total_assets | percent | evet |
| roe | Özkaynak kârlılığı (ROE) | net_income / ort. stockholders_equity | percent | evet |
| current_ratio | Cari oran | current_assets / current_liabilities | times | evet |
| debt_to_equity | Yükümlülük / özkaynak (anahtar adı tarihsel; pay faizli borç değil toplam yükümlülük) | total_liabilities / stockholders_equity | times | hayır |
| liabilities_to_assets | Yükümlülük / varlık | total_liabilities / total_assets | percent | hayır |
| ocf_to_net_income | Nakit akışı kalitesi | operating_cash_flow / net_income | times | evet |
| fcf_margin | Serbest nakit akışı marjı | (operating_cash_flow − capex) / revenue | percent | evet |

Hesaplanamama kuralları (değer `None`, `status = "missing"`, `reason` dolu):
- Girdi eksik → "eksik veri: <metric>".
- Payda 0 → "payda sıfır".
- roe ve debt_to_equity'de özkaynak ≤ 0 → "özkaynak negatif veya sıfır; oran anlamlı değil".
- ocf_to_net_income'da net_income ≤ 0 → "net kâr sıfır veya negatif; oran anlamlı değil".
- revenue = 0 → "payda sıfır"; revenue < 0 → "gelir negatif; marj oranı anlamlı değil".
- Birden fazla girdi eksikse neden virgülle birleşir: "eksik veri: operating_cash_flow, capex".
- Eksik oranlarda da bulunan girdiler `inputs` içinde listelenir (izlenebilirlik).

Dönemsel değişim (YoY): `(cur − prev) / |prev|`; `prev` 0 veya yoksa `None`. İki öğenin
`period_end` farkı 330–400 gün değilse (eksik yıl, mali yıl sonu değişimi) de `None`.
(Not: mevcut `xbrl.yoy_changes` yüzde döndürür ve negatif tabanda `None` verir; yeni kod
oran döndürür ve mutlak değerle böler. Bu fark API'de belgelenir.)

## 3. Finansal sağlık skoru (100 puan; yöntem `v3-2026-12-ttm`, ağırlık sürümü `v2-2026-12`)

Sözleşme v1.12 "Model C" (`docs/api-contract.md`; gerekçe `docs/geri-bildirim-arastirma-raporu.md`
§1–§3). Toplam **yalnızca 5 finansal bileşenden** hesaplanır; bu tanım tarihsel olarak test
edilen skordur (`docs/olcumler/README.md` §8). Metin tonu ve risk değişimi skora GİRMEZ;
puansız `text_view` alanında betimlenir (aşağıda). Aşama 1 tasarımındaki 7 bileşenli
dağılımdan bilinçli sapmadır (FR-11 sapma notu). Eski (v1 / v2.x, 7 bileşen) kayıtlar olduğu
gibi gösterilir.

Her bileşen 0–100 arası puanlanır; toplam = Σ(ağırlık × puan) / Σ(kullanılabilen ağırlık).
Hesaplanamayan bileşen dışarıda kalır, kalanların ağırlığı oranlanır ve bu durum
`missing_components` listesinde belirtilir. Kullanılabilen ağırlık toplamı **50'nin (mutlak
ağırlık puanı; 85'in oranı değil)** altındaysa toplam skor üretilmez (`total = None`).
`total_weight = 85`, `coverage = used_weight / 85`. Ağırlıklar 100'e yeniden ölçeklenip
yuvarlanmaz (arayüz payı gösterir: 25 / 85 = %29,4).

Doğrusal eşleme `lin(x, a, b)`: x ≤ a → 0, x ≥ b → 100, arası doğrusal (a > b ise ters yön).
Bileşen puanı, içindeki kullanılabilen göstergelerin ortalamasıdır. Tüm göstergeler son
dönem (TTM varsa E_Q, yoksa son mali yıl) içindir.

| Bileşen (key) | Ağırlık | Göstergeler ve eşleme |
| --- | --- | --- |
| profitability (Kârlılık) | 25 | net_margin lin(0, 0.20); operating_margin lin(0, 0.25); roa lin(0, 0.15); roe lin(0, 0.25) |
| leverage (Kaldıraç ve borç) | 20 | debt_to_equity lin(3.0, 0.5) (ters); liabilities_to_assets lin(0.9, 0.3) (ters); özkaynak ≤ 0 ise bileşen puanı 0 |
| liquidity (Likidite) | 15 | current_ratio lin(0.5, 2.0) |
| cash_quality (Nakit akışı kalitesi) | 15 | ocf_to_net_income lin(0, 1.2) — net kâr ≤ 0 ise: OCF > 0 → 50, değilse 0; fcf_margin lin(−0.05, 0.15) |
| growth (Büyüme) | 10 | revenue YoY lin(−0.10, 0.15); net_income YoY lin(−0.20, 0.20) — önceki yıl net kârı ≤ 0 ise net kâr büyüme göstergesi yok (zarardan kâra geçişte yüzde anlamlı değil; `reason` dolu, bileşen yalnızca gelir büyümesiyle hesaplanır) |

Gösterge, eşik ve kural tabanlı puanlar v2.2 ile aynıdır. **Eşitlik:** aynı girdiyle v3
toplamı, v2.2'nin (7 bileşen) metin sinyalleri None verilerek ürettiği toplama birebir eşittir
(`tests/test_scoring_v3.py`; başvuru `tests/legacy_scoring_v22.py`, v2.2'nin dondurulmuş kopyası).
`compute_score(..., text_signals)` parametresi uyum için kabul edilir ama kullanılmaz;
bilinmeyen bileşen anahtarı (`text_tone`, `risk_change`) `ValueError` verir.

**Metinsel risk görünümü (`text_view`, `finsight.text_view`; puansız, `in_score: false`,
`validated: false`).** Analizde skorla birlikte hesaplanıp skor kaydında saklanır
(`jobs.compute_and_save_score`):
- `tone`: MD&A net tonu (en son analiz edilen başvurunun MD&A'sı: 10-K Item 7 veya daha yeni
  10-Q Part I Item 2) ve risk bölümü net tonu (en son 10-K Item 1A), kaynak başvurularıyla ve
  duygu modeli adıyla. İkisi de yoksa `null`.
- `risk_change`: son iki 10-K'nın risk karşılaştırması: `counts`, `new_paragraphs` (added +
  modified + unchanged), `old_paragraphs` (removed + modified + unchanged), `shares` (added /
  new, modified / new, removed / old; 3 ondalık, payda 0 → None), `section_similarity` ve
  `similarity_method: "tfidf-cosine-v1"`. İki 10-K yoksa `null`.
- `section_similarity` (`risk_diff.section_similarity`): iki risk bölümünün tamamı,
  `compare_risk_sections` ile aynı belirteçleme ve özelliklerle (kelime + 2-gram TF-IDF, alt
  doğrusal tf, düzgünleştirilmiş idf, L2) birer vektör; kosinüs, [0, 1]. Aynı metin → 1,
  ortak belirteç yok → 0, metin yok → None. Metinler `filing_section.text`'ten (SEC'e gidilmez).
- Ne ton ne risk karşılaştırması varsa `status: "unavailable"` + neden.

**Tarihsel test özeti (`validation`, `finsight.validation_summary`).** `dogrulama-c.json` ana
evren değerleriyle aynı sabit özet (AUC, GA, olay sayıları, ROA'ya göre ΔAUC); `verdict`: GA
tamamen > 0 → `better`, tamamen < 0 → `worse`, 0'ı içeriyorsa `not_distinguishable`.
`applies` yalnızca v3 ve toplamı olan skorlarda true. `basis_tested = "annual+ttm"`: §8 yıllık
dayanağı, E3 (`docs/olcumler/README.md` §12) TTM dayanağını doğruladı; bu yüzden `basis_note`
artık null (yalnızca `basis_tested = "annual"` iken TTM skorda dolardı).

Net ton = (olumlu cümle − olumsuz cümle) / toplam cümle (yalnızca `text_view`).

Bant (gösterim için, derecelendirme değildir), 1 ondalığa **yuvarlanmış** toplamdan:
≥ 75 "Güçlü", 60 ≤ x < 75 "Dengeli", 45 ≤ x < 60 "İzlenmeli", < 45 "Zayıf".
Toplam, yuvarlanmamış bileşen puanlarından hesaplanır; gösterge nesnelerinde ek olarak
`reason` ve `threshold` (ör. "%0–%20") alanları bulunur.

Her bileşen için `explanation` Türkçe tek cümle: hangi gösterge, değeri ve puana etkisi.
Örnek: "Net kâr marjı %24,3 (eşik %0–%20 → 100 puan)." Toplam `explanation`'ı skorun 5
finansal bileşenden geldiğini ve metin göstergelerinin skora girmediğini söyler. Ağırlık ve
eşikler optimize edilmiş bir model değildir; başlangıç önerisidir (duyarlılık: `bench_score`,
tarihsel test: README §8).

**Kapsam ve uygulanabilirlik (API sözleşmesi v1.6; puan hesabı değişmez):**
- `coverage = used_weight / total_weight` (v3: kullanılabilen bileşenlerin ağırlığı / 85; v2.x
  kayıtlarında / 100) skorla birlikte döner. Kapsamı farklı iki skor doğrudan kıyaslanmaz (`/compare.score_notes`).
- SIC 6000–6799 (finans, sigorta, gayrimenkul) şirketlerde `applicability.status = "limited"`:
  skor hesaplanır ama uyarıyla döner (cari oran ve kaldıraç ölçütleri bu kuruluşlarda aynı
  anlamı taşımaz).
- Duyarlılık analizi: `python -m finsight.bench_score` (sonuçlar `docs/olcumler/README.md` §6).

**Güvenilirlik (v1.9; `finsight.reliability`, sözleşme "v1.9 — Skor güvenilirliği"):** puan
hesabı değişmez, yalnızca ölçülür ve uyarılır.
- Yöntem belirsizliği (Monte Carlo, `mc-v2`): üretimdeki `compute_score(components_spec=…)`
  1000 kez, tohum 20261201; v3'te yalnızca 5 finansal bileşen üzerinde; ağırlık `U(w−d, w+d)`,
  d = min(5, w−1), eşikler aralığın ±%20'si. Aralık = 5.–95. yüzdelik (istatistiksel güven
  aralığı değildir; `explanation` bu cümleyle başlar); bant kararlılığı = taban bantta kalan pay.
- Uyarılar (`caveats`) ve `level` kuralı: kod adları, eşikler ve önem dereceleri sözleşmedeki
  tablodan birebir. Kalem erişimi skorla aynıdır (`_FactView`, ±7 gün). `fallback_tone_model`
  v3'te üretilmez (ton skora girmez; model `text_view.tone.model`'de).
- Kontrol listesi (`checks`, v1.12): 10 kod sabit sırayla — financial_sector, low_coverage,
  negative_equity_profitable, nonoperating_gain, nonoperating_loss, high_accruals,
  small_revenue_base, large_asset_change, restated_data, near_band_edge — her biri
  `triggered | clear | not_evaluated`. Üç değerli mantık: girdilerden biri eksik ama sonuç
  kesinse (ör. özkaynak > 0) `clear`; sonuç eksik / dönemi tutmayan girdiye bağlıysa
  `not_evaluated`. SIC yoksa `financial_sector`, yıllık dayanakta `restated_data`
  `not_evaluated`; TTM dayanağında hiçbir çekirdek kalemin parçası (`derived_from`)
  incelenemediyse de `restated_data` `not_evaluated` (`clear` = "skorun TTM parçalarında yeniden
  düzenleme bulunmadı"). Tetiklenenler `caveats` kodlarıyla aynı kümedir.
- Kapsam skorun kendi 85 ağırlığına göredir; `COVERAGE_HIGH = 0.85` korunur. 15 ağırlıklı tek
  bileşen eksikse 70/85 ≈ 0,82 → `low_coverage` "high", `level` "low".
- Tarihsel test özeti (`validation`, `finsight.validation_summary`): `applies: false` nedenleri
  öncelik sırasıyla eski (v2.x) kayıt > toplam yok > finans sektörü (SIC 6000–6799; test evreni
  bu şirketleri kapsamadı).
- Analizde (`jobs.compute_and_save_score`) hesaplanıp skorla saklanır; eski skorlar
  `python -m finsight.reliability [TICKER …]` ile SEC'e gitmeden yeniden hesaplanır (v3 skor +
  `text_view` + güvenilirlik; yeni kayıt yazılır).

## 4. Son on iki ay (TTM) — dinamik seri (Aşama 4, yöntem sürümü `v2.2-2026-12-ttm`)

Kaynak: `docs/asama4-sozlesme.md` §2–3. Kod: `xbrl.extract_ttm`, `xbrl.build_dynamic`,
`ratios.compute_ratios(..., dynamic=...)`, `scoring.compute_score(..., dynamic=...)`.
Tüm tarih eşleşmeleri ±7 gün toleranslıdır (52–53 haftalık yıllar).

- `E_A`: revenue ∪ net_income ∪ total_assets yıllık serisinin en son dönem sonu.
- `E_Q`: aynı kalemlerin etiketlerinde `form ∈ {10-Q, 10-Q/A}` olup `E_A`'dan 30–300 gün
  sonra biten en son dönem sonu. Yoksa dayanak yıllıktır (`basis: "annual"`).
- **Süreli kalem:** `TTM = A + YTD_cur − YTD_prior`, üç parça da **yıllık serinin birincil
  etiketinden** (§1 birincil etiket kuralı). Birincil etikette parça eksikse o kalem için TTM
  yoktur; başka etikete GEÇİLMEZ (A ile YTD farklı tanımlı olabilir). Neden: "TTM parçaları
  birincil etiket (X) altında eksik; Y etiketine geçilmedi" (Y'de parçalar varsa), aksi
  halde parça nedeni + "(etiket X)".
  - `A`: `E_A`'da biten 330–400 günlük 10-K değeri.
  - `YTD_cur`: başlangıcı ≈ `E_A + 1 gün`, bitişi ≈ `E_Q`. 2./3. çeyrekte 3 aylık değer
    (başlangıcı `E_Q − 3 ay`) bu süzgece takılır; 1. çeyrekte 3 ay = YTD.
  - `YTD_prior`: başlangıcı ≈ `A.start`, bitişi ≈ `YTD_cur.end − 1 yıl`.
  - Aynı dönemi raporlayan birden çok başvuru (10-Q/A, sonraki 10-Q'daki yeniden düzenlenmiş
    karşılaştırma) → en son `filed`. Gerekçe: yaygın LTM uygulaması en son raporlanan
    (yeniden düzenlenmiş, karşılaştırılabilir) değerleri kullanır; şirket önceki dönemi yeni
    muhasebe politikası / sınıflandırmayla yeniden sunduğunda TTM'nin üç parçası aynı tanımla
    hesaplanmış olur. Aynı dönem için daha önce FARKLI değer raporlanmışsa parçada
    `restated: true` ve `original_value` (ilk raporlanan değer) gösterilir.
  - Parça eksikse TTM üretilmez (neden: "yıllık değer (A) yok", "mali yıl başından bugüne
    (YTD) değeri yok", "önceki yılın aynı YTD dönemi yok"); o kalem için yıllık değer gösterilir
    (TTM değeriyle aynı oranda kullanılmaz: oran None + neden, v2.2) ve neden `reasons` / `basis_notes`'a yazılır. Oranlama, yıllıklaştırma, uydurma yok.
  - **Geri düşüş dönem uyumu (v2.1-2026-12-ttm, sözleşme v1.9.1; NFR-06):** yıllık değere
    yalnızca son mali yılın (`E_A`, ±7 gün) değeri varsa düşülür (süreli ve anlık kalemler).
    Kalemin en son yıllık değeri `E_A`'dan eskiyse dinamik seride `latest`/`prior` None,
    neden "…; son mali yıl (E_A) yıllık değeri yok, en son yıllık değer <tarih> (kullanılmadı)";
    TTM sütunundaki oran None, skor göstergesi o kalemsiz. Büyümenin yıllık YoY'a geri
    düşüşü de aynı kurala uyar. `v2-2026-11-ttm` kayıtlı skorlar olduğu gibi gösterilir.
- **Anlık kalem:** `E_Q` tarihli 10-Q bilançosu; ortalama için önceki değer `E_Q − 1 yıl`
  tarihli bilanço (önceki yılın aynı çeyreği; 330–400 gün kuralı). İkisi de birincil
  etiketten; önceki değer yoksa None ve oranda "ortalama yerine dönem sonu değeri" notu.
- **Dayanak:** `basis = "ttm"` ancak gelir veya net kârdan en az biri gerçekten TTM ise.
  Yalnızca bilanço kalemleri E_Q'ya geçtiyse dayanak yıllık kalır (skor / oran sütunu E_A)
  ve `note` yazılır.
- **Önceki TTM** (büyüme): `A_önceki + YTD_prior − YTD_prior2`. Yoksa büyüme yıllık YoY'a
  düşer, göstergenin `note` alanı: "TTM büyümesi hesaplanamadı; yıllık YoY kullanıldı".
- **Türetme:** brüt kâr TTM yoksa gelir TTM − maliyet TTM (`tag = "derived"`); toplam
  yükümlülük `E_Q`'da yoksa `LiabilitiesAndStockholdersEquity − özkaynak` (10-Q; her bileşen
  kendi yıllık birincil etiketinden). Türetilmiş TTM'de `derived_from` tam bileşen
  sözlükleridir: `{role: "component", metric, tag, accession_no, form, period_start,
  period_end, value, parts?}` (NFR-06).
- **İzlenebilirlik (NFR-06):** TTM noktası `basis: "ttm"`, `form`/`accession_no` YTD_cur'un
  başvurusu, `derived_from: [{role: annual|ytd_current|ytd_prior, accession_no, form, tag,
  period_start, period_end, value}]`. Yıllık noktalar `basis: "annual"`.
- **Oranlar:** yıllık dönemler değişmez; `periods` sonuna `E_Q` sütunu eklenir (etiket
  "TTM 2026-09-30"). TTM sütununda yıllığa düşen girdi varsa `note`: "TTM yok, yıllık değer
  kullanıldı: <kalem>".
- **Skor:** ağırlık ve eşikler §3 ile aynı (v3: `weights_version` v2-2026-12, yalnızca finansal
  bileşenler); son dönem `E_Q`. Metin tonu (yalnızca `text_view`): en son analiz edilen
  başvurunun MD&A'sı (10-K Item 7 veya daha yeni 10-Q Part I Item 2), risk tonu en son 10-K'nın
  Item 1A'sı; risk farkı iki son 10-K arasında.
  Yanıtta `basis`, `as_of_filing`, `data_through`, `method_version`.
- Veritabanında TTM noktaları `financial_fact.basis = "ttm"` ile, TTM üretilemeyen kalemlerin
  nedenleri `company.ttm_reasons` (JSON) ile saklanır. `/facts` `values` yıllık seridir; son
  nokta ayrı `latest` alanındadır. Artık üretilmeyen TTM satırları yeniden çekmede silinir.

## 5. Çeyreklik seri ve QoQ (FR-05, sözleşme v1.7)

Kod: `xbrl.extract_quarterly` (veri çekmede hesaplanır, `company.quarterly` JSON), API
`GET /companies/{t}/quarters`. Kurallar TTM (§4) ile aynı: yıllık serinin birincil etiketi,
±7 gün tolerans, aynı dönemde en son `filed`, yeniden düzenlenmiş değerde `original_value`.

- Kalemler: süreli `revenue`, `operating_income`, `net_income`, `operating_cash_flow`; anlık
  `total_assets`, `total_liabilities`, `stockholders_equity`. Çeyrek listesi gelir ∪ net kârın
  çeyrek sonlarından; en fazla 12 çeyrek saklanır.
- Mali yıl: etiketin yalnızca 10-K'daki 330–400 günlük dönemleri (10-Q "son on iki ay"
  sütunları değil; örtüşen dönem atılır); son 10-K'dan sonra açık yıl (başlangıç = son bitiş +
  1 gün). Ad = bitiş yılı + fark (0 / −1); fark bir kez en son 10-K'nın SEC `fy` alanından
  (perakendeci adlandırması); yıl yıl `fy` kullanılmaz (eksik 10-K, hatalı `fy`).
  Çeyrek sonları = mali yıl başından başlayan YTD değerlerinin ve 80–100 günlük değerlerin
  bitişleri.
- Süreli kalemde çeyrek değeri (`method`):
  1. `reported`: başlangıcı ≈ önceki çeyrek sonu + 1, 80–100 günlük raporlanmış değer.
  2. `ytd_difference`: YTD(bu çeyrek sonu) − YTD(önceki çeyrek sonu), ikisi de mali yıl başından.
  3. `annual_minus_ytd`: 4. çeyrek = 10-K yıllık − 9 aylık YTD (4. çeyrek için 10-Q yoktur).
  `reported` önceki çeyrek hiç raporlanmamış olsa da kullanılır. Türetmede önceki çeyrek
  sonu 80–100 gün önce değilse (iki çeyreklik boşluk) değer üretilmez ("9 ay − 3 ay" iki
  çeyreği karıştırırdı); parçalardan yalnızca biri önemli ölçüde (> %0,1) yeniden
  düzenlenmişse de üretilmez (fark iki tanımı karıştırır; yuvarlama sayılmaz). `reason` dolu.
  Eksik değer 0 değildir.
- Anlık kalem: çeyrek sonu bilançosu (10-Q veya 10-K); toplam yükümlülük yoksa yıllık seriyle
  aynı türetme (yükümlülük + özkaynak − özkaynak, `method: "derived"`).
- `qoq` = (değer − önceki ardışık çeyrek) / |önceki|, `yoy` = önceki yılın aynı çeyreğine göre
  (330–400 gün); taban yoksa veya 0 ise None. Değişimler tüm seri üzerinden hesaplanır.
- `fiscal_year` = çeyreğin mali yılının bitiş yılı; `fiscal_quarter` = mali yıl başından gün
  sayısı / 91,31 (1–4).
- Doğrulama: `tests/test_golden_financials.py` (MSFT Q1 MY2027 10-Q; AAPL Q3 MY2026 10-Q;
  AAPL 4. çeyrek = 10-K − 10-Q 9 ay, iki belgeden bağımsız). "Dört çeyrek toplamı = 10-K"
  testi yalnızca Ç1–Ç3 doğrudan raporlandığında bağımsız bir tutarlılık denetimidir (Ç4 yıllık −
  9 ay olduğundan, Ç1–Ç3 YTD farkıyla türetilmişse kendini doğrular).
