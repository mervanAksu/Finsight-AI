# Oturum devri (2 Aralık 2026)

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
| Testler / kapsam | 1024 geçti, 1 xfail; satır kapsamı %94,9 (dal `feat/fr07-ayiklama` sonrası 1184 geçti) |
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
- `.env` depo kökünde; `SEC_USER_AGENT` tanımlı. LLM anahtarı (Anthropic) 2 Aralık 2026'da eklendi.
- Veritabanı: `backend/finsight.db` (SQLite, 14 tablo). Önbellek: `backend/.sec_cache`.
- Çalıştırma:
  1. `frontend` klasöründe `npm run build`.
  2. `backend` klasöründe `uvicorn finsight.api:app`.
  3. Tarayıcıda http://127.0.0.1:8000 açılır. `0.0.0.0` adresi Host denetimi tarafından reddedilir.
- GPU: kart MX130 ya da MX330 olabilir, doğrulanmadı (`nvidia-smi` ile kontrol edilmeli). torch 2.15
  bu kartlar için CUDA paketi yayımlamıyor; ekran kartını kullanmak için torch 2.14 + cu126
  gerekir. fp16 bu kartlarda hız kazandırmaz. Bu adım isteğe bağlı.
- Windows'ta tam `pytest` (30 Kasım 2026, dc47560): 1011 geçti, 2 xfail, atlanan yok; commit
  1223ffc düzeltmeleri doğrulandı. `fix/p0-dogruluk` dalında: 1023 geçti, 2 xfail.
- `ruff` 0.17.6 kurulu (30 Kasım 2026).
- `tests/security/test_attack_parsing.py` içindeki eski 1 sn'lik SEC-08 zaman testleri makine
  yüklüyken (paralel ajanlar) ara sıra düşer; tek başına geçer.

## Verilmiş kararlar (tekrar tartışma)

- **TTM kuralları:**
  - Yalnızca yıllık serinin birincil XBRL etiketi kullanılır; başka etikete geçilmez.
  - Yeniden düzenlenmiş karşılaştırma değerinde en son başvuru esas alınır ve `restated` olarak
    işaretlenir.
  - `basis` alanı yalnızca gelir veya net kâr gerçekten TTM ise `"ttm"` olur.
- int8 kuantizasyon reddedildi: olumsuz cümlelerin %74'ü nötr çıktı.
- COT verisinin skora eklenmesi önerilmedi; tavsiye niteliği taşıyor ve kapsam dışı.
- `financial_ratio` tablosu kaldırıldı; oranlar her istekte hesaplanıyor. `models.py`'de 14 tablo
  var; raporlarda bu sayı kullanılmalı.
- LLM bağlandı: Anthropic (`claude-haiku-5-5`, çaba `low`, sınır 4000 jeton). Diğer seçenek:
  `OPENAI_BASE_URL` üzerinden Gemini veya Groq.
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
   - ~~Eski (v1) skorların yenilenmesi~~ yapıldı (30 Kasım, dal `feat/fr07-ayiklama`):
     9 şirket `python -m finsight.ingest <T> --analyze --force` ile yeniden analiz edildi;
     hepsi v2 yöntemi, 6 bölüm, risk farkı ve çeyreklik veri. Yeni skorlar: INTC 51,2,
     AAPL 66,8, AMD 84,2, COHR 58,9, NFLX 78,7, NVDA 89,8, WVE 44,0, MSFT 82,7, PLTR 93,7.
     Önceki veritabanı yedeği: `backend/finsight.backup-20261130-fr07.db`.
   - FR-05 QoQ yapıldı (aşağıda 3. madde).
3. ~~FR-05 QoQ~~ (PR #4, main). ~~FR-16 PDF~~ yapıldı: şirket sayfasında "PDF olarak kaydet"
   (tarayıcı yazdırma; tüm sekmeler, kaynak başvurular, uyarı). CSV zaten vardı.
   ~~Zorla yeniden analiz~~ (sözleşme v1.8): `POST /ingest {"force": true}` ve arayüzde
   "Yeniden analiz et" (yalnızca analiz edilmiş şirketlerde). Tazelik bandındaki "Güncelle"
   yalnızca yeni rapor varken görünür ve artımlıdır; eski analizi yenilemez.
4. Manuel doğrulamalar:
   - ~~XBRL ↔ 10-K tabloları~~: MSFT, AAPL, NVDA, AMD → `tests/test_golden_financials.py`.
     AMD notu: OCF durdurulan faaliyetleri içerir, capex yalnızca sürdürülen faaliyetler
     (XBRL etiketi böyle); FCF marjı bu karışımı taşır. Karar verilmedi.
   - ~~FR-07 bölüm ayıklama, 10 şirket~~: önce 8/10, sonra 10/10
     (`docs/olcumler/fr07-bolum-dogrulama.md`). Intel ve JPM "Item" başlığı kullanmıyordu
     (çapraz referans dizini); çıplak başlık yedeği eklendi. İki inceleme turu.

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
7. ~~LLM ölçümü (M-03)~~ yapıldı (2 Aralık 2026, `docs/olcumler/README.md` §9): NFR-05 karşılandı
   (p95 6,7 sn; 20 soru, tek kullanıcı), sadakat 72 evet / 8 kısmen / 1 hayır. Getirme düzeltildi
   (pencereli gömme, sözleşme v1.11, §10): yanlış / eksik cevap 4 → 2; ikinci koşuda p95 10,0 sn
   (**NFR-05 sınırda, karşılanmadı**). Açık: A9 (yanlış yokluk iddiası), A4, eski 10-K parçaları (C1),
   C3'ün "bulunamadı + atıflı cümle" biçimi, C4 (İngilizce soruya Türkçe cevap).
   **Yapılacak:** gerçek veritabanında her şirket için `python -m finsight.ingest <T> --analyze --force`
   (eski kayıtlar çalışır ama iyileşmez; yeni biçimi eski kod okuyamaz, önce yedek alınmalı).

Skor güvenilirliği (2 Aralık 2026, dal `feat/skor-guvenilirlik`, sözleşme v1.9):
- ChatGPT incelemesinden çıkan plan: A (Monte Carlo yöntem belirsizliği) ve D (yanıltıcı
  olabilecek koşul uyarıları) yapıldı. `finsight/reliability.py`; skor kaydında `reliability`;
  arayüzde "Skor güvenilirliği" kartı. Puan, ağırlık ve eşikler değişmedi.
- Ölçüm: `docs/olcumler/README.md` §7. Ana bulgu: aralık 8–13 puan; göstergelerin %65'i eşik
  dışında (tavan etkisi).
- Kullanıcının veritabanında çalıştırıldı (2 Aralık, v2.1): `python -m finsight.reliability`
  (SEC'e gitmez; her şirkete aynı toplamlı yeni skor kaydı yazar). Çalıştırılmazsa kart
  "yeniden analiz edin" der.
- COHR dönem uyumsuzluğu düzeltildi (yöntem `v2.1-2026-12-ttm`, sözleşme v1.9.1): TTM'si
  olmayan kalemde yalnızca son mali yılın yıllık değerine düşülür. Yalnızca COHR değişti:
  58,9 → 61,6. Kullanıcının veritabanında `python -m finsight.reliability` çalışınca yeni
  sürümle yazılır.
- Paket B + C yapıldı (2 Aralık, dal `feat/skor-dogrulama`; ön kayıt `docs/dogrulama-plani.md`,
  sonuç `docs/olcumler/README.md` §8). 2016 evreninden 150 şirket + 35 iflas. AUC: sonraki yıl
  zarar 0,82, iflas 0,77; bantlar tekdüze. ROA'dan üstün değil (sonraki yıl zararda ROA daha iyi);
  kârdan zarara geçişte Z″'dan yüksek (keşifsel, düzeltmesiz). Ağırlık / eşik değiştirilmedi. Araçlar: `finsight.backtest`,
  `finsight.bench_validity` (+ `pit`, `academic_scores`, `validation_*`).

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

Dış inceleme (2 Aralık 2026, başka model; dal `fix/dis-inceleme`, sözleşme v1.10):
- Düzeltildi: karışık dayanaklı TTM oranı (yöntem `v2.2-2026-12-ttm`), `/ask` sayı / cümle /
  "bulunamadı" doğrulaması, `Source.parts` alanları, `force` silme sırası, ölü alias kilidi,
  `collect_all` yeniden deneme ölçütü, Ç4 türetme, `mc-v2`, `xbrl_pending` gösterimi, küçükler.
- Kod değişmedi, sınırlılık yazıldı: evren seçimi PIT değil, `risk_added` ham sayı,
  `risk_net_tone` yalnızca yedek, yıllık modda `restated_data` uyarısı yok, EN arayüzde sunucu
  metinleri Türkçe, Alembic yok.
- `python -m finsight.reliability` kullanıcının veritabanında çalıştırıldı (mc-v2; 9 şirketin toplamı aynı).
