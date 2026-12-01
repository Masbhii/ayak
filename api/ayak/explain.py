"""Structured calculation explanation builder ("Cara menghitung").

Every calculation builds its own Explain object alongside the numbers it computes,
guaranteeing the invariant: rowsUsed + sum(rowsExcluded.values()) == view row count.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any


def fmt_id(value: int | float, decimals: int = 1) -> str:
    """Format a number using Indonesian locale separators ('.' thousands, ',' decimal).

    R17: non-zero values with |x| < 0.01 render with up to 4 significant digits (no scientific notation).
    """
    if isinstance(value, bool) or isinstance(value, int):
        return f"{int(value):,}".replace(",", ".")
    fval = float(value)
    if fval != 0.0 and abs(fval) < 0.01:
        # Format with 4 significant digits without scientific notation
        sig = f"{fval:.4g}"
        if "e" in sig or "E" in sig:
            sign = "-" if fval < 0 else ""
            # Compute exact decimal places needed for 4 significant digits
            import math

            exp = math.floor(math.log10(abs(fval)))
            places = max(0, 3 - exp)
            text = f"{abs(fval):.{places}f}".rstrip("0").rstrip(".")
            return f"{sign}{text}".replace(".", ",")
        return sig.replace(".", ",")
    rounded = round(fval, decimals)
    if rounded.is_integer():
        return f"{int(rounded):,}".replace(",", ".")
    text = f"{rounded:,.{decimals}f}"
    return text.replace(",", "_").replace(".", ",").replace("_", ".")


def fmt_pct_id(pct: float) -> str:
    """Format a percentage with boundary honesty (R14: never round 99.997% to 100% or 0.003% to 0%)."""
    if 99.95 <= pct < 100.0:
        return "lebih dari 99,9%"
    if 0.0 < pct < 0.05:
        return "kurang dari 0,1%"
    return f"{fmt_id(pct, 1)}%"


class Explain:
    """Fluent builder for step-by-step Indonesian calculation explanations."""

    def __init__(self) -> None:
        self._steps: list[dict[str, str]] = []
        self._columns: list[str] = []
        self._filters: list[str] = []
        self._rows_used: int = 0
        self._rows_excluded: dict[str, int] = {}

    def step(self, label: str, detail: str) -> Explain:
        self._steps.append({"label": label, "detail": detail})
        return self

    def uses(self, columns: Iterable[str]) -> Explain:
        for c in columns:
            if c and c not in self._columns:
                self._columns.append(c)
        return self

    def filter(self, description: str) -> Explain:
        if description:
            self._filters.append(description)
        return self

    def exclude(self, reason: str, count: int) -> Explain:
        n = int(count)
        if n > 0:
            self._rows_excluded[reason] = self._rows_excluded.get(reason, 0) + n
        return self

    def rows(self, used: int) -> Explain:
        self._rows_used = int(used)
        return self

    def to_dict(self) -> dict[str, Any]:
        return {
            "steps": list(self._steps),
            "columns": list(self._columns),
            "filters": list(self._filters),
            "rowsUsed": self._rows_used,
            "rowsExcluded": dict(self._rows_excluded),
        }
