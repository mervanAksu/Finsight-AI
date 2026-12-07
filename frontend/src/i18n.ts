// Arayüz metinleri (NFR-11): Türkçe varsayılan, İngilizce karşılıklar.
// Sunucudan gelen içerik (oran adları, açıklamalar) Türkçe kalır; bilinen anahtarlar
// için İngilizce etiketler aşağıdaki eşlemelerden okunur.
import { createContext, useContext } from "react";
import { fmtNumber, fmtPercent, fmtSignedPercent } from "./format";
import { countNotEvaluated } from "./lib/capitalContext";

export type Lang = "tr" | "en";

const tr = {
  "app.name": "FinSight AI",
  "nav.home": "Ana sayfa",
  "nav.compare": "Karşılaştır",
  "nav.skip": "İçeriğe atla",
  "nav.main": "Ana gezinme",
  "header.searchPlaceholder": "Şirket ara: ticker, ad veya CIK",
  "header.themeToLight": "Açık temaya geç",
  "header.themeToDark": "Koyu temaya geç",
  "header.language": "Arayüz dili",

  "disclaimer.short": "Yatırım tavsiyesi değildir.",
  "disclaimer.full":
    "FinSight AI bir karar destek ve eğitim aracıdır. Veriler SEC EDGAR başvurularından otomatik çıkarılır ve hata içerebilir.",
  "footer.models": "Kullanılan modeller",
  "footer.sentiment": "Duygu",
  "footer.embedding": "Gömme",
  "footer.llm": "LLM",
  "footer.llmOff": "yapılandırılmamış",
  "footer.source": "Veri kaynağı: SEC EDGAR",
  "footer.apiDown": "API'ye ulaşılamıyor",
  "footer.project": "Üniversite tasarım projesi",

  "home.title": "Şirket raporlarını, her sayının kaynağıyla okuyun",
  "home.searchLabel": "Şirket ara",
  "home.searchHint": "Ticker, şirket adı veya CIK yazın. İşlenmemiş bir şirketin analizi birkaç dakika sürebilir.",
  "home.scopeNote":
    "FinSight, SEC'e 10-K ve 10-Q veren şirketleri analiz eder. Yıllık raporunu 20-F veya 40-F ile veren yabancı şirketler (ör. TSMC, ASML, Toyota) şu an kapsam dışıdır.",
  "home.analyzed": "Analiz edilen şirketler",
  "home.analyzedCount": "{n} şirket",
  "home.textNotAnalyzed": "Metin analizi yok",
  "home.compareLink": "Şirketleri karşılaştır",
  "home.emptyTitle": "Henüz analiz edilmiş şirket yok",
  "home.emptyBody": "Yukarıdan bir şirket arayın ve Analiz et ile ilk analizi başlatın.",
  "home.startTitle": "İlk şirketinizi analiz edin",
  "home.startBody":
    "Bir ABD şirketinin ticker'ını, adını veya CIK numarasını arayın. FinSight AI raporlarını SEC EDGAR'dan çeker, finansal tablolarını ve metinlerini analiz eder; her sayıyı kaynağıyla gösterir.",
  "home.startCta": "Şirket aramaya başla",
  "home.howTitle": "Nasıl çalışır",
  "home.how1Title": "Şirketi bulun",
  "home.how1Text": "Ticker, şirket adı veya CIK ile SEC şirket listesinde arayın.",
  "home.how2Title": "Analizi başlatın",
  "home.how2Text": "10-K, 10-Q ve 8-K başvuruları ile XBRL verileri çekilir; oranlar, ton ve risk değişimleri hesaplanır.",
  "home.how3Title": "Sonuçları inceleyin",
  "home.how3Text": "Skoru, finansal tabloları ve risk değişimlerini kaynaklarıyla görün; raporlara soru sorun.",
  "home.stepsTitle": "Bir analiz nasıl ilerler",
  "home.step1": "SEC'ten başvurular ve XBRL verileri çekilir",
  "home.step2": "Oranlar ve yıllık değişimler hesaplanır",
  "home.step3": "Risk ve MD&A bölümlerinin tonu ölçülür",
  "home.step4": "Bileşenleri açık 100 puanlık skor üretilir",
  "home.lastFiling": "Son başvuru",
  "home.notAnalyzedSelected": "{name} henüz analiz edilmedi.",
  "home.openCompany": "{name} sayfasını aç",

  "search.noResults": "Eşleşen şirket yok",
  "search.analyzed": "Analiz edildi",
  "search.notAnalyzed": "Analiz edilmedi",
  "search.searching": "Aranıyor…",
  "search.error": "Arama yapılamadı",
  "search.clear": "Aramayı temizle",
  "search.results": "Arama sonuçları",
  "search.localOnly": "Yalnızca analiz edilmiş şirketler gösteriliyor.",
  "search.reasonUserAgent":
    "SEC şirket listesi alınamadı çünkü SEC_USER_AGENT tanımlı değil. Depo kökündeki .env.example dosyasını .env olarak kopyalayın, SEC_USER_AGENT satırını doldurun ve sunucuyu yeniden başlatın.",
  "search.reasonUnavailable": "SEC şirket listesine şu an ulaşılamıyor (internet bağlantısını kontrol edin); birkaç dakika sonra yeniden denenir.",

  "ingest.start": "Analiz et",
  "ingest.queued": "Sırada",
  "ingest.running": "Analiz sürüyor",
  "ingest.done": "Analiz tamamlandı",
  "ingest.failed": "Analiz tamamlanamadı",
  "ingest.retry": "Yeniden dene",
  "ingest.requests": "{n} SEC isteği",
  "ingest.explain":
    "Başvurular SEC EDGAR'dan çekilir, oranlar ve metin analizleri hesaplanır. SEC sınırına uymak için saniyede en fazla 8 istek yapılır.",
  "ingest.progressLabel": "Analiz ilerlemesi",
  "ingest.warnings": "Uyarılar",
  // v1.14: yabancı özel ihraççı (error_code = "foreign_filer"); metin error_info'dan kurulur.
  "ingest.foreign.title": "Bu şirket FinSight'ın kapsamı dışında",
  "ingest.foreign.formsAnnualInterim":
    "{name}, SEC'e yabancı şirket (yabancı özel ihraççı) olarak rapor veriyor. Yıllık raporunu 10-K yerine {annual}, ara dönem ve önemli olay bildirimlerini 6-K olarak yayımlıyor.",
  "ingest.foreign.formsAnnualOnly":
    "{name}, SEC'e yabancı şirket (yabancı özel ihraççı) olarak rapor veriyor. Yıllık raporunu 10-K yerine {annual} olarak yayımlıyor.",
  "ingest.foreign.formsInterimOnly":
    "{name}, SEC'e yabancı şirket (yabancı özel ihraççı) olarak rapor veriyor. Ara dönem ve önemli olay bildirimlerini 6-K olarak yayımlıyor.",
  "ingest.foreign.scope":
    "FinSight şu an yalnızca ABD şirketlerinin kullandığı 10-K, 10-Q ve 8-K raporlarını ve ABD muhasebe standartlarıyla (US GAAP) verilen finansal verileri okuyabiliyor.",
  "ingest.foreign.notAnError":
    "Yani şirketin raporları yayımlanıyor; analiz edilememesinin nedeni veride bir hata değil, FinSight'ın kapsamı.",
  "ingest.foreign.edgarLink": "Şirketin SEC başvurularını EDGAR'da görüntüle",
  "ingest.foreign.newTab": "(yeni sekmede açılır)",
  "ingest.foreign.thisCompany": "Bu şirket",
  "ingest.foreign.keptData": "Daha önce kaydedilmiş veriler sayfada gösterilmeye devam ediyor.",

  "state.loading": "Yükleniyor",
  "state.errorTitle": "Veri alınamadı",
  "state.errorNetwork": "Sunucuya bağlanılamadı. API'nin çalıştığını ve adresin doğru olduğunu kontrol edin.",
  "state.errorStatus": "Sunucu {status} durum koduyla yanıt verdi.",
  "state.retry": "Yeniden dene",
  "state.notAnalyzedTitle": "{ticker} için henüz analiz yok",
  "state.notAnalyzedBody": "Raporları SEC'ten çekip analiz etmek için Analiz et düğmesini kullanın.",
  "state.notFoundTitle": "Sayfa bulunamadı",
  "state.notFoundBody": "Bu adreste bir sayfa yok. Ana sayfadan bir şirket arayabilirsiniz.",
  "state.backHome": "Ana sayfaya dön",
  "state.companyNotFound": "Şirket bulunamadı",

  "company.cik": "CIK",
  "company.sector": "Sektör",
  "company.fiscalYearEnd": "Mali yıl sonu",
  "company.exchange": "Borsa",
  "company.score": "Skor",
  "company.downloadCsv": "CSV indir",
  "company.downloadCsvLabel": "{ticker} verilerini CSV olarak indir",
  "company.reanalyze": "Yeniden analiz et",
  "company.reanalyzeHint": "Son iki 10-K ve son 10-Q, daha önce analiz edilmiş olsalar bile baştan analiz edilir",
  "company.reanalyzeHeading": "Yeniden analiz",
  "company.reanalyzeConfirm": "Son iki 10-K ve son 10-Q baştan analiz edilir; birkaç dakika sürebilir.",
  "company.reanalyzeStart": "Yeniden analizi başlat",
  "company.savePdf": "PDF olarak kaydet",
  "company.savePdfLabel": "{ticker} analizini yazdır veya PDF olarak kaydet",
  "company.preparingPdf": "Hazırlanıyor…",
  "print.title": "Şirket analizi",
  "print.printedAt": "Yazdırma tarihi: {date}",
  "print.scope": "Özet, finansallar, oranlar, metin tonu, risk değişimi ve başvurular. Soru-cevap dahil değildir.",
  "print.sources": "Kaynak başvurular",
  "print.sourcesNote": "Skor ve son dönem değerleri aşağıdaki son SEC başvurularına dayanır. Önceki yılların değerleri ilgili yılın başvurusundan gelir; her değerin kaynağı (accession no, XBRL etiketi) uygulamada değerin üzerine gelince görünür.",
  "print.runningFoot": "{ticker} · FinSight AI · Yatırım tavsiyesi değildir.",
  "company.updated": "Analiz tarihi {date}",
  "company.tabsLabel": "Şirket bölümleri",
  "company.invalidTicker": "\"{ticker}\" geçerli bir ticker değil. Ticker yalnızca harf, rakam, nokta ve tire içerebilir (en fazla 10 karakter).",
  "company.notIngestedTitle": "Bu şirket henüz işlenmedi",
  "company.outOfScopeTitle": "Bu şirket analiz edilemiyor",
  "company.notIngestedBody":
    "{ticker} için FinSight AI veritabanında henüz veri yok. Başvurular ve XBRL finansal verileri SEC EDGAR'dan çekilip analiz edilebilir; işlem birkaç dakika sürebilir.",
  "company.fetchAndAnalyze": "SEC'ten verileri çek ve analiz et",
  "company.runText": "Metin analizini çalıştır",
  "company.runTextHint": "Risk ve MD&A bölümlerinin ton analizi, risk karşılaştırması ve soru-cevap için rapor metinlerini işler",
  "company.textRunHeading": "Metin analizi: risk ve MD&A bölümleri, ton ölçümü, soru-cevap dizini",
  "tab.overview": "Özet",
  "tab.financials": "Finansallar",
  "tab.risk": "Risk değişimi",
  "tab.ask": "Soru-Cevap",
  "tab.filings": "Başvurular",

  "overview.scoreTitle": "Finansal sağlık skoru",
  "overview.scoreNote": "Skor bir özet göstergedir; derecelendirme veya alım-satım önerisi değildir.",
  "overview.asOf": "Dönem {date}",
  "overview.weights": "Ağırlık sürümü {v}",
  "overview.components": "Skor bileşenleri",
  "overview.componentsLead": "Her bileşen 0–100 arası puanlanır; toplam, ağırlıklı ortalamadır.",
  "overview.weight": "%{w}",
  "overview.notComputed": "Hesaplanamadı",
  "overview.missingComponents": "Hesaplanamayan bileşenlerin ağırlığı diğerlerine dağıtıldı: {list}.",
  "score.coverage": "Kapsam {pct}",
  "score.coverageFoot": "Kullanılan ağırlık {used}/{total} (kapsam {pct}). Kapsamı farklı iki skor doğrudan kıyaslanamaz.",
  "score.limitedShort": "Finans sektörü: yöntem sınırlı",
  "score.limitedTitle": "Yöntem bu şirket için sınırlı",
  "rel.title": "Skorun yöntem seçimine duyarlılığı",
  "rel.lead": "Ağırlıklar ve eşikler farklı seçilseydi skor ne kadar değişirdi? Skorun doğru olma olasılığını göstermez.",
  "rel.level": "Kararlılık ve kapsam",
  "rel.level.high": "Yüksek",
  "rel.level.medium": "Orta",
  "rel.level.low": "Düşük",
  "rel.interval": "Duyarlılık aralığı",
  "rel.intervalNote": "{n} alternatif ağırlık / eşik seçiminin %{pct}'ı bu aralıkta; güven aralığı değildir",
  "rel.stability": "Bant kararlılığı",
  "rel.stabilityNote": "alternatif seçimlerde bant '{band}' olarak kaldı",
  "rel.edge": "En yakın bant sınırı",
  "rel.edgeNote": "{d} puan uzakta ({lower} / {upper})",
  "rel.distribution": "Örneklerin bantlara dağılımı",
  "rel.distributionLabel": "Bant dağılımı: {list}",
  "rel.caveats": "Tanımlı uyarı kontrolleri",
  "rel.noCaveats": "Tanımlı {n} kontrolün hiçbiri tetiklenmedi ({detail}). Bu, skorun yanıltıcı olamayacağı anlamına gelmez: sektör, değerleme ve iş modeli farkları kontrol edilmez.",
  "rel.noCaveatsLegacy": "Yanıltıcı olabilecek koşul saptanmadı.",
  "rel.noCaveatsSkipped": "{m} kontrol veri yetersizliğinden değerlendirilemedi",
  "rel.noCaveatsScope": "{o} kontrol kapsam dışı olduğu için uygulanmadı: finansal sektör veya sıfır / negatif özkaynak",
  "rel.infoNote": "Bilgi uyarısıdır; kararlılık ve kapsam seviyesini etkilemez.",
  "rel.checks": "Kontrol listesi ({n} kontrol: {k} tetiklendi, {s} değerlendirilemedi)",
  "rel.checksScope": "Kontrol listesi ({n} kontrol: {k} tetiklendi, {s} değerlendirilemedi, {o} kapsam dışı)",
  "rel.check.out_of_scope": "Kapsam dışı",
  "rel.checksLabel": "Tanımlı uyarı kontrolleri ve durumları",
  "rel.check.triggered": "Tetiklendi",
  "rel.check.clear": "Temiz",
  "rel.check.not_evaluated": "Değerlendirilemedi",
  "rel.sev.high": "Yüksek önem",
  "rel.sev.medium": "Orta önem",
  "rel.sev.info": "Bilgi",
  "rel.evidence": "Kanıt",
  "rel.saturated": "Sınıra takılan göstergeler: {list}. Değerleri eşik aralığının dışında olduğundan puanları 0 ya da 100'de kalır; eşik değişikliği bu göstergeleri etkilemez.",
  "rel.how": "Nasıl ölçüldü?",
  "rel.howFixed":
    "Aynı veriyle skor {n} kez yeniden hesaplandı. Her örnekte bileşen ağırlıkları ±{w} puan, gösterge eşikleri ise eşik aralığının ±%{s}'si kadar rastgele kaydırıldı. Aralık bu örneklerin 5. ve 95. yüzdelikleridir.",
  "rel.howNot":
    "Bu istatistiksel bir güven aralığı değildir: yalnızca ağırlık ve eşik seçiminin skora etkisini ölçer. Veri hatasını ve sektör farkını kapsamaz; skorun geleceği öngörme gücünü ölçmez.",
  "rel.meta": "Yöntem {method} · {n} örnek · tohum {seed} · {k} gösterge",
  "rel.unavailableTitle": "Güvenilirlik ölçümü yok",
  "rel.unavailableDefault": "Bu skor için güvenilirlik ölçümü bulunmuyor.",
  "rel.openEdgar": "{form} başvurusunu EDGAR'da aç",
  // v1.16 sermaye yapısı bağlam katmanı (skoru değiştirmez)
  "ctx.title": "Sermaye yapısı bağlamı",
  "ctx.lead": "Kaldıraç sonucunu yorumlamak için üç ek gösterge. Dayanak: son yıllık rapor (10-K), dönem sonu {date}.",
  "ctx.leadNoDate": "Kaldıraç sonucunu yorumlamak için üç ek gösterge. Dayanak: yıllık raporlar (10-K).",
  "ctx.ind.equity_to_assets": "Özkaynak / varlık",
  "ctx.ind.shareholder_distributions_3y_to_equity": "Son 3 yıl hissedar dağıtımı / özkaynak",
  "ctx.ind.interest_coverage": "Faiz karşılama",
  "ctx.desc.equity_to_assets": "Varlıkların ne kadarının özkaynakla finanse edildiği.",
  "ctx.desc.shareholder_distributions_3y_to_equity":
    "Son üç yılda hisse geri alımı ve temettüyle dağıtılan tutarın bugünkü özkaynağa oranı.",
  "ctx.desc.interest_coverage": "Faaliyet kârının faiz giderini kaç kez karşıladığı.",
  "ctx.threshold": "Eşik {op} {t}",
  "ctx.meets": "koşul sağlanıyor",
  "ctx.notMeets": "koşul sağlanmıyor",
  "ctx.na": "Hesaplanamadı",
  "ctx.naReason": "Hesaplanamadı: {reason}",
  "ctx.rule":
    "Kontrol, üç koşul birlikte sağlandığında ve son üç yılın toplam net kârı pozitif olduğunda tetiklenir.",
  "ctx.status": "Kontrolün durumu: {status}.",
  "ctx.cause.missing_inputs": "Göstergelerden en az biri hesaplanamadığı için kontrol değerlendirilemedi.",
  "ctx.cause.nonpositive_equity":
    "Özkaynak sıfır veya negatif olduğu için bu kontrol değerlendirilmedi; bu durum özkaynağın sıfır veya negatif olduğu ayrı kontrolde ele alınır.",
  "ctx.cause.financial_sector":
    "Bu kontrol finansal sektördeki şirketlerde (SIC 6000–6999) değerlendirilmez; göstergeler yalnızca bilgi için gösteriliyor.",
  "ctx.footer": "Bu göstergeler skoru değiştirmez; yalnızca kaldıraç sonucunu yorumlamaya yardım eder.",
  "ctx.in.stockholders_equity": "Özkaynak",
  "ctx.in.total_assets": "Toplam varlık",
  "ctx.in.share_repurchases": "Hisse geri alımı",
  "ctx.in.dividends_paid": "Ödenen temettü",
  "ctx.in.operating_income": "Faaliyet kârı",
  "ctx.in.interest_expense": "Faiz gideri",
  "ctx.in.net_income": "Net kâr",
  "ctx.notReported": "raporlanmamış (0 sayıldı)",
  "ctx.cumNetIncome": "Son 3 yıl toplam net kâr {v}",
  "ctx.reason": "Neden: {reason}.",
  "ctx.inSum": "{label} ({n} yıl toplamı) {v}",
  "ctx.years": "Yıllar: {list}",
  "ctx.tech": "Teknik ayrıntılar",
  "ctx.techThresholds":
    "Faiz karşılama eşiği {cov}: Damodaran (Ocak 2026) büyük şirketler için sentetik kredi notu tablosunda en yüksek notun alt sınırı. Özkaynak / varlık eşiği {eta}: 2016–2023 mali yıllarında 130 finansal olmayan şirketin 694 firma-yılı gözleminde 20. yüzdelik. Dağıtım eşiği {dist}: dağıtılan tutarın bugünkü özkaynağı aşması.",
  "ctx.netIncomeNotPositive": "3 yıllık net kâr şartı sağlanmıyor",
  "ctx.netIncomeUnknown": "3 yıllık net kâr bilinmiyor; koşul belirsiz",
  "ctx.derived": "türetilmiş ({list})",
  "ctx.sicRange": "SIC 6000–6999",
  "ctx.sources": "Kullanılan yıllık raporlar",
  "overview.keyMetrics": "Temel kalemler",
  "overview.toneTitle": "Metin tonu",
  "overview.mdnaTone": "MD&A net tonu",
  "overview.riskTone": "Risk faktörleri net tonu",
  "overview.toneModel": "Model: {m}",
  "overview.riskTitle": "Risk faktörü değişimi",
  "overview.riskSince": "Önceki 10-K raporuna göre",
  "overview.added": "Eklenen",
  "overview.modified": "Değişen",
  "overview.removed": "Çıkarılan",
  "overview.unchanged": "Değişmeyen",
  "overview.viewDetails": "Ayrıntıları gör",
  "overview.latestFilings": "Son başvurular",
  "overview.allFilings": "Tüm raporlar",
  "overview.noTone": "Metin analizi henüz yok.",
  "overview.noRisk": "Karşılaştırılacak iki 10-K raporu yok.",
  "overview.noRiskNotAnalyzed": "Risk bölümleri henüz analiz edilmedi; metin analizini çalıştırın.",
  "overview.noToneAnalyzed": "İşlenen raporlarda MD&A veya risk bölümü bulunamadı.",
  "overview.noScore": "Skor hesaplanamadı: kullanılabilen bileşen ağırlığı yetersiz.",
  "overview.noScoreNotAnalyzed": "Skor henüz üretilmedi: bu şirket için yalnızca finansal veriler çekildi, metin analizi yapılmadı.",
  "overview.toneScale": "−1 tamamen olumsuz, +1 tamamen olumlu",
  "overview.bandsLabel": "Skor bantları",

  "fin.grewBy": "{label} {n} yılda {pct} arttı",
  "fin.fellBy": "{label} {n} yılda {pct} azaldı",
  "fin.flat": "{label} {n} yılda yatay seyretti",
  "fin.allTitle": "Gelir, net kâr ve işletme nakit akışı",
  "fin.seriesPicker": "Gösterilen kalem",
  "fin.allSeries": "Üçü birlikte",
  "fin.seriesSub": "Mali yıl bazında, USD. Taralı çubuk son on iki ay (TTM).",
  "fin.balanceTitle": "Yükümlülükler varlıkların {pct} kadarı",
  "fin.balanceSub": "Varlık, yükümlülük ve özkaynak; dönem sonu, USD",
  "fin.ratiosTitle": "Finansal oranlar",
  "fin.ratiosLead": "Yıllık sütunlar 10-K raporlarından, TTM sütunu son on iki aydan hesaplanır. Son değişim, son iki sütun arasındaki farktır; renk oranın olumlu yönüne göredir.",
  "fin.ratio": "Oran",
  "fin.trend": "Eğilim",
  "fin.change": "Son değişim",
  "fin.formula": "Formül",
  "fin.missing": "Hesaplanamadı",
  "fin.qTitle": "Çeyreklik görünüm",
  "fin.qLead": "Son mali çeyrekler. Çeyrek değeri doğrudan 10-Q'dan ya da yıl başından bugüne (YTD) değerlerin farkından; 4. çeyrek 10-K yıllık değerinden 9 aylık YTD çıkarılarak bulunur. Türetilen değerler ⁺ ile işaretlidir; kaynak ve parçalar ipucundadır.",
  "fin.qShow": "Gösterilen",
  "fin.qValue": "Değer",
  "fin.qQoq": "Önceki çeyreğe göre",
  "fin.qYoy": "Geçen yılın aynı çeyreğine göre",
  "fin.qHead": "Ç{q} MY{y}",
  "fin.qDerived": "türetildi",
  "fin.qNoQoq": "Önceki çeyreğin değeri yok veya sıfır; değişim hesaplanamadı",
  "fin.qNoYoy": "Geçen yılın aynı çeyreğinin değeri yok veya sıfır; değişim hesaplanamadı",
  "fin.qUnavailable": "Çeyreklik veri yok",
  "fin.partYtdPrev": "Önceki çeyrek sonuna kadar (YTD)",
  "fin.partReported": "Raporlanan",
  "fin.note": "Not",
  "fin.higherBetter": "Yüksek olması olumlu",
  "fin.lowerBetter": "Düşük olması olumlu",
  "fin.noData": "Bu şirket için finansal veri yok.",
  "fin.derived": "Türetildi: {tags}",
  "fin.pp": "{v} puan",

  "risk.toneTitle": "Bölümlere göre ton",
  "risk.toneHeadline": "Son MD&A net tonu {mdna}, risk faktörlerinde {risk}",
  "risk.toneSub": "Cümle bazında duygu sınıflandırması; model {m}",
  "risk.positive": "Olumlu",
  "risk.neutral": "Nötr",
  "risk.negative": "Olumsuz",
  "risk.netTone": "Net ton",
  "risk.sentences": "{n} cümle",
  "risk.sentencesTitle": "Öne çıkan cümleler",
  "risk.mostNegative": "En olumsuz",
  "risk.mostPositive": "En olumlu",
  "risk.sectionPicker": "Bölüm seçin",
  "risk.changesTitle": "Risk faktörlerinde değişiklikler",
  "risk.changesBetween": "{old} ve {new} tarihli 10-K raporları karşılaştırıldı; {n} paragraf değişmedi.",
  "risk.all": "Tümü",
  "risk.similarity": "Benzerlik {pct}",
  "risk.before": "Önceki metin",
  "risk.after": "Yeni metin",
  "risk.noChanges": "Karşılaştırılacak iki 10-K risk bölümü yok",
  "risk.noChangesBody": "Değişiklik analizi için en az iki yıllık 10-K raporunun işlenmiş olması gerekir.",
  "risk.noSentiment": "Duygu analizi sonucu yok.",
  "risk.prob": "olasılık {v}",
  "risk.filterLabel": "Değişiklik türü",
  "risk.diffLegend": "Vurgular kelime düzeyindeki farkları gösterir.",
  "risk.noneOfType": "Bu türde değişiklik yok.",

  "ask.title": "Raporlara soru sorun",
  "ask.lead": "Cevaplar yalnızca işlenmiş raporlardan üretilir; her iddia numaralı bir kaynağa bağlanır.",
  "ask.placeholder": "Örneğin: Tedarik zinciri riskleri nasıl değişti?",
  "ask.send": "Gönder",
  "ask.inputLabel": "Sorunuz",
  "ask.examples": "Örnek sorular",
  "ask.ex1": "Tedarik zinciri riskleri nasıl değişti?",
  "ask.ex2": "Gelir büyümesini yönetim nasıl açıklıyor?",
  "ask.ex3": "Hangi riskler yeni eklendi?",
  "ask.thinking": "Raporlar taranıyor",
  "ask.sources": "Kaynaklar",
  "ask.extractiveNote": "LLM yapılandırılmamış; en ilgili alıntılar gösteriliyor.",
  "ask.notFoundNote": "Kaynak gösterilebilecek bir bilgi bulunamadığı için cevap üretilmedi.",
  "ask.adviceNote": "Yatırım tavsiyesi verilmez; yalnızca rapor bilgileri gösteriliyor.",
  "ask.warningLabel": "Uyarı",
  "ask.notAnalyzedNote":
    "Bu şirketin rapor metinleri henüz işlenmedi; sorular cevapsız kalır. Şirket başlığındaki \"Metin analizini çalıştır\" düğmesini kullanın.",
  "ask.similarity": "Benzerlik {pct}",
  "ask.openEdgar": "EDGAR'da aç",
  "ask.citation": "Kaynak {n}",
  "ask.you": "Siz",
  "ask.assistant": "FinSight",
  "ask.latency": "{sec} sn",
  "ask.tooLong": "Soru en fazla 500 karakter olabilir.",
  "ask.error": "Cevap alınamadı",
  "ask.clear": "Sohbeti temizle",
  "ask.showMore": "Tamamını göster",
  "ask.showLess": "Daralt",
  "ask.hint": "Enter ile gönderin, Shift+Enter ile yeni satır.",

  "filings.title": "Başvurular",
  "filings.filterLabel": "Form türü",
  "filings.all": "Tümü",
  "filings.form": "Form",
  "filings.filed": "Başvuru tarihi",
  "filings.period": "Rapor dönemi",
  "filings.items": "8-K kalemleri",
  "filings.accession": "Accession no",
  "filings.analyzed": "Analiz",
  "filings.processed": "İşlendi",
  "filings.link": "Bağlantı",
  "filings.empty": "Bu filtreye uyan başvuru yok.",
  "filings.count": "{n} başvuru",

  "compare.title": "Şirketleri karşılaştır",
  "compare.lead": "Analiz edilmiş 2–4 şirket seçin. Her oranda en iyi değer, oranın yönüne göre vurgulanır.",
  "compare.selected": "Seçili şirketler",
  "compare.add": "Şirket ekle",
  "compare.remove": "{t} karşılaştırmadan çıkar",
  "compare.needTwo": "Karşılaştırma için en az iki şirket seçin",
  "compare.needTwoBody": "Aşağıdaki listeden veya arama kutusundan şirket ekleyin.",
  "compare.max": "En fazla 4 şirket seçilebilir.",
  "compare.quickAdd": "Analiz edilen şirketler",
  "compare.ratios": "Oranlar, en son dönem",
  "compare.best": "En iyi",
  "compare.chartTitle": "{label}: en iyi değer {ticker}",
  "compare.chartPick": "Karşılaştırılan oran",
  "compare.scores": "Skorlar",

  "common.source": "Kaynak",
  "common.period": "Dönem",
  "common.edgar": "EDGAR",
  "common.openEdgar": "{form} başvurusunu EDGAR'da aç",
  "common.yoy": "Bir yıl öncesine göre",
  "common.close": "Kapat",
  "common.cancel": "Vazgeç",
  "common.info": "Bilgi",

  // Aşama 4 tasarım ve TTM/tazelik metinleri
  "tab.ratios": "Oranlar",
  "tab.tone": "Metin tonu",
  "home.lead": "FinSight AI, bir ABD şirketinin SEC'e verdiği 10-K, 10-Q ve 8-K raporlarından finansal tabloları, oranları, risk ve ton değişimlerini çıkarır; skoru bileşenleriyle açıklar ve sorulara alıntıyla cevap verir.",
  "home.colCompany": "Şirket",
  "home.colSector": "Sektör",
  "home.colScore": "Skor",
  "home.colBasis": "Dayanak",
  "home.colLastFiling": "Son periyodik rapor (10-K/10-Q)",
  "home.colLastFilingLegacy": "Son başvuru",
  "home.noScore": "Skor yok",
  "home.noScoreHint": "Analiz yapıldı ama toplam skor üretilmedi (kullanılabilen bileşen ağırlığı yetersiz).",
  "home.noScoreStored": "Bu şirket için kayıtlı skor yok.",
  "home.colText": "Metin analizi",
  "home.textYes": "Yapıldı",
  "home.textNo": "Yapılmadı",
  "basis.ttm": "TTM",
  "basis.annual": "Yıllık",
  "basis.ttmLong": "Son on iki ay (TTM)",
  "basis.annualLong": "Mali yıl (10-K)",
  "basis.balance": "Bilanço",
  "score.basisLabel": "Skorun dayanağı",
  "score.filing": "Başvuru",
  "score.filed": "Yayım tarihi",
  "score.dataThrough": "Veri tarihi",
  "score.method": "Yöntem sürümü",
  "score.weights": "Ağırlık sürümü",
  "score.ttmExplain": "TTM: son 10-K'nın yıllık değeri + bu mali yılın başından bugüne − geçen yılın aynı dönemi.",
  "score.annualExplain": "Son 10-K'dan sonra 10-Q yok; skor yıllık değerlere dayanır.",
  "score.scaleLabel": "Skor ölçeği 0–100; bant eşikleri 45, 60 ve 75",
  "fresh.newFiling": "Yeni rapor yayımlandı: {list}",
  "fresh.newFilings": "Yeni raporlar yayımlandı: {list}",
  "fresh.analyzedThrough": "Şu an gösterilen analiz {form} ({date}) raporuna kadar.",
  "fresh.update": "Güncelle",
  "fresh.updateHint": "Yalnızca yeni başvurular çekilir ve analiz edilir.",
  "fresh.updating": "Yeni başvurular analiz ediliyor",
  "fresh.current": "Yeni 10-K/10-Q yok",
  "fresh.currentNote": "Analiz edilen en son 10-K/10-Q'dan yeni bir 10-K/10-Q yok. 8-K'lar skoru etkilemez.",
  "fresh.xbrlPending": "Son 10-Q'nun verisi bekleniyor",
  "fresh.checking": "SEC kontrol ediliyor",
  "fresh.unknown": "SEC kontrol edilemedi",
  "fresh.stale": "Yeni rapor var",
  "fresh.label": "SEC durumu",
  "fresh.checkedAt": "Kontrol {time}",
  "fresh.secLatest": "SEC'teki son rapor",
  "fresh.analyzedLatest": "Analiz edilen son rapor",
  "fresh.retry": "Yeniden kontrol et",
  "company.lastAnalysis": "Son analiz",
  "company.facts": "Şirket bilgileri",
  "overview.contribTitle": "Skor nasıl oluştu",
  "overview.contribLead": "Her bileşen 0–100 puanlanır; toplama katkısı ağırlığıyla orantılıdır. Hesaplanamayan bileşenin ağırlığı diğerlerine dağıtılır.",
  "overview.colComponent": "Bileşen",
  "overview.colWeight": "Ağırlık",
  "overview.colScore": "Puan",
  "overview.colContrib": "Katkı",
  "overview.colLost": "Kaybedilen puan",
  "overview.colWeightHint": "Ağırlık payı: bileşen ağırlığı / toplam ağırlık ({total})",
  "overview.lostHint": "Kaybedilen puan = ağırlık payı × (100 − puan); hesaplanamayan bileşenin ağırlığı kalanlara dağıtılmış olarak.",
  "overview.maxLoss": "en çok",
  "overview.lostRedistributed": "Kaybedilen puan, hesaplanabilen bileşenlerin ağırlığına göredir; eksik bileşenin ağırlığı kalanlara dağıtıldı.",
  "overview.maxLossNote": "En çok puan kaybettiren bileşen: {c} ({p} puan).",
  "overview.total": "Toplam",
  "overview.showCalc": "Hesap",
  "overview.indicator": "Gösterge",
  "overview.anatomyLabel": "Bileşenlere göre kazanılan ve kaybedilen puanlar",
  "overview.colItem": "Kalem",
  "overview.colValue": "Değer",
  "overview.colChange": "Değişim",
  "overview.colSource": "Kaynak",
  "overview.statementLead": "Süreli kalemler son on iki ay (TTM), bilanço kalemleri son çeyrek sonu; değişim bir yıl öncesine göre.",
  "overview.sourceHint": "Noktalı çizgiyle işaretli her sayının kaynağı vardır: üzerine gelin ya da Sekme tuşuyla odaklanın.",
  "fin.statementTitle": "Finansal tablo kalemleri",
  "fin.statementLead": "Yıllık sütunlar 10-K raporlarından; son sütun en son 10-Q'ya dayanır (süreli kalemlerde TTM, bilançoda çeyrek sonu).",
  "fin.groupIncome": "Gelir tablosu",
  "fin.groupCash": "Nakit akışı",
  "fin.groupBalance": "Bilanço",
  "fin.partAnnual": "Yıllık (10-K)",
  "fin.partYtd": "Bu yılın başından bugüne",
  "fin.partYtdPrior": "Geçen yılın aynı dönemi",
  "fin.ttmFormula": "TTM = yıllık + yılbaşından bugüne − geçen yılın aynı dönemi",
  "fin.qFormulaQ4": "4. çeyrek = 10-K yıllık değer − önceki çeyrek sonuna kadar (9 ay) YTD",
  "fin.qFormulaYtd": "Çeyrek = bu çeyrek sonuna kadar YTD − önceki çeyrek sonuna kadar YTD",
  "fin.qRestated": "Değer sonradan yeniden düzenlendi; en son başvurudaki değer kullanıldı.",
  "fin.qOriginal": "ilk raporlanan {v}",
  "fin.liabFormula": "Toplam yükümlülük = (yükümlülükler + özkaynak toplamı) − özkaynak",
  "fin.grossFormula": "Brüt kâr = gelir − satış maliyeti",
  "fin.compLse": "Yükümlülükler ve özkaynak toplamı",
  "fin.compEquity": "Toplam özkaynak (azınlık payları dahil)",
  "fin.compOther": "Bileşen",
  "fin.tag": "XBRL",
  "fin.formulaLine": "{f}",
  "compare.score": "Skor",
  "compare.period": "Dönem",
  "compare.scoreNotes": "Skorları kıyaslarken dikkat",
  "risk.summaryTitle": "Önceki 10-K'ya göre risk faktörleri",
  "ask.question": "Soru",
  "ask.answer": "Cevap",
  "ask.examplesLead": "Raporlarda geçen konular hakkında sorun; cevaptaki her iddia numaralı bir alıntıya bağlanır.",
  "state.crashTitle": "Sayfa açılamadı",
  "state.crashBody": "Adres bozuk olabilir ya da sayfa beklenmeyen bir veriyle karşılaştı. Ana sayfadan yeniden deneyin.",
  "state.title429": "İstek sınırına ulaşıldı",
  "state.title503": "Sunucu şu anda meşgul",
  "state.title403": "İstek güvenlik denetiminden geçmedi",
  "state.hint429": "Yaklaşık {sec} sn sonra yeniden deneyin.",
  "state.hint429NoTime": "Birkaç saniye bekleyip yeniden deneyin.",
  "state.hint503": "Veritabanı başka bir işlemle meşgul; yaklaşık {sec} sn sonra yeniden deneyin.",
  "state.hint503NoTime": "Veritabanı başka bir işlemle meşgul; biraz sonra yeniden deneyin.",
  "state.hint403": "Arayüzü API'nin kendi adresinden açın (ör. http://127.0.0.1:8000); başka bir siteden gönderilen istekler reddedilir.",
  "ingest.retryIn": "Yeniden dene ({sec})",

  // v1.12 (Model C): tarihler satırı, tarihsel test, metinsel risk görünümü
  "dates.label": "Skorun tarihleri",
  "dates.period": "Finansal dönem",
  "dates.periodSource": "kaynak {form}, yayım {date}",
  "dates.computed": "Hesaplandı",
  "dates.secLatest": "SEC'teki son periyodik rapor",
  "dates.no8k": "8-K'lar skoru etkilemez.",
  "val.title": "Bu skor nasıl test edildi?",
  "val.toggle": "Teknik ayrıntılar",
  "val.notApplies": "Bu skora uygulanmaz",
  "val.notAppliesLead": "Aşağıdaki sonuçlar bu skora uygulanmaz; yalnızca bilgi için gösterilir.",
  "val.tableCaption": "Tarihsel test sonuçları: AUC ve ROA karşılaştırması",
  "val.colOutcome": "Sonuç",
  "val.colAuc": "AUC (%95 aralık)",
  "val.colEvents": "Olaylı gözlem",
  "val.colRoa": "Yalnızca kârlılıkla (ROA) karşılaştırma",
  "val.events": "{fy} firma-yılı, {c} şirket",
  "val.delta": "ΔAUC {d} ({lo} – {hi})",
  "val.verdict.better": "ROA'dan daha iyi",
  "val.verdict.worse": "ROA'dan daha kötü",
  "val.verdict.not_distinguishable": "ROA'dan ayırt edilemiyor",
  "val.outcome.loss_next_year": "Sonraki yıl zarar",
  "val.outcome.profit_to_loss": "Kârdan zarara geçiş",
  "val.outcome.bankruptcy_24m": "24 ay içinde iflas",
  "val.sample": "Örneklem: {companies} şirket, {fy} firma-yılı, {period}.",
  "val.tested": "Test edilen tanım: {d}.",
  "val.aucNote": "AUC 0,5 rastgele, 1 kusursuz ayırt etmedir. ROA karşılaştırması skorun AUC'sinden ROA'nınkini çıkarır; aralık 0'ı içeriyorsa fark ayırt edilemez.",
  "tv.title": "Metinsel risk görünümü — skora dahil değil",
  "tv.tone": "Rapor dilinin tonu",
  "tv.riskChange": "Risk bölümündeki değişim",
  "tv.paragraphs": "Paragraf sayısı: yeni bölüm {n}, eski bölüm {m}.",
  "tv.similarity": "Bölüm benzerliği",
  "tv.similarityNote": "0–1 arası; 1'e yakın değer metnin büyük ölçüde aynı kaldığını gösterir, riskin yönünü göstermez.",
  "tv.fallbackModel": "Ton, FinBERT yerine yedek sözlük modeliyle ölçüldü ({m}); daha kaba bir ölçümdür.",
  "tv.notValidated": "Metin göstergeleri finansal sonuçlara karşı test edilmedi.",
  "tv.noTone": "Ton ölçümü yok.",
  "tv.unavailableTitle": "Metinsel risk görünümü yok",
  "val.sampleLimits": "Örneklemin sınırları: {note}",
  "val.coinWorse": "Yazı-tura atmak 50'de kalırdı; bu sonuç rastgeleden kötüdür.",
  "val.cite": "Kaynak: FinSight AI geriye dönük doğrulama çalışması (yıllık test 2 Aralık 2026, çeyreklik test 4 Aralık 2026).",
  "val.citeAnnual": "Kaynak: FinSight AI geriye dönük doğrulama çalışması (yıllık test 2 Aralık 2026).",
  "tv.comparedLine": "Karşılaştırılan raporlar: {old} tarihli {of} ve {new} tarihli {nf}.",
  "tv.mixCaption1": "Yeni risk bölümü: {n} paragraf",
  "val.lead": "Skor geçmiş verilerle sınandı: {period} döneminde SEC'e rapor veren {companies} şirket için skor, her yıl yalnızca o tarihte bilinen verilerle hesaplandı; ardından bu şirketlerin sonraki yıllarda ne yaşadığına bakıldı. Aşağıda her soru için skorun, sonradan sorun yaşayan şirketleri yaşamayanlardan ne kadar iyi ayırdığı gösterilir.",
  "val.plain.loss_next_year": "Ertesi yıl zarar eden bir şirketle zarar etmeyen bir şirket rastgele yan yana konduğunda skor, 100 denemede yaklaşık {n} kez zarar etmeyen şirkete daha yüksek puan verdi.",
  "val.plain.profit_to_loss": "Kârdan zarara geçen bir şirketle kârlı kalan bir şirket rastgele yan yana konduğunda skor, 100 denemede yaklaşık {n} kez kârlı kalan şirkete daha yüksek puan verdi.",
  "val.plain.bankruptcy_24m": "24 ay içinde iflas eden bir şirketle iflas etmeyen bir şirket rastgele yan yana konduğunda skor, 100 denemede yaklaşık {n} kez iflas etmeyen şirkete daha yüksek puan verdi.",
  "val.plain.other": "“{label}” sonucunu yaşayan bir şirketle yaşamayan bir şirket rastgele yan yana konduğunda skor, 100 denemede yaklaşık {n} kez yaşamayan şirkete daha yüksek puan verdi.",
  "val.range": "Gerçek değer büyük olasılıkla {lo} ile {hi} arasındadır.",
  "val.coin": "Yazı-tura atmak 50'de kalırdı.",
  "val.chance": "yazı-tura",
  "val.perfect": "kusursuz",
  "val.scaleAria": "50 (yazı-tura) ile 100 (kusursuz) arası ölçek. Skor: yaklaşık {n}; büyük olasılıkla {lo} ile {hi} arasında.",
  "val.roa.worse": "Bu soruda yalnızca kârlılığa (aktif kârlılığı) bakmak skordan daha iyi sonuç verdi.",
  "val.roa.not_distinguishable": "Skor ile yalnızca kârlılığa (aktif kârlılığı) bakmak arasında anlamlı bir fark görülmedi.",
  "val.roa.better": "Skor, yalnızca kârlılığa (aktif kârlılığı) bakmaktan daha iyi sonuç verdi.",
  "val.small.loss_next_year": "Bu sonuç yalnızca {c} şirketin zarar yıllarına ({fy} firma-yılı gözlem) dayanıyor; kesin değildir.",
  "val.small.profit_to_loss": "Bu sonuç yalnızca {c} şirketin kârdan zarara geçişine ({fy} firma-yılı gözlem) dayanıyor; kesin değildir.",
  "val.small.bankruptcy_24m": "Bu sonuç yalnızca {c} şirketin iflasına ({fy} firma-yılı gözlem) dayanıyor; kesin değildir.",
  "val.small.other": "Bu sonuç yalnızca {c} şirketteki olaylara ({fy} firma-yılı gözlem) dayanıyor; kesin değildir.",
  "val.ttm": "Yukarıdaki sonuçlar yıllık verilerle yapılan testtendir. Skor ayrıca son 12 aylık (çeyreklik) verilerle de sınandı ve yıllık skordan geri kalmadı.",
  "val.meaningTitle": "Bu ne anlama gelmez:",
  "val.meaning": "Bu sonuçlar geçmişe aittir. Skor bir tahmin değildir ve yatırım tavsiyesi değildir.",
  "tv.sum.sim.high": "Risk bölümünün metni bütün olarak bir önceki yıllık rapordakine büyük ölçüde benziyor (benzerlik {s}).",
  "tv.sum.sim.partial": "Risk bölümünün metni bütün olarak bir önceki yıllık rapordakine göre kısmen değişmiş (benzerlik {s}).",
  "tv.sum.sim.low": "Risk bölümünün metni bütün olarak bir önceki yıllık rapordakine göre büyük ölçüde değişmiş (benzerlik {s}).",
  "tv.sum.simNull": "Risk bölümü bir önceki yıllık rapordakiyle karşılaştırıldı; metnin bütün olarak benzerliği hesaplanamadı.",
  "tv.sum.counts": "Paragraf düzeyinde ise {a} paragraf eklenmiş, {m} paragraf değiştirilmiş, {r} paragraf çıkarılmış.",
  "tv.sum.toneBoth": "Yönetimin değerlendirmesi (MD&A) {m} bir dille, risk faktörleri bölümü {r} bir dille yazılmış.",
  "tv.sum.toneMdna": "Yönetimin değerlendirmesi (MD&A) {m} bir dille yazılmış.",
  "tv.sum.toneRisk": "Risk faktörleri bölümü {r} bir dille yazılmış.",
  "tv.sum.riskNature": "Risk bölümleri doğası gereği olumsuz bir dille yazılır; bu tek başına riskin yüksek olduğunu göstermez.",
  "tv.band.neutral": "nötr",
  "tv.band.mildPos": "hafif olumlu",
  "tv.band.mildNeg": "hafif olumsuz",
  "tv.band.markedPos": "belirgin biçimde olumlu",
  "tv.band.markedNeg": "belirgin biçimde olumsuz",
  "tv.toneLink": "Ayrıntılar için Metin tonu sekmesine bakın",
  "tv.riskLink": "Hangi paragrafların eklendiğini Risk değişimi sekmesinde görün",
  "tv.mixCaption": "Yeni risk bölümü: {n} paragraf",
  "tv.mixAria": "Yeni risk bölümünün bileşimi, toplam {n} paragraf: {list}.",
  "tv.removedNote": "Ayrıca eski bölümdeki {m} paragraftan {r} tanesi çıkarılmış.",
  "tv.srcToggle": "Kaynak ve yöntem",
  "tv.model": "Ton modeli",
  "tv.scale": "Ölçek",
  "tv.bands": "Sözlü bantlar",
  "tv.toneBandsNote": "Mutlak değer 0,05'ten küçükse nötr; 0,05–0,20 arası hafif; 0,20'den büyükse belirgin. Bantlar betimleyicidir; iyi ya da kötü anlamı taşımaz.",
  "tv.simBandsNote": "0,8 ve üzeri büyük ölçüde benzer; 0,5–0,8 arası kısmen değişmiş; 0,5'in altı büyük ölçüde değişmiş. Bantlar riskin yönünü göstermez.",
  "tv.compared": "Karşılaştırılan raporlar",
  "tv.paragraphsTerm": "Paragraflar",
  // v1.13 (FR-10, NFR-07): Soru-Cevap aranan kapsam
  "ask.searchedLabel": "Aranan kapsam",
  "ask.searchedSections": "Aranan bölümler",
  "ask.searchedDocs": "Aranan belgeler",
  "ask.searchedMore": "+{n} belge daha",
  "ask.searchedChunks": "{n} parça arasında soruya en yakın {k} parça",
  "ask.absenceNote":
    "Cevaptaki “bulunamadı / yer almıyor” ifadeleri yalnızca aranan bölümlerde soruya en yakın bulunan pasajlar için geçerlidir. Bilginin raporun başka bir bölümünde olmadığı anlamına gelmez.",
  // v1.13 (FR-15): iş aşamaları
  "ingest.stagesLabel": "Analiz aşamaları",
  "ingest.stage.sec_fetch": "SEC verisi",
  "ingest.stage.financials": "Finansallar",
  "ingest.stage.documents": "Belgeler",
  "ingest.stage.text_analysis": "Metin analizi",
  "ingest.stage.risk": "Risk karşılaştırması",
  "ingest.stage.score": "Skor",
  "ingest.stage.done": "Tamamlandı",
  "ingest.stageSkipped": "atlandı",
  "ingest.stageStateDone": "tamamlandı",
  "ingest.stageStateCurrent": "sürüyor",
  "ingest.stageStateError": "hata",
  "ingest.stageStatePending": "bekliyor",
} as const;

export type MsgKey = keyof typeof tr;

const en: Record<MsgKey, string> = {
  "app.name": "FinSight AI",
  "nav.home": "Home",
  "nav.compare": "Compare",
  "nav.skip": "Skip to content",
  "nav.main": "Main navigation",
  "header.searchPlaceholder": "Search: ticker, name or CIK",
  "header.themeToLight": "Switch to light theme",
  "header.themeToDark": "Switch to dark theme",
  "header.language": "Interface language",

  "disclaimer.short": "Not investment advice.",
  "disclaimer.full":
    "FinSight AI is a decision-support and teaching tool. Data is extracted automatically from SEC EDGAR filings and may contain errors.",
  "footer.models": "Models in use",
  "footer.sentiment": "Sentiment",
  "footer.embedding": "Embedding",
  "footer.llm": "LLM",
  "footer.llmOff": "not configured",
  "footer.source": "Data source: SEC EDGAR",
  "footer.apiDown": "API unreachable",
  "footer.project": "University design project",

  "home.title": "Read company filings with the source behind every figure",
  "home.searchLabel": "Search for a company",
  "home.searchHint": "Type a ticker, company name or CIK. Analyzing a new company can take a few minutes.",
  "home.scopeNote":
    "FinSight analyzes companies that file 10-K and 10-Q reports with the SEC. Foreign companies that file their annual report on Form 20-F or 40-F (e.g. TSMC, ASML, Toyota) are currently out of scope.",
  "home.analyzed": "Analyzed companies",
  "home.analyzedCount": "{n} companies",
  "home.textNotAnalyzed": "No text analysis",
  "home.compareLink": "Compare companies",
  "home.emptyTitle": "No analyzed companies yet",
  "home.emptyBody": "Search for a company above and start the first analysis with Analyze.",
  "home.startTitle": "Analyze your first company",
  "home.startBody":
    "Search for a US company by ticker, name or CIK. FinSight AI fetches its filings from SEC EDGAR, analyzes the financial statements and text, and shows the source of every number.",
  "home.startCta": "Start searching",
  "home.howTitle": "How it works",
  "home.how1Title": "Find the company",
  "home.how1Text": "Search the SEC company list by ticker, company name or CIK.",
  "home.how2Title": "Start the analysis",
  "home.how2Text": "10-K, 10-Q and 8-K filings and XBRL data are fetched; ratios, tone and risk changes are computed.",
  "home.how3Title": "Review the results",
  "home.how3Text": "See the score, financial statements and risk changes with their sources, and ask questions about the filings.",
  "home.stepsTitle": "How an analysis runs",
  "home.step1": "Filings and XBRL data are fetched from the SEC",
  "home.step2": "Ratios and year-over-year changes are computed",
  "home.step3": "Tone of the risk and MD&A sections is measured",
  "home.step4": "A 100-point score with visible components is produced",
  "home.lastFiling": "Latest filing",
  "home.notAnalyzedSelected": "{name} has not been analyzed yet.",
  "home.openCompany": "Open {name}",

  "search.noResults": "No matching companies",
  "search.analyzed": "Analyzed",
  "search.notAnalyzed": "Not analyzed",
  "search.searching": "Searching…",
  "search.error": "Search failed",
  "search.clear": "Clear search",
  "search.results": "Search results",
  "search.localOnly": "Showing analyzed companies only.",
  "search.reasonUserAgent":
    "The SEC company list could not be loaded because SEC_USER_AGENT is not set. Copy .env.example in the repository root to .env, fill in SEC_USER_AGENT and restart the server.",
  "search.reasonUnavailable": "The SEC company list is unreachable right now (check your internet connection); it is retried in a few minutes.",

  "ingest.start": "Analyze",
  "ingest.queued": "Queued",
  "ingest.running": "Analysis in progress",
  "ingest.done": "Analysis complete",
  "ingest.failed": "Analysis failed",
  "ingest.retry": "Try again",
  "ingest.requests": "{n} SEC requests",
  "ingest.explain":
    "Filings are fetched from SEC EDGAR, then ratios and text analyses are computed. At most 8 requests per second are made to respect the SEC limit.",
  "ingest.progressLabel": "Analysis progress",
  "ingest.warnings": "Warnings",
  "ingest.foreign.title": "This company is outside FinSight's scope",
  "ingest.foreign.formsAnnualInterim":
    "{name} reports to the SEC as a foreign company (a foreign private issuer). It publishes its annual report on Form {annual} instead of 10-K, and its interim and material event reports on Form 6-K.",
  "ingest.foreign.formsAnnualOnly":
    "{name} reports to the SEC as a foreign company (a foreign private issuer). It publishes its annual report on Form {annual} instead of 10-K.",
  "ingest.foreign.formsInterimOnly":
    "{name} reports to the SEC as a foreign company (a foreign private issuer). It publishes its interim and material event reports on Form 6-K.",
  "ingest.foreign.scope":
    "FinSight can currently read only the 10-K, 10-Q and 8-K reports used by US companies, and financial data reported under US accounting standards (US GAAP).",
  "ingest.foreign.notAnError":
    "In other words, the company's reports are published; it cannot be analyzed because of FinSight's scope, not because of an error in the data.",
  "ingest.foreign.edgarLink": "View the company's SEC filings on EDGAR",
  "ingest.foreign.newTab": "(opens in a new tab)",
  "ingest.foreign.thisCompany": "This company",
  "ingest.foreign.keptData": "Data saved earlier continues to be shown on this page.",

  "state.loading": "Loading",
  "state.errorTitle": "Could not load data",
  "state.errorNetwork": "Could not reach the server. Check that the API is running and the address is correct.",
  "state.errorStatus": "The server responded with status {status}.",
  "state.retry": "Try again",
  "state.notAnalyzedTitle": "No analysis yet for {ticker}",
  "state.notAnalyzedBody": "Use Analyze to fetch the filings from the SEC and analyze them.",
  "state.notFoundTitle": "Page not found",
  "state.notFoundBody": "There is no page at this address. You can search for a company from the home page.",
  "state.backHome": "Back to home",
  "state.companyNotFound": "Company not found",

  "company.cik": "CIK",
  "company.sector": "Industry",
  "company.fiscalYearEnd": "Fiscal year end",
  "company.exchange": "Exchange",
  "company.score": "Score",
  "company.downloadCsv": "Download CSV",
  "company.downloadCsvLabel": "Download {ticker} data as CSV",
  "company.reanalyze": "Re-analyze",
  "company.reanalyzeHint": "The last two 10-Ks and the latest 10-Q are analyzed from scratch, even if they were analyzed before",
  "company.reanalyzeHeading": "Re-analysis",
  "company.reanalyzeConfirm": "The last two 10-Ks and the latest 10-Q are analyzed from scratch; this may take a few minutes.",
  "company.reanalyzeStart": "Start re-analysis",
  "company.savePdf": "Save as PDF",
  "company.savePdfLabel": "Save as PDF: {ticker} analysis",
  "company.preparingPdf": "Preparing…",
  "print.title": "Company analysis",
  "print.printedAt": "Printed: {date}",
  "print.scope": "Overview, financials, ratios, text tone, risk changes and filings. Q&A is not included.",
  "print.sources": "Source filings",
  "print.sourcesNote": "The score and latest-period values are based on the recent SEC filings below. Earlier years come from that year's filing; each value's source (accession no, XBRL tag) is shown in the app when hovering the value.",
  "print.runningFoot": "{ticker} · FinSight AI · Not investment advice.",
  "company.updated": "Analyzed {date}",
  "company.tabsLabel": "Company sections",
  "company.invalidTicker": "\"{ticker}\" is not a valid ticker. A ticker may contain only letters, digits, dots and hyphens (at most 10 characters).",
  "company.notIngestedTitle": "This company has not been processed yet",
  "company.outOfScopeTitle": "This company cannot be analyzed",
  "company.notIngestedBody":
    "There is no data for {ticker} in the FinSight AI database yet. Its filings and XBRL financial data can be fetched from SEC EDGAR and analyzed; this may take a few minutes.",
  "company.fetchAndAnalyze": "Fetch from the SEC and analyze",
  "company.runText": "Run text analysis",
  "company.runTextHint": "Processes the filing text for risk and MD&A tone analysis, risk comparison and Q&A",
  "company.textRunHeading": "Text analysis: risk and MD&A sections, tone, Q&A index",
  "tab.overview": "Overview",
  "tab.financials": "Financials",
  "tab.risk": "Risk changes",
  "tab.ask": "Q&A",
  "tab.filings": "Filings",

  "overview.scoreTitle": "Financial health score",
  "overview.scoreNote": "The score is a summary indicator, not a rating or a buy/sell recommendation.",
  "overview.asOf": "Period {date}",
  "overview.weights": "Weights version {v}",
  "overview.components": "Score components",
  "overview.componentsLead": "Each component is scored 0–100; the total is the weighted average.",
  "overview.weight": "{w}%",
  "overview.notComputed": "Not computed",
  "overview.missingComponents": "The weight of components that could not be computed was redistributed: {list}.",
  "score.coverage": "Coverage {pct}",
  "score.coverageFoot": "Weight used {used}/{total} (coverage {pct}). Two scores with different coverage are not directly comparable.",
  "score.limitedShort": "Financial sector: limited method",
  "score.limitedTitle": "The method is limited for this company",
  "rel.title": "Sensitivity to method choices",
  "rel.lead": "How much would the score change under other weights and thresholds? This is not the probability that the score is correct.",
  "rel.level": "Stability and coverage",
  "rel.level.high": "High",
  "rel.level.medium": "Medium",
  "rel.level.low": "Low",
  "rel.interval": "Sensitivity range",
  "rel.intervalNote": "{pct}% of {n} alternative weight/threshold choices fall here; not a confidence interval",
  "rel.stability": "Band stability",
  "rel.stabilityNote": "of alternative choices kept the '{band}' band",
  "rel.edge": "Nearest band edge",
  "rel.edgeNote": "{d} points away ({lower} / {upper})",
  "rel.distribution": "Distribution of samples across bands",
  "rel.distributionLabel": "Band distribution: {list}",
  "rel.caveats": "Defined warning checks",
  "rel.noCaveats": "None of the {n} defined checks was triggered ({detail}). This does not mean the score cannot mislead: sector, valuation and business-model differences are not checked.",
  "rel.noCaveatsLegacy": "No potentially misleading condition detected.",
  "rel.noCaveatsSkipped": "{m} could not be evaluated for lack of data",
  "rel.noCaveatsScope": "{o} not applied because out of scope: financial sector or zero / negative equity",
  "rel.infoNote": "Informational caveat; it does not change the stability and coverage level.",
  "rel.checks": "Checklist ({n} checks: {k} triggered, {s} not evaluated)",
  "rel.checksScope": "Checklist ({n} checks: {k} triggered, {s} not evaluated, {o} out of scope)",
  "rel.check.out_of_scope": "Out of scope",
  "rel.checksLabel": "Defined warning checks and their status",
  "rel.check.triggered": "Triggered",
  "rel.check.clear": "Clear",
  "rel.check.not_evaluated": "Not evaluated",
  "rel.sev.high": "High importance",
  "rel.sev.medium": "Medium importance",
  "rel.sev.info": "Info",
  "rel.evidence": "Evidence",
  "rel.saturated": "Indicators at a limit: {list}. Their values lie outside the threshold range, so their points stay at 0 or 100; threshold changes do not affect them.",
  "rel.how": "How was this measured?",
  "rel.howFixed":
    "The score was recomputed {n} times with the same data. In each sample component weights were shifted randomly by ±{w} points and indicator thresholds by ±{s}% of the threshold range. The range is the 5th and 95th percentile of these samples.",
  "rel.howNot":
    "This is not a statistical confidence interval: it only measures the effect of the weight and threshold choice on the score. It does not cover data errors or sector differences, and it does not measure the score's power to predict the future.",
  "rel.meta": "Method {method} · {n} samples · seed {seed} · {k} indicators",
  "rel.unavailableTitle": "No reliability measurement",
  "rel.unavailableDefault": "No reliability measurement is available for this score.",
  "rel.openEdgar": "Open the {form} filing on EDGAR",
  // v1.16 capital structure context (does not change the score)
  "ctx.title": "Capital structure context",
  "ctx.lead": "Three additional indicators to help interpret the leverage result. Basis: latest annual report (10-K), period ending {date}.",
  "ctx.leadNoDate": "Three additional indicators to help interpret the leverage result. Basis: annual reports (10-K).",
  "ctx.ind.equity_to_assets": "Equity / assets",
  "ctx.ind.shareholder_distributions_3y_to_equity": "Shareholder payouts over 3 years / equity",
  "ctx.ind.interest_coverage": "Interest coverage",
  "ctx.desc.equity_to_assets": "How much of the assets is financed by stockholders' equity.",
  "ctx.desc.shareholder_distributions_3y_to_equity":
    "Amount paid out through share buybacks and dividends over the last three years, relative to current equity.",
  "ctx.desc.interest_coverage": "How many times operating income covers interest expense.",
  "ctx.threshold": "Threshold {op} {t}",
  "ctx.meets": "condition met",
  "ctx.notMeets": "condition not met",
  "ctx.na": "Could not be computed",
  "ctx.naReason": "Could not be computed: {reason}",
  "ctx.rule":
    "The check is triggered when all three conditions hold and cumulative net income over the last three years is positive.",
  "ctx.status": "Check status: {status}.",
  "ctx.cause.missing_inputs": "The check could not be evaluated because at least one indicator could not be computed.",
  "ctx.cause.nonpositive_equity":
    "This check was not evaluated because equity is zero or negative; that case is covered by the separate zero-or-negative equity check.",
  "ctx.cause.financial_sector":
    "This check is not evaluated for financial-sector companies (SIC 6000–6999); the indicators are shown for information only.",
  "ctx.footer": "These indicators do not change the score; they only help interpret the leverage result.",
  "ctx.in.stockholders_equity": "Equity",
  "ctx.in.total_assets": "Total assets",
  "ctx.in.share_repurchases": "Share buybacks",
  "ctx.in.dividends_paid": "Dividends paid",
  "ctx.in.operating_income": "Operating income",
  "ctx.in.interest_expense": "Interest expense",
  "ctx.in.net_income": "Net income",
  "ctx.notReported": "not reported (counted as 0)",
  "ctx.cumNetIncome": "3-year cumulative net income {v}",
  "ctx.reason": "Reason: {reason}.",
  "ctx.inSum": "{label} ({n}-year total) {v}",
  "ctx.years": "Years: {list}",
  "ctx.tech": "Technical details",
  "ctx.techThresholds":
    "Interest coverage threshold {cov}: the lower bound of the highest rating in Damodaran's (January 2026) synthetic credit rating table for large companies. Equity / assets threshold {eta}: the 20th percentile across 694 firm-year observations of 130 non-financial companies, fiscal years 2016–2023. Payout threshold {dist}: the amount paid out exceeds current equity.",
  "ctx.netIncomeNotPositive": "3-year net income condition not met",
  "ctx.netIncomeUnknown": "3-year net income unknown; condition undetermined",
  "ctx.derived": "derived ({list})",
  "ctx.sicRange": "SIC 6000–6999",
  "ctx.sources": "Annual reports used",
  "overview.keyMetrics": "Key figures",
  "overview.toneTitle": "Text tone",
  "overview.mdnaTone": "MD&A net tone",
  "overview.riskTone": "Risk factors net tone",
  "overview.toneModel": "Model: {m}",
  "overview.riskTitle": "Risk factor changes",
  "overview.riskSince": "Compared with the prior 10-K",
  "overview.added": "Added",
  "overview.modified": "Modified",
  "overview.removed": "Removed",
  "overview.unchanged": "Unchanged",
  "overview.viewDetails": "View details",
  "overview.latestFilings": "Latest filings",
  "overview.allFilings": "All filings",
  "overview.noTone": "No text analysis yet.",
  "overview.noRisk": "There are no two 10-K reports to compare.",
  "overview.noRiskNotAnalyzed": "Risk sections have not been analyzed yet; run the text analysis.",
  "overview.noToneAnalyzed": "No MD&A or risk section was found in the processed filings.",
  "overview.noScore": "Score not computed: not enough component weight available.",
  "overview.noScoreNotAnalyzed": "No score yet: only financial data has been fetched for this company; text analysis has not been run.",
  "overview.toneScale": "−1 fully negative, +1 fully positive",
  "overview.bandsLabel": "Score bands",

  "fin.grewBy": "{label} rose {pct} over {n} years",
  "fin.fellBy": "{label} fell {pct} over {n} years",
  "fin.flat": "{label} was flat over {n} years",
  "fin.allTitle": "Revenue, net income and operating cash flow",
  "fin.seriesPicker": "Series shown",
  "fin.allSeries": "All three",
  "fin.seriesSub": "By fiscal year, USD. The hatched bar is trailing twelve months (TTM).",
  "fin.balanceTitle": "Liabilities are {pct} of assets",
  "fin.balanceSub": "Assets, liabilities and equity; period end, USD",
  "fin.ratiosTitle": "Financial ratios",
  "fin.ratiosLead": "Annual columns come from 10-K filings; the TTM column covers the trailing twelve months. Latest change is the difference between the last two columns; colour follows the ratio's favourable direction.",
  "fin.ratio": "Ratio",
  "fin.trend": "Trend",
  "fin.change": "Latest change",
  "fin.formula": "Formula",
  "fin.missing": "Not computed",
  "fin.qTitle": "Quarterly view",
  "fin.qLead": "Recent fiscal quarters. A quarter value is taken directly from the 10-Q or as the difference of year-to-date (YTD) values; Q4 is the 10-K annual value minus the nine-month YTD. Derived values are marked ⁺; the source and parts are in the tooltip.",
  "fin.qShow": "Show",
  "fin.qValue": "Value",
  "fin.qQoq": "vs previous quarter",
  "fin.qYoy": "vs same quarter last year",
  "fin.qHead": "Q{q} FY{y}",
  "fin.qDerived": "derived",
  "fin.qNoQoq": "Previous quarter value missing or zero; change not computed",
  "fin.qNoYoy": "Same quarter last year missing or zero; change not computed",
  "fin.qUnavailable": "No quarterly data",
  "fin.partYtdPrev": "Year-to-date through previous quarter",
  "fin.partReported": "Reported",
  "fin.note": "Note",
  "fin.higherBetter": "Higher is better",
  "fin.lowerBetter": "Lower is better",
  "fin.noData": "No financial data for this company.",
  "fin.derived": "Derived: {tags}",
  "fin.pp": "{v} pp",

  "risk.toneTitle": "Tone by section",
  "risk.toneHeadline": "Latest MD&A net tone {mdna}, risk factors {risk}",
  "risk.toneSub": "Sentence-level sentiment classification; model {m}",
  "risk.positive": "Positive",
  "risk.neutral": "Neutral",
  "risk.negative": "Negative",
  "risk.netTone": "Net tone",
  "risk.sentences": "{n} sentences",
  "risk.sentencesTitle": "Notable sentences",
  "risk.mostNegative": "Most negative",
  "risk.mostPositive": "Most positive",
  "risk.sectionPicker": "Choose section",
  "risk.changesTitle": "Changes in risk factors",
  "risk.changesBetween": "10-K reports dated {old} and {new} were compared; {n} paragraphs were unchanged.",
  "risk.all": "All",
  "risk.similarity": "Similarity {pct}",
  "risk.before": "Previous text",
  "risk.after": "New text",
  "risk.noChanges": "No two 10-K risk sections to compare",
  "risk.noChangesBody": "Change analysis needs at least two years of processed 10-K reports.",
  "risk.noSentiment": "No sentiment results.",
  "risk.prob": "probability {v}",
  "risk.filterLabel": "Change type",
  "risk.diffLegend": "Highlights show word-level differences.",
  "risk.noneOfType": "No changes of this type.",

  "ask.title": "Ask the filings",
  "ask.lead": "Answers come only from processed filings; every claim links to a numbered source.",
  "ask.placeholder": "For example: How did supply chain risks change?",
  "ask.send": "Send",
  "ask.inputLabel": "Your question",
  "ask.examples": "Example questions",
  "ask.ex1": "How did supply chain risks change?",
  "ask.ex2": "How does management explain revenue growth?",
  "ask.ex3": "Which risks were newly added?",
  "ask.thinking": "Searching the filings",
  "ask.sources": "Sources",
  "ask.extractiveNote": "LLM not configured; showing the most relevant excerpts.",
  "ask.notFoundNote": "No answer was generated because no citable information was found.",
  "ask.adviceNote": "No investment advice is given; only information from the filings is shown.",
  "ask.warningLabel": "Warning",
  "ask.notAnalyzedNote":
    "This company's filing text has not been processed yet, so questions cannot be answered. Use \"Run text analysis\" in the company header.",
  "ask.similarity": "Similarity {pct}",
  "ask.openEdgar": "Open in EDGAR",
  "ask.citation": "Source {n}",
  "ask.you": "You",
  "ask.assistant": "FinSight",
  "ask.latency": "{sec} s",
  "ask.tooLong": "Questions can be at most 500 characters.",
  "ask.error": "Could not get an answer",
  "ask.clear": "Clear conversation",
  "ask.showMore": "Show all",
  "ask.showLess": "Collapse",
  "ask.hint": "Press Enter to send, Shift+Enter for a new line.",

  "filings.title": "Filings",
  "filings.filterLabel": "Form type",
  "filings.all": "All",
  "filings.form": "Form",
  "filings.filed": "Filed",
  "filings.period": "Period",
  "filings.items": "8-K items",
  "filings.accession": "Accession no",
  "filings.analyzed": "Analysis",
  "filings.processed": "Processed",
  "filings.link": "Link",
  "filings.empty": "No filings match this filter.",
  "filings.count": "{n} filings",

  "compare.title": "Compare companies",
  "compare.lead": "Choose 2–4 analyzed companies. The best value for each ratio is highlighted according to its direction.",
  "compare.selected": "Selected companies",
  "compare.add": "Add company",
  "compare.remove": "Remove {t} from comparison",
  "compare.needTwo": "Choose at least two companies to compare",
  "compare.needTwoBody": "Add companies from the list below or with the search box.",
  "compare.max": "You can select up to 4 companies.",
  "compare.quickAdd": "Analyzed companies",
  "compare.ratios": "Ratios, latest period",
  "compare.best": "Best",
  "compare.chartTitle": "{label}: best value {ticker}",
  "compare.chartPick": "Ratio compared",
  "compare.scores": "Scores",

  "common.source": "Source",
  "common.period": "Period",
  "common.edgar": "EDGAR",
  "common.openEdgar": "Open {form} filing in EDGAR",
  "common.yoy": "Year over year",
  "common.close": "Close",
  "common.cancel": "Cancel",
  "common.info": "Info",

  // Stage 4 design and TTM/freshness strings
  "tab.ratios": "Ratios",
  "tab.tone": "Text tone",
  "home.lead": "FinSight AI extracts statements, ratios, risk and tone changes from a US company's 10-K, 10-Q and 8-K filings with the SEC, explains its score component by component and answers questions with quotations.",
  "home.colCompany": "Company",
  "home.colSector": "Sector",
  "home.colScore": "Score",
  "home.colBasis": "Basis",
  "home.colLastFiling": "Latest periodic report (10-K/10-Q)",
  "home.colLastFilingLegacy": "Last filing",
  "home.noScore": "No score",
  "home.noScoreHint": "Analyzed, but no total score was produced (not enough component weight available).",
  "home.noScoreStored": "No score is stored for this company.",
  "home.colText": "Text analysis",
  "home.textYes": "Done",
  "home.textNo": "Not run",
  "basis.ttm": "TTM",
  "basis.annual": "Annual",
  "basis.ttmLong": "Trailing twelve months (TTM)",
  "basis.annualLong": "Fiscal year (10-K)",
  "basis.balance": "Balance sheet",
  "score.basisLabel": "Score basis",
  "score.filing": "Filing",
  "score.filed": "Filed",
  "score.dataThrough": "Data through",
  "score.method": "Method version",
  "score.weights": "Weights version",
  "score.ttmExplain": "TTM: latest 10-K annual value + current year-to-date − prior year-to-date.",
  "score.annualExplain": "No 10-Q after the latest 10-K; the score uses annual values.",
  "score.scaleLabel": "Score scale 0–100; band thresholds 45, 60 and 75",
  "fresh.newFiling": "New filing published: {list}",
  "fresh.newFilings": "New filings published: {list}",
  "fresh.analyzedThrough": "The analysis shown runs through {form} ({date}).",
  "fresh.update": "Update",
  "fresh.updateHint": "Only the new filings are fetched and analyzed.",
  "fresh.updating": "Analyzing new filings",
  "fresh.current": "No new 10-K/10-Q",
  "fresh.currentNote": "No 10-K/10-Q newer than the latest analyzed 10-K/10-Q. 8-Ks do not affect the score.",
  "fresh.xbrlPending": "Waiting for latest 10-Q data",
  "fresh.checking": "Checking SEC",
  "fresh.unknown": "SEC check failed",
  "fresh.stale": "New filing available",
  "fresh.label": "SEC status",
  "fresh.checkedAt": "Checked {time}",
  "fresh.secLatest": "Latest at SEC",
  "fresh.analyzedLatest": "Latest analyzed",
  "fresh.retry": "Check again",
  "company.lastAnalysis": "Last analysis",
  "company.facts": "Company facts",
  "overview.contribTitle": "How the score is built",
  "overview.contribLead": "Each component scores 0–100; its contribution is proportional to its weight. The weight of a component that cannot be computed is redistributed.",
  "overview.colComponent": "Component",
  "overview.colWeight": "Weight",
  "overview.colScore": "Points",
  "overview.colContrib": "Contribution",
  "overview.colLost": "Points lost",
  "overview.colWeightHint": "Weight share: component weight / total weight ({total})",
  "overview.lostHint": "Points lost = weight share × (100 − points), with the weight of components that could not be computed redistributed to the rest.",
  "overview.maxLoss": "most",
  "overview.lostRedistributed": "Points lost are relative to the weight of the components that could be computed; the missing component's weight was redistributed.",
  "overview.maxLossNote": "Component losing the most points: {c} ({p} points).",
  "overview.total": "Total",
  "overview.showCalc": "Calculation",
  "overview.indicator": "Indicator",
  "overview.anatomyLabel": "Points earned and lost by component",
  "overview.colItem": "Item",
  "overview.colValue": "Value",
  "overview.colChange": "Change",
  "overview.colSource": "Source",
  "overview.statementLead": "Flow items are trailing twelve months (TTM), balance items are at the latest quarter end; change is year over year.",
  "overview.sourceHint": "Every figure with a dotted underline has a source: hover over it or reach it with Tab.",
  "fin.statementTitle": "Financial statement items",
  "fin.statementLead": "Annual columns come from 10-K filings; the last column uses the latest 10-Q (TTM for flow items, quarter end for balance items).",
  "fin.groupIncome": "Income statement",
  "fin.groupCash": "Cash flow",
  "fin.groupBalance": "Balance sheet",
  "fin.partAnnual": "Annual (10-K)",
  "fin.partYtd": "Year to date",
  "fin.partYtdPrior": "Prior year to date",
  "fin.ttmFormula": "TTM = annual + year to date − prior year to date",
  "fin.qFormulaQ4": "Q4 = 10-K annual value − year to date through the previous quarter (nine months)",
  "fin.qFormulaYtd": "Quarter = year to date through this quarter − year to date through the previous quarter",
  "fin.qRestated": "The value was later restated; the value from the latest filing is used.",
  "fin.qOriginal": "originally reported {v}",
  "fin.liabFormula": "Total liabilities = (liabilities + equity total) − equity",
  "fin.grossFormula": "Gross profit = revenue − cost of revenue",
  "fin.compLse": "Total liabilities and equity",
  "fin.compEquity": "Total equity (incl. noncontrolling interests)",
  "fin.compOther": "Component",
  "fin.tag": "XBRL",
  "fin.formulaLine": "{f}",
  "compare.score": "Score",
  "compare.period": "Period",
  "compare.scoreNotes": "Before comparing scores",
  "risk.summaryTitle": "Risk factors versus the previous 10-K",
  "ask.question": "Question",
  "ask.answer": "Answer",
  "ask.examplesLead": "Ask about topics covered in the filings; every claim in the answer links to a numbered quotation.",
  "state.crashTitle": "This page could not be opened",
  "state.crashBody": "The address may be malformed or the page met unexpected data. Try again from the home page.",
  "state.title429": "Request limit reached",
  "state.title503": "Server is busy",
  "state.title403": "Request blocked by a security check",
  "state.hint429": "Try again in about {sec} s.",
  "state.hint429NoTime": "Wait a few seconds and try again.",
  "state.hint503": "The database is busy with another operation; try again in about {sec} s.",
  "state.hint503NoTime": "The database is busy with another operation; try again shortly.",
  "state.hint403": "Open the interface from the API's own address (e.g. http://127.0.0.1:8000); requests from other sites are refused.",
  "ingest.retryIn": "Try again ({sec})",

  "dates.label": "Score dates",
  "dates.period": "Financial period",
  "dates.periodSource": "source {form}, filed {date}",
  "dates.computed": "Computed",
  "dates.secLatest": "Latest periodic report at SEC",
  "dates.no8k": "8-Ks do not affect the score.",
  "val.title": "How was this score tested?",
  "val.toggle": "Technical details",
  "val.notApplies": "Does not apply to this score",
  "val.notAppliesLead": "The results below do not apply to this score; they are shown for information only.",
  "val.tableCaption": "Historical test results: AUC and comparison with ROA",
  "val.colOutcome": "Outcome",
  "val.colAuc": "AUC (95% CI)",
  "val.colEvents": "Event observations",
  "val.colRoa": "Versus profitability alone (ROA)",
  "val.events": "{fy} firm-years, {c} companies",
  "val.delta": "ΔAUC {d} ({lo} – {hi})",
  "val.verdict.better": "Better than ROA",
  "val.verdict.worse": "Worse than ROA",
  "val.verdict.not_distinguishable": "Not distinguishable from ROA",
  "val.outcome.loss_next_year": "Loss in the next year",
  "val.outcome.profit_to_loss": "Switch from profit to loss",
  "val.outcome.bankruptcy_24m": "Bankruptcy within 24 months",
  "val.sample": "Sample: {companies} companies, {fy} firm-years, {period}.",
  "val.tested": "Tested definition: {d}.",
  "val.aucNote": "An AUC of 0.5 is random and 1 is perfect discrimination. The ROA comparison subtracts ROA's AUC from the score's; if the interval contains 0, the difference cannot be distinguished.",
  "tv.title": "Textual risk view — not part of the score",
  "tv.tone": "Tone of the report language",
  "tv.riskChange": "Change in the risk section",
  "tv.paragraphs": "Paragraphs: new section {n}, old section {m}.",
  "tv.similarity": "Section similarity",
  "tv.similarityNote": "From 0 to 1; a value near 1 means the text stayed largely the same. It does not show the direction of risk.",
  "tv.fallbackModel": "Tone was measured with a fallback lexicon model ({m}) instead of FinBERT; it is a coarser measurement.",
  "tv.notValidated": "Text indicators were not tested against financial outcomes.",
  "tv.noTone": "No tone measurement.",
  "tv.unavailableTitle": "No textual risk view",
  "val.sampleLimits": "Sample limits: {note}",
  "val.coinWorse": "A coin toss would score 50; this result is worse than chance.",
  "val.cite": "Source: FinSight AI retrospective validation study (annual test 2 December 2026, quarterly test 4 December 2026).",
  "val.citeAnnual": "Source: FinSight AI retrospective validation study (annual test 2 December 2026).",
  "tv.comparedLine": "Filings compared: {of} filed {old} and {nf} filed {new}.",
  "tv.mixCaption1": "New risk section: {n} paragraph",
  "val.lead": "The score was tested on historical data: for {companies} SEC filers over {period}, it was computed each year using only the data available at that time, and what happened to those companies afterwards was then observed. For each question below, the results show how well the score separated companies that later ran into trouble from those that did not.",
  "val.plain.loss_next_year": "When a company that posted a loss the following year was paired at random with one that did not, the score gave the higher rating to the company without a loss in about {n} out of 100 pairs.",
  "val.plain.profit_to_loss": "When a company that swung from profit to loss was paired at random with one that stayed profitable, the score gave the higher rating to the one that stayed profitable in about {n} out of 100 pairs.",
  "val.plain.bankruptcy_24m": "When a company that went bankrupt within 24 months was paired at random with one that did not, the score gave the higher rating to the company that did not go bankrupt in about {n} out of 100 pairs.",
  "val.plain.other": "When a company with the outcome “{label}” was paired at random with one without it, the score gave the higher rating to the latter in about {n} out of 100 pairs.",
  "val.range": "The true figure most likely lies between {lo} and {hi}.",
  "val.coin": "A coin toss would score 50.",
  "val.chance": "coin toss",
  "val.perfect": "perfect",
  "val.scaleAria": "Scale from 50 (coin toss) to 100 (perfect). Score: about {n}; most likely between {lo} and {hi}.",
  "val.roa.worse": "On this question, looking only at profitability (return on assets) did better than the score.",
  "val.roa.not_distinguishable": "No meaningful difference was found between the score and looking only at profitability (return on assets).",
  "val.roa.better": "The score did better than looking only at profitability (return on assets).",
  "val.small.loss_next_year": "This result rests on loss years at only {c} companies ({fy} firm-year observations); it is not conclusive.",
  "val.small.profit_to_loss": "This result rests on profit-to-loss switches at only {c} companies ({fy} firm-year observations); it is not conclusive.",
  "val.small.bankruptcy_24m": "This result rests on the bankruptcies of only {c} companies ({fy} firm-year observations); it is not conclusive.",
  "val.small.other": "This result rests on events at only {c} companies ({fy} firm-year observations); it is not conclusive.",
  "val.ttm": "The results above come from the test on annual data. The score was also tested on trailing-twelve-month data and performed no worse than the annual score.",
  "val.meaningTitle": "What this does not mean:",
  "val.meaning": "These results describe the past. The score is not a forecast and is not investment advice.",
  "tv.sum.sim.high": "Taken as a whole, the text of the risk section is largely similar to the previous annual report (similarity {s}).",
  "tv.sum.sim.partial": "Taken as a whole, the text of the risk section has partly changed from the previous annual report (similarity {s}).",
  "tv.sum.sim.low": "Taken as a whole, the text of the risk section has largely changed from the previous annual report (similarity {s}).",
  "tv.sum.simNull": "The risk section was compared with the previous annual report; the similarity of the text as a whole could not be computed.",
  "tv.sum.counts": "Paragraph by paragraph: {a} added, {m} modified, {r} removed.",
  "tv.sum.toneBoth": "Management's discussion (MD&A) is written in {m} language, and the risk factors section in {r} language.",
  "tv.sum.toneMdna": "Management's discussion (MD&A) is written in {m} language.",
  "tv.sum.toneRisk": "The risk factors section is written in {r} language.",
  "tv.sum.riskNature": "Risk sections are written in negative language by nature; this alone does not indicate higher risk.",
  "tv.band.neutral": "neutral",
  "tv.band.mildPos": "mildly positive",
  "tv.band.mildNeg": "mildly negative",
  "tv.band.markedPos": "markedly positive",
  "tv.band.markedNeg": "markedly negative",
  "tv.toneLink": "See the Text tone tab for details",
  "tv.riskLink": "See which paragraphs were added in the Risk changes tab",
  "tv.mixCaption": "New risk section: {n} paragraphs",
  "tv.mixAria": "Composition of the new risk section, {n} in total: {list}.",
  "tv.removedNote": "Paragraphs removed from the old section: {r} (of {m}).",
  "tv.srcToggle": "Source and method",
  "tv.model": "Tone model",
  "tv.scale": "Scale",
  "tv.bands": "Verbal bands",
  "tv.toneBandsNote": "Neutral if the absolute value is below 0.05; mild from 0.05 to 0.20; marked above 0.20. The bands are descriptive and carry no good or bad meaning.",
  "tv.simBandsNote": "0.8 or above: largely similar; 0.5 to 0.8: partly changed; below 0.5: largely changed. The bands do not show the direction of risk.",
  "tv.compared": "Filings compared",
  "tv.paragraphsTerm": "Paragraphs",
  "ask.searchedLabel": "Search scope",
  "ask.searchedSections": "Searched sections",
  "ask.searchedDocs": "Searched filings",
  "ask.searchedMore": "+{n} more filings",
  "ask.searchedChunks": "the {k} passages closest to the question out of {n}",
  "ask.absenceNote":
    "Statements in this answer that something was “not found” or “not mentioned” apply only to the passages closest to the question in the searched sections. They do not mean the information is absent from other parts of the filing.",
  "ingest.stagesLabel": "Analysis stages",
  "ingest.stage.sec_fetch": "SEC data",
  "ingest.stage.financials": "Financials",
  "ingest.stage.documents": "Filings",
  "ingest.stage.text_analysis": "Text analysis",
  "ingest.stage.risk": "Risk comparison",
  "ingest.stage.score": "Score",
  "ingest.stage.done": "Complete",
  "ingest.stageSkipped": "skipped",
  "ingest.stageStateDone": "done",
  "ingest.stageStateCurrent": "in progress",
  "ingest.stageStateError": "error",
  "ingest.stageStatePending": "pending",
};

const DICTS: Record<Lang, Record<MsgKey, string>> = { tr, en };

export type Vars = Record<string, string | number>;

export function translate(lang: Lang, key: MsgKey, vars?: Vars): string {
  const template = DICTS[lang][key] ?? tr[key];
  if (!vars) return template;
  return template.replace(/\{(\w+)\}/g, (_m: string, name: string) =>
    name in vars ? String(vars[name]) : `{${name}}`,
  );
}

export type TFunc = (key: MsgKey, vars?: Vars) => string;

export interface I18nValue {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: TFunc;
}

export const I18nContext = createContext<I18nValue>({
  lang: "tr",
  setLang: () => undefined,
  t: (key, vars) => translate("tr", key, vars),
});

export function useI18n(): I18nValue {
  return useContext(I18nContext);
}

// ---- Sunucu etiketlerinin İngilizce karşılıkları (anahtar bazında) ----
const METRIC_EN: Record<string, string> = {
  revenue: "Revenue",
  cost_of_revenue: "Cost of revenue",
  gross_profit: "Gross profit",
  operating_income: "Operating income",
  net_income: "Net income",
  operating_cash_flow: "Operating cash flow",
  capex: "Capital expenditures",
  total_assets: "Total assets",
  current_assets: "Current assets",
  current_liabilities: "Current liabilities",
  total_liabilities: "Total liabilities",
  stockholders_equity: "Stockholders' equity",
};

// Oran girdilerinde (inputs) yalnızca anahtar geldiği için Türkçe etiketler de tutulur.
const METRIC_TR: Record<string, string> = {
  revenue: "Gelir",
  cost_of_revenue: "Satışların maliyeti",
  gross_profit: "Brüt kâr",
  operating_income: "Faaliyet kârı",
  net_income: "Net kâr",
  operating_cash_flow: "İşletme nakit akışı",
  capex: "Yatırım harcamaları",
  total_assets: "Toplam varlıklar",
  current_assets: "Dönen varlıklar",
  current_liabilities: "Kısa vadeli yükümlülükler",
  total_liabilities: "Toplam yükümlülükler",
  stockholders_equity: "Özkaynak",
};

const RATIO_EN: Record<string, string> = {
  gross_margin: "Gross margin",
  operating_margin: "Operating margin",
  net_margin: "Net margin",
  roa: "Return on assets (ROA)",
  roe: "Return on equity (ROE)",
  current_ratio: "Current ratio",
  debt_to_equity: "Liabilities to equity",
  liabilities_to_assets: "Liabilities to assets",
  ocf_to_net_income: "Cash flow quality",
  fcf_margin: "Free cash flow margin",
};

const COMPONENT_EN: Record<string, string> = {
  profitability: "Profitability",
  leverage: "Leverage and debt",
  liquidity: "Liquidity",
  cash_quality: "Cash flow quality",
  growth: "Growth",
  text_tone: "Text tone",
  risk_change: "Risk change",
};

const BAND_EN: Record<string, string> = {
  "Güçlü": "Strong",
  Dengeli: "Balanced",
  "İzlenmeli": "Watch",
  "Zayıf": "Weak",
};

const SECTION_EN: Record<string, string> = {
  "1A": "Risk Factors",
  "7": "Management's Discussion (MD&A)",
  "2": "Management's Discussion (MD&A)",
};

export function metricLabel(lang: Lang, key: string, fallback: string): string {
  if (lang === "en") return METRIC_EN[key] ?? fallback;
  return fallback === key ? (METRIC_TR[key] ?? fallback) : fallback;
}
export function ratioLabel(lang: Lang, key: string, fallback: string): string {
  return lang === "en" ? (RATIO_EN[key] ?? fallback) : fallback;
}
export function componentLabel(lang: Lang, key: string, fallback: string): string {
  return lang === "en" ? (COMPONENT_EN[key] ?? fallback) : fallback;
}
export function bandLabel(lang: Lang, band: string | null | undefined): string {
  if (!band) return "—";
  return lang === "en" ? (BAND_EN[band] ?? band) : band;
}
export function sectionLabel(lang: Lang, code: string, fallback: string): string {
  return lang === "en" ? (SECTION_EN[code] ?? fallback) : fallback;
}

/**
 * v1.13: "Aranan bölümler" satırı için kısa bölüm adı. Item 7 (10-K) ve Item 2 (10-Q) MD&A'dır
 * ve tek "MD&A" olarak gösterilir; diğerleri `sectionLabel` ile.
 */
export function sectionShortLabel(lang: Lang, code: string, fallback: string | null): string {
  if (code === "7" || code === "2") return "MD&A";
  if (code === "1A") return lang === "en" ? "Risk Factors" : "Risk Faktörleri";
  // Başlık yoksa (bilinmeyen kod, başlıksız parça) kod gösterilir.
  return sectionLabel(lang, code, fallback ?? `Item ${code}`);
}

// ---- Oran formülleri (sunucu RATIO_DEFS.formula Türkçe; anahtar bazında EN karşılık) ----
const RATIO_FORMULA_EN: Record<string, string> = {
  gross_margin: "Gross profit / Revenue",
  operating_margin: "Operating income / Revenue",
  net_margin: "Net income / Revenue",
  roa: "Net income / Average total assets",
  roe: "Net income / Average stockholders' equity",
  current_ratio: "Current assets / Current liabilities",
  debt_to_equity: "Total liabilities / Stockholders' equity",
  liabilities_to_assets: "Total liabilities / Total assets",
  ocf_to_net_income: "Operating cash flow / Net income",
  fcf_margin: "(Operating cash flow \u2212 Capital expenditures) / Revenue",
};

export function ratioFormula(lang: Lang, key: string, fallback: string): string {
  return lang === "en" ? (RATIO_FORMULA_EN[key] ?? fallback) : fallback;
}

// ---- Form 8-K madde başlıkları (SEC Form 8-K resmi başlıkları; uzunlar kısaltılmıştır) ----
const ITEM_8K_EN: Record<string, string> = {
  "1.01": "Entry into a Material Definitive Agreement",
  "1.02": "Termination of a Material Definitive Agreement",
  "1.03": "Bankruptcy or Receivership",
  "1.04": "Mine Safety \u2013 Reporting of Shutdowns and Patterns of Violations",
  "1.05": "Material Cybersecurity Incidents",
  "2.01": "Completion of Acquisition or Disposition of Assets",
  "2.02": "Results of Operations and Financial Condition",
  "2.03": "Creation of a Direct Financial Obligation",
  "2.04": "Triggering Events That Accelerate or Increase a Direct Financial Obligation",
  "2.05": "Costs Associated with Exit or Disposal Activities",
  "2.06": "Material Impairments",
  "3.01": "Notice of Delisting or Failure to Satisfy a Continued Listing Rule",
  "3.02": "Unregistered Sales of Equity Securities",
  "3.03": "Material Modification to Rights of Security Holders",
  "4.01": "Changes in Registrant's Certifying Accountant",
  "4.02": "Non-Reliance on Previously Issued Financial Statements",
  "5.01": "Changes in Control of Registrant",
  "5.02": "Departure or Election of Directors or Certain Officers",
  "5.03": "Amendments to Articles of Incorporation or Bylaws; Change in Fiscal Year",
  "5.04": "Temporary Suspension of Trading Under Employee Benefit Plans",
  "5.05": "Amendments to the Code of Ethics, or Waiver of a Provision",
  "5.06": "Change in Shell Company Status",
  "5.07": "Submission of Matters to a Vote of Security Holders",
  "5.08": "Shareholder Director Nominations",
  "6.01": "ABS Informational and Computational Material",
  "6.02": "Change of Servicer or Trustee",
  "6.03": "Change in Credit Enhancement or Other External Support",
  "6.04": "Failure to Make a Required Distribution",
  "6.05": "Securities Act Updating Disclosure",
  "7.01": "Regulation FD Disclosure",
  "8.01": "Other Events",
  "9.01": "Financial Statements and Exhibits",
};

/** 8-K madde etiketi. Bilinmeyen kodda sunucu "Madde X" yollar; EN'de "Item X" yazılır. */
export function filingItemLabel(lang: Lang, code: string, fallback: string | undefined): string {
  const fb = fallback ?? "";
  if (lang !== "en") return fb;
  const known = ITEM_8K_EN[code.trim()];
  if (known) return known;
  if (!fb || /^Madde\s/.test(fb)) return `Item ${code.trim()}`;
  return fb;
}

// ---- Skor güvenilirliği uyarıları (FR-11, NFR-06; api-contract v1.9 evidence anahtarları) ----
function evNum(ev: Record<string, unknown> | null | undefined, key: string): number | null {
  const v = ev?.[key];
  return typeof v === "number" && Number.isFinite(v) ? v : null;
}
function evStr(ev: Record<string, unknown> | null | undefined, key: string): string | null {
  const v = ev?.[key];
  return typeof v === "string" && v ? v : null;
}

/**
 * Uyarı metni. TR'de ve bilinmeyen kodda sunucu metni aynen döner. EN metindeki sayılar
 * yalnızca evidence'tan okunur; sayı yoksa anlamı koruyan sayısız cümle kullanılır.
 */
export function caveatMessage(
  lang: Lang,
  caveat: { code: string; evidence?: Record<string, unknown> | null },
  fallback: string,
): string {
  if (lang !== "en") return fallback;
  const ev = caveat.evidence;
  switch (caveat.code) {
    case "financial_sector":
      return (
        "The company is in the finance, insurance or real estate sector (SIC 6000\u20136799); the scoring " +
        "method was not designed for such entities (the current ratio and leverage measures do not carry the same meaning)."
      );
    case "low_coverage": {
      const cov = evNum(ev, "coverage");
      return (
        "The score was computed with missing components" +
        (cov !== null ? ` (weight used: ${fmtPercent(cov)})` : "") +
        "; the weight of the missing components was redistributed to the remaining ones."
      );
    }
    case "negative_equity_profitable":
      return (
        "Stockholders' equity is negative or zero, yet the company is profitable and operating cash flow is positive. " +
        "The leverage component scored 0 points by rule; this may reflect accumulated share buybacks or dividends rather than weakness."
      );
    case "nonoperating_gain": {
      const nm = evNum(ev, "net_margin");
      const om = evNum(ev, "operating_margin");
      return nm !== null && om !== null
        ? `Net margin (${fmtPercent(nm)}) clearly exceeds operating margin (${fmtPercent(om)}); a non-operating or one-time gain may be overstating profitability.`
        : "Net margin clearly exceeds operating margin; a non-operating or one-time gain may be overstating profitability.";
    }
    case "nonoperating_loss": {
      const nm = evNum(ev, "net_margin");
      const om = evNum(ev, "operating_margin");
      return nm !== null && om !== null
        ? `Operating margin (${fmtPercent(om)}) is well above net margin (${fmtPercent(nm)}); unusual expenses, impairments or tax effects may have reduced net income.`
        : "Operating margin is well above net margin; unusual expenses, impairments or tax effects may have reduced net income.";
    }
    case "high_accruals": {
      const ar = evNum(ev, "accrual_ratio");
      return (
        "Net income exceeds operating cash flow" +
        (ar !== null ? ` by ${fmtPercent(ar)} of total assets` : "") +
        " (high accrual ratio); a large share of earnings is not converting into cash (Sloan, 1996)."
      );
    }
    case "small_revenue_base":
      return "Revenue is below USD 100 million; on a small base, percentage changes and margins can be volatile.";
    case "large_asset_change": {
      const ch = evNum(ev, "change");
      return (
        (ch !== null ? `Total assets changed by ${fmtSignedPercent(ch)} in one year` : "Total assets changed sharply in one year") +
        "; this may reflect rapid growth, a merger / acquisition or a divestiture, so ratios and growth may not be directly comparable with the prior period."
      );
    }
    case "fallback_tone_model": {
      const model = evStr(ev, "tone_model");
      return (
        "Text tone was measured with a fallback lexicon model" +
        (model ? ` (${model})` : "") +
        " instead of FinBERT; the tone component is a coarser measurement."
      );
    }
    case "restated_data":
      return (
        "Some items used by the score were later restated; the most recently reported value was used and the " +
        "originally reported value is shown in the evidence."
      );
    case "capital_return_low_equity":
      // v1.16, ön kayıt §4 mesajının karşılığı (sayı içermez).
      return (
        "Low equity may stem from share buybacks and dividend payments. Because interest coverage is high, " +
        "the leverage indicators may not signal difficulty in servicing debt in this case."
      );
    case "near_band_edge": {
      const total = evNum(ev, "total");
      const edge = evNum(ev, "edge");
      const dist = evNum(ev, "distance");
      return total !== null && edge !== null && dist !== null
        ? `The total score (${fmtNumber(total, 1)}) is ${fmtNumber(dist, 1)} points from the ${fmtNumber(edge, 0)} band edge; a small change in weights or thresholds could change the band.`
        : "The total score is close to a band edge; a small change in weights or thresholds could change the band.";
    }
    default:
      return fallback;
  }
}

// ---- Güvenilirlik "unavailable" nedenleri (sunucuda sabit küme: reliability.REASON_*) ----
const RELIABILITY_REASON_EN: Record<string, string> = {
  "Toplam skor üretilmediği için (kullanılabilen ağırlık 50'nin altında) güvenilirlik ölçülemedi.":
    "Reliability could not be measured because no total score was produced (usable weight is below 50).",
  "Bu skor güvenilirlik ölçümünden (v1.9) önce kaydedildi. Şirketi yeniden analiz edin veya sunucuda `python -m finsight.reliability TICKER` çalıştırın.":
    "This score was saved before reliability measurement (v1.9) existed. Re-analyze the company or run `python -m finsight.reliability TICKER` on the server.",
  "Skor yok; güvenilirlik ölçülemedi.": "No score; reliability could not be measured.",
};

export function reliabilityReason(lang: Lang, reason: string): string {
  return lang === "en" ? (RELIABILITY_REASON_EN[reason] ?? reason) : reason;
}

// ---- Sunucu neden / not metinleri (NFR-11) ----
// Sunucu (ratios.py, xbrl.py, views.py, scoring.py) reason / note alanlarını Türkçe yollar;
// API sözleşmesi değişmez, çeviri arayüzde yapılır. Sabitlerin buradaki Türkçe metni sunucuyla
// birebir aynı tutulur (backend/tests/test_i18n_server_texts.py denetler). TR'de ve
// tanınmayan metinde sunucu metni aynen döner; EN metindeki sayılar yalnızca sunucu metninden
// veya yanıt alanlarından okunur, hiçbir sayı uydurulmaz.
const SERVER_TEXT_EN: Record<string, string> = {
  // ratios.py
  "payda sıfır": "denominator is zero",
  "özkaynak negatif veya sıfır; oran anlamlı değil": "stockholders' equity is negative or zero; ratio not meaningful",
  "net kâr sıfır veya negatif; oran anlamlı değil": "net income is zero or negative; ratio not meaningful",
  "gelir negatif; marj oranı anlamlı değil": "revenue is negative; margin ratio not meaningful",
  "ortalama yerine dönem sonu değeri": "period-end value used instead of the average",
  "önceki dönem özkaynağı negatif; ortalama yerine dönem sonu değeri":
    "prior-period stockholders' equity is negative; period-end value used instead of the average",
  // xbrl.py (TTM)
  "Gelir ve net kâr için TTM hesaplanamadı; yalnızca bilanço kalemleri son 10-Q'ya geçtiği için dayanak yıllık kaldı":
    "TTM could not be computed for revenue and net income; only balance sheet items moved to the latest 10-Q, so the basis remained annual",
  "yıllık değer (A) yok": "no annual value (A)",
  "mali yıl başından bugüne (YTD) değeri yok": "no fiscal year-to-date (YTD) value",
  "önceki yılın aynı YTD dönemi yok": "no matching YTD period in the prior year",
  "10-Q bilanço değeri yok": "no 10-Q balance sheet value",
  "yıllık veri yok": "no annual data",
  // v1.16 sermaye yapısı bağlam göstergeleri (reliability.context.indicators[].reason). Türkçe
  // metinler sözleşme ve ön kayıttaki ifadelerdir; backend sabitleriyle birebir tutulur.
  "yeni kalemler için veriler yeniden çekilmeli": "the data must be fetched again for the new items",
  "faiz gideri yok veya raporlanmadı": "no interest expense, or it was not reported",
  "finansal sektörde değerlendirilmez": "not evaluated in the financial sector",
  "toplam varlık sıfır veya negatif; oran anlamlı değil": "total assets are zero or negative; ratio not meaningful",
  "sektör kodu (SIC) yok": "no industry code (SIC)",
  "son 10-K'dan sonra yayımlanmış 10-Q verisi yok": "no 10-Q data published after the latest 10-K",
  "TTM parçaları eksik": "TTM components are missing",
  // xbrl.py (çeyreklik)
  "bu kalem için XBRL verisi yok": "no XBRL data for this item",
  "önceki çeyrek sonundaki mali yıl başından bugüne (YTD) değer yok; çeyrek değeri türetilemedi":
    "no fiscal year-to-date (YTD) value at the end of the previous quarter; the quarterly value could not be derived",
  "önceki çeyrek eksik (iki çeyreklik boşluk); çeyrek değeri türetilemedi":
    "previous quarter is missing (two-quarter gap); the quarterly value could not be derived",
  "bu çeyrek için değer yok": "no value for this quarter",
  "bu çeyrek sonu için bilanço değeri yok": "no balance sheet value for this quarter end",
  "Çeyreklik veri bulunamadı (10-Q / 10-K çeyrek değerleri yok).":
    "No quarterly data found (no 10-Q / 10-K quarterly values).",
  "parçalar farklı ölçüde yeniden düzenlenmiş (veya yalnızca biri düzenlenmiş); fark iki ayrı tanımı karıştıracağı için çeyrek değeri türetilmedi":
    "the components were restated to different extents (or only one was restated); the difference would mix two definitions, so the quarterly value was not derived",
  // views.py
  "Çeyreklik veri henüz çekilmedi; şirketi güncelleyin (veri çekme çeyreklik seriyi de hesaplar).":
    "Quarterly data has not been fetched yet; refresh the company (fetching also computes the quarterly series).",
  "veri yok": "no data",
  // scoring.py
  "TTM büyümesi hesaplanamadı; yıllık YoY kullanıldı": "TTM growth could not be computed; annual YoY used",
  "Bu şirket finans, sigorta veya gayrimenkul sektöründe (SIC 6000–6799). Skor genel sanayi şirketleri için tasarlandı: bu kuruluşlarda dönen varlık / kısa vadeli yükümlülük ayrımı ve kaldıraç ölçütleri aynı anlamı taşımaz. Skor bilgi amaçlı hesaplandı; yorumlanırken dikkat edilmeli.":
    "This company is in the finance, insurance or real estate sector (SIC 6000–6799). The score was designed for general industrial companies: for these entities the current asset / current liability split and leverage measures do not carry the same meaning. The score is computed for information only and should be interpreted with care.",
  // v1.12 öncesi (v2.x, metin bileşenli) kayıtlı skorlarda görünür; sunucu artık üretmez.
  "MD&A tonu yok": "no MD&A tone",
  "risk bölümü tonu yok": "no Risk Factors tone",
  "karşılaştırılacak iki 10-K yok": "no two 10-Ks to compare",
  "önceki yıl net kârı sıfır veya negatif; büyüme anlamlı değil":
    "prior-year net income is zero or negative; growth not meaningful",
  "faaliyetlerden nakit akışı pozitif": "operating cash flow is positive",
  "faaliyetlerden nakit akışı pozitif değil": "operating cash flow is not positive",
  // reliability.py NOTE_INTERVAL_DISCLAIMER (v1.12; açıklamanın ilk cümlesi)
  "Bu aralık istatistiksel güven aralığı değildir: yalnızca ağırlık ve eşik seçiminin skora etkisini ölçer; veri hatasını, sektör farkını ve geleceği öngörme gücünü kapsamaz.":
    "This range is not a statistical confidence interval: it only measures the effect of the choice of weights and thresholds on the score; it does not cover data errors, sector differences or predictive power.",
  // text_view.py (v1.12)
  "Metin göstergeleri skora dahil değildir. Rapor dilini betimler; riskin arttığını veya azaldığını tek başına göstermez.":
    "Text indicators are not part of the score. They describe the report language; on their own they do not show that risk increased or decreased.",
  "Metin analizi yok: MD&A veya risk bölümü tonu ve risk karşılaştırması bulunamadı.":
    "No text analysis: no MD&A or risk section tone and no risk comparison was found.",
  // validation_summary.py (v1.12)
  "Finansal bileşenler; yıllık dayanak; yöntem v2.1-2026-12-ttm":
    "Financial components; annual basis; method v2.1-2026-12-ttm",
  "Finansal bileşenler; tablodaki sonuçlar yıllık dayanakla (yöntem v2.1-2026-12-ttm); TTM dayanağı ayrı bir çeyreklik testte doğrulandı (yöntem v3-2026-12-ttm)":
    "Financial components; the results in the table use the annual basis (method v2.1-2026-12-ttm); the TTM basis was confirmed in a separate quarterly test (method v3-2026-12-ttm)",
  "150 şirket rastgele seçildi, 149'unun gözlemi var; finans sektörü hariç; mikro ölçekli şirket ağırlıklı.":
    "150 companies were selected at random, 149 of which have observations; financial sector excluded; mostly micro-cap companies.",
  "Skor sonraki yıl zararı ve iflası rastgeleden belirgin biçimde iyi ayırt ediyor. Sonraki yıl zararında tek başına ROA'dan zayıf; kârdan zarara geçiş ve iflasta ROA'dan ayırt edilemiyor (iflas sonucu 16 şirketteki 27 olaya dayanıyor).":
    "The score separates next-year losses and bankruptcy clearly better than chance. For next-year losses it is weaker than ROA alone; for the switch from profit to loss and for bankruptcy it cannot be distinguished from ROA (the bankruptcy result rests on 27 events at 16 companies).",
  "Tarihsel test finans, sigorta ve gayrimenkul şirketlerini (SIC 6000–6799) kapsamadı; sonuçlar bu şirkete uygulanmaz.":
    "The historical test did not cover finance, insurance and real estate companies (SIC 6000–6799); the results do not apply to this company.",
  "Test yıllık 10-K verileriyle yapıldı; bu skor TTM dayanaklı ve TTM ayrıca test edilmedi.":
    "The test used annual 10-K data; this score is TTM-based and TTM was not tested separately.",
  "Bu skor metin bileşenleri içeren eski yöntemle hesaplandı; tarihsel test yalnızca finansal bileşenleri kapsar.":
    "This score was computed with the older method that includes text components; the historical test covers only the financial components.",
  "Toplam skor üretilmedi; tarihsel test sonuçları bu şirkete uygulanmaz.":
    "No total score was produced; the historical test results do not apply to this company.",
  // rag.py (v1.13): kapsamlı "bulunamadı" cümleleri (sözleşme v1.13; tam eşleşme)
  "Bu bilgi, aranan bölümlerde soruya en yakın bulunan pasajlarda yer almıyor. Raporun diğer bölümlerinde olmadığı anlamına gelmez.":
    "This information is not in the passages closest to the question in the searched sections. This does not mean it is absent from other parts of the report.",
  "FinSight AI yatırım tavsiyesi vermez. Bu soruyla ilgili bilgi, aranan bölümlerde soruya en yakın bulunan pasajlarda yer almıyor.":
    "FinSight AI does not give investment advice. Information related to this question is not in the passages closest to the question in the searched sections.",
  // Aranabilecek uyumlu parça yok (searched.chunks == 0; inceleme bulgusu Ö1)
  "Bu şirket için aranabilecek analiz edilmiş rapor metni yok.":
    "There is no analyzed report text to search for this company.",
  "FinSight AI yatırım tavsiyesi vermez. Bu şirket için aranabilecek analiz edilmiş rapor metni yok.":
    "FinSight AI does not give investment advice. There is no analyzed report text to search for this company.",
  // repository.py: iş hata metinleri (kuyrukta / yarıda kapatılan iş)
  "İş yarıda kaldı (sunucu yeniden başlatılmış olabilir); tekrar başlatın.":
    "The job was interrupted (the server may have been restarted); start it again.",
  "Sunucu kapatıldığı için iş başlamadan iptal edildi; tekrar başlatın.":
    "The job was cancelled before it started because the server was shut down; start it again.",
  // rag.py v1.13 öncesi cümleler: eski kayıtlarda / eski sunucuda görünür; çevirileri korunur.
  "Bu bilgi işlenen raporlarda bulunamadı.": "This information was not found in the processed filings.",
  "FinSight AI yatırım tavsiyesi vermez. Bu soruyla ilgili işlenen raporlarda bilgi bulunamadı.":
    "FinSight AI does not give investment advice. No information related to this question was found in the processed filings.",
  "FinSight AI yatırım tavsiyesi vermez; aşağıda yalnızca raporlarda yer alan bilgiler özetlenmiştir.":
    "FinSight AI does not give investment advice; only information contained in the filings is summarized below.",
};

// text_view.REASON_TEXT_VIEW_ERROR_PREFIX: hesaplama hatasında "<önek>: <hata özeti>".
const REASON_TEXT_VIEW_ERROR_PREFIX_TR = "Metinsel risk görünümü hesaplanamadı";

// Önek kalıpları (ratios.py NOTE_MIXED_BASIS / REASON_MIXED_BASIS: sabit + kalem anahtarları).
const NOTE_MIXED_BASIS_TR = "TTM yok, yıllık değer kullanıldı: ";
const REASON_MIXED_BASIS_TR = "TTM ve yıllık dönem aynı oranda kullanılmaz; TTM'si olmayan kalem: ";

/** Virgülle ayrılmış kalem anahtarları ("revenue, net_income") → etiketler. */
function metricList(lang: Lang, list: string): string {
  return list
    .split(", ")
    .map((k) => metricLabel(lang, k.trim(), k.trim()))
    .join(", ");
}

/**
 * Türkçe biçimli sayıyı (sunucu formatting.py) İngilizce biçime çevirir; değer değişmez:
 * "%12,3" → "12.3%", "-%5" → "-5%", "1.234,5" → "1,234.5", "1,25x" → "1.25x".
 * Kısaltılmış USD ("281,7 mr $", "-3,4 mn $", "950 $") "$281.7B" biçimine çevrilir.
 */
export function trNumbersToEn(text: string): string {
  const units: Record<string, string> = { trn: "T", mr: "B", mn: "M" };
  // Tek geçiş: dönüştürülmüş sayı ikinci kez ele alınmaz.
  return text.replace(
    /(-?)(%?)(\d{1,3}(?:\.\d{3})+|\d+)(?:,(\d+))?( (?:(trn|mr|mn) )?\$)?/g,
    (m, sign: string, pct: string, int: string, dec?: string, usd?: string, unit?: string) => {
      if (!pct && dec === undefined && !int.includes(".") && !usd) return m; // düz tam sayı: değişmez
      const num = int.replace(/\./g, ",") + (dec !== undefined ? `.${dec}` : "");
      if (usd) return `${sign}$${num}${unit ? units[unit] : ""}`;
      return pct ? `${sign}${num}%` : `${sign}${num}`;
    },
  );
}

type Rule = [RegExp, (lang: Lang, m: RegExpMatchArray) => string];

// Tam metin kalıpları (sunucudaki f-string'lerle birebir; xbrl.py, ratios.py, scoring.py).
const SERVER_RULES: Rule[] = [
  // xbrl.build_dynamic: yıllığa düşülen kalem
  [
    /^TTM hesaplanamadı \((.+)\); yalnızca yıllık değer var, TTM değerleriyle aynı oranda kullanılmaz$/,
    (l, m) =>
      `TTM could not be computed (${serverReason(l, m[1])}); only an annual value is available, and it is not combined with TTM values in the same ratio`,
  ],
  // xbrl.reason_stale_annual
  [
    /^TTM hesaplanamadı \((.+)\); son mali yıl \((\d{4}-\d{2}-\d{2})\) yıllık değeri yok, en son yıllık değer (\d{4}-\d{2}-\d{2}) \(kullanılmadı\)$/,
    (l, m) =>
      `TTM could not be computed (${serverReason(l, m[1])}); no annual value for the latest fiscal year (${m[2]}); the most recent annual value is from ${m[3]} (not used)`,
  ],
  // xbrl.reason_other_tag
  [
    /^TTM parçaları birincil etiket \((.+?)\) altında eksik; (.+) etiketine geçilmedi$/,
    (_l, m) => `TTM components are missing under the primary tag (${m[1]}); did not switch to the ${m[2]} tag`,
  ],
  // xbrl.extract_ttm: "<neden> (etiket <TAG>)"
  [/^(.+) \(etiket ([^()\s]+)\)$/, (l, m) => `${serverReason(l, m[1])} (tag ${m[2]})`],
  // ratios._compute_one / scoring._growth_value
  [/^eksik veri: önceki mali yıl (.+)$/, (l, m) => `missing data: prior fiscal year ${metricList(l, m[1])}`],
  [/^eksik veri: (.+)$/, (l, m) => `missing data: ${metricList(l, m[1])}`],
  // scoring._build_component (kaldıraç kuralı)
  [
    /^özkaynak negatif veya sıfır \((.+)\), kural gereği puan 0$/,
    (_l, m) => `stockholders' equity is negative or zero (${trNumbersToEn(m[1])}); scored 0 points by rule`,
  ],
];

/**
 * Sunucunun Türkçe neden / not metni → İngilizce (NFR-11). TR'de ve tanınmayan metinde aynen
 * döner. Sıra: tam eşleşme → önek / kalıp → "kalem: neden" (basis_notes) → "; " ile birleşik
 * parçalar (her parça ayrı çevrilir; çevrilemeyen parça aynen kalır).
 */
export function serverReason(lang: Lang, text: string | null | undefined): string {
  if (text === null || text === undefined) return "";
  if (lang !== "en") return text;
  const s = text.trim();
  const exact = SERVER_TEXT_EN[s];
  if (exact) return exact;
  if (s.startsWith(REASON_MIXED_BASIS_TR)) {
    return `TTM and annual periods are not combined in the same ratio; item without TTM: ${metricList(lang, s.slice(REASON_MIXED_BASIS_TR.length))}`;
  }
  if (s === REASON_TEXT_VIEW_ERROR_PREFIX_TR || s.startsWith(`${REASON_TEXT_VIEW_ERROR_PREFIX_TR}:`)) {
    // Hata özeti teknik metindir (istisna mesajı); olduğu gibi bırakılır.
    return `The textual risk view could not be computed${s.slice(REASON_TEXT_VIEW_ERROR_PREFIX_TR.length)}`;
  }
  if (s.startsWith(NOTE_MIXED_BASIS_TR)) {
    return `no TTM value; annual value used: ${metricList(lang, s.slice(NOTE_MIXED_BASIS_TR.length))}`;
  }
  for (const [re, fn] of SERVER_RULES) {
    const m = s.match(re);
    if (m) return fn(lang, m);
  }
  // scoring.compute_score basis_notes: f"{metric}: {reason}"
  const kv = s.match(/^([a-z_]+): (.+)$/);
  if (kv && METRIC_EN[kv[1]]) return `${METRIC_EN[kv[1]]}: ${serverReason(lang, kv[2])}`;
  // Birleşik neden: önce "; " içeren bilinen sabitlerle başlayan önek aranır (ör. REASON_NET_INCOME;
  // nakit akışı eki), sonra basit bölme.
  for (const key of Object.keys(SERVER_TEXT_EN)) {
    if (key.includes("; ") && s.startsWith(`${key}; `)) {
      return `${SERVER_TEXT_EN[key]}; ${serverReason(lang, s.slice(key.length + 2))}`;
    }
  }
  if (s.includes("; ")) {
    const parts = s.split("; ");
    const out = parts.map((p) => serverReason(lang, p));
    if (out.some((p, i) => p !== parts[i])) return out.join("; ");
  }
  return text;
}

// ---- Skor göstergeleri ve bileşen açıklaması (scoring.py _describe / _build_component) ----
const INDICATOR_EN: Record<string, string> = {
  revenue_yoy: "Revenue growth (YoY)",
  net_income_yoy: "Net income growth (YoY)",
  mdna_net_tone: "MD&A net tone",
  risk_net_tone: "Risk Factors net tone",
  risk_added: "Added risk paragraphs",
};

export function indicatorLabel(lang: Lang, key: string, fallback: string): string {
  if (lang !== "en") return fallback;
  return INDICATOR_EN[key] ?? RATIO_EN[key] ?? fallback;
}

/** Gösterge değerinin gösterimi: TR'de sunucu `display`; EN'de aynı metin EN sayı biçiminde. */
export function indicatorDisplay(
  lang: Lang,
  ind: { key: string; value: number | null; display: string },
): string {
  if (lang !== "en") return ind.display;
  if (ind.key === "risk_added" && ind.value !== null) {
    return `${fmtNumber(ind.value, 0)} ${ind.value === 1 ? "paragraph" : "paragraphs"}`;
  }
  return trNumbersToEn(ind.display);
}

/** scoring._pts: 1 ondalık, ",0" / ".0" atılır. */
function pts(p: number): string {
  const s = fmtNumber(p, 1);
  return s.endsWith(".0") || s.endsWith(",0") ? s.slice(0, -2) : s;
}

interface IndicatorLike {
  key: string;
  label: string;
  value: number | null;
  display: string;
  points: number | null;
  reason?: string | null;
  threshold?: string;
  note?: string | null;
}

/** scoring._describe karşılığı (EN). */
function describeIndicator(lang: Lang, ind: IndicatorLike): string {
  const label = indicatorLabel(lang, ind.key, ind.label);
  if (ind.points === null) return `${label} could not be computed (${serverReason(lang, ind.reason ?? "")})`;
  if (ind.value === null) return `${label}: ${serverReason(lang, ind.reason ?? "")} → ${pts(ind.points)} points`;
  const display = indicatorDisplay(lang, ind);
  if (!ind.threshold) return `${label} ${display} → ${pts(ind.points)} points`;
  return `${label} ${display} (threshold ${trNumbersToEn(ind.threshold)} → ${pts(ind.points)} points)`;
}

/**
 * Bileşen açıklaması (FR-11). TR'de sunucu metni aynen. EN'de scoring._build_component cümle
 * yapısı yapılandırılmış alanlardan (göstergeler, not, bileşen puanı) yeniden kurulur; kaldıraç
 * kuralının özkaynak tutarı yanıtta ayrı alan olmadığı için sunucu metnindeki nottan okunur.
 */
export function componentExplanation(
  lang: Lang,
  c: { key: string; score: number | null; indicators: IndicatorLike[]; explanation: string },
): string {
  if (lang !== "en") return c.explanation;
  if (!c.indicators.length) return serverReason(lang, c.explanation);
  const parts = c.indicators.map((i) => describeIndicator(lang, i));
  if (c.key === "growth") {
    const notes = Array.from(new Set(c.indicators.map((i) => i.note).filter((n): n is string => !!n))).sort();
    if (notes.length) parts.push(notes.map((n) => serverReason(lang, n)).join("; "));
  } else {
    const lev = c.explanation.match(/özkaynak negatif veya sıfır \([^)]*\), kural gereği puan 0/);
    if (lev) parts.push(serverReason(lang, lev[0]));
  }
  if (c.score === null) {
    return `Could not be computed: ${parts.join("; ")}; the component was excluded from the score.`;
  }
  const text = `${parts.join("; ")} → component score ${pts(c.score)}.`;
  return text.charAt(0).toUpperCase() + text.slice(1);
}

// ---- Karşılaştırma notları (views.score_notes; kalıplar sunucuyla birebir) ----
const SCORE_NOTE_RULES: Array<[RegExp, (m: RegExpMatchArray) => string]> = [
  [
    /^(.+): finans, sigorta veya gayrimenkul sektöründe \(SIC 6000–6799\); skor yöntemi bu kuruluşlar için tasarlanmadı\.$/,
    (m) => `${m[1]}: in the finance, insurance or real estate sector (SIC 6000–6799); the scoring method was not designed for these entities.`,
  ],
  [
    /^Skorlar farklı gösterge kapsamıyla hesaplandı \(kullanılan ağırlık: (.+)\); eksik bileşenlerin ağırlığı kalanlara dağıtıldığı için toplamlar doğrudan kıyaslanamaz\.$/,
    (m) =>
      `Scores were computed with different indicator coverage (weight used: ${trNumbersToEn(m[1])}); because the weight of missing components was redistributed to the remaining ones, the totals are not directly comparable.`,
  ],
  [
    /^Skorların veri dayanağı farklı \((.+)\)\.$/,
    (m) =>
      `Scores use different data bases (${m[1]
        .replace(/ son on iki ay \(TTM\)/g, " trailing twelve months (TTM)")
        .replace(/ yıllık(?=,|$)/g, " annual")}).`,
  ],
  [/^Skorlar farklı dönemlere ait \(dönem sonu: (.+)\)\.$/, (m) => `Scores belong to different periods (period end: ${m[1]}).`],
  [
    /^Skorlar farklı yöntem sürümüyle hesaplandı \((.+)\); yeniden analiz edilen şirketler aynı sürümü kullanır\.$/,
    (m) => `Scores were computed with different method versions (${m[1]}); re-analyzed companies use the same version.`,
  ],
];

export function scoreNote(lang: Lang, note: string): string {
  if (lang !== "en") return note;
  for (const [re, fn] of SCORE_NOTE_RULES) {
    const m = note.match(re);
    if (m) return fn(m);
  }
  return serverReason(lang, note);
}

/**
 * Güvenilirlik (yöntem duyarlılığı) açıklaması (reliability._explanation). TR'de sunucu metni
 * aynen. EN'de alanlardan kurulur: örnek sayısı, sarsıntı, aralık, bant kararlılığı, uyarı ve
 * kontrol sayıları. Geçersiz örnek sayısı ayrı alan olmadığından sunucu metnindeki sayıdan okunur;
 * bulunamazsa cümle atlanır.
 * v1.12 (`checks` var): "güven aralığı değildir" cümlesi başta, kontrol özeti ("Tanımlı uyarı
 * kontrolleri: …"), sonda "Yatırım tavsiyesi değildir." Eski kayıt (`checks` yok): eski sıra.
 */
export function reliabilityExplanation(
  lang: Lang,
  r: {
    explanation: string | null;
    samples: number;
    perturbation: { weight_points: number; threshold_share: number };
    interval: { low: number; high: number; level: number } | null;
    band_stability: number | null;
    caveats: Array<{ severity: string }>;
    checks?: Array<{ status: string; reason?: string | null }> | null;
  },
  baseBand: string | null,
): string | null {
  if (lang !== "en" || !r.explanation) return r.explanation;
  const disclaimer =
    "This range is not a statistical confidence interval: it only measures the effect of the choice of weights and thresholds on the score; it does not cover data errors, sector differences or predictive power.";
  const hasChecks = Array.isArray(r.checks);
  const parts: string[] = hasChecks ? [disclaimer] : [];
  parts.push(
    `The score was recomputed ${fmtNumber(r.samples, 0)} times with weights randomly shifted by ±${fmtNumber(r.perturbation.weight_points, 0)} points and thresholds by ±${fmtNumber(r.perturbation.threshold_share * 100, 0)}% of the range width.`,
  );
  if (r.interval && r.band_stability !== null) {
    parts.push(
      `${fmtNumber(r.interval.level * 100, 0)}% of the samples fell within ${fmtNumber(r.interval.low, 1)}–${fmtNumber(r.interval.high, 1)}; share staying in the base band (${bandLabel(lang, baseBand)}): ${fmtNumber(r.band_stability * 100, 0)}%.`,
    );
  } else {
    parts.push("No sample produced a total score; the range could not be measured.");
  }
  const inv = r.explanation.match(/(\d+) örnekte kullanılan ağırlık 50'nin altına düştüğü için/);
  if (inv) {
    parts.push(
      `In ${inv[1]} samples the used weight fell below 50, so no total was produced; these samples were excluded from the range.`,
    );
  }
  const high = r.caveats.filter((c) => c.severity === "high").length;
  const medium = r.caveats.filter((c) => c.severity === "medium").length;
  const info = r.caveats.length - high - medium;
  if (hasChecks && r.checks) {
    // v1.16: kapsam dışı (finansal sektör / özkaynak ≤ 0) kontrol veri eksikliği sayılmaz (sunucu ile aynı).
    const { lackOfData: skipped, outOfScope } = countNotEvaluated(r.checks);
    parts.push(
      `Defined warning checks: ${r.caveats.length} of ${r.checks.length} checks triggered (high ${high}, medium ${medium}, info ${info}); ${skipped} check${skipped === 1 ? "" : "s"} could not be evaluated for lack of data` +
        (outOfScope
          ? `; ${outOfScope} check${outOfScope === 1 ? " was" : "s were"} not applied because ${outOfScope === 1 ? "it is" : "they are"} out of scope (financial sector or zero / negative equity).`
          : "."),
    );
    parts.push("Not investment advice.");
  } else {
    parts.push(
      `Potentially misleading conditions: ${r.caveats.length} caveat${r.caveats.length === 1 ? "" : "s"} (high ${high}, medium ${medium}, info ${info}).`,
    );
    parts.push(`${disclaimer} Not investment advice.`);
  }
  return parts.join(" ");
}

// ---- Tanımlı uyarı kontrolleri (v1.12 `checks`; kodlar api-contract v1.9 tablosundan) ----
const CHECK_DEF: Record<string, { tr: string; en: string }> = {
  financial_sector: {
    tr: "Finans, sigorta veya gayrimenkul sektörü (SIC 6000–6799)",
    en: "Finance, insurance or real estate sector (SIC 6000–6799)",
  },
  low_coverage: {
    tr: "Eksik bileşen: ağırlığın bir kısmı kalanlara dağıtıldı",
    en: "Missing components: part of the weight was redistributed",
  },
  negative_equity_profitable: {
    tr: "Özkaynak sıfır veya negatif, ama şirket kârlı ve nakit akışı pozitif",
    en: "Equity zero or negative while the company is profitable with positive cash flow",
  },
  nonoperating_gain: {
    tr: "Net kâr marjı faaliyet kâr marjını 5 puandan fazla aşıyor",
    en: "Net margin exceeds operating margin by more than 5 points",
  },
  nonoperating_loss: {
    tr: "Faaliyet kâr marjı net kâr marjını 15 puandan fazla aşıyor",
    en: "Operating margin exceeds net margin by more than 15 points",
  },
  high_accruals: {
    tr: "Net kâr nakit akışını toplam varlığın %10'undan fazla aşıyor (Sloan, 1996)",
    en: "Net income exceeds cash flow by more than 10% of total assets (Sloan, 1996)",
  },
  small_revenue_base: {
    tr: "Gelir 100 milyon USD'nin altında",
    en: "Revenue below USD 100 million",
  },
  large_asset_change: {
    tr: "Toplam varlık bir yılda %50'den fazla arttı veya %33'ten fazla azaldı",
    en: "Total assets rose more than 50% or fell more than 33% in one year",
  },
  fallback_tone_model: {
    tr: "Metin tonu yedek sözlük modeliyle ölçüldü",
    en: "Text tone measured with a fallback lexicon model",
  },
  restated_data: {
    tr: "Skorun kullandığı bir kalem sonradan düzeltildi",
    en: "An item used by the score was later restated",
  },
  near_band_edge: {
    tr: "Toplam skor bir bant sınırına 2,5 puandan yakın",
    en: "Total score within 2.5 points of a band edge",
  },
  // v1.16 (ön kayıt §4): bilgi uyarısı; güvenilirlik seviyesine katılmaz.
  capital_return_low_equity: {
    tr: "Düşük özkaynak hissedar dağıtımından mı?",
    en: "Is low equity due to shareholder payouts?",
  },
};

/** Kontrol kodunun tek satırlık tanımı; bilinmeyen kodda kodun kendisi. */
export function checkLabel(lang: Lang, code: string): string {
  const d = CHECK_DEF[code];
  return d ? (lang === "en" ? d.en : d.tr) : code;
}

// ---- Toplam skor açıklaması (scoring.compute_score `explanation`) ----
// Cümle kalıpları sunucuyla birebir (v1.12 ve eski v2.x biçimi). TR'de metin aynen döner; EN'de
// tanınan cümleler çevrilir, tanınmayan kalan kısım olduğu gibi bırakılır.
const SCORE_TEXT_EXCLUDED_TR =
  "Metin göstergeleri (MD&A ve risk bölümü tonu, risk değişimi) skora girmez; ayrı ve puansız metinsel risk görünümünde betimlenir.";

export function scoreExplanation(
  lang: Lang,
  text: string | null | undefined,
  labelToKey?: Map<string, string>,
): string {
  if (!text) return "";
  if (lang !== "en") return text;
  const comp = (list: string) =>
    list
      .split(", ")
      .map((l) => {
        const k = labelToKey?.get(l.trim());
        return k ? componentLabel(lang, k, l.trim()) : l.trim();
      })
      .join(", ");
  const rules: Array<[RegExp, (m: RegExpMatchArray) => string]> = [
    [
      /^Toplam skor, kullanılabilen (\d+) (finansal )?bileşenin ağırlıklı ortalamasıdır \(kullanılan ağırlık (\d+(?:[.,]\d+)?)\/(\d+(?:[.,]\d+)?)(?:; eksik bileşenler: (.+?); kalan ağırlıklar yeniden oranlandı)?\)\.\s*/,
      (m) =>
        `The total score is the weighted average of the ${m[1]} available ${m[2] ? "financial " : ""}components (weight used ${m[3]}/${m[4]}${m[5] ? `; missing components: ${comp(m[5])}; the remaining weights were rescaled` : ""}). `,
    ],
    [
      /^Kullanılabilen bileşenlerin ağırlık toplamı (\d+(?:[.,]\d+)?)\/(\d+(?:[.,]\d+)?); (\d+)'nin altında olduğu için toplam skor üretilmedi\.\s*/,
      (m) => `The usable components add up to a weight of ${m[1]}/${m[2]}; because this is below ${m[3]}, no total score was produced. `,
    ],
    [
      /^Veri dayanağı: (\S+) tarihinde biten son on iki ay \(TTM\)(?: \(([^,()]+), ([^()]*)\))?\.\s*/,
      (m) => `Data basis: trailing twelve months (TTM) ended ${m[1]}${m[2] ? ` (${m[2]}, ${m[3]})` : ""}. `,
    ],
    [
      /^Veri dayanağı: (\S+) tarihinde biten mali yıl(?: \(([^,()]+), ([^()]*)\))?\.\s*/,
      (m) => `Data basis: fiscal year ended ${m[1]}${m[2] ? ` (${m[2]}, ${m[3]})` : ""}. `,
    ],
    [
      new RegExp(`^${SCORE_TEXT_EXCLUDED_TR.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")}\\s*`),
      () =>
        "Text indicators (MD&A and risk section tone, risk change) do not enter the score; they are described separately in the unscored textual risk view. ",
    ],
    [
      // Eski kayıtlar (v1.12 öncesi cümle): "doğrulanmış"
      /^Ağırlıklar ve eşikler \(sürüm ([^)]+)\) doğrulanmış bir model değil, başlangıç önerisidir; bant gösterim içindir, derecelendirme veya yatırım tavsiyesi değildir\.\s*/,
      (m) =>
        `The weights and thresholds (version ${m[1]}) are a starting proposal, not a validated model; the band is for display only and is not a rating or investment advice. `,
    ],
    [
      // Yeni kayıtlar: "optimize edilmiş"
      /^Ağırlıklar ve eşikler \(sürüm ([^)]+)\) optimize edilmiş bir model değil, başlangıç önerisidir; bant gösterim içindir, derecelendirme veya yatırım tavsiyesi değildir\.\s*/,
      (m) =>
        `Weights and thresholds (version ${m[1]}) are not an optimized model but a starting proposal; the band is for display only and is not a rating or investment advice. `,
    ],
  ];
  let rest = text.trim();
  let out = "";
  for (let guard = 0; rest && guard < 12; guard++) {
    const hit = rules.map(([re, fn]) => [rest.match(re), fn] as const).find(([m]) => m);
    if (!hit || !hit[0]) break;
    out += hit[1](hit[0]);
    rest = rest.slice(hit[0][0].length);
  }
  return (out + rest).trim();
}
