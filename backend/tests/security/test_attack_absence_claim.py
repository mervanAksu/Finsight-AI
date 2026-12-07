"""Saldırı testleri — v1.15 yokluk iddiası kalıbı ReDoS (SEC-08, CWE-1333, FR-10).

Saldırganın amacı: LLM cevabına (veya istem enjeksiyonuyla LLM'e yazdırılan metne) uzun,
kalıbın geri izlemesini tetikleyen dizi koyarak `/ask` iş parçacığını kilitlemek.
Hedef: ``rag.has_absence_claim``. Her yük ayrı bir Python sürecinde zaman sınırıyla çalışır;
içe aktarma süresi ölçülmez (t0 içe aktarmadan sonra sıfırlanır). Beklenen savunma: < 1 sn
süreç CPU zamanı (``time.process_time``). ReDoS bir CPU maliyetidir; duvar saati, paralel
testlerin yükü altında sınırı haksız yere aşabiliyordu. Kilitlenmeye karşı duvar saati zaman
aşımı (``timeout``) ayrıca korunur.
"""

import pathlib
import subprocess
import sys

import pytest

BACKEND = pathlib.Path(__file__).resolve().parents[2]
REDOS_LIMIT_SECONDS = 1.0


def _run_with_limit(code: str, limit: float) -> float | None:
    """Kodu ayrı Python sürecinde çalıştırır; süreyi (sn) veya sınır aşıldıysa None döndürür."""
    script = ("import sys, time; sys.path.insert(0, %r)\n" % str(BACKEND)
              + "t0 = time.process_time()\n" + code + "\nprint(time.process_time() - t0)")
    try:
        out = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True,
                             timeout=limit + 5.0, check=True)  # +5 sn: yorumlayıcı açılışı
    except subprocess.TimeoutExpired:
        return None
    return float(out.stdout.strip().splitlines()[-1])


PAYLOADS = {
    "not_long_adverb": "'not ' + 'a' * 100_000 + 'ly'",
    "not_quickly_repeat": "'not quickly ' * 20_000",
    "no_repeat": "'no ' * 50_000",
    "is_repeat_silent": "'is ' * 50_000 + 'silent'",
    "bilgi_repeat": "'bilgi' * 20_000",
    "veri_long_suffix": "'veri' + 'ş' * 50_000",
    # İnceleme turu 2 (DÜŞÜK 6): ≈200K karakter
    "mis_repeat": "'amış ' * 40_000",
    "none_of_the_repeat": "'none of the a ' * 14_000",
    "mis_de_repeat": "'xmış de ' * 25_000",
    "dont_repeat": "\"don't \" * 33_000",
    "neither_repeat": "'neither a b ' * 16_000",
    "nothing_in_repeat": "'nothing in the a b ' * 10_000",
}


@pytest.mark.parametrize("name", sorted(PAYLOADS))
def test_sec08_redos_absence_claim_pattern(name):
    """SEC-08 (CWE-1333) / FR-10: `has_absence_claim` uzun saldırı girdisinde doğrusal kalır."""
    elapsed = _run_with_limit(
        "from finsight.rag import has_absence_claim\n"
        f"payload = {PAYLOADS[name]}\n"
        "t0 = time.process_time()  # içe aktarma ve yük kurulumu ölçülmez\n"
        "has_absence_claim(payload)", REDOS_LIMIT_SECONDS)
    assert elapsed is not None and elapsed < REDOS_LIMIT_SECONDS, \
        f"has_absence_claim sınırı aştı ({name}): {elapsed!r} sn (None = süreç öldürüldü)"
