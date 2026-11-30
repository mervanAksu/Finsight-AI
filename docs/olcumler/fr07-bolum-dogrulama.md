# FR-07 bölüm ayıklama doğrulaması (10 şirket)

Tarih: 30 Kasım 2026 · dal `feat/fr07-ayiklama` · fonksiyon `finsight.text_extract.extract_sections`.

Kabul ölçütü (FR-07): 10 şirketin en az 8'inde Item 1A / Item 7 bölüm sınırları elle kontrolde
doğru çıkar. **Sonuç: değişiklikten önce 8/10, sonra 10/10 şirkette doğru.**

## Yöntem

- 9 şirketin belgeleri `backend/finsight.db` → `filing_document.local_path` kayıtlarından alındı
  (her şirkette 2 × 10-K + 10-Q). Veritabanı salt okunur URI ile açıldı (`mode=ro`).
- 10. şirket JPMorgan (JPM): 10-K 0001628280-26-008131 (`jpm-20251231.htm`) `SecClient` ile
  önbelleksiz indirildi (2 istek). Ham HTML depoya eklenmedi.
- Her bölüm için kelime sayısı ile ilk ve son 15 kelime kaydedildi. Ayrıca başlangıçtan önceki ve
  bitişten sonraki 2 satır yazdırılıp elle kontrol edildi.
- Önceki sürüm `git show HEAD:backend/finsight/text_extract.py` ile ayrı modül olarak yüklenip
  aynı belgelerde çalıştırıldı.
- Yeniden üretmek için: `extract_sections(html_to_text(open(yol, "rb").read()), "10-K")`.

## Şirket sonuçları (10-K, Item 1A / Item 7)

Sınır gösterimi: bölümün başladığı başlık → bölümden sonra gelen başlık.

| Şirket | Önce | Sonra | Elle kontrol notu |
| --- | --- | --- | --- |
| MSFT | doğru (sonda "PART I Item 1B, 1C" artığı) | doğru | 1A → Item 1B, 1C; 7 → ITEM 7A |
| AAPL | doğru (sonda sayfa altlığı) | doğru | 1A → Item 1B; 7 → Item 7A |
| NFLX | doğru | doğru (değişmedi) | "Item 1A.Risk Factors" (boşluksuz) → Item 1B.; 7 → Item 7A. |
| COHR | doğru | doğru (değişmedi) | Büyük harfli başlıklar; → Item 1B / Item 7A |
| NVDA | doğru | doğru (değişmedi) | → Item 1B / Item 7A |
| WVE | doğru | doğru (değişmedi) | Item 7 başlığı iki satır; → Item 7A |
| AMD | doğru | doğru (değişmedi) | → ITEM 1B / ITEM 7A |
| PLTR | doğru | doğru (değişmedi) | → ITEM 1B / ITEM 7A |
| **INTC** | **yanlış**: Item 7 = 17–18 kelimelik çapraz referans satırı, 1A yok | **doğru** | 7: "Management's Discussion and Analysis" → "Risk Factors (and Other Key Information)". 1A: "Risk Factors" → 2025'te "Other Key Information", 2024'te "Sales and Marketing" (bitiş belgenin içindekiler tablosundan çıkarıldı) |
| **JPM** | **yanlış**: Item 7 = 40 kelimelik sayfa atfı ("appears on pages 46–160") | **doğru** | 1A: "Item 1A. Risk Factors." → Item 1B. 7: yıllık rapor bölümündeki "Management's discussion and analysis" → "Management's report on internal control over financial reporting" |

10-Q (Part I Item 2 / Part II Item 1A): 9 şirketin 10-Q'sunda iki bölüm de doğru.

- Kısa risk bölümleri gerçek "önemli değişiklik yok" atıflarıdır ve korundu: NFLX 32, WVE 40,
  COHR 110 kelime.
- AMD (21 987) ve PLTR (45 933) risk faktörlerinin tamamını tekrarlar.
- INTC 10-Q'da önce iki bölüm de yoktu. Şimdi Item 2 = 8 451 kelime, Item 1A = 136 kelime.

## Kelime sayıları (önce → sonra)

| Belge | Item 1A (10-Q'da Part II 1A) | Item 7 (10-Q'da Part I 2) |
| --- | --- | --- |
| MSFT 10-K 2025 | 10 096 → 10 091 | 7 209 → 7 207 |
| MSFT 10-K 2026 | 11 735 → 11 730 | 7 663 → 7 661 |
| MSFT 10-Q | 11 786 → 11 784 | 7 015 → 7 010 |
| AAPL 10-K 2025 | 9 778 (aynı) | 2 777 (aynı) |
| AAPL 10-K 2026 | 12 328 → 12 320 | 2 699 → 2 691 |
| AAPL 10-Q | 2 788 → 2 779 | 3 350 (aynı) |
| NFLX 10-K'lar / 10-Q | 10 444 / 11 192 / 32 (aynı) | 5 183 / 5 690 / 5 734 (aynı) |
| COHR 10-K'lar / 10-Q | 13 386 / 13 770 / 110 (aynı) | 7 844 / 7 773 / 5 223 (aynı) |
| NVDA 10-K'lar / 10-Q | 16 490 / 17 043 / 5 266 (aynı) | 5 809 / 5 204 / 5 873 (aynı) |
| WVE 10-K'lar / 10-Q | 32 736 / 32 336 / 40 (aynı) | 8 221 / 7 241 / 7 358 (aynı) |
| AMD 10-K'lar / 10-Q | 18 925 / 19 749 / 21 987 (aynı) | 5 041 / 5 710 / 5 456 (aynı) |
| PLTR 10-K'lar / 10-Q | 44 693 / 45 011 / 45 933 (aynı) | 7 956 / 7 668 / 7 167 (aynı) |
| INTC 10-K 2024 | yok → 15 065 | 18 → 10 706 |
| INTC 10-K 2025 | yok → 14 276 | 17 → 12 125 |
| INTC 10-Q | yok → 136 | yok → 8 451 |
| JPM 10-K 2025 | 15 489 → 15 485 | 40 → 58 539 |

Küçük azalmalar (2–9 kelime), bölüm sonundaki sayfa üst/alt bilgisi satırlarının artık
kırpılmasından kaynaklanır; bölüm sınırları değişmedi.

## Yapılan değişiklik

1. **Dizin/içindekiler gövdesi elenir.** Adayın kelimelerinin en az %50'si dizin satırındaysa
   (sayfa numarası, "Pages 18-29", "None", "Not applicable" ile biten; `$`/`%` içermeyen satır)
   aday bölüm sayılmaz. Oran kelime ağırlıklıdır; satır ağırlıklı oran tablolu MD&A'yı dizin
   sanıyordu.
2. **Kısa aday zayıftır** (`STRONG_SECTION_WORDS = 200`). 200 kelime ve üzerindeki ilk başlık
   adayı seçilir; yoksa en az 15 kelimelik en uzun düzyazı aday alınır (10-Q'lardaki kısa
   "değişiklik yok" bölümleri korunur). Sayfa aralığı atfı bölüm sayılmaz. Uygun aday yoksa
   bölüm döndürülmez: eksik veri sıfır değildir, sahte kısa bölüm üretilmez.
3. **Çıplak başlık yedeği.** "Item" başlığı bulunamazsa satırın tamamı "Risk Factors" veya
   "Management's Discussion and Analysis" olan başlıklar aranır. Bitiş, sabit başlık listesinden
   veya belgenin kendi içindekiler tablosundan çıkarılır; bitişi bulunamayan aday reddedilir.
4. **Sondaki sayfa bilgisi kırpılır** ("PART II", "Apple Inc. | 2026 Form 10-K | 19" vb.).

Eşikler: gerçek bölümler 2 600–58 000 kelime, 10-Q atıfları 32–136 kelime, dizin artıkları
17–40 kelime; 200 kelime bu grupları ayırır.

## Sınırlılıklar

- Çıplak başlık yedeği yalnızca standart İngilizce başlıkları tanır; başka başlık kullanan rapor
  bölümsüz kalır (hata vermez, neden yanıtta belirtilir).
- Intel MD&A'sı Properties ve piyasa riski (QQDMR) alt başlıklarını içerir; Intel bunları MD&A
  grubunda yayımlar.
- Bölüm ortasındaki sayfa üst bilgileri ("Risk Factors 37") metinde kalır; `content_sentences`
  bunları başlık sayıp duygu analizinden eler.
- JPM MD&A'sı 58,5 bin kelimedir; FinBERT süresi MSFT'nin yaklaşık 8 katı olur (ölçülmedi).
  Başka bankalar ve JPM 10-Q'su denenmedi.

## İnceleme turları

Değişiklik iki bağımsız kod incelemesinden geçti (CLAUDE.md: yüksek riskli değişiklik).
Düzeltilenler: 10-Q'da çıplak başlık yedeğinin Part II dışına çıkması ve boş madde ("None",
"Not applicable", "N/A", "(a)"; noktalı/noktasız, paragraf/tablo) varken yedeğe düşülmesi;
dizin satırı deseninde ReDoS (CWE-1333) ve `_find_end` / içindekiler taramasındaki karesel
geçişler (8000 adaylı 10-Q: 36,8 sn → 0,23 sn); tek sayılı tablo satırlarının dizin sayılması;
bitiş başlığının alt başlıkla çakışması; sondaki gürültü kırpmasının gerçek son satırı silmesi.
Her biri için regresyon testi ve `tests/security/test_attack_parsing.py` içinde zaman sınırlı
saldırı testleri var. Düzeltmelerden sonra 10 şirketteki 56 bölümün sınırları değişmedi.
