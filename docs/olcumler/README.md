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
- Not: Windows konsolunda betik çıktı kodlaması yüzünden (`→` karakteri, cp1254) çöküyor;
  `PYTHONIOENCODING=utf-8` ile çalıştırıldı. Betik düzeltilmeli.
