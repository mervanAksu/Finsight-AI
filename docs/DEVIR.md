# Oturum devri (30 Kasım 2026)

Yeni oturum önce `CLAUDE.md`'yi, sonra bu dosyayı okur. Ayrıntı gerektiğinde yalnızca ilgili
belgeyi açar; tüm `docs/` klasörünü baştan okumaz.

## Proje nerede

- Rapor durumu (bölüm şablonu: `docs/kaynak/Tasarim_ara_raporlar_sablonu.docx`):
  - 1. ara rapor teslim edildi (`docs/raporlar/01-…`).
  - 2. rapor kaçırıldı (kullanıcı: "önemli değil").
  - 3. rapor ("Uygulama ve Geliştirme") Claude Docs'ta yazıldı:
    https://claude.ai/artifact/GXNy1hXWu2KPNMAuhM7tF5. Yer tutucular: ad, danışman, tarih,
    gerçek MSFT ekran görüntüleri.
  - 4. rapor ("Sonuçlandırma ve Değerlendirme") henüz yazılmadı. Şablon şunları istiyor:
    kapsamlı testler (fonksiyonel, kullanıcı, performans ve yük), sonuçların yorumu, hedeflerin
    gerçekleşme oranı, nihai mimari.
- Aşama 4 geliştirmesi bitti ve GitHub'da (`mervanAksu/Finsight-AI`, main). Özet ve kullanıcı
  komutları: `docs/asama4-durum.md`.
  - **Güncel veri (TTM):** sözleşme `docs/asama4-sozlesme.md`.
  - **Tazelik:** `/freshness`, `python -m finsight.refresh`.
  - **Performans:** `docs/performans-asama4.md`.
  - **Güvenlik:** `docs/guvenlik/` (denetim, saldırı simülasyonu, düzeltmeler; iki inceleme turu).
  - **Arayüz:** "Dipnotlu tablo" tasarım dili (`.claude/skills/ui-design-system/SKILL.md`).
  - **Test planı:** `docs/test-plani-asama4.md`; yük testi aracı `finsight.bench_api`.

## Gerçek ölçümler (kullanıcı bilgisayarı, 25 Kasım 2026)

Ortam: ASUS X515JF, CPU. MSFT analizinde kullanılan modeller FinBERT ve çok dilli MiniLM; ikisi de
tam model.

| Ölçüm | Değer |
| --- | --- |
| Skor | 82,7 Güçlü; TTM, dönem sonu 2026-09-30, dayanak 10-Q 0001193125-26-436133 |
| Önceki skor (19 Kasım, yıllık veri) | 83,9; dönem sonu 2026-06-30 |
| Risk farkı | 25 eklenen, 8 çıkarılan, 25 değişen, 52 aynı paragraf |
| Cümle sayıları | 685 / 751 / 719 |
| Toplam analiz | 126,2 sn |
| Duygu analizi | 79,7 sn, model hızı 14,8 cümle/sn |
| Gömme | 14,8 sn |
| Model yükleme | 28,2 sn |

Önceki ölçüm olan 193,7 sn, cümle önbelleği kapalıyken alınmıştı; bu değerle doğrudan
karşılaştırılmaz.

30 Kasım 2026 ölçümleri (ayrıntı ve ham JSON: `docs/olcumler/README.md`):

| Ölçüm | Değer |
| --- | --- |
| Testler / kapsam | 1024 geçti, 1 xfail; satır kapsamı %94,9 |
| `bench_pipeline` (MSFT, önbelleksiz) | 176,2 sn; duygu %88,6, 13,7 cümle/sn; model yükleme 78,9 sn |
| Yük testi (10 kullanıcı), önce | NFR-04 sağlanmadı: özet ekranı p95 3,09 sn (`/ask` hariç 2,44 sn) |
| | NFR-05 başarılı isteklerde sağlandı: p95 1,56 sn; `/ask` hataları hep 429 (SEC-03 sınırı) |
| Yük testi, önbellek sonrası (`perf/nfr04-onbellek`) | NFR-04 sağlandı: özet ekranı p95 434 ms; 73,9 istek/sn |
| | `/ask` sınırı 600/dk iken: 0 hata, özet p95 743 ms, `/ask` p95 2,76 sn → NFR-05 sağlandı |
| `attack_sim` | 10 engellendi, 1 bilinçli açık (SEC-01/A03), 4 atlandı |

Henüz alınmadı: kullanıcı testi (SUS), kurulum süresi (NFR-08).

## Kullanıcı ortamı (Windows)

- Python 3.12, sanal ortam yok; paketler ortak Python'a kurulu.
- Sürümler: numpy 2.5, scipy 1.18, scikit-learn 1.9, pandas 3.1, torch 2.15+cpu.
  - Streamlit, 3'ten eski bir pandas istiyor; bu uyarı FinSight'ı etkilemez.
- `.env` depo kökünde; `SEC_USER_AGENT` tanımlı. LLM anahtarı yok, kullanıcı en sona bıraktı.
- Veritabanı: `backend/finsight.db` (SQLite, 13 tablo). Önbellek: `backend/.sec_cache`.
- Çalıştırma:
  1. `frontend` klasöründe `npm run build`.
  2. `backend` klasöründe `uvicorn finsight.api:app`.
  3. Tarayıcıda http://127.0.0.1:8000 açılır. `0.0.0.0` adresi Host denetimi tarafından reddedilir.
- GPU: kart MX130 ya da MX330 olabilir, doğrulanmadı (`nvidia-smi` ile kontrol edilmeli). torch 2.15
  bu kartlar için CUDA paketi yayımlamıyor; ekran kartını kullanmak için torch 2.14 + cu126
  gerekir. fp16 bu kartlarda hız kazandırmaz. Bu adım isteğe bağlı.
- Windows'ta tam `pytest` (30 Kasım 2026, dc47560): 1011 geçti, 2 xfail, atlanan yok; commit
  1223ffc düzeltmeleri doğrulandı. `fix/p0-dogruluk` dalında: 1023 geçti, 2 xfail.
- `ruff` kullanıcı Python'unda kurulu değil (`pip install ruff` gerekir).

## Verilmiş kararlar (tekrar tartışma)

- **TTM kuralları:**
  - Yalnızca yıllık serinin birincil XBRL etiketi kullanılır; başka etikete geçilmez.
  - Yeniden düzenlenmiş karşılaştırma değerinde en son başvuru esas alınır ve `restated` olarak
    işaretlenir.
  - `basis` alanı yalnızca gelir veya net kâr gerçekten TTM ise `"ttm"` olur.
- int8 kuantizasyon reddedildi: olumsuz cümlelerin %74'ü nötr çıktı.
- COT verisinin skora eklenmesi önerilmedi; tavsiye niteliği taşıyor ve kapsam dışı.
- `financial_ratio` tablosu kaldırıldı; oranlar her istekte hesaplanıyor. Raporlarda doğru sayı
  "13 tablo"dur.
- LLM ileride bağlanacak. Seçenekler: Anthropic (claude-haiku) ya da `OPENAI_BASE_URL` üzerinden
  Gemini veya Groq.
- Kalan güvenlik maddeleri bilinçli olarak açık:
  - SEC-01/A03: Origin başlığı olmayan gövdesiz POST, curl ile aynı isteğe denk.
  - SEC-15 30 Kasım 2026'da kapandı (`frontend/package-lock.json` + Dockerfile `npm ci`).
    Bağımlılık eklerken/güncellerken kilit dosyası da commit edilir.

## Açık işler (öncelik sırası)

1. ~~Windows `pytest` doğrulaması~~ (yapıldı, yukarıda).
2. ~~4. rapor ölçümleri~~ (yapıldı, yukarıda). Ortaya çıkan işler (dal `perf/nfr04-onbellek`):
   - ~~NFR-04 görünüm önbelleği~~ yapıldı: `finsight/view_cache.py` + `repo.sentiment_version`.
   - ~~CLI'lerin Windows kodlama çökmesi~~ yapıldı: `finsight/console.safe_stdio`.
   - P1 (dal `feat/skor-kapsam`): skora `coverage` / `applicability` alanları, `/compare`
     `score_notes` (sözleşme v1.6), arayüzde gösterim; `finsight.bench_score` duyarlılık
     analizi (`docs/olcumler/README.md` §6: sıralama kararlı, eksik bileşen en etkili,
     sınıra yakın bant kırılgan).
   - Kayıtlı skorların çoğu (AAPL, AMD, COHR, NFLX, NVDA, WVE) Aşama 4 öncesi yöntemle (v1,
     MD&A tonu son 10-K'dan); arayüzde "Güncelle" ile yeniden analiz edilince v2'ye geçer
     (`/compare` artık bunu "farklı yöntem sürümü" notuyla gösteriyor). 4. rapor ekran
     görüntülerinden önce yapılmalı.
   - FR-05 QoQ yapıldı (aşağıda 3. madde).
3. ~~FR-05 QoQ~~ (dal `feat/fr05-ceyreklik`; sözleşme v1.7, `xbrl.extract_quarterly`,
   `company.quarterly` JSON sütunu — tablo sayısı 13 kaldı). Mevcut şirketlerde veri
   "Güncelle" ile çekilince görünür. Sırada: FR-16 PDF dışa aktarma.
4. Manuel doğrulamalar:
   - XBRL ↔ 10-K tabloları: MSFT (FY2026 10-K + Q1 FY2027 10-Q) ve AAPL (FY2026 10-K) için
     yapıldı → `tests/test_golden_financials.py` (12 kalem × 3 yıl, 10 oran, TTM). Diğer
     şirketler (NVDA, AMD, NFLX…) aynı yöntemle eklenebilir.
   - FR-07: bölüm ayıklamanın 10 şirkette doğrulanması.

P0 inceleme bulguları (30 Kasım, ChatGPT ↔ Claude karşılaştırması; dal `fix/p0-dogruluk`):
- B1 yapıldı: `debt_to_equity` etiketi "Yükümlülük / özkaynak" (pay toplam yükümlülük; anahtar
  API uyumluluğu için aynı).
- B3 yapıldı: kapanışta kuyruktan iptal edilen iş veritabanında hata olarak kapanır, şirket
  kilidi silinir (`JobRunner.shutdown(session_factory=…)`, `repo.abandon_queued_jobs`).
- B4 yapıldı: altın değer testleri (yukarıda).
- Sırada (P1): skora `coverage` alanı, finans sektörü (SIC 6000–6799) uyarısı, skor duyarlılık
  analizi (`bench_score`); risk değişimi göstergesinin paragraf sayısına oranlanması kararı.
5. Kullanıcı testi (5–8 kişi, SUS).
6. 4. raporun yazımı (Claude Docs). Rapor 3'teki yer tutucular da doldurulmalı.
7. LLM entegrasyonu: en son.

## Çalışma tuzakları

- Bulut oturumunda PyPI, npm ve SEC'e erişim yok; FastAPI ve SQLAlchemy kurulamıyor.
  - Paketleri GitHub'dan klonlayıp kurma girişimi daha önce engellendi; tekrar deneme.
  - API ve veritabanı testleri yalnızca kullanıcı bilgisayarında koşar. Bu kod yollarında
    "zihinsel çalıştırma" incelemesi yap.
- Kullanıcının pytest sürümü (9.2) bulut sürümünden yeni.
  - Test içinde `builtins` fonksiyonlarını kalıcı yamalama; yamayı yalnızca ilgili çağrı süresince
    uygula.
  - lxml Windows'ta farklı davranıyor; ayrıştırma hatasında bs4 yoluna düşülüyor.
- Kullanıcı Türkçe yazar, sonuçları ekran görüntüsüyle gönderir. Raporlar "insan eliyle
  hazırlanmış" akademik Türkçe olmalı.
