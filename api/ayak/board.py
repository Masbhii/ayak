"""Heuristic multi-block Auto-Board builder (Polymer-inspired).

Derives KPIs and up to 4 charts automatically from column types; never hard-codes names.
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from . import analyzer, chart_data
from .errors import AppError
from .insights import _categorical_candidates, _primary_numeric


def build_auto_board(
    df: pd.DataFrame,
    types: dict[str, Any],
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    filtered = chart_data.apply_filters(df, filters, types)
    if filtered.empty:
        raise AppError("NO_DATA", "Filter ini menghasilkan 0 baris. Longgarkan filter.")

    primary_num = _primary_numeric(filtered, types)
    cat_cols = _categorical_candidates(filtered, types)
    date_cols = [c for c in filtered.columns if types.get(c) == "datetime" and filtered[c].notna().sum() >= 2]
    unit_info = analyzer.detect_unit_column(filtered, types)

    kpis: list[dict[str, Any]] = [
        {"id": "rows", "label": "Baris aktif", "value": int(len(filtered)), "format": "int"},
    ]
    if primary_num:
        s = filtered[primary_num].dropna()
        if not s.empty:
            kpis.extend(
                [
                    {
                        "id": f"sum-{primary_num}",
                        "label": f"Total {primary_num}",
                        "value": round(float(s.sum()), 2),
                        "format": "number",
                    },
                    {
                        "id": f"mean-{primary_num}",
                        "label": f"Rata-rata {primary_num}",
                        "value": round(float(s.mean()), 2),
                        "format": "number",
                    },
                    {
                        "id": f"median-{primary_num}",
                        "label": f"Median {primary_num}",
                        "value": round(float(s.median()), 2),
                        "format": "number",
                    },
                ]
            )
    elif cat_cols:
        top_cat = cat_cols[0]
        kpis.append(
            {
                "id": f"uniq-{top_cat}",
                "label": f"Kategori unik ({top_cat})",
                "value": int(filtered[top_cat].nunique(dropna=True)),
                "format": "int",
            }
        )

    candidates: list[tuple[str, str, dict[str, Any]]] = []
    if cat_cols and primary_num:
        candidates.append(
            (
                f"bar-{cat_cols[0]}-{primary_num}",
                f"Total {primary_num} per {cat_cols[0]}",
                {
                    "type": "bar",
                    "x": cat_cols[0],
                    "y": primary_num,
                    "agg": "sum",
                    "topN": 10,
                },
            )
        )
    if date_cols and primary_num:
        candidates.append(
            (
                f"line-{date_cols[0]}-{primary_num}",
                f"Tren {primary_num} per bulan",
                {
                    "type": "line",
                    "x": date_cols[0],
                    "y": primary_num,
                    "agg": "sum",
                    "freq": "month",
                },
            )
        )
    if primary_num:
        candidates.append(
            (
                f"hist-{primary_num}",
                f"Distribusi {primary_num}",
                {"type": "histogram", "x": primary_num},
            )
        )
    if len(cat_cols) >= 2 and primary_num:
        candidates.append(
            (
                f"bar-{cat_cols[1]}-{primary_num}",
                f"Total {primary_num} per {cat_cols[1]}",
                {
                    "type": "bar",
                    "x": cat_cols[1],
                    "y": primary_num,
                    "agg": "sum",
                    "topN": 10,
                },
            )
        )
    elif cat_cols and not primary_num:
        candidates.append(
            (
                f"bar-{cat_cols[0]}-count",
                f"Frekuensi {cat_cols[0]}",
                {"type": "bar", "x": cat_cols[0], "agg": "count", "topN": 10},
            )
        )

    blocks: list[dict[str, Any]] = []
    for block_id, title, req in candidates[:4]:
        req_with_filters = {**req, "filters": filters} if filters else req
        try:
            spec = chart_data.build_chart(filtered, types, req)
            blocks.append(
                {
                    "id": block_id,
                    "title": title,
                    "request": req_with_filters,
                    "spec": spec,
                }
            )
        except AppError:
            continue

    return {
        "rowsUsed": int(len(filtered)),
        "kpis": kpis,
        "blocks": blocks,
        "unitNote": unit_info["note"] if unit_info else None,
    }
