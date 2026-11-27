"""Deterministic, rule-based statistical insights derived from pandas.

Never hard-codes domain column names; never mutates inputs.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from . import analyzer


def _primary_numeric(df: pd.DataFrame, types: dict[str, Any]) -> str | None:
    num_cols = [c for c in df.columns if types.get(c) == "numeric"]
    if not num_cols:
        return None
    best = None
    best_score = -1.0
    for c in num_cols:
        s = df[c].dropna()
        if s.empty:
            continue
        std = float(s.std()) if len(s) > 1 else 0.0
        score = float(len(s)) * (1.0 + (0.0 if np.isnan(std) else min(std, 1e6)))
        if score > best_score:
            best_score = score
            best = c
    return best


def _categorical_candidates(df: pd.DataFrame, types: dict[str, Any]) -> list[str]:
    scored: list[tuple[int, str]] = []
    for c in df.columns:
        if types.get(c) not in ("categorical", "text"):
            continue
        uniq = int(df[c].nunique(dropna=True))
        if 2 <= uniq <= 30:
            scored.append((uniq, c))
    scored.sort(key=lambda x: (abs(x[0] - 8), x[1]))
    return [c for _, c in scored]


def generate_insights(df: pd.DataFrame, types: dict[str, Any]) -> list[dict[str, Any]]:
    """Return up to 5 factual Indonesian insights with ready-to-render ChartRequest payloads."""
    if df.empty:
        return []

    insights: list[dict[str, Any]] = []
    primary_num = _primary_numeric(df, types)
    cat_cols = _categorical_candidates(df, types)
    date_cols = [c for c in df.columns if types.get(c) == "datetime" and df[c].notna().sum() >= 2]

    # 1. Dominant category share
    if cat_cols and primary_num:
        cat = cat_cols[0]
        grouped = df.groupby(cat, dropna=True)[primary_num].sum().sort_values(ascending=False)
        total = float(grouped.sum())
        if not grouped.empty and total > 0:
            top_label = str(grouped.index[0])
            top_val = float(grouped.iloc[0])
            share = round((top_val / total) * 100.0, 1)
            insights.append(
                {
                    "id": f"dominant-{cat}-{primary_num}",
                    "kind": "dominant_category",
                    "title": f"Kategori dominan di {cat}",
                    "detail": (
                        f"'{top_label}' menyumbang {share:.1f}% dari total {primary_num} "
                        f"({len(grouped)} kategori aktif)."
                    ),
                    "chartRequest": {
                        "type": "bar",
                        "x": cat,
                        "y": primary_num,
                        "agg": "sum",
                        "topN": 10,
                    },
                }
            )

    # 2. Period-over-period trend
    if date_cols and primary_num:
        dt = date_cols[0]
        try:
            series = analyzer.aggregate_by_time(df, dt, primary_num, "sum", "month")
            labels = series["labels"]
            values = series["values"]
            freq = "month"
            if len(labels) < 2:
                series = analyzer.aggregate_by_time(df, dt, primary_num, "sum", "week")
                labels, values, freq = series["labels"], series["values"], "week"
            if len(labels) >= 2 and values[-2] not in (0, None):
                prev_v = float(values[-2])
                last_v = float(values[-1])
                pct = round(((last_v - prev_v) / abs(prev_v)) * 100.0, 1)
                direction = "naik" if pct >= 0 else "turun"
                insights.append(
                    {
                        "id": f"trend-{dt}-{primary_num}",
                        "kind": "trend",
                        "title": f"Tren periode terakhir ({primary_num})",
                        "detail": (
                            f"Pada periode {labels[-1]}, total {primary_num} {direction} "
                            f"{abs(pct):.1f}% dibanding {labels[-2]}."
                        ),
                        "chartRequest": {
                            "type": "line",
                            "x": dt,
                            "y": primary_num,
                            "agg": "sum",
                            "freq": freq,
                        },
                    }
                )
        except Exception:
            pass

    # 3. IQR outliers in primary numeric column
    if primary_num:
        s = df[primary_num].dropna()
        if len(s) >= 10:
            q1 = float(s.quantile(0.25))
            q3 = float(s.quantile(0.75))
            iqr = q3 - q1
            if iqr > 0:
                lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
                outliers = int(((s < lo) | (s > hi)).sum())
                if outliers > 0:
                    pct = round((outliers / len(s)) * 100.0, 1)
                    insights.append(
                        {
                            "id": f"outliers-{primary_num}",
                            "kind": "outliers",
                            "title": f"Nilai ekstrem di {primary_num}",
                            "detail": (
                                f"Ditemukan {outliers} nilai ({pct:.1f}%) di luar rentang IQR "
                                f"normal pada kolom {primary_num}."
                            ),
                            "chartRequest": {"type": "histogram", "x": primary_num},
                        }
                    )

    # 4. Strongest numeric correlation (when >= 2 numeric columns)
    num_cols = [c for c in df.columns if types.get(c) == "numeric"]
    if len(num_cols) >= 2:
        corr = df[num_cols].corr(numeric_only=True)
        best_pair: tuple[str, str, float] | None = None
        for i, c1 in enumerate(num_cols):
            for c2 in num_cols[i + 1 :]:
                val = corr.loc[c1, c2]
                if pd.notna(val) and abs(float(val)) >= 0.6:
                    if best_pair is None or abs(float(val)) > abs(best_pair[2]):
                        best_pair = (c1, c2, float(val))
        if best_pair:
            c1, c2, r = best_pair
            sign = "positif" if r > 0 else "negatif"
            insights.append(
                {
                    "id": f"corr-{c1}-{c2}",
                    "kind": "correlation",
                    "title": f"Korelasi {sign} ({c1} & {c2})",
                    "detail": (
                        f"Kolom {c1} dan {c2} memiliki korelasi Pearson r = {r:.2f} "
                        f"(hubungan {sign} yang kuat)."
                    ),
                    "chartRequest": {"type": "histogram", "x": c1},
                }
            )

    # 5. Missing-value hotspot (> 5%)
    n_rows = len(df)
    if n_rows > 0:
        worst_col = None
        worst_pct = 5.0
        for c in df.columns:
            miss_pct = (int(df[c].isna().sum()) / n_rows) * 100.0
            if miss_pct > worst_pct:
                worst_pct = miss_pct
                worst_col = c
        if worst_col:
            insights.append(
                {
                    "id": f"missing-{worst_col}",
                    "kind": "missing_hotspot",
                    "title": f"Nilai kosong terbanyak di {worst_col}",
                    "detail": (
                        f"Kolom {worst_col} memiliki {worst_pct:.1f}% sel kosong. "
                        "Pertimbangkan opsi pembersihan sebelum menyimpulkan tren."
                    ),
                    "chartRequest": None,
                }
            )

    return insights[:5]
