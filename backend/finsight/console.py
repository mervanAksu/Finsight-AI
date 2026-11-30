"""Komut satırı araçları için konsol yardımcısı.

Windows'ta çıktı dosyaya veya boruya yönlendirildiğinde (``> sonuc.txt``, ``| Select-Object``)
Python yerel kod sayfasını (Türkçe Windows'ta cp1254) kullanır. Bu kod sayfasında olmayan bir
karakter ("→", "≥") ``print`` sırasında ``UnicodeEncodeError`` ile aracı çökertiyordu
(30 Kasım 2026 ölçümünde ``attack_sim.py``). Kodlama değiştirilmez (Türkçe harfler cp1254'te
doğru görünür); yalnızca kodlanamayan karakter çökme yerine "?" olarak yazılır.
"""

from __future__ import annotations

import sys


def safe_stdio() -> None:
    """stdout / stderr kodlaması UTF-8 değilse hata davranışını ``replace`` yapar."""
    for stream in (sys.stdout, sys.stderr):
        encoding = (getattr(stream, "encoding", None) or "").lower().replace("-", "")
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None and encoding not in ("utf8", "utf8sig"):
            reconfigure(errors="replace")
