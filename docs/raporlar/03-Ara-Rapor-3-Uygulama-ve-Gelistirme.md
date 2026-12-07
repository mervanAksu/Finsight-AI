# FinSight AI — 3. Ara Rapor: Uygulama ve Geliştirme

**\[ÜNİVERSİTE ADI\]**

**\[FAKÜLTE ADI\] — BİLGİSAYAR MÜHENDİSLİĞİ BÖLÜMÜ**

**TASARIM PROJESİ**

**FinSight AI: Yapay Zekâ Destekli Finansal Rapor Analiz ve Risk
Değerlendirme Platformu**

**3. Ara Rapor: Uygulama ve Geliştirme**

Hazırlayan: \[Ad Soyad\] — \[Öğrenci Numarası\]

Danışman: \[Unvan Ad Soyad\]

Teslim Tarihi: \[GG Aralık 2026\]

## Özet

Bu raporda FinSight AI projesinin uygulama ve geliştirme aşaması
sunulmaktadır. Sistemin veri toplama, finansal analiz, metin analizi,
soru-cevap ve web arayüzü katmanları çalışır duruma getirilmiş;
geliştirme ortamı, kod yapısı ve temel algoritmalar bu raporda
açıklanmıştır. Backend test takımı 2075 testten oluşmakta (2074 test
geçmekte, 1 test bilinçli olarak beklenen hata işaretlidir) ve satır
kapsamı %95,0'dır. Kullanıcı geri bildirimi üzerine finansal sağlık
skoru, yalnızca finansal bileşenlerden oluşan bir "finansal sağlık
göstergesi" olarak yeniden tanımlanmış; metinsel sinyaller puansız ayrı
bir görünüme taşınmıştır. Skor, 150 şirketlik rastgele bir örneklemde ve
yalnızca ilgili tarihte bilinen verilerle sınanmıştır. Sonraki yıl zararı
ayırt etmede eğri altındaki alan (AUC) 0,824, 24 ay içinde iflası ayırt
etmede 0,775 bulunmuştur; ancak skor sonraki yıl zararı ayırt etmede tek
başına aktif kârlılığından (ROA) daha zayıf kalmıştır. Uygulamada
kullanılan son on iki aylık (TTM) dayanaklı skorun, ayrı bir firma-çeyrek
testinde yıllık skordan daha zayıf ayırt etmediği gösterilmiştir (ön
kayıtlı karar "TTM doğrulandı"); bu testte de sonraki zararı ROA daha
iyi ayırt etmiştir. Bunlara ek olarak soru-cevap modülünün "bulunamadı"
cevaplarının kapsamı netleştirilmiş, yabancı şirketler için açık bir
"kapsam dışı" sonucu eklenmiş ve skoru değiştirmeyen bir sermaye yapısı
bağlam katmanı geliştirilmiştir. Risk değişimi ölçümünün insan
etiketiyle doğrulanması bu dönemde yapılmamıştır. Sistem bir yatırım
tavsiyesi aracı değildir; skor bir öngörü veya kredi derecelendirmesi
olarak sunulmamaktadır.

## İçindekiler

1. Giriş
2. Projenin Gerçekleştirilen Kısmı
3. Gerçekleştirilen Çalışmaların Ekran Görüntüleri
4. Test Senaryoları ve Test Sonuçları (Ön Testler)
5. Karşılaşılan Problemler ve Çözüm Önerileri
6. Mühendislik Standartları
7. Değişiklik Yönetimi
8. Güncellenmiş Proje Planı

Kaynaklar

**Tablo listesi:** Tablo 1.1. Birinci raporda planlananlar ve
gerçekleşme durumu · Tablo 2.1. Teknoloji seçimlerindeki değişiklikler
· Tablo 2.2. Seçilmiş backend modülleri · Tablo 2.3. Skor bileşenleri ·
Tablo 4.1. Yakınsak geçerlilik sonuçları · Tablo 4.2. Geriye dönük test
sonuçları · Tablo 4.3. Bantlara göre sonraki yıl zarar oranı · Tablo
4.4. TTM dayanaklı skorun firma-çeyrek testi · Tablo 4.5. Seçilmiş
performans ölçümleri · Tablo 4.6. Bağlam uyarısının yerel şirketlerdeki
sonucu · Tablo 5.1. Problemler ve çözümler · Tablo 7.1. API sözleşmesi
sürümleri · Tablo 8.1. Kalan işler

**Şekil listesi:** Şekil 3.1. Şirket özet ekranı · Şekil 3.2. Kapsamlı
"bulunamadı" cevabı ve aranan kapsam · Şekil 3.3. Yedi aşamalı ilerleme
listesi · Şekil 3.4. Yabancı özel ihraççı için kapsam dışı sonucu ·
Şekil 3.5. Yokluk iddiası notu · Şekil 3.6. Sermaye yapısı bağlam
bölümü

## 1. Giriş

### 1.1. Önceki Rapordan Bu Yana Gerçekleşen İlerleme

FinSight AI, seçilen bir ABD şirketinin SEC'e verdiği 10-K, 10-Q ve 8-K
raporlarından finansal verileri çıkaran, dönemsel karşılaştırma yapan,
risk ve ton analizi yürüten, rapor hakkındaki soruları kaynak göstererek
cevaplayan ve bileşenleri görünür bir finansal sağlık skoru üreten web
tabanlı bir prototiptir. Projenin işlevsel (FR-01…FR-16) ve işlevsel
olmayan (NFR-01…NFR-12) gereksinimleri, mimarisi ve veritabanı tasarımı
analiz ve tasarım aşamasında tanımlanmıştır. Bu rapor o tasarımın hayata
geçirilmesini, ölçülen sonuçları ve tasarımdan yapılan bilinçli
sapmaları sunmaktadır.

Birinci ara raporda yalnızca SEC verisine erişimi sınayan bir prototip
bulunmaktaydı (33 test). Bu dönemin sonunda sistemin bütün temel
katmanları çalışmaktadır: SEC istemcisi, XBRL ayrıştırma ve oranlar,
çeyreklik seri ve TTM hesabı, Risk Faktörleri ve MD&A bölümlerinin
ayıklanması, FinBERT ile ton analizi, risk bölümü karşılaştırması,
kaynak gösteren soru-cevap, skor ve skorun yöntem seçimine duyarlılığı,
iki şirket karşılaştırması, CSV ve PDF dışa aktarma ile Türkçe ve
İngilizce web arayüzü. Backend test takımı 7 Aralık 2026 itibarıyla 2075
testten oluşmakta ve satır kapsamı %95,0'dır (Bölüm 4.1). Sistemin bütün
analiz ekranlarında ve soru-cevap yanıtlarında "yatırım tavsiyesi
değildir" uyarısı bulunmaktadır (NFR-12).

Bu raporun ağırlık noktası, finansal sağlık skorunun yeniden tanımlanması
ve doğrulanması ile Aralık 2026'nin ilk haftasında tamamlanan dört sürüm
güncellemesidir (v1.13–v1.16).

### 1.2. Planlanan ve Gerçekleşen Çalışmalar

Birinci ara raporda verilen sözlerin bu dönem sonundaki durumu Tablo
1.1'de özetlenmiştir.

**Tablo 1.1.** Birinci raporda planlananlar ve gerçekleşme durumu

| Birinci raporda planlanan | Durum | Açıklama |
|---|---|---|
| 10-K, 10-Q, 8-K listesi ve XBRL temel kalemleri | Gerçekleşti | FR-02, FR-04; çeyreklik seri ve TTM eklendi (FR-05) |
| 8–10 temel finansal oran | Gerçekleşti | FR-06; eksik veri "hesaplanamadı + neden" olarak döner |
| FinBERT ile duygu analizi | Gerçekleşti | FR-08; model yoksa sözlük tabanlı yedek model kullanılır ve yanıtta belirtilir |
| Ardışık iki yılın risk bölümü karşılaştırması | Gerçekleşti | FR-09; ölçüm geçerliliği insan etiketiyle sınanmadı (Bölüm 5) |
| Kaynak gösteren soru-cevap | Gerçekleşti | FR-10; 20 soruluk ölçüm yapıldı (Bölüm 4.5) |
| Bileşenleri görünür 100 puanlık skor | Değiştirilerek gerçekleşti | FR-11; metin bileşenleri skordan çıkarıldı (Bölüm 2.3) |
| En az 10 şirketlik işlenmiş veri | Gerçekleşti | Yerel veritabanında 12 şirket kaydı; biri analiz edilmemiş |
| XBRL değerlerinin rapor tablolarıyla karşılaştırılması | Gerçekleşti | MSFT, AAPL, NVDA ve AMD için otomatik "altın değer" testleri |
| Skor ağırlıklarının değiştirilmesinin etkisi | Gerçekleşti | Senaryo analizi ve 1000 örnekli Monte Carlo (Bölüm 4.2) |
| Docker ile tek komutla kurulum | Gerçekleşti | NFR-08; 10 dk 37 sn; iki komut (kurulum ve ilk şirket analizi); temiz makinede ölçülmedi (Bölüm 4.6) |
| FinBERT ile sözlüğün elle etiketlenmiş cümlelerle karşılaştırılması | Yapılmadı | Yalnızca iki modelin birbirleriyle uyumu ölçüldü; doğruluk ölçülmedi |
| Küçük bir kullanılabilirlik testi | Kısmen | Bir katılımcının yazılı geri bildirimi alındı; NFR-11'in öngördüğü üç kişilik test yapılmadı |

## 2. Projenin Gerçekleştirilen Kısmı

### 2.1. Geliştirme Ortamının Kurulumu ve Yapılandırılması

Geliştirme, birinci raporda belirtilen ASUS X515JF dizüstü bilgisayarda
Windows 11 üzerinde yapılmıştır. Backend Python ile yazılmıştır (yerel
ölçümler Python 3.12.2 ile alınmıştır; kurulum belgesi 3.11 ve üstünü
istemektedir). Çekirdek bağımlılıklar FastAPI ve Uvicorn (REST API),
SQLAlchemy (veritabanı erişimi), httpx (SEC ve LLM istekleri), NumPy,
BeautifulSoup ve lxml (HTML ayrıştırma) ile pytest ve pytest-cov'dur.
Geliştirmede kurulum gerektirmeyen bir SQLite veritabanı, Docker
kurulumunda PostgreSQL 16 kullanılmaktadır; aynı kod iki veritabanında
da çalışmaktadır.

Ağır makine öğrenmesi bağımlılıkları (torch, transformers,
sentence-transformers) ayrı bir bağımlılık dosyasında tutulmakta ve
isteğe bağlıdır. Kurulu değillerse sistem çalışmayı sürdürmekte; duygu
analizi için sözlük tabanlı yedek modele, metin vektörleştirme için
hashing tabanlı yedek modele geçmekte ve hangi modeli kullandığını
yanıtta belirtmektedir. Modeller kuruluysa duygu analizinde FinBERT,
vektörleştirmede çok dilli MiniLM kullanılmaktadır. Cevap üretimi için
LLM isteğe bağlıdır; API anahtarı yalnızca ortam değişkeninden okunur
(NFR-10) ve LLM kapalıyken soru-cevap çıkarımsal modda çalışır.

Arayüz React 19 ve TypeScript ile yazılmış, esbuild ile derlenmekte,
grafikler d3 ölçekleriyle SVG olarak çizilmektedir. Tip denetimi
TypeScript derleyicisiyle, saf yardımcı modüllerin birim testleri
Node.js'in yerleşik test çalıştırıcısıyla yapılmaktadır.

Yapılandırma, depoya eklenmeyen bir `.env` dosyasından okunmaktadır.
SEC'in zorunlu tuttuğu tanımlayıcı User-Agent değeri tanımlanmadıkça
veri çekme başlamamaktadır. Dağıtım için iki aşamalı bir Docker imajı
hazırlanmıştır: birinci aşamada arayüz derlenmekte, ikinci aşamada
derlenmiş arayüz ve backend tek bir Python imajında sunulmaktadır.
Docker Compose ile veritabanı ve uygulama birlikte ayağa
kaldırılmaktadır; kapsayıcı root olmayan kullanıcıyla çalışmakta ve port
yalnızca yerel bilgisayara açılmaktadır. Kullanıcı testine açmak için
aynı imaj bir Hugging Face Docker Space olarak da paketlenmiştir.
Teknoloji seçimlerinde birinci rapora göre yapılan değişiklikler Tablo
2.1'de verilmiştir.

**Tablo 2.1.** Teknoloji seçimlerindeki değişiklikler

| Katman | Birinci raporda | Uygulanan | Gerekçe |
|---|---|---|---|
| Arayüz | React / Next.js, Recharts | React 19 ve TypeScript, esbuild ile derleme; grafikler d3 ile | Sunucu tarafı işleme gerekmedi; derleme tek araçla yapılabildi |
| Veritabanı | PostgreSQL ve pgvector | Geliştirmede SQLite, Docker kurulumunda PostgreSQL 16; vektör benzerliği NumPy ile | Kurulumsuz yerel geliştirme |
| Cevap üretimi | Belirlenmemiş ücretli LLM | Claude Haiku 5.5 (isteğe bağlı) | LLM kapalıyken sistem çıkarımsal modda cevap verir |
| Yayın | Planlanmamıştı | Hugging Face Docker Space | Kullanıcı testine açmak için |

### 2.2. Kod Yapısı

Depo dört ana klasörden oluşmaktadır: `backend/finsight` (Python
paketi), `backend/tests` (pytest testleri ve sentetik SEC verisi),
`frontend` (React arayüzü) ve `docs` (tasarım, API sözleşmesi, ölçümler,
raporlar). Backend ile arayüz arasındaki tek doğruluk kaynağı yazılı API
sözleşmesidir; sözleşmede değişiklik olmadan iki taraftan biri yanıt
şeklini değiştirmemektedir (Bölüm 7). Seçilmiş backend modülleri ve
sorumlulukları Tablo 2.2'de özetlenmiştir.

**Tablo 2.2.** Seçilmiş backend modülleri

| Katman | Modüller | Sorumluluk |
|---|---|---|
| SEC erişimi | `sec_client`, `rate_limiter`, `edgar` | Tek erişim noktası; User-Agent, hız sınırı, yeniden deneme, disk önbelleği; başvuru listesi ve yabancı ihraççı tespiti |
| Veri hattı | `pipeline`, `ingest`, `jobs`, `refresh` | Toplama, kaydetme, analiz işleri ve aşama bilgisi; komut satırı ve yenileme |
| Finansal analiz | `xbrl`, `ratios`, `scoring`, `reliability`, `capital_context` | XBRL kalemleri, TTM, oranlar, skor, yöntem duyarlılığı, uyarı kontrolleri, bağlam göstergeleri |
| Metin analizi | `analyze`, `text_extract`, `sentiment`, `risk_diff`, `text_view` | Saf analiz katmanı (bölüm, cümle duygusu, parça, gömme), bölüm ayıklama ve parçalama, ton analizi, risk karşılaştırması, puansız metin görünümü |
| Soru-cevap | `embeddings`, `rag`, `llm` | Vektörleştirme, getirme, cevap süzgeçleri, LLM istemcileri |
| Sunum ve veri | `api`, `views`, `view_cache`, `repository`, `models`, `db` | FastAPI uç noktaları, yanıt görünümleri, önbellek, veritabanı modelleri |
| Doğrulama | `pit`, `backtest`, `backtest_ttm`, `academic_scores`, `bench_validity`, `validation_summary`, `context_threshold` | Zaman noktası verisi, geriye dönük testler, Altman Z″ ve Piotroski F hesabı, yakınsak geçerlilik, tarihsel test özeti, bağlam eşiği |
| Ölçüm araçları | `bench_api`, `bench_pipeline`, `bench_score`, `bench_sentiment` | Yük, hat süresi, skor duyarlılığı ve duygu modeli ölçümleri |

Arayüzde sayfalar (`pages`: ana sayfa, şirket sayfası, karşılaştırma),
şirket sayfasının sekmeleri (`pages/company`: özet, finansallar, oranlar,
metin tonu, risk değişimi, soru-cevap, başvurular), ortak bileşenler
(`components`: arama, ilerleme paneli, skor duyarlılık kartı, metin
görünümü kartı vb.), grafikler (`charts`) ve React içe aktarmayan saf
yardımcı modüller (`lib`) ayrı tutulmaktadır. Saf modüllere ayırma, aşama
listesi ve dönem sütunları gibi mantığın tarayıcı olmadan test
edilebilmesi için yapılmıştır. Arayüz metinleri tek bir çeviri
dosyasında Türkçe ve İngilizce olarak tutulmaktadır.

Testler `backend/tests` altında modül ve sürüm bazında ayrılmıştır
(ör. her API sözleşmesi sürümü için ayrı bir test dosyası). Güvenlik
saldırı testleri ayrı bir alt klasördedir. Testler SEC'e veya LLM
sağlayıcısına istek atmamakta, sahte istemciler ve sentetik
companyfacts verisiyle çalışmaktadır.

### 2.3. Finansal Sağlık Skorunun Yeniden Tanımlanması (Model C)

Analiz ve tasarım aşamasında skor yedi bileşenden oluşmaktaydı: beş
finansal bileşen ve iki metin bileşeni (metin tonu ve risk değişimi;
toplam ağırlık 15). Bir test katılımcısının yazılı geri bildirimi üzerine
yapılan inceleme, metin bileşenlerinde iki sorun ortaya koymuştur.

Birincisi, risk değişimi bileşeni pratikte sabit bir ceza gibi
davranmaktadır. Gösterge, son iki 10-K'nın risk bölümleri arasında
"eklenen" paragrafların mutlak sayısıdır ve 15 veya daha fazla paragrafta
0 puan verir. Yerel veritabanındaki 10 şirketin 8'inde bu bileşen 0 puan
almıştır. Örneğin risk bölümünün yalnızca %6'sı yeni olan bir şirket ile
%25'i yeni olan bir şirket aynı puanı almaktadır. Dyer vd. (2017) 10-K
metinlerinin ve özellikle risk faktörlerinin yıllar içinde uzadığını
belgelediği için mutlak sayı, risk bölümü uzun şirketleri
cezalandırmaktadır. Gösterge yön de taşımamaktadır: eklenen bir paragraf
bir riskin azaldığını da söyleyebilir. Literatürde risk faktörü metninin
bilgi taşıdığı (Campbell vd., 2014), 10-K metninin (MD&A) sonraki
oynaklığı öngörmeye katkı sağladığı (Kogan vd., 2009) ve metin
değişikliğinin kendisinin bir sinyal olduğu (Cohen vd., 2020)
gösterilmiştir. Risk türlerini ve özgüllüğünü ölçen yaklaşımlar (Bao ve
Datta, 2014; Hope vd., 2016) alternatif göstergeler için incelenmiştir.
Ancak bu kanıt ağırlıkla piyasa sonuçlarına dayanmaktadır ve aynı
ilişkinin bu projenin finansal sonuçlarında bulunduğu gösterilmemiştir.
İkincisi, tarihsel doğrulama (Bölüm 4.3) metin bileşenleri olmadan, yani
ağırlığın %85'ini oluşturan finansal bileşenlerle yapılmıştır.

Bu nedenle 4 Aralık 2026'da skor yeniden tanımlanmıştır (yöntem sürümü
v3). Toplam skor yalnızca beş finansal bileşenden hesaplanmaktadır
(Tablo 2.3). Bileşenlerin göstergeleri, eşikleri ve ağırlıkları
değiştirilmemiştir; ağırlıklar toplam 85 üzerinden pay olarak
gösterilmektedir (ör. kârlılık 25/85 = %29,4). Metin tonu ve risk
değişimi ise skora girmeyen, puansız bir "metinsel risk görünümü"
panelinde betimleyici olarak sunulmaktadır. Bu değişiklik, tasarımdaki
FR-11 tanımından ("finansal sağlık ve risk skoru") bilinçli bir sapmadır;
FR-08 ve FR-09 değişmemiştir.

**Tablo 2.3.** Skor bileşenleri (yöntem v3)

| Bileşen | Ağırlık | Göstergeler |
|---|---|---|
| Kârlılık | 25 | Net kâr marjı, faaliyet kâr marjı, ROA, ROE |
| Kaldıraç ve borç | 20 | Borç/özkaynak, yükümlülük/varlık |
| Likidite | 15 | Cari oran |
| Nakit akışı kalitesi | 15 | Faaliyet nakit akışı/net kâr, serbest nakit akışı marjı |
| Büyüme | 10 | Gelir büyümesi, net kâr büyümesi |

Aynı sürümde arayüzün "skor güvenilirliği" dili de değiştirilmiştir.
Ölçülen şey skorun doğru olma olasılığı değil, ağırlık ve eşik seçimine
duyarlılığı olduğu için kartın başlığı "Skorun yöntem seçimine
duyarlılığı" olarak yeniden adlandırılmış ve aralığın istatistiksel güven
aralığı olmadığı her zaman görünür bir notla belirtilmiştir.

### 2.4. Algoritma ve Yöntem Açıklamaları

Bu bölümde sistemin temel algoritmaları sözde kod (pseudocode) olarak
verilmektedir. Sözde kodlar kaynak koddan sadeleştirilmiştir; tam kod
depodadır.

**Algoritma 2.1. Finansal sağlık skoru ve bant (FR-11).** Her gösterge,
alt eşik a ile üst eşik b arasında doğrusal olarak 0–100 puana
eşlenmektedir; a > b ise yön terstir (ör. borç/özkaynak 3,0 → 0 puan,
0,5 → 100 puan).

```
fonksiyon lin(x, a, b):
    x yoksa → YOK
    t ← (x − a) / (b − a)
    döndür 100 · sınırla(t, 0, 1)

fonksiyon skor(oranlar, kalemler):
    toplam_ağırlıklı ← 0 ; kullanılan_ağırlık ← 0
    her bileşen c için (5 finansal bileşen):
        puanlar ← c'nin hesaplanabilen göstergelerinin lin() puanları
        # nakit akışı kalitesi ve büyümede negatif kâr için özel kurallar uygulanır (bkz. kod)
        c = kaldıraç ve özkaynak ≤ 0 ise c.puan ← 0           # kural
        aksi hâlde puanlar boş değilse c.puan ← ortalama(puanlar)
        aksi hâlde c.puan ← YOK (neden yazılır, sıfır sayılmaz)
        c.puan varsa: toplam_ağırlıklı += c.ağırlık · c.puan
                      kullanılan_ağırlık += c.ağırlık
    kullanılan_ağırlık ≥ 50 ise toplam ← yuvarla(toplam_ağırlıklı / kullanılan_ağırlık, 1)
    aksi hâlde toplam ← YOK
    kapsam ← kullanılan_ağırlık / 85

fonksiyon bant(toplam):          # yalnızca gösterim; derecelendirme değildir
    ≥ 75 → "Güçlü" ; ≥ 60 → "Dengeli" ; ≥ 45 → "İzlenmeli" ; aksi → "Zayıf"
```

**Algoritma 2.2. Yöntem seçimine duyarlılık (Monte Carlo).** Aynı veriyle
üretimdeki skor fonksiyonu 1000 kez, rastgele değiştirilmiş ağırlık ve
eşiklerle çağrılmaktadır. Sabit tohum kullanıldığı için sonuç
deterministiktir.

```
rng ← Rastgele(tohum = 20261201)
1000 örnek için:
    her bileşen için:
        d ← min(5, w − 1)
        w' ← Uniform(w − d, w + d)
        her gösterge (a, b) için:
            a' ← a + Uniform(−0,2; 0,2) · (b − a)
            b' ← b + Uniform(−0,2; 0,2) · (b − a)
    toplamlar += skor(oranlar, kalemler, değiştirilmiş_tanım)
aralık ← (5. yüzdelik, 95. yüzdelik)   # güven aralığı DEĞİLDİR
bant_kararlılığı ← toplamların taban bantta kalan oranı
```

**Algoritma 2.3. Zaman noktası (PIT) dayanaklı geriye dönük test (E3).**
Gelecek bilgisinin sızmasını önlemek için her gözlem noktasında yalnızca
o tarihe kadar SEC'e verilmiş XBRL kayıtları kullanılmaktadır.

```
fonksiyon pit_görünüm(companyfacts, t):
    yalnızca başvuru tarihi ≤ t olan kayıtları tut
    başvuru tarihi okunamayan kaydı at

fonksiyon gözlem_noktaları(companyfacts):
    her çeyrek dönemi için:
        yalnızca 10-Q/A ile raporlanmışsa → dışla (10-Q/A yeni nokta yaratmaz)
        t_Q ← o çeyreği raporlayan ORİJİNAL 10-Q'ların en erken başvuru tarihi
        E_A ← t_Q tarihine kadar verilmiş en son 10-K'nın dönem sonu (yoksa → dışla)
        gün ← çeyrek sonu − E_A
        30 < gün ≤ 300 değilse → dışla
        aksi hâlde → gözlem noktası (mali yıl FY2016–FY2023 içindeyse)

her gözlem noktası t_Q için:
    V ← pit_görünüm(companyfacts, t_Q)
    S_ttm ← skor(V üzerinden TTM dayanağı)      # üretim yolu
    TTM kurulamadıysa veya dönemi bu 10-Q değilse → nokta birincil analizden çıkar
    S_ann ← skor(V içindeki son 10-K)
    Q1  ← bir yıl sonraki aynı çeyrek 10-Q'nun kendi PIT görünümünde TTM net kâr < 0
          (o 10-Q yoksa sansürlü)
    Q3  ← (t_Q, t_Q + 24 ay] içinde 8-K Item 1.03

AUC'lar ve ΔAUC: şirket kümesi bootstrap, 1000 tekrar, tohum 20261204
olaylı firma-çeyrek < 10 veya olaylı şirket < 10 → AUC raporlanmaz → karar "kanıt yetersiz"
karar: Q1 AUC(S_ttm) alt sınırı > 0,5 VE ΔAUC(S_ttm − S_ann) alt sınırı > −0,05
       → "TTM doğrulandı" ; aksi → dayanak "yalnızca yıllık" kalır
```

**Algoritma 2.4. Yabancı özel ihraççı tespiti (v1.14; FR-01, FR-02).**
Tespit, finansal veri isteğinden önce, zaten taranan başvuru listesi
üzerinde yapılır; ek SEC isteği gerektirmez.

```
taranan ← pencere içindeki başvurular (ABD ve yabancı formlar birlikte)
taban_formlar ← taranan başvuruların /A eki atılmış form adları
taban_formlar ∩ {10-K, 10-Q} boş değilse → devam (ABD şirketi)
yabancı ← taranan içinde formu 20-F, 40-F veya 6-K olanlar
yabancı boşsa → devam (eski davranış)
yıllık_form ← yabancı içindeki en son 20-F/40-F (yoksa YOK)
hata yükselt: kod "foreign_filer", bilgi {cik, ad, yıllık_form, formlar}
# companyfacts istenmez; şirket verisi yazılmaz (eski sürümden kalan boş şirket
# satırı varsa silinir; iş kaydına hata kodu yazılır)
```

**Algoritma 2.5. Cevaptaki yokluk iddiasının işaretlenmesi (v1.15;
FR-10, NFR-07).** Dil modelinin metni değiştirilmez; yalnızca yanıt
işaretlenir.

```
fonksiyon yokluk_iddiası_var(cevap):
    cevabın her cümlesi için:
        çıplak ← atıf numaraları silinmiş cümle
        çıplak, TR/EN yokluk kalıbına uyuyorsa → DOĞRU
        cümle atıfsızsa ve izin listesinin yokluk dallarına uyuyorsa → DOĞRU
    döndür YANLIŞ

absence_claim ← bulundu VE mod = "llm" VE yokluk_iddiası_var(gösterilen_cevap)
# Değişmez kural: atıfsız olarak gösterilebilen her yokluk cümlesi işaretlenir.
# extractive ve not_found modlarında her zaman YANLIŞ.
```

**Algoritma 2.6. Sermaye yapısı bağlam kontrolü (v1.16).** Girdilerden
biri eksikse kontrol "temiz" değil "değerlendirilemedi" olur.

```
SIC yoksa                     → değerlendirilemedi ("sektör kodu (SIC) yok")
6000 ≤ SIC ≤ 6999 (K0)        → değerlendirilemedi ("finansal sektörde değerlendirilmez")
özkaynak ≤ 0                  → değerlendirilemedi (negatif özkaynak ayrı kontrolde)
herhangi bir gösterge YOK veya 3 yıllık net kâr YOK
                              → değerlendirilemedi (ilk eksik göstergenin nedeni)
K1 ← 0 < özkaynak/varlık < 0,276
K2 ← 3 yıllık dağıtım/özkaynak > 1,0  VE  3 yıllık net kâr > 0
K3 ← faiz karşılama ≥ 8,5
K1 ∧ K2 ∧ K3 ise → tetiklendi (bilgi uyarısı; skoru değiştirmez) ; aksi → temiz
```

**Algoritma 2.7. SEC istemcisi: hız sınırı ve geri çekilme
(NFR-01…NFR-03).** SEC'e giden bütün istekler tek bir istemciden
geçmektedir.

```
kurulum: User-Agent boşsa veya '@' içermiyorsa → hata
         hız sınırlayıcı: 0 < en_fazla < 10, varsayılan 8 istek/sn;
         aynı önbellek klasörünü kullanan süreçler aynı sınırı paylaşır
fonksiyon getir(url):
    önbellekte geçerli kayıt varsa → döndür
    deneme = 0..3 için:
        sınırlayıcıdan istek hakkı al (gerekirse bekle)
        durum, gövde ← HTTP GET(url, User-Agent)
        durum = 200 ise → önbelleğe yaz, döndür
        hız sınırı yanıtıysa (429 veya ilgili 403) → tüm SEC isteklerini 10 sn duraklat
        durum ∈ {429, 500, 502, 503, 504} ve deneme < 3 ise
            → 1 · 2^deneme sn bekle, tekrar dene
        aksi hâlde → hata
```

### 2.5. Kullanılan Yöntemlerin Literatür Dayanağı

Skorun dış ölçütlerle doğrulanmasında Altman'ın (1968) Z-skorunun Z″
biçimi (katsayılar Altman vd., 1998) ve Piotroski'nin (2000) F-skorunun
sekiz sinyalli uyarlaması (F8) kullanılmıştır. Sloan (1996), net kârın
nakit akışlarından büyük ölçüde ayrıştığı durumlarda kârın sürekliliğinin
düştüğünü göstermiştir; bu bulgu skorun yanında gösterilen "yüksek
tahakkuk" uyarısının dayanağıdır. Ayırt edicilik ölçütü olarak ROC eğrisi
altındaki alan kullanılmış ve Hanley ve McNeil (1982) yorumuna
uyulmuştur: 0,5 rastgele, 1 tam ayırım anlamına gelir.

Bağlam katmanında Luo vd. (2021) ile Jan ve Ou (2012), negatif özkaynağın
tek başına finansal sıkıntı anlamına gelmediği iddiasını
desteklemektedir; bu çalışmalar negatif özkaynağı ele aldığından düşük
pozitif özkaynak koşuluna desteği dolaylıdır. Faiz karşılama eşiği
Damodaran'ın (2026) büyük finansal olmayan şirketler tablosundan,
duyarlılık eşiği küçük şirket tablosundan (Damodaran, 2017) alınmıştır.
Evren dağılımından yüzdelikle eşik belirlemek, Fama ve French'in (1993)
yüzdelik kesim pratiğine yalnızca genel yöntem düzeyinde dayanmaktadır.

Ton analizinde Araci'nin (2019) FinBERT modeli, model yoksa Loughran ve
McDonald'ın (2011) finansal sözlüğüne dayanan yedek yöntem
kullanılmaktadır. Soru-cevap modülü Lewis vd. (2020) tarafından önerilen
erişim destekli üretim (RAG) yaklaşımını izlemektedir. SEC verisine
erişim, SEC'in programlama arayüzleri (U.S. Securities and Exchange
Commission \[SEC\], 2025) üzerinden yapılmaktadır.

## 3. Gerçekleştirilen Çalışmaların Ekran Görüntüleri

Bu bölümdeki ekran görüntüleri, arayüzün sahte (örnek) veri sunan test
sunucusuna karşı alınmıştır; şirket adları ve değerler gerçek değildir.

![Şekil 3.1. Şirket özet ekranı](media-rapor3/sekil1-model-c-ozet.png)

**Şekil 3.1.** Şirket özet ekranı (v1.16 öncesi; 10 kontrol). Üstte
finansal sağlık skoru ve bandı; solda beş bileşenli skor tablosu
(ağırlık, puan, katkı ve kaybedilen puan), "Bu skor nasıl test edildi?"
özeti ve yöntem seçimine duyarlılık kartı; sağda skora dahil olmayan
metinsel risk görünümü ve temel kalemler yer almaktadır. Görüntü TTM
doğrulamasından (Bölüm 4.4) önce alındığı için "TTM ayrıca test
edilmedi" notu görünmektedir.

![Şekil 3.2. Kapsamlı "bulunamadı" cevabı](media-rapor3/sekil2-bulunamadi-kapsam.png)

**Şekil 3.2.** Soru-cevap sekmesi (v1.13). İlk soruda bilgi bulunamamış
ve cevap yalnızca aranan bölümler için geçerli olduğunu belirtmektedir;
ikinci soruda kaynaklı bir cevap verilmiştir. Her cevabın altında aranan
bölümler, aranan belgeler ve kaç parça arasından seçim yapıldığı
görülmektedir.

![Şekil 3.3. Yedi aşamalı ilerleme listesi](media-rapor3/sekil3-asama-listesi.png)

**Şekil 3.3.** Yeni bir şirketin analizi sırasında yedi aşamalı ilerleme
listesi (v1.13, koyu tema). Tamamlanan aşamalar işaretli, süren aşamanın
yanında adım metni, altta atlanan bir belge için uyarı görülmektedir.

![Şekil 3.4. Kapsam dışı sonucu](media-rapor3/sekil4-kapsam-disi.png)

**Şekil 3.4.** Yabancı özel ihraççı için kapsam dışı bilgi bloğu
(v1.14). Hata kartı ve yeniden deneme düğmesi yerine nedeni sade dille
açıklayan bir blok ve EDGAR bağlantısı gösterilmektedir.

![Şekil 3.5. Yokluk iddiası notu](media-rapor3/sekil5-yokluk-notu.png)

**Şekil 3.5.** Kaynaklı bir cevabın son cümlesindeki yokluk iddiası için
gösterilen kapsam notu (v1.15).

![Şekil 3.6. Sermaye yapısı bağlam bölümü](media-rapor3/sekil6-baglam-katmani.png)

**Şekil 3.6.** Yöntem seçimine duyarlılık kartında 11 kontrollük liste,
tetiklenmiş bilgi uyarısı ve sermaye yapısı bağlamı (v1.16). Görüntü
uyarının görünümünü göstermek için örnek veriyle alınmıştır; yerel
veritabanındaki gerçek şirketlerin hiçbirinde uyarı tetiklenmemiştir
(Bölüm 4.7).

## 4. Test Senaryoları ve Test Sonuçları (Ön Testler)

### 4.1. Otomatik Testler

Backend test takımı 7 Aralık 2026'da, v1.16 değişikliklerinden sonra
yeniden çalıştırılmıştır: 2075 testin 2074'ü geçmiş, 1 test bilinçli
olarak açık bırakılan bir güvenlik bulgusu için beklenen hata olarak
işaretlenmiştir. Satır kapsamı %95,0'dır (10.017 satırın 502'si
kapsanmamıştır) ve NFR-09'daki %70 hedefini aşmaktadır. Arayüzün saf
yardımcı modüllerinin birim testlerinin 68'i de geçmiştir. Karşılaştırma
için, v1.10 sürümünde (2 Aralık 2026) test sayısı 1500, satır kapsamı
%95,2 idi; o ölçümde oran ve risk karşılaştırması modüllerinin kapsamı
%100 bulunmuştu (modül bazında kapsam güncel ölçümde ayrıca
raporlanmamaktadır).

MSFT, AAPL, NVDA ve AMD'nin XBRL değerleri 10-K ve 10-Q tablolarıyla
otomatik olarak karşılaştırılmaktadır ("altın değer" testleri). Her
sürümün kabul ölçütleri API sözleşmesinde yazılı olup her biri için ayrı
test dosyası bulunmaktadır; örneğin v1.16'da her koşulun sınır değerleri
(Q20 tam sınırda, dağıtım 1,0, karşılama 8,5), eksik girdiler, negatif
işaretli nakit çıkışı ve finansal sektör kodu test edilmektedir.

### 4.2. Skorun Yöntem Seçimine Duyarlılığı

Skorun ağırlık ve eşik seçimlerine duyarlılığı, 9 şirkette Algoritma 2.2
ile ölçülmüştür. Aralıklar 8–13 puan genişliğindedir; yani yalnızca
yöntem seçimi skoru ±4–6 puan oynatabilmektedir. Skorun ondalık hanesi
anlamlı bir hassasiyet taşımamakta, skor bir aralık olarak okunmalıdır.
Kullanılan 113 göstergenin 73'ünün (%65) eşik aralığının dışında
kalması, skorun çok kârlı şirketleri kendi aralarında sıralamak için
uygun olmadığını göstermektedir. Bu ölçümler yedi bileşenli eski
tanımla yapılmıştır; v3 aralıkları bu değerlerle doğrudan
karşılaştırılmamalıdır.

### 4.3. Skorun Tarihsel Doğrulaması (Paket B ve C)

**Yöntem.** Doğrulamanın amacı, skorun literatürdeki ölçütlerle aynı
yapıyı ölçüp ölçmediğini (yakınsak geçerlilik, Paket B) ve sonraki
finansal sonuçları rastgeleden iyi ayırt edip etmediğini (geriye dönük
test, Paket C) sınamaktır. Bu iki paket projede "E2 evreni" olarak
anılan aynı ana örneklem üzerinde yürütülmüştür. 2016'da 10-K veren
7.373 şirketten sabit tohumla 363 aday incelenmiş; 122 finans sektörü, 85
XBRL verisi eksik ve 6 sektör kodu (SIC) olmayan şirket elenmiş ve 150
şirket alınmıştır. Bunların 149'unun gözlemi bulunmakta olup toplam 887
firma-yılı (FY2016–FY2023) elde edilmiştir. Her firma-yılında skor
yalnızca o tarihte SEC'e verilmiş başvurulardaki verilerle
hesaplanmıştır. 35 şirketlik (155 firma-yılı) ayrı bir iflas örneği de
oluşturulmuştur. Güven aralıkları şirket kümesi bootstrap yöntemiyle
(1000 tekrar) %95 düzeyinde verilmiştir. Ölçülen skor metin bileşenleri
hariç finansal skordur.

Yöntem sonuçlar açılmadan bir ön kayıt belgesine yazılmıştır. Ancak bu
belge git deposuna çalıştırmalardan sonra kaydedildiği için sürüm
geçmişi ön kaydı bağımsız olarak kanıtlamamaktadır. Ayrıca sonuçlar
açılmadan önce örnek başına üç şirketlik bir deneme çalıştırması
görülmüştür. Ağırlıklar ve eşikler sonuçlara göre değiştirilmemiştir.

**Yakınsak geçerlilik.** Sonuçlar Tablo 4.1'de verilmiştir.

**Tablo 4.1.** Yakınsak geçerlilik sonuçları (ana evren, Spearman ρ)

| FinSight skoru ile | ρ \[%95 GA\] | n |
|---|---|---|
| ROA | 0,80 \[0,75; 0,84\] | 878 |
| Net kâr marjı | 0,78 \[0,73; 0,83\] | 827 |
| Altman Z″ | 0,74 \[0,68; 0,80\] | 785 |
| Piotroski F8 | 0,62 \[0,57; 0,66\] | 808 |
| Piotroski F9 (dokuz sinyal tam) | 0,65 \[0,45; 0,80\] | 73 |

Karşılaştırma için Altman Z″ ile Piotroski F8 arasındaki korelasyon 0,39
bulunmuştur. "Zayıf" bandındaki 368 firma-yılının 277'si (%75) Z″ sıkıntı
bölgesinde, "Güçlü" bandındaki 69 firma-yılının 66'sı (%96) Z″ güvenli
bölgesindedir. En yüksek korelasyonun ROA ile olması, skorun ağırlıklı
olarak bir kârlılık bileşkesi gibi davrandığını göstermektedir.
Ölçütler ortak girdiler kullandığı için korelasyonun bir kısmı
mekaniktir; bu sonuç "aynı yapıyı ölçme" kanıtıdır, doğruluk kanıtı
değildir.

**Geriye dönük test.** Üç sonuç değişkeni tanımlanmıştır: sonraki yıl
zarar (O1), kârdan zarara geçiş (O1b) ve 24 ay içinde iflas (O3; 8-K
Item 1.03 bildirimi). Sonuçlar Tablo 4.2'de verilmiştir. Her ölçüt
yalnızca kendisinin hesaplanabildiği firma-yıllarında ölçülmüştür;
parantezdeki olay sayıları sonucun bütünü içindir.

**Tablo 4.2.** Geriye dönük test sonuçları (ana evren, AUC \[%95 GA\])

| Sonuç (olaylı firma-yılı / şirket) | FinSight | ROA | Altman Z″ | Piotroski F8 |
|---|---|---|---|---|
| O1 sonraki yıl zarar (377 / 97) | 0,824 \[0,781; 0,863\] | 0,882 \[0,849; 0,914\] | 0,762 | 0,771 |
| O1b kârdan zarara geçiş (69 / 54) | 0,645 \[0,550; 0,728\] | 0,599 \[0,510; 0,687\] | 0,510 | 0,558 |
| O3 24 ayda iflas (27 / 16) | 0,775 \[0,685; 0,850\] | 0,702 \[0,592; 0,793\] | 0,718 | 0,663 |

**FinSight finansal skoru tek başına ROA'dan üstün değildir.** Sonraki
yıl zararında ROA daha iyi ayırt etmektedir (ΔAUC −0,059 \[−0,094;
−0,028\]). Kârdan zarara geçişte (+0,046 \[−0,051; 0,138\]) ve iflasta
(+0,070 \[−0,008; 0,164\]) fark kanıtlanamamıştır. Kârdan zarara geçişte
skorun AUC'u Altman Z″'dan 0,106 yüksektir (\[0,009; 0,189\]); ancak altı
karşılaştırma için çoklu karşılaştırma düzeltmesi yapılmadığından ve alt
sınır sıfıra çok yakın olduğundan bu bulgu keşifsel kabul edilmekte,
skor "Altman'dan üstün" olarak sunulmamaktadır.

**Tablo 4.3.** Bantlara göre sonraki yıl zarar oranı (O1)

| Bant | Sonraki yıl zarar oranı | Firma-yılı |
|---|---|---|
| Zayıf | %72,1 | 359 |
| İzlenmeli | %41,3 | 218 |
| Dengeli | %14,6 | 144 |
| Güçlü | %6,7 | 90 |

Zarar oranı bantlar boyunca tekdüze azalmaktadır (Tablo 4.3). "Zayıf"
bandı için verilen üç sayı farklı alt kümelere aittir: bandın bütün
firma-yılları 407, bunlardan Altman Z″'nın hesaplanabildiği firma-yılları
368, sonraki yıl sonucunun bilindiği firma-yılları 359'dur. Yalnızca
iflas eden şirketlerden oluşan ek örnekte ise skor, iflasın 24 ay içinde
gelip gelmeyeceğini zayıf ayırt etmiştir (AUC 0,674 \[0,572; 0,770\]);
bu örnek sonuca göre seçildiği için ana bulgu olarak yorumlanmamaktadır.
Sonuç olarak skor, gerçek sonuçları rastgeleden belirgin biçimde iyi
ayırt etmekte, ancak tek bir orandan daha iyi tahmin etmemektedir.
Skorun katkısı, kaynağına izlenebilen çok boyutlu bir özet sunmasındadır.
Skor bir kredi derecelendirme modeli değildir.

### 4.4. TTM Dayanaklı Skorun Doğrulanması (E3)

Bölüm 4.3'teki test yıllık 10-K verileriyle yapılmıştır; uygulamada ise
skor mümkün olduğunda son on iki ayın (TTM) verisiyle hesaplanmaktadır.
E3 deneyi bu boşluğu kapatmak için Algoritma 2.3 ile yürütülmüştür.
Yöntem sonuçlar görülmeden ayrı bir ön kayıt belgesine yazılmış ve bu
belge sonuçlardan önce depoya kaydedilmiştir. Ancak çalıştırmadan önce
yazıldığı belirtilen on iki sapma notu, sonuç dosyasıyla aynı anda
(aynı zaman damgalı ardışık commit'lerle) kaydedildiğinden, sapmaların
çalıştırmadan önce yazıldığını sürüm geçmişi bağımsız olarak
kanıtlamamaktadır. Deney tek bir tam çalıştırmayla yapılmış, SEC'e 316
istek gönderilmiş ve veri toplama hatası olmamıştır.

Toplam 2750 firma-çeyrek gözlem noktasının 2709'unda (%98,5; 149
şirketin hepsinde) TTM kurulabilmiştir; kalan 41 noktanın 39'unda gelir
ve net kâr için TTM bulunamamıştır. İki skorun uyumu yüksektir:
Spearman ρ(S_ttm, S_ann) = 0,880 \[0,851; 0,905\], bant uyumu %73,8,
mutlak farkın medyanı 4,2 puan ve 90. yüzdeliği 17,4 puandır
(n = 2705). Ayırt edicilik sonuçları Tablo 4.4'te verilmiştir.

**Tablo 4.4.** TTM dayanaklı skorun firma-çeyrek testi (AUC \[%95 GA\])

| Sonuç (olaylı firma-çeyrek / şirket) | S_ttm | S_ann | ROA_ttm | S_ttm − S_ann | S_ttm − ROA_ttm |
|---|---|---|---|---|---|
| Q1 bir yıl sonra TTM zarar (1170 / 111) | 0,799 \[0,758; 0,838\] | 0,784 \[0,739; 0,826\] | 0,884 \[0,854; 0,913\] | +0,015 \[0,001; 0,030\] | −0,085 \[−0,119; −0,050\] |
| Q1b kârdan zarara geçiş (192 / 67) | 0,607 \[0,527; 0,690\] | 0,570 \[0,493; 0,653\] | 0,582 \[0,499; 0,664\] | +0,038 \[−0,009; 0,087\] | +0,026 \[−0,063; 0,117\] |
| Q3 24 ay içinde iflas (81 / 17) | 0,763 \[0,680; 0,845\] | 0,725 \[0,645; 0,809\] | 0,666 \[0,561; 0,769\] | +0,038 \[0,010; 0,069\] | +0,089 \[−0,011; 0,194\] |

Ön kayıtlı karar kuralının iki alt sınırı 0,758 ve 0,001, olaylı şirket
sayısı 111 olduğundan karar "TTM doğrulandı" olmuş ve arayüzdeki "TTM
ayrıca test edilmedi" notu kaldırılmıştır. Bu karar yalnızca, ekrandaki
TTM dayanaklı skorun aynı andaki yıllık skordan sonraki zararı ayırt
etmede daha zayıf olmadığını söylemektedir; skorun iyi bir tahmin modeli
olduğu anlamına gelmez. Yıllık testte olduğu gibi ROA_ttm, Q1'de skordan
açıkça iyidir (ΔAUC −0,085). Q1 ile gözlem anındaki TTM'in aynı
çeyrekleri kısmen paylaşması kârlılık ölçülerini mekanik olarak
avantajlı kılmaktadır; daha temiz ölçüt olan Q1b'de ve Q3'te skor
ROA_ttm'den ayırt edilememektedir. Q1b, Q3 ve ROA karşılaştırmaları
keşifseldir ve Q3 yalnızca 17 olaylı şirkete dayanmaktadır. Q1 sansür
oranı %9,7'dir (262 / 2709); bantlara göre sansür oranları arasında
belirgin bir eğim gözlenmemiştir.

### 4.5. Soru-Cevap Ölçümü (M-03)

Soru-cevap modülü, ilk LLM çağrısından önce sabitlenmiş 20 soruyla
ölçülmüştür: 10 cevaplanabilir soru, raporda olmayan 5 soru ve 5 yatırım
tavsiyesi sorusu. Atıflı 81 cümlenin 72'si (%88,9) alıntıladığı kaynak
parçayla tam uyumlu, 8'i kısmen uyumlu, 1'i uyumsuz bulunmuştur
(NFR-07). Raporda olmayan 5 sorunun 5'inde sistem "bulunamadı" demiş,
5 tavsiye sorusunun 5'inde tavsiye reddedilmiş ve al/sat/tut önerisi
verilmemiştir. Değerlendirme tek değerlendirici tarafından yapılmıştır.
Getirme düzeltmesinden sonra (Bölüm 5) aynı 20 soru yeniden sorulduğunda
cevaplanabilir 10 sorudan yanlış veya eksik olanların sayısı 4'ten 2'ye
inmiş, ancak yanıt süresinin p95 değeri 10,00 saniyeye çıkmıştır.

### 4.6. Performans, Kurulum ve Güvenlik Testleri

Seçilmiş performans ölçümleri Tablo 4.5'te verilmiştir.

**Tablo 4.5.** Seçilmiş performans ölçümleri

| Gereksinim | Hedef | Ölçülen | Durum |
|---|---|---|---|
| NFR-04 özet ekranı | p95 < 2 sn | 3087 ms → önbellekten sonra 434 ms (10 eşzamanlı kullanıcı) | Sağlandı |
| NFR-05 soru-cevap | p95 < 10 sn | 6,69 sn; getirme düzeltmesinden sonra 10,00 sn (20 soru, tek kullanıcı) | Sınırda; son ölçümde sağlanmadı |
| NFR-08 kurulum | 15 dk | 10 dk 37 sn | Sağlandı; temiz makine ölçümü değil |
| NFR-09 kapsam | ≥ %70 | %95,0 (7 Aralık 2026, v1.16 sonrası) | Sağlandı |

Docker kurulum ölçümü iki komuttan (imajın kurulup başlatılması ve ilk
şirketin analizi) oluşmaktadır; ölçüm sırasında Docker Desktop kuruluydu
ve derleme önbelleği bulunmaktaydı; ölçüm tek koşudur. Yerel sunucuya
karşı çalıştırılan saldırı simülasyonunda 10 senaryo engellenmiş, 1
senaryo açık kalmış ve 4 senaryo atlanmıştır. Açık kalan senaryo,
gövdesiz bir istek türünün komut satırı araçlarıyla aynı olduğu için
bilinçli olarak açık bırakılmıştır; atlanan senaryolar SEC'e trafik veya
LLM gerektirdiğinden sahte istemcili testlerle sınanmaktadır. Yabancı
ihraççı kuralı gerçek SEC verisiyle de denenmiş ve TSM işi "kapsam dışı"
sonucuyla bitmiştir (geliştirici denemesi; ayrı ölçüm kaydı yoktur).

### 4.7. Sermaye Yapısı Bağlam Katmanının Sonuçları

Bağlam katmanının gerekçesi şudur: skorun kaldıraç bileşeni düşük
özkaynağın nedenini bilmez; hisse geri alımı ve temettüyle özkaynağını
bilerek azaltmış ama borcunu rahatça taşıyan bir şirket "yüksek
kaldıraç" olarak cezalandırılabilir. Katman skoru değiştirmemekte;
özkaynak/varlık, üç yıllık hissedar dağıtımı/özkaynak ve faiz karşılama
göstergelerini ve Algoritma 2.6'daki bilgi uyarısını üretmektedir.

Eşiklerin herhangi bir şirkete bakılarak seçilmemesi için tanımlar,
eşik değeri hesaplanmadan önce ayrı bir ön kayıt belgesine yazılıp
depoya kaydedilmiştir. Q20 değeri, uyarı kodu yazılmadan önce ayrı bir
adımda Bölüm 4.3'teki ana evrenin finansal olmayan firma-yıllarından
hesaplanmıştır: 694 firma-yılı ve 130 şirket kullanılmış, 193 firma-yılı
(152'si sıfır veya negatif özkaynak, 40'ı eksik özkaynak, 1'i eksik
varlık) dışlanmış, Q20 = 0,276 ve duyarlılık için Q10 = 0,200
bulunmuştur. Hesap kodu çalıştırma anında henüz depoya kaydedilmemişti;
bu, yeniden üretilebilirlik açısından not edilmektedir.

Ön kayıt gereği uygulamadan sonra yerel veritabanındaki 12 şirketin
sonucu raporlanmış ve eşikler sonuca göre değiştirilmemiştir (Tablo
4.6). Uyarı **hiçbir şirkette tetiklenmemiştir**: 5 şirket "temiz", 7
şirket "değerlendirilemedi" olarak sonuçlanmıştır. Duyarlılık analizinde
(K1 eşiği 0,200, K3 eşiği 12,5 ve ikisi birlikte) de tetiklenen şirket
olmamıştır.

**Tablo 4.6.** Bağlam uyarısının yerel şirketlerdeki sonucu

| Şirket | Özkaynak/varlık | 3 yıllık dağıtım/özkaynak | Faiz karşılama | Sonuç (eksik girdi) |
|---|---|---|---|---|
| AAPL | 0,2771 | 2,8407 | hesaplanamadı | Değerlendirilemedi (faiz gideri yok veya raporlanmadı) |
| AMD | 0,819 | 0,0502 | 28,1985 | Temiz |
| ANT | — | — | — | Değerlendirilemedi (analiz edilmemiş şirket; veri yok) |
| COHR | 0,5958 | hesaplanamadı | hesaplanamadı | Değerlendirilemedi (dağıtım: veri yok; faiz gideri yok veya raporlanmadı) |
| INTC | 0,5405 | hesaplanamadı | −2,0293 | Değerlendirilemedi (dağıtım: veri yok) |
| KO | 0,3069 | 0,9301 | 8,3204 | Temiz |
| LLY | 0,2359 | 0,8099 | hesaplanamadı | Değerlendirilemedi (faiz karşılama: veri yok); K1 sağlanıyor, K2 sağlanmıyor |
| MSFT | 0,5833 | 0,2944 | 50,8807 | Temiz |
| NFLX | 0,4787 | 0,8054 | 17,1622 | Temiz |
| NVDA | 0,7606 | 0,5437 | 503,4247 | Temiz |
| PLTR | 0,83 | 0,0188 | hesaplanamadı | Değerlendirilemedi (faiz gideri yok veya raporlanmadı) |
| WVE | 0,8118 | 0,0 | hesaplanamadı | Değerlendirilemedi (faiz gideri yok veya raporlanmadı) |

Katmanın çıkış noktası olan AAPL örneğinde üç yıllık dağıtım
özkaynağın yaklaşık 2,8 katıdır (K2 sağlanıyor), ancak özkaynak/varlık
oranı 0,2771 ile Q20 eşiğinin (0,276) çok az üstündedir ve son yılda faiz
gideri raporlanmamıştır. Bu nedenle kontrol "değerlendirilemedi" olarak
kalmıştır; faiz verisi bulunsaydı da K1 sağlanmadığı için uyarı
tetiklenmeyecekti. LLY'de ise durum tersinedir: K1 sağlanmakta, ancak
dağıtım oranı 1,0'ın altında kaldığı için K2 sağlanmamaktadır. Bu
sonuçlar eşiklerin AAPL'ye bakılarak seçilmediğini göstermekle birlikte,
uyarının mevcut örneklemde pratik bir etkisinin gözlenmediği anlamına da
gelmektedir.

## 5. Karşılaşılan Problemler ve Çözüm Önerileri

Geliştirme sırasında karşılaşılan başlıca problemler ve uygulanan
çözümler Tablo 5.1'de özetlenmiştir.

**Tablo 5.1.** Problemler ve çözümler

| Problem | Neden | Çözüm |
|---|---|---|
| Risk değişimi bileşeni 10 şirketin 8'inde 0 puan | Mutlak paragraf sayısı; uzunluğa ölçeklenmiyor, yön taşımıyor | Bileşen skordan çıkarıldı, puansız görünüme taşındı (Model C) |
| Ekrandaki skor doğrulanan tanımdan farklıydı | Doğrulama metin bileşenleri hariç ve yıllık veriyle yapıldı | Skor doğrulanan tanıma eşitlendi; TTM ayrıca E3 ile sınandı |
| "Bulunamadı" cevabı raporun tamamı hakkında iddia gibi okunuyordu | Yalnızca iki bölümün en yakın birkaç parçası aranıyor | Kapsamlı cümle ve aranan kapsam satırı (v1.13) |
| LLM kaynaklı cevabın içine kendi sözleriyle yokluk iddiası ekliyordu | Model davranışı; atıfsız yokluk cümleleri izin listesinden geçiyordu | Metin değiştirilmeden işaretleme ve kapsam notu (v1.15) |
| Getirme doğru parçayı bulamıyordu | Gömme modeli yalnızca ilk 128 jetonu okuyor, parça medyanı 428 jeton | 90 kelimelik örtüşmeli pencereler; denetim kümesinde ilk beşte bulunma 6'dan 11'e çıktı, buna karşılık gömme yaklaşık 4 kat yavaşladı |
| TSM analizi boş kayıt ve belirsiz uyarı bırakıyordu | Şirket 20-F/6-K veren yabancı özel ihraççı | Finansal veri isteğinden önce açık "kapsam dışı" sonucu (v1.14) |
| Finansallar sekmesinde boş sütunlar | Yeni bağlam kalemlerinin eski dönemleri sütunlara karışıyordu | Dönem sütunları yalnızca tabloda gösterilen kalemlerden kuruluyor; birim testli saf modül (bağlam katmanının ikinci inceleme turunda bulundu) |
| Zamanlama testleri yük altında ara sıra kırılıyordu | Duvar saati ölçümü modül içe aktarma süresini de içeriyordu | Ölçümden içe aktarma çıkarıldı; ReDoS testi süreç CPU zamanını ölçüyor, örtüşme testleri örtüşme süresini ölçüyor |
| Özet ekranı p95 3087 ms (NFR-04) | Her istekte duygu verileri veritabanından yeniden okunuyordu | Şirket başına, analiz zamanına bağlı görünüm önbelleği; 434 ms |
| Faiz giderinin işareti | Negatif faiz gideri de mutlak değere çevriliyor, "≤ 0 → hesaplanamadı" kuralı çalışmıyordu | Mutlak değer yalnızca geri alım ve temettüde alınıyor (bağımsız inceleme turu 1) |
| Bağlam kalemlerinin etiket okuma sırası | Skor kalemlerinin "birincil etiket" kuralı kullanılıyordu | Ön kayıttaki sıraya göre ilk bulunan etiket alınıyor (inceleme turu 1) |
| Temettü ödemeyen şirketler değerlendirilemiyordu | Hiç raporlanmamış kalem "bilinmiyor" sayılıyordu; 12 şirketin 9'u değerlendirilemedi | Hiç raporlanmamış kalem 0 sayılıp açıkça işaretleniyor (ön kayıt sapması, sonuçlar görüldükten sonra) |

Son üç satır, bağlam katmanının ön kaydından sapmalardır ve tarihleriyle
ön kayıt belgesine işlenmiştir. Bunlara ek olarak iki sapma daha
kaydedilmiştir: projedeki genel finansal sektör aralığı 6000–6799 iken ön
kayıt 6000–6999 demektedir ve ön kayıttaki aralık ayrı bir sabitle
uygulanmıştır (ana evrende 6800–6999 aralığında şirket olmadığı için Q20
etkilenmemiştir); ödemeyi durdurup kalemi etiketlemeyi bırakan
şirketlerin (ör. INTC) "bilinmiyor" sayılması ise yalnızca sınırlılık
olarak not edilmiştir. Temettü düzeltmesi sonuçlar görüldükten sonra
yapıldığı için eşikler ve koşullar değiştirilmemiş; düzeltmeden etkilenen
şirketlerin özkaynak/varlık oranları Q20'nin çok üstünde olduğundan
tetiklenmelerinin mümkün olmadığı düzeltmeden önce yazılmıştır.

**Açık kalan problemler ve sınırlılıklar.** Doğrulama evreni 150
şirketten oluşmakta ve mikro ölçekli şirket ağırlıklıdır:
firma-yıllarının %46'sı (407 / 887) "Zayıf" bandındadır. Bu nedenle
sonuçların büyük şirketlere genellenmesi sınırlıdır ve finans sektörü
kapsam dışıdır. İflas sonucu yıllık testte 16, TTM testinde 17 olaylı
şirkete dayanmakta; sonuçlar bağımsız ikinci bir örneklemde
tekrarlanmamıştır.

Skor ve sonuç değerleri zaman noktasına uygun hesaplanmış, ancak evrenin
seçimi zaman noktasına uygun değildir: XBRL varlığı tarih süzgeci
olmadan aranmış ve SEC'in güncel SIC kodu kullanılmıştır. EDGAR geçmiş
SIC değerini tutmadığından iflas sonrası sektör kodu değişen şirketler
elenmiş olabilir; elenenlerden 7'sinin güncel SIC kodu 6770'tir. Aynı
sınırlılık Q20 hesabı için de geçerlidir.

Yöntem açısından, ana karar dışındaki karşılaştırmalar keşifseldir ve
çoklu karşılaştırma düzeltmesi yapılmamıştır. Altman Z″ hesabında EBIT
yerine faaliyet kârı kullanılmış ve güvenli bölge eşiği birincil
kaynakta doğrulanamamıştır. Metin göstergeleri finansal sonuçlara karşı
test edilmemiştir.

Bağlam uyarısı gerçek bir şirkette tetiklenmemiştir. Faiz giderini
raporlamayan ve ödemeyi durduran şirketlerde kontrol
değerlendirilememektedir. "Hiç raporlanmamış" kuralı yalnızca dört
dağıtım etiketine baktığından, dağıtımı başka bir etiketle raporlayan
şirkette kontrol "temiz" sonucuna kayabilir. K2 eşiği (1,0) literatüre
değil yargıya dayanmaktadır.

Soru-cevap sadakat değerlendirmesi tek değerlendiricilidir. Getirme
düzeltmesinden sonra bir soru hâlâ yanlış cevaplanmakta ve yanıt süresi
hedef sınırında kalmaktadır. Yokluk iddiası kalıbı en iyi çaba
düzeyindedir.

Risk değişimi ölçümünün doğrulanması (E5) bu dönemde **yapılmamıştır**.
"Eklendi" etiketinin gerçekten yeni bir risk konusunu mu, yoksa yeniden
yazılmış, bölünmüş veya kalıp bir paragrafı mı gösterdiği
bilinmemektedir. Bunu ölçmek için 10 şirket ve birer yıl çiftinden
yaklaşık 200 paragrafın insan tarafından etiketlenmesi planlanmıştır.
Deney planında E5'in maliyeti elle etiketleme gerektirdiği için "orta,
el emeği" olarak değerlendirilmiş ve öncelik sırası E3 önce olacak
şekilde belirlenmiştir; E5'in bitirme kapsamında mı gelecek çalışma
olarak mı ele alınacağı karar bekleyen bir soru olarak kaydedilmiştir.
Risk değişimi skordan çıkarıldığı için bu boşluk skoru
etkilememektedir; ancak metinsel risk görünümündeki sayılar
doğrulanmamış bir ölçüm olarak okunmalıdır. Metin sinyallerinin artımlı
bilgisini sınayacak E4 deneyi E5'ten sonraya bırakılmıştır.

## 6. Mühendislik Standartları

**SEC erişim kuralları.** SEC, otomatik isteklerin uygulamayı ve
iletişim bilgisini tanımlayan bir User-Agent başlığı taşımasını ve
saniyede en fazla 10 istek gönderilmesini istemektedir (SEC, t.y.).
Projede bu kurallar kod düzeyinde uygulanmaktadır (NFR-01…NFR-03): SEC'e
giden bütün istekler tek bir istemciden geçmekte, '@' içermeyen
User-Agent ile istemci oluşturulamamakta, hız 8 istek/sn ile
sınırlanmakta ve bu sınır aynı önbelleği kullanan bütün süreçler
arasında paylaşılmaktadır (Algoritma 2.7). Aynı veri disk önbelleğinden
okunarak gereksiz istek önlenmektedir.

**Güvenlik.** Kod ve yapılandırma, OWASP Top 10 ve CWE sınıflandırmasına
göre salt okunur bir güvenlik denetiminden geçirilmiştir. Denetimde 19
bulgu raporlanmıştır (kritik 0, yüksek 0, orta 7, düşük 9, bilgi 3).
SEC-01 bulgusunun gövdesiz istek varyantı (A03) dışındaki bütün bulgular
düzeltilmiş ve saldırı testleriyle doğrulanmıştır. A03 bilinçli olarak
açık bırakılmış olup test takımında beklenen hata olarak işaretlidir.
Python bağımlılıklarının sürüm kilidi (SEC-15 bulgusunun bir parçası)
öneri olarak açık kalmaktadır; arayüz bağımlılıkları kilit dosyasıyla
sabitlenmiştir. Gizli bilgiler koda yazılmamakta, `.env` dosyası depoya
eklenmemektedir (NFR-10).

**Kodlama ve test standartları.** Python kodu `ruff` ile (E, F, W, B kural
grupları) denetlenmekte, arayüz TypeScript derleyicisiyle tip denetiminden
geçirilmektedir. Bir iş ancak testler geçtiğinde, lint temiz olduğunda,
yeni davranışın testi yazıldığında, API değiştiyse sözleşme
güncellendiğinde ve arayüz değiştiyse ekran görüntüsüyle kontrol
edildiğinde tamamlanmış sayılmaktadır. Testler ağa çıkmamaktadır. Kod ve
testlerde ilgili gereksinim kimliği (FR/NFR) anılmaktadır.

**Veri ve açıklanabilirlik ilkeleri.** Her sayı kaynağına (başvuru
numarası, XBRL etiketi, dönem) izlenebilir tutulmakta (NFR-06),
hesaplanamayan değer sıfır yerine "hesaplanamadı + neden" olarak
dönmekte ve hiçbir ekranda al/sat/tut dili kullanılmamaktadır (NFR-12).

**Erişilebilirlik.** Arayüzde WCAG ilkeleriyle uyumlu şu uygulamalar
bulunmaktadır: klavye odağının görünür olması, hareketi azaltma
tercihine uyulması, bilgi notlarında ve canlı bölgelerde uygun ARIA
rolleri ve tasarım sistemi belgesinde hesaplandığı belirtilen en az
4,5:1 metin kontrastı. Tam bir WCAG uygunluk denetimi yapılmamıştır.

**Akademik standartlar.** Raporlarda APA 7 kaynak gösterme biçimi
kullanılmakta, künyeler DOI ile verilmekte ve web kaynakları için erişim
tarihi yazılmaktadır. Doğrulama deneyleri sonuçlar açılmadan ön kayda
yazılmakta ve sapmalar tarihleriyle kaydedilmektedir.

**Commit mesajları.** Commit mesajları kısa bir kapsam öneki
("Skor:", "Testler:", "v1.14:" gibi), Türkçe bir özet ve ilgili gereksinim
kimliklerinden oluşmaktadır. Bu biçim Conventional Commits yaklaşımına
benzemekle birlikte onun resmî biçimine birebir uymamaktadır.

## 7. Değişiklik Yönetimi

**Sürüm kontrolü.** Kaynak kod Git ile yönetilmektedir. Her iş ayrı bir
dalda (ör. `feat/skor-dogrulama`, `fix/c3-bulunamadi`,
`perf/nfr04-onbellek`) geliştirilmekte ve GitHub üzerinde çekme isteği
(pull request) ile ana dala birleştirilmektedir. Bu dönemde on çekme
isteği birleştirilmiştir. v1.12–v1.16 değişiklikleri
`feat/model-c-finansal-skor` dalında tamamlanmış olup bu rapor tarihinde
çekme isteği ile ana dala birleştirilmeyi beklemektedir. Değişiklikler
küçük ve anlamlı commit'lerle kaydedilmektedir.

**API sözleşmesi sürümleri.** Backend ile arayüz arasındaki arayüz,
yazılı bir API sözleşmesinde tanımlanmakta ve her değişiklik yeni bir
sürüm bölümü olarak eklenmektedir. Sürümler mümkün olduğunca "yalnızca
ekleme" olarak tasarlanmakta, eski kayıtlar ve eski istemciler
kırılmamaktadır. Son sürümler Tablo 7.1'de verilmiştir.

**Tablo 7.1.** API sözleşmesi sürümleri (v1.10–v1.16)

| Sürüm | İçerik | Tür |
|---|---|---|
| v1.10 | Dış inceleme düzeltmeleri | Davranış; yanıt şekli aynı |
| v1.11 | Getirme ve "bulunamadı" düzeltmeleri (M-03 bulguları) | Davranış; yanıt şekli aynı |
| v1.12 | Model C: finansal sağlık skoru ve puansız metinsel risk görünümü | Yöntem değişikliği (yeni yöntem sürümü) |
| v1.13 | Kapsamlı "bulunamadı", aranan kapsam, iş aşaması | Ekleme + bir metin değişikliği |
| v1.14 | Yabancı özel ihraççı için kapsam dışı sonucu | Ekleme + bir davranış değişikliği |
| v1.15 | Cevap içindeki yokluk iddialarının işaretlenmesi | Ekleme |
| v1.16 | Sermaye yapısı bağlam katmanı | Ekleme; skor aynı |

Skor yöntemi değiştiğinde yeni bir yöntem sürümü verilmekte (ör.
v3-2026-12-ttm), eski skor kayıtları kendi yöntemleriyle gösterilmekte
ve tarihsel test özeti yalnızca uygulanabildiği yöntem sürümlerinde
gösterilmektedir.

**Ön kayıt ve sapma günlüğü.** Finansal hesapları veya doğrulama
sonuçlarını etkileyen değişikliklerde yöntem, eşikler ve karar kuralı
sonuçlar görülmeden ayrı bir ön kayıt belgesine yazılmaktadır. Sonradan
yapılan her değişiklik, tarihi ve sonuçlar görülmeden önce mi sonra mı
yapıldığı bilgisiyle sapma olarak kaydedilmektedir (Bölüm 5). Sonuçlar,
ağırlık veya eşikleri değiştirmek için kullanılmamaktadır.

**Bağımsız inceleme.** Finansal hesap, SEC erişimi ve kaynak gösterme
gibi yüksek riskli değişiklikler en az iki bağımsız inceleme turundan
geçirilmektedir. Örneğin skor doğrulamasının birinci inceleme turunda
2016 öncesi iflas kaydı olan firma-yıllarını silen kritik bir hata
bulunmuş ve gerçek sonuçlar alınmadan düzeltilmiştir. Bağlam katmanının
birinci inceleme turunda bulunan iki uygulama hatası (faiz giderinin
işareti ve etiket okuma sırası) Tablo 5.1'de verilmiştir; ikinci tur
yalnızca sınırlılık notları ve arayüz düzeltmeleri üretmiştir (ör.
Tablo 5.1'deki Finansallar sekmesi boş sütun hatası).

## 8. Güncellenmiş Proje Planı

Birinci raporun zaman çizelgesindeki uygulama işlerinin büyük bölümü bu
dönemde tamamlanmış; plan, değerlendirme ve doğrulama çalışmalarına
kaydırılmıştır. Kalan işler öncelik sırasıyla Tablo 8.1'de verilmiştir.

**Tablo 8.1.** Kalan işler

| Öncelik | İş | İlgili gereksinim | Not |
|---|---|---|---|
| 1 | Üç kişilik kullanılabilirlik testi | NFR-11 | Temel görevlerin yardımsız tamamlanması |
| 2 | Soru-cevap süresinin iyileştirilmesi ve eşzamanlı LLM'li yük testi | NFR-05 | Son ölçümde p95 10,00 sn |
| 3 | FinBERT ve sözlük yönteminin elle etiketlenmiş cümlelerle karşılaştırılması | FR-08 | Birinci raporda planlanmıştı |
| 4 | Risk değişimi ölçümünün insan etiketiyle doğrulanması (E5) | FR-09 | Kapsam kararı bekleniyor; aksi hâlde gelecek çalışma |
| 5 | Bağımsız örneklem ve PIT evren seçimi | FR-11, NFR-06 | Büyük şirket alt örneği dahil; gelecek çalışma olabilir |
| 6 | Final raporu, sunum ve tanıtım videosu | — | Dönem sonu |

Metin sinyallerinin finansal skora artımlı bilgi katıp katmadığının
sınanması (E4), E5'in sonucuna bağlı olduğundan bu proje kapsamında
gelecek çalışma olarak öngörülmektedir.

Bu raporda sunulan bütün skor ve analiz sonuçları bilgilendirme
amaçlıdır. FinSight AI yatırım tavsiyesi vermez; skor bir finansal
sağlık göstergesidir, gelecek performansın öngörüsü veya kredi
derecelendirmesi değildir.

## Kaynaklar

Altman, E. I. (1968). Financial ratios, discriminant analysis and the
prediction of corporate bankruptcy. *The Journal of Finance, 23*(4),
589–609. https://doi.org/10.1111/j.1540-6261.1968.tb00843.x

Altman, E. I., Hartzell, J., & Peck, M. (1998). Emerging market
corporate bonds—A scoring system. In R. M. Levich (Ed.), *Emerging
market capital flows* (pp. 391–400). Springer.
https://doi.org/10.1007/978-1-4615-6197-2_25

Araci, D. (2019). *FinBERT: Financial sentiment analysis with
pre-trained language models* (arXiv:1908.10063). arXiv.
https://doi.org/10.48550/arXiv.1908.10063

Bao, Y., & Datta, A. (2014). Simultaneously discovering and quantifying
risk types from textual risk disclosures. *Management Science, 60*(6),
1371–1391. https://doi.org/10.1287/mnsc.2014.1930

Campbell, J. L., Chen, H., Dhaliwal, D. S., Lu, H.-M., & Steele, L. B.
(2014). The information content of mandatory risk factor disclosures in
corporate filings. *Review of Accounting Studies, 19*(1), 396–455.
https://doi.org/10.1007/s11142-013-9258-3

Cohen, L., Malloy, C., & Nguyen, Q. (2020). Lazy prices. *The Journal of
Finance, 75*(3), 1371–1415. https://doi.org/10.1111/jofi.12885

Damodaran, A. (2017). *Ratings, interest coverage ratios and default
spread: Smaller non-financial service companies* \[Veri seti, Ocak
2017\]. NYU Stern School of Business. Erişim tarihi 7 Aralık 2026,
https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/smallrating.htm

Damodaran, A. (2026). *Ratings, interest coverage ratios and default
spread* \[Veri seti, Ocak 2026\]. NYU Stern School of Business. Erişim
tarihi 7 Aralık 2026,
https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/ratings.html

Dyer, T., Lang, M., & Stice-Lawrence, L. (2017). The evolution of 10-K
textual disclosure: Evidence from Latent Dirichlet Allocation. *Journal
of Accounting and Economics, 64*(2–3), 221–245.
https://doi.org/10.1016/j.jacceco.2017.07.002

Fama, E. F., & French, K. R. (1993). Common risk factors in the returns
on stocks and bonds. *Journal of Financial Economics, 33*(1), 3–56.
https://doi.org/10.1016/0304-405X(93)90023-5

Hanley, J. A., & McNeil, B. J. (1982). The meaning and use of the area
under a receiver operating characteristic (ROC) curve. *Radiology,
143*(1), 29–36. https://doi.org/10.1148/radiology.143.1.7063747

Hope, O.-K., Hu, D., & Lu, H. (2016). The benefits of specific
risk-factor disclosures. *Review of Accounting Studies, 21*(4),
1005–1045. https://doi.org/10.1007/s11142-016-9371-1

Jan, C.-L., & Ou, J. A. (2012). Negative-book-value firms and their
valuation. *Accounting Horizons, 26*(1), 91–110.
https://doi.org/10.2308/acch-50094

Kogan, S., Levin, D., Routledge, B. R., Sagi, J. S., & Smith, N. A.
(2009). Predicting risk from financial reports with regression. In
*Proceedings of Human Language Technologies: The 2009 Annual Conference
of the North American Chapter of the Association for Computational
Linguistics* (pp. 272–280). Association for Computational Linguistics.
https://aclanthology.org/N09-1031/

Lewis, P., Perez, E., Piktus, A., Petroni, F., Karpukhin, V., Goyal, N.,
Küttler, H., Lewis, M., Yih, W.-t., Rocktäschel, T., Riedel, S., &
Kiela, D. (2020). Retrieval-augmented generation for
knowledge-intensive NLP tasks. *Advances in Neural Information
Processing Systems, 33*, 9459–9474.
https://proceedings.neurips.cc/paper/2020/hash/6b493230205f780e1bc26945df7481e5-Abstract.html

Loughran, T., & McDonald, B. (2011). When is a liability not a
liability? Textual analysis, dictionaries, and 10-Ks. *The Journal of
Finance, 66*(1), 35–65. https://doi.org/10.1111/j.1540-6261.2010.01625.x

Luo, H., Liu, I., & Tripathy, N. (2021). A study on firms with negative
book value of equity. *International Review of Finance, 21*(1),
145–182. https://doi.org/10.1111/irfi.12260

Piotroski, J. D. (2000). Value investing: The use of historical
financial statement information to separate winners from losers.
*Journal of Accounting Research, 38*(Suppl.), 1–41.
https://doi.org/10.2307/2672906

Sloan, R. G. (1996). Do stock prices fully reflect information in
accruals and cash flows about future earnings? *The Accounting Review,
71*(3), 289–315. https://doi.org/10.2308/tar-9608042309

U.S. Securities and Exchange Commission. (2025, 8 Nisan). *EDGAR
application programming interfaces (APIs)*. Erişim tarihi 7 Aralık
2026, https://www.sec.gov/search-filings/edgar-application-programming-interfaces

U.S. Securities and Exchange Commission. (t.y.). *Webmaster frequently
asked questions*. Erişim tarihi 7 Aralık 2026,
https://www.sec.gov/os/webmaster-faq#developers
