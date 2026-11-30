"""console.safe_stdio: Windows'ta yönlendirilen çıktıda cp1254 çökmesi olmaz (komut satırı
araçları; 30 Kasım 2026 attack_sim.py hatası)."""

import io
import sys

from finsight.console import safe_stdio


def _stream(encoding: str) -> io.TextIOWrapper:
    return io.TextIOWrapper(io.BytesIO(), encoding=encoding, errors="strict", newline="\n")


def test_cp1254_stream_replaces_unencodable_but_keeps_turkish(monkeypatch):
    out, err = _stream("cp1254"), _stream("cp1254")
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", err)
    safe_stdio()
    print("Özet: ENGELLENDİ → şğıöçü ≥ 2")  # düzeltmeden önce UnicodeEncodeError
    out.flush()
    text = out.buffer.getvalue().decode("cp1254")
    assert text == "Özet: ENGELLENDİ ? şğıöçü ? 2\n"
    assert err.errors == "replace"


def test_utf8_stream_untouched(monkeypatch):
    out = _stream("utf-8")
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", _stream("utf-8"))
    safe_stdio()
    assert out.errors == "strict"
    print("→")
    out.flush()
    assert out.buffer.getvalue().decode("utf-8") == "→\n"


def test_attack_sim_safe_stdio_survives_cp1254(monkeypatch):
    """attack_sim.py bağımsız bir betiktir (finsight'ı içe aktarmaz); kendi _safe_stdio kopyası
    da aynı davranır: başlık satırındaki "→" cp1254 akışında çökme yerine "?" yazılır."""
    import importlib.util
    import pathlib

    path = pathlib.Path(__file__).parent / "security" / "attack_sim.py"
    spec = importlib.util.spec_from_file_location("attack_sim_console", path)
    mod = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, mod)  # dataclass'lar modülü sys.modules'ta arar
    spec.loader.exec_module(mod)
    out = _stream("cp1254")
    monkeypatch.setattr(sys, "stdout", out)
    monkeypatch.setattr(sys, "stderr", _stream("cp1254"))
    mod._safe_stdio()
    print("saldırı simülasyonu → http://127.0.0.1:8000")
    out.flush()
    assert out.buffer.getvalue().decode("cp1254").startswith("saldırı simülasyonu ? ")
