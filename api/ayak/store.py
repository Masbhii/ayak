"""In-memory dataset sessions: TTL + LRU + lock. Free hosting sleeps, so expiry is a normal state."""

from __future__ import annotations

import threading
import time
import uuid
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from .cleaner import CleaningOptions, CleaningResult, compute_view
from .errors import AppError
from .loader import ColType


@dataclass
class DatasetSession:
    dataset_id: str
    filename: str
    source: str
    raw: pd.DataFrame
    typed: pd.DataFrame
    types: dict[str, ColType]
    original_names: dict[str, str]
    meta: dict[str, Any]
    warnings: list[dict[str, Any]] = field(default_factory=list)
    overrides: dict[str, ColType] = field(default_factory=dict)
    day_first: bool | None = None
    cleaning: CleaningOptions = field(default_factory=CleaningOptions)
    _cached_key: tuple[CleaningOptions, tuple[tuple[str, str], ...]] | None = field(
        default=None, init=False, repr=False
    )
    _cached_view: CleaningResult | None = field(default=None, init=False, repr=False)

    def get_view(self) -> CleaningResult:
        """Return cached cleaned view, recomputing only when cleaning options or types change."""
        key = (self.cleaning, tuple(sorted(self.types.items())))
        if self._cached_view is None or self._cached_key != key:
            self._cached_view = compute_view(self.typed, self.cleaning, self.types)
            self._cached_key = key
        return self._cached_view


class DatasetStore:
    def __init__(
        self,
        ttl_seconds: int = 1800,
        max_items: int = 20,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._ttl = ttl_seconds
        self._max = max_items
        self._clock = clock
        self._items: OrderedDict[str, tuple[float, Any]] = OrderedDict()
        self._lock = threading.RLock()

    def _purge(self) -> None:
        now = self._clock()
        for k in [k for k, (t, _) in self._items.items() if now - t > self._ttl]:
            del self._items[k]

    def put(self, value: Any) -> str:
        with self._lock:
            self._purge()
            key = uuid.uuid4().hex
            self._items[key] = (self._clock(), value)
            while len(self._items) > self._max:
                self._items.popitem(last=False)  # evict least recently used
            return key

    def get(self, key: str) -> Any:
        with self._lock:
            self._purge()
            if key not in self._items:
                raise AppError("DATASET_NOT_FOUND", "Sesi data berakhir. Unggah ulang file Anda.", 404)
            _, value = self._items.pop(key)
            self._items[key] = (self._clock(), value)  # touch: refresh TTL, mark most recent
            return value

    def delete(self, key: str) -> None:
        with self._lock:
            self._items.pop(key, None)
