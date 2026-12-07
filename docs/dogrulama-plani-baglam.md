# Ön kayıt: sermaye yapısı bağlam katmanı ve `capital_return_low_equity` uyarısı

Durum: **ön kayıt (7 Aralık 2026)**. Bu belge, eşik değerleri hesaplanmadan ve herhangi bir
şirkete (özellikle AAPL) uygulanmadan önce commit edilir. Sonradan yapılan her değişiklik
"sapma" olarak §7'ye tarihli yazılır.

Gerekçe: `docs/geri-bildirim-arastirma-raporu.md` §5. Kaldıraç bileşeni, düşük özkaynağın
nedenini bilmez. Hisse geri alımı ve temettüyle özkaynağını bilerek eritmiş, borcunu rahatça
taşıyan bir şirket "yüksek kaldıraç" olarak cezalandırılabilir. Bu katman **skoru değiştirmez**.
Yalnızca bağlam göstergeleri verir ve bir bilgi uyarısı üretir.

## 1. Değişmeyenler

- Skor, bileşen ağırlıkları ve kaldıraç eşikleri (`COMPONENTS`: borç/özkaynak 3,0 / 0,5;
  yükümlülük/varlık 0,9 / 0,3) değişmez.
- Mevcut 10 kontrol değişmez. Yeni uyarı 11. kontrol olarak eklenir.
- Bağlam göstergelerinin skora girmesi bu çalışmanın kapsamı dışındadır (ayrı deney gerekir).

## 2. Yeni XBRL kalemleri (yalnızca okunur, ilk bulunan alınır, toplanmaz)

| Kalem | Okuma sırası |
| --- | --- |
| Hisse geri alımı | `PaymentsForRepurchaseOfCommonStock` → `PaymentsForRepurchaseOfEquity` |
| Temettü | `PaymentsOfDividendsCommonStock` → `PaymentsOfDividends` |
| Faiz gideri | `InterestExpenseNonoperating` → `InterestExpense` → `InterestExpenseDebt` |

Kaynak: SEC frames API ve XBRL US DQC_0181 (2024 taksonomisinde `InterestExpenseNonoperating`
eklendi; `InterestExpense` kaldırılmadı). Nakit ödenen faiz (`InterestPaidNet`) kullanılmaz.

Eksik veri sıfır değildir. Bir yılın geri alım veya temettü kalemi yoksa o yıl için değer
**bilinmiyor** sayılır, 0 sayılmaz. Göstergeler `None` + neden döner.

## 3. Bağlam göstergeleri (gösterim amaçlı)

| Anahtar | Tanım | Birim |
| --- | --- | --- |
| `interest_coverage` | faaliyet kârı / faiz gideri (aynı mali yıl) | kat |
| `shareholder_distributions_3y_to_equity` | son 3 mali yılın (geri alım + temettü) toplamı / son dönem sonu özkaynak | kat |
| `equity_to_assets` | özkaynak / toplam varlık (son dönem sonu) | oran |

- Faiz gideri ≤ 0 veya eksikse `interest_coverage` `None` ("faiz gideri yok veya raporlanmadı").
  "Sonsuz" yazılmaz.
- 3 yıllık toplamda herhangi bir yılın geri alım VE temettü kalemi birlikte eksikse `None`. Yalnızca
  biri eksikse eksik olan 0 değil, bilinmiyor sayılır ve gösterge `None` olur. İstisna: şirket o
  yıl kalemi hiç raporlamıyorsa (taksonomide hiç olgu yok) yine `None`.
- Dayanak: yıllık (10-K) değerler. TTM kullanılmaz (geri alım ve temettü yıllık karşılaştırma için).

## 4. Uyarı: `capital_return_low_equity` (şiddet: bilgi)

Dört koşulun **hepsi** sağlanırsa tetiklenir:

| # | Koşul | Eşik | Dayanak |
| --- | --- | --- | --- |
| K0 | Kapsam | SIC 6000–6999 değil (finansal sektör hariç) | Damodaran finansal kuruluşlar için ayrı tablo kullanır |
| K1 | Düşük özkaynak | 0 < `equity_to_assets` < **Q20** | Q20 = E2 evreni finansal olmayan firma-yıllarında özkaynak/varlık dağılımının 20. yüzdeliği (§5); Fama & French (1993) yüzdelik kesim pratiği. Özkaynak ≤ 0 mevcut `negative_equity_profitable` kontrolündedir |
| K2 | Sermaye dağıtımı | `shareholder_distributions_3y_to_equity` > **1,0** ve 3 yıl kümülatif net kâr > 0 | Mekanik tanım: dağıtım, kalan özkaynaktan büyük (dağıtılmasaydı oluşacak özkaynağın yarısından fazlası dağıtılmış). Literatürde eşik yok; açıkça yargıdır |
| K3 | Yüksek faiz karşılama | `interest_coverage` ≥ **8,5** | Damodaran (Ocak 2026), büyük finansal olmayan şirketler sentetik derece tablosu, AAA alt sınırı |

Girdilerden biri `None` ise kontrol `not_evaluated` (neden ile) olur, `clear` olmaz.

Mesaj (TR): "Düşük özkaynak, hisse geri alımı ve temettü dağıtımından kaynaklanıyor olabilir.
Faiz karşılama yüksek olduğundan kaldıraç göstergeleri bu durumda borç ödeme güçlüğü anlamına
gelmeyebilir." Kanıt değerleri: üç gösterge, eşikler, kaynak başvurular.

Literatür (künyeler araştırmacı tarafından Crossref / RePEc üzerinden doğrulandı, 7 Aralık 2026):
- Luo, H., Liu, I., & Tripathy, N. (2021). A study on firms with negative book value of equity.
  *International Review of Finance, 21*(1), 145–182. https://doi.org/10.1111/irfi.12260
- Jan, C.-L., & Ou, J. A. (2012). Negative-book-value firms and their valuation. *Accounting
  Horizons, 26*(1), 91–110. https://doi.org/10.2308/acch-50094
- Damodaran, A. (2026). *Ratings, interest coverage ratios and default spread* [Veri seti, Ocak
  2026]. NYU Stern School of Business. Erişim tarihi 7 Aralık 2026,
  https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/ratings.html
- Damodaran, A. (2017). *Ratings, interest coverage ratios and default spread: Smaller
  non-financial service companies* [Veri seti, Ocak 2017]. NYU Stern School of Business. Erişim
  tarihi 7 Aralık 2026, https://pages.stern.nyu.edu/~adamodar/New_Home_Page/datafile/smallrating.htm
  (§6 duyarlılık eşiği 12,5)
- Fama, E. F., & French, K. R. (1993). Common risk factors in the returns on stocks and bonds.
  *Journal of Financial Economics, 33*(1), 3–56. https://doi.org/10.1016/0304-405X(93)90023-5

Bu kaynaklar "düşük/negatif özkaynak tek başına sıkıntı göstergesi değildir" iddiasını destekler.
Luo vd. (2021) ve Jan ve Ou (2012) negatif özkaynağı inceler; K1'in baktığı düşük pozitif özkaynak
için destekleri dolaylıdır. Fama ve French (1993) yüzdelik kesimleri portföy oluşturmak için
kullanır; Q20 seçimine yalnızca genel yöntem düzeyinde dayanak olur, doğrudan dayanak değildir.
"Nedeni geri alımdır" için doğrulanmış hakemli alıntı yoktur; mesajdaki "olabilir" dili bu yüzden
bilinçlidir.

## 5. Q20'nin hesaplanması (uygulamadan ÖNCE)

- Evren: E2 ana örneği (`docs/olcumler/dogrulama-kayitlar.json`, `main`) firma-yılları; SIC
  6000–6999 hariç. Değerler kaydın `period_end` dönemine ait, kaydın `t_fy` tarihine kadar
  verilmiş 10-K'lardan (PIT) okunur. Özkaynak ve varlık yalnızca ikisi de varsa ve özkaynak > 0
  ise sayılır (K1'in alt sınırıyla tutarlı).
- İstatistik: 20. yüzdelik (doğrusal enterpolasyon), virgülden sonra 3 basamağa yuvarlanır.
  Duyarlılık için 10. yüzdelik de kaydedilir.
- Çıktı: `docs/olcumler/baglam-esik.json` (evren büyüklüğü, dışlananlar ve nedenleri, Q10, Q20,
  hesap tarihi, kod sürümü). Bu dosya, uyarı kodu yazılmadan **ayrı bir commit** olarak kaydedilir.
- Hesap sırasında hiçbir şirketin uyarı sonucu üretilmez veya yazdırılmaz.

## 6. Doğrulama

- Birim testleri: her koşulun sınır değerleri, `None` girdiler, finansal sektör, özkaynak ≤ 0.
- Uygulamadan sonra veritabanındaki şirketlerde hangi şirketlerin tetiklendiği raporlanır. Sonuç
  ne olursa olsun eşikler değişmez. Değişirse §7'ye sapma yazılır ve iki bağımsız inceleme yapılır.
- Duyarlılık (yalnızca raporlanır, uygulamayı değiştirmez): Q10 ve faiz karşılama ≥ 12,5
  (Damodaran 2017 küçük şirket tablosu AAA sınırı) ile tetiklenen şirketler.

## 7. Sapmalar ve uygulama notları

- **7 Aralık 2026, Q20 hesabı (uygulama notu, eşik etkisi yok):**
  - "10-K'lardan" ifadesi üretim ve E2 kuralıyla aynı biçimde uygulandı: `xbrl.ANNUAL_FORMS`
    (10-K ve 10-K/A), yalnızca `t_fy` tarihine kadar verilmiş olanlar.
  - Projedeki `scoring.FINANCIAL_SIC_RANGE` 6000–6799'dur. Bu çalışma ön kayıttaki 6000–6999'u
    ayrı bir sabitle (`CONTEXT_FINANCIAL_SIC_RANGE`) uygular. E2 evreninde 6800–6999 aralığında
    şirket olmadığı için Q20 sonucu etkilenmez. K0 uygulanırken de 6000–6999 kullanılır.
  - SIC, EDGAR'ın güncel değeridir (geçmiş SIC tutulmaz; E2'den gelen bilinen sınırlılık).
- **7 Aralık 2026, uygulamadan sonra (§3 tanım düzeltmesi; sonuçlar GÖRÜLDÜKTEN sonra):**
  - Sorun: §3'teki "İstisna … yine `None`" cümlesi, XBRL geçmişinde temettü (veya geri alım)
    kalemini **hiç** raporlamamış şirketleri de "bilinmiyor" sayıyordu. §6 raporunda 12 şirketin
    9'u `not_evaluated` çıktı; AMD, NFLX, PLTR ve COHR temettü ödemediği için hiç
    değerlendirilemiyordu. Bu, "eksik veri sıfır değildir" kuralının yanlış uygulanmasıdır: kalemi
    hiçbir dönemde raporlamamak, ödeme yapılmadığını gösterir (nakit akış tablosu kalemleri
    raporlandığında etiketlenir).
  - Düzeltme: Şirketin companyfacts geçmişinde kalemin **hiçbir** olgusu yoksa o kalem pencere
    boyunca 0 sayılır ve `inputs`'ta açıkça "raporlanmamış (0 sayıldı)" diye işaretlenir. Kalem
    bazı yıllarda varsa ama pencerenin bir yılında yoksa yine `None` (bilinmiyor).
  - Eşikler (Q20 = 0,276; 1,0; 8,5) ve K0–K3 **değişmedi**. Değişiklik yalnızca `None` olan
    göstergelerin bir kısmını hesaplanabilir yapar.
  - Sonuç üzerindeki etkisi önceden yazılır: düzeltmeden etkilenen AMD, NFLX ve PLTR'nin
    özkaynak/varlık oranı (0,48–0,83) Q20'nin çok üstündedir; K1 yanlış olduğundan tetiklenmezler.
    Düzeltmenin sonucu yine raporlanır (`baglam-sonuc.json`), yorumlanmadan.
  - "Girdilerden biri `None` ise `not_evaluated`" kuralı (§4) aynen korunur. K1 kesin yanlış olsa
    da girdi eksikse sonuç `not_evaluated` olur (örneğin AAPL: e/a 0,2771 > Q20, faiz gideri son
    yılda raporlanmamış). Bu kural, sonuç görüldükten sonra gevşetilmez.
- **7 Aralık 2026, inceleme turu 1 (uygulama düzeltmesi; sonuçlar GÖRÜLDÜKTEN sonra bulundu):**
  - Ön kayda uymayan iki uygulama hatası düzeltildi; düzeltmeler ön kayda **uyum** yönündedir:
    1. Faiz gideri de mutlak değere çevriliyordu; §3'teki "faiz gideri ≤ 0 → `None`" kuralı
       negatif değerde çalışmıyordu. Mutlak değer artık yalnızca geri alım ve temettüde alınır.
    2. Bağlam kalemleri skor kalemlerinin "birincil etiket" kuralıyla (en son dönemi olan etiket
       önce) okunuyordu; §2 "okuma sırasında ilk bulunan" der. Artık her dönemde §2 sırasıyla
       ilk bulunan etiket alınır. Skor kalemlerinin kuralı değişmedi.
  - Eşikler (Q20 = 0,276; 1,0; 8,5), K0–K3 ve §4 "`None` → `not_evaluated`" kuralı değişmedi.
  - Sınırlılık: "hiç raporlanmamış → 0" kuralı yalnızca §2'deki dört dağıtım etiketine bakar
    (`PaymentsForRepurchaseOfCommonStock`, `PaymentsForRepurchaseOfEquity`,
    `PaymentsOfDividendsCommonStock`, `PaymentsOfDividends`). Dağıtımı başka bir etiket veya
    şirkete özel uzantıyla raporlayan şirkette dağıtım olduğundan düşük hesaplanabilir. Etkisi
    tek yönlüdür: yanlış tetiklenme üretmez, ancak kontrol `clear`'a kayabilir.
- **7 Aralık 2026, inceleme turu 2 (sınırlılık notu; eşik veya kural değişikliği DEĞİL):**
  - Ödemeyi durduran ve kalemi etiketlemeyi bırakan şirket (ör. INTC: geri alım kalemi geçmişte
    var, 2024–25'te olgu yok) §7 kuralı gereği "bilinmiyor" sayılır ve kontrol `not_evaluated`
    kalır. Bu durumu 0 saymak ayrı bir sapma kaydı gerektirir; bu çalışmada yapılmadı.
  - Güvenilirlik açıklamasındaki "veri yetersizliğinden değerlendirilemedi" sayısına "faiz gideri
    yok veya raporlanmadı" ve "sektör kodu (SIC) yok" durumları da girer. Borçsuz bir şirkette
    bu, veri hatası değil, faiz giderinin bulunmadığı (veya raporlanmadığı) anlamına gelir.
- **Sonuç:** Q20 = 0,276, Q10 = 0,200 (694 firma-yılı, 130 firma;
  `docs/olcumler/baglam-esik.json`). Uyarı kodu bu değerle yazılır.
