# Hugging Face Spaces'te yayın (kullanıcı testi, NFR-11)

Katılımcılar uygulamayı kurulum yapmadan, kendi tarayıcılarından `https://<sahip>-<space>.hf.space`
adresiyle açar. Uygulama bir Docker Space'te çalışır. Test planı: `test-plani-asama4.md` §7.

## Bilinmesi gerekenler

- **Hesap:** Docker Space açmak için **PRO** hesap gerekir (kişisel hesap). Donanım ücretsiz
  "CPU basic" katmanıdır: 2 vCPU, 16 GB RAM.
- **Veri kalıcı değil:** Space yeniden başladığında disk silinir. Bu yüzden imaja bilgisayarınızda
  analiz edilmiş veritabanının temizlenmiş bir kopyası gömülür. Space her açılışta bu kopyayla
  başlar: MSFT, AAPL ve diğer şirketler hazırdır, beklemek gerekmez. Katılımcıların sonradan
  eklediği şirketler yeniden başlatmada kaybolur.
- **Kopyadan çıkarılanlar:** soru-cevap kayıtları (`qa_log`), iş geçmişi ve indirilen belgelerin
  yerel yolları (kullanıcı adınızı içerir). Betik, kopyada ev klasörünüzün adı kalırsa durur.
- **Modeller:** FinBERT ve MiniLM imaja derleme sırasında indirilir. Gömme modeli açılışta
  belleğe yüklenir (`FINSIGHT_WARM_EMBEDDER=1`). Yerel denemede ilk soru bu ayar olmadan 57 sn,
  ayarla 7,5 sn sürdü.
- **Kimlik doğrulama yok:** adresi bilen herkes kullanabilir. Bu yüzden imajda test için
  sınırlar vardır: dakikada 20 soru (toplam), günde 150 LLM sorusu, aynı anda tek veri çekme işi.
  Sorular kaydedilmez. Test bitince Space'i duraklatın (§6).
- **Çerçeve içinde açılmaz:** sunucu güvenlik gereği başka sayfaların içinde açılmayı reddeder
  (`X-Frame-Options: DENY`, SEC-12). `huggingface.co/spaces/...` sayfasında uygulama boş
  görünebilir. Katılımcılara her zaman doğrudan `.hf.space` adresini verin.

## 1. Bir kez: araçlar ve hesap

1. huggingface.co'da hesabınızı PRO yapın (Settings → Billing).
2. Settings → Access Tokens → **New token**. Tür **Write** olmalı. Token'ı bir yere kopyalayın;
   kimseyle paylaşmayın.
3. Bilgisayarınızda Hugging Face komut satırı aracını güncelleyin ve giriş yapın (token'ı sorar):

```powershell
python -m pip install -U huggingface_hub
```

```powershell
hf auth login
```

## 2. Space'i oluşturun

Web arayüzünden: huggingface.co → **New Space**.

- Space name: örneğin `finsight-ai`
- SDK: **Docker** → **Blank**
- Hardware: **CPU basic (free)**
- Visibility: **Public**. Private seçilirse katılımcıların Hugging Face hesabıyla giriş yapması
  ve Space'e erişim yetkisi olması gerekir.

Komut satırından da oluşturabilirsiniz (Space, giriş yaptığınız hesabın altında açılır):

```powershell
hf repos create finsight-ai --type space --sdk docker
```

## 3. Gizli bilgileri ve ayarları girin

Space → **Settings** → **Variables and secrets**:

| Tür | Ad | Değer | Gerekli mi |
| --- | --- | --- | --- |
| Secret | `SEC_USER_AGENT` | `.env` dosyanızdaki değer (uygulama adı + ad soyad + e-posta) | Önerilir: yeni şirket ekleme ve "yeni rapor var mı" denetimi için |
| Secret | `ANTHROPIC_API_KEY` | Anthropic anahtarınız | LLM'li soru-cevap için. Yoksa cevaplar alıntı/çıkarımsal modda üretilir |
| Variable | `FINSIGHT_LLM_DAILY_LIMIT` | örn. `150` | İsteğe bağlı (imaj varsayılanı 150) |

Secret değerleri Hugging Face'te gizli tutulur ve kopyalanan Space'lere geçmez. Variable'lar
herkese açıktır; anahtar veya e-posta **Variable olarak girilmez**.

`SPACE_HOST`, `SPACE_ID` gibi adları kendiniz tanımlamayın. Bunları Hugging Face kendisi verir;
tanımlarsanız Space açılmaz. Başlatma betiği (`start.sh`) `SPACE_HOST` değerini sunucunun izin
listesine kendisi ekler (Host ve Origin denetimi, SEC-01 / SEC-03).

## 4. Space paketini hazırlayıp yükleyin

Depo kökünde:

```powershell
cd C:\Users\mrvnn\Finsight\Finsight-AI
```

```powershell
python scripts\hf_space_hazirla.py
```

Betik `build\hf-space` klasörünü üretir. İçinde şunlar bulunur: Space'e özgü `Dockerfile`,
`README.md` ve `start.sh`; backend paketi; arayüz kaynakları; temizlenmiş `data\finsight.db`.
Çıktıda şirket listesini ve silinen satır sayılarını görürsünüz. "HATA: kişisel iz kaldı" çıkarsa
**yüklemeyin**.

Yükleyin (`<kullanici>` yerine kullanıcı adınız):

```powershell
hf upload <kullanici>/finsight-ai build\hf-space . --repo-type=space
```

Yükleme bitince Space kendiliğinden derlenmeye başlar. Space sayfasındaki **Logs → Build**
sekmesinden izleyebilirsiniz. İlk derleme torch ve iki model indirildiği için uzun sürer
(15–30 dk tahmini). Sonraki yüklemelerde yalnızca değişen katmanlar yeniden derlenir.

## 5. Kontrol

Derleme bitip durum **Running** olunca, `https://<kullanici>-finsight-ai.hf.space` adresini
tercihen başka bir cihazdan açın:

1. Ana sayfada şirket listesi (MSFT, AAPL…) görünmeli.
2. MSFT → **Soru sor** sekmesinde bir soru sorun: cevap ve kaynaklar gelmeli. Açılıştan hemen
   sonra soruyorsanız model yüklemesi bitene kadar ilk cevap yavaş olabilir.
3. Dil düğmesiyle EN'e geçin; metinler İngilizce olmalı.
4. **Logs → Container** sekmesinde `FinSight AI: izinli Host = <kullanici>-finsight-ai.hf.space`
   satırı görünmeli.

## 6. Test sırasında ve sonrasında

- Katılımcıya yalnızca `.hf.space` adresini gönderin. Görüşmede ekranını paylaşması yeterlidir.
- Uzun süre kullanılmayan Space uykuya geçebilir. Oturumdan birkaç dakika önce adresi açıp
  uyandırın ve bir soru sorarak ısıtın.
- Test bitince: Settings → **Pause Space**. Duraklatılan Space, yazma yetkisi olan biri yeniden
  başlatana kadar çalışmaz. Kalıcı olarak kaldırmak için Settings → Delete this Space.

## 7. Veriyi veya kodu güncellemek

Bilgisayarınızda yeni analiz yaptıysanız ya da kod değiştiyse 4. adımı tekrarlayın. Betik
klasörü baştan üretir. `hf upload` yalnızca değişen dosyaları gönderir. Space'te sonradan
silinmesi gereken dosya varsa yüklemeye `--delete="*"` ekleyin: Space'te olup klasörde olmayan
dosyalar silinir.

## Sorun giderme

| Belirti | Neden / çözüm |
| --- | --- |
| Derleme `npm ci` adımında kalıyor | `frontend/package-lock.json` eksik ya da bozuk. Depodan yeniden üretip 4. adımı tekrarlayın |
| Sayfa "Host reddedildi" / HTTP 400 | `SPACE_HOST` okunmadı ya da özel alan adı kullanılıyor. Variable olarak `FINSIGHT_ALLOWED_HOSTS=<adres>` ve `FINSIGHT_CORS_ORIGINS=https://<adres>` ekleyin |
| Soru sorunca 403 | Aynı neden (köken izni) |
| HTTP 429 | Soru veya iş sınırı doldu. Bir dakika bekleyin ya da Variable ile `FINSIGHT_ASK_PER_MINUTE` değerini artırın |
| Cevaplar LLM'siz geliyor | `ANTHROPIC_API_KEY` secret'ı yok ya da günlük sınır doldu |
| "Yeni rapor yayımlandı — Güncelle" bandı | SEC'te kopya alındıktan sonra yeni rapor çıkmış. Test için önemli değil. Güncellemek 2 vCPU'da birkaç dakika sürer ve yeniden başlatmada kaybolur. Kalıcı güncelleme için bilgisayarınızda analiz edip 4. adımı tekrarlayın |
| Uygulama huggingface.co sayfasında boş | Beklenen durum (çerçeve koruması). Doğrudan `.hf.space` adresini kullanın |

## Doğrulama durumu

- Yerelde doğrulandı: paketleme betiği gerçek veritabanıyla (11 şirket; 343 soru kaydı ve 13 iş
  kaydı temizlendi; 39,4 MB) ve `start.sh` ile Space koşullarında sunucu. Space modunda 7860
  portu ve `SPACE_HOST` kullanıldı. Space adı kabul edildi, yabancı Host 400 ve yabancı köken 403
  aldı. MSFT verileri ve soru-cevap çalıştı.
- Yerelde doğrulanmadı: Docker imajının kendisi (yerel Docker motoru o sırada yanıt vermiyordu)
  ve Hugging Face'teki gerçek derleme. İlk yüklemede derleme günlüğü kontrol edilmelidir.
