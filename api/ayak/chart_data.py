"""Validates a chart request against column types, applies filters, returns a plain ChartSpec.
The frontend turns the spec into a Plotly figure (theme tokens live there)."""

from __future__ import annotations

from typing import Any

import pandas as pd

from . import analyzer
from .errors import AppError
from .explain import Explain, fmt_id

NEED: dict[str, tuple[str, str | None]] = {
    "histogram": ("numeric", None),
    "bar": ("categorical", "numeric"),
    "line": ("datetime", "numeric"),
}

_AGG_VERB = {
    "sum": "jumlahkan",
    "mean": "rata-ratakan",
    "median": "ambil median",
    "count": "hitung banyak baris",
}

_FREQ_LABEL = {
    "day": "harian",
    "week": "mingguan (awal minggu Senin)",
    "month": "bulanan (awal bulan)",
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


def _describe_filters(filters: dict[str, Any] | None) -> list[str]:
    f = filters or {}
    descs: list[str] = []
    for c, vals in (f.get("categorical") or {}).items():
        if vals:
            descs.append(f"{c} = {', '.join(map(str, vals))}")
    for c, vals in (f.get("categoricalExclude") or {}).items():
        if vals:
            descs.append(f"{c} ≠ {', '.join(map(str, vals))}")
    for c, r in (f.get("date") or {}).items():
        s, e = r.get("start"), r.get("end")
        if s and e:
            descs.append(f"{c} {s} s.d. {e}")
        elif s:
            descs.append(f"{c} ≥ {s}")
        elif e:
            descs.append(f"{c} ≤ {e}")
    for c, r in (f.get("numeric") or {}).items():
        lo, hi = r.get("min"), r.get("max")
        if lo is not None and hi is not None:
            descs.append(f"{c} {fmt_id(lo)}–{fmt_id(hi)}")
        elif lo is not None:
            descs.append(f"{c} ≥ {fmt_id(lo)}")
        elif hi is not None:
            descs.append(f"{c} ≤ {fmt_id(hi)}")
    return descs


def build_chart(df: pd.DataFrame, types: dict[str, Any], req: dict[str, Any]) -> dict[str, Any]:
    kind = req.get("type")
    if kind not in NEED:
        raise AppError("INVALID_REQUEST", "Jenis grafik harus histogram, bar, atau line.")
    total_view_rows = int(len(df))
    filters = req.get("filters")
    filtered = apply_filters(df, filters, types)
    if filtered.empty:
        raise AppError("NO_DATA", "Filter ini menghasilkan 0 baris. Longgarkan filter.")
    n_after_filter = int(len(filtered))
    filtered_out = total_view_rows - n_after_filter
    filter_descs = _describe_filters(filters)

    agg = req.get("agg", "sum")
    x_want, y_want = NEED[kind]
    x = _col(filtered, types, req.get("x"), x_want, "X")
    base: dict[str, Any] = {"type": kind, "x": x, "rowsUsed": n_after_filter}

    exp = Explain()
    for desc in filter_descs:
        exp.filter(desc)
    if filtered_out > 0:
        exp.exclude("dikecualikan oleh filter", filtered_out)

    if kind == "histogram":
        miss_x = int(filtered[x].isna().sum())
        trim_top_pct = req.get("trimTopPct")
        if trim_top_pct is None:
            trim_top_pct = req.get("trim_top_pct")
        log_scale = bool(req.get("logScale") or req.get("log_scale") or False)
        hist = analyzer.histogram_bins(filtered, x, trim_top_pct=trim_top_pct)
        hidden_top = int(hist.get("hiddenTopCount", 0))
        used = int(hist["total"])
        lo = hist["bins"][0]["start"]
        hi = hist["bins"][-1]["end"]
        exp.uses([x]).exclude(f"nilai {x} kosong", miss_x)
        if hidden_top > 0 and trim_top_pct:
            exp.exclude(f"potong {fmt_id(float(trim_top_pct))}% teratas (tampilan)", hidden_top)
        exp.rows(used)
        if filter_descs:
            exp.step(
                "Terapkan filter",
                f"Menyaring dari {fmt_id(total_view_rows)} menjadi {fmt_id(n_after_filter)} baris.",
            )
        if hidden_top > 0 and trim_top_pct:
            exp.step(
                "Potong nilai tertinggi untuk tampilan",
                f"Menyembunyikan {fmt_id(hidden_top)} nilai tertinggi ({fmt_id(float(trim_top_pct))}% "
                "teratas) tanpa mengubah data asli.",
            )
        exp.step(
            "Bagi rentang menjadi bin",
            f"Membagi {fmt_id(used)} nilai '{x}' (rentang {fmt_id(lo)}–{fmt_id(hi)}) "
            f"menjadi {fmt_id(len(hist['bins']))} bin (aturan otomatis, maks. 40 bin).",
        )
        return {**base, **hist, "logScale": log_scale, "explain": exp.to_dict()}

    y = None if agg == "count" else _col(filtered, types, req.get("y"), y_want or "numeric", "Y")
    miss_x = int(filtered[x].isna().sum())
    x_valid = filtered[filtered[x].notna()]
    miss_y = 0 if (agg == "count" or y is None) else int(x_valid[y].isna().sum())
    used = n_after_filter - miss_x - miss_y
    verb = _AGG_VERB.get(agg, agg)
    cols_used = [x] if y is None else [x, y]
    exp.uses(cols_used).exclude(f"nilai {x} kosong", miss_x)
    if y is not None and miss_y > 0:
        exp.exclude(f"nilai {y} kosong", miss_y)
    exp.rows(used)
    if filter_descs:
        exp.step(
            "Terapkan filter",
            f"Menyaring dari {fmt_id(total_view_rows)} menjadi {fmt_id(n_after_filter)} baris.",
        )

    if kind == "bar":
        top_n = int(req.get("topN", 15))
        bar = analyzer.aggregate_by_category(filtered, x, y, agg, top_n)
        metric_text = f"{verb} '{y}'" if y else verb
        exp.step(
            "Kelompokkan per kategori",
            f"Kelompokkan {fmt_id(used)} baris menurut '{x}' lalu {metric_text}.",
        )
        if bar["hiddenCategories"] > 0:
            exp.step(
                "Batasi kategori teratas",
                f"Tampilkan {fmt_id(top_n)} teratas (seri diurutkan alfabet); "
                f"{fmt_id(bar['hiddenCategories'])} kategori lain disembunyikan tanpa digabung.",
            )
        else:
            exp.step(
                "Urutkan kategori",
                f"Menampilkan seluruh {fmt_id(len(bar['labels']))} kategori terurut dari terbesar.",
            )
        return {
            **base,
            "y": y,
            "agg": agg,
            **bar,
            "explain": exp.to_dict(),
        }

    freq = req.get("freq", "month")
    line = analyzer.aggregate_by_time(filtered, x, y, agg, freq)
    freq_label = _FREQ_LABEL.get(freq, freq)
    metric_text = f"{verb} '{y}'" if y else verb
    exp.step(
        f"Agregasi waktu ({freq_label})",
        f"Kelompokkan {fmt_id(used)} baris menurut '{x}' secara {freq_label} lalu {metric_text}.",
    )
    return {
        **base,
        "y": y,
        "agg": agg,
        "freq": freq,
        **line,
        "explain": exp.to_dict(),
    }
