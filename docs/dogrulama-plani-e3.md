# E3 — TTM dayanaklı skorun doğrulanması (ön kayıt)

Durum: **ön kayıt; deney çalıştırılmadı.** Yazım tarihi 4 Aralık 2026. Bu dosya sonuçlar
görülmeden yazıldı. Örneklem, sonuçlar, metrikler ve karar kuralları sonuçlar görüldükten sonra
değiştirilmez; değişiklik gerekirse "Sapmalar" bölümüne tarih ve gerekçesiyle yazılır.
Biçim `docs/dogrulama-plani.md` ile aynıdır.

## Neden

- Tarihsel test (`docs/olcumler/README.md` §8) skoru **yıllık** 10-K verisiyle ölçtü.
- Uygulama ise 10-K'dan sonra 10-Q varsa skoru **TTM** (son on iki ay) verisiyle hesaplıyor
  (`xbrl.build_dynamic`, yöntem v2.2 kuralları; sözleşme v1.4 / v1.10).
- Model C (sözleşme v1.12) ekrandaki skorun test edilen skorla aynı tanımda olduğunu söylüyor.
  TTM yolu test edilmeden bu iddia yalnızca yıllık dayanak için doğrudur. API'deki
  `validation.basis_tested` ve `basis_note` alanları bu deneyin sonucuna göre güncellenir.

**Değişmez kural:** sonuçlara bakılarak skorun ağırlıkları, eşikleri veya TTM kuralları
değiştirilmez. Bu deney yalnızca ölçer.

## 1. Örneklem ve gözlem noktaları

- **Evren:** §8'deki ana evren, değiştirilmeden: `docs/olcumler/dogrulama-evren.json`,
  150 şirket. Evren girişinin PIT olmaması bilinen sınırlılıktır ve aynen devralınır.
- **Gözlem noktası (firma-çeyrek):** FY2016–FY2023 mali yılları içinde, bir 10-K'dan sonra
  verilen her 10-Q'nun başvuru tarihi `t_Q`. Bunlar mali yılın 1., 2. ve 3. çeyrek 10-Q'larıdır.
  - 10-Q/A'lar yeni gözlem noktası yaratmaz.
  - Tarih, temel kalemlerin `filed` alanından alınır (`pit` kuralı).
- **PIT görünüm:** `pit.filter_companyfacts(cf, t_Q)`. Yalnızca `filed ≤ t_Q` kayıtlar kullanılır.
- **Veri tarihi sabit:** `--data-date 2026-12-02`. companyfacts §8'in disk önbelleğinden okunur.
  Önbellekte olmayan şirket `SecClient` ile alınır (User-Agent zorunlu, ≤ 8 istek/sn) ve
  sayısı raporlanır.

## 2. Karşılaştırılan ölçütler (aynı gözlem noktası, aynı PIT görünüm)

| Kod | Tanım |
| --- | --- |
| S_ttm | Üretimdeki skor yolu: `build_dynamic` + `compute_ratios(dynamic=…)` + `compute_score(dynamic=…)`, metin sinyalleri yok. `basis == "ttm"` olmayan noktalar ayrı sayılır (aşağıda) |
| S_ann | Aynı `t_Q` görünümünde yalnızca son 10-K'ya dayanan yıllık skor (§8'deki hesap; TTM yokmuş gibi) |
| ROA_ttm | S_ttm ile aynı dinamik serideki ROA |

- Yöntem sürümü `v3-2026-12-ttm`. Finansal bileşenler, v2.2 TTM kuralları.
- S_ttm hesaplanırken `basis` "annual"a düşen gözlem noktaları (TTM kurulamadı) birincil
  analizden çıkarılır. Sayıları ve nedenleri (`basis_notes`) raporlanır; bu, kapsam ölçüsüdür.

## 3. Sonuç değişkenleri

Gözlem noktası `t_Q` için, yalnızca sonradan yapılan başvurulardan:

| Kod | Sonuç | Tanım |
| --- | --- | --- |
| Q1 | Dört çeyrek sonra TTM zarar | `t_Q`'dan sonraki aynı çeyrek (bir yıl sonraki 10-Q) PIT görünümünde TTM net kâr < 0. O görünüm ilk raporlanan değeri verir |
| Q1b | Kârdan zarara geçiş | Q1, yalnızca `t_Q`'daki TTM net kârı > 0 olan noktalarda |
| Q3 | 24 ay içinde iflas | (t_Q, t_Q + 24 ay] içinde 8-K Item 1.03 (§8 O3 kuralları ve sansürü aynen) |

- Bir yıl sonraki 10-Q yoksa (raporlama bıraktı) Q1 sansürlü sayılır ve sansür oranı raporlanır.
- İflastan sonraki gözlem noktaları kullanılmaz.

## 4. Metrikler ve karar kuralları

- **M1 — Uyum (betimsel):**
  - S_ttm ile S_ann arasında Spearman ρ.
  - Bant uyum oranı.
  - Mutlak fark medyanı ve 90. yüzdeliği.
- **M2 — Ayırt edicilik:** Q1, Q1b ve Q3 için S_ttm, S_ann ve ROA_ttm AUC'ları.
  - Şirket kümesi bootstrap, 1000 tekrar, tohum 20261204.
  - Yön düzeltmesi §8 ile aynı.
  - Q3 yalnızca olaylı şirket sayısı ≥ 10 ise yorumlanır.
- **M3 — Fark:** ΔAUC(S_ttm − S_ann) ve ΔAUC(S_ttm − ROA_ttm), ortak örneklemde eşleşmiş bootstrap.
- **M4 — Kapsam:** TTM kurulabilen gözlem noktası oranı ve kurulamama nedenlerinin dağılımı.

**Birincil karar (tek, ön kayıtlı):** Q1 için **AUC(S_ttm)'nin %95 aralığının alt sınırı > 0,5**
**ve** **ΔAUC(S_ttm − S_ann) aralığının alt sınırı > −0,05** ise TTM yolu doğrulanmış sayılır.
O zaman `validation.basis_tested = "annual+ttm"` olur ve `basis_note` kalkar. −0,05, "yıllık
skordan pratikte kötü değil" toleransıdır; sonuçlar görülmeden seçildi.

Diğer durumlarda:
- `basis_tested = "annual"` kalır.
- `basis_note` açık sonuçla güncellenir: "TTM dayanaklı skor yıllık skora göre zayıf ayırt etti
  (ΔAUC …)" veya "kanıt yetersiz".

Q1b, Q3 ve ROA karşılaştırmaları keşifseldir. Çoklu karşılaştırma düzeltmesi yapılmaz; güven
aralığı verilir, p değeri verilmez.

## 5. Tekrarlanabilirlik

- Komut (uygulanacak): `python -m finsight.backtest_ttm --data-date 2026-12-02
  --universe-in ../docs/olcumler/dogrulama-evren.json --json ../docs/olcumler/dogrulama-e3.json
  --records-out ../docs/olcumler/dogrulama-e3-kayitlar.json`.
- §8'in dosyaları değiştirilmez. Sonuç `docs/olcumler/README.md`'ye yeni bölüm olarak eklenir.
- Testler sentetik companyfacts ile ağa çıkmadan çalışır. En az şu testler bulunur:
  - TTM gözlem noktası seçimi
  - Q1 sansürü
  - PIT süzgecinin bir yıl sonraki değeri sızdırmadığı
- Kod çalıştırılmadan önce bağımsız incelemeden geçer (`code-reviewer`). Deneme çalıştırması
  yapılırsa sonuçları açılmaz; yalnızca hata olup olmadığına bakılır.

## 6. Bilinen sınırlılıklar (önceden)

- Evren PIT değil ve mikro ölçekli şirket ağırlıklı (§8'den devralınır).
- Firma-çeyrekler aynı şirket içinde güçlü biçimde bağımlıdır. Bu yüzden bootstrap şirket
  kümesi düzeyindedir; etkin örneklem firma-çeyrek sayısından çok küçüktür.
- Q1 ile `t_Q`'daki TTM aynı yılın çeyreklerini kısmen paylaşır (zarar sürekliliği). Bu, S_ttm'i
  S_ann'e göre mekanik olarak avantajlı kılabilir. Q1b bu etkiye karşı daha temiz bir ölçüttür.

## Sapmalar

(Henüz yok.)
