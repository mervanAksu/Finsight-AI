"""Okuma uç noktaları için süreç içi önbellek (NFR-04: özet ekranı p95 < 2 sn).

30 Kasım 2026 ölçümü (docs/olcumler/README.md): tek ``/overview`` isteği 50 ms sürerken
10 eşzamanlı kullanıcıda p95 3,1 sn oldu. Sürenin yarısından fazlası
``repository.load_sentiment_sections`` (MSFT: yaklaşık 2300 cümle satırının ORM nesnesine
dönüştürülmesi); bu iş Python'un GIL kilidi yüzünden eşzamanlı isteklerde sıraya giriyordu.

Burada yalnızca bu fonksiyonun bölüm / cümle verisi, şirket başına tutulur:

- Geçerlilik her istekte veritabanından okunan ucuz bir sürüm damgasıyla
  (``repository.sentiment_version``) denetlenir. Damga yeni analiz, yeniden analiz (aynı
  kimliklerle bile: ``Filing.analyzed_at`` aynı commit'te yazılır) ve başka süreçteki yenilemeyle
  değişir; değişince kayıt yeniden yüklenir.
- Başvuru meta verisi (form, tarih, url) önbellekten DEĞİL, her istekte taze okunur
  (``repository.analyzed_filings``): ``save_collected`` analiz edilmiş başvuruların meta
  verisini yeniden yazabilir; aynı yanıtta aynı başvuru için iki farklı kaynak bağlantısı
  görünmemeli (NFR-06).
- Aynı şirket için eşzamanlı eksik okumalarda yükleme bir kez yapılır (şirket başına kilit);
  diğer istekler bekleyip sonucu paylaşır.
- Kayıtlar en fazla ``ttl_seconds`` yaşar (ek güvence).

Dönen liste her istekte yenidir (bölüm sözlükleri yüzeysel kopya), ama ``sentences`` listeleri
paylaşılır: çağıranlar onları DEĞİŞTİRMEMELİDİR (views yalnızca okur, yeni yapılar üretir).
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Callable

from sqlalchemy.orm import Session

from . import repository as repo

DEFAULT_TTL_SECONDS = 300.0
DEFAULT_MAX_COMPANIES = 32


class SentimentSectionsCache:
    """Şirket başına ``load_sentiment_sections`` önbelleği (iş parçacığı güvenli, LRU)."""

    def __init__(self, ttl_seconds: float = DEFAULT_TTL_SECONDS,
                 max_companies: int = DEFAULT_MAX_COMPANIES,
                 clock: Callable[[], float] = time.monotonic) -> None:
        self.ttl_seconds = ttl_seconds
        self.max_companies = max_companies
        self._clock = clock
        self._lock = threading.Lock()
        # company_id -> (sürüm damgası, yükleme zamanı, bölümler)
        self._entries: OrderedDict[int, tuple[tuple, float, list[dict]]] = OrderedDict()
        self._load_locks: dict[int, threading.Lock] = {}
        self.hits = 0
        self.misses = 0

    def _valid(self, company_id: int, version: tuple, now: float) -> list[dict] | None:
        """Kilit altında çağrılır: geçerli kayıt varsa bölümler, yoksa None."""
        entry = self._entries.get(company_id)
        if entry is not None and entry[0] == version and now - entry[1] < self.ttl_seconds:
            self._entries.move_to_end(company_id)
            return entry[2]
        return None

    def _sections(self, session: Session, company_id: int) -> list[dict]:
        version = repo.sentiment_version(session, company_id)
        with self._lock:
            cached = self._valid(company_id, version, self._clock())
            if cached is not None:
                self.hits += 1
                return cached
            load_lock = self._load_locks.setdefault(company_id, threading.Lock())
        # Şirket başına tek yükleyici; yavaş bir şirket diğer şirketlerin isteklerini bekletmez.
        with load_lock:
            with self._lock:
                cached = self._valid(company_id, version, self._clock())
                if cached is not None:  # beklerken başka istek yükledi
                    self.hits += 1
                    return cached
                self.misses += 1
            sections = repo.load_sentiment_sections(session, company_id)
            with self._lock:
                self._entries[company_id] = (version, self._clock(), sections)
                self._entries.move_to_end(company_id)
                while len(self._entries) > self.max_companies:
                    evicted, _ = self._entries.popitem(last=False)
                    self._load_locks.pop(evicted, None)
        return sections

    def get(self, session: Session, company_id: int) -> list[dict]:
        """``repository.load_sentiment_sections`` ile aynı içerik; başvuru meta verisi taze."""
        sections = self._sections(session, company_id)
        if not sections:
            return []
        filings = repo.analyzed_filings(session, company_id)
        return [{**s, "filing": filings.get((s.get("filing") or {}).get("id"), s.get("filing"))}
                for s in sections]

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
            self._load_locks.clear()
