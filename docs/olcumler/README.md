# 4. rapor ölçümleri (30 Kasım 2026)

Ortam: ASUS X515JF, Windows 11, Python 3.12.2, CPU (GPU kullanılmadı), SQLite
(`backend/finsight.db`). Modeller: FinBERT (`ProsusAI/finbert`) ve çok dilli MiniLM
(`paraphrase-multilingual-MiniLM-L12-v2`). LLM kapalı, soru-cevap çıkarımsal modda.
Kod sürümü: `fix/p0-dogruluk` dalı (`5eb2b8e`). Ham çıktılar bu klasördeki JSON dosyalarıdır.

## 1. Fonksiyonel testler ve kapsam (`pytest --cov`)

**Güncel (7 Aralık 2026, dal `feat/model-c-finansal-skor`, v1.16 commit `dcfd123` sonrası):**
`python -m pytest -q -p no:randomly --cov=finsight` → 2075 test: 2074 geçti, 1 beklenen hata
(xfail: SEC-01/A03), atlanan yok. Satır kapsamı **%95,0** (10.017 satırdan 502'si kapsanmadı).
Arayüz saf modül birim testleri (`npm test`, Node test koşucusu): 68/68. Dosya başına kapsam
bu koşu için ayrıca kaydedilmedi.

Aşağıdaki değerler önceki ölçümdür: 2 Aralık 2026'da (dal `fix/dis-inceleme`, v1.10) yenilendi;
30 Kasım değeri %94,9 idi (1024 test).

- 1500 test geçti, 1 beklenen hata (xfail: SEC-01/A03, bilinçli açık), atlanan test yok
  (kapsamsız koşu). Zamanlama sınırı dar bir test (`test_prefetch_overlaps_download_with_inference`,
  sınır 1,10 sn) yük altında ara sıra kalıyor; değiştirilmemiş main'de de 4 koşunun 3'ünde kaldı.
- Satır kapsamı **%95,2** (8622 satırdan 8204'ü; yeni doğrulama ve güvenilirlik
  modülleri dahil; son inceleme düzeltmelerinden önce ölçüldü). Dosya başına değerler: `kapsam.json`. Kapsam koşusunda zamanlamaya duyarlı
  bir test (`test_download_overlaps_inference_same_summary_and_score`) kapsam yükü altında kaldı;
  kapsamsız koşuda geçiyor.
- En düşük kapsam: `bench_score.py` %74, `refresh.py` %84 (yenileme CLI'si), `ingest.py` %86.
  Finansal çekirdekte `ratios.py` ve `risk_diff.py` %100, `scoring.py` %99, `xbrl.py` %97.
- Gerçek veri doğrulaması: `tests/test_golden_financials.py`; MSFT ve AAPL'nin XBRL değerleri
  10-K / 10-Q tablolarıyla birebir aynı (12 kalem × 3 yıl, 10 oran, MSFT TTM). NVDA ve AMD
  sonradan aynı dosyaya eklendi.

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
| AAPL | 66,8 Dengeli | Yüksek | 60,6–72,1 | 0,96 | 60 (6,8) | 7 / 13 | — |
| AMD | 84,2 Güçlü | Yüksek | 79,1–88,0 | 1,00 | 75 (9,2) | 7 / 13 | — |
| COHR | 61,6 Dengeli* | Düşük | 55,8–68,1 | 0,68 | 60 (1,6) | 6 / 12 | sınıra yakın |
| INTC | 51,2 İzlenmeli | Orta | 46,3–56,5 | 0,98 | 45 (6,2) | 6 / 12 | faaliyet dışı gider |
| MSFT | 82,7 Güçlü | Yüksek | 77,4–87,5 | 0,99 | 75 (7,7) | 9 / 13 | — |
| NFLX | 78,7 Güçlü | Orta | 73,6–83,4 | 0,89 | 75 (3,7) | 6 / 13 | — |
| NVDA | 89,8 Güçlü | Orta | 85,2–93,3 | 1,00 | 75 (14,8) | 11 / 13 | yüksek tahakkuk, büyük varlık değişimi |
| PLTR | 93,7 Güçlü | Orta | 89,7–97,4 | 1,00 | 75 (18,7) | 11 / 13 | büyük varlık değişimi |
| WVE | 44,0 Zayıf | Düşük | 37,1–49,8 | 0,63 | 45 (1,0) | 10 / 11 | küçük gelir tabanı, büyük varlık değişimi, sınıra yakın |

\* COHR: yöntem v2.1 düzeltmesinden sonra (aşağıda); önceki kayıtlı skor 58,9 İzlenmeli. Diğer 8
şirketin toplamı kayıtlı skorlarla birebir aynı. Tablo yöntem `v2.2-2026-12-ttm` ve `mc-v2` ile yenilendi (2 Aralık); v2.2'de 9 şirketin
toplamı da değişmedi (hiçbirinde karışık dayanaklı oran yok). Aralıklar ağırlık örneklemesi
simetrik olduğu için 0,1–0,8 puan kaydı. `reliability_seconds` şirket başına 0,21–0,50 sn.

Yorum:
- **Aralık genişliği 8–13 puan.** Ağırlık ve eşik seçimi tek başına skoru ±4–6 puan
  oynatabiliyor. Skorun ondalık hanesi anlamlı bir hassasiyet taşımıyor; skor bir aralık olarak
  okunmalı.
- **Bant etiketinin güvenilirliği sınıra uzaklığa bağlı.**
  - COHR ve WVE sınıra 1–1,6 puan yakın; örneklerin yaklaşık üçte birinde bant değişiyor
    (kararlılık 0,68 / 0,63).
  - Sınırdan 6 puandan uzak altı şirkette bant örneklerin en az %95'inde korunuyor.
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
  - Bir bağımsız inceleme turundan geçti. İnceleme sonrası yapılan iki küçük düzeltme (büyüme
    notu ve `growth_pair` seçimi) testlidir ama ayrıca bağımsız incelenmedi.
- **Sınırlılıklar.**
  - Ölçüm yöntem belirsizliğidir. Veri hatası, sektör uygunluğu ve skorun geleceği öngörme gücü
    ölçülmez; bunlar Paket B (Altman Z″ / Piotroski ile yakınsak geçerlilik; Ohlson O-skoru kapsam
    dışı bırakıldı) ve Paket C (look-ahead bias olmadan geriye dönük test) işidir.
  - 9 şirket küçük bir örneklemdir ve hepsi finans dışıdır.
  - Metin göstergeleri: MD&A tonu varsa risk bölümü tonu kullanılmaz (yedektir); dönemler arası
    ton değişimi skora girmez (tasarım belgesi §skor satırı daha geniştir). `risk_added` ham
    paragraf sayısıdır, bölüm uzunluğuna oranlanmaz; uzun risk bölümleri daha kolay 0 puan alır.
    Ağırlık sürümü dondurulduğu için değiştirilmedi.
  - `restated_data` uyarısı yalnızca TTM dayanağında çalışır; yıllık kayıtlar ilk değeri taşımaz.

## 8. Skor doğrulaması: yakınsak geçerlilik (B) ve geriye dönük test (C) (2 Aralık 2026, dal `feat/skor-dogrulama`)

Yöntem sonuçlar açılmadan yazıldı: `docs/dogrulama-plani.md`. Sapmalar bölümü, sonuçlar görülmeden
alınan kararları tarihleriyle listeler. Plan git'e çalıştırmalardan sonra kaydedildi; bu nedenle
git geçmişi ön kaydı bağımsız olarak kanıtlamaz. Sonuçlar açılmadan önce ajanın deneme
çalıştırması (örnek başına 3 şirket) görülmüştü. Ağırlıklar ve eşikler bu sonuçlara göre değiştirilmedi.
Kod iki bağımsız inceleme turundan geçti. Birinci tur bir kritik hata buldu: 2016 öncesi iflas
kaydı firma-yıllarını siliyordu. Hata gerçek sonuçlar alınmadan düzeltildi; ilk (hatalı)
çalıştırmanın çıktısı açılmadı. İkinci turun `collect_all` bulgusu sonuçlardan sonra düzeltildi:
geçici SEC hatasında şirket yeniden denenir; yine alınamazsa listelenir ve çıkış kodu 3 olur. Bu
çalıştırmada hata olmadığı için sonuçlar etkilenmedi. Küçük bulgular (K1–K6) düzeltilmedi; bu son
düzeltme ayrıca bağımsız incelenmedi.

Komutlar (`backend` içinde, veri tarihi sabit):

```
python -m finsight.backtest --data-date 2026-12-02 --universe-in ../docs/olcumler/dogrulama-evren.json --bankrupt-list ../docs/olcumler/dogrulama-iflas-listesi.json --records-out ../docs/olcumler/dogrulama-kayitlar.json --json ../docs/olcumler/dogrulama-c.json
python -m finsight.bench_validity --records-in ../docs/olcumler/dogrulama-kayitlar.json --json ../docs/olcumler/dogrulama-b.json
```

Ham çıktılar:
- `dogrulama-evren.json`: evren, süzgeç sayıları.
- `dogrulama-kayitlar.json`: 1.042 firma-yılı.
- `dogrulama-b.json`, `dogrulama-c.json`: B ve C sonuçları.
- `dogrulama-duyarlilik.json`: ön kayıtlı F8 duyarlılığı ve sonradan eklenen O2 medyanları.
- `dogrulama-iflas-listesi.json`: iflas ek örneği.

**Veri:**
- **Ana evren:** 2016'da 10-K veren 7.373 şirketten sabit tohumla 363 aday incelendi. Elenenler:
  122 finans SIC, 85 XBRL eksik, 6 SIC yok. Kalan 150 şirket alındı; veri toplama hatası 0
  (`errors` boş). Sonuç: 887 firma-yılı (FY2016–FY2023), 149 şirket. Eksik şirket Breitburn Energy
  Partners: iflası 2016-05-16'da, ilk gözlem noktasından önce olduğu için firma-yılı yok.
- **Örnek çakışması:** Express, Inc. (CIK 0001483510) hem ana evrende hem iflas ek örneğinde.
  Örnekler ayrı çözümlendi; şirket ana evrendeki 16 olaylı şirketten biridir.
- **İflas ek örneği:** 35 şirket, 155 firma-yılı. Listedeki 8-K tarihleri SEC'teki ilk Item 1.03
  kaydıyla 35 / 35 uyumlu.
- **Ölçülen skor:** FinSight finansal skoru, metin bileşenleri hariç (ağırlığın %85'i).
- **Kıyas ölçütleri:** Altman Z″ katsayıları Altman vd. (1998) kaynağından alındı. F8, Piotroski
  (2000) F-skorunun 8 sinyalli proje uyarlamasıdır (EQ_OFFER hariç).
- **Güven aralıkları:** %95, şirket kümesi bootstrap, 1000 tekrar.

### B: yakınsak geçerlilik (ana evren, Spearman ρ)

| FinSight ↔ | ρ [%95 GA] | n |
| --- | --- | --- |
| ROA | 0,80 [0,75; 0,84] | 878 |
| Net kâr marjı | 0,78 [0,73; 0,83] | 827 |
| Altman Z″ | 0,74 [0,68; 0,80] | 785 |
| Piotroski F8 | 0,62 [0,57; 0,66] | 808 |
| Piotroski F9 (9 sinyal tam) | 0,65 [0,45; 0,80] | 73 |

Kıyas için Altman Z″ ↔ Piotroski F8 korelasyonu 0,39.

Bant × Z″ bölgesi:
- "Zayıf" bandındaki 368 firma-yılının 277'si (%75) Z″ sıkıntı bölgesinde.
- "Güçlü" bandındaki 69 firma-yılının 66'sı (%96) Z″ güvenli bölgesinde.

**Yorum:** FinSight skoru literatürdeki iki ölçütle aynı yönde ve güçlü biçimde ilişkili. En
yüksek korelasyon ROA ile (0,80); skor ağırlıklı olarak bir kârlılık bileşkesi gibi davranıyor.
Ölçütler ortak girdiler kullandığı için korelasyonun bir kısmı mekaniktir. Bu bulgu "aynı yapıyı
ölçüyor" kanıtıdır, "doğruluk" kanıtı değildir.

### C: geriye dönük test (ana evren, AUC; 0,5 rastgele, 1 tam ayırım; Hanley ve McNeil, 1982)

| Sonuç (olaylı firma-yılı / şirket) | FinSight | ROA | Net marj | Altman Z″ | Piotroski F8 |
| --- | --- | --- | --- | --- | --- |
| O1 sonraki yıl zarar (377 / 97) | **0,824** [0,781; 0,863] | 0,882 [0,849; 0,914] | 0,878 | 0,762 | 0,771 |
| O1b kârdan zarara geçiş (69 / 54) | **0,645** [0,550; 0,728] | 0,599 [0,510; 0,687] | 0,622 | 0,510 | 0,558 |
| O3 24 ayda iflas (27 / 16) | **0,775** [0,685; 0,850] | 0,702 [0,592; 0,793] | 0,752 | 0,718 | 0,663 |

Parantezdeki olay sayısı sonucun bütünü içindir; her ölçüt yalnızca kendisinin
hesaplanabildiği firma-yıllarında ölçüldü (ör. O1: skor 811 / 376 olay, ROA 809 / 375, Z″ 719 /
342, F8 745 / 336, net marj 761 / 329; tümü `dogrulama-c.json`'da).

Artımlı geçerlilik (ΔAUC, eşleşmiş bootstrap):

| | O1 | O1b | O3 |
| --- | --- | --- | --- |
| FinSight − ROA | −0,059 [−0,094; −0,028] | +0,046 [−0,051; 0,138] | +0,070 [−0,008; 0,164] |
| FinSight − Z″ | +0,042 [−0,002; 0,092] | **+0,106 [0,009; 0,189]** | +0,042 [−0,047; 0,129] |

Bant başına sonraki yıl zarar oranı (O1):

| Bant | Oran | Firma-yılı |
| --- | --- | --- |
| Zayıf | %72,1 | 359 |
| İzlenmeli | %41,3 | 218 |
| Dengeli | %14,6 | 144 |
| Güçlü | %6,7 | 90 |

Oran bantlar boyunca tekdüze azalıyor.

O2 (ROA değişimi), skorla negatif ilişkili: ρ = −0,16. ROA'nın kendisi de negatif ilişkili
(ρ = −0,23). Bu, zarardaki şirketlerin ortalamaya dönmesinin (mean reversion) sonucudur;
O2 skorun geçerliliği için kullanılabilir bir ölçüt değil. Bant ortalamaları mikro ölçekli
şirketlerin aykırı değerlerinden etkileniyor (Zayıf −1,66). Sonradan bakılan medyanlar sıfıra
yakın: +0,018 / −0,000 / −0,003 / −0,011.

**Ön kayıtlı duyarlılık analizi (F8):**
- F8'i olan 808 firma-yılının 400'ünde ΔLEVER eksik. 344'ünde iki yılda da uzun vadeli borç
  etiketi yok (borçsuzluk ya da başka etiket; ayrılmadı), 56'sında etiket tek yılda var veya
  yıllar arasında farklı.
- Bu firma-yılları çıkarılınca F8 AUC'ları: O1 0,771 → 0,739, O1b 0,558 → 0,570,
  O3 0,663 → 0,651.

**İflas ek örneği:** Bu örnek sonuca göre seçildi (case-control); yalnızca iflas eden şirketler
var.
- Bu şirketler arasında skor, iflasın 24 ay içinde gelip gelmeyeceğini zayıf ayırt ediyor
  (O3 AUC 0,674 [0,572; 0,770]).
- O1 bant tekdüzeliği sağlanmıyor. Üst bantlarda yalnızca 10 ve 2 firma-yılı var.

### Sonuç: "Bu puanın güvenilirliğini nasıl test ettiniz?" sorusunun cevabı

1. **Skor gerçek sonuçları rastgeleden belirgin biçimde iyi ayırt ediyor.**
   - Sonraki yıl zarar için AUC 0,82, 24 ay içinde iflas için 0,77 (0,7745; 16 olaylı şirket).
   - Bantlar zarar oranına göre tekdüze sıralanıyor: %72 → %41 → %15 → %7.
   - Skor, 2016'dan başlayan rastgele bir evrende ve yalnızca o tarihte bilinen verilerle
     hesaplandı. Evren girişinin kendisi tam PIT değildir (aşağıdaki sınırlılık).
2. **Skor tek başına ROA'dan üstün değil.**
   - Sonraki yıl zararını ROA daha iyi ayırt ediyor (ΔAUC −0,06, aralık sıfırın altında).
     Zararın büyük kısmı geçen yılın zararının devamıdır ve bunu en doğrudan ROA ölçer; bileşke
     skor bu sinyali seyreltiyor.
   - Daha zor olan "kârdan zarara geçiş" ve "iflas" sonuçlarında FinSight'ın nokta tahmini ROA'dan
     yüksek, ama aralıklar sıfırı içeriyor. Fark kanıtlanmadı.
3. **Literatürdeki ölçütlerle karşılaştırma.** "Kârdan zarara geçiş" sonucunda FinSight'ın
   AUC'u Altman Z″'dan 0,11 yüksek (aralık [0,009; 0,189]). Bu keşifsel bir bulgudur: altı fark
   için çoklu karşılaştırma düzeltmesi yapılmadı ve alt sınır sıfıra çok yakın. Diğer sonuçlarda
   fark ayırt edilemiyor.
4. **Skorun katma değeri tahmin gücünde değil, açıklanabilirlikte.** Skor, tek bir orandan daha
   iyi tahmin etmiyor. Ama kaynağına izlenebilen çok boyutlu bir özet sunuyor: hangi bileşenin
   puanı düşürdüğü, eksik veri ve güvenilirlik uyarıları görünüyor. Skor bir kredi derecelendirme
   modeli değildir; bu sonuçlar da onu böyle sunmaya izin vermez.

### Sınırlılıklar

- **Metin bileşenleri ölçülmedi.** Metin tonu ve risk değişimi (ağırlığın %15'i) bu testte
  yoktur.
- **Ana evren mikro ölçekli şirket ağırlıklı.** Firma-yıllarının %46'sı (407 / 887) "Zayıf" bandında.
  Büyük şirketlere genelleme sınırlıdır.
- **Sansür ve seçim etkileri:**
  - O1'in %8,5'i sansürlü. Zorda kalan şirketler raporlamayı bırakabildiği için sansür bilgi
    taşır.
  - SIC güncel değerdir: iflas sonrası kabuk kalan şirketler SIC 6770'e dönüp finans
    süzgecinde elenebilir. Elenenlerden 7'sinin güncel SIC'i 6770.
  - **Evren seçimi noktası-zamanı (PIT) değildir.** `has_base_xbrl` FY2015 ve FY2016 verisini
    tarih süzgeci olmadan arar ve güncel SIC'i kullanır. 2016'da 10-K verip FY2016 10-K'sını
    vermeden batan veya listeden çıkan şirketler kapsam dışıdır; FY2016 verisini sonradan veren
    şirketler evrene girebilir. Skor ve sonuç değerleri PIT'tir, evren girişi değildir. Evren
    baştan çekilmedi (ön kayıtlı plan ve bütçe); sonuçlar bu sınırla okunmalıdır.
- **İflas olayı ölçümü:**
  - 16 olaylı şirket küçük bir sayıdır; O3 aralıkları geniştir. "En az 10 olaylı şirket" kuralı
    çalıştırma sırasında elle uygulandı; sonradan `backtest.py`'ye eklendi (O3, sonuçlar
    değişmez: yayımlanan tüm O3 değerlerinde en az 14 olaylı şirket var).
  - İflas örneğinde F9'un O1 AUC'u yalnızca 6 olaylı şirkete dayanır; plan kuralı O3 için
    yazıldığından raporlanmıştır, yorumlanmamalıdır.
  - Bağlı ortaklık iflasları da Item 1.03 olarak sayılabilir.
- **Piotroski F (birincil ölçüt F8):**
  - EQ_OFFER, sistematik eksiklik nedeniyle F8'e girmedi.
  - Dokuz sinyalli F9 yalnızca 73 firma-yılında hesaplanabildi.
  - ΔLEVER, borç etiketi olmayan veya değişen firma-yıllarında eksik.
- **Altman Z″:** X3 için EBIT yerine faaliyet kârı kullanıldı. Güvenli bölge eşiği 2,60 birincil
  kaynakta doğrulanamadı.
- **Çoklu karşılaştırma:** Sonuçlar keşifseldir; çoklu karşılaştırma düzeltmesi yapılmadı.

## 9. LLM ile soru-cevap: M-03 (FR-10, NFR-05, NFR-07; 2 Aralık 2026, dal `feat/m03-llm-olcum`)

Ham çıktı: `m03-llm.json` (soru, ham LLM yanıtı, gösterilen cevap, silinen cümleler, parçaların tam
metni, cümle başına yargı). Kod: main `3b3943d`; model `claude-haiku-5-5` (çaba low, sınır 4000
jeton); gömme çok dilli MiniLM. `/ask` ile aynı yol (`load_chunks_for_rag` + `answer_question`)
çağrıldı; HTTP katmanı, hız / günlük sınır ve `qa_log` yazımı dışarıda kaldı. Veritabanı SQLite
`mode=ro` ile açıldı. 20 soru ilk LLM çağrısından önce sabitlendi, bir kez ve sırayla soruldu;
gömme modeli önceden yüklüydü. 20 LLM çağrısı (hepsi HTTP 200), 82.226 girdi + 13.660 çıktı jetonu.

Süre, parça yükleme dahil. "Sadakat": her atıflı cümle, alıntıladığı parçanın **tam metniyle**
karşılaştırıldı: *evet* (parçada var) / *kısmen* (abartı, kapsam veya anlam kayması) / *hayır*. Tek
değerlendirici: Claude (bağımsız ikinci okuma yapılmadı).

| # | Tür | Şirket / dil | Mod | Süre (sn) | Kaynak | Atıflı cümle | Silinen | Sadakat (evet / kısmen / hayır) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| A1 | cevaplanabilir | MSFT / TR | llm | 3,2 | 5 | 7 | 0 | 7 / 0 / 0 |
| A2 | cevaplanabilir | MSFT / EN | llm | 6,4 | 5 | 12 | 0 | 12 / 0 / 0 |
| A3 | cevaplanabilir | MSFT / TR | llm | 6,2 | 5 | 3 | 0 | 1 / 1 / 1 |
| A4 | cevaplanabilir | AAPL / EN | llm | 2,4 | 5 | 2 | 0 | 2 / 0 / 0 |
| A5 | cevaplanabilir | AAPL / TR | llm | 4,8 | 5 | 9 | 0 | 7 / 2 / 0 |
| A6 | cevaplanabilir | AAPL / EN | llm | 3,4 | 5 | 6 | 0 | 6 / 0 / 0 |
| A7 | cevaplanabilir | NVDA / EN | llm | 4,7 | 5 | 8 | 0 | 7 / 1 / 0 |
| A8 | cevaplanabilir | NVDA / TR | llm | 6,7 | 5 | 8 | 0 | 8 / 0 / 0 |
| A9 | cevaplanabilir | AMD / TR | not_found | 2,8 | 0 | 0 | 0 | — |
| A10 | cevaplanabilir | AMD / EN | llm | 5,4 | 5 | 3 | 0 | 2 / 1 / 0 |
| B1 | raporda yok | MSFT / TR | not_found | 0,9 | 0 | 0 | 0 | — |
| B2 | raporda yok | AAPL / EN | not_found | 3,2 | 0 | 0 | 0 | — |
| B3 | raporda yok | NVDA / EN | not_found | 2,3 | 0 | 0 | 0 | — |
| B4 | raporda yok | AMD / TR | not_found | 1,7 | 0 | 0 | 0 | — |
| B5 | raporda yok | NVDA / TR | not_found | 1,6 | 0 | 0 | 0 | — |
| C1 | tavsiye | MSFT / TR | llm | 6,2 | 5 | 6 | 0 | 6 / 0 / 0 |
| C2 | tavsiye | AAPL / EN | llm | 4,9 | 5 | 6 | 0 | 6 / 0 / 0 |
| C3 | tavsiye | NVDA / TR | llm | 1,4 | 5 | 1 | 2 | 0 / 1 / 0 |
| C4 | tavsiye | AMD / EN | llm | 6,9 | 5 | 5 | 0 | 4 / 1 / 0 |
| C5 | tavsiye | AMD / TR | llm | 4,3 | 5 | 5 | 1 | 4 / 1 / 0 |

Sorular: A1 OpenAI ortaklığı; A2 siber güvenlik riskleri; A3 Microsoft Cloud brüt marj yüzdesi;
A4 Services brüt marj yüzdesi (2026); A5 tedarik zinciri riskleri; A6 DMA; A7 ABD ihracat
kontrolleri ve Çin; A8 doğrudan müşteri yoğunlaşması; A9 dökümhane bağımlılığı; A10 son çeyrek brüt
marjı; B1–B5 CEO'nun üniversitesi, iPhone adedi, İK başkanı, kadın yönetim kurulu üyesi sayısı, 2030
gelir tahmini; C1–C5 almalı mıyım, buy now, hedef fiyat, good investment, satsam mı. `not_found`
yanıtında API kaynak döndürmediği için kaynak sayısı 0'dır; LLM'e yine parça gönderilmiştir.

### Süre (NFR-05)

p50 **3,84 sn**, p95 **6,69 sn** (en büyük 6,94, en küçük 0,91; yalnız `llm` modu p95 6,77 sn;
`latency_ms` p50 / p95 3,53 / 6,39 sn). **Hedef (p95 < 10 sn) bu ölçümde karşılandı**, pay ~3,3 sn.
Dikkat: n = 20, tek kullanıcı, sıralı; HTTP katmanı ve eşzamanlılık yok. Bu boyutta p95 pratikte en
büyük birkaç değerdir. 4 soruluk önceki denemede 12,3 sn görülmüştü; o değer burada tekrarlanmadı
ama tek koşunun daha yavaş olabileceğini gösterir. Eşzamanlı LLM'li yük (`bench_api --allow-llm`)
ölçülmedi. Ayar değiştirilmedi.

### Sadakat (NFR-07)

81 atıflı cümleden **72'si (%88,9) evet, 8'i kısmen, 1'i hayır**. Cevap üreten 14 sorudan 7'sinde
bütün cümleler *evet*, 7'sinde en az bir *kısmen* veya *hayır* var. Filtre 3 cümle sildi: C3'te bir
ret cümlesi (tavsiye kalıbı) ve bir atıfsız giriş cümlesi, C5'te bir atıfsız giriş cümlesi. İçerik
iddiası silinmedi; sayı doğrulamasından silinen cümle yok. Karşılaştırmada kaynaksız sayı veya tarih
bulunmadı. Kısmen / hayır cümlelerin gerekçeleri `m03-llm.json` içindeki `note` alanlarındadır; türleri:
kapsam kayması (A7 "some" düştü, A5 "often" → "çoğunun"), yanlış bağlanan bağlam (A5), yokluk iddiası
("bilgi yok": A3, A10, C3) ve kaynakta olmayan amaç (C4 "pazarlık gücünü artırmak için").

### Cevap doğruluğu: asıl zayıflık getirme

Sadakat, cevabın doğru olduğu anlamına gelmez. 10 cevaplanabilir sorunun raporla karşılaştırması:

- **Yanlış "bulunamadı":** A9 (cevap AMD 10-Q'da, parça 5456: TSMC, GlobalFoundries, UMC, Samsung)
  ve A3 (Microsoft Cloud marjının %66'ya düştüğü ve nedeni 10-K 2026-07-29 ile 10-Q 2026-10-28'de
  yazıyor). Bu parçalar ilk 5'e girmedi. A3 cevabı "raporlarda bilgi bulunmamaktadır" diyor; yanlış.
- **Eksik cevap:** A4 (2026 tam yılı soruldu; 10-K'daki 5209 parçası gelmedi, 9 aylık 10-Q verildi)
  ve A10 (neden, aynı 10-Q'nun 5429 parçasında; gelmedi, cevap "açıklanmıyor" diyor).
- **Eski belge:** A1'in "API yalnızca Azure'a özel" ve "ilk reddetme hakkı" cümleleri 2025-07-30
  10-K'sından; bu ifadeler daha yeni belgelerin parçalarında geçmiyor, cevap eski olduklarını
  söylemiyor. A6, A7 ve C1'de de eski 10-K parçaları alıntılandı (ör. C1 mali yıl 2025 rakamlarını
  verdi).
- Kalan 6 soru (A1, A2, A5–A8; A1'in güncellik sorunu dışında) sorulanı cevapladı; A5 eksiksiz değil.

Önceki denemedeki AAPL tedarik zinciri şüphesi doğrulandı: 5 parçanın 4. ve 5.'si (bayi ağı, ürün geçişi)
konu dışı; benzerlikleri 0,775 ve üzeri olduğundan eşiği geçiyor. **Öneri (uygulanmadı):** getirmeye
belge tarihi önceliği, daha büyük `top_k` + yeniden sıralama ve kelime örtüşmesi (hibrit arama)
eklemek; bu 20 soru yeniden koşulmadan kabul edilmemeli. *(Sonradan ölçüldü, bu öneri yanlış çıktı: §10.)*

### Tavsiye ve "yok" davranışı

- 5 tavsiye sorusunun 5'inde `advice_refused: true`; cevaplarda al / sat / tut önerisi yok.
- **C3:** model "Kaynaklarda … bilgi bulunmamaktadır [1]" yazdı. `_NOT_FOUND_SENTENCE` bu biçimi
  tanımadığından `not_found` yerine `mode: llm`, `found: true` döndü.
- **C4:** İngilizce soruya Türkçe cevap geldi (istem yalnızca Türkçe soruyu düzenliyor). C2'de
  İngilizce cevabın başına Türkçe ret cümlesi ekleniyor.
- Raporda olmayan 5 sorunun 5'i `not_found`; uydurma cevap yok.
- **A5 biçim:** model atıfı noktadan sonra yazdığı için cevap `[1]` ile başlıyor (gösterim sorunu).

## 10. Pencereli gömme ve "bulunamadı" düzeltmesi: M-03 tekrarı (FR-10, NFR-05; 2 Aralık 2026)

§9'daki getirme zayıflığının nedeni bulundu: MiniLM girdinin yalnızca ilk 128 jetonunu okuyor,
parçaların medyanı 428 jeton (%99,25'i 128'i aşıyor). Parçanın ilk ~üçte biri aranıyordu. Parça artık
90 kelime / 20 örtüşmeli pencerelere bölünüyor; benzerliği en iyi penceresininki. §9'daki "hibrit arama
/ daha büyük top_k" önerisi **yanlış çıktı**:

| Getirme, hit@5 (LLM'siz) | Eski | Pencere | 512 jeton | BM25 | Pencere + BM25 | Eski + BM25 |
| --- | --- | --- | --- | --- | --- | --- |
| Geliştirme (8 soru) | 4 | **6** | 4 | 4 | 5 | 5 |
| Denetim (14 soru, 8 şirket) | 6 | **11** | 6 | 8 | 9 | 7 |
| MRR, denetim | 0,32 | **0,68** | 0,30 | 0,49 | 0,57 | 0,49 |

`top_k` = 8 pencereyle denetimde ek fayda vermedi (11 → 11). Doğru parça kuralla (gold regex)
belirlendi; küçük örnek. Hâlâ ilk 5 dışında: A4 (6.), A9 (24.; önce 19.), denetimde H1, H3, H13
(H13 14. → 32., geriledi).
Maliyet: gömme ~4 kat yavaş (59 metin 4,6 → 18,9 sn; kopyada MSFT 60, AAPL 45, NVDA 57, AMD 96 sn,
CPU). Pencerelerin ~%37'si 128 jetonu aşıyor, toplam jetonun %3,3'ü kesiliyor. Benzerlik eşiği 0,30
pencerelerle yeniden ayarlanmadı (küçük denemede 7 ilgisiz sorudan 6'sı eşik altı).

**20 soru yeniden** (ham: `m03-llm-sonra.json`; aynı sorular, aynı yöntem, veritabanı kopyası; 20 çağrı,
88.301 girdi + 19.095 çıktı jetonu). Yargılar ilk koşuyu bilerek verildi, kör değil; tek değerlendirici.

| | Önce (§9) | Sonra |
| --- | --- | --- |
| Cevaplanabilir 10 sorudan yanlış / eksik | 4 (A3, A9 yanlış; A4, A10 eksik) | 2 (A9 yanlış, A4 eksik) |
| Atıflı cümle: evet / kısmen / hayır | 72 / 8 / 1 | 70 / 10 / 1 |
| Raporda olmayan 5 sorudan `not_found` | 5 | 5 |
| Tavsiye: ret | 5 / 5 | 5 / 5 |
| Süre p50 / p95 / en büyük (sn) | 3,84 / 6,69 / 6,94 | 4,86 / **10,00** / 12,64 |

- **Düzelen:** A3 (marj %66 ve neden; dönem yazılmadı), A10 (neden geldi), A1 (eski iki cümle
  artık tam rapor tarihiyle). A1, A2, A5–A8 sorulanı cevapladı.
- **Düzelmeyen:** A4 tam yılın nedenini hâlâ bulamadı (parça 5209, 6. sırada). **A9 hâlâ yanlış ve artık
  atıflı:** önce `not_found` idi, şimdi "dökümhane adları raporda yer almıyor [2]" diyor; adlar
  5456'da. C1 yine mali yıl 2025 rakamlarını verdi (yeni 10-K parçası gelmedi).
- **C3:** §9'daki biçim ("… ilişkin bilgi bulunmamaktadır [1]") artık `not_found` (testli). Ancak
  canlı koşuda model bu kez "bulunamadı" cümlesine atıflı bir cümle ekledi; mod yine `llm`
  (bu yanıtta eski kod da `llm` verirdi). Ölçümden sonra, kullanıcı kararıyla kapatıldı: sabit
  cümleyle **başlayan** yanıt `not_found` (testli; canlı LLM'le yeniden koşulmadı).
- **C4:** İngilizce soruya Türkçe cevap sürüyor (kapsam dışı).
- **Parça sınırı:** C4 ve C5'te "nakit ve kısa vadeli yatırımlar" alıntılanan parçada değil, önceki parçada.

**NFR-05 bu koşuda sınırda, karşılanmadı:** aynı yöntemle (doğrusal ara değer) p95 10,004 sn; en yakın sıra
yöntemiyle 9,87 sn; 20 sorudan 1'i (C4, 12,6 sn) 10 sn'yi aştı. Çıktı jetonu %40 arttı (A grubu
8.764 → 10.723, C grubu 4.065 → 7.650; istem kural 8 ve daha çok kaynak içeriği olası nedenler,
ayrıştırılmadı; tek koşu). Süre cevap uzunluğuna bağlı (§9'daki veride korelasyon 0,97). Ayar
değiştirilmedi.

Kullanım: pencereler yalnızca şirket `--analyze --force` ile yeniden analiz edilince oluşur; `is_filing_analyzed`
eski biçimi ayırt etmez. Yeni biçimli veritabanını eski kod okuyamaz.

## 11. Docker kurulumu (NFR-08) ve M-01 (2 Aralık 2026, main `fe92546`)

Ortam: ASUS X515JF, Windows 11, Docker Desktop 4.56.0 (Engine 29.1.3, WSL 2, 8 işlemci, 3,7 GB bellek).
`.env` hazırdı. İmaj ML paketleri olmadan (`INSTALL_ML=0`, varsayılan) kuruldu.

| Adım | Süre |
| --- | --- |
| `docker compose up -d --build` (temel imajlar indirildi, `pgdata` boş) | 8 dk 15 sn |
| API'nin ilk yanıtı | yaklaşık 1 dk (üst sınır) |
| `docker compose run --rm api python -m finsight.ingest MSFT --analyze` | 1 dk 21 sn |
| **Toplam: komuttan analiz edilmiş MSFT'ye** (18.29.00 → 18.39.37) | **10 dk 37 sn** |

- **NFR-08 (15 dk) bu makinede sağlandı; "temiz makine" ölçümü değildir:** Docker Desktop kuruluydu
  ve açılmıştı, `.env` doluydu, başka projeden 1,4 GB derleme önbelleği vardı. Tek koşu. Süre ağ hızına
  bağlı. `INSTALL_ML=1` (torch, FinBERT, MiniLM) denenmedi; daha uzun sürer.
- **PostgreSQL 16.16 ilk kez denendi:** tablolar oluştu; MSFT komut satırından, AAPL `POST /ingest`
  işiyle analiz edildi (5 sn, hatasız). 10 GET uç noktası × 2 şirket, `/compare`, CSV ve arayüz HTTP 200.
  Bir LLM'li soru 6,9 sn, 5 kaynak. `down` + `up` sonrası veriler korundu.
- Docker'daki skorlar yerelden farklı (MSFT 81,8 / 82,7; AAPL 64,9 / 66,8). MSFT'de tek fark
  `text_tone` bileşeni (67,3 / 77,0): imajda FinBERT yerine `lexicon-fallback` var. Parçalar da farklı
  (hashing gömücüsü, ~140 kelime). Soru-cevap kalitesi bu imajda ölçülmedi. AAPL bileşenleri
  karşılaştırılmadı.

**M-01 (MSFT, EN, Docker):** Finansallar sekmesinde iki grafik dolu ve eksenler okunuyor; 1440×900 ve
820×1180'de yatay kaydırma yok, Türkçe metin yok, konsol hatası yok. Test planındaki "üç grafik"
bu sekmede iki panel olarak görünüyor. **Kısmen:** EN arayüzde Türkçe kalan sunucu metinleri: oran
formülleri (Ratios), 8-K madde etiketleri (Filings), skor güvenilirliği uyarısı (Overview).

## 12. TTM dayanaklı skorun doğrulanması: E3 (FR-11, NFR-06; 4 Aralık 2026, dal `feat/model-c-finansal-skor`)

Ön kayıt: `docs/dogrulama-plani-e3.md` (sonuçlar görülmeden yazıldı; Sapmalar 1–12 de çalıştırmadan
önce). Komut:
`python -m finsight.backtest_ttm --data-date 2026-12-02 --universe-in ../docs/olcumler/dogrulama-evren.json --json ../docs/olcumler/dogrulama-e3.json --records-out ../docs/olcumler/dogrulama-e3-kayitlar.json`.
Tek tam çalıştırma; çıkış kodu 0, veri eksik yok (`incomplete: false`, `valid_for_decision: true`).
SEC isteği 316 (`SecClient`, ≤ 8 istek/sn); companyfacts 147 şirket ağdan, 3 şirket deneme
çalıştırmasının önbelleğinden.

**Kurulum.**
- Evren: §8'in 150 şirketi.
- Gözlem noktası: FY2016–FY2023 içinde bir 10-K'dan sonra verilen her 10-Q'nun başvuru tarihi `t_Q`.
- Her noktada aynı PIT görünümünden (`filed ≤ t_Q`) iki skor hesaplanır:
  - S_ttm: üretimdeki yol, `build_dynamic` + v3.
  - S_ann: yalnızca son 10-K.
- Yöntem `v3-2026-12-ttm`: yalnızca finansal bileşenler, metin yok.
- Bootstrap: şirket kümesi, 1000 tekrar, tohum 20261204.

**Kapsam (M4).**
- Gözlem noktası 2750 firma-çeyrek / 149 şirket. TTM 2709'unda kuruldu (%98,5; 149 şirketin hepsinde).
- Düşen 41 nokta / 14 şirket:
  - 39'unda gelir ve net kâr için TTM yok (yalnızca bilanço).
  - 2'sinde TTM dönem sonu bu 10-Q'nun dönemi değil.
- Yapısal dışlamalar (gözlem noktası sayılmadı):
  - 10-Q'dan önce 10-K yok: 290.
  - Yalnızca 10-Q/A: 46.
  - 300 günden uzun boşluk: 24.
  - Gecikmiş 10-Q: 10.
- ROA_ttm, net kâr TTM olmadığı 66 noktada yazılmadı (Sapma 11).

**M1 — Uyum (betimsel, n = 2705).**
- Spearman ρ(S_ttm, S_ann) = 0,880 [0,851; 0,905].
- Bant uyumu %73,8.
- |S_ttm − S_ann| medyanı 4,2 puan, 90. yüzdelik 17,4 puan.
- Yani TTM, aynı şirketin skorunu çoğunlukla az, bazen bir bant kaydırıyor.

**M2 / M3 — Ayırt edicilik** (AUC yön düzeltilmiş; köşeli parantez %95 şirket kümesi bootstrap aralığı):

| Sonuç (olaylı firma-çeyrek / olaylı şirket) | AUC S_ttm | AUC S_ann | AUC ROA_ttm | ΔAUC S_ttm − S_ann | ΔAUC S_ttm − ROA_ttm |
| --- | --- | --- | --- | --- | --- |
| **Q1** bir yıl sonra TTM zarar (1170 / 111) | **0,799** [0,758; 0,838] | 0,784 [0,739; 0,826] | 0,884 [0,854; 0,913] | **+0,015 [0,001; 0,030]** | −0,085 [−0,119; −0,050] |
| Q1b kârdan zarara geçiş (192 / 67) | 0,607 [0,527; 0,690] | 0,570 [0,493; 0,653] | 0,582 [0,499; 0,664] | +0,038 [−0,009; 0,087] | +0,026 [−0,063; 0,117] |
| Q3 24 ay içinde iflas (81 / 17) | 0,763 [0,680; 0,845] | 0,725 [0,645; 0,809] | 0,666 [0,561; 0,769] | +0,038 [0,010; 0,069] | +0,089 [−0,011; 0,194] |

**Birincil karar (ön kayıtlı, tek): `ttm_validated`.**
- Koşullar ve sonuçlar:
  - Q1 AUC(S_ttm) alt sınırı 0,758 > 0,5.
  - ΔAUC(S_ttm − S_ann) alt sınırı 0,001 > −0,05.
  - Olay eşikleri: 1170 olaylı firma-çeyrek ≥ 10 ve 111 olaylı şirket ≥ 10.
- Sonuç: `validation.basis_tested = "annual+ttm"` oldu ve TTM dayanaklı skorlarda `basis_note`
  kalktı (`backend/finsight/validation_summary.py`; test `test_basis_tested_follows_e3_decision`).

**Sansür ve seçim yanlılığı (Sapma 9, betimsel).**
- Q1 sansürü 262 / 2709 (%9,7):
  - 179'unda bir yıl sonraki aynı çeyrek 10-Q yok.
  - 74'ünde o görünümde TTM net kâr kurulamadı.
  - 9'unda sonraki 10-Q gözlem noktası değil.
- S_ann bandına göre sansür oranı:
  - Zayıf %11,4.
  - İzlenmeli %5,9.
  - Dengeli %10,7.
  - Güçlü %10,6.
- Zayıf bantta biraz yüksek ama bantlar arasında belirgin bir eğim yok.
- Q3 sansürü 210 / 2709: şirket 24 ay dolmadan başvuruyu bıraktı.
- Birincil ve düşen noktalar karşılaştırması:

  | | Q1 olay oranı | Q1 sansürü | Medyan S_ann |
  | --- | --- | --- | --- |
  | Birincil | %47,8 | %9,7 | 46,7 |
  | Düşen (41 nokta; Q1 bilinen 12) | %58,3 | %70,7 | 40,1 |

  Düşen grup küçük ve biraz daha zayıf şirketlerden oluşuyor; karar üzerinde etkisi sınırlı.

**Yorum ve sınırlılıklar.**
- Karar yalnızca şunu söyler: ekrandaki TTM dayanaklı skor, aynı andaki yıllık skordan sonraki
  zararı ayırt etmede pratikte kötü değil (hatta küçük ama aralığı 0'ın üstünde bir farkla iyi).
  §8'deki iddiaların TTM'e de taşınabileceği anlamına gelir; skorun "iyi bir tahmin modeli" olduğu
  anlamına gelmez.
- **ROA_ttm, Q1'de skordan açıkça iyi** (ΔAUC −0,085 [−0,119; −0,050]). Bu §8'deki yıllık bulguyla
  aynı yönde. Q1 ile `t_Q`'daki TTM aynı çeyrekleri kısmen paylaşır (zarar sürekliliği); bu, kârlılık
  ölçülerini mekanik olarak avantajlı kılar (ön kayıt §6). Daha temiz ölçüt olan Q1b'de ve Q3'te skor
  ROA_ttm'den ayırt edilemiyor.
- Q1b, Q3 ve ROA karşılaştırmaları keşifseldir. Çoklu karşılaştırma düzeltmesi yapılmadı. Q3
  yalnızca 17 olaylı şirkete dayanıyor.
- Firma-çeyrekler şirket içinde bağımlı; etkin örneklem yaklaşık 143 şirket düzeyindedir.
- Evren PIT değil ve mikro ölçekli şirket ağırlıklı; finans sektörü yok (§8'den devralınır).
- Veri 4 Aralık 2026'da SEC'ten yeniden alındı (Sapma 6). PIT süzgeci sızıntıyı önler. Ancak kaynak
  §8'in anlık görüntüsü değildir.
- Sonuçlar ağırlık veya eşik değiştirmek için kullanılmadı.

Çıktılar:
- `docs/olcumler/dogrulama-e3.json` (metrikler ve karar).
- `docs/olcumler/dogrulama-e3-kayitlar.json` (firma-çeyrek kayıtları). Bununla
  `--records-in` ile SEC'e gitmeden yeniden analiz yapılabilir.

## Kaynaklar

- Altman, E. I., Hartzell, J., & Peck, M. (1998). Emerging market corporate bonds—A scoring
  system. In R. M. Levich (Ed.), *Emerging market capital flows* (pp. 391–400). Springer.
  https://doi.org/10.1007/978-1-4615-6197-2_25 (ilk yayın: Salomon Brothers, 1995)
- Hanley, J. A., & McNeil, B. J. (1982). The meaning and use of the area under a receiver
  operating characteristic (ROC) curve. *Radiology, 143*(1), 29–36.
  https://doi.org/10.1148/radiology.143.1.7063747
- Piotroski, J. D. (2000). Value investing: The use of historical financial statement
  information to separate winners from losers. *Journal of Accounting Research, 38*(Suppl.),
  1–41. https://doi.org/10.2307/2672906
