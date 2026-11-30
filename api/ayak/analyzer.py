"""Statistics + generic aggregation. Column names are parameters; nothing is domain-specific."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from .errors import AppError
from .explain import Explain, fmt_id

AGGS = ("sum", "mean", "median", "count")
FREQS = {"day": "D", "week": "W-MON", "month": "MS"}


def _num(x: Any) -> float | None:
    return None if x is None or pd.isna(x) else float(x)


def summarize(df: pd.DataFrame, types: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    numeric: list[dict[str, Any]] = []
    categorical: list[dict[str, Any]] = []
    dates: list[dict[str, Any]] = []
    for c, t in types.items():
        if c not in df.columns:
            continue
        s = df[c]
        valid_n = int(s.notna().sum())
        miss_n = int(s.isna().sum())
        base = {"column": c, "count": valid_n, "missing": miss_n}
        if t == "numeric":
            mean_v = _num(s.mean())
            median_v = _num(s.median())
            std_v = _num(s.std(ddof=1)) if valid_n >= 2 else None
            min_v = _num(s.min())
            max_v = _num(s.max())
            exp = (
                Explain()
                .uses([c])
                .step(
                    "Saring nilai terisi",
                    f"Menggunakan {fmt_id(valid_n)} baris terisi pada '{c}'; "
                    f"{fmt_id(miss_n)} baris kosong dikecualikan.",
                )
                .step(
                    "Hitung statistik angka",
                    "Rata-rata = jumlah dibagi n; median = nilai tengah; "
                    "simpangan baku memakai rumus sampel (ddof=1); min dan maks dari nilai ekstrem.",
                )
                .rows(valid_n)
                .exclude(f"nilai {c} kosong", miss_n)
            )
            numeric.append(
                {
                    **base,
                    "mean": mean_v,
                    "median": median_v,
                    "std": std_v,
                    "min": min_v,
                    "max": max_v,
                    "explain": exp.to_dict(),
                }
            )
        elif t == "datetime":
            non_null = s.dropna()
            exp = (
                Explain()
                .uses([c])
                .step(
                    "Saring tanggal terisi",
                    f"Menggunakan {fmt_id(valid_n)} baris terisi pada '{c}'; "
                    f"{fmt_id(miss_n)} baris kosong dikecualikan.",
                )
                .step(
                    "Tentukan rentang tanggal",
                    "Ambil tanggal paling awal dan paling akhir dari seluruh baris terisi.",
                )
                .rows(valid_n)
                .exclude(f"nilai {c} kosong", miss_n)
            )
            dates.append(
                {
                    **base,
                    "min": None if non_null.empty else non_null.min().isoformat(),
                    "max": None if non_null.empty else non_null.max().isoformat(),
                    "explain": exp.to_dict(),
                }
            )
        else:
            vc = s.value_counts()
            uniq_n = int(s.nunique())
            exp = (
                Explain()
                .uses([c])
                .step(
                    "Hitung frekuensi nilai",
                    f"Menghitung {fmt_id(uniq_n)} nilai unik dari {fmt_id(valid_n)} baris terisi pada '{c}'; "
                    "nilai terbanyak dipilih dari frekuensi tertinggi.",
                )
                .rows(valid_n)
                .exclude(f"nilai {c} kosong", miss_n)
            )
            categorical.append(
                {
                    **base,
                    "type": t,
                    "unique": uniq_n,
                    "top": None if vc.empty else str(vc.index[0]),
                    "topCount": 0 if vc.empty else int(vc.iloc[0]),
                    "explain": exp.to_dict(),
                }
            )
    return {"numeric": numeric, "categorical": categorical, "datetime": dates}


def column_values(
    df: pd.DataFrame,
    types: dict[str, Any],
    name: str,
    limit: int = 200,
) -> dict[str, Any]:
    """Return filter UI values/ranges for a single column."""
    if name not in df.columns or name not in types:
        raise AppError("COLUMN_NOT_FOUND", f"Kolom '{name}' tidak ada di data.", 404)
    if limit < 1:
        raise AppError("INVALID_REQUEST", "Parameter limit minimal 1.")
    t = types[name]
    s = df[name].dropna()
    if t == "numeric":
        return {
            "min": None if s.empty else float(s.min()),
            "max": None if s.empty else float(s.max()),
        }
    if t == "datetime":
        return {
            "min": None if s.empty else s.min().date().isoformat(),
            "max": None if s.empty else s.max().date().isoformat(),
        }
    vc = s.astype(str).value_counts().head(limit)
    return {"values": [{"value": str(k), "count": int(v)} for k, v in vc.items()]}


def _reduce(grouped: Any, agg: str) -> pd.Series:
    if agg not in AGGS:
        raise AppError("INVALID_REQUEST", f"Agregasi harus salah satu dari {', '.join(AGGS)}.")
    return getattr(grouped, agg)()


def aggregate_by_category(
    df: pd.DataFrame,
    cat: str,
    num: str | None,
    agg: str,
    top_n: int = 15,
) -> dict[str, Any]:
    if top_n < 2:
        raise AppError("INVALID_REQUEST", "Nilai topN minimal 2.")
    if agg == "count":
        ser = df.dropna(subset=[cat]).groupby(cat).size()
    else:
        ser = _reduce(df.dropna(subset=[cat]).groupby(cat)[num], agg)
    ser = ser.dropna().sort_index().sort_values(ascending=False, kind="stable")  # ties: alphabetical
    if ser.empty:
        raise AppError("NO_DATA", "Tidak ada data pada kolom ini untuk diagregasi.")
    hidden = max(0, len(ser) - top_n)
    ser = ser.head(top_n)
    return {
        "labels": [str(i) for i in ser.index],
        "values": [float(v) for v in ser.values],
        "hiddenCategories": hidden,
    }


def aggregate_by_time(
    df: pd.DataFrame,
    date: str,
    num: str | None,
    agg: str,
    freq: str,
) -> dict[str, Any]:
    if freq not in FREQS:
        raise AppError("INVALID_REQUEST", "Granularitas harus day, week, atau month.")
    g = df.dropna(subset=[date])
    if g.empty:
        raise AppError("NO_DATA", "Tidak ada data pada rentang ini.")
    kw: dict[str, str] = {"label": "left", "closed": "left"} if freq == "week" else {}
    target_col = num if agg != "count" or num else date
    rs = g.set_index(date, drop=False)[target_col].resample(FREQS[freq], **kw)
    ser = rs.count() if agg == "count" else _reduce(rs, agg)
    return {
        "labels": [t.date().isoformat() for t in ser.index],
        "values": [_num(v) for v in ser.values],
    }


def histogram_bins(df: pd.DataFrame, col: str, max_bins: int = 40) -> dict[str, Any]:
    s = df[col].dropna().astype(float)
    if s.empty:
        raise AppError("NO_DATA", "Kolom ini tidak punya nilai pada data saat ini.")
    counts, edges = np.histogram(s, bins="auto")
    if len(counts) > max_bins:
        counts, edges = np.histogram(s, bins=max_bins)
    return {
        "bins": [
            {"start": float(edges[i]), "end": float(edges[i + 1]), "count": int(counts[i])}
            for i in range(len(counts))
        ],
        "total": int(len(s)),
    }
