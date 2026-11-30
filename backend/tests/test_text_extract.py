"""FR-07: HTML temizleme, bölüm ayıklama, cümle/paragraf bölme ve parçalama testleri."""

import pathlib

import pytest

from finsight.text_extract import (
    SECTION_TITLES,
    chunk_text,
    content_sentences,
    extract_sections,
    html_to_text,
    is_heading_like,
    split_paragraphs,
    split_sentences,
)

NLP = pathlib.Path(__file__).parent / "fixtures" / "nlp"


def text_of(name: str) -> str:
    return html_to_text((NLP / name).read_bytes())


# --------------------------------------------------------------------------- html_to_text


def test_html_to_text_removes_hidden_xbrl_scripts_and_display_none():
    for name in ("kestrel_10k.html", "kestrel_10q.html"):
        text = text_of(name)
        assert "HIDDENXBRLTOKEN" not in text  # ix:header (display:none içinde ve tek başına)
        assert "HIDDENCONTEXTTOKEN" not in text
        assert "SECRETHIDDENSPAN" not in text  # satır içi display:none
        assert "SCRIPTTOKEN" not in text and "font-family" not in text
        assert "kstr-2025" not in text  # <title>


def test_html_to_text_keeps_visible_inline_xbrl_and_table_cells_separated():
    text = text_of("kestrel_10k.html")
    assert "Net revenue $ 1,234.5 $ 1,102.2" in text  # hücreler boşlukla, &nbsp; normalize
    assert "Operating income 187.3 160.9" in text
    assert "\xa0" not in text and "  " not in text


def test_html_to_text_nbsp_heading_and_block_lines():
    text = text_of("kestrel_10k.html")
    assert "\nItem 1A. Risk Factors\n" in text
    assert "UNITED STATES\nSECURITIES AND EXCHANGE COMMISSION" in text  # <br/> → satır sonu
    lines = text.split("\n")
    assert "9" not in lines and "Table of Contents" not in lines  # sayfa numarası/bağlantı


def test_html_to_text_decodes_bytes_with_latin1_fallback():
    html = "<p>Caf\xe9 revenue rose.</p>".encode("latin-1")
    assert html_to_text(html) == "Café revenue rose."
    assert html_to_text("<p>a</p><div>b<br>c</div>") == "a\n\nb\nc"
    assert html_to_text(b"\xef\xbb\xbf<p>UTF-8 \xc3\xa7</p>") == "UTF-8 ç"


def test_html_to_text_handles_deeply_nested_tags():
    html = "<font>" * 3000 + "deep text" + "</font>" * 3000
    assert html_to_text(html) == "deep text"


# --------------------------------------------------------------------------- extract_sections


def test_10k_sections_skip_toc_and_pick_real_bodies():
    text = text_of("kestrel_10k.html")
    sections = extract_sections(text, "10-K")
    assert set(sections) == {"1A", "7"}

    risk = sections["1A"]
    assert risk["item_code"] == "1A" and risk["title"] == SECTION_TITLES["1A"] == "Risk Faktörleri"
    assert risk["text"] == text[risk["char_start"]:risk["char_end"]]
    assert risk["text"].startswith("Risks Related to Our Business")
    assert risk["text"].endswith("could adversely affect our net income.")
    assert "Unresolved Staff Comments" not in risk["text"]
    assert "Cybersecurity" not in risk["text"]
    assert len(risk["text"].split()) > 200

    mdna = sections["7"]  # "ITEM 7 —" varyasyonu, büyük harf
    assert mdna["title"] == "Yönetimin Değerlendirmesi (MD&A)"
    assert mdna["text"].startswith("The following discussion should be read")
    assert "Net revenue $ 1,234.5" in mdna["text"]
    assert mdna["text"].endswith("for at least the next twelve months.")
    assert "QUANTITATIVE AND QUALITATIVE" not in mdna["text"]


def test_10q_mdna_in_part_i_and_risk_factors_in_part_ii():
    text = text_of("kestrel_10q.html")
    sections = extract_sections(text, "10-Q")
    assert set(sections) == {"2", "1A"}
    mdna = sections["2"]  # "Item 2:" varyasyonu
    assert mdna["text"].startswith("Net revenue for the third quarter of 2025")
    assert "repurchased" not in mdna["text"]  # Part II Item 2 (Unregistered Sales) değil
    assert "Controls and Procedures" not in mdna["text"]
    risk = sections["1A"]  # "Item 1A" + satır sonu + "Risk Factors"
    assert risk["text"].startswith("Except as described below")
    assert risk["text"].endswith("outside the U.S.")
    assert "repurchased" not in risk["text"]
    assert risk["char_start"] > mdna["char_end"]


def test_amendment_forms_use_same_rules():
    text = text_of("kestrel_10k.html")
    assert extract_sections(text, "10-K/A").keys() == {"1A", "7"}
    q = text_of("kestrel_10q.html")
    assert extract_sections(q, "10-q/a").keys() == {"2", "1A"}
    assert extract_sections(text, "8-K") == {}
    assert extract_sections("", "10-K") == {}


def test_smaller_reporting_company_not_applicable_risk_section_is_omitted():
    sections = extract_sections(text_of("wren_small_10k.html"), "10-K")
    assert "1A" not in sections  # "ITEM 1A: RISK FACTORS" → "Not applicable."
    assert sections["7"]["text"].startswith("Revenue decreased 18%")  # "Item 7 -" varyasyonu
    assert "going concern" in sections["7"]["text"]


@pytest.mark.parametrize(
    "heading",
    ["ITEM 1A. RISK FACTORS", "Item 1A: Risk Factors", "Item 1A — Risk Factors",
     "Item 1A - Risk Factors", "Item 1A\nRisk Factors", "item  1a.   risk factors",
     "Part I, Item 1A. Risk Factors"],
)
def test_heading_variations(heading):
    body = " ".join(["Demand for our products may decline sharply."] * 10)
    text = f"Item 1A. Risk Factors 12\nItem 1B. Unresolved Staff Comments 20\n\n{heading}\n\n{body}\n\nItem 1B. Unresolved Staff Comments\n\nNone."
    section = extract_sections(text, "10-K")["1A"]
    assert section["text"] == body


def test_risk_section_ends_at_item_2_when_1b_and_1c_missing():
    body = " ".join(["Competition could reduce our market share and margins."] * 5)
    text = f"Item 1A. Risk Factors\n\n{body}\n\nItem 2. Properties\n\nWe lease our office."
    assert extract_sections(text, "10-K")["1A"]["text"] == body


def test_mdna_ends_at_item_8_without_7a():
    body = " ".join(["Revenue grew because of higher unit volumes in Asia."] * 5)
    text = f"Item 7. Management's Discussion and Analysis\n\n{body}\n\nItem 8. Financial Statements"
    assert extract_sections(text, "10-K")["7"]["text"] == body


def test_long_not_applicable_mention_does_not_drop_real_section():
    body = " ".join(["Our results may fluctuate and certain disclosures are not applicable."] * 30)
    text = f"Item 1A. Risk Factors\n\n{body}\n\nItem 1B. Unresolved Staff Comments"
    assert "1A" in extract_sections(text, "10-K")


# --------------------------------------------------------------------------- cümle / paragraf


def test_split_sentences_keeps_abbreviations_together():
    text = (
        "Sales in the U.S. rose 5%. Acme Inc. reported results, e.g. higher margins, i.e. better "
        "mix. See Note No. 4 for details. Mr. Smith and Dr. Jones vs. the board approx. agreed. "
        "Ok. Is demand strong? Yes it is strong!"
    )
    assert split_sentences(text) == [
        "Sales in the U.S. rose 5%.",
        "Acme Inc. reported results, e.g. higher margins, i.e. better mix.",
        "See Note No. 4 for details.",
        "Mr. Smith and Dr. Jones vs. the board approx. agreed.",
        "Is demand strong?",
        "Yes it is strong!",
    ]


def test_split_sentences_drops_short_and_cuts_long():
    assert split_sentences("Overview\nNet revenue increased 12% in 2025.") == [
        "Net revenue increased 12% in 2025."
    ]
    long_sentence = "word " * 600 + "end."
    parts = split_sentences(long_sentence)
    assert len(parts) > 1 and all(len(p) <= 1000 for p in parts)
    assert sum(len(p.split()) for p in parts) == 601


def test_split_paragraphs_merges_short_heading_into_next():
    text = (
        "Risks Related to Our Business\n\nWe depend on a small number of customers for most of "
        "our revenue.\n\nWe rely on key suppliers for semiconductors and other critical parts."
    )
    assert split_paragraphs(text) == [
        "Risks Related to Our Business. We depend on a small number of customers for most of our revenue.",
        "We rely on key suppliers for semiconductors and other critical parts.",
    ]


def test_split_paragraphs_heading_becomes_its_own_sentence():
    """R2: başlık sonraki cümleye yapışmaz; başlık benzeri cümle içerik cümlesi sayılmaz."""
    text = ("Risk Factors\n\nRisks Related to Our Business:\n\nOur revenue depends on a small "
            "number of customers and any loss could hurt results.\n\nGeneral Risks.\n\n"
            "We may be affected by changes in tax laws in the jurisdictions where we operate.")
    paras = split_paragraphs(text)
    assert paras[0].startswith("Risk Factors. Risks Related to Our Business. Our revenue")
    assert paras[1].startswith("General Risks. We may be affected")  # zaten noktalı
    assert split_sentences(paras[0])[:2] == ["Risks Related to Our Business.",
                                            "Our revenue depends on a small number of "
                                            "customers and any loss could hurt results."]
    assert content_sentences(paras[0]) == [
        "Our revenue depends on a small number of customers and any loss could hurt results."]
    assert content_sentences(paras[1]) == [
        "We may be affected by changes in tax laws in the jurisdictions where we operate."]


def test_is_heading_like():
    for heading in ("Risks Related to Our Business", "Risks Related to Our Business.",
                    "General Risks", "Competition in our industry", "Overview of results:",
                    "RISKS RELATING TO REGULATION"):
        assert is_heading_like(heading), heading
    for sentence in ("Net revenue increased 12% in 2025.", "Is demand strong?",
                     "We may fail.", "Our revenue depends on few customers.",
                     "We rely on key suppliers for semiconductors and other critical parts "
                     "in many regions."):
        assert not is_heading_like(sentence), sentence


def test_split_paragraphs_hard_wrapped_text_and_single_newlines():
    wrapped = "Our revenue depends on a few large customers\nand any loss could hurt results.\n\nNone"
    assert split_paragraphs(wrapped) == [
        "Our revenue depends on a few large customers and any loss could hurt results. None"
    ]
    lines = "First paragraph has enough words to stand alone here.\nSecond paragraph also has enough words in it."
    assert len(split_paragraphs(lines)) == 2
    assert split_paragraphs("   ") == []


def test_chunk_text_respects_target_overlap_and_paragraphs():
    paras = [" ".join(f"p{i}w{j}" for j in range(100)) for i in range(7)]
    text = "\n\n".join(paras)
    chunks = chunk_text(text, target_words=350, overlap_words=50)
    assert len(chunks) == 3
    first = chunks[0].split()
    assert len(first) == 300 and first[-1] == "p2w99"  # paragraf bölünmedi
    second = chunks[1].split()
    assert second[:50] == first[-50:]  # örtüşme
    assert "p3w0" in second and len(second) <= 350
    all_words = set(" ".join(chunks).split())
    assert all_words == set(text.split())


def test_chunk_text_splits_oversized_paragraph():
    sentence = "The company faces significant competition in every market it serves."
    big = " ".join([sentence] * 60)  # ~600 kelime tek paragraf
    chunks = chunk_text(big, target_words=200, overlap_words=20)
    assert len(chunks) >= 3
    assert all(len(c.split()) <= 220 for c in chunks)
    assert chunk_text("", 100, 10) == []
    with pytest.raises(ValueError):
        chunk_text("x", target_words=10, overlap_words=10)


# --------------------------------------------------------------------------- başlık benzeri satır (Y1/D4)

_FILL = " ".join(["Demand for our products may decline and our results could suffer materially."] * 30)
_BUS = " ".join(["We design and sell industrial products to customers worldwide every year."] * 60)
_MD = " ".join(["Revenue increased primarily due to higher volumes and favorable pricing."] * 30)
_TOC = (
    "<table><tr><td>Item 1.</td><td>Business</td><td>3</td></tr>"
    "<tr><td>Item 1A.</td><td>Risk Factors</td><td>8</td></tr>"
    "<tr><td>Item 1B.</td><td>Unresolved Staff Comments</td><td>15</td></tr>"
    "<tr><td>Item 7.</td><td>Management’s Discussion and Analysis of Financial Condition and "
    "Results of Operations</td><td>20</td></tr>"
    "<tr><td>Item 7A.</td><td>Quantitative and Qualitative Disclosures About Market Risk</td>"
    "<td>30</td></tr><tr><td>Item 8.</td><td>Financial Statements</td><td>31</td></tr></table>"
)
_MDNA_HEAD = (
    "<p>Item 7. Management’s Discussion and Analysis of Financial Condition and Results of "
    "Operations</p>"
)


def _doc(risk_extra="", mdna_extra="", bus_extra="", risk_head="<p>Item 1A. Risk Factors</p>",
         mdna_head=_MDNA_HEAD, bus_head="<p>Item 1. Business</p>"):
    return (
        f"<html><body>{_TOC}<p>PART I</p>{bus_head}<p>{_BUS}</p>{bus_extra}"
        f"{risk_head}<p>{_FILL}</p>{risk_extra}<p>Final risk sentence here for the end.</p>"
        "<p>Item 1B. Unresolved Staff Comments</p><p>None.</p><p>Item 2. Properties</p>"
        "<p>We lease offices in many places around the world today.</p>"
        f"<p>PART II</p>{mdna_head}<p>{_MD}</p>{mdna_extra}<p>Final MD&amp;A sentence for the end.</p>"
        "<p>ITEM 7A. QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK</p>"
        "<p>Interest rate risk is limited.</p><p>Item 8. Financial Statements</p>"
        "<p>See the statements.</p></body></html>"
    )


def _sections(html: str) -> dict:
    return extract_sections(html_to_text(html), "10-K")


def test_risk_section_not_cut_by_part_ii_cross_reference():
    # Gözden geçirici senaryo 1: "Part II, Item 7 of this report ..." PART II başlığı değildir.
    extra = ("<p>Part II, Item 7 of this report discusses how these risks have affected our "
             f"results in recent periods.</p><p>{_FILL}</p>")
    risk = _sections(_doc(risk_extra=extra))["1A"]["text"]
    assert "Part II, Item 7 of this report" in risk
    assert risk.endswith("Final risk sentence here for the end.")


def test_mdna_not_cut_by_item_8_cross_reference():
    # Senaryo 2: "Item 8 of this Form 10-K contains ..." bitiş başlığı değildir.
    extra = ("<p>Item 8 of this Form 10-K contains the notes referenced in this discussion of "
             f"liquidity.</p><p>{_MD}</p>")
    mdna = _sections(_doc(mdna_extra=extra))["7"]["text"]
    assert "Item 8 of this Form 10-K contains" in mdna
    assert mdna.endswith("Final MD&A sentence for the end.")
    assert "QUANTITATIVE" not in mdna


def test_wrapped_cross_reference_in_item_1_is_not_risk_heading():
    # Senaryo 3b: Item 1 başında <br> ile satır başına düşen "Item 1A. Risk Factors, of this ...".
    xref = ("<p>For more information about the risks we face, see Part I,<br>Item 1A. Risk "
            "Factors, of this Annual Report on Form 10-K.</p>")
    sections = _sections(_doc(bus_head="<p>Item 1. Business</p>" + xref))
    risk = sections["1A"]["text"]
    assert risk.startswith("Demand for our products may decline")
    assert "We design and sell industrial products" not in risk
    assert "Annual Report on Form 10-K" not in risk


def test_wrapped_item_2_cross_reference_does_not_end_risk_section():
    # Senaryo 10: "Item 2. Properties, and damage to them ..." bitiş başlığı değildir.
    extra = ("<p>Our facilities are described under<br>Item 2. Properties, and damage to them "
             f"could disrupt operations.</p><p>{_FILL}</p>")
    risk = _sections(_doc(risk_extra=extra))["1A"]["text"]
    assert "and damage to them could disrupt operations." in risk
    assert risk.endswith("Final risk sentence here for the end.")
    assert len(risk.split()) > 700


@pytest.mark.parametrize(
    "risk_head",
    ["<p>Item 1 A. Risk Factors</p>", "<p>ITEM 1 A — RISK FACTORS</p>",
     "<table><tr><td>Item 1A</td><td>—</td><td>Risk Factors</td></tr></table>",
     "<p>PART I — ITEM 1A. RISK FACTORS</p>"],
)
def test_risk_heading_spacing_variants(risk_head):
    risk = _sections(_doc(risk_head=risk_head))["1A"]["text"]
    assert risk.startswith("Demand for our products may decline")
    assert risk.endswith("Final risk sentence here for the end.")


@pytest.mark.parametrize("apos", ["’", "'", "´", "ʼ", "`"])
def test_mdna_heading_apostrophe_variants(apos):
    head = f"<p>Item 7. Management{apos}s Discussion and Analysis</p>"
    mdna = _sections(_doc(mdna_head=head))["7"]["text"]
    assert mdna.startswith("Revenue increased primarily")
    assert mdna.endswith("Final MD&A sentence for the end.")


def test_body_sentence_on_heading_line_is_kept_in_section():
    head = "<p><b>Item 1A. Risk Factors</b> Investing in our stock involves a high degree of risk.</p>"
    risk = _sections(_doc(risk_head=head))["1A"]["text"]
    assert risk.startswith("Investing in our stock involves a high degree of risk.")
    head7 = ("<p>Item 7. Management’s Discussion and Analysis of Financial Condition and Results "
             "of Operations The following discussion should be read with our statements.</p>")
    mdna = _sections(_doc(mdna_head=head7))["7"]["text"]
    assert mdna.startswith("The following discussion should be read with our statements.")


def test_split_title_heading_and_toc_rows_are_skipped():
    head = ("<div>Item 7.</div><div>Management’s Discussion and Analysis of Financial Condition "
            "and Results of Operations</div>")
    sections = _sections(_doc(mdna_head=head))
    assert sections["7"]["text"].startswith("Revenue increased primarily")
    # içindekiler satırı (Item 1A → Item 1B arası 0 kelime) seçilmez
    assert sections["1A"]["char_start"] > html_to_text(_doc()).index("PART I")


# --------------------------------------------------------------------------- FR-07 çapraz referans
# Intel tarzı 10-K: gövdede "Item 1A" / "Item 7" başlığı yok; bölümler kendi adlarıyla başlar,
# madde yerleri raporun sonundaki "Form 10-K Cross-Reference Index" tablosunda sayfa numarasıyla
# verilir. Eski davranış: Item 7 = 17 kelimelik dizin satırları, Item 1A bulunamıyordu.


def _prose(tag: str, n: int = 40) -> str:
    """`n` paragraflık (12 kelime/paragraf) sentetik düzyazı."""
    return "".join(
        f"<p>The {tag} discussion covers topic number {i} and its expected effect on results.</p>"
        for i in range(n)
    )


def _cross_ref_10k(risk_body: bool = True, mdna_body: bool = True,
                   after_risk: str = "Other Key Information") -> str:
    toc = ("<p>Page</p><p>Overview 3</p><p>Management's Discussion and Analysis</p>"
           "<p>Consolidated Results of Operations 5</p><p>Liquidity and Capital Resources 9</p>"
           f"<p>Risk Factors 12</p><p>{after_risk} 20</p><p>Financial Statements 22</p>")
    mdna = ("<p>Management's Discussion and Analysis</p>"
            + _prose("MDNABODY", 30) + "<p>MD&amp;A 8</p>" + _prose("MDNABODY", 10)
            + "<p>MD&amp;A 11</p>") if mdna_body else ""
    risk = ("<p>Risk Factors</p>" + _prose("RISKBODY", 30) + "<p>Risk Factors 13</p>"
            + _prose("RISKBODY", 10) + "<p>Risk Factors 19</p>") if risk_body else ""
    index = ("<p>Form 10-K Cross-Reference Index</p><p>Item Number Item</p><p>Part I</p>"
             "<p>Item 1A. Risk Factors Pages 12-19</p>"
             "<p>Item 1B. Unresolved Staff Comments None</p><p>Part II</p>"
             "<p>Item 7. Management's Discussion and Analysis of Financial Condition and "
             "Results of Operations:</p>"
             "<p>Liquidity and capital resources Pages 9-11</p>"
             "<p>Results of operations Pages 5-9</p>"
             "<p>Critical accounting estimates Pages 10-11, 30-32</p>"
             "<p>Item 7A. Quantitative and Qualitative Disclosures About Market Risk Page 21</p>"
             "<p>Item 8. Financial Statements and Supplementary Data Pages 22-40</p>")
    return ("<html><body>" + toc + "<p>Overview</p>" + _prose("OVERVIEW", 5) + mdna + risk
            + f"<p>{after_risk}</p>" + _prose("OTHERKEY", 5)
            + "<p>Financial Statements</p>" + _prose("STATEMENTS", 5) + index + "</body></html>")


def test_fr07_cross_reference_index_is_not_a_section_and_bare_titles_are_used():
    text = html_to_text(_cross_ref_10k())
    sections = extract_sections(text, "10-K")
    assert set(sections) == {"1A", "7"}
    mdna, risk = sections["7"]["text"], sections["1A"]["text"]
    assert mdna.startswith("The MDNABODY discussion covers topic number 0")
    assert "RISKBODY" not in mdna and "Pages" not in mdna and "OVERVIEW" not in mdna
    assert risk.startswith("The RISKBODY discussion covers topic number 0")
    assert "OTHERKEY" not in risk and "Pages" not in risk
    # Sondaki sayfa üst bilgisi ("Risk Factors 19", "MD&A 11") bölüme dahil değildir.
    assert risk.endswith("results.") and mdna.endswith("results.")
    for s in sections.values():
        assert text[s["char_start"]:s["char_end"]] == s["text"]


def test_fr07_next_title_from_toc_ends_risk_section():
    # Intel 2024: risk faktörlerinden sonra sabit listede olmayan "Sales and Marketing" gelir;
    # bitiş başlığı içindekilerden ("Risk Factors 12" → "Sales and Marketing 20") çıkarılır.
    text = html_to_text(_cross_ref_10k(after_risk="Sales and Marketing"))
    risk = extract_sections(text, "10-K")["1A"]["text"]
    assert "OTHERKEY" not in risk and risk.endswith("results.")


def test_fr07_cross_reference_only_returns_no_fake_short_section():
    # Gövdede bölüm yoksa dizin satırları ("Results of operations Pages 5-9") bölüm sayılmaz:
    # eksik veri sıfır değildir; sahte kısa bölüm üretilmez.
    text = html_to_text(_cross_ref_10k(risk_body=False, mdna_body=False))
    assert extract_sections(text, "10-K") == {}


def test_fr07_toc_rows_and_short_index_section_are_skipped_for_real_section():
    toc = ("<p>Item 1A. Risk Factors 5</p><p>Item 1B. Unresolved Staff Comments 9</p>"
           "<p>Item 7. Management's Discussion and Analysis 10</p>"
           "<p>Overview 10</p><p>Results of Operations 11</p><p>Liquidity 12</p>"
           "<p>Item 7A. Quantitative and Qualitative Disclosures About Market Risk 14</p>")
    body = ("<p>Item 1A. Risk Factors</p>" + _prose("RISKBODY", 25)
            + "<p>Item 1B. Unresolved Staff Comments</p><p>None.</p>"
            + "<p>Item 7. Management's Discussion and Analysis</p>" + _prose("MDNABODY", 25)
            + "<p>Item 7A. Quantitative and Qualitative Disclosures About Market Risk</p>"
            + _prose("MARKETRISK", 3))
    sections = extract_sections(html_to_text(f"<html><body>{toc}{body}</body></html>"), "10-K")
    assert sections["7"]["text"].startswith("The MDNABODY")
    assert "Overview 10" not in sections["7"]["text"]
    assert sections["1A"]["text"].startswith("The RISKBODY")


_JPM_LIKE = (
    "<html><body><p>Item 7. Management's Discussion and Analysis of Financial Condition"
    " and Results of Operations.</p><p>Management's discussion and analysis of financial"
    " condition and results of operations, entitled “Management's discussion and"
    " analysis,” appears on pages 46–160. Such information should be read with"
    " the Consolidated Financial Statements.</p>"
    "<p>Item 7A. Quantitative and Qualitative Disclosures About Market Risk.</p>"
    + _prose("MARKETRISK", 3)
    + "<p>Management's discussion and analysis:</p><p>Introduction 46</p>"
    "<p>Executive Overview 47</p><p>Credit Portfolio 111</p>"
    "<p>Management’s discussion and analysis</p>" + _prose("MDNABODY", 30)
    + "<p>160 JPMorgan Chase &amp; Co./2025 Form 10-K</p>"
    "<p>Management's report on internal control over financial reporting</p>"
    + _prose("ICFR", 5) + "</body></html>"
)


def test_fr07_page_pointer_item_falls_back_to_bare_title_body():
    # JPM 10-K: "Item 7" yalnızca "... appears on pages 46–160" der; asıl MD&A gövdesi
    # kendi başlığıyla gelir ve "Management's report on internal control" ile biter.
    mdna = extract_sections(html_to_text(_JPM_LIKE), "10-K")["7"]["text"]
    assert mdna.startswith("The MDNABODY") and "ICFR" not in mdna
    assert "appears on pages" not in mdna and "Form 10-K" not in mdna
    assert "Introduction 46" not in mdna  # içindekiler grup başlığı aday değildir


def test_fr07_page_pointer_without_body_is_omitted():
    pointer_only = _JPM_LIKE.split("<p>Management's discussion and analysis:</p>")[0]
    assert "7" not in extract_sections(html_to_text(pointer_only + "</body></html>"), "10-K")


def test_fr07_short_no_material_change_10q_risk_section_is_kept():
    # Regresyon (NFLX/WVE 10-Q): 30-40 kelimelik "önemli değişiklik yok" bölümü gerçek bir
    # bölümdür; kısa-bölüm eşiği onu atmaz ve başlık yedeğine geçilmez.
    html = ("<html><body><p>PART I</p><p>Item 2. Management's Discussion and Analysis</p>"
            + _prose("MDNABODY", 25)
            + "<p>Item 3. Quantitative and Qualitative Disclosures About Market Risk</p>"
            + _prose("MARKETRISK", 2) + "<p>PART II</p><p>Item 1A. Risk Factors</p>"
            "<p>There have been no material changes from the risk factors previously disclosed"
            " under the heading Risk Factors in the Annual Report on Form 10-K for the year"
            " ended December 31, 2025.</p>"
            "<p>Item 2. Unregistered Sales of Equity Securities and Use of Proceeds</p>"
            "<p>None.</p><p>Risk Factors</p>" + _prose("STRAY", 25) + "<p>Exhibits</p>"
            "</body></html>")
    sections = extract_sections(html_to_text(html), "10-Q")
    assert sections["1A"]["text"].startswith("There have been no material changes")
    assert "STRAY" not in sections["1A"]["text"]


def test_fr07_financial_table_rows_do_not_make_mdna_index_like():
    # Regresyon (bench_pipeline sentetik 10-K): sayıyla biten tablo satırları
    # ("Line item 7 $ 856,357 $ 625,603") çapraz referans dizini satırı sayılmaz.
    rows = "".join(f"<tr><td>Line item {i}</td><td>$ 856,357</td><td>$ 625,603</td></tr>"
                   for i in range(60))
    html = ("<html><body><p>Item 7. Management's Discussion and Analysis</p>"
            + _prose("MDNABODY", 5) + f"<table>{rows}</table>" + _prose("MDNABODY", 5)
            + "<p>Item 7A. Quantitative and Qualitative Disclosures About Market Risk</p>"
            + "</body></html>")
    assert "7" in extract_sections(html_to_text(html), "10-K")


def test_fr07_trailing_page_header_lines_are_trimmed():
    html = ("<html><body><p>Item 1A. Risk Factors</p>" + _prose("RISKBODY", 25)
            + "<p>Apple Inc. | 2026 Form 10-K | 19</p><p>PART I</p><p>Item 1B, 1C</p>"
            "<p>Item 1B. Unresolved Staff Comments</p><p>None.</p></body></html>")
    risk = extract_sections(html_to_text(html), "10-K")["1A"]["text"]
    assert risk.endswith("expected effect on results.")


# --------------------------------------------------------------------------- FR-07 inceleme turu
# Bağımsız incelemede bulunan durumlar: çıplak başlık yedeği Part II kısıtını ve boş "Item"
# bölümlerini yok saymamalı; tek sayılı tablo satırları ve gerçek son satırlar korunmalı;
# bitiş başlıkları bölüm içi alt başlıklarla çakışmamalı.


_EMPTY_BODIES = ["None.", "None", "Not applicable.", "Not applicable", "N/A", "(a)"]


def _empty_items(empty: str, layout: str, items: list[tuple[str, str]]) -> str:
    """Boş maddeler: ayrı paragraf ("Item 1A. Risk Factors" / "None") veya aynı tablo satırı
    ("Item 1A." | "Risk Factors" | "None")."""
    if layout == "paragraph":
        return "".join(f"<p>Item {no}. {title}</p><p>{empty}</p>" for no, title in items)
    rows = "".join(f"<tr><td>Item {no}.</td><td>{title}</td><td>{empty}</td></tr>"
                   for no, title in items)
    return f"<table>{rows}</table>"


@pytest.mark.parametrize("layout", ["paragraph", "table"])
@pytest.mark.parametrize("empty", _EMPTY_BODIES)
def test_fr07_10q_bare_fallback_respects_part_ii_and_empty_item(empty, layout):
    # Part I MD&A içinde tek satırlık "Risk Factors" alt başlığı + "Legal Proceedings";
    # Part II'de "Item 1A. Risk Factors / None" (noktalı/noktasız, tablo satırında) → 1A
    # döndürülmez (MD&A metni 1A olamaz). Part II'nin ilk satırları "… None" olsa da Part II
    # gerçek başlıktır, içindekiler sayılıp atlanmaz.
    html = ("<html><body><p>PART I</p><p>Item 2. Management's Discussion and Analysis</p>"
            + _prose("MDNABODY", 10) + "<p>Risk Factors</p>" + _prose("MDNARISK", 25)
            + "<p>Legal Proceedings</p>" + _prose("MDNALEGAL", 5)
            + "<p>Item 3. Quantitative and Qualitative Disclosures About Market Risk</p>"
            + _prose("MARKETRISK", 2) + "<p>PART II - OTHER INFORMATION</p>"
            + _empty_items(empty, layout, [("1", "Legal Proceedings"), ("1A", "Risk Factors")])
            + "<p>Item 6. Exhibits</p>" + _prose("EXHIBITS", 2) + "</body></html>")
    sections = extract_sections(html_to_text(html), "10-Q")
    assert "1A" not in sections
    assert "MDNARISK" in sections["2"]["text"]


def test_fr07_part_ii_with_empty_first_items_is_real_part_ii():
    # "PART II" + "Item 1. Legal Proceedings None" + "Item 1A. Risk Factors None": sayfa
    # göstergesi yok → gerçek Part II. Sayfa göstergeli satırlar ("Pages 24 - 28") ise dizindir.
    from finsight.text_extract import _first_part_ii
    real = ("Part I body.\nPART II\nItem 1. Legal Proceedings None\n"
            "Item 1A. Risk Factors None\nItem 6. Exhibits\n")
    assert _first_part_ii(real) == real.index("PART II")
    index = ("Part I body.\nPart II - Other Information\nItem 1. Legal Proceedings Pages 24 - 28\n"
             "Item 1A. Risk Factors Page 45\n")
    assert _first_part_ii(index) is None


def test_fr07_10q_bare_fallback_only_searches_part_ii():
    # Part II'de 1A maddesi hiç yok; yedek Part I'deki "Risk Factors" alt başlığını almaz.
    html = ("<html><body><p>PART I</p><p>Item 2. Management's Discussion and Analysis</p>"
            + _prose("MDNABODY", 10) + "<p>Risk Factors</p>" + _prose("MDNARISK", 25)
            + "<p>Legal Proceedings</p>" + _prose("MDNALEGAL", 5)
            + "<p>Item 3. Quantitative and Qualitative Disclosures About Market Risk</p>"
            + _prose("MARKETRISK", 2) + "<p>PART II - OTHER INFORMATION</p>"
            "<p>Item 6. Exhibits</p>" + _prose("EXHIBITS", 2) + "</body></html>")
    assert "1A" not in extract_sections(html_to_text(html), "10-Q")


@pytest.mark.parametrize("layout", ["paragraph", "table"])
@pytest.mark.parametrize("empty", _EMPTY_BODIES)
def test_fr07_10k_not_applicable_item_does_not_fall_back_to_bare_title(empty, layout):
    # Küçük şirket: "Item 1A. Risk Factors / Not applicable" (noktalı/noktasız, tablo
    # satırında). Belgede başka yerde geçen çıplak "Risk Factors" başlığı (ör. ileriye dönük
    # ifadeler bölümünde) 1A sayılmaz.
    html = ("<html><body><p>Risk Factors</p>" + _prose("FORWARD", 25)
            + "<p>Properties</p>" + _prose("PROPS", 5)
            + _empty_items(empty, layout, [("1A", "Risk Factors")])
            + "<p>Item 1B. Unresolved Staff Comments</p><p>None.</p>"
            "<p>Item 7. Management's Discussion and Analysis</p>" + _prose("MDNABODY", 25)
            + "<p>Item 7A. Quantitative and Qualitative Disclosures About Market Risk</p>"
            + "</body></html>")
    sections = extract_sections(html_to_text(html), "10-K")
    assert "1A" not in sections and sections["7"]["text"].startswith("The MDNABODY")


def test_fr07_10q_mdna_bare_title_fallback():
    # Intel 10-Q: Part I Item 2 başlığı yok; MD&A kendi adıyla başlar ve "Risk Factors and
    # Other Key Information" grubunda biter. Tek "Part II" satırı sondaki dizindedir.
    html = ("<html><body><p>Management's Discussion and Analysis (MD&amp;A)</p>"
            "<p>Operating Segments Trends and Results 33</p><p>Liquidity 43</p>"
            "<p>Risk Factors and Other Key Information</p><p>Risk Factors 45</p>"
            "<p>Quantitative and Qualitative Disclosures About Market Risk 45</p>"
            "<p>Financial Statements</p>" + _prose("STATEMENTS", 5)
            + "<p>Management's Discussion and Analysis</p>" + _prose("MDNABODY", 30)
            + "<p>MD&amp;A 44</p><p>Risk Factors and Other Key Information</p>"
            "<p>Risk Factors</p>" + _prose("RISKBODY", 12)
            + "<p>Quantitative and Qualitative Disclosures About Market Risk</p>"
            + _prose("MARKETRISK", 3)
            + "<p>Form 10-Q Cross-Reference Index</p><p>Part I - Financial Information</p>"
            "<p>Item 2. Management's Discussion and Analysis of Financial Condition and "
            "Results of Operations</p><p>Results of operations Pages 33 - 42</p>"
            "<p>Item 3. Quantitative and Qualitative Disclosures About Market Risk Page 45</p>"
            "<p>Part II - Other Information</p><p>Item 1. Legal Proceedings Pages 24 - 28</p>"
            "<p>Item 1A. Risk Factors Page 45</p>"
            "<p>Item 2. Unregistered Sales of Equity Securities Page 45</p></body></html>")
    sections = extract_sections(html_to_text(html), "10-Q")
    mdna = sections["2"]["text"]
    assert mdna.startswith("The MDNABODY") and "RISKBODY" not in mdna
    assert mdna.endswith("results.")  # "MD&A 44" sayfa üst bilgisi kırpıldı
    risk = sections["1A"]["text"]
    assert risk.startswith("The RISKBODY") and "MARKETRISK" not in risk


def test_fr07_single_number_table_rows_are_not_index_lines():
    # "Revenue 1,234 987" (iki sayı) ve tek başına "Employees 164" dizin satırı değildir;
    # tablo ağırlıklı kısa MD&A elenmez.
    rows = "".join(f"<tr><td>Segment {chr(65 + i % 26)} revenue</td><td>1,234</td>"
                   f"<td>987</td></tr>" for i in range(40))
    html = ("<html><body><p>Item 7. Management's Discussion and Analysis</p>"
            + _prose("MDNABODY", 4) + f"<table>{rows}</table>"
            + "<p>Employees 164</p>" + _prose("MDNABODY", 4)
            + "<p>Item 7A. Quantitative and Qualitative Disclosures About Market Risk</p>"
            + "</body></html>")
    assert "7" in extract_sections(html_to_text(html), "10-K")
    from finsight.text_extract import _is_index_like
    assert not _is_index_like("Segment A revenue 1,234 987\nSegment B revenue 1,250 990")
    assert not _is_index_like("We grew in all markets.\nEmployees 164\nWe hired more staff.")
    assert _is_index_like("Overview 3\nOur Strategy 5\nRisk Factors 12")


def test_fr07_real_last_line_with_number_is_not_trimmed():
    html = ("<html><body><p>Item 1A. Risk Factors</p>" + _prose("RISKBODY", 25)
            + "<p>Employees 164</p><p>Item 1B. Unresolved Staff Comments</p><p>None.</p>"
            "</body></html>")
    assert extract_sections(html_to_text(html), "10-K")["1A"]["text"].endswith("Employees 164")


def test_fr07_bare_end_prefers_toc_title_over_inner_subheading():
    # Risk bölümü içinde "Properties" ve "Cybersecurity" alt başlıkları var; içindekiler
    # bölümden sonra "Other Key Information" geldiğini söylüyor → bitiş o başlıktır.
    html = _cross_ref_10k().replace(
        "<p>Risk Factors 13</p>",
        "<p>Cybersecurity</p>" + _prose("RISKBODY", 3) + "<p>Properties</p><p>Risk Factors 13</p>")
    risk = extract_sections(html_to_text(html), "10-K")["1A"]["text"]
    assert "Properties" in risk and "OTHERKEY" not in risk and risk.endswith("results.")


def test_fr07_bare_end_heading_not_searched_right_after_start():
    # İçindekiler yokken bile gövdenin başındaki alt başlık ("Cybersecurity") bitiş sayılmaz.
    html = ("<html><body><p>Risk Factors</p><p>Cybersecurity</p>" + _prose("RISKBODY", 25)
            + "<p>Properties</p>" + _prose("PROPS", 5) + "</body></html>")
    risk = extract_sections(html_to_text(html), "10-K")["1A"]["text"]
    assert risk.startswith("Cybersecurity") and "PROPS" not in risk


def test_fr07_item_heading_with_line_break_inside_title():
    # "Item 1A. Risk<br>Factors": "Item" başlığında başlık satır sonunu geçebilir (\s+);
    # çıplak başlık deseni ise tek satırlıktır.
    html = ("<html><body><p>Item 1A. Risk<br>Factors</p>" + _prose("RISKBODY", 25)
            + "<p>Item 1B. Unresolved Staff Comments</p><p>None.</p></body></html>")
    risk = extract_sections(html_to_text(html), "10-K")["1A"]["text"]
    assert risk.startswith("The RISKBODY")


@pytest.mark.parametrize("last_line", [
    "Part III of this report.",
    "Part II, Item 8 of this Form 10-K",
    "We describe these matters in our Annual Report on Form 10-K 2025",
    "See our 2025 Form 10-K",
])
def test_fr07_real_last_line_mentioning_part_or_form_is_not_trimmed(last_line):
    html = ("<html><body><p>Item 1A. Risk Factors</p>" + _prose("RISKBODY", 25)
            + f"<p>{last_line}</p><p>Item 1B. Unresolved Staff Comments</p><p>None.</p>"
            "</body></html>")
    risk = extract_sections(html_to_text(html), "10-K")["1A"]["text"]
    assert risk.endswith(last_line)


@pytest.mark.parametrize("footer", [
    "PART II", "Parts I and II", "PART I Item 1B, 1C",
    "JPMorgan Chase & Co./2025 Form 10-K 160", "160 JPMorgan Chase & Co./2025 Form 10-K",
])
def test_fr07_known_page_footers_are_trimmed(footer):
    html = ("<html><body><p>Item 1A. Risk Factors</p>" + _prose("RISKBODY", 25)
            + f"<p>{footer}</p><p>Item 1B. Unresolved Staff Comments</p><p>None.</p>"
            "</body></html>")
    assert extract_sections(html_to_text(html), "10-K")["1A"]["text"].endswith("results.")
