"""Opt-in cleaning. Every function takes a DataFrame and returns a NEW one."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

import pandas as pd

MissingStrategy = Literal["leave", "drop_rows", "fill_mean"]


@dataclass(frozen=True)
class CleaningOptions:
    drop_empty_columns: bool = False
    drop_duplicates: bool = False
    missing: MissingStrategy = "leave"


@dataclass
class CleaningResult:
    df: pd.DataFrame
    before: dict[str, int]
    after: dict[str, int]
    report: dict[str, int] = field(default_factory=dict)


def drop_empty_columns(df: pd.DataFrame) -> pd.DataFrame:
    return df.dropna(axis=1, how="all").copy()


def drop_duplicate_rows(df: pd.DataFrame) -> pd.DataFrame:
    return df.drop_duplicates().reset_index(drop=True)


def handle_missing(df: pd.DataFrame, strategy: MissingStrategy, numeric_cols: list[str]) -> pd.DataFrame:
    if strategy == "leave":
        return df.copy()
    if strategy == "drop_rows":
        return df.dropna().reset_index(drop=True)
    out = df.copy()  # fill_mean: numeric columns only; other columns are never touched
    for c in numeric_cols:
        if c in out.columns and out[c].notna().any():
            out[c] = out[c].fillna(out[c].mean())
    return out


def apply_cleaning(df: pd.DataFrame, opts: CleaningOptions, types: dict[str, Any]) -> CleaningResult:
    before = {"rows": len(df), "columns": len(df.columns)}
    cur = df
    report = {
        "emptyColumnsRemoved": 0,
        "duplicatesRemoved": 0,
        "rowsDroppedForMissing": 0,
        "cellsFilled": 0,
    }
    if opts.drop_empty_columns:
        n = len(cur.columns)
        cur = drop_empty_columns(cur)
        report["emptyColumnsRemoved"] = n - len(cur.columns)
    if opts.drop_duplicates:
        n = len(cur)
        cur = drop_duplicate_rows(cur)
        report["duplicatesRemoved"] = n - len(cur)
    numeric = [c for c, t in types.items() if t == "numeric" and c in cur.columns]
    if opts.missing == "drop_rows":
        n = len(cur)
        cur = handle_missing(cur, "drop_rows", numeric)
        report["rowsDroppedForMissing"] = n - len(cur)
    elif opts.missing == "fill_mean":
        filled = int(cur[numeric].isna().sum().sum()) if numeric else 0
        cur = handle_missing(cur, "fill_mean", numeric)
        report["cellsFilled"] = filled - (int(cur[numeric].isna().sum().sum()) if numeric else 0)
    else:
        cur = cur.copy()
    return CleaningResult(cur, before, {"rows": len(cur), "columns": len(cur.columns)}, report)


def compute_view(typed: pd.DataFrame, options: CleaningOptions, types: dict[str, Any]) -> CleaningResult:
    """Compute the cleaned view DataFrame and impact report without mutating `typed`."""
    return apply_cleaning(typed, options, types)


def completeness_pct(df: pd.DataFrame) -> float:
    """Return share of non-missing cells rounded to 1 decimal place."""
    if df.size == 0:
        return 0.0
    return round(float(df.notna().sum().sum()) / float(df.size) * 100.0, 1)
