# 4. rapor ölçümleri (30 Kasım 2026)

Ortam: ASUS X515JF, Windows 11, Python 3.12.2, CPU (GPU kullanılmadı), SQLite
(`backend/finsight.db`). Modeller: FinBERT (`ProsusAI/finbert`) ve çok dilli MiniLM
(`paraphrase-multilingual-MiniLM-L12-v2`). LLM kapalı, soru-cevap çıkarımsal modda.
Kod sürümü: `fix/p0-dogruluk` dalı (`5eb2b8e`). Ham çıktılar bu klasördeki JSON dosyalarıdır.

## 1. Fonksiyonel testler ve kapsam (`pytest --cov`)

- 1024 test geçti, 1 beklenen hata (xfail: SEC-01/A03, bilinçli açık), atlanan test yok.
- Satır kapsamı **%94,9** (6434 satırdan 6104'ü). Dosya başına değerler: `kapsam.json`.
- En düşük kapsam: `ingest.py` %81 (komut satırı çıktısı), `refresh.py` %84 (yenileme CLI'si),
  `bench_sentiment.py` %88. Finansal çekirdekte `ratios.py` ve `risk_diff.py` %100,
  `scoring.py` %99, `xbrl.py` %97.
- Gerçek veri doğrulaması: `tests/test_golden_financials.py`; MSFT ve AAPL'nin XBRL değerleri
  10-K / 10-Q tablolarıyla birebir aynı (12 kalem × 3 yıl, 10 oran, MSFT TTM).

## 2. Analiz hattı (`bench_pipeline`, gerçek MSFT belgeleri)

Komut: `python -m finsight.bench_pipeline --models configured --file <2×10-K> --file <10-Q>:10-Q
--repeat 3 --json pipeline-msft.json`. Girdi: MSFT FY2025 ve FY2026 10-K, Q1 FY2027 10-Q
(3 belge, 22,2 MB, 2155 cümle, 213 parça). Değerler 3 tekrarın en iyisidir.

| Adım | Süre (sn) | Pay |
| --- | --- | --- |
| HTML → metin | 2,73 | %1,5 |
| Bölüm ayıklama | 0,09 | %0,1 |
| Cümle bölme | 0,16 | %0,1 |
| Duygu analizi (FinBERT) | 156,03 | %88,6 |
| Parçalama | 0,08 | %0,0 |
| Gömme (MiniLM) | 16,93 | %9,6 |
| Risk karşılaştırması | 0,14 | %0,1 |
| **Toplam** | **176,16** | |

- Model yükleme ayrıca 78,9 sn (soğuk disk; 25 Kasım'da 28,2 sn ölçülmüştü).
- Duygu hızı 13,7 cümle/sn (25 Kasım: 14,8).
- Bu araç cümle önbelleğini kullanmaz; uygulamadaki 126,2 sn'lik gerçek analizle (önbellekli,
  25 Kasım) değil, önbelleksiz 193,7 sn'lik ölçümle karşılaştırılmalıdır.
- Risk farkı 25 eklenen / 8 çıkarılan / 25 değişen / 52 aynı paragraf: 25 Kasım ölçümüyle aynı
  (sonuç tekrarlanabilir).

## 3. Yük testi (`bench_api`, 10 eşzamanlı kullanıcı, 120 sn, MSFT)

| Ölçüm | Karışım: tümü (`yuk-10kullanici.json`) | `/ask` hariç (`yuk-10kullanici-ask-yok.json`) |
| --- | --- | --- |
| Toplam istek / hata | 1823 / 45 (%2,5) | 2108 / 0 |
| Saniyedeki istek | 15,0 | 17,5 |
| Özet ekranı (overview + score) p95 | 3087 ms | 2443 ms |
| `/overview` p50 / p95 | 2215 / 3066 ms | 1880 / 2434 ms |
| `/sentiment` p95 | 2663 ms | 2158 ms |
| `/ask` p50 / p95 (başarılı) | 1171 / 1560 ms | — |

NFR değerlendirmesi:

- **NFR-04 (özet ekranı p95 < 2 sn): sağlanmadı.** Tek istekte `/overview` 50–145 ms; süre
  eşzamanlılıkla artıyor (`/ask` çıkarılınca da 2,4 sn). Neden: `/overview` ve `/sentiment` her
  istekte duygu bölümlerini veritabanından yeniden okuyup topluyor; CPU'ya bağlı bu iş
  10 iş parçacığında GIL nedeniyle sıraya giriyor. Önerilen düzeltme: şirket başına, son analiz
  zamanına bağlı görünüm önbelleği.
- **NFR-05 (soru-cevap p95 < 10 sn): başarılı isteklerde sağlandı (1,56 sn).** Hataların 45'inin
  tamamı 429: SEC-03 güvenlik önlemi dakikada 20 soruyla sınırlıyor
  (`FINSIGHT_ASK_PER_MINUTE`); test dakikada yaklaşık 42 soru gönderdi. Bu bir arıza değil,
  sınırın tasarlandığı gibi çalıştığını gösterir.
- İlk soru (model soğukken) 85,6 sn sürdü; neredeyse tamamı gömme modelinin yüklenmesi.

## 4. Saldırı simülasyonu (`attack_sim.py`, yerel sunucu)

Engellendi 10, açık 1, atlandı 4 (`saldiri-sonuc.json`).

- Açık kalan S01c (SEC-01/A03): gövdesiz POST; curl ile aynı istek olduğu için bilinçli açık.
- Atlananlar (S02, S05/S06, S08, S16) SEC'e trafik veya LLM gerektirdiği için HTTP üzerinden
  çalıştırılmadı; pytest'te sahte istemcilerle test ediliyor.
- Not: Windows'ta çıktı yönlendirilince betik kodlama yüzünden (`→` karakteri, cp1254)
  çöküyordu; bu ölçüm `PYTHONIOENCODING=utf-8` ile alındı. Düzeltildi (§5).

## 5. NFR-04 düzeltmesi sonrası yük testi (30 Kasım 2026, dal `perf/nfr04-onbellek`)

Değişiklik: `finsight/view_cache.py`. `/overview` ve `/sentiment`, şirketin duygu bölümlerini
(`repository.load_sentiment_sections`) her istekte yeniden yüklemek yerine şirket başına
önbellekten alır. Önbellek her istekte ucuz bir sürüm damgasıyla
(`repository.sentiment_version`) denetlenir; analiz verisi değişince yeniden yüklenir, kayıtlar
en fazla 5 dakika yaşar. Profil (tek istek, MSFT): `/overview` 49,9 ms, bunun 27,2 ms'si bu
fonksiyon; önbellek isabetinde aynı veri 1,8 ms.

Bağımsız inceleme (code-reviewer) sonrası iki düzeltme eklendi:
- Başvuru meta verisi (form, tarih, url) önbellekten değil her istekte tazedir
  (`repository.analyzed_filings`); `save_collected` bu alanları yeniden yazabildiği için.
- `Filing.analyzed_at` sütunu (yeni, `upgrade_schema` ile otomatik eklenir) analiz kayıtlarıyla
  aynı commit'te yazılır ve damgaya girer: aynı kimliklerle yeniden analiz hemen fark edilir.
- Şirket başına tek yükleyici: eşzamanlı eksik okumalarda yükleme bir kez yapılır.

Aynı makine ve ayarlar (10 kullanıcı, 120 sn, tüm uç noktalar); "Sonra" sütunu inceleme
düzeltmeleri dahil son koddur (ilk önbellek sürümünde özet ekranı p95 584 ms ölçülmüştü):

| Ölçüm | Önce (§3) | Sonra (`yuk-10kullanici-onbellek.json`) |
| --- | --- | --- |
| Özet ekranı p95 | 3087 ms | **434 ms** |
| `/overview` p50 / p95 | 2215 / 3066 ms | **282 / 417 ms** |
| `/sentiment` p95 | 2663 ms | **42 ms** |
| Toplam istek / saniyedeki istek | 1823 / 15,0 | 8875 / 73,9 |
| NFR-04 | sağlanmadı | **sağlandı** |

Sunucu hızlanınca `/ask` denemeleri de arttı (2 dakikada 460); dakikada 20 soru sınırı
(SEC-03) yüzünden 420'si 429 aldı. NFR-05'i temiz ölçmek için aynı test (ilk önbellek
sürümüyle), yalnızca bu ölçüm süresince
`FINSIGHT_ASK_PER_MINUTE=600` ile tekrarlandı (`yuk-10kullanici-onbellek-ask-sinirsiz.json`):

| Ölçüm | Değer |
| --- | --- |
| Toplam istek / hata | 4294 / 0 |
| Özet ekranı p95 | 743 ms → NFR-04 sağlandı |
| `/ask` p50 / p95 | 1528 / 2759 ms → NFR-05 sağlandı |

Varsayılan sınır (20/dk) değiştirilmedi; güvenlik önlemi olarak yerinde kalır. Model yükleme
sonrası ilk soru bu çalıştırmalarda 31,9–36,7 sn sürdü (§3'teki 85,6 sn soğuk disk değeriydi).

Aynı dalda komut satırı araçlarının (`bench_api`, `bench_pipeline`, `bench_sentiment`,
`refresh`, `ingest`, `attack_sim.py`) Windows kodlama çökmesi giderildi: `finsight/console.py`
(`safe_stdio`); yönlendirilen çıktıda kodlanamayan karakter "?" yazılır. §5'teki ölçümler
düzeltilmiş araçla, `PYTHONIOENCODING` ayarlanmadan alındı.

## 6. Skor duyarlılık analizi (`bench_score`, 30 Kasım 2026, dal `feat/skor-kapsam`)

Komut: `python -m finsight.bench_score --json skor-duyarlilik.json` (veritabanının kopyasında,
salt okuma). Girdi: veritabanındaki 7 analiz edilmiş şirket. Her senaryoda üretimdeki
`scoring.compute_score` aynı veriyle, yalnızca ağırlık / eşik tanımı değiştirilerek çağrılır.

Senaryolar (`finsight/bench_score.py` başındaki tanım):
- Ağırlık ±5 puan, her bileşen ayrı (ağırlığı 0'a düşüren adım atlanır; o bir çıkarmadır).
- Eşikler, aralık genişliğinin %20'si kadar ve yönü tutarlı dört biçimde (w = b − a):
  genişlet, daralt, sıkılaştır (aynı puan için daha iyi değer gerekir), gevşet.
- Bir bileşen çıkarılır; eşit ağırlık (7 × 14,3).

Not: taban skorlar güncel yöntemle (`v2-2026-11-ttm`) yeniden hesaplandı ve bazı şirketlerde
ekranda görünen kayıtlı skordan farklıdır: WVE 41,2 → 44,0, COHR 59,5 → 60,8 (AAPL aynı, 64,9).
Fark yalnızca yöntemden gelir, veri aynıdır: kayıtlı skorlar 18–19 Kasım'da, MD&A tonu son
10-K'dan alınarak hesaplandı; Aşama 4 kuralıyla (25 Kasım) MD&A tonu en son analiz edilen
başvurudan (burada 10-Q) alınıyor (COHR MD&A net tonu −0,083 → −0,006; WVE −0,029 → 0,137).
Dönem ve dayanak (yıllık) iki hesapta da aynıdır. Bant değişimleri bu yeni tabana göre sayıldı;
COHR'un ekrandaki kayıtlı skoru 59,5 ("İzlenmeli"), analiz tabanı 60,8 ("Dengeli").

| Senaryo ailesi | Senaryo (etkisiz) | En büyük \|Δ\| | Ortalama \|Δ\| | Bant değişimi / şirket-senaryo | En düşük Spearman |
| --- | --- | --- | --- | --- | --- |
| Ağırlık ±5 puan | 13 (0) | 4,3 | 1,37 | 12 / 91 | 0,964 |
| Eşikler ±%20 aralık | 56 (8) | 3,0 | 0,50 | 12 / 392 | 0,964 |
| Bir bileşen çıkarılır | 7 (0) | 14,6 | 4,69 | 12 / 49 | 0,786 |
| Eşit ağırlık | 1 (0) | 10,1 | 5,83 | 5 / 7 | 0,964 |

Ortalama \|Δ\| yalnızca en az bir şirketi etkileyen senaryolar üzerindendir. Etkisiz 8 eşik
senaryosu: `risk_net_tone` (4; yedi şirketin hepsinde MD&A tonu olduğu için bu gösterge
kullanılmıyor), `fcf_margin` ve `revenue_yoy` daralt / gevşet (4; değerler eşik aralığının
dışında, puan 0 veya 100'de doygun). Hiçbir senaryoda toplamı üretilemeyen şirket olmadı.

| Şirket | Taban skor | Bant | En büyük \|Δ\| | Bant değişen senaryo (77'de) | En etkili senaryo |
| --- | --- | --- | --- | --- | --- |
| AAPL | 64,9 | Dengeli | 11,7 | 4 | kârlılık çıkarıldı |
| AMD | 78,8 | Güçlü | 11,8 | 2 | kârlılık çıkarıldı |
| COHR | 60,8 | Dengeli | 10,0 | 19 | nakit akışı kalitesi çıkarıldı |
| MSFT | 82,7 | Güçlü | 9,2 | 1 | eşit ağırlık |
| NFLX | 77,6 | Güçlü | 7,4 | 3 | kârlılık çıkarıldı |
| NVDA | 90,8 | Güçlü | 10,1 | 0 | eşit ağırlık |
| WVE | 44,0 | Zayıf | 14,6 | 12 | kârlılık çıkarıldı |

Yorum:

- **Sıralama kararlı**: ağırlık, eşik ve eşit ağırlık senaryolarında Spearman ≥ 0,964; n = 7'de
  bu tek bir komşu yer değişimine karşılık gelir (sıra en fazla bir basamak oynuyor). Bu yer
  değişimlerinin neredeyse hepsi birbirine 1,2 puan yakın AMD / NFLX çiftinde.
- **Eşikler ve ağırlıklar skoru sınırlı oynatıyor**: eşikler ortalama 0,50 (en fazla 3,0),
  ağırlıklar ortalama 1,37 (en fazla 4,3) puan. Bu iki ailedeki 24 bant değişiminin 23'ü bant
  sınırına en fazla 1 puan uzaklıktaki COHR ve WVE'de; tek istisna NFLX (77,6, sınıra 2,6 puan):
  cari oran eşikleri sıkılaştırılınca 74,6'ya inip "Güçlü"den "Dengeli"ye geçiyor.
- **En büyük etki bir bileşenin çıkarılması**: kârlılık veya kaldıraç tüm şirketlerden
  çıkarılınca skor 14,6 puana kadar kayıyor ve sıralama korelasyonu 0,786 / 0,893'e düşüyor
  (en fazla iki basamak kayma). Bu bir benzetimdir: yedi şirketin hepsinin kapsamı 1,0 olduğu için
  kapsamı farklı iki gerçek skorun kıyası gözlenmedi. Yine de bir bileşenin eksikliği skoru
  bu kadar kaydırabildiğinden, kapsamı farklı skorların kıyası yanıltıcı olabilir; sözleşme
  v1.6'daki `coverage` alanı ve `/compare.score_notes` bu riski görünür kılmak için eklendi.
- **Bant etiketi sınıra yakın skorlarda kırılgan**: 41 bant değişiminin 31'i, sınıra en fazla
  1 puan uzaklıktaki iki şirkette (COHR 60,8 → "Dengeli" sınırı 60; WVE 44,0 → "İzlenmeli"
  sınırı 45). Bant yalnızca gösterim içindir; sınıra yakın skorlar sayısal değerle yorumlanmalı.
- **Düzeltme notu**: bu analizin ilk sürümü eşikleri ×1,2 / ×0,8 ile ölçekliyordu. Bağımsız
  inceleme bunun yönünün tutarsız olduğunu gösterdi (alt eşiği 0 olan göstergelerde yalnızca üst
  eşik oynuyor, negatif eşiklerde gösterge gevşiyordu); o sürüm eşiklerin etkisini olduğundan az
  gösteriyordu. İlk sürümün çıktısı saklanmadı; yukarıdaki tablo düzeltilmiş senaryolarla alındı.
- Sınırlılık: 7 şirket küçük bir örneklemdir ve hepsi finans dışıdır; sonuçlar ağırlık /
  eşiklerin "doğru" olduğunu göstermez, yalnızca makul değişikliklere karşı kararlılığını ölçer.

## 7. Skor güvenilirliği (`finsight.reliability`, 1–2 Aralık 2026, dal `feat/skor-guvenilirlik`)

Komut: `python -m finsight.reliability --json skor-guvenilirlik.json`. Çalıştırma veritabanının
kopyasında yapıldı; SEC'e istek atılmadı. Yöntem ve kurallar sözleşme v1.9'dadır
(`docs/api-contract.md`). Ham çıktı: `skor-guvenilirlik.json`.

Yöntem:
- Monte Carlo, 1000 örnek, tohum 20261201.
- Ağırlıklar ±5 puan, eşikler aralık genişliğinin ±%20'si kadar, birlikte ve bağımsız rastgele
  değiştirildi.
- Her örnek üretimdeki `compute_score` ile hesaplandı.
- Aralık, örneklerin 5. ve 95. yüzdeliğidir.

Bu aralık istatistiksel güven aralığı değildir. Yalnızca ağırlık ve eşik seçiminin skora etkisini
ölçer.

| Şirket | Skor | Seviye | Aralık (%90) | Bant kararlılığı | En yakın sınır | Doygun / kullanılan gösterge | Uyarılar |
| --- | --- | --- | --- | --- | --- | --- | --- |
| AAPL | 66,8 Dengeli | Yüksek | 60,2–71,9 | 0,95 | 60 (6,8) | 7 / 13 | — |
| AMD | 84,2 Güçlü | Yüksek | 78,4–87,8 | 1,00 | 75 (9,2) | 7 / 13 | — |
| COHR | 61,6 Dengeli* | Düşük | 55,3–67,9 | 0,65 | 60 (1,6) | 6 / 12 | sınıra yakın |
| INTC | 51,2 İzlenmeli | Orta | 45,9–56,4 | 0,97 | 45 (6,2) | 6 / 12 | faaliyet dışı gider |
| MSFT | 82,7 Güçlü | Yüksek | 76,9–87,4 | 0,99 | 75 (7,7) | 9 / 13 | — |
| NFLX | 78,7 Güçlü | Orta | 73,2–83,2 | 0,87 | 75 (3,7) | 6 / 13 | — |
| NVDA | 89,8 Güçlü | Orta | 84,6–93,2 | 1,00 | 75 (14,8) | 11 / 13 | yüksek tahakkuk, büyük varlık değişimi |
| PLTR | 93,7 Güçlü | Orta | 88,9–97,2 | 1,00 | 75 (18,7) | 11 / 13 | büyük varlık değişimi |
| WVE | 44,0 Zayıf | Düşük | 36,8–49,6 | 0,65 | 45 (1,0) | 10 / 11 | küçük gelir tabanı, büyük varlık değişimi, sınıra yakın |

\* COHR: yöntem v2.1 düzeltmesinden sonra (aşağıda); önceki kayıtlı skor 58,9 İzlenmeli. Diğer 8
şirketin toplamı kayıtlı skorlarla birebir aynı. Tablo yöntem `v2.1-2026-12-ttm` ile alındı. Bir `assess` çağrısı şirket başına 0,17–0,20 sn
sürüyor.

Yorum:
- **Aralık genişliği 7–13 puan.** Ağırlık ve eşik seçimi tek başına skoru ±4–6 puan
  oynatabiliyor. Skorun ondalık hanesi anlamlı bir hassasiyet taşımıyor; skor bir aralık olarak
  okunmalı.
- **Bant etiketinin güvenilirliği sınıra uzaklığa bağlı.**
  - COHR ve WVE sınıra 1–1,6 puan yakın; örneklerin üçte birinden fazlasında bant değişiyor
    (kararlılık 0,65 / 0,65).
  - Sınırdan 6 puandan uzak beş şirkette bant örneklerin en az %95'inde korunuyor.
  - Bu bulgu §6'daki senaryo analiziyle tutarlı.
- **Tavan etkisi önemli bir sınırlılık.** Kullanılan 113 göstergenin 73'ü (%65) eşik aralığının
  dışında; puanları 0 veya 100'de kalıyor. NVDA ve PLTR'de bu oran 11 / 13.
  - Bu nedenle güçlü şirketlerdeki yüksek kararlılığın bir kısmı ölçümün sağlamlığından değil,
    eşiklerin bu şirketleri ayırt edememesinden geliyor.
  - Skor, çok kârlı şirketleri kendi aralarında sıralamak için uygun değil. Eşikler yalnızca
    genel sanayi ölçeğinde "zayıf ↔ güçlü" ayrımı için tasarlandı.
- **Uyarılar sayıdan bağımsız bilgi veriyor.**
  - NVDA'nın skoru kararlı (1,00). Buna karşın net kârın faaliyet nakit akışını toplam
    varlıkların %18'i kadar aşması (Sloan tahakkuk ölçütü) ve varlıkların bir yılda %128 artması
    ayrıca işaretleniyor.
  - INTC'de faaliyet kâr marjı (+%2,9) ile net kâr marjı (−%20,1) arasındaki fark, skorun
    kârlılık bileşenini olağandışı kalemlerin etkilediğini gösteriyor.
- **Bağımsız inceleme düzeltmeleri.** İlk sürümde iki uyarı hatalı tetikleniyordu:
  - "Faaliyet dışı kazanç" uyarısı zarar eden WVE'de tetikleniyordu. Kural artık yalnızca kârlı
    şirkette uygulanıyor.
  - Aynı uyarı COHR'da farklı dönemlere ait iki değeri karşılaştırıyordu: TTM net kâr ile 2024
    yıllık faaliyet kârı. Uyarı kuralları artık yalnızca skor dönemiyle ±7 gün eşleşen kalemleri
    kullanıyor.
- **Ortaya çıkan veri hatası ve düzeltmesi (yöntem `v2.1-2026-12-ttm`, sözleşme v1.9.1).**
  - Hata: COHR'un skorundaki faaliyet kâr marjı (%1,2), TTM gelir (dönem sonu 2026-09-30) ile
    2024-06-30 yıllık faaliyet kârı bölünerek hesaplanıyordu. Şirket `OperatingIncomeLoss`
    etiketini 2024'ten sonra raporlamamış; oran katmanı TTM'si olmayan kalemde "en son yıllık"
    değere düşüyordu ve bu değer iki yıl eskiydi.
  - Düzeltme: TTM'si olmayan kalemde yalnızca son mali yılın (E_A ± 7 gün) yıllık değerine
    düşülür. Daha eski değer kullanılmaz; gösterge eksik sayılır ve neden yanıtta yazar. Başka
    etikete geçilmez. Aynı kural yıllık büyüme geri düşüşüne de uygulandı.
  - Etki: 9 şirketten yalnızca COHR değişti, 58,9 (İzlenmeli) → 61,6 (Dengeli). Kârlılık
    bileşeni kalan üç göstergeyle hesaplanıyor. Yeni skor 60 sınırına 1,6 puan uzaklıkta,
    güvenilirlik seviyesi "Düşük"; bant değişimi kırılgan.
  - İki bağımsız inceleme turundan geçti.
- **Sınırlılıklar.**
  - Ölçüm yöntem belirsizliğidir. Veri hatası, sektör uygunluğu ve skorun geleceği öngörme gücü
    ölçülmez; bunlar Paket B (Altman Z″ / Piotroski / Ohlson ile yakınsak geçerlilik) ve
    Paket C (look-ahead bias olmadan geriye dönük test) işidir.
  - 9 şirket küçük bir örneklemdir ve hepsi finans dışıdır.
