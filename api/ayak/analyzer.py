"""Statistics + generic aggregation. Column names are parameters; nothing is domain-specific."""

from __future__ import annotations

import math
from typing import Any, Literal

import numpy as np
import pandas as pd

from .errors import AppError
from .explain import Explain, fmt_id

AGGS = ("sum", "mean", "median", "count")
FREQS = {"day": "D", "week": "W-MON", "month": "MS"}
ColRole = Literal["measure", "dimension", "id", "constant", "empty"]

ID_LIKE_MIN_N = 20
ID_LIKE_UNIQUE_RATIO = 0.95
_ID_NAME_TOKENS = ("id", "kode", "code", "nomor", "number", "no", "trx", "ref", "sku", "invoice")
_UNIT_NAME_TOKENS = ("currency", "mata_uang", "unit", "satuan")
_ISO_CURRENCIES = {
    "IDR",
    "USD",
    "EUR",
    "SGD",
    "GBP",
    "JPY",
    "AUD",
    "MYR",
    "THB",
    "CNY",
    "HKD",
    "KRW",
    "CAD",
    "CHF",
}


def _name_has_token(col_name: str, tokens: tuple[str, ...]) -> bool:
    parts = [p for p in col_name.lower().split("_") if p]
    return any(p in tokens for p in parts) or any(t in col_name.lower() for t in ("mata_uang", "currency"))


def is_id_like_series(series: pd.Series, col_type: str, col_name: str = "") -> bool:
    """Detect ID columns (text or integer IDs) without false-flagging continuous or random metrics."""
    if col_type in ("datetime", "time"):
        return False
    s = series.dropna()
    n = len(s)
    if n < ID_LIKE_MIN_N:
        return False
    if (int(s.nunique()) / n) <= ID_LIKE_UNIQUE_RATIO:
        return False
    if col_type == "numeric":
        arr = s.to_numpy(dtype=float, copy=False)
        if not np.all(np.isfinite(arr)) or not np.all(arr == np.floor(arr)):
            return False
        name_hint = _name_has_token(col_name, _ID_NAME_TOKENS)
        diffs = np.diff(arr)
        mostly_mono = len(diffs) > 0 and (
            float(np.mean(diffs >= 0)) >= 0.90 or float(np.mean(diffs <= 0)) >= 0.90
        )
        span_consecutive = float(arr.max() - arr.min()) <= max(n * 2.0, 100.0)
        return name_hint or mostly_mono or span_consecutive
    return True


def column_roles(df: pd.DataFrame, types: dict[str, Any]) -> dict[str, ColRole]:
    """Classify every column into measure | dimension | id | constant | empty (R1)."""
    roles: dict[str, ColRole] = {}
    if df.empty:
        for c in df.columns:
            roles[c] = "empty"
        return roles
    non_empty = df[~df.isna().all(axis=1)]
    dedup = non_empty.drop_duplicates()
    for c in df.columns:
        col_type = str(types.get(c, "categorical"))
        s = df[c]
        n_valid = int(s.notna().sum())
        if n_valid == 0:
            roles[c] = "empty"
        elif n_valid >= 2 and int(s.nunique(dropna=True)) == 1:
            roles[c] = "constant"
        elif is_id_like_series(dedup[c], col_type, col_name=c):
            roles[c] = "id"
        elif col_type == "numeric":
            roles[c] = "measure"
        else:
            roles[c] = "dimension"
    return roles


def is_measure_candidate(
    df: pd.DataFrame,
    types: dict[str, Any],
    col: str,
    roles: dict[str, ColRole] | None = None,
) -> bool:
    """Single source of truth for automatic numeric measure selection (R1)."""
    if col not in df.columns or types.get(col) != "numeric":
        return False
    r = roles if roles is not None else column_roles(df, types)
    return r.get(col) == "measure"


def detect_unit_column(df: pd.DataFrame, types: dict[str, Any]) -> dict[str, Any] | None:
    """Detect mixed currency/unit column (2-5 unique values, >1 present) for R6 notes."""
    for c in df.columns:
        if types.get(c) not in ("categorical", "text"):
            continue
        s = df[c].dropna().astype(str).str.strip()
        if s.empty:
            continue
        vc = s.value_counts()
        uniq_vals = [str(v) for v in vc.index.tolist()]
        if not (2 <= len(uniq_vals) <= 5):
            continue
        is_iso = all(v.upper() in _ISO_CURRENCIES for v in uniq_vals)
        name_match = _name_has_token(c, _UNIT_NAME_TOKENS)
        if is_iso or name_match:
            counts = {str(k): int(v) for k, v in vc.items()}
            parts = ", ".join(f"{k} {fmt_id(v)}" for k, v in counts.items())
            unit_names = list(counts.keys())
            short_units = (
                f"{unit_names[0]} dan {unit_names[1]}"
                if len(unit_names) == 2
                else f"{', '.join(unit_names[:-1])}, dan {unit_names[-1]}"
            )
            return {
                "column": c,
                "counts": counts,
                "note": (
                    f"Data ini mencampur beberapa satuan pada kolom '{c}' ({parts}); "
                    "angka gabungan lintas satuan mungkin tidak bermakna."
                ),
                "shortNote": f"Menggabungkan {short_units}.",
            }
    return None


def _num(x: Any) -> float | None:
    return None if x is None or pd.isna(x) else float(x)


def summarize(df: pd.DataFrame, types: dict[str, Any]) -> dict[str, Any]:
    numeric: list[dict[str, Any]] = []
    categorical: list[dict[str, Any]] = []
    dates: list[dict[str, Any]] = []
    times: list[dict[str, Any]] = []
    roles = column_roles(df, types)
    unit_info = detect_unit_column(df, types)
    for c, t in types.items():
        if c not in df.columns:
            continue
        s = df[c]
        valid_n = int(s.notna().sum())
        miss_n = int(s.isna().sum())
        role = roles.get(c, "dimension")
        base = {"column": c, "role": role, "count": valid_n, "missing": miss_n}
        if t == "numeric":
            is_id = role == "id"
            mean_v = None if is_id else _num(s.mean())
            median_v = None if is_id else _num(s.median())
            std_v = None if (is_id or valid_n < 2) else _num(s.std(ddof=1))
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
            )
            if is_id:
                exp.step(
                    "Kolom pengenal (ID)",
                    "Kolom ini berperan sebagai ID; rata-rata, median, dan simpangan baku disembunyikan.",
                )
            else:
                exp.step(
                    "Hitung statistik angka",
                    "Rata-rata = jumlah dibagi n; median = nilai tengah; "
                    "simpangan baku memakai rumus sampel (ddof=1); min dan maks dari nilai ekstrem.",
                )
            exp.rows(valid_n).exclude(f"nilai {c} kosong", miss_n)
            numeric.append(
                {
                    **base,
                    "mean": mean_v,
                    "median": median_v,
                    "std": std_v,
                    "min": min_v,
                    "max": max_v,
                    "unitNote": None if is_id else (unit_info["note"] if unit_info else None),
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
        elif t == "time":
            non_null = s.dropna().astype(str).str.strip()
            min_t = None if non_null.empty else str(non_null.min())
            max_t = None if non_null.empty else str(non_null.max())
            hours = non_null.str.slice(0, 2)
            h_vc = hours.value_counts()
            top_hour = None if h_vc.empty else f"{h_vc.index[0]}:00"
            top_hour_cnt = 0 if h_vc.empty else int(h_vc.iloc[0])
            exp = (
                Explain()
                .uses([c])
                .step(
                    "Saring waktu terisi",
                    f"Menggunakan {fmt_id(valid_n)} baris terisi pada '{c}'; "
                    f"{fmt_id(miss_n)} baris kosong dikecualikan.",
                )
                .step(
                    "Tentukan rentang dan jam tersering",
                    f"Paling awal {min_t or '—'}, paling akhir {max_t or '—'}; "
                    f"jam tersering {top_hour or '—'} ({fmt_id(top_hour_cnt)} baris).",
                )
                .rows(valid_n)
                .exclude(f"nilai {c} kosong", miss_n)
            )
            times.append(
                {
                    **base,
                    "min": min_t,
                    "max": max_t,
                    "topHour": top_hour,
                    "topHourCount": top_hour_cnt,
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
    return {
        "numeric": numeric,
        "categorical": categorical,
        "datetime": dates,
        "time": times,
        "unitNote": unit_info["note"] if unit_info else None,
        "shortUnitNote": unit_info["shortNote"] if unit_info else None,
    }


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


HIST_SKEW_BIN_SHARE = 0.90


def histogram_bins(
    df: pd.DataFrame,
    col: str,
    max_bins: int = 40,
    trim_top_pct: float | None = None,
) -> dict[str, Any]:
    s = df[col].dropna().astype(float)
    if s.empty:
        raise AppError("NO_DATA", "Kolom ini tidak punya nilai pada data saat ini.")
    hidden_top = 0
    if trim_top_pct is not None and trim_top_pct > 0:
        n_total = len(s)
        k = int(math.ceil(n_total * (trim_top_pct / 100.0)))
        k = min(k, max(0, n_total - 1))
        if k > 0:
            s = s.sort_values(kind="mergesort").iloc[:-k]
            hidden_top = k
    counts, edges = np.histogram(s, bins="auto")
    if len(counts) > max_bins:
        counts, edges = np.histogram(s, bins=max_bins)
    plotted = int(len(s))
    max_bin = int(max(counts)) if len(counts) > 0 else 0
    skew_hint = (
        "Sebagian besar nilai ada di satu rentang; coba potong 1% teratas."
        if (plotted > 0 and hidden_top == 0 and (max_bin / plotted) > HIST_SKEW_BIN_SHARE)
        else None
    )
    return {
        "bins": [
            {"start": float(edges[i]), "end": float(edges[i + 1]), "count": int(counts[i])}
            for i in range(len(counts))
        ],
        "total": plotted,
        "hiddenTopCount": hidden_top,
        "skewHint": skew_hint,
    }
