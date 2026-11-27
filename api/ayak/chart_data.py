"""Validates a chart request against column types, applies filters, returns a plain ChartSpec.
The frontend turns the spec into a Plotly figure (theme tokens live there)."""

from __future__ import annotations

from typing import Any

import pandas as pd

from . import analyzer
from .errors import AppError

NEED: dict[str, tuple[str, str | None]] = {
    "histogram": ("numeric", None),
    "bar": ("categorical", "numeric"),
    "line": ("datetime", "numeric"),
}


def _col(df: pd.DataFrame, types: dict[str, Any], name: str | None, want: str, role: str) -> str:
    if name is None or name not in df.columns:
        raise AppError(
            "COLUMN_NOT_FOUND",
            f"Kolom {role} '{name}' tidak ada di data.",
            404 if name else 422,
        )
    got = types[name]
    ok = got == want or (want == "categorical" and got in ("categorical", "text"))
    if not ok:
        raise AppError(
            "COLUMN_TYPE_MISMATCH",
            f"Kolom '{name}' bertipe {got}; untuk sumbu {role} grafik ini diperlukan kolom {want}.",
            details={"column": name, "got": got, "want": want},
        )
    return name


def apply_filters(
    df: pd.DataFrame,
    filters: dict[str, Any] | None,
    types: dict[str, Any],
) -> pd.DataFrame:
    out = df
    f = filters or {}
    for c, vals in (f.get("categorical") or {}).items():
        _col(out, types, c, "categorical", "filter")
        if not vals:
            raise AppError("FILTER_EMPTY_SELECTION", f"Pilih minimal satu nilai untuk filter '{c}'.")
        out = out[out[c].isin(vals)]
    for c, vals in (f.get("categoricalExclude") or {}).items():
        _col(out, types, c, "categorical", "filter")
        if vals:
            out = out[~out[c].isin(vals)]
    for c, r in (f.get("date") or {}).items():
        _col(out, types, c, "datetime", "filter")
        if r.get("start"):
            out = out[out[c] >= pd.Timestamp(r["start"])]
        if r.get("end"):
            out = out[out[c] < pd.Timestamp(r["end"]) + pd.DateOffset(days=1)]  # end date is inclusive
    for c, r in (f.get("numeric") or {}).items():
        _col(out, types, c, "numeric", "filter")
        if r.get("min") is not None:
            out = out[out[c] >= r["min"]]
        if r.get("max") is not None:
            out = out[out[c] <= r["max"]]
    return out


def build_chart(df: pd.DataFrame, types: dict[str, Any], req: dict[str, Any]) -> dict[str, Any]:
    kind = req.get("type")
    if kind not in NEED:
        raise AppError("INVALID_REQUEST", "Jenis grafik harus histogram, bar, atau line.")
    df = apply_filters(df, req.get("filters"), types)
    if df.empty:
        raise AppError("NO_DATA", "Filter ini menghasilkan 0 baris. Longgarkan filter.")
    agg = req.get("agg", "sum")
    x_want, y_want = NEED[kind]
    x = _col(df, types, req.get("x"), x_want, "X")
    base: dict[str, Any] = {"type": kind, "x": x, "rowsUsed": int(len(df))}
    if kind == "histogram":
        return {**base, **analyzer.histogram_bins(df, x)}
    y = None if agg == "count" else _col(df, types, req.get("y"), y_want or "numeric", "Y")
    if kind == "bar":
        return {
            **base,
            "y": y,
            "agg": agg,
            **analyzer.aggregate_by_category(df, x, y, agg, int(req.get("topN", 15))),
        }
    freq = req.get("freq", "month")
    return {
        **base,
        "y": y,
        "agg": agg,
        "freq": freq,
        **analyzer.aggregate_by_time(df, x, y, agg, freq),
    }
