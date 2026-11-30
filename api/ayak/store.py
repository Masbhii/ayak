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
from .insights import insights as compute_insights
from .loader import ColType
from .pipeline import CleaningStep, ReplayResult, replay
from .quality import quality_report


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
    raw_unstripped: pd.DataFrame | None = None
    cleaning_steps: list[CleaningStep] = field(default_factory=list)
    version: int = 1
    _cached_key: tuple[CleaningOptions, tuple[tuple[str, str], ...]] | None = field(
        default=None, init=False, repr=False
    )
    _cached_view: CleaningResult | None = field(default=None, init=False, repr=False)
    _cached_replay_version: int = field(default=-1, init=False, repr=False)
    _cached_replay: ReplayResult | None = field(default=None, init=False, repr=False)
    _cached_quality_version: int = field(default=-1, init=False, repr=False)
    _cached_quality: dict[str, Any] | None = field(default=None, init=False, repr=False)
    _cached_insights_version: int = field(default=-1, init=False, repr=False)
    _cached_insights: list[dict[str, Any]] | None = field(default=None, init=False, repr=False)

    def raw_for_quality(self) -> pd.DataFrame:
        return self.raw_unstripped if self.raw_unstripped is not None else self.raw

    def bump_version(self) -> None:
        self.version += 1

    def get_replay(self) -> ReplayResult:
        """Return cached replay result for the current version."""
        if self._cached_replay is None or self._cached_replay_version != self.version:
            default_dec = str(self.meta.get("defaultDecimal", "."))
            self._cached_replay = replay(
                self.raw_for_quality(),
                self.typed,
                self.types,
                self.cleaning_steps,
                default_decimal=default_dec,
            )
            self._cached_replay_version = self.version
        return self._cached_replay

    def get_view(self) -> CleaningResult:
        """Return current cleaned view (step pipeline when steps exist, else legacy options)."""
        if self.cleaning_steps:
            rep = self.get_replay()
            return CleaningResult(
                df=rep.typed,
                before=rep.before,
                after=rep.after,
                report={
                    "emptyColumnsRemoved": max(0, rep.before["columns"] - rep.after["columns"]),
                    "duplicatesRemoved": 0,
                    "rowsDroppedForMissing": 0,
                    "cellsFilled": sum(int(i["impact"]["changedCells"]) for i in rep.impacts),
                },
            )
        key = (self.cleaning, tuple(sorted(self.types.items())))
        if self._cached_view is None or self._cached_key != key:
            self._cached_view = compute_view(self.typed, self.cleaning, self.types)
            self._cached_key = key
        return self._cached_view

    def get_effective_types(self) -> dict[str, ColType]:
        if self.cleaning_steps:
            return self.get_replay().types
        return self.types

    def get_quality(self) -> dict[str, Any]:
        """Return cached QualityReport for the current dataset version (D22)."""
        if self._cached_quality is None or self._cached_quality_version != self.version:
            rep = self.get_replay()
            self._cached_quality = quality_report(rep.raw, rep.typed, rep.types)
            self._cached_quality_version = self.version
        return self._cached_quality

    def get_insights(self) -> list[dict[str, Any]]:
        """Return cached Insights list for the current dataset version (D22)."""
        if self._cached_insights is None or self._cached_insights_version != self.version:
            view = self.get_view()
            eff_types = self.get_effective_types()
            self._cached_insights = compute_insights(view.df, eff_types)
            self._cached_insights_version = self.version
        return self._cached_insights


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
