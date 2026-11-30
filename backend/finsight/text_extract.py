"""SEC rapor HTML'inden düz metin, bölüm (Item 1A / Item 7 / Item 2) ayıklama ve parçalama.

FR-07 (risk bölümü), FR-08 (MD&A duygu analizi) ve FR-10 (soru-cevap için parçalama) bu
modüle dayanır. Yalnızca stdlib + BeautifulSoup kullanılır; `lxml` varsa hızlı ayrıştırıcı
seçilir, yoksa `html.parser`'a düşülür.

Bölüm yapısı (bkz. `.claude/skills/sec-edgar/SKILL.md`):
- 10-K: Part I Item 1A "Risk Factors" → Item 1B (yoksa 1C / Item 2);
  Part II Item 7 "Management's Discussion..." → Item 7A (yoksa Item 8).
- 10-Q: Part I Item 2 "Management's Discussion..." → Item 3 (yoksa Item 4);
  Part II Item 1A "Risk Factors" → Item 2 / Item 5 / Item 6.

İçindekiler tablosu tuzağı: başlıklar önce içindekilerde geçer. Yalnızca "başlık benzeri"
satırlar aday sayılır (çapraz atıflar — "see Item 1A. Risk Factors, of this report" — elenir);
gövdesi sayfa numaralı satırlardan oluşan adaylar (içindekiler, "Form 10-K Cross-Reference
Index") elenir. ≥ 200 kelimelik ilk aday seçilir; yoksa kısa düzyazı bölüm (10-Q "önemli
değişiklik yok"); o da yoksa "Item" başlığı kullanmayan raporlar (Intel, JPM MD&A) için çıplak
başlık ("Risk Factors") yedeği. Hiçbiri yoksa bölüm döndürülmez (FR-07).
"""

from __future__ import annotations

import re
import warnings

from bs4 import BeautifulSoup
from bs4.element import (
    CData,
    Comment,
    Declaration,
    Doctype,
    NavigableString,
    ProcessingInstruction,
    Tag,
)

try:  # bs4 >= 4.11
    from bs4 import XMLParsedAsHTMLWarning
except ImportError:  # pragma: no cover
    XMLParsedAsHTMLWarning = UserWarning

SECTION_TITLES: dict[str, str] = {
    "1A": "Risk Faktörleri",
    "7": "Yönetimin Değerlendirmesi (MD&A)",
    "2": "Yönetimin Değerlendirmesi (MD&A)",
}

# Bu kadar kelimeden kısa VE "not applicable"/"smaller reporting" içeren bölüm yok sayılır.
NOT_APPLICABLE_MAX_WORDS = 200
# Bu kadar kelimeden kısa bölüm (ör. yalnızca içindekiler satırı) gerçek bölüm sayılmaz.
MIN_SECTION_WORDS = 15
MAX_SENTENCE_CHARS = 1000
MIN_SENTENCE_WORDS = 3
HEADING_MAX_WORDS = 8  # bundan kısa paragraflar başlık sayılıp sonraki paragrafa katılır

# --------------------------------------------------------------------------- HTML → metin

_REMOVE_TAGS = {"script", "style", "noscript", "template", "head", "title", "ix:header", "ix:hidden"}
_BLOCK_TAGS = {
    "p", "div", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "table", "section",
    "article", "header", "footer", "blockquote", "pre", "hr", "center", "dl", "dt", "dd",
    "form", "address", "nav", "aside", "figure", "figcaption", "caption", "body", "html",
    "page", "thead", "tbody", "tfoot",
}
_SKIP_STRINGS = (Comment, Doctype, CData, ProcessingInstruction, Declaration)
_DISPLAY_NONE = re.compile(r"display\s*:\s*none", re.I)
_PAGE_NOISE_LINE = re.compile(r"^(?:\d{1,3}|[-–—]\s*\d{1,3}\s*[-–—]|table of contents)$", re.I)
_SPACE_CHARS = {"\xa0": " ", "\u2007": " ", "\u202f": " ", "\u2009": " ", "\u200b": "",
                "\ufeff": "", "\r": "\n", "\t": " ", "\f": " ", "\v": " "}
_SPACE_TABLE = str.maketrans(_SPACE_CHARS)


def _parser_name() -> str:
    try:
        import lxml  # noqa: F401
    except ImportError:  # pragma: no cover - lxml kurulu olmayan ortam
        return "html.parser"
    return "lxml"


def _decode(html: str | bytes) -> str:
    if isinstance(html, bytes):
        try:
            return html.decode("utf-8-sig")
        except UnicodeDecodeError:
            return html.decode("latin-1")
    return html


def _is_hidden(tag: Tag) -> bool:
    if tag.attrs is None:
        return False
    if tag.has_attr("hidden"):
        return True
    style = tag.get("style")
    return bool(style and _DISPLAY_NONE.search(str(style)))


def _separators(name: str, in_cell: bool) -> tuple[str, str, bool]:
    """Öğe adına göre (önce, sonra, çocuklar_hücre_içi) ayraçları."""
    if name in ("td", "th"):
        return "", " ", True
    if name == "tr":
        sep = " " if in_cell else "\n"
        return sep, sep, in_cell
    if name in _BLOCK_TAGS:
        sep = " " if in_cell else "\n\n"
        return sep, sep, in_cell
    return "", "", in_cell


def _walk_bs4(html: str | bytes) -> list[str]:
    """BeautifulSoup ağacında metin parçaları (lxml kurulu değilse yedek yol).

    Atılacak öğeler (script/style/ix:header/gizli) ``decompose`` edilmeden yürüyüşte
    atlanır: aynı çıktı, ama bs4 4.13+ ``Tag.decomposed`` özelliği eksik ``_decomposed``
    özniteliğinde ``Tag.__getattr__`` → ``find()`` ile alt ağacı taradığı için eski döngü
    büyük belgelerde süreyi ~%35 uzatıyordu (docs/performans-asama4.md).
    """
    with warnings.catch_warnings():
        # iXBRL belgeleri XHTML'dir; HTML ayrıştırıcıyla okumak bilinçli bir tercihtir.
        warnings.simplefilter("ignore", XMLParsedAsHTMLWarning)
        soup = BeautifulSoup(_decode(html), _parser_name())

    # Derin iç içe (kapanmamış <font>) belgelerde özyineleme sınırına takılmamak için
    # açık yığınla dolaşılır. Öğeler: ("s", metin) çıktı işareti, ("n", düğüm, hücre_içi).
    out: list[str] = []
    stack: list[tuple] = [("n", soup, False)]
    while stack:
        item = stack.pop()
        if item[0] == "s":
            out.append(item[1])
            continue
        _, node, in_cell = item
        if isinstance(node, NavigableString):
            if not isinstance(node, _SKIP_STRINGS):
                out.append(str(node))
            continue
        if not isinstance(node, Tag):
            continue
        name = (node.name or "").lower()
        if node is not soup and (name in _REMOVE_TAGS or _is_hidden(node)):
            continue
        if name == "br":
            out.append(" " if in_cell else "\n")
            continue
        before, after, child_in_cell = _separators(name, in_cell)
        out.append(before)
        stack.append(("s", after))
        for child in reversed(node.contents):
            stack.append(("n", child, child_in_cell))
    return out


# libxml2 ağaç ayrıştırıcısının sessizce kestiği derinliğin (256) güvenli altı.
LXML_MAX_SAFE_DEPTH = 240


class _TreeTooDeep(Exception):
    """lxml ağacı kesilmiş olabilir; BeautifulSoup yoluna düşülür."""


def _walk_lxml(html: str | bytes) -> list[str]:
    """Doğrudan lxml ağacında metin parçaları (hızlı yol).

    BeautifulSoup'un lxml oluşturucusu da aynı libxml2 HTML ayrıştırıcısını kullanır; burada
    ayrıştırıcı aynı girdiyle (``_decode`` sonrası str) beslenir, bs4 nesne ağacı kurulmaz
    (BeautifulSoup belgelerinin "Improving performance" önerisi). Metin kuralları
    ``_walk_bs4`` ile birebir aynıdır; eşitlik testlerde doğrulanır.
    lxml'de bir öğeden sonra gelen metin o öğenin ``tail`` alanındadır: atılan / gizli öğe,
    yorum ve işlem talimatı kendisi yazılmasa da ``tail`` metni yazılır.

    libxml2'nin ağaç kuran HTML ayrıştırıcısı ~256 (``huge_tree`` ile ~2048) iç içe düzeyden
    sonrasını HATA VERMEDEN atar (kapanmamış ``<font>`` dizileri, eski başvurular). Bu yüzden
    yürüyüşte ``LXML_MAX_SAFE_DEPTH`` düzeyine ulaşılırsa ``_TreeTooDeep`` yükseltilir ve
    çağıran BeautifulSoup yoluna düşer (olay tabanlı oluşturucu bu sınırdan etkilenmez).
    """
    from lxml import etree

    parser = etree.HTMLParser(recover=True)
    parser.feed(_decode(html))
    root = parser.close()
    out: list[str] = []
    if root is None:
        return out
    # Kök öncesi/sonrası kardeşler (ör. XML bildirimi yorum olarak) yalnızca tail taşır.
    stack: list = []
    for sib in reversed(list(root.itersiblings())):
        stack.append(("n", sib, False, 0))
    stack.append(("n", root, False, 0))
    for sib in root.itersiblings(preceding=True):
        stack.append(("n", sib, False, 0))
    while stack:
        item = stack.pop()
        if item[0] == "s":
            out.append(item[1])
            continue
        _, node, in_cell, depth = item
        if depth >= LXML_MAX_SAFE_DEPTH:
            raise _TreeTooDeep(depth)
        tag = node.tag
        if not isinstance(tag, str):  # yorum, işlem talimatı, varlık
            if node.tail:
                out.append(node.tail)
            continue
        name = tag.lower()
        if name in _REMOVE_TAGS or "hidden" in node.attrib or \
                _DISPLAY_NONE.search(node.get("style") or ""):
            if node.tail:
                out.append(node.tail)
            continue
        if name == "br":
            out.append(" " if in_cell else "\n")
            if node.tail:
                out.append(node.tail)
            continue
        before, after, child_in_cell = _separators(name, in_cell)
        out.append(before)
        if node.tail:
            stack.append(("s", node.tail))
        stack.append(("s", after))
        for child in reversed(node):
            stack.append(("n", child, child_in_cell, depth + 1))
        if node.text:
            stack.append(("s", node.text))
    return out


def _postprocess(parts: list[str]) -> str:
    raw = "".join(parts).translate(_SPACE_TABLE)
    lines: list[str] = []
    for line in raw.split("\n"):
        line = _MULTI_SPACE.sub(" ", line).strip()
        if line and _PAGE_NOISE_LINE.match(line):
            continue
        lines.append(line)
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


_MULTI_SPACE = re.compile(r" {2,}")


def html_to_text(html: str | bytes, backend: str | None = None) -> str:
    """EDGAR HTML/iXBRL belgesini okunabilir düz metne çevirir.

    - script/style/head ve gizli inline XBRL blokları (`ix:header`) ile `display:none`
      öğeleri atılır; görünür `ix:nonFraction` gibi değerler korunur.
    - Blok öğeler boş satırla ayrılır (paragraf sınırı), tablo satırları tek satır sonu,
      tablo hücreleri boşlukla ayrılır.
    - `&nbsp;` ve fazla boşluklar normalize edilir; yalnızca sayfa numarası veya
      "Table of Contents" içeren satırlar atılır.

    ``backend``: None → lxml kuruluysa doğrudan lxml (hızlı), değilse BeautifulSoup;
    "lxml" / "bs4" zorlar (ölçüm ve eşitlik testleri için). Çıktı iki yolda aynıdır.
    """
    if backend is None:
        backend = "lxml" if _parser_name() == "lxml" else "bs4"
    if backend == "lxml":
        from lxml import etree

        try:
            return _postprocess(_walk_lxml(html))
        except (_TreeTooDeep, etree.LxmlError):
            # Derin ağaç veya libxml2 sürümüne bağlı ayrıştırma hatası (ör. Windows'taki
            # libxml2 boş belgede XMLSyntaxError verir): olay tabanlı bs4 yoluna düş.
            return _postprocess(_walk_bs4(html))
    if backend == "bs4":
        return _postprocess(_walk_bs4(html))
    raise ValueError(f"Bilinmeyen backend: {backend!r}")


# --------------------------------------------------------------------------- bölüm ayıklama

_PART_PREFIX = r"(?:part[ \t]+i{1,3}[ \t]*[.,:\-–—]?[ \t]*)?"
_TITLE_SEP = r"[\s.:\-–—]*"
_APOS = "'’`´ʼ"
# "Item 1A. Risk<br>Factors" başlıkları satır sonunu geçebilir (\s+); çıplak başlık ise tek
# satırdır, satır sonunu geçmez ([ \t]+).
_RISK_TITLE = r"risk\s+factors"
_RISK_TITLE_LINE = r"risk[ \t]+factors"
# MD&A başlığının tamamı (varsa) başlığa dahildir; böylece satırın kalanı gövde cümlesi
# ise ayrıca tanınabilir.
_MDNA_TITLE = (
    rf"(?:management[{_APOS}]?s?\s+discussion"
    r"(?:\s+and\s+analysis(?:\s+of\s+(?:the\s+)?financial\s+condition"
    r"(?:\s+and\s+(?:the\s+)?results\s+of\s+operations)?)?)?|md\s*&\s*a)"
)
HEADING_MAX_CHARS = 150  # başlık satırının (gövde hariç) en fazla uzunluğu
TOC_MAX_WORDS = 50  # başlangıç ile bitiş arası bundan kısa aday içindekiler satırıdır


def _code_re(code: str) -> str:
    """'1A' → '1[ \t]*A' ("Item 1 A." yazımına da izin verir)."""
    m = re.fullmatch(r"(\d{1,2})([A-Za-z]?)", code)
    if not m or not m.group(2):
        return re.escape(code)
    return rf"{m.group(1)}[ \t]*{m.group(2)}"


def _start_re(code: str, title: str) -> re.Pattern:
    return re.compile(
        rf"^[ \t]*{_PART_PREFIX}item[ \t]*{_code_re(code)}(?![0-9a-z]){_TITLE_SEP}{title}",
        re.I | re.M,
    )


def _end_re(codes: list[str]) -> re.Pattern:
    alts = "|".join(_code_re(c) for c in codes)
    return re.compile(rf"^[ \t]*{_PART_PREFIX}item[ \t]*(?:{alts})(?![0-9a-z])", re.I | re.M)


_ANY_ITEM = re.compile(r"^[ \t]*item[ \t]*\d{1,2}(?:[ \t]*[a-c])?(?![0-9a-z])", re.I | re.M)
# Part II bitişi yalnızca satırın tamamı "PART II" (+ isteğe bağlı "— OTHER INFORMATION",
# sayfa numarası) ise kabul edilir; "Part II, Item 7 of this report ..." başlık değildir.
_PART_II = re.compile(
    r"^[ \t]*part[ \t]+ii[ \t]*(?:[.:\-–—][ \t]*)?(?:other[ \t]+information[ \t]*\.?[ \t]*)?"
    r"(?:\d{1,3}[ \t]*)?$",
    re.I | re.M,
)
_NOT_APPLICABLE = re.compile(r"not\s+applicable|smaller\s+reporting", re.I)
_REST_SEP = re.compile(r"^[ \t.:\-–—]*")
_PAGE_REF = re.compile(r"^(?:page[ \t]*)?\d{1,3}$", re.I)
_CONTINUATION = re.compile(r"[,;][ \t]*[a-z]|\.[ \t]+[a-z]")


def _line_bounds(text: str, pos: int) -> tuple[int, int]:
    ls = text.rfind("\n", 0, pos) + 1
    le = text.find("\n", pos)
    return ls, (len(text) if le == -1 else le)


def _continues_previous_line(text: str, line_start: int) -> bool:
    """Önceki satır (arada boş satır yoksa) virgülle veya küçük harfli kelimeyle bitiyorsa
    bu satır bir cümlenin devamıdır (ör. "see Part I,<br>Item 1A. Risk Factors, ...")."""
    if line_start == 0:
        return False
    prev_end = line_start - 1  # '\n'
    prev_start = text.rfind("\n", 0, prev_end) + 1
    prev = text[prev_start:prev_end].rstrip()
    if not prev:
        return False
    if prev.endswith(","):
        return True
    last = prev.split()[-1]
    return last.isalpha() and last.islower()


def _rest_breaks_heading(rest: str, line: str) -> bool:
    """Başlık belirtecinden sonra gelen metin bir cümle devamı mı?"""
    if not rest:
        return False
    if rest[0] in ",;":
        return True
    # Küçük harfle devam ("of this report", "contains", "discusses"); satırın tamamı küçük
    # harfse (ör. "item 1b. unresolved staff comments") bu kural uygulanmaz.
    if rest[0].islower() and any(c.isupper() for c in line):
        return True
    return False


def _is_end_heading(text: str, m: re.Match) -> bool:
    """Bitiş başlığı ("Item 1B. Unresolved Staff Comments") başlık benzeri bir satır mı?"""
    ls, le = _line_bounds(text, m.start())
    line = text[ls:le].strip()
    if len(line) > HEADING_MAX_CHARS:
        return False
    rest = _REST_SEP.sub("", text[m.end():le]).rstrip()
    if _rest_breaks_heading(rest, line) or _CONTINUATION.search(rest):
        return False
    return not _continues_previous_line(text, ls)


def _start_heading(text: str, m: re.Match) -> int | None:
    """Başlangıç başlığı başlık benzeriyse gövdenin başladığı konumu, değilse None döner.

    Başlık "Risk Factors" / "Management's Discussion..." kelimelerinde biter. Satırın kalanı
    yalnızca sayfa numarası veya kısa bir ek ise başlığa dahildir; büyük harfle başlayan bir
    cümle ise (başlık ile gövde aynı satırda) gövdeye aittir.
    """
    ls, le = _line_bounds(text, m.end())
    head_start = _line_bounds(text, m.start())[0]
    line = text[ls:le]
    tail = text[m.end():le]
    rest = _REST_SEP.sub("", tail).rstrip()
    if _rest_breaks_heading(rest, line):
        return None
    if _continues_previous_line(text, head_start):
        return None
    if rest and not _PAGE_REF.match(rest):
        words = rest.split()
        if len(words) >= 4 or rest[-1] in ".!?":
            # Gövde cümlesi başlıkla aynı satırda: gövde bu cümleyle başlar.
            if m.end() - head_start > HEADING_MAX_CHARS:
                return None
            return m.end() + (len(tail) - len(tail.lstrip(" \t.:-–—")))
    if le - head_start > HEADING_MAX_CHARS:
        return None
    return le


def _find_end(text: str, pos: int, end_m: _NextMatch, part_m: _NextMatch | None,
              any_m: _NextMatch) -> int:
    """Bölüm bitişi: bitiş "Item" başlığı, (gerekirse) PART II veya herhangi bir "Item".

    Eşleştiriciler (`_NextMatch`) aday döngüsünün dışında bir kez kurulur; artan `pos`
    sorgularında metin yeniden taranmaz (SEC-08: binlerce aday karesel zamana girmez).
    """
    ends = [e for e in (end_m.first_after(pos),
                        part_m.first_after(pos) if part_m is not None else None)
            if e is not None]
    if not ends:
        e = any_m.first_after(pos)
        if e is not None:
            ends.append(e)
    return min(ends) if ends else len(text)


# (bölüm kodu, başlangıç deseni, bitiş deseni, bitişte PART II, Part II içinde olmalı mı)
_SPECS: dict[str, list[tuple[str, re.Pattern, re.Pattern, bool, bool]]] = {
    "10-K": [
        ("1A", _start_re("1A", _RISK_TITLE), _end_re(["1B", "1C", "2"]), True, False),
        ("7", _start_re("7", _MDNA_TITLE), _end_re(["7A", "8"]), False, False),
    ],
    "10-Q": [
        ("2", _start_re("2", _MDNA_TITLE), _end_re(["3", "4"]), True, False),
        ("1A", _start_re("1A", _RISK_TITLE), _end_re(["2", "5", "6"]), False, True),
    ],
}


def _base_form(form: str) -> str | None:
    f = (form or "").strip().upper().replace(" ", "")
    if f.startswith("10-K"):
        return "10-K"
    if f.startswith("10-Q"):
        return "10-Q"
    return None


def _strip_span(text: str, start: int, end: int) -> tuple[int, int]:
    while start < end and text[start].isspace():
        start += 1
    while end > start and text[end - 1].isspace():
        end -= 1
    return start, end


# FR-07: bu kadar kelimeden kısa aday "zayıf" sayılır; önce daha iyi aday aranır. Gerçek
# 10-K risk / MD&A bölümleri binlerce kelimedir; 10-Q'daki "önemli değişiklik yok" atıfları
# ise 30-140 kelimedir (NFLX, WVE, COHR, INTC). 200, ikisini güvenle ayırır.
STRONG_SECTION_WORDS = 200
INDEX_LINE_SHARE = 0.5  # gövde kelimelerinin en az yarısı dizin satırındaysa gövde dizindir
TOC_PROBE_LINES = 3  # çıplak başlıktan sonraki bu kadar satırın çoğu dizin satırıysa içindekiler
INDEX_TAIL_CHARS = 60  # dizin göstergesi yalnızca satırın son bu kadar karakterinde aranır
NOISE_LINE_MAX_CHARS = 120  # bundan uzun satır sayfa üst/alt bilgisi olamaz
BARE_MIN_END_WORDS = 50  # çıplak başlık yolunda bitiş başlığı en az bu kadar kelime sonra aranır
TOC_TITLE_MAX_CHARS = 80

# Dizin satırı göstergeleri (satır sonuna sabitli; SEC-08/CWE-1333: yalnızca satırın son
# `INDEX_TAIL_CHARS` karakterine uygulanır, böylece çok uzun satırda geri izleme sınırlıdır).
# Güçlü: açık sayfa göstergesi ("Pages 18-29", "Page 45", "Pages 34-36, 65-72") veya
# "None" / "Not applicable" / "(a)".
_PAGE_LIST = r"\d{1,3}(?:[ \t]*[-–][ \t]*\d{1,3})?(?:[ \t]*,[ \t]+\d{1,3}(?:[ \t]*[-–][ \t]*\d{1,3})?){0,6}"
_STRONG_INDEX_TAIL = re.compile(
    rf"(?:^|[ \t])(?:pages?[ \t]*{_PAGE_LIST}|none|not[ \t]+applicable|\([a-z]\))[ \t]*$", re.I
)
# Zayıf: satır tek bir sayfa numarasıyla biter ve satırda başka sayı yoktur ("Risk Factors 37").
# Tablo satırları ("Revenue 1,234 987", "$ 856,357") iki ve daha fazla sayı içerir.
_WEAK_INDEX_TAIL = re.compile(r"(?:^|[ \t])\d{1,3}[ \t]*$")
_DIGIT_RUN = re.compile(r"\d+")
# Kısa "Item" gövdesindeki sayfa aralığı atfı: bölüm raporun başka bir yerindedir
# ("Management's discussion and analysis ... appears on pages 46–160", JPM 10-K).
_PAGE_POINTER = re.compile(r"\bpages?[ \t]+\d{1,3}[ \t]*(?:[-–—]|through|to)[ \t]*\d{1,3}", re.I)


def _index_kind(line: str) -> int:
    """0: dizin değil, 1: zayıf (tek sayıyla biter), 2: güçlü (açık sayfa göstergesi)."""
    line = line.strip()
    if not line or line.endswith((".", "!", "?")) or "$" in line or "%" in line:
        return 0
    tail = line[-INDEX_TAIL_CHARS:]
    if _STRONG_INDEX_TAIL.search(tail):
        return 2
    if _WEAK_INDEX_TAIL.search(tail) and len(_DIGIT_RUN.findall(line)) == 1:
        return 1
    return 0


def _is_index_line(line: str) -> bool:
    """Tek satır içindekiler / çapraz referans satırı olabilir mi ("Risk Factors 37")?"""
    return _index_kind(line) > 0


_PAGES_TAIL = re.compile(rf"(?:^|[ \t])pages?[ \t]*{_PAGE_LIST}[ \t]*$", re.I)


def _is_page_index_line(line: str) -> bool:
    """Sayfa göstergeli dizin satırı mı ("Item 1. Legal Proceedings Pages 24 - 28",
    "Item 4. Controls 45")? "None" / "Not applicable" ile biten satırlar sayılmaz."""
    kind = _index_kind(line)
    return kind == 1 or (kind == 2 and bool(_PAGES_TAIL.search(line.strip()[-INDEX_TAIL_CHARS:])))


# Boş madde gövdesi: "None", "None.", "Not applicable", "N/A", "(a)".
_EMPTY_ITEM = re.compile(r"(?:none|not[ \t]+applicable|n/?a|\([a-z]\))[ \t]*\.?", re.I)
EMPTY_ITEM_MAX_CHARS = 40


def _is_empty_item(text: str) -> bool:
    text = text.strip()
    return len(text) <= EMPTY_ITEM_MAX_CHARS and bool(_EMPTY_ITEM.fullmatch(text))


def _is_index_like(body: str) -> bool:
    """Gövde çapraz referans dizini / içindekiler satırlarından mı oluşuyor? (FR-07)

    Intel 10-K'sındaki "Form 10-K Cross-Reference Index" gibi tablolarda madde başlığından
    sonra yalnızca "Results of operations Pages 18-29" gibi sayfa göstergeli satırlar gelir.
    Tek sayıyla biten satır ("Employees 164") ancak komşu satır da dizin satırıysa dizin
    sayılır (içindekiler satırları art arda gelir; tablodaki tek satır gelmez). Oran kelime
    ağırlıklıdır: uzun düzyazı paragrafları kısa satırlara baskın gelir.
    """
    lines = [ln.strip() for ln in body.split("\n") if ln.strip()]
    if not lines:
        return True
    kinds = [_index_kind(ln) for ln in lines]
    total = index_words = 0
    for i, (ln, kind) in enumerate(zip(lines, kinds)):
        n = len(ln.split())
        total += n
        if kind == 2 or (kind == 1 and ((i > 0 and kinds[i - 1]) or
                                        (i + 1 < len(kinds) and kinds[i + 1]))):
            index_words += n
    return index_words / total >= INDEX_LINE_SHARE


# Bölüm sonundaki sayfa üst/alt bilgisi satırları (bölüme ait değil): "PART II",
# "PART I Item 1B, 1C", "Item 7A", "Risk Factors 51", "MD&A 36",
# "Apple Inc. | 2026 Form 10-K | 19", "160 JPMorgan Chase & Co./2025 Form 10-K".
# Yalnızca bilinen kalıplar: "Employees 164" gibi gerçek bir son satır kırpılmaz.
_TRAILING_NOISE = re.compile(
    # "PART II", "Parts I and II", "PART I Item 1B, 1C" (cümle değil: nokta / ek metin yok)
    r"(?:parts?[ \t]+i{1,3}(?:[ \t]+and[ \t]+i{1,3})?"
    r"(?:[ \t]*[-–—,:]?[ \t]*item[ \t]*\d{1,2}[a-c]?(?:[ \t]*,[ \t]*\d{1,2}[a-c]?){0,4})?"
    r"|item[ \t]*\d{1,2}[a-c]?(?:[ \t]*,[ \t]*\d{1,2}[a-c]?){0,4}"
    r"|(?:risk[ \t]+factors(?:[ \t]+and[ \t]+other[ \t]+key[ \t]+information)?|md[ \t]*&[ \t]*a"
    r"|other[ \t]+key[ \t]+information|table[ \t]+of[ \t]+contents)[ \t]+\d{1,3}"
    # "Apple Inc. | 2026 Form 10-K | 19"
    r"|[^|\n]{0,60}\|[^|\n]{0,40}form[ \t]+10-[kq][^|\n]{0,10}\|[ \t]*\d{1,3}"
    # "JPMorgan Chase & Co./2025 Form 10-K 160" ve "160 JPMorgan Chase & Co./2025 Form 10-K"
    r"|[^\n]{0,50}/\d{4}[ \t]+form[ \t]+10-[kq][ \t]+\d{1,3}"
    r"|\d{1,3}[ \t]+[^\n]{0,50}/\d{4}[ \t]+form[ \t]+10-[kq])",
    re.I,
)


def _trim_trailing_noise(text: str, start: int, end: int) -> int:
    """Bölüm sonundaki sayfa başlığı / altlığı satırlarını atar; yeni bitişi döner."""
    while end > start:
        ls = text.rfind("\n", start, end) + 1
        if ls <= start:
            break  # tek satır kaldı; gövde tümden silinmez
        line = text[ls:end].strip()
        if len(line) > NOISE_LINE_MAX_CHARS or not _TRAILING_NOISE.fullmatch(line):
            break
        end = _strip_span(text, start, ls)[1]
    return end


def _final_span(text: str, start: int, end: int) -> tuple[int, int]:
    start, end = _strip_span(text, start, end)
    return start, _trim_trailing_noise(text, start, end)


def _select_span(
    text: str, start_re: re.Pattern, end_re: re.Pattern, part_ii: bool, min_pos: int
) -> tuple[tuple[int, int] | None, bool]:
    """"Item" başlıklı adaylardan bölüm seçer (FR-07). Dönüş: (aralık, gerçek_başlık_var).

    Yalnızca başlık benzeri adaylar değerlendirilir; başlık satırı sayfa göstergeli
    ("Item 1A. Risk Factors Pages 37-51") veya gövdesi dizin satırlarından oluşan adaylar
    içindekiler / çapraz referans satırıdır ve elenir. Gövdesi `STRONG_SECTION_WORDS` ve
    üzeri ilk aday hemen seçilir. Yoksa `MIN_SECTION_WORDS` ile `STRONG_SECTION_WORDS`
    arasındaki düzyazı adaylardan en uzunu döner ("önemli değişiklik yok" türü 10-Q bölümü).

    `gerçek_başlık_var`: dizin olmayan, sayfa atfı olmayan bir "Item" başlığı bulundu
    (gövdesi "None." / "Not applicable." gibi kısa olsa bile). Bu durumda çıplak başlık
    yedeğine düşülmez: madde raporda vardır, yalnızca boştur.
    """
    weak: tuple[int, int] | None = None
    weak_words = 0
    real_heading = False
    end_m = _NextMatch(end_re, text, _is_end_heading)
    part_m = _NextMatch(_PART_II, text) if part_ii else None
    any_m = _NextMatch(_ANY_ITEM, text, _is_end_heading)
    for m in start_re.finditer(text, min_pos):
        body_start = _start_heading(text, m)
        if body_start is None:  # çapraz atıf ("see Item 1A ... of this report")
            continue
        ls, le = _line_bounds(text, m.start())
        heading_rest = _REST_SEP.sub("", text[m.end():le]).strip()
        span = _final_span(text, body_start, _find_end(text, body_start, end_m, part_m, any_m))
        body = text[span[0]:span[1]]
        if _is_empty_item(heading_rest) or _is_empty_item(body):
            # "Item 1A. Risk Factors / None" (noktalı/noktasız, ayrı satırda veya aynı tablo
            # satırında): madde var ama boş. Dizin denetiminden ÖNCE: "None" dizin satırı da
            # olabilir, ama gövdesi yalnızca bu olan madde çıplak başlık yedeğine düşmemeli.
            real_heading = True
            continue
        if body_start >= le and _is_index_line(text[ls:le]):
            continue  # içindekiler / çapraz referans satırı ("Item 1A. Risk Factors 12")
        if _is_index_like(body):
            continue
        n = len(body.split())
        if n >= STRONG_SECTION_WORDS:
            return span, True
        if _PAGE_POINTER.search(body):
            continue  # "... appears on pages 46–160": bölüm başka yerde (JPM), atıf bölüm değil
        real_heading = True
        if n >= MIN_SECTION_WORDS and n > weak_words:
            weak, weak_words = span, n
    return weak, real_heading


# --------------------------------------------------------------------------- başlık yedeği
# Bazı şirketler (ör. Intel) gövdede "Item 1A" / "Item 7" başlığı kullanmaz; bölümler kendi
# adlarıyla ("Risk Factors", "Management's Discussion and Analysis") başlar ve maddelerin yeri
# raporun sonundaki "Form 10-K Cross-Reference Index" tablosunda sayfa numarasıyla verilir.
# "Item" adayı bulunamazsa bu çıplak başlık satırlarına düşülür. Çıplak başlık: satırın
# tamamı başlıktır (sayfa numaralı "Risk Factors 37" sayfa başlığı / içindekiler satırıdır).


def _bare_line(alternatives: str) -> re.Pattern:
    return re.compile(rf"^[ \t]*(?:{alternatives})[ \t]*[.:]?[ \t]*$", re.I | re.M)


def _paged_line(alternatives: str) -> re.Pattern:
    """Başlık + sayfa numarası satırı ("Risk Factors 31"): içindekiler / sayfa üst bilgisi."""
    return re.compile(rf"^[ \t]*(?:{alternatives})[ \t]+\d{{1,3}}[ \t]*$", re.I | re.M)


_WS = r"[ \t]+"
_BARE_TITLES: dict[str, str] = {
    "1A": _RISK_TITLE_LINE,
    "7": rf"{_MDNA_TITLE}(?:[ \t]*\(md[ \t]*&[ \t]*a\))?",
}
_BARE_TITLES["2"] = _BARE_TITLES["7"]
_COMMON_ENDS = (
    rf"other{_WS}key{_WS}information"
    rf"|(?:consolidated{_WS})?financial{_WS}statements(?:{_WS}and{_WS}supplement\w*{_WS}\w+)?"
    rf"|report{_WS}of{_WS}independent{_WS}registered{_WS}public{_WS}accounting{_WS}firm"
    rf"|management[{_APOS}]?s{_WS}report{_WS}on{_WS}internal{_WS}control{_WS}over"
    rf"{_WS}financial{_WS}reporting"
    rf"|controls{_WS}and{_WS}procedures|legal{_WS}proceedings|exhibits|signatures"
)
# Risk faktörlerinin bitişi: 10-K'da Item 1B…5 konuları, 10-Q'da Part II Item 2…6 konuları.
_BARE_RISK_END = _bare_line(
    rf"{_COMMON_ENDS}|{_MDNA_TITLE}"
    rf"|unresolved{_WS}staff{_WS}comments|cybersecurity|properties"
    rf"|quantitative{_WS}and{_WS}qualitative{_WS}disclosures?{_WS}about{_WS}market{_WS}risks?"
    rf"|unregistered{_WS}sales{_WS}of{_WS}equity{_WS}securities[^\n]*"
    rf"|issuer{_WS}purchases{_WS}of{_WS}equity{_WS}securities"
    rf"|defaults{_WS}upon{_WS}senior{_WS}securities|mine{_WS}safety{_WS}disclosures"
    rf"|selected{_WS}financial{_WS}data|market{_WS}for{_WS}(?:the{_WS})?(?:registrant|our)[^\n]*"
)
# MD&A'nın bitişi. Intel MD&A'sı "Properties" ve "Quantitative and Qualitative Disclosures
# About Market Risk" alt başlıklarını da içerir (çapraz referans dizininde Item 7 sayfa
# 18-36); bu yüzden bunlar MD&A bitişi sayılmaz, bölüm sonraki ana bölümde biter.
_BARE_MDNA_END = _bare_line(
    rf"{_COMMON_ENDS}|{_RISK_TITLE_LINE}(?:{_WS}and{_WS}other{_WS}key{_WS}information)?"
)
_BARE_SPECS: dict[str, tuple[re.Pattern, re.Pattern, re.Pattern]] = {
    code: (_bare_line(title), _paged_line(title),
           _BARE_RISK_END if code == "1A" else _BARE_MDNA_END)
    for code, title in _BARE_TITLES.items()
}
_TOC_PAGE_SUFFIX = re.compile(r"[ \t]+\d{1,3}[ \t]*$")
_NTH_WORD = re.compile(rf"\s*(?:\S+\s+){{{BARE_MIN_END_WORDS}}}")


def _prev_nonempty_line(text: str, pos: int, max_lines: int = 3) -> str:
    """`pos` konumundaki satırdan önceki ilk dolu satır (en fazla `max_lines` geriye; O(satır))."""
    end = text.rfind("\n", 0, pos)
    for _ in range(max_lines):
        if end <= 0:
            return ""
        start = text.rfind("\n", 0, end) + 1
        line = text[start:end].strip()
        if line:
            return line
        end = start - 1
    return ""


def _next_nonempty_line(text: str, pos: int, max_lines: int = 3) -> str:
    """`pos` konumundaki satırdan sonraki ilk dolu satır (en fazla `max_lines` ileri)."""
    start = text.find("\n", pos)
    for _ in range(max_lines):
        if start == -1:
            return ""
        end = text.find("\n", start + 1)
        line = text[start + 1:(len(text) if end == -1 else end)].strip()
        if line:
            return line
        start = end
    return ""


LINE_PROBE_CHARS = 2000


def _lines_after(text: str, pos: int, count: int) -> list[str]:
    """`pos`'tan sonraki ilk `count` dolu satır (sınırlı dilimde; O(1))."""
    window = text[pos:pos + LINE_PROBE_CHARS].split("\n")
    return [ln.strip() for ln in window if ln.strip()][:count]


def _toc_next_title_re(text: str, code: str) -> re.Pattern | None:
    """İçindekilerde bölümden SONRA gelen başlığı çıplak bitiş başlığı olarak döner (FR-07).

    Intel 2024 10-K'sında risk faktörlerinden sonra "Sales and Marketing" gelir; bu başlık
    sabit listede yoktur. İçindekiler satırı ("Risk Factors 31") sayfa numaralıdır ve önceki
    ya da sonraki satırı da sayfa numaralı bir içindekiler satırıdır; aynı biçimdeki sayfa üst
    bilgisi ("Risk Factors 37") ise düzyazı arasında kalır ve bu yüzden dikkate alınmaz.
    """
    start_re, paged_re, _ = _BARE_SPECS[code]
    titles: list[str] = []
    for m in paged_re.finditer(text):
        prev = _prev_nonempty_line(text, m.start())
        nxt = _next_nonempty_line(text, m.start())
        if not (_is_index_line(prev) or _is_index_line(nxt)):
            continue
        if not nxt or len(nxt) > TOC_TITLE_MAX_CHARS or nxt.endswith((".", "!", "?", ",")):
            continue
        title = _TOC_PAGE_SUFFIX.sub("", nxt).strip()
        if title and not start_re.fullmatch(title):
            titles.append(r"[ \t]+".join(re.escape(w) for w in title.split()))
    return _bare_line("|".join(dict.fromkeys(titles))) if titles else None


class _NextMatch:
    """Bir desenin `pos` sonrasındaki ilk (koşullu) eşleşmesi; sonuç önbelleklenir.

    Artan `pos` sorgularında önceki sonuç `pos`'tan sonraysa yeniden aranmaz; hiç eşleşme
    yoksa sonraki sorgular da boş döner. Böylece çok sayıda aday (her sayfadaki
    "Management's discussion and analysis" üst bilgisi) metni bir kez tarar.
    """

    def __init__(self, rx: re.Pattern, text: str, accept=None) -> None:
        self.rx, self.text, self.accept = rx, text, accept
        self.last_pos = -1
        self.found: int | None = None

    def first_after(self, pos: int) -> int | None:
        if self.last_pos >= 0 and pos >= self.last_pos and \
                (self.found is None or self.found >= pos):
            return self.found
        self.last_pos = pos
        self.found = next((e.start() for e in self.rx.finditer(self.text, pos)
                           if self.accept is None or self.accept(self.text, e)), None)
        return self.found


def _select_bare_title_span(
    text: str, code: str, item_end_re: re.Pattern, min_pos: int
) -> tuple[int, int] | None:
    """Çıplak başlık satırından ("Risk Factors") başlayan gerçek bölümü seçer (FR-07).

    Bitiş: içindekilerde bölümden sonra gelen başlık varsa o (bölüm içi alt başlıklarla
    çakışma riski en düşük olan), yoksa sabit listedeki sonraki ana bölümün çıplak başlığı;
    her durumda başlık benzeri bitiş "Item" satırı da bitiştir. Bitiş başlığı en az
    `BARE_MIN_END_WORDS` kelime sonra aranır (gövdenin başındaki alt başlıklar bitiş sayılmaz).
    Bitişi bulunamayan aday reddedilir; dizin gövdeleri elenir. `STRONG_SECTION_WORDS` ve
    üzeri ilk aday seçilir; yoksa `TOC_MAX_WORDS` ve üzeri en uzun düzyazı aday (Intel
    10-Q'sundaki 10-K'ya atıf yapan kısa risk bölümü).
    """
    start_re, _paged, fixed_end_re = _BARE_SPECS[code]
    toc_end_re = _toc_next_title_re(text, code)
    item_end = _NextMatch(item_end_re, text, _is_end_heading)
    primary = _NextMatch(toc_end_re, text) if toc_end_re is not None else None
    fixed = _NextMatch(fixed_end_re, text)
    weak: tuple[int, int] | None = None
    weak_words = 0
    for m in start_re.finditer(text, min_pos):
        body_start = _line_bounds(text, m.start())[1]
        probe = _lines_after(text, body_start, TOC_PROBE_LINES)
        if probe and sum(map(_is_index_line, probe)) * 2 > len(probe):
            continue  # içindekiler grup başlığı ("Management's discussion and analysis:")
        nth = _NTH_WORD.match(text, body_start)
        search_from = nth.end() if nth else len(text)
        ends = [e for e in (item_end.first_after(search_from),
                            primary.first_after(search_from) if primary else None)
                if e is not None]
        if primary is None or primary.first_after(search_from) is None:
            e = fixed.first_after(search_from)
            if e is not None:
                ends.append(e)
        if not ends:
            continue
        span = _final_span(text, body_start, min(ends))
        body = text[span[0]:span[1]]
        if _is_index_like(body):
            continue
        n = len(body.split())
        if n >= STRONG_SECTION_WORDS:
            return span
        if n >= TOC_MAX_WORDS and n > weak_words:
            weak, weak_words = span, n
    return weak


def _first_part_ii(text: str) -> int | None:
    """İlk gerçek PART II başlığı; ardından SAYFA GÖSTERGELİ dizin satırları gelen ("Item 1.
    Legal Proceedings Pages 24 - 28") içindekiler / çapraz referans satırları atlanır. "Item 1.
    Legal Proceedings None" gibi boş madde satırları gerçek Part II'dir, atlanmaz. Intel
    10-Q'sunda tek "Part II" sondaki çapraz referans dizinindedir ve atlanır."""
    for m in _PART_II.finditer(text):
        probe = _lines_after(text, m.end(), 2)
        if probe and all(map(_is_page_index_line, probe)):
            continue
        return m.start()
    return None


def extract_sections(text: str, form: str) -> dict[str, dict]:
    """Düz metinden risk faktörleri ve MD&A bölümlerini çıkarır (FR-07, FR-08).

    Dönüş: `{"1A": {"item_code", "title", "text", "char_start", "char_end"}, ...}`.
    `text == kaynak[char_start:char_end]`; başlık satırı ("Item 1A. Risk Factors") hariçtir.
    Bulunamayan veya "not applicable" geçilen bölüm sözlükte yer almaz.

    Seçim sırası:
    1. Başlık benzeri "Item" adayı; gövdesi ≥ `STRONG_SECTION_WORDS` kelime ve dizin değil
       (içindekiler / çapraz referans satırları elenir, kalanların ilki).
    2. Kısa ama düzyazı "Item" bölümü (10-Q'daki "önemli değişiklik yok" atıfları).
    3. Gerçek bir "Item" başlığı hiç yoksa (Intel, JPM MD&A) çıplak başlık yedeği; 10-Q
       Part II bölümlerinde yedek de yalnızca Part II içinde aranır.
    Hiçbiri yoksa bölüm döndürülmez; sayfa numaralı dizin satırı bölüm sayılmaz.
    """
    base = _base_form(form)
    if base is None or not text:
        return {}
    first_part_ii = _first_part_ii(text)
    result: dict[str, dict] = {}
    for code, start_re, end_re, end_part_ii, needs_part_ii in _SPECS[base]:
        min_pos = first_part_ii if (needs_part_ii and first_part_ii is not None) else 0
        best, real_heading = _select_span(text, start_re, end_re, end_part_ii, min_pos)
        if best is None and not real_heading:
            best = _select_bare_title_span(text, code, end_re, min_pos)
        if best is None:
            continue
        body = text[best[0]:best[1]]
        n_words = len(body.split())
        if n_words < MIN_SECTION_WORDS:
            continue
        if n_words < NOT_APPLICABLE_MAX_WORDS and _NOT_APPLICABLE.search(body):
            continue
        result[code] = {
            "item_code": code,
            "title": SECTION_TITLES[code],
            "text": body,
            "char_start": best[0],
            "char_end": best[1],
        }
    return result


# --------------------------------------------------------------------------- cümle / paragraf

_DOT = "\ue000"  # kısaltmalardaki noktayı geçici olarak saklayan özel karakter
_ABBREV_CS = re.compile(
    r"\b(?:Inc|No|Nos|Mr|Mrs|Ms|Dr|Corp|Co|Ltd|Jr|Sr|St|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|"
    r"Sept|Oct|Nov|Dec|Fig)\.(?=\s)"
)
_ABBREV_CI = re.compile(r"\b(?:e\.g|i\.e|vs|approx|cf|viz)\.", re.I)
_ACRONYM = re.compile(r"\b(?:[A-Za-z]\.){2,}")  # U.S., U.K., N.A., L.P.
_INITIAL = re.compile(r"\b([A-Z])\.(?=\s+[A-Z])")  # "John D. Smith"
_SENT_END = re.compile(r"([.!?]+[\"'”’)\]]*)\s+(?=[\"“‘'(\[]?[A-Z0-9$•])")
# SEC-08 (ReDoS, CWE-1333): uzun noktalama dizilerinde ``[.!?]+`` her başlangıç noktasından
# geri izler (O(n²); 100 000 nokta dakikalar sürer). Bölmeden önce 4+ uzunluktaki diziler ilk 3
# karakterine kısaltılır ("....." → "...", "?!.?!." → "?!."): bu doğrusal zamanlıdır ve cümle
# sınırı kararını değiştirmez (dizinin sonu yine cümle sonu sayılır).
_PUNCT_RUN = re.compile(r"[.!?]{4,}")


def _protect(text: str) -> str:
    text = _ACRONYM.sub(lambda m: m.group(0).replace(".", _DOT), text)
    text = _ABBREV_CI.sub(lambda m: m.group(0).replace(".", _DOT), text)
    text = _ABBREV_CS.sub(lambda m: m.group(0).replace(".", _DOT), text)
    return _INITIAL.sub(lambda m: m.group(1) + _DOT, text)


def _split_long(sentence: str, limit: int = MAX_SENTENCE_CHARS) -> list[str]:
    """`limit` karakteri aşan cümleyi önce '; ' noktalarından, sonra kelime sınırından keser."""
    if len(sentence) <= limit:
        return [sentence]
    pieces: list[str] = []
    for part in re.split(r"(?<=;)\s+", sentence):
        while len(part) > limit:
            # Parçaları eşit boya yakın kes; sonda tek kelimelik artık kalmasın.
            target = len(part) // -(-len(part) // limit)
            cut = part.rfind(" ", 0, target + 1)
            cut = cut if cut > 0 else target
            pieces.append(part[:cut].strip())
            part = part[cut:].strip()
        if part:
            pieces.append(part)
    merged: list[str] = []
    for p in pieces:  # kısa '; ' parçalarını sınırı aşmadan birleştir
        if merged and len(merged[-1]) + 1 + len(p) <= limit:
            merged[-1] = merged[-1] + " " + p
        else:
            merged.append(p)
    return merged


def split_sentences(text: str) -> list[str]:
    """Regex tabanlı cümle bölücü.

    Kısaltmalarda (U.S., Inc., No., e.g., i.e., Mr., Dr., vs., approx.) bölmez; satır
    sonları da cümle sınırıdır. 3 kelimeden kısa parçalar atılır, 1000 karakteri aşan
    cümleler parçalara kesilir.
    """
    if not text:
        return []
    sentences: list[str] = []
    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue
        line = _PUNCT_RUN.sub(lambda m: m.group(0)[:3], line)
        protected = _SENT_END.sub(lambda m: m.group(1) + "\n", _protect(line))
        for raw in protected.split("\n"):
            s = re.sub(r"\s+", " ", raw.replace(_DOT, ".")).strip()
            for piece in _split_long(s):
                if len(piece.split()) >= MIN_SENTENCE_WORDS:
                    sentences.append(piece)
    return sentences


# Başlık sezgisi: kısa satırda yaygın yardımcı fiil / kip ya da "-ed" ile biten küçük harfli
# kelime varsa cümle sayılır ("Revenue increased", "We may fail").
_VERB_HINT = re.compile(
    r"\b(?:is|are|was|were|be|been|being|am|has|have|had|do|does|did|may|might|can|could|"
    r"will|would|shall|should|must|[a-z]+ed)\b"
)
_TERMINAL = (".", "!", "?")


def is_heading_like(sentence: str) -> bool:
    """Bölüm alt başlığı mı (ör. "Risks Related to Our Business")?

    Basit sezgi (R2): en fazla ``HEADING_MAX_WORDS`` kelime, soru/ünlem değil ve
    (a) uzun kelimeleri büyük harfle başlıyor (başlık yazımı) ya da (b) cümle sonu noktası
    ve fiil ipucu yok. Duygu analizinde ve çıkarımsal alıntılarda başlıklar kullanılmaz.
    """
    text = sentence.strip()
    words = text.split()
    if not words or len(words) > HEADING_MAX_WORDS:
        return False
    if text.endswith(("?", "!")):
        return False
    alpha = [w.strip("\"'“”‘’()[],.;:") for w in words]
    alpha = [w for w in alpha if w and w[0].isalpha()]
    if not alpha:
        return True  # yalnızca sayı / simge
    if all(w[0].isupper() or len(w) <= 3 for w in alpha):
        return True
    return not text.endswith(_TERMINAL) and not _VERB_HINT.search(text)


def content_sentences(text: str) -> list[str]:
    """``split_sentences`` + başlık benzeri cümleler atılmış hali (duygu, alıntı)."""
    return [s for s in split_sentences(text) if not is_heading_like(s)]


def _close_heading(heading: str) -> str:
    """Paragrafa eklenen başlığın sonuna cümle sınırı koyar ("Başlık" → "Başlık.") ki
    cümle bölücü başlığı sonraki cümleye yapıştırmasın (R2)."""
    if heading.endswith(_TERMINAL):
        return heading
    trimmed = heading.rstrip(" :;,-–—")
    return (trimmed + ".") if trimmed else heading


def split_paragraphs(text: str) -> list[str]:
    """Metni paragraflara böler.

    Metinde boş satır varsa paragraf sınırı boş satırdır (blok içindeki satır sonları
    boşluğa çevrilir — sabit satır genişlikli eski metin başvuruları için); hiç boş satır
    yoksa her satır bir paragraftır. 8 kelimeden kısa başlık benzeri paragraflar sonraki
    paragrafın başına eklenir (sonda kalırsa öncekine). Başlığın sonunda nokta yoksa
    eklenir ("Risks Related to Our Business. We depend ..."), böylece başlık ayrı bir cümle
    olarak kalır.
    """
    if not text or not text.strip():
        return []
    if re.search(r"\n[ \t]*\n", text):
        blocks = re.split(r"\n[ \t]*\n", text)
    else:
        blocks = text.split("\n")
    paras = [re.sub(r"\s+", " ", b).strip() for b in blocks]
    paras = [p for p in paras if p]

    result: list[str] = []
    pending: list[str] = []
    for p in paras:
        if len(p.split()) < HEADING_MAX_WORDS:
            pending.append(p)
            continue
        result.append(" ".join([*(_close_heading(h) for h in pending), p]))
        pending = []
    if pending:
        # Sondaki kısa paragraflar öncekine eklenir; aralarına cümle sınırı konur.
        tail = " ".join([*(_close_heading(h) for h in pending[:-1]), pending[-1]])
        if result:
            result[-1] = result[-1] + " " + tail
        else:
            result.append(tail)
    return result


def _words(text: str) -> list[str]:
    return text.split()


def chunk_text(text: str, target_words: int = 350, overlap_words: int = 50) -> list[str]:
    """Metni ~`target_words` kelimelik, `overlap_words` kelime örtüşen parçalara böler.

    Paragraf sınırlarına saygılıdır: paragraflar bölünmeden biriktirilir; tek başına
    `target_words`'ü aşan paragraf cümlelerden (gerekirse kelimelerden) bölünür. Her yeni
    parça, öncekinin son `overlap_words` kelimesiyle başlar.
    """
    if target_words <= 0:
        raise ValueError("target_words pozitif olmalı")
    if not 0 <= overlap_words < target_words:
        raise ValueError("overlap_words 0 ile target_words arasında olmalı")

    units: list[str] = []
    for para in split_paragraphs(text):
        if len(_words(para)) <= target_words:
            units.append(para)
            continue
        buf: list[str] = []
        for sent in split_sentences(para) or [para]:
            sw = _words(sent)
            if len(sw) > target_words:
                if buf:
                    units.append(" ".join(buf))
                    buf = []
                for i in range(0, len(sw), target_words):
                    units.append(" ".join(sw[i:i + target_words]))
                continue
            if buf and len(_words(" ".join(buf))) + len(sw) > target_words:
                units.append(" ".join(buf))
                buf = []
            buf.append(sent)
        if buf:
            units.append(" ".join(buf))

    chunks: list[str] = []
    current: list[str] = []
    current_words = 0
    overlap: str = ""
    for unit in units:
        n = len(_words(unit))
        if current and current_words + n > target_words:
            chunk = "\n\n".join(current)
            chunks.append(chunk)
            tail = _words(chunk)[-overlap_words:] if overlap_words else []
            overlap = " ".join(tail)
            current = [overlap] if overlap else []
            current_words = len(tail)
        current.append(unit)
        current_words += n
    if current and (not chunks or current_words > len(_words(overlap))):
        chunks.append("\n\n".join(current))
    return chunks
