"""Sözleşme v1.15 — cevap içindeki yokluk iddialarının kapsamı: `/ask` `absence_claim`
(FR-10, NFR-07). Sahte LLM ve gömücülerle; ağ yok, model indirilmez.

Kabul ölçütleri:
1. Kalıp TR ve EN biçimlerinde true; olumsuzluk taşımayan benzer cümlelerde false.
2. Sahte LLM: atıflı içerik + atıfsız yokluk cümlesi → found/llm/absence_claim=true, cümle aynen.
   Yokluk cümlesi yok → false.
3. extractive / not_found (tavsiye dahil) → false; tavsiye reddi + LLM'de ret cümlesi sayılmaz;
   filtre yokluk cümlesini attıysa → false.
4. Sistem istemi değişmedi (SHA testi `test_v113_ask_scope.py` içinde).
"""

import os

import pytest
from test_rag import FakeLLM, KeywordEmbedder, make_chunks

from finsight.rag import (
    _ABSENCE_CLAIM,
    ADVICE_NO_TEXT_ANSWER,
    ADVICE_NOT_FOUND_ANSWER,
    ADVICE_REFUSAL,
    LLM_TRUNCATED_WARNING,
    NO_TEXT_ANSWER,
    NOT_FOUND_ANSWER,
    _response,
    answer_question,
    has_absence_claim,
)

QUESTION = "Supplier and semiconductor risks?"
CITED = "Şirket yarı iletken tedarikinde kesinti riski bildiriyor [1]."
TR_ABSENCE = "Kaynaklarda Çin'deki tesislere ilişkin bilgi bulunamadı."
EN_ABSENCE = "The filing does not mention a dividend policy."


@pytest.fixture
def kw_chunks():
    return make_chunks(KeywordEmbedder())


def _ask(chunks, reply, question=QUESTION, llm=True):
    return answer_question(question, chunks, KeywordEmbedder(),
                           FakeLLM(reply=reply) if llm else None, min_similarity=0.3)


# --------------------------------------------------------------------------- kabul 1: kalıp

POSITIVE = [
    # TR: bulun-
    "Kaynaklarda Çin'deki tesislere ilişkin bilgi bulunamadı.",
    "Raporda temettü politikasına dair bir açıklama bulunmamaktadır.",
    "Kaynaklarda bu konuda bir ifade bulunmuyor.",
    "Pasajlarda bu bilgiye ait bir veri bulunmadı.",
    "Satın alma tarihi kaynaklarda bulunamamıştır.",
    # yer al- / yer ver-
    "Temettü politikası kaynaklarda yer almıyor.",
    "Bu konu raporda yer almamaktadır.",
    "Konuya raporda yer verilmemiş.",
    # bahset- / söz et-
    "Raporda Çin'deki tesislerden bahsedilmiyor.",
    "Raporda bu konudan bahsedilmemiş.",
    "Bu konudan kaynaklarda bahsedilmemektedir.",
    "Rapor bu konudan bahsetmiyor.",
    "Bu konudan hiç söz edilmiyor.",
    # değin-
    "Kaynaklarda bu riske değinilmiyor.",
    "Bu riske değinilmemiş.",
    "Rapor bu riske değinmemektedir.",
    # belirt-
    "Hedeflenen pazar payı belirtilmiyor.",
    "Faiz oranı riski ayrıca belirtilmemiş.",
    "Şirket bu tutarı belirtmemiştir.",
    # açıkla-
    "Yeni tesisin konumu açıklanmıyor.",
    "Satın alma bedeli açıklanmamış.",
    "Şirket bu rakamı açıklamamaktadır.",
    "Şirket segment kârlılığını açıklamadı.",
    # bilgi yok / verilmemiş / sunulmamış
    "Bu konuda bilgi yok.",
    "Temettü politikası hakkında bilgi verilmemiş.",
    "Bu konuda ayrıntı sunulmamıştır.",
    "Bu konuya ilişkin bilgi mevcut değil.",
    # içer- / rastla-
    "Pasajlar bu konuyu içermiyor.",
    "Bu konuya ilişkin bir ifadeye rastlanmadı.",
    # EN
    "This information was not found in the sources.",
    "A dividend policy is not mentioned.",
    "The amount is not disclosed in the filing.",
    "Climate risk is not discussed.",
    "Cybersecurity is not specifically addressed in the passages.",
    "The exact date is not specified.",
    "Segment margins are not provided.",
    "The filing does not mention a dividend policy.",
    "The sources do not contain details on the China facilities.",
    "The report doesn't include a sensitivity analysis.",
    "Management did not disclose the purchase price.",
    "The passages do not discuss pricing.",
    "The filing does not address the litigation outcome.",
    "The sources do not provide a timeline.",
    "The filing does not specify the counterparties.",
    "There is no information on the China facilities.",
    "There is no mention of a dividend.",
    "No disclosure regarding the buyback was made.",
    "There are no details about the plant.",
    "The filing is silent on dividend policy.",
    "Detailed information is not available.",
    "I could not find any reference to the plant.",
    # İnceleme turu 1 (O1): EN kısaltmalar ve ek biçimler
    "The dividend isn't disclosed [1].",
    "Dividends aren't mentioned [1].",
    "Dividends haven't been mentioned [1].",
    "Dividends weren't disclosed.",
    "Information on dividends wasn't provided.",
    "The plant cannot be found in the passages.",
    "The passages make no reference to a dividend.",
    "There is no indication of a buyback.",
    "None of the passages mention a dividend.",
    "Nothing in the sources addresses the plant.",
    "The filing does not say.",
    "The sources are silent.",
    "The filing does not explicitly mention a dividend.",
    # O1: TR ek biçimler
    "Raporda temettünün bahsi geçmiyor.",
    "Kaynaklarda temettünün bahsi geçmemektedir.",
    "Temettü politikasına ilişkin bilgiye ulaşılamadı.",
    "Kaynaklarda böyle bir tesis tespit edilemedi.",
    "Bu bilgi kaynaklarda mevcut değildir.",
    "Temettü politikası raporda belirtilmiş değildir.",
    "Bu konuya ilişkin açıklama kaynaklarda bulunmaz.",
    "Temettü politikası raporda yer almaz.",
    # İnceleme turu 2 — YÜKSEK 1: "not available" (izin listesindeki biçim)
    "The breakdown of China revenue is not available in the passages.",
    "The exact figure is not available in the provided sources.",
    # ORTA 2: none of / neither / nothing in (sınırlı ara kelime)
    "None of the provided passages mention a dividend.",
    "None of these sources discuss the plant.",
    "Nothing in the provided passages addresses the plant.",
    "Neither passage mentions a dividend.",
    "Neither of the sources discusses the buyback.",
    # ORTA 3: hedge, included / given / give, no data / figures, makes no reference
    "The passages do not appear to mention a dividend [1].",
    "The sources do not seem to discuss pricing [1].",
    "Segment margins are not included in the passages.",
    "The exact amount is not given.",
    "The filing does not give a figure.",
    "There is no data on this.",
    "No figures are given for the plant.",
    "The filing makes no reference to a dividend.",
    # ORTA 4: TR ek biçimler
    "Bu bilgi kaynaklarda bulunamıyor.",
    "Bu bilgi kaynaklarda bulunamamaktadır.",
    "Bu konuya kaynaklarda rastlanmıyor.",
    "Tesisin konumu raporda belirtilmez.",
    "Satın alma bedeli açıklanmaz.",
    "Pasajlar bu konuyu içermez.",
    "Kaynaklarda temettüye ilişkin bilgi bulunmamakla birlikte risklerden söz ediliyor [1].",
    "Kaynaklarda bu konuda bir şey geçmiyor.",
    "Bu soruya kaynaklarda yanıt verilmemektedir.",
    "Pasajlar temettü politikasını kapsamıyor.",
    "Bu konuda açıklama yapılmamıştır.",
]

NEGATIVE = [
    "Şirket risklerini açıkladı.",
    "The company disclosed its exposure to currency risk.",
    "The company not only disclosed supplier risks but also discussed tariffs.",
    "Management not only mentioned tariffs but also addressed currency risk.",
    "Şirketin üç üretim tesisi bulunmaktadır.",
    "Temettü politikası raporda yer almaktadır.",
    "Bu bir kamuya açıklamadır.",
    "Şirket tedarik zinciri risklerini ayrıntılı biçimde açıklamaktadır.",
    "Rapor yarı iletken tedarikine değinmektedir.",
    "Yönetim gelir artışını belirtmiştir.",
    "Şirket bu konudan bahsetmektedir.",
    "Raporda tedarikçilerin konumu belirtilmektedir.",
    "Bilgi verilmektedir.",
    "Revenue increased due to higher demand.",
    "The filing mentions a dividend policy.",
    "Notably, management discussed pricing pressure.",
    "Bu riskin bulunması şirketin maliyetlerini artırabilir.",
    "FinSight AI yatırım tavsiyesi vermez.",
    "Bu bir yatırım tavsiyesi değildir.",
    "This is not investment advice.",
    ADVICE_REFUSAL,
    # D1: zarf kapalı listede; "not merely / simply / just … but", "Not surprisingly"
    "Supply is not merely disclosed but quantified [1].",
    "Supply is not simply mentioned but quantified [1].",
    "Tariffs are not just discussed but also quantified [1].",
    "Not surprisingly disclosed risks rose [1].",
    # O1: olumlu TR karşılıkları
    "Temettünün bahsi raporda geçmektedir.",
    "Temettü politikasına ilişkin bilgiye ulaşıldı.",
    "Kaynaklarda yeni bir tesis tespit edildi.",
    "Bu bilgi kaynaklarda mevcuttur.",
    "Bu tutar raporda belirtilmiştir.",
    "Bu açıklama kaynaklarda bulunur.",
    "Temettü politikası raporda yer alır.",
    # İnceleme turu 2 — ORTA 3: "no data breach" olgusal
    "There was no data breach during the year [1].",
    "No data breaches occurred [1].",
    # ORTA 4: olumlu TR karşılıkları
    "Bu bilgi kaynaklarda bulunabilir.",
    "Tesisin konumu raporda belirtilir.",
    "Pasajlar bu konuyu içerir.",
    "Pasajlar temettü politikasını kapsar.",
    "Temettü konusu raporda geçer.",
    "Temettü konusu raporda geçmektedir.",
    "Pasajlar temettü politikasını kapsamaktadır.",
    "Geçmişte şirket temettü ödedi [1].",
    "Bu konuda açıklama yapılmıştır [1].",
    # DÜŞÜK 5: atıflı olgusal SEC ifadeleri
    "These matters were not found to be material [1].",
    "Goodwill has not been found to be impaired [1].",
    "Deferred taxes are not provided for undistributed earnings [1].",
    "Some losses are not covered by insurance [1].",
    "The exact price is not specified in the agreement [1].",
    "The claim was not addressed by the court [1].",
    "The risk is not described as significant [1].",
]


@pytest.mark.parametrize("sentence", POSITIVE)
def test_fr10_absence_pattern_matches_tr_en_forms(sentence):
    """Kabul 1 (FR-10, NFR-07): her TR / EN yokluk biçimi yakalanır."""
    assert _ABSENCE_CLAIM.search(sentence), sentence
    assert has_absence_claim(sentence)


@pytest.mark.parametrize("sentence", NEGATIVE)
def test_fr10_absence_pattern_ignores_non_negated_sentences(sentence):
    """Kabul 1 (FR-10): olumsuzluk taşımayan / olumlu biçimler ve tavsiye reddi eşleşmez."""
    assert not _ABSENCE_CLAIM.search(sentence), sentence
    assert not has_absence_claim(sentence)


# v1.13'teki izin listesi metni (filtre davranışı değişmemeli).
_ALLOWED_UNCITED_V113 = (
    r"yat[ıi]r[ıi]m\s+tavsiye\w*\s+(?:ver|değil|degil|niteli|sunmaz|olarak)|"
    r"\binvestment\s+advice\b|bulunamad|\bnot\s+(?:found|available)\b|"
    r"\bcould\s+not\s+(?:find|locate)\b|\bdo(?:es)?\s+not\s+(?:contain|include|mention)\b")

# Değişmez kural örnekleri: izin listesinin her yokluk dalı (bulunamad, not found, not
# available, could not find/locate, does/do not contain/include/mention); olgusal görünenler dahil.
UNCITED_ALLOWED_ABSENCE = [
    "Kur etkisine ilişkin bilgi bulunamadı.",
    "Bulunamadı.",
    "Bilgi bulunamadığı için özet verilemiyor.",
    "This was not found in the passages.",
    "These matters were not found to be material.",
    "The breakdown of China revenue is not available in the passages.",
    "The exact figure is not available in the provided sources.",
    "Pricing is not available for this product.",
    "I could not find a dividend policy.",
    "We could not locate the plant.",
    "The filing does not contain a sensitivity table.",
    "The sources do not include a timeline.",
    "The passages does not mention pricing.",
    "Segment results do not include corporate costs.",
]


def test_fr10_allowed_uncited_set_unchanged():
    """YÜKSEK 1: izin listesi iki sabitin birleşimi olarak yeniden ifade edildi; kalıp metni ve
    bayrakları v1.13 ile birebir aynı (eşleştirdiği küme değişmez)."""
    import re

    from finsight import rag

    assert rag._ALLOWED_UNCITED.pattern == _ALLOWED_UNCITED_V113
    assert rag._ALLOWED_UNCITED.flags == re.compile(_ALLOWED_UNCITED_V113, re.I).flags
    assert rag._UNCITED_ABSENCE_RE.pattern == rag._UNCITED_ABSENCE
    # Tavsiye dalları yokluk alt kalıbında yok.
    for advice in ("Bu bir yatırım tavsiyesi değildir.", "This is not investment advice.",
                   ADVICE_REFUSAL):
        assert rag._ALLOWED_UNCITED.search(advice)
        assert not rag._UNCITED_ABSENCE_RE.search(advice)
        assert not has_absence_claim(advice)


@pytest.mark.parametrize("sentence", UNCITED_ALLOWED_ABSENCE)
def test_fr10_invariant_uncited_shown_absence_is_flagged(sentence):
    """Değişmez kural (FR-10, NFR-07): izin listesinin yokluk dallarına uyan ve atıfsız olarak
    GÖSTERİLEN her cümle işaretlenir (olgusal istisnalar yalnızca atıflı cümlede)."""
    from finsight import rag

    assert rag._UNCITED_ABSENCE_RE.search(sentence)
    shown, _ = rag.filter_answer(sentence)
    assert shown == sentence  # filtre gösteriyor
    assert has_absence_claim(sentence)
    assert has_absence_claim(f"{CITED} {sentence}")


def test_fr10_invariant_holds_over_all_test_sentences():
    """Değişmez kural, bu dosyadaki tüm cümleler üzerinde: atıfsız gösterilen + izin listesinin
    yokluk dalına uyan → True."""
    from finsight import rag

    pool = POSITIVE + NEGATIVE + UNCITED_ALLOWED_ABSENCE
    pool += [s.replace(" [1]", "") for s in pool]
    for sentence in pool:
        shown, _ = rag.filter_answer(sentence)
        if shown and "[" not in shown and rag._UNCITED_ABSENCE_RE.search(shown):
            assert has_absence_claim(shown), sentence


def test_fr10_factual_exception_only_for_cited_sentences():
    """DÜŞÜK 5: olgusal ifade atıflıyken işaretlenmez; atıfsız gösterilirse değişmez kural
    gereği işaretlenir."""
    assert not has_absence_claim("These matters were not found to be material [1].")
    assert has_absence_claim("These matters were not found to be material.")
    assert not has_absence_claim("Some losses are not covered by insurance [1].")


def test_fr10_absence_pattern_case_insensitive_and_citation_tolerant():
    """Kalıp büyük/küçük harf duyarsız; araya giren atıf numarası eşleşmeyi bozmaz."""
    assert has_absence_claim("THE FILING DOES NOT MENTION A DIVIDEND.")
    assert has_absence_claim("Raporda Bahsedilmiyor.")
    assert has_absence_claim("The filing does not [2] mention the plant.")
    assert has_absence_claim(f"{CITED} {TR_ABSENCE}")  # ikinci cümle
    assert has_absence_claim(f"{CITED}\n\n- {EN_ABSENCE}")  # madde işaretli satır
    assert not has_absence_claim("")
    assert not has_absence_claim(CITED)


def test_fr10_fixed_not_found_sentences_would_match_but_mode_guards():
    """Sabit "bulunamadı" cümleleri kalıba uyar; `absence_claim`'i yalnızca mod / found
    koşulu `false` tutar (sözleşme: not_found cümlesi zaten kapsamlı)."""
    assert has_absence_claim(NOT_FOUND_ANSWER)
    assert has_absence_claim(ADVICE_NOT_FOUND_ANSWER)


# --------------------------------------------------------------------------- kabul 2: uçtan uca


def test_fr10_llm_cited_content_with_uncited_absence_sets_flag(kw_chunks):
    """Kabul 2 (FR-10, NFR-07): atıflı içerik + atıfsız yokluk cümlesi → true; LLM metni
    değişmez."""
    out = _ask(kw_chunks, f"{CITED} {TR_ABSENCE}")
    assert out["found"] is True and out["mode"] == "llm"
    assert out["absence_claim"] is True
    assert out["answer"] == f"{CITED} {TR_ABSENCE}"
    assert TR_ABSENCE in out["answer"]


def test_fr10_llm_english_absence_sentence_sets_flag(kw_chunks):
    out = _ask(kw_chunks, f"{CITED}\n\n{EN_ABSENCE}")
    assert out["mode"] == "llm" and out["absence_claim"] is True
    assert EN_ABSENCE in out["answer"]


def test_fr10_llm_cited_absence_sentence_sets_flag(kw_chunks):
    """Atıflı yokluk cümlesi de (içerikle birlikte) işaretlenir."""
    reply = f"{CITED} Raporda temettü politikasından bahsedilmiyor [1]."
    out = _ask(kw_chunks, reply)
    assert out["mode"] == "llm" and out["found"] is True
    assert out["answer"] == reply and out["absence_claim"] is True


def test_fr10_llm_without_absence_sentence_is_false(kw_chunks):
    """Kabul 2: yokluk cümlesi yok → false (alan yine de var)."""
    out = _ask(kw_chunks, CITED)
    assert out["mode"] == "llm" and out["found"] is True
    assert out["absence_claim"] is False


def test_fr10_filtered_out_absence_sentence_is_false(kw_chunks):
    """Kabul 3: atıfsız ve izin listesinde olmayan yokluk cümlesi filtreyle atılır; gösterilmeyen
    cümle işareti tetiklemez."""
    dropped = "Raporda temettü politikasından bahsedilmiyor."
    out = _ask(kw_chunks, f"{CITED} {dropped}")
    assert out["mode"] == "llm"
    assert dropped not in out["answer"]
    assert out["absence_claim"] is False


class _CutText(str):
    """Uzunluk sınırında kesilmiş LLM yanıtı (`truncated` özniteliği)."""

    truncated = True


def test_fr10_truncated_llm_answer_still_flagged(kw_chunks):
    """D4: kesik cevap (truncated) → llm + LLM_TRUNCATED_WARNING; yokluk cümlesi işaretlenir,
    yarım kalan son cümle atılır."""
    out = _ask(kw_chunks, _CutText(f"{CITED} {TR_ABSENCE}\nAyrıca tedarik riski [1] yük"))
    assert out["mode"] == "llm" and out["found"] is True
    assert out["warning"] == LLM_TRUNCATED_WARNING
    assert out["answer"] == f"{CITED} {TR_ABSENCE}"
    assert out["absence_claim"] is True


def test_fr10_extractive_is_false(kw_chunks):
    """Kabul 3: LLM yok → extractive; her zaman false."""
    out = _ask(kw_chunks, None, llm=False)
    assert out["mode"] == "extractive" and out["absence_claim"] is False
    # Alıntı metni yokluk kalıbı içerse bile extractive modda işaret yok.
    forced = _response("- “The amount is not disclosed.” [1]", True, [], "extractive", "m", 0.0)
    assert forced["absence_claim"] is False


def test_fr10_not_found_modes_are_false(kw_chunks):
    """Kabul 3: not_found yolları (boş, eşik altı, LLM iç sinyali, tavsiye) → false."""
    emb = KeywordEmbedder()
    cases = {
        "empty": answer_question("supplier", [], emb, None),
        "empty_advice": answer_question("Should I buy the stock?", [], emb, FakeLLM()),
        "below_threshold": answer_question("Zebra nedir?", kw_chunks, emb, FakeLLM()),
        "below_threshold_advice": answer_question("Hedef fiyat nedir?", kw_chunks, emb,
                                                  FakeLLM()),
        "llm_signal": _ask(kw_chunks, "Bu bilgi işlenen raporlarda bulunamadı."),
        "llm_signal_advice": _ask(kw_chunks, "Bu bilgi işlenen raporlarda bulunamadı.",
                                  question="Supplier risks? Should I buy the stock?"),
    }
    for name, out in cases.items():
        assert out["mode"] == "not_found" and out["found"] is False, name
        assert out["absence_claim"] is False, name
    assert cases["empty_advice"]["answer"] == ADVICE_NO_TEXT_ANSWER
    assert cases["llm_signal_advice"]["answer"] == ADVICE_NOT_FOUND_ANSWER
    assert cases["llm_signal"]["answer"] == NOT_FOUND_ANSWER
    assert cases["empty"]["answer"] == NO_TEXT_ANSWER


def test_fr10_advice_refusal_not_counted_only_llm_part(kw_chunks):
    """Kabul 3: tavsiye reddi + LLM → yalnızca LLM kısmı değerlendirilir."""
    question = "Supplier and semiconductor risks? Should I buy the stock?"
    plain = _ask(kw_chunks, CITED, question=question)
    assert plain["mode"] == "llm" and plain["advice_refused"] is True
    assert plain["answer"].startswith(ADVICE_REFUSAL)
    assert plain["absence_claim"] is False

    flagged = _ask(kw_chunks, f"{CITED} {TR_ABSENCE}", question=question)
    assert flagged["advice_refused"] is True and flagged["absence_claim"] is True
    assert flagged["answer"] == f"{ADVICE_REFUSAL}\n\n{CITED} {TR_ABSENCE}"


def test_fr10_response_guard_uses_llm_part_before_refusal():
    """`_response`: ret cümlesi eklenmeden önce değerlendirilir; found=false iken false."""
    assert _response(CITED, True, [], "llm", "m", 0.0, advice=True)["absence_claim"] is False
    assert _response(TR_ABSENCE, False, [], "llm", "m", 0.0)["absence_claim"] is False
    assert _response(TR_ABSENCE, True, [], "llm", "m", 0.0)["absence_claim"] is True


# --------------------------------------------------------------------------- API


def _api_modules():
    os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
    pytest.importorskip("fastapi")
    pytest.importorskip("sqlalchemy")
    from fastapi.testclient import TestClient
    from integration_support import TICKER, FakeSec, memory_session_factory, use_light_models
    from test_api import LOCAL_BASE

    from finsight import api, jobs
    return TestClient, TICKER, FakeSec, memory_session_factory, use_light_models, LOCAL_BASE, \
        api, jobs


def test_fr10_api_ask_returns_absence_claim(monkeypatch, tmp_path):
    """FR-10 / NFR-07: alan API yanıtında görünür; LLM modunda true, LLM'siz false."""
    (TestClient, ticker, FakeSec, memory_session_factory, use_light_models, base, api,
     jobs) = _api_modules()
    monkeypatch.setenv("FINSIGHT_DOCUMENTS_DIR", str(tmp_path / "docs"))
    use_light_models()
    try:
        app = api.create_app(session_factory=memory_session_factory(), client_factory=FakeSec(),
                             serve_frontend=False)
        with TestClient(app, base_url=base) as client:
            res = client.post(f"/api/companies/{ticker}/ingest", json={"analyze": True})
            assert res.status_code == 202, res.text
            job = client.get(f"/api/jobs/{res.json()['job_id']}").json()
            assert job["status"] == "done", job
            question = {"question": "What are the supply chain risks for semiconductors?"}

            # LLM yok → extractive, alan var ve false.
            body = client.post(f"/api/companies/{ticker}/ask", json=question).json()
            assert body["mode"] == "extractive" and body["absence_claim"] is False

            # LLM yok, eşik altı → not_found, false.
            body = client.post(f"/api/companies/{ticker}/ask",
                               json={"question": "zebra giraffe xylophone"}).json()
            assert body["mode"] == "not_found" and body["absence_claim"] is False

            reply = ("The company reports supply chain risks for semiconductors [1]. "
                     "The filing does not mention a dividend policy.")
            monkeypatch.setattr(jobs, "get_llm", lambda: FakeLLM(reply=reply))
            body = client.post(f"/api/companies/{ticker}/ask", json=question).json()
            assert body["mode"] == "llm" and body["found"] is True, body
            assert body["absence_claim"] is True
            assert "The filing does not mention a dividend policy." in body["answer"]
    finally:
        jobs.reset_models()
