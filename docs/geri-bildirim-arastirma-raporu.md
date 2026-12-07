# Kullanıcı geri bildirimi sonrası araştırma raporu

Tarih: 4 Aralık 2026 · Kod tabanı: `main` @ `85d6616` · Durum: **öneri; kod değişikliği yapılmadı**

Bu rapor iki girdiyi bağımsız olarak sınar: bir test katılımcısının yazılı incelemesi ve
ChatGPT'nin aynı geri bildirime dayanan teknik değerlendirmesi. Her iddia kaynak koda ve
yerel veritabanına karşı kontrol edildi.

Etiketler:
- **[Ölçüm]** Bu çalışmada yerel veritabanından (`backend/finsight.db`, salt okunur) veya `docs/olcumler/`'deki kayıtlı sonuçlardan okunmuş değer.
- **[Kod]** Kaynak kodda doğrulanmış davranış.
- **[Varsayım]** Kontrol edilmemiş ama makul kabul.
- **[Hipotez]** Deneyle sınanması gereken iddia.

Yatırım tavsiyesi değildir; skor bir derecelendirme modeli değildir.

---

## 0. Özet

1. **Risk değişimi bileşeni pratikte sabit bir cezadır.** Yerel 10 şirketin 8'inde bileşen 0 puan alıyor [Ölçüm]. Gösterge eklenen paragrafların mutlak sayısıdır; bölüm uzunluğuyla ölçeklenmez ve yön taşımaz [Kod]. Önerilen karar: risk değişimi skordan çıkarılır ve ayrı bir "metinsel risk görünümü" panelinde gösterilir (Model C).
2. **Tarihsel doğrulamanın ölçtüğü şey zaten B modelidir.** Backtest metin bileşenleri olmadan çalıştı (ağırlığın %85'i) [Kod, Ölçüm]. Ekranda gösterilen yedi bileşenli skor (A) doğrulanmadı. Toplamı B'ye çekmek, "doğrulanmamış yöntemi skora sokmak" değil, tersine skoru **doğrulanmış tanımına** yaklaştırmak demektir. Ayrıntı ve tek istisna (TTM) §2'de.
3. **ROA'dan üstünlük kanıtlanmadı. Bu zaten `docs/olcumler/README.md` §8'de açıkça yazıyor.**
   - Sonraki yıl zarar (O1): skor ROA'dan **daha kötü**, ΔAUC −0,059 [−0,094; −0,028].
   - Kârdan zarara geçiş (O1b) ve iflas (O3): fark sıfırı içeren aralıklarla belirsiz.

   Bu cümle korunmalı ve rapora aynen taşınmalı.
4. **"Güvenilirlik" kelimesi yanlış okunmaya açık.**
   - Kartın başlığı "Skor güvenilirliği", rozeti "Güvenilirlik: Yüksek". Bu ifadeler skorun *doğru* olduğu izlenimini veriyor.
   - "Güven aralığı değildir" açıklaması kodda var ama kapalı bir "Nasıl ölçüldü?" bölümünün içinde [Kod].
   - Sorun eksik açıklama değil, terim seçimi ve görünürlük.
5. **RAG'in "bulunamadı" cümlesi kapsamından büyük bir iddia kuruyor.**
   - "Bu bilgi işlenen raporlarda bulunamadı" deniyor.
   - Oysa yalnızca Item 1A (risk faktörleri) ve Item 7 / 10-Q Item 2 (MD&A) gömülüyor ve en ilgili `top_k` parça getiriliyor [Kod].

---

## 1. Risk değişimi bileşeni

### 1.1 Mevcut yöntem (kod)

- `backend/finsight/scoring.py`, `COMPONENTS`:
  - `risk_change` ağırlığı 5.
  - Tek göstergesi `("risk_added", …, "count", 15, 0)`.
  - `lin(x, 15, 0)`: 0 paragraf → 100 puan, ≥ 15 paragraf → 0 puan.
- `backend/finsight/analyze.py` (≈ satır 376–383): `risk_added`, son iki 10-K'nın risk bölümü karşılaştırmasındaki `added` sayısıdır.
- `backend/finsight/risk_diff.py`, `compare_risk_sections`:
  - TF-IDF (1–2 gram), açgözlü eşleştirme.
  - Benzerlik ≥ 0,90 "değişmedi"; 0,50–0,90 "değişti".
  - **< 0,50 olan eski paragraf "çıkarıldı", yeni paragraf "eklendi" sayılır.**
  - Modül belgesi eşiklerin "sentetik örneklerle ayarlandığını; gerçek 10-K çiftleriyle yeniden değerlendirilmesi gerektiğini" kendisi söylüyor.

### 1.2 Yerel veride ne yapıyor [Ölçüm]

| Şirket | Eklenen | Çıkarılan | Değişen | Değişmeyen | Yeni bölüm paragrafı | Eklenen payı | Bileşen puanı |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| MSFT | 25 | 8 | 25 | 52 | 102 | %25 | 0 |
| AAPL | 24 | 6 | 43 | 64 | 131 | %18 | 0 |
| NVDA | 33 | 21 | 33 | 149 | 215 | %15 | 0 |
| AMD | 17 | 17 | 28 | 135 | 180 | %9 | 0 |
| LLY | 14 | 5 | 35 | 35 | 84 | %17 | 6,7 |
| NFLX | 10 | 7 | 17 | 106 | 133 | %8 | 33,3 |
| COHR | 41 | 21 | 28 | 126 | 195 | %21 | 0 |
| INTC | 22 | 35 | 33 | 93 | 148 | %15 | 0 |
| WVE | 23 | 25 | 40 | 305 | 368 | %6 | 0 |
| PLTR | 30 | 38 | 76 | 428 | 534 | %6 | 0 |

Gözlemler:
- **Taban doygunluğu:** 10 şirketin 8'i 0 puanda. Bileşen bu örneklemde şirketleri ayırt etmiyor; büyük şirketlerin çoğuna sabit 5 puanlık ceza gibi davranıyor.
- **Ölçek sorunu:** PLTR'nin risk bölümünün yalnızca %6'sı yeni, MSFT'ninki %25. İkisi de 0 puan. Mutlak sayı, risk bölümü uzun olan şirketi cezalandırıyor. Dyer vd. (2017) 10-K'ların ve özellikle risk faktörlerinin yıllar içinde uzadığını gösteriyor; bu yüzden zamanla daha fazla şirket tabana yığılır [Hipotez].
- **Yön yok:** INTC'de çıkarılan paragraf (35) eklenenden (22) fazla, yine de 0. Eklenen bir paragraf "COVID riski azaldı" da diyebilir.
- **Ölçüm geçerliliği belirsiz:** Yeniden yazılmış veya bölünmüş/birleştirilmiş paragraf 0,50 altında kalırsa "1 çıkarıldı + 1 eklendi" olur. Ekrandaki "eklendi" sayısının ne kadarının gerçekten yeni risk konusu olduğu bilinmiyor; insan etiketiyle ölçülmedi [Hipotez, bkz. Deney E5].

**Katılımcı ve ChatGPT bu noktada haklı.** Bileşen riskin yönünü ve önemini temsil etmiyor. Bu örneklemde neredeyse sabit olduğu için bilgi de taşımıyor.

### 1.3 Alternatif yöntemler (literatür)

| Kod | Yöntem | Yön? | Önem? | Uzunluğa dayanıklı? | Not |
| --- | --- | --- | --- | --- | --- |
| R0 | Mutlak eklenen sayısı (mevcut) | Hayır | Hayır | Hayır | Doygun |
| R1 | Oran: eklenen / yeni bölüm, (eklenen + çıkarılan) / toplam | Hayır | Hayır | Evet | Ucuz; yine yön yok |
| R2 | Bölüm benzerliği (ardışık 10-K risk bölümlerinin kosinüs benzerliği) | Hayır | Kısmen | Evet | Cohen vd. (2020) "Lazy Prices": metin değişikliğinin sonraki temel göstergelerle ilişkili olduğunu raporlar |
| R3 | Eklenen ile çıkarılan paragrafların olumsuzluk farkı (FinBERT veya Loughran–McDonald sözlüğü; Loughran ve McDonald, 2011) | **Evet** | Kısmen | Evet | Altyapı var (`sentiment.py`); ton ≠ risk uyarısı geçerli |
| R4 | Konu sınıflandırma: eklenen paragrafların risk türüne atanması (siber, düzenleme, tedarik, dava, likidite, makro…) | Kısmen | **Evet** | Evet | Campbell vd. (2014) ve Bao ve Datta (2014) risk türlerini metinden ayırır. Gömme altyapısı var |
| R5 | Özgüllük / kalıp metin filtresi | Hayır | **Evet** | Evet | Hope vd. (2016): özgül risk açıklamalarının bilgi değeri. Kalıp (boilerplate) eklemeleri ayıklar |
| R6 | LLM ile önem ve yön etiketi (kaynak paragrafa atıflı) | Evet | Evet | Evet | Tekrarlanabilirlik, maliyet ve hata payı; insan etiketli ölçüm şart |

Literatürün ana mesajı:
- Risk faktörü metni bilgi taşır (Campbell vd., 2014); 10-K metni (MD&A) sonraki oynaklığı öngörmeye katkı sağlar (Kogan vd., 2009).
- Değişimin kendisi bir sinyaldir (Cohen vd., 2020).
- Ama bu kanıt ağırlıkla **piyasa** sonuçlarına (getiri, oynaklık) dayanır. FinSight'ın amacı finansal dayanıklılık; aynı ilişkinin bizim sonuçlarımızda (O1/O1b/O3) var olduğu ayrıca gösterilmeli.

### 1.4 Önerilen tasarım: risk değişimi skordan çıkar, "Metinsel risk görünümü" olur

- **Skor:** `risk_change` bileşeni toplamdan çıkar (Model B/C, §2).
- **Risk değişimi sekmesi ve özetteki panel.** Ölçüm katmanı (puan yok, yalnızca betimleme):
  - R1 oranları: "Risk bölümünün %18'i yeni, %5'i çıkarıldı, %33'ü değişti."
  - R2 bölüm benzerliği (0–1), şirketin kendi geçmiş yıllarıyla kıyas.
  - "En farklı yeni paragraflar": eski bölümdeki en yakın paragrafa benzerliği en düşük olanlar, olumsuzluk puanıyla birlikte (R3). Her biri kaynak paragrafa bağlı (NFR-06).
  - İsteğe bağlı Türkçe özet: LLM ile, paragrafa atıflı; "özet, kaynak İngilizce paragraftır" uyarısıyla (FR-10 kaynak kuralı aynen).
- **Doğrulamadan önce skora geri girmez.** R2–R4'ten biri E4'te, finansal skorun üstüne artımlı bilgi taşıdığını gösterirse yeni bir yöntem sürümü olarak tartışılır.
- **Mevcut skor değişmez** (kullanıcı kuralı). Bu tasarım ancak onayla, yeni `method_version` altında uygulanır. Eski kayıtlar olduğu gibi gösterilir; `compute_score` bu kuralı zaten uyguluyor.

İlgili dosyalar:
- `scoring.py`: `COMPONENTS`, `_build_component` risk dalı
- `analyze.py`: `compute_text_signals` ve risk sinyalleri
- `risk_diff.py`: `compare_risk_sections`
- `views.py` ve risk uç noktası
- `frontend/src/pages/company/` altındaki risk sekmesi
- `docs/api-contract.md`

---

## 2. Finansal skor ile metinsel sinyallerin ayrılması

### 2.1 Yerel veride üç modelin farkı [Ölçüm]

B = mevcut bileşen puanlarından, metin bileşenleri çıkarılıp `compute_score`'un kendi yeniden oranlama kuralıyla hesaplandı (Σ ağırlık × puan / Σ kullanılan ağırlık).

| Şirket | A: 7 bileşen | Bant A | Metin tonu | Risk değ. | B: yalnız finansal | Bant B | B − A |
| --- | ---: | --- | ---: | ---: | ---: | --- | ---: |
| PLTR | 93,7 | Güçlü | 92,3 | 0 | 99,4 | Güçlü | +5,7 |
| NVDA | 89,8 | Güçlü | 79,5 | 0 | 96,3 | Güçlü | +6,5 |
| AMD | 84,2 | Güçlü | 79,3 | 0 | 89,8 | Güçlü | +5,6 |
| MSFT | 82,7 | Güçlü | 77,0 | 0 | 88,2 | Güçlü | +5,5 |
| NFLX | 78,7 | Güçlü | 89,8 | 33,3 | 80,0 | Güçlü | +1,3 |
| LLY | 68,0 | Dengeli | 57,7 | 6,7 | 72,9 | Dengeli | +4,9 |
| AAPL | 66,8 | Dengeli | 79,3 | 0 | 69,2 | Dengeli | +2,4 |
| COHR | 61,6 | Dengeli | 78,2 | 0 | 63,3 | Dengeli | +1,7 |
| INTC | 51,2 | İzlenmeli | 65,5 | 0 | 52,5 | İzlenmeli | +1,3 |
| WVE | 44,0 | Zayıf | 89,5 | 0 | 41,2 | Zayıf | −2,8 |

Gözlemler (10 şirket; genelleme yapılamaz):
- Bu örneklemde **hiçbir bant değişmiyor**. A ile B arasındaki fark ağırlıkla risk bileşeninin sabit cezasından geliyor.
- Metin tonu 57,7–92,3 aralığında ve 10 şirketin 8'i 77–92 arasında, yani sıkışık. Zayıf finansallı WVE'nin tonu (89,5) toplamı yukarı çekiyor. Ton, finansal zayıflığı dengeleyen bir sinyal olarak çalışıyor olabilir; bunun doğru mu yanlış mı olduğu ölçülmedi [Hipotez].

### 2.2 Karşılaştırma

| | A: mevcut 7 bileşen | B: yalnız finansal | C: finansal skor + bağımsız metinsel risk görünümü |
| --- | --- | --- | --- |
| Bilimsel geçerlilik | Toplamın %15'i doğrulanmadı. Backtest'in ölçtüğü nesne A değil | Backtest'in ölçtüğü nesne bu (yıllık dayanakta). Yakınsak geçerlilik ve AUC sonuçları doğrudan bu skora ait | B ile aynı. Metin tarafı ayrıca ve ayrı ölçütlerle doğrulanabilir |
| Açıklanabilirlik | Farklı türden sinyaller (oranlar ve dil modeli çıktısı) tek sayıda karışıyor | Her bileşen bir finansal tablodan izlenebilir | En açık: "sayılar ne diyor" ile "metin ne diyor" ayrı ayrı okunur |
| Avantaj | Tek sayı. Tasarım belgesindeki FR-11 tanımına birebir uygun | Basit, doğrulanmış, sektör dışı varsayımı daha az | Doğrulanmış toplam korunur; metin bilgisi kaybolmaz ve kendi belirsizliğiyle sunulur |
| Sınırlılık | Doygun risk bileşeni sabit ceza gibi; ton sıkışık; doğrulanmamış kısım skoru bant sınırında değiştirebilir | Metin bilgisi tamamen kaybolur; risk sekmesi skorla ilişkisiz kalır | Kullanıcı iki şeye bakmak zorunda. Tasarım belgesinden (FR-11) sapma olarak raporlanmalı. Arayüz ve sözleşme işi gerekir |
| Ölçülen ayırt edicilik | Yok | O1 0,824 · O1b 0,645 · O3 0,775 (ana evren, yıllık, metin hariç) | Toplam için B ile aynı. Metin paneli için henüz yok |

**Öneri: C.**

Gerekçe: Ekrandaki toplam, ölçülmüş ayırt ediciliği olan tanıma eşitlenir. Metin sinyalleri silinmez; doğrulanana kadar puana girmeden betimleyici olarak sunulur.

Bu değişiklik "doğrulanmamış yeni bir yöntem" değildir; doğrulanan tanıma dönüştür. Tek eksik nokta şu: backtest **yıllık** dayanakta, üretim ise **TTM** dayanakta (v2.2) çalışıyor. Bu yüzden önce E3 (TTM doğrulaması) yapılmalı; ya da arayüzde "doğrulama yıllık veriyle yapıldı" notu kalmalı.

Bir not daha: doğrulama planı `method_version v2.1` diyor, üretim v2.2. v2.2'nin değişikliği (pay ve paydanın farklı dönemden gelmesi yasağı) yalnızca TTM yolunu etkiliyor. Yıllık backtest sonuçlarının v2.2'ye taşındığı [Varsayım]; E3 bunu da kapsar.

Uygulama çerçevesi (onayla):
- yeni `METHOD_VERSION` ve ağırlık sürümü
- `COMPONENTS`'tan iki metin bileşeninin çıkması (ağırlıklar 25/20/15/15/10 → toplam 85, oranlanmış)
- `api-contract.md`'de skor şekli ve yeni `text_view` alanı
- `ReliabilityCard`'ın Monte Carlo'su yeni bileşen listesiyle
- `bench_score` / `reliability` testleri
- tasarım belgesine "sapma" notu

Mevcut backtest JSON'ları değişmez.

---

## 3. Skor kararlılığı terminolojisi

### 3.1 Bulgular [Kod]

- `reliability.py`:
  - Modül belgesi ve `_explanation` "Bu aralık istatistiksel güven aralığı değildir" diyor. Doğru.
  - `level()` üç şeyi birleştiriyor: bant kararlılığı, kapsam (coverage) ve uyarı şiddeti. Çıkan "Yüksek / Orta / Düşük" etiketi yalnızca Monte Carlo sonucu değil.
- `ReliabilityCard.tsx` ve `i18n.ts`:
  - Kart başlığı `rel.title` "Skor güvenilirliği".
  - Rozet `rel.level` "Güvenilirlik: Yüksek".
  - Aralığın yanındaki not `rel.intervalNote` "yöntem belirsizliği aralığı (%90)". "%90" tek başına güven düzeyi gibi okunuyor.
  - Güven aralığı olmadığını söyleyen `rel.howNot` yalnızca "Nasıl ölçüldü?" açılınca görünüyor.
  - `rel.noCaveats` "Yanıltıcı olabilecek koşul saptanmadı." Kontrol edilen 11 koşul (`caveats()`'teki kodlar) hiçbir yerde listelenmiyor:
    - `financial_sector`, `low_coverage`, `negative_equity_profitable`
    - `nonoperating_gain`, `nonoperating_loss`, `high_accruals`
    - `small_revenue_base`, `large_asset_change`
    - `fallback_tone_model`, `restated_data`, `near_band_edge`

Katılımcının eleştirisi doğru. ChatGPT'nin "nasıl hesaplandığı açık olmalı" tespiti ise kısmen doğru: hesap açıklanmış, ama görünür değil ve terimler yanıltıcı.

### 3.2 Önerilen ifadeler (TR / EN)

| Anahtar | Şimdi | Öneri (TR) | Öneri (EN) |
| --- | --- | --- | --- |
| `rel.title` | Skor güvenilirliği | Skorun yöntem seçimine duyarlılığı | Sensitivity to method choices |
| `rel.lead` | Ağırlık ve eşik seçimi değişseydi… | Ağırlıklar ve eşikler farklı seçilseydi skor ne kadar değişirdi? Skorun doğru olma olasılığını göstermez. | How much would the score change under other weights and thresholds? This is not the probability that the score is correct. |
| `rel.level` | Güvenilirlik | Kararlılık ve kapsam | Stability and coverage |
| `rel.interval` | Skor aralığı | Duyarlılık aralığı | Sensitivity range |
| `rel.intervalNote` | yöntem belirsizliği aralığı (%90) | 1.000 alternatif ağırlık / eşik seçiminin %90'ı bu aralıkta; güven aralığı değildir | 90% of 1,000 alternative weight/threshold choices fall here; not a confidence interval |
| `rel.stabilityNote` | örnekte '{band}' bandında | alternatif seçimlerde bant '{band}' olarak kaldı | of alternative choices kept the '{band}' band |
| `rel.caveats` | Yanıltıcı olabilecek koşullar | Tanımlı uyarı kontrolleri | Defined warning checks |
| `rel.noCaveats` | Yanıltıcı olabilecek koşul saptanmadı. | Tanımlı {n} kontrolün hiçbiri tetiklenmedi. Bu, skorun yanıltıcı olamayacağı anlamına gelmez; sektör, değerleme ve iş modeli farkları kontrol edilmez. [Kontrol listesini göster] | None of the {n} defined checks was triggered. This does not mean the score cannot mislead; sector, valuation and business-model differences are not checked. [Show checks] |
| `rel.howNot` | (kapalı bölümde) | Kartın üstüne, her zaman görünür kısa satır olarak taşınır | Same |

Ek öneriler:
- Kontrol listesi: 11 kodun her biri tek satırlık tanımla, açılır listede gösterilir. Tetiklenenler işaretli olur. Liste sunucudan gelirse (`checks: [{code, triggered}]`) sözleşmeye eklenir; gelmezse arayüzde sabit tutulur, ama o zaman iki yerde bakım gerekir.
- `level` adının değişmesi API'yi kırmaz: yalnızca gösterim metni değişir.
- Sunucudaki `_explanation` metni de "güven aralığı değildir" cümlesini öne alacak biçimde güncellenmeli.
- `backend/tests/test_i18n_server_texts.py` sunucu metinlerinin `i18n.ts`'te karşılığını arar. Metin değişirse iki taraf birlikte güncellenmeli.

---

## 4. Finansal doğrulama

### 4.1 Korunacaklar

- `docs/olcumler/README.md` §8, `dogrulama-plani.md` ve `dogrulama-*.json` dosyaları olduğu gibi kalır. Yeni deneyler **yeni dosyalara** yazılır.
- Açık cümle (zaten §8'de var, rapora aynen girmeli): **"FinSight finansal skoru tek başına ROA'dan üstün değildir.** Sonraki yıl zararında ROA daha iyi ayırt ediyor (ΔAUC −0,059 [−0,094; −0,028]). Kârdan zarara geçiş (+0,046 [−0,051; 0,138]) ve iflasta (+0,070 [−0,008; 0,164]) fark kanıtlanmadı."
- Z″'ye karşı O1b'deki +0,106 [0,009; 0,189] keşifseldir: altı karşılaştırma için düzeltme yapılmadı. "Altman'dan üstün" diye sunulmamalı.

### 4.2 Bilinen boşluklar [Kod / Ölçüm]

1. Evren seçimi PIT değil: `has_base_xbrl` tarih süzgeci yok ve güncel SIC kullanılıyor (§8 sınırlılıklar).
2. Backtest yıllık dayanakta; üretimdeki TTM yolu (v2.2) hiç sınanmadı.
3. Metin bileşenleri ölçülmedi.
4. Ana evren mikro ölçekli şirket ağırlıklı: firma-yıllarının %46'sı "Zayıf". AAPL veya MSFT gibi büyük şirketlere genelleme zayıf.
5. Bağımsız (tutulmuş) test örneklemi yok. Ağırlıklar bu veriyle ayarlanmadı, yani klasik aşırı öğrenme yok. Ama yöntemin genel tasarımı ve eşikleri yazarın yargısıdır; ikinci bir örneklem genellenebilirliği sınar.

### 4.3 Deney planı

Her deney için ön kayıt dosyası sonuç açılmadan yazılır (`dogrulama-plani.md` ile aynı biçim: sapmalar bölümü, sabit tohum, `--data-date`).

| No | Deney | Soru | Yöntem | Başarı / karar ölçütü | Maliyet |
| --- | --- | --- | --- | --- | --- |
| E3 | **TTM doğrulaması** | Üretimdeki TTM skoru, backtest'teki yıllık skorla tutarlı mı? | (a) Özdeşlik testi: dördüncü çeyrekte kurulan TTM = 10-K yıllık değeri (gelir, net kâr, faaliyet nakit akışı), mevcut evrende tolerans ±%0,5. (b) Mevcut 150 şirkette her 10-Q başvuru tarihinde PIT TTM skoru; yıllık skorla Spearman ve bant uyumu. (c) Sonraki dört çeyrekte zarar için AUC | (a) ≥ %98 uyum; uyumsuzluklar listelenir. (b), (c) betimsel | Düşük–orta: `pit.py` ve `build_dynamic` hazır; ek SEC çağrısı yok (companyfacts önbellekte) [Varsayım] |
| E2 | **Bağımsız örneklem ve büyük şirket alt örneği** | Sonuçlar yeni bir örneklemde ve büyük şirketlerde tekrarlanıyor mu? | Yeni tohum, yeni başlangıç yılı (U2019: FY2019–FY2023 gözlemleri), ayrıca başlangıç geliri ≥ 1 milyar USD olan şirketlerden tabakalı ikinci örnek. Ölçütler §8'le aynı | Önceden yazılır: O1 ve O3 AUC'nin %95 aralığı 0,5'in üstünde mi; ΔAUC (FinSight − ROA) işareti tekrarlanıyor mu | Orta: yeni companyfacts indirmesi |
| E1 | **PIT evren seçimi** | Evren girişindeki sızıntı sonuçları ne kadar etkiliyor? | Evren süzgeci yalnızca `filed ≤ t0` olan XBRL kayıtlarıyla. SIC, 2016 10-K başvurusunun başlık (header) bilgisinden; EDGAR başvuru başlığının o tarihteki SIC'i taşıdığı [Varsayım, `researcher` ile doğrulanmalı]. E2 ile birlikte yapılabilir | Mevcut evrenle aynı tohumda giriş farkı ve AUC farkı raporlanır | Orta |
| E5 | **Risk karşılaştırmasının ölçüm geçerliliği** | "Eklendi" etiketi gerçekten yeni risk konusu mu? | 10 şirket × 1 yıl çifti; "eklendi / değişti" paragraflarından ~200 tanesi insan tarafından etiketlenir (yeni konu / yeniden yazım / bölme-birleştirme / kalıp metin). Mümkünse iki etiketleyici, Cohen κ | "Eklendi"nin kesinliği (precision); eşik değiştirilecekse etiket setinin yarısında ayarlanıp diğer yarısında ölçülür | Orta, el emeği |
| E4 | **Metin sinyallerinin dışsal geçerliliği** | Ton veya risk değişimi (R1–R4) finansal skora artımlı bilgi katıyor mu? | Mevcut evrenden ~50 şirket × 3–4 yıl; 10-K risk ve MD&A metinleri PIT indirilir. FinBERT tonu ve R1–R3 hesaplanır. O1b ve O3 için finansal skor + metin sinyali, finansal skora karşı: ΔAUC (eşleşmiş bootstrap) ve lojistik regresyonda sinyal katsayısı | Ön kayıtlı tek birincil karşılaştırma (ör. O1b, R2). Aralık sıfırı içeriyorsa "artımlı bilgi gösterilemedi" | Yüksek: belge indirme + CPU'da FinBERT; olay sayısı küçük, güç düşük |
| E6 | **İstatistiksel güç notu** | O3 farklarını görmek için kaç olay gerekir? | Mevcut bootstrap dağılımından: 16 olaylı şirkette ΔAUC aralığı ≈ ±0,08. ~0,05'lik farkı ayırt etmek için olaylı şirket sayısının yaklaşık üç katı gerekir [Hipotez: ölçeklemeyle kaba tahmin] | Rapora sınırlılık olarak girer; E2'nin örneklem büyüklüğünü belirler | Düşük |

Önerilen sıra: **E3 → E6 → E2 + E1 → E5 → E4.**
- E3, Model C'nin tek açık koşulu.
- E5, E4'ten önce gelir: ölçüm geçerli değilse dışsal geçerlilik testi anlamsızdır.

---

## 5. Finansal bağlam ve anomali analizi

### 5.1 Mevcut durum [Kod]

- `reliability.caveats` içinde `negative_equity_profitable` var: özkaynak ≤ 0, kâr ve faaliyet nakit akışı pozitifse "hisse geri alımı / temettü birikiminden kaynaklanıyor olabilir" uyarısı çıkıyor.
- AAPL'nin özkaynağı pozitif (düşük ama sıfırın üstünde), bu yüzden uyarı **tetiklenmiyor**. Kaldıraç bileşeni 22,6 (borç / özkaynak ile yükümlülük / varlık eşiklerinden) bağlamsız görünüyor.
- Borç ödeme kapasitesi göstergeleri (faiz karşılama, borç / faaliyet nakit akışı) skor da uyarılar da kullanmıyor. `xbrl.METRICS`'te faiz gideri ve geri alım etiketleri yok [Varsayım: `METRICS` ayrıntılı kontrol edilmeli].

### 5.2 Önerilen bağlam katmanı (skoru değiştirmez)

Yeni XBRL kalemleri (yalnız okunur; eksikse "eksik veri sıfır değildir" kuralı):
- `PaymentsForRepurchaseOfCommonStock` (hisse geri alımı)
- `PaymentsOfDividends` (temettü)
- `InterestExpense` (faiz gideri)
- `LongTermDebt` (uzun vadeli borç; backtest'te zaten okunuyor)
- `DepreciationDepletionAndAmortization` (amortisman)

Türetilen bağlam göstergeleri:

| Gösterge | Tanım | Neden |
| --- | --- | --- |
| Hissedar dağıtımı / özkaynak | (son 3 yıl geri alım + temettü) / dönem sonu özkaynak | Düşük özkaynağın kaynağını gösterir |
| Faiz karşılama | faaliyet kârı / faiz gideri | Borç yükünü taşıma kapasitesi |
| Borç / faaliyet nakit akışı | toplam borç / faaliyet nakit akışı (yıl) | Borcun nakitle kaç yılda ödenebileceği |
| Faaliyet nakit akışı / kısa vadeli yükümlülük | | Düşük cari oranın nakit akışıyla karşılanıp karşılanmadığı |

Yeni uyarı önerisi `capital_return_low_equity` (şiddet: bilgi). Koşul: özkaynak / varlık düşük **ve** son 3 yıl hissedar dağıtımı özkaynağın belirli bir katı **ve** faiz karşılama yüksek. Mesaj: "Düşük özkaynak, hisse geri alımı ve temettü politikasından kaynaklanıyor olabilir; kaldıraç göstergeleri bu durumda borç ödeme güçlüğü anlamına gelmeyebilir."

Kurallar:
- **Eşikler Apple'a bakılarak seçilmez.** Literatürden veya mevcut evrenin dağılımından (ör. E2 kayıtlarında yüzdelikler) seçilir ve AAPL sonucu görülmeden ön kayda yazılır.
- Kaldıraç eşikleri (`COMPONENTS` içindeki 3,0 / 0,5 ve 0,9 / 0,3) değişmez.
- Bağlam göstergelerinin skora girmesi ayrı bir deney gerektirir: E2 evreninde "kaldıraç + faiz karşılama" ile "yalnız kaldıraç" karşılaştırılır.

İlgili dosyalar:
- `xbrl.py` (`METRICS`, yeni kalemler)
- `ratios.py` (`RATIO_DEFS`'e yalnız gösterim amaçlı oranlar ya da ayrı bir bağlam fonksiyonu)
- `reliability.py` (`caveats`)
- `ReliabilityCard.tsx` (`EVIDENCE` anahtarları)
- `api-contract.md`

---

## 6. Kullanıcı deneyimi

### 6.1 İş ilerlemesi [Kod]

- `jobs.py` serbest metinli `step` ve 0–1 arası `progress` gönderiyor:
  - "SEC verisi çekiliyor" 0,02
  - "Finansal veriler kaydediliyor" 0,15
  - analiz adımları (`run_analysis_for_company`'deki `report(...)`: "Modeller yükleniyor", "Belge indiriliyor (…)", "Bölümler ve duygu analizi (…)", "Gömme (…)", "Risk karşılaştırması", "Skor hesaplanıyor")
- `IngestPanel.tsx` bir çubuk ve bu metni gösteriyor. Altyapı var; eksik olan sabit bir aşama listesi.

Öneri (altyapıyı yeniden yazmadan):
1. **Tercih edilen:** İş yanıtına eklemeli bir `stage` alanı: `sec_fetch | financials | documents | text_analysis | risk | score | done`. `update()` çağrılarına anahtar eklenir; `step` metni aynen kalır. Sözleşmeye geriye uyumlu eklenir.
2. **Sunucuya dokunmadan:** Arayüz `progress` aralıklarından aşama çıkarır (< 0,15 SEC, < 0,2 finansallar, 0,2–0,85 belgeler ve metin, 0,85 risk, ≥ 0,9 skor). Kırılgandır ve aralıklar değişirse sessizce bozulur. EN çevirisi de serbest metne bağlı kalır.

Arayüzde beş adımlı dikey liste: tamamlanan ✓, süren adımın yanında `step` metni ("Belge indiriliyor (10-K 2025)"). "Yeni şirket birkaç dakika sürebilir" yerine adım adım süre ipucu verilir. `docs/olcumler` §2 MSFT süreleri buna dayanak olur.

### 6.2 Üç tarihin ayrıştırılması [Kod]

Bugün ekranda üç ayrı kaynaktan üç tarih var:

| Tarih | Kaynak | Şu an nerede |
| --- | --- | --- |
| Finansal dönem (skorun verisi) | `score.as_of_period` / `data_through`, `as_of_filing.{form, filing_date}` | Skor açıklama metninin içinde ("Veri dayanağı: …") |
| Analiz tarihi | `filing.analyzed_at`, skor `created_at` | Dağınık |
| SEC'teki son başvuru | Ana sayfa `last_filing_date` (8-K dahil); `Freshness` | Ana sayfa listesi ve "SEC durumu" |

`refresh.py` yalnızca 10-K ve 10-Q'yu "eskitme" sayıyor; 8-K listeleniyor ama eskitmiyor [Kod]. Yani "SEC ile güncel" ifadesinin gerçek anlamı "analiz edilenden yeni 10-K/10-Q yok". Katılımcının gördüğü 9 Kasım büyük ihtimalle bir 8-K [Varsayım].

Öneri:
- Skor kartının en üstünde sabit bir "Tarihler" satırı: **Finansal dönem:** 26.09.2026'da biten mali yıl (10-K, başvuru tarihi …) · **Analiz:** 02.12.2026 · **SEC'teki son başvuru:** 8-K, 09.11.2026 (skoru etkilemez).
- "SEC ile güncel" → "Yeni 10-K/10-Q yok" ve açıklama: "8-K'lar skoru etkilemez."
- Ana sayfa listesinde "Son başvuru" sütunu → "Son periyodik rapor (10-K/10-Q)". 8-K ayrı bir ikonla gösterilir ya da hiç gösterilmez.
- Ana sayfa "Analiz edilen şirketler": durum sütunu ekle ("Tamam" / "Skor yok: neden" / "Kuyrukta"). ANT satırı bu durumun örneği.

### 6.3 RAG'in "raporda yok" iddiası [Kod]

- `rag.py`: `NOT_FOUND_ANSWER = "Bu bilgi işlenen raporlarda bulunamadı."`; sistem isteminin 4. kuralı aynı cümleyi zorunlu kılıyor.
- Gerçek kapsam:
  - Yalnızca `text_extract.SECTION_TITLES` bölümleri (Item 1A, Item 7 / 10-Q Item 2) parçalanıp gömülüyor.
  - Soruya en yakın `top_k` parça getiriliyor; eşik altındaysa LLM hiç çağrılmıyor.
  - Finansal tablo dipnotları (Item 8), hukuki süreçler (Item 3) ve yönetici ücretleri hiç indekslenmiyor.
- **Katılıyorum:** Cümle "raporun tamamında yok" diye okunuyor ve bu doğru değil.

Öneri:
1. Sabit cümle: "Bu bilgi, soruya en yakın bulunan pasajlarda (Risk Faktörleri ve MD&A bölümleri) yer almıyor. Raporun diğer bölümlerinde olmadığı anlamına gelmez." (EN karşılığıyla.)
2. Arayüzde cevap kutusunun altında: "Aranan bölümler: Risk Faktörleri, MD&A · Aranan belgeler: 10-K 2025, 10-Q Q3 2026".
3. LLM'in kendi sözleriyle yazdığı genelleyici yokluk iddiaları ("raporda bahsedilmiyor", "the filing does not mention") son işlemde kapsamlı cümleyle değiştirilir. Yeni bir `_ABSENCE_CLAIM` kalıbı, mevcut `_NOT_FOUND_PARAPHRASE` mantığının yanında çalışır.
4. Dikkat: `_starts_with_not_found`, `_NOT_FOUND_SENTENCE` ve M-03 C3 düzeltmesi sabit cümleye bağlı. Cümle değişirse:
   - bu kalıplar,
   - `tests/test_rag*.py`,
   - `i18n.ts` karşılığı,
   - M-03 ölçümünün sınıflandırma kuralı

   birlikte güncellenmeli. M-03 sonuçları eski cümleyle kaydedildi; yeniden ölçüm "sapma" olarak not edilir.

---

## 7. ChatGPT değerlendirmesiyle katılmadığım veya düzelttiğim noktalar

| İddia (katılımcı / ChatGPT) | Değerlendirme |
| --- | --- |
| "Skorun tarihsel olarak doğrulanması en önemli eksik" (katılımcı) | Kısmen yanlış: doğrulama yapıldı (§8, 887 firma-yılı). Katılımcı bunu ekranda göremedi; asıl sorun **görünürlük**. Skor kartında "Bu skor nasıl test edildi?" bağlantısı ve kısa özet (AUC, ROA karşılaştırması) olmalı |
| "Eksik XBRL kalemlerinde nedeni belirtmek" | Zaten var: oranlar `None` + `reason`, skorda `basis_notes` ve "hesaplanamadı (neden)" [Kod]. Görünürlük iyileştirilebilir, yapı eksik değil |
| "Skor bileşenlerini yatay katkı grafiğiyle göstermek" | Kısmen var: `OverviewTab.tsx` `Anatomy` ağırlık şeridi. Eksik olan **kaybedilen puan** görünümü: her bileşen için ağırlık × (100 − puan) / 100. "Puanı en çok düşüren: kaldıraç (−15,5)" doğrudan cevap verir |
| "MD&A tonu ile risk tonu ayrı tutulmalı" | Ayrılar: skor MD&A tonunu kullanıyor, yalnızca MD&A yoksa risk tonuna düşüyor (farklı eşiklerle) [Kod]. Asıl eksik, ton modelinin finansal metinde **doğruluğunun** ölçülmemiş olması. `bench_sentiment` FinBERT ile sözlük modelinin uyumunu ölçüyor, doğruluğunu değil |
| "Güvenilirlik aralığının nasıl hesaplandığı açık değil" | Hesap açık ve deterministik (1.000 örnek, tohum, ±5 ağırlık, ±%20 eşik). Sorun terim ve görünürlük (§3) |
| "Popüler şirketler için önbellek ve kuyruk" | Altyapı var (SEC disk önbelleği, `view_cache`, iş kuyruğu, `FINSIGHT_MAX_QUEUED_JOBS`). Space'te bekleme asıl olarak CPU'da FinBERT'ten kaynaklanıyor [Varsayım]. Öneri: önbellek değil, §6.1 aşama göstergesi |
| "Sektör medyanı sunmak" | Doğru ama pahalı. Anlamlı sektör dağılımı için çok sayıda güncel şirket gerekir. E2 kayıtlarından SIC bölümü bazında yüzdelik çıkarılabilir, ama veri eski (FY2016–2023) ve mikro ölçekli şirket ağırlıklı. Önce "skor sektörler arası karşılaştırılabilir değildir" uyarısı, sonra veri |
| "ROA'dan üstün olduğumuz kanıtlanmamışsa açıkça belirt" | Katılıyorum; zaten belirtilmiş (§8 "Sonuç" 2. madde). Ek öneri: bu cümle arayüzdeki "Nasıl test edildi?" özetine de girmeli |

---

## 8. Önceliklendirilmiş yol haritası

| Öncelik | İş | Yöntem değişikliği? | Doğrulama gereği | Büyüklük |
| --- | --- | --- | --- | --- |
| P0 | §3 terminoloji, kontrol listesi, `howNot`'un görünür olması | Hayır | Ekran görüntüsü, i18n testi | Küçük |
| P0 | §6.3 RAG kapsamlı "bulunamadı" + aranan bölümler | Hayır (metin) | RAG testleri, M-03 alt kümesi tekrar | Küçük–orta |
| P0 | §6.2 üç tarih + "SEC ile güncel" tanımı + ana sayfa durum sütunu | Hayır | Ekran görüntüsü | Küçük |
| P0 | Risk bileşeni açıklaması ("24 ≥ 15 → 0 puan; bu gösterge yön taşımaz") ve "kaybedilen puan" görünümü | Hayır | Ekran görüntüsü | Küçük |
| P1 | E3 TTM doğrulaması (ön kayıtla) | Hayır | Kendisi doğrulama | Orta |
| P1 | Model C: toplam = finansal skor; metinsel risk görünümü paneli (R1 + R2 + en farklı paragraflar) | **Evet** (yeni sürüm) | E3 sonucu + 2 bağımsız inceleme (CLAUDE.md: finansal hesap) | Orta–büyük |
| P1 | §6.1 aşama göstergesi (`stage` alanı) | Hayır | API testi + ekran | Küçük |
| P2 | §5 bağlam katmanı (yeni XBRL kalemleri + `capital_return_low_equity` uyarısı) | Hayır (skor aynı) | Eşikler ön kayıtla; testler | Orta |
| P2 | E2 + E1 bağımsız ve PIT evren | Hayır | — | Orta–büyük |
| P3 | E5 risk etiketleme → E4 metin geçerliliği | Belki (sonuca bağlı) | — | Büyük |
| P3 | Türkçe risk özeti (LLM, atıflı) | Hayır | Kaynak gösterme testleri | Orta |

**Karar bekleyen sorular (kullanıcı):**
1. Model C'ye geçilsin mi? Geçilirse E3'ten önce mi ("doğrulama yıllık veriyle yapıldı" notuyla), sonra mı?
2. P0 grubu tek bir sürüm olarak Hugging Face Space'e mi yüklensin (ikinci test turu)?
3. E4 ve E5 (el emeği ve hesaplama maliyeti yüksek) bitirme kapsamında mı, "gelecek çalışma" mı?

---

## Kaynaklar

Künyeler 7 Aralık 2026'da Crossref, ACL Anthology ve RePEc üzerinden doğrulandı.

- Bao, Y., & Datta, A. (2014). Simultaneously discovering and quantifying risk types from textual risk disclosures. *Management Science, 60*(6), 1371–1391. https://doi.org/10.1287/mnsc.2014.1930
- Campbell, J. L., Chen, H., Dhaliwal, D. S., Lu, H.-M., & Steele, L. B. (2014). The information content of mandatory risk factor disclosures in corporate filings. *Review of Accounting Studies, 19*(1), 396–455. https://doi.org/10.1007/s11142-013-9258-3
- Cohen, L., Malloy, C., & Nguyen, Q. (2020). Lazy prices. *The Journal of Finance, 75*(3), 1371–1415. https://doi.org/10.1111/jofi.12885
- Dyer, T., Lang, M., & Stice-Lawrence, L. (2017). The evolution of 10-K textual disclosure: Evidence from Latent Dirichlet Allocation. *Journal of Accounting and Economics, 64*(2–3), 221–245. https://doi.org/10.1016/j.jacceco.2017.07.002
- Hope, O.-K., Hu, D., & Lu, H. (2016). The benefits of specific risk-factor disclosures. *Review of Accounting Studies, 21*(4), 1005–1045. https://doi.org/10.1007/s11142-016-9371-1
- Kogan, S., Levin, D., Routledge, B. R., Sagi, J. S., & Smith, N. A. (2009). Predicting risk from financial reports with regression. In *Proceedings of Human Language Technologies: The 2009 Annual Conference of the North American Chapter of the Association for Computational Linguistics* (pp. 272–280). Association for Computational Linguistics. https://aclanthology.org/N09-1031/
- Loughran, T., & McDonald, B. (2011). When is a liability not a liability? Textual analysis, dictionaries, and 10-Ks. *The Journal of Finance, 66*(1), 35–65. https://doi.org/10.1111/j.1540-6261.2010.01625.x
- Altman (1968), Piotroski (2000) ve Sloan (1996) için: `docs/dogrulama-plani.md` (doğrulanmış künyeler).
