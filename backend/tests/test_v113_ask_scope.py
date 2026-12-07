"""Sözleşme v1.13 — kapsamlı "bulunamadı" ve `searched` (FR-10, NFR-07). Saf; ağ yok.

Kabul ölçütleri:
1. Bütün found=false yolları (uyumsuz gömme, eşik altı, LLM "bulunamadı", tavsiye) yeni cümleyi
   döndürür; eski cümle hiçbir `answer`'da görünmez.
2. LLM'in iç cümleyi (istem kural 4) yazdığı durumlar not_found olur.
3. `searched` her modda var; bölüm sırası, belge sırası, `chunks`, `top_k`, boş kapsam.
"""

import numpy as np
import pytest
from test_rag import ACCESSION, FakeLLM, KeywordEmbedder, make_chunks

from finsight.embeddings import HashingEmbedder
from finsight.rag import (
    ADVICE_NO_TEXT_ANSWER,
    ADVICE_NOT_FOUND_ANSWER,
    EMBEDDING_MISMATCH_WARNING,
    NO_TEXT_ANSWER,
    NOT_FOUND_ANSWER,
    PROMPT_NOT_FOUND_SENTENCE,
    SYSTEM_PROMPT,
    answer_question,
    searched_scope,
)
from finsight.text_extract import SECTION_TITLES

OLD_SENTENCE = "Bu bilgi işlenen raporlarda bulunamadı."
OLD_ADVICE = "Bu soruyla ilgili işlenen raporlarda bilgi bulunamadı."
SEARCHED_KEYS = {"sections", "documents", "chunks", "top_k"}


@pytest.fixture
def kw_chunks():
    return make_chunks(KeywordEmbedder())


def test_fr10_new_not_found_sentences_are_exact_contract_text():
    """FR-10 / NFR-07: kullanıcı cümleleri sözleşme v1.13 tablosundakiyle birebir."""
    assert NOT_FOUND_ANSWER == (
        "Bu bilgi, aranan bölümlerde soruya en yakın bulunan pasajlarda yer almıyor. Raporun "
        "diğer bölümlerinde olmadığı anlamına gelmez.")
    assert ADVICE_NOT_FOUND_ANSWER == (
        "FinSight AI yatırım tavsiyesi vermez. Bu soruyla ilgili bilgi, aranan bölümlerde "
        "soruya en yakın bulunan pasajlarda yer almıyor.")
    # İç sinyal değişmedi ve sistem isteminde (kural 4) aynen geçiyor.
    assert PROMPT_NOT_FOUND_SENTENCE == OLD_SENTENCE
    assert f'yalnızca "{PROMPT_NOT_FOUND_SENTENCE}" de.' in SYSTEM_PROMPT


def _not_found_cases(kw_chunks):
    mismatched = [{**c, "embedding": np.ones(3, dtype=np.float32)} for c in kw_chunks]
    emb = KeywordEmbedder()
    return {
        "empty": answer_question("supplier", [], emb, None),
        "empty_advice": answer_question("Should I buy the stock?", [], emb, FakeLLM()),
        "mismatch": answer_question("supplier", mismatched, emb, None),
        "mismatch_advice": answer_question("Should I buy the stock?", mismatched, emb, None),
        "below_threshold": answer_question("Zebra nedir?", kw_chunks, emb, FakeLLM()),
        "below_threshold_advice": answer_question("Hedef fiyat nedir?", kw_chunks, emb, FakeLLM()),
        "llm_signal": answer_question("cash dividend history", kw_chunks, emb,
                                      FakeLLM(PROMPT_NOT_FOUND_SENTENCE)),
        "llm_signal_cited_tail": answer_question(
            "supplier semiconductor", kw_chunks, emb,
            FakeLLM(PROMPT_NOT_FOUND_SENTENCE + " Ancak tedarik riski bildiriliyor [1].")),
        "llm_cited_not_found": answer_question("supplier semiconductor", kw_chunks, emb,
                                               FakeLLM("Bu bilgi bulunamadı [1].")),
        "llm_paraphrase": answer_question(
            "supplier semiconductor", kw_chunks, emb,
            FakeLLM("Kaynaklarda bu konuda bilgi bulunmamaktadır [2].")),
        "llm_signal_advice": answer_question("Should I buy semiconductor supplier stock?",
                                             kw_chunks, emb, FakeLLM(PROMPT_NOT_FOUND_SENTENCE)),
    }


NO_TEXT_CASES = {"empty", "empty_advice", "mismatch", "mismatch_advice"}


def test_fr10_every_not_found_path_returns_new_sentence(kw_chunks):
    """Kabul 1 (FR-10, NFR-07): found=false yollarının hepsi yeni cümle; eski cümle hiç yok.
    Aranabilecek uyumlu parça yoksa (Ö1) kapsam iddia etmeyen "metin yok" cümlesi."""
    cases = _not_found_cases(kw_chunks)
    for name, out in cases.items():
        assert out["found"] is False and out["mode"] == "not_found", name
        assert out["sources"] == [], name
        assert OLD_SENTENCE not in out["answer"] and OLD_ADVICE not in out["answer"], name
        if name in NO_TEXT_CASES:
            expected = ADVICE_NO_TEXT_ANSWER if out["advice_refused"] else NO_TEXT_ANSWER
            assert out["searched"]["chunks"] == 0, name
        else:
            expected = ADVICE_NOT_FOUND_ANSWER if out["advice_refused"] else NOT_FOUND_ANSWER
            assert out["searched"]["chunks"] > 0, name
        assert out["answer"] == expected, name
    advice_cases = {n for n, o in cases.items() if o["advice_refused"]}
    assert advice_cases == {"empty_advice", "mismatch_advice", "below_threshold_advice",
                            "llm_signal_advice"}
    # Uyumsuz gömmede yeniden analiz uyarısı kalır; hiç parça yokken uyarı yok.
    assert cases["mismatch"]["warning"] == EMBEDDING_MISMATCH_WARNING
    assert cases["mismatch_advice"]["warning"] == EMBEDDING_MISMATCH_WARNING
    assert "warning" not in cases["empty"]


def test_fr10_no_text_sentences_are_exact_contract_text():
    """Ö1 (FR-10): "metin yok" cümleleri sözleşme v1.13 tablosundakiyle birebir."""
    assert NO_TEXT_ANSWER == "Bu şirket için aranabilecek analiz edilmiş rapor metni yok."
    assert ADVICE_NO_TEXT_ANSWER == ("FinSight AI yatırım tavsiyesi vermez. Bu şirket için "
                                     "aranabilecek analiz edilmiş rapor metni yok.")


# v1.12 (HEAD 042eb73) SYSTEM_PROMPT metninin SHA-256 özeti: K5 değişikliği (kural 4'ün
# PROMPT_NOT_FOUND_SENTENCE'tan türetilmesi) istem metnini değiştirmemeli.
SYSTEM_PROMPT_SHA256 = "ac0760915821d02b955e6cf0366b60f2a47fcf65ad58160259ed45ba246d513b"


def test_k5_system_prompt_text_unchanged_and_derived_from_signal():
    """K5 (FR-10): istem metni birebir aynı; kural 4 iç sinyal sabitinden türetilir."""
    import hashlib
    import importlib.util

    import finsight.rag as rag

    assert hashlib.sha256(SYSTEM_PROMPT.encode("utf-8")).hexdigest() == SYSTEM_PROMPT_SHA256
    rule4 = [line for line in SYSTEM_PROMPT.splitlines() if line.startswith("4. ")]
    assert rule4 == [f'4. Cevap kaynaklarda yoksa yalnızca "{PROMPT_NOT_FOUND_SENTENCE}" de.']
    # Türetme: kaynak kodda kural 4 sabite bağlı (literal tekrar yok).
    source = importlib.util.find_spec("finsight.rag").origin
    text = open(source, encoding="utf-8").read()
    assert '+ PROMPT_NOT_FOUND_SENTENCE +' in text
    assert f'yalnızca "{PROMPT_NOT_FOUND_SENTENCE}" de.' not in text
    assert rag.SYSTEM_PROMPT is SYSTEM_PROMPT


def test_fr10_llm_internal_signal_still_detected(kw_chunks):
    """Kabul 2 (FR-10): iç sinyal (v1.10/v1.11) not_found'a çevrilir; kullanıcıya yeni cümle."""
    out = answer_question("supplier semiconductor", kw_chunks, KeywordEmbedder(),
                          FakeLLM(PROMPT_NOT_FOUND_SENTENCE[:-1] + " [1]."))
    assert out["mode"] == "not_found" and out["answer"] == NOT_FOUND_ANSWER
    # Yeni kullanıcı cümlesini model yazarsa iç sinyal sayılmaz (yalnızca kural 4 cümlesi).
    kept = answer_question("supplier semiconductor", kw_chunks, KeywordEmbedder(),
                           FakeLLM("Tedarik riski bildiriliyor [1]. " + NOT_FOUND_ANSWER))
    assert kept["mode"] == "llm" and kept["found"] is True


# --------------------------------------------------------------------------- searched


def _chunk(section, accession, filing_date, *, title=None, form="10-K", report_date=None,
           dim=6, text="supplier"):
    vec = np.zeros(dim, dtype=np.float32)
    vec[0] = 1.0
    return {"chunk_id": hash((section, accession, text)) % 10_000, "text": text,
            "section": section, "section_title": title, "form": form,
            "filing_date": filing_date, "report_date": report_date,
            "accession_no": accession, "url": None, "embedding": vec}


def test_fr10_searched_scope_orders_sections_and_documents():
    """Kabul 3: bölümler 1A, 7, 2 sabit sırada (bilinmeyen sona, ilk görülme sırasıyla);
    belgeler accession başına bir, yeniden eskiye; başlık parçadan, yoksa SECTION_TITLES."""
    chunks = [
        _chunk("2", "A-Q", "2026-10-28", form="10-Q", report_date="2026-09-30"),
        _chunk("9X", "A-K1", "2025-07-30", title="Özel bölüm"),
        _chunk("7", "A-K1", "2025-07-30", report_date="2025-06-30"),
        _chunk("1A", "A-K2", "2026-07-30", title="Risk Factors (kayıt)",
               report_date="2026-06-30"),
        _chunk("1A", "A-K1", "2025-07-30", text="supplier again"),
        _chunk("3Z", "A-K2", "2026-07-30"),
        _chunk("7", "A-Q", "2026-10-28", form="10-Q", text="duplicate accession"),
    ]
    out = searched_scope(chunks, top_k=5)
    assert set(out) == SEARCHED_KEYS
    assert out["sections"] == [
        {"code": "1A", "title": "Risk Factors (kayıt)"},  # kayıttaki başlık öncelikli
        {"code": "7", "title": SECTION_TITLES["7"]},
        {"code": "2", "title": SECTION_TITLES["2"]},
        {"code": "9X", "title": "Özel bölüm"},
        {"code": "3Z", "title": None},
    ]
    assert out["documents"] == [
        {"form": "10-Q", "filing_date": "2026-10-28", "report_date": "2026-09-30",
         "accession_no": "A-Q"},
        {"form": "10-K", "filing_date": "2026-07-30", "report_date": "2026-06-30",
         "accession_no": "A-K2"},
        {"form": "10-K", "filing_date": "2025-07-30", "report_date": None,
         "accession_no": "A-K1"},  # ilk görülen parçanın report_date'i yok → None
    ]
    assert out["chunks"] == 7 and out["top_k"] == 5


def test_fr10_searched_scope_empty_and_missing_fields():
    """Kabul 3: boş kapsam; report_date / filing_date alanı olmayan parça."""
    assert searched_scope([], 3) == {"sections": [], "documents": [], "chunks": 0, "top_k": 3}
    bare = {"section": "1A", "accession_no": "X-1", "form": "10-K", "embedding": [1.0]}
    out = searched_scope([bare], 5)
    assert out["sections"] == [{"code": "1A", "title": SECTION_TITLES["1A"]}]
    assert out["documents"] == [{"form": "10-K", "filing_date": None, "report_date": None,
                                 "accession_no": "X-1"}]


def test_fr10_searched_present_in_every_mode(kw_chunks):
    """Kabul 3 (FR-10, NFR-07): `searched` llm, extractive ve not_found modlarında var;
    `chunks` uyumlu parça sayısı (tekilleştirmeden önce), `top_k` parametre."""
    emb = KeywordEmbedder()
    dup = [*kw_chunks, {**kw_chunks[0], "chunk_id": 999}]  # tekilleştirmede elenecek kopya
    outs = {
        "llm": answer_question("Supplier and semiconductor risks?", dup, emb, FakeLLM(),
                               top_k=4, min_similarity=0.3),
        "extractive": answer_question("supplier semiconductor", dup, emb, None, top_k=4),
        "not_found": answer_question("Zebra nedir?", dup, emb, None, top_k=4),
    }
    for mode, out in outs.items():
        assert out["mode"] == mode
        searched = out["searched"]
        assert set(searched) == SEARCHED_KEYS
        assert searched["chunks"] == len(dup) and searched["top_k"] == 4
        assert [s["code"] for s in searched["sections"]] == ["1A", "7"]
        assert [s["title"] for s in searched["sections"]] == [SECTION_TITLES["1A"],
                                                             SECTION_TITLES["7"]]
        assert searched["documents"] == [{"form": "10-K", "filing_date": "2026-02-20",
                                          "report_date": None, "accession_no": ACCESSION}]


def test_fr10_searched_empty_on_embedding_mismatch_and_no_chunks(kw_chunks):
    """Kabul 3: uyumsuz gömmede (ve hiç parça yokken) kapsam boş, chunks 0; cevap Ö1 cümlesi."""
    empty = {"sections": [], "documents": [], "chunks": 0, "top_k": 5}
    mismatched = [{**c, "embedding": np.ones(3, dtype=np.float32)} for c in kw_chunks]
    out = answer_question("supplier", mismatched, KeywordEmbedder(), None)
    assert out["warning"] and out["searched"] == empty and out["answer"] == NO_TEXT_ANSWER
    none = answer_question("supplier", [], KeywordEmbedder(), None)
    assert none["searched"] == empty and none["answer"] == NO_TEXT_ANSWER


def test_fr10_searched_counts_only_compatible_chunks(kw_chunks):
    """Kapsam uyumluluk süzgecinden sonradır: başka modelle gömülen parça sayılmaz."""
    other = {**kw_chunks[0], "chunk_id": 5000, "embedding_model": "other-model",
             "section": "2", "accession_no": "OTHER-ACC"}
    out = answer_question("supplier semiconductor", [*kw_chunks, other], KeywordEmbedder(), None)
    assert out["searched"]["chunks"] == len(kw_chunks)
    assert "2" not in [s["code"] for s in out["searched"]["sections"]]
    assert [d["accession_no"] for d in out["searched"]["documents"]] == [ACCESSION]


def test_fr10_searched_with_hashing_embedder():
    """Hashing gömücüsü (pencere vektörleri) ile de kapsam aynı kuralla döner."""
    chunks = make_chunks(HashingEmbedder())
    out = answer_question("Yarın hava nasıl olacak?", chunks, HashingEmbedder(), None)
    assert out["mode"] == "not_found" and out["answer"] == NOT_FOUND_ANSWER
    assert out["searched"]["chunks"] == len(chunks)
