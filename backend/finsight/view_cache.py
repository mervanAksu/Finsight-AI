"""Okuma uç noktaları için süreç içi önbellek (NFR-04: özet ekranı p95 < 2 sn).

30 Kasım 2026 ölçümü (docs/olcumler/README.md): tek ``/overview`` isteği 50 ms sürerken
10 eşzamanlı kullanıcıda p95 3,1 sn oldu. Sürenin yarısından fazlası
``repository.load_sentiment_sections`` (MSFT: yaklaşık 2300 cümle satırının ORM nesnesine
dönüştürülmesi); bu iş Python'un GIL kilidi yüzünden eşzamanlı isteklerde sıraya giriyordu.

Burada yalnızca bu fonksiyonun çıktısı, şirket başına tutulur. Geçerlilik her istekte
veritabanından okunan ucuz bir sürüm damgasıyla (``repository.sentiment_version``) denetlenir;
damga değişince (yeni analiz, yeniden analiz, başka süreçte yenileme) kayıt yeniden yüklenir.
Ek güvence olarak kayıtlar en fazla ``ttl_seconds`` yaşar.

Önbellekteki liste paylaşılır: çağıranlar onu DEĞİŞTİRMEMELİDİR (views.sentiment_view ve
overview_view yalnızca okur, yeni sözlükler üretir).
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
        self.hits = 0
        self.misses = 0

    def get(self, session: Session, company_id: int) -> list[dict]:
        version = repo.sentiment_version(session, company_id)
        now = self._clock()
        with self._lock:
            entry = self._entries.get(company_id)
            if entry is not None and entry[0] == version and now - entry[1] < self.ttl_seconds:
                self._entries.move_to_end(company_id)
                self.hits += 1
                return entry[2]
            self.misses += 1
        # Yükleme kilit dışında: yavaş bir şirket diğer şirketlerin isteklerini bekletmez.
        sections = repo.load_sentiment_sections(session, company_id)
        with self._lock:
            self._entries[company_id] = (version, now, sections)
            self._entries.move_to_end(company_id)
            while len(self._entries) > self.max_companies:
                self._entries.popitem(last=False)
        return sections

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
