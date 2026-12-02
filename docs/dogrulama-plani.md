# Skor doğrulama planı — Paket B ve C (ön kayıt)

Durum: **tamamlandı**; sonuçlar `docs/olcumler/README.md` §8. Bu dosya deneyler çalıştırılmadan
önce yazıldı (2 Aralık 2026). Örneklem,
sonuç değişkenleri, metrikler ve karar kuralları sonuçlar görüldükten sonra değiştirilmez.
Değişiklik gerekirse aşağıdaki "Sapmalar" bölümüne gerekçesiyle eklenir ve sonuç raporunda
anılır.

**Değişmez kural:** Sonuçlara bakarak skorun ağırlıkları veya eşikleri ayarlanmaz
(`weights_version` `v1-2026-11`, `method_version` `v2.1-2026-12-ttm`). Bu çalışma yalnızca ölçer.

Ölçülen skor, FinSight'ın **finansal skorudur**: metin tonu ve risk değişimi bileşenleri hariç
tutulur (ağırlığın %85'i; kalan ağırlıklar `compute_score`'un kendi kuralıyla yeniden
oranlanır). Gerekçe: geçmiş yıllar için rapor metinlerini indirip FinBERT çalıştırmak bu
çalışmanın kapsamı dışındadır. Sonuçlar "metin bileşenleri hariç" diye raporlanır.

## 1. Zaman noktası (point-in-time) verisi — look-ahead bias önlemi

- Kaynak: SEC companyfacts (`SecClient.companyfacts`). Her XBRL kaydında `filed` (başvuru
  tarihi) bulunur.
- Bir şirketin `t` tarihindeki görünümü: companyfacts'ten yalnızca `filed ≤ t` olan kayıtlar
  bırakılır, ardından üretimdeki `xbrl.extract_all` ve `ratios.compute_ratios` çalıştırılır. Böylece
  sonradan yayımlanan ve düzeltilen (restated) değerler o tarihin hesabına sızmaz.
- Gözlem noktası (firma-yıl): her mali yıl `FY` için o yılın 10-K'sının başvuru tarihi
  (`t_FY`; temel kalemlerin `filed` tarihi). Skor yıllık dayanakla hesaplanır (TTM yok).
- Dönem: FY2016–FY2023 gözlem noktaları (sonuç penceresi FY2024'e kadar uzanır).

## 2. Örneklem — survivorship bias önlemi

- **Ana evren (U2016):** 2016 takvim yılında 10-K veren şirketler (EDGAR `full-index/2016/QTR1–4/
  company.idx`). Evren başlangıç tarihinde tanımlanır; sonradan iflas eden, birleşen veya
  borsadan çıkan şirketler doğal olarak içindedir.
- Süzgeçler (yalnızca başlangıçta bilinen bilgiyle):
  - SIC 6000–6799 (finans, sigorta, gayrimenkul) hariç. Skor bu sektör için tasarlanmadı.
  - SIC yoksa hariç.
  - FY2015 veya FY2016 için XBRL'de gelir, net kâr ve toplam varlık yoksa hariç.
- Örnekleme: süzgeçten geçen adaylardan sabit tohumla (20261202) basit rastgele örnek; hedef
  **150 şirket**. Aday listesi, tohum ve örneklem dosyası (`docs/olcumler/dogrulama-evren.json`)
  depoya kaydedilir.
- **Ek iflas örneği (ayrı raporlanır):** 2017–2024'te Chapter 11 başvurusu yapmış (8-K Item 1.03),
  XBRL raporlayan finans dışı şirketlerden araştırmacının derlediği liste
  (`docs/olcumler/dogrulama-iflas-listesi.json`, 35 şirket; dördü yabancı kuruluşlu ama 10-K
  veriyor). Olay tarihi submissions'taki **ilk** Item 1.03 kaydıdır (sonraki tekrarlar ve
  8-K/A'lar yok sayılır).
  Olay etiketi listeden değil, şirketin kendi SEC submissions verisindeki 8-K Item 1.03
  kaydından alınır. Bu örnek sonuçlara göre seçilmiş (case-control) olduğu için iflas sonucunun
  metrikleri **ayrıca** raporlanır ve ana evren sonuçlarıyla karıştırılmaz.

## 3. Karşılaştırılan ölçütler (Paket B)

Her firma-yıl için aynı zaman noktası verisiyle:

| Ölçüt | Tanım | Kaynak |
| --- | --- | --- |
| FinSight finansal skoru | `scoring.compute_score`, metin sinyalleri yok | bu proje |
| Altman Z″ | Sabit terimsiz sürüm: 6,56·X1 + 3,26·X2 + 6,72·X3 + 1,05·X4; X1 = (dönen varlık − kısa vadeli yük.) / TA, X2 = birikmiş kârlar / TA, X3 = EBIT / TA (EBIT yerine faaliyet kârı kullanılır; yaklaşıktır), X4 = özkaynak (defter) / toplam yükümlülük. Bölgeler: < 1,10 sıkıntı (birincil kaynakta doğrulandı); 1,10–2,60 gri, > 2,60 güvenli (yaygın kullanılan 2,60 eşiği birincil kaynakta doğrulanamadı; raporda bu not düşülür). +3,25 sabitli EM sürümü kullanılmaz | Altman, Hartzell ve Peck (1995/1998); Altman (2002) |
| Piotroski F | 9 ikili sinyal (Piotroski 2000 tanımları): ROA = net kâr / **yıl başı** TA > 0; CFO / yıl başı TA > 0; ΔROA > 0; CFO > net kâr (ACCRUAL; XBRL'de olağanüstü kalem ayrımı olmadığı için net kâr kullanılır); Δ(toplam uzun vadeli borç / ortalama TA) < 0; Δcari oran > 0; EQ_OFFER: yıl içinde adi hisse ihracı yok (`ProceedsFromIssuanceOfCommonStock`); Δbrüt marj > 0; Δvarlık devir hızı (satış / yıl başı TA) > 0 | Piotroski (2000) |
| Taban: ROA | net kâr / ortalama toplam varlık (üretimdeki oran) | — |
| Taban: net kâr marjı | net kâr / gelir | — |

- Ek XBRL etiketleri yalnızca bu doğrulama için okunur (üretim `METRICS` değişmez): birikmiş
  kârlar `RetainedEarningsAccumulatedDeficit`; toplam uzun vadeli borç (kısa vadeye geçen kısım
  dahil) `LongTermDebt` (yoksa `LongTermDebtNoncurrent`); hisse ihracı
  `ProceedsFromIssuanceOfCommonStock` (etiket o yıl yoksa sinyal eksik sayılır, "ihraç yok"
  sayılmaz: eksik veri sıfır değildir). Etiket bulunamazsa ilgili bileşen `None` olur; Z″ veya F'nin hangi bileşeninin eksik olduğu kayda geçer. Eksik sinyalli F skoru
  raporlanırken sinyal sayısıyla birlikte verilir; 9 sinyalin 7'sinden azı varsa F hesaplanmaz.
- Ohlson O-skoru kapsam dışı: GNP fiyat endeksi dış verisi gerekir (SEC dışı kaynak).

**Paket B metrikleri (yakınsak geçerlilik):** her firma-yıl için ölçütler arası Spearman sıra
korelasyonu (şirket kümelenmesine göre bootstrap %95 güven aralığı); FinSight bandı × Z″ bölgesi
çapraz tablosu. Sınırlılık: ölçütler ortak girdiler kullandığı için korelasyonun bir kısmı
mekaniktir; yüksek korelasyon "doğruluk" kanıtı değil, "aynı yapıyı ölçüyor" kanıtıdır.

## 4. Sonuç değişkenleri (Paket C)

Gözlem noktası `t_FY` için, yalnızca sonraki başvurulardan:

| Kod | Sonuç | Tanım |
| --- | --- | --- |
| O1 | Sonraki yıl net zarar | FY+1 net kâr < 0 (FY+1 10-K'sında ilk raporlanan değer) |
| O1b | Kârdan zarara geçiş | O1, yalnızca FY net kârı > 0 olan firma-yıllarda |
| O2 | ROA değişimi | ROA(FY+1) − ROA(FY), sürekli |
| O3 | İflas | `t_FY`'den sonraki 24 ay içinde 8-K Item 1.03 |

FY+1 verisi yoksa (şirket raporlamayı bıraktı): O1/O2 eksik (sansürlü) sayılır, sansür oranı
raporlanır. Gözlem noktası FY'den sonra iflas olayı olan şirketin sonraki firma-yılları
kullanılmaz.

## 5. Metrikler ve karar kuralları

- O1, O1b, O3 için AUC (skor yüksekse olay daha az beklenir; AUC "skorun olayı ayırt etme
  gücü" olarak 1 − AUC yönü düzeltilerek raporlanır). Güven aralığı: şirket düzeyinde küme
  bootstrap, 1000 tekrar, tohum 20261202.
- O2 için Spearman korelasyonu (skor ↔ ROA değişimi) ve bant başına ortalamalar.
- **Artımlı geçerlilik:** AUC(FinSight) − AUC(ROA) ve AUC(FinSight) − AUC(Z″) farkları ve
  bootstrap güven aralıkları. Fark aralığı 0'ı içeriyorsa "FinSight skoru tek başına ROA'dan
  daha iyi ayırt etmiyor" denir.
- **Bant tutarlılığı:** bantlar (Zayıf → Güçlü) boyunca O1 oranı tekdüze azalıyor mu.
- Olay sayısı 10'dan azsa AUC raporlanmaz; "olay sayısı yetersiz" yazılır (O3 için olası).
- Çoklu karşılaştırma: sonuçlar keşifsel sunulur; p değeri yerine güven aralığı verilir.

## 6. Tekrarlanabilirlik

- Komutlar: `python -m finsight.bench_validity` (B) ve `python -m finsight.backtest` (C).
- SEC erişimi yalnızca `SecClient` üzerinden (User-Agent, ≤ 8 istek/sn); disk önbelleği.
- Tüm rastgelelik sabit tohumlu. Ham çıktı JSON olarak `docs/olcumler/` altına yazılır.
- Testler sentetik companyfacts ile ağa çıkmadan çalışır.

## Sapmalar

- 2 Aralık 2026, **deneyler çalışmadan önce:** araştırmacı doğrulamasıyla Z″ künyesi ve eşik
  notu, Piotroski sinyal tanımları (yıl başı varlık, toplam uzun vadeli borç etiketi, hisse
  ihracının nakit akış tablosundan ölçülmesi, varlık devir hızı paydası) ve iflas listesi
  düzeltildi. Sonuçlar henüz görülmedi.
- 2 Aralık 2026, **deneyler çalışmadan önce (uygulama yorumları):**
  - Örnekleme: ~7.400 adayın hepsini indirmemek için adaylar CIK sırasıyla dizilip sabit
    tohumla karıştırılır, sırayla süzgeçten geçirilir ve geçen ilk 150 şirket alınır. Bu,
    süzgeçten geçenler arasından basit rastgele örneklemle aynı dağılımı verir.
  - "FY2015 veya FY2016" süzgeci, temel kalemlerin **iki yılda da** bulunması olarak uygulandı
    (yalnızca FY2015'i olan şirketin gözlem noktası olmaz).
  - SIC, submissions'taki güncel değerdir (EDGAR geçmiş SIC tutmaz); sınırlılık olarak raporlanır.
  - ΔAUC iki ölçütün de dolu olduğu ortak örneklemde eşleşmiş bootstrap ile hesaplanır; tekil
    AUC'lar her ölçütün kendi kullanılabilir örnekleminde.
- 2 Aralık 2026, **1. bağımsız inceleme sonrası, sonuçlar görülmeden:**
  - İflas olayı: yalnızca 2016-01-01 ve sonrasındaki 8-K Item 1.03 kayıtları olay sayılır.
    Daha eski kayıtlar ("önceki iflas") ayrıca kaydedilir, firma-yılı dışlamaz. O3, gözlem
    noktasından sonraki (t, t + 24 ay] penceresindeki ilk olaydır.
  - O3 sansürü: şirket olaysız biçimde t + 24 aydan önce SEC'e başvuru yapmayı bırakmışsa
    (submissions'taki son başvuru tarihi < t + 24 ay) O3 0 değil **sansürlü** sayılır.
  - Piotroski F: `ProceedsFromIssuanceOfCommonStock` çoğu şirkette ihraç yokken hiç
    raporlanmadığı için EQ_OFFER'ın eksikliği rastgele değildir. **Birincil ölçüt F8**:
    EQ_OFFER hariç 8 sinyal; en az 6 sinyal varsa toplam, 8 üzerinden ölçeklenir
    (toplam × 8 / mevcut sinyal). Duyarlılık: dokuz sinyalin hepsi olan firma-yıllarında ham F9.
    ΔLEVER yalnızca iki yılda aynı borç etiketi kullanıldıysa hesaplanır.
  - Evren belirlenimci olmalı: geçici SEC hatası alan aday yeniden denenir; yine alınamazsa
    evren oluşturma "tamamlanmadı" hatasıyla durur (aday sessizce atlanmaz). Evren dosyası
    depoya kaydedilir, analiz `--universe-in` ile bu dosyadan yapılır.
  - Veri tarihi sabit: `--data-date 2026-12-02`; firma-yılı kayıtları da depoya kaydedilir.
  - Raporda olay sayısı hem firma-yılı hem şirket olarak; bootstrap geçerli tekrar sayısı her
    güven aralığıyla birlikte verilir.
  - Sınırlılık olarak raporlanacaklar: evren süzgeci FY2016 verisini (2017'de bilinen bilgi)
    kullanır, yani 2016 içinde batan şirketler kapsam dışıdır; bağlı ortaklık iflasları da
    Item 1.03 olarak sayılabilir; O1 sansürü bilgi taşır (zorda kalan şirketler raporlamayı
    bırakabilir).
- 2 Aralık 2026, **2. bağımsız inceleme sonrası, sonuçlar görülmeden:**
  - O3 (iflas) için AUC ancak **olaylı şirket sayısı ≥ 10** ise yorumlanır. Tek iflas birden
    fazla firma-yılını olaylı yapabildiği için firma-yılı sayısı yeterli değildir.
  - ΔLEVER, uzun vadeli borcu olmayan şirkette etiket raporlanmadığı için eksik kalır; F8 bu
    firma-yıllarında 7 sinyalden ölçeklenir. Eksikliğin rastgele olmadığı bilinerek yöntem
    değiştirilmez. Duyarlılık analizi olarak ΔLEVER'i eksik firma-yılları hariç F8 AUC'u da
    raporlanır.
  - Ana evrende veri toplama hatası (`errors`) varsa sonuç raporunun başında belirtilir.
  - Sınırlılık: iflastan sonra kabuk kalan şirketlerin güncel SIC'i 6770'e (blank check)
    dönebilir ve finans süzgecinde dışlanır; bu sayı evren dosyasından raporlanır.
- 2 Aralık 2026, **sonuçlar görüldükten sonra (dış inceleme):** O3'teki "en az 10 olaylı şirket"
  kuralı `backtest.py`'ye eklendi (sonuçlar değişmez). `collect_all` yalnızca 429 / 403 / 5xx / ağ
  hatasında yeniden dener. Eksik veriyle yazılan sonuç JSON'u `incomplete: true` taşır. Evren
  seçimindeki PIT eksiği sınırlılık olarak raporlandı; evren yeniden çekilmedi.
- 2 Aralık 2026, **sonuçlar görüldükten sonra (yalnızca veri toplama sağlamlığı):** `collect_all`
  geçici hatada şirketi yeniden dener (404 kalıcıdır); yine alınamayan şirket sonuçların başında
  listelenir ve CLI 3 koduyla çıkar. Ölçüt, örnek ve kayıtlar değişmedi.

## Kaynaklar

- Altman, E. I. (1968). Financial ratios, discriminant analysis and the prediction of corporate
  bankruptcy. *The Journal of Finance, 23*(4), 589–609.
- Altman, E. I., Hartzell, J., & Peck, M. (1998). Emerging market corporate bonds—A scoring
  system. In R. M. Levich (Ed.), *Emerging market capital flows* (pp. 391–400). Springer.
  https://doi.org/10.1007/978-1-4615-6197-2_25 (ilk yayın: Salomon Brothers, 1995)
- Altman, E. I. (2002). *Corporate distress prediction models in a turbulent economic and Basel II
  environment* [Working paper]. NYU Stern School of Business.
- Piotroski, J. D. (2000). Value investing: The use of historical financial statement
  information to separate winners from losers. *Journal of Accounting Research, 38*
  (Supplement), 1–41.
- Sloan, R. G. (1996). Do stock prices fully reflect information in accruals and cash flows
  about future earnings? *The Accounting Review, 71*(3), 289–315.

DOI'ler: Altman (1968) 10.1111/j.1540-6261.1968.tb00843.x; Piotroski (2000) 10.2307/2672906;
Sloan (1996) 10.2308/tar-9608042309. Künyeler `researcher` tarafından doğrulandı (2 Aralık 2026).
