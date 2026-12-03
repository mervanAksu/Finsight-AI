# Kullanıcı testi için herkese açık oturum (NFR-11)

Katılımcılar geliştiricinin bilgisayarına erişemediği için sistem test oturumu boyunca bir
**Cloudflare hızlı tüneli** üzerinden internete açılır. Sunucu yine yalnızca bu bilgisayarda
(`127.0.0.1:8000`) çalışır; katılımcı tarayıcıda `https://<rastgele-ad>.trycloudflare.com`
adresini açar. Test planı: `test-plani-asama4.md` §7.

Neden bu yol:

- Önceden analiz edilmiş gerçek veriler (MSFT, AAPL ve diğerleri, `backend/finsight.db`) aynen
  kullanılır; bulutta yeniden kurmak ya da veri çekmek gerekmez.
- Ücretsizdir, hesap açmayı gerektirmez, HTTPS'i Cloudflare sağlar. Bu bilgisayarın portu
  modemden dışarı açılmaz.
- Plan zaten gözlemcili (think-aloud). Görüntülü görüşmede (Meet, Zoom, Teams) katılımcı kendi
  tarayıcısını kullanır ve ekranını paylaşır.

Sınırlamalar: adres her başlatmada değişir. Bilgisayar ve terminaller oturum boyunca açık
kalmalıdır. Sistemde kimlik doğrulama yoktur: adresi bilen herkes kullanabilir. Bu nedenle tünel
yalnızca oturum süresince açık tutulur.

## 1. Bir kez yapılacak hazırlık

```powershell
winget install --id Cloudflare.cloudflared
```

```powershell
cd C:\Users\mrvnn\Finsight\Finsight-AI\frontend; npm run build
```

- `.env` dosyasında `SEC_USER_AGENT` dolu olmalıdır (G-görevlerinde yeni şirket eklenirse
  gerekir). LLM'li soru-cevap için `ANTHROPIC_API_KEY` tanımlı olmalıdır. Tanımlı değilse
  soru-cevap çıkarımsal modda çalışır; bu durum test raporuna yazılır.
- Görevlerin şirketleri (MSFT, AAPL) analiz edilmiş ve güncel olmalıdır. Kontrol için:
  `http://127.0.0.1:8000` adresinde iki şirketin özet ekranını açın.
- Katılımcıya gönderilecek kısa metni (§4) hazırlayın.

## 2. Her oturumda

**Terminal 1 — tünel:**

```powershell
cloudflared tunnel --url http://127.0.0.1:8000
```

Çıktıdaki kutuda `https://<ad>.trycloudflare.com` biçiminde bir adres görünür; kopyalayın.

**Terminal 2 — sunucu** (depo kökünden, adres yerine kopyaladığınızı yazın):

```powershell
.\scripts\kullanici-testi-sunucu.ps1 -PublicUrl https://ornek-ad.trycloudflare.com
```

Betik (`scripts/kullanici-testi-sunucu.ps1`) şunları yapar:

| Ayar | Değer | Neden |
| --- | --- | --- |
| `FINSIGHT_ALLOWED_HOSTS` | tünel adı | Eklenmezse dış istekler **400** alır (DNS rebinding koruması, SEC-03) |
| `FINSIGHT_CORS_ORIGINS` | `https://<tünel adı>` | Tarayıcı `https` kökeni gönderir, sunucu ise isteği `http` üzerinden alır. Köken açıkça izinli olmazsa soru sorma ve şirket ekleme **403** alabilir (SEC-01) |
| `FINSIGHT_ASK_PER_MINUTE` | 20 | Tüm katılımcılar için toplam soru sınırı |
| `FINSIGHT_LLM_DAILY_LIMIT` | 150 | LLM maliyet tavanı. Dolunca cevaplar LLM'siz üretilir |
| `FINSIGHT_MAX_CONCURRENT_JOBS` / `_QUEUED_JOBS` | 1 / 2 | Yabancı biri adresi bulursa SEC'e giden yükü sınırlar |
| `FINSIGHT_QA_LOG` | 0 | Katılımcıların soruları veritabanına yazılmaz (gizlilik). Kaydetmek için `-LogQuestions` verin ve katılımcıya söyleyin |

Sunucu yalnızca `127.0.0.1`'e bağlanır; yerel ağdaki diğer cihazlar doğrudan erişemez.

**Kontrol** (katılımcı gelmeden önce, telefondan veya başka bir ağdan):

1. Tünel adresini açın: ana sayfa ve şirket listesi görünmeli.
2. MSFT → Soru sor sekmesinde bir soru sorun: cevap gelmeli. Sunucu açıldıktan sonraki ilk
   soru, gömme modeli yüklendiği için uzun sürebilir. Bu bekleme katılımcıya düşmesin diye
   kontrolü katılımcı gelmeden yapın. 403 alırsanız adres betiğe yanlış
   yazılmıştır; tünel yeniden başlatıldıysa adres değişmiştir.
3. Dil düğmesiyle EN'e geçin.

**Oturum sonunda:** iki terminalde de `Ctrl+C`. Adres hemen geçersiz olur.

## 3. Görüşme düzeni

- Katılımcı adresi **kendi** tarayıcısında (tercihen Chrome) açar ve ekranını paylaşır.
  Tablet görevleri (2 katılımcı) için tarayıcı penceresi ~820 px genişliğe daraltılır ya da
  gerçek tablet kullanılır.
- Ekran kaydı yalnızca katılımcının onayıyla alınır (§7.1 etik). Ad yerine K1…K8 kodu kullanılır.
- Gözlem formu ve SUS anketi (§7.3–7.4) gözlemcide kalır. SUS'u katılımcı isterse çevrim içi bir
  formda doldurabilir; formda ad sorulmaz.
- Aynı anda tek katılımcı önerilir. Birden fazla katılımcı aynı soru sınırını (dakikada 20)
  paylaşır.

## 4. Katılımcıya gönderilecek metin (örnek)

> Merhaba, FinSight AI kullanılabilirlik testine katıldığınız için teşekkürler. Görüşme saatinde
> şu adresi Chrome'da açın: https://… (adres görüşmeden hemen önce gönderilecek; görüşme
> bitince kapanır). Kurulum gerekmez. Test yaklaşık 30 dakika sürer; sizi değil sistemi ölçüyoruz.
> Sistem yatırım tavsiyesi vermez. Kayıt yalnızca onayınızla alınır ve adınız kullanılmaz.

## 5. Sorun giderme

| Belirti | Neden / çözüm |
| --- | --- |
| Sayfa "Host reddedildi" / HTTP 400 | Betiğe verilen adres tünel adresiyle aynı değil. Betiği doğru adresle yeniden başlatın |
| Soru sorunca / şirket eklerken 403 | Aynı neden (köken izni). `-PublicUrl` sonunda `/` olmasın |
| HTTP 429 | Soru veya iş sınırı doldu. Bir dakika bekleyin; gerekirse `-AskPerMinute 40` |
| Tünel adresi açılmıyor (1033 / 502) | Sunucu çalışmıyor veya port 8000'de başka bir süreç var. Terminal 2'yi kontrol edin |
| Cevaplar LLM'siz geliyor | `ANTHROPIC_API_KEY` yok ya da günlük sınır doldu (`-LlmDailyLimit`) |

## 6. Neden kalıcı bulut sunucusu değil?

Katılımcıların kendi zamanlarında, gözlemcisiz test yapması istenirse kalıcı bir sunucu
(Render, Fly.io, Hugging Face Spaces gibi Docker barındırıcıları) gerekir. Bu yol bu test için
seçilmedi, çünkü:

- Ücretsiz katmanlarda disk kalıcı değildir. Her yeniden başlatmada veritabanı boşalır ve
  şirketlerin SEC'ten yeniden çekilmesi gerekir.
- Bellek düşüktür (Render ücretsiz katmanda 512 MB): FinBERT ve MiniLM çalışmaz. Skorlar yedek
  modellerle farklı çıkar (`olcumler/README.md` §11: MSFT 81,8 / 82,7).
- Plan gözlemcili sesli düşünme yöntemiyle yapılıyor. Gözlemsiz testte süre ve hata ölçümü
  güvenilir olmaz.

Gerekirse Docker imajı (`Dockerfile`) bu barındırıcılarda çalışır. O durumda aynı üç ayar
(`FINSIGHT_ALLOWED_HOSTS`, `FINSIGHT_CORS_ORIGINS`, sınırlar) sunucunun alan adıyla verilmelidir.

## 7. GitHub deposunun herkese açık yapılması (ayrı konu)

Kullanıcı testi için deponun açık olması **gerekmez**. Depo değerlendirme veya teslim için
açılacaksa önce şunlar kontrol edilmelidir:

- `python -m pytest -q tests/test_nfr_static.py` (NFR-10 gizli bilgi taraması) geçmelidir.
- `.env`, `*.db` yedekleri ve `.sec_cache` git'te olmamalıdır (`.gitignore` bunları dışlar).
- Tüm geçmişte gizli bilgi aranmalıdır, örneğin: `git log -p | Select-String "sk-ant-"`.
- `SEC_USER_AGENT` örneklerinde gerçek e-posta bulunmamalıdır.

Görünürlük GitHub'da Settings → General → Danger Zone → Change visibility ile değiştirilir.
Bunu depo sahibi kendisi yapar.
