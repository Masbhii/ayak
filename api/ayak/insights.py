"""Deterministic, rule-based automatic insights (U1.4 & U2.3).

Rules & named thresholds:
- trend: main datetime col x up to 5 numeric cols (excluding id_like/constant);
  auto period (month if >=6m, week if >=6w, else day), >=6 periods, |change| >= 10%.
- top_category: categorical (2-50 unique) x numeric sum > 0: top >= 30% or top-3 >= 80%.
- dominant_value: categorical where one value >= 90% of non-null rows.
- outliers: 1.5*IQR, n >= 20, >= 3 rows (never claims "salah").
- strong_correlation: numeric pairs, n >= 30, |r| >= 0.7, max 3 pairs,
  excludes identical columns (|r| >= 0.999999 -> flagged as duplicate column, not correlation),
  always includes "korelasi bukan sebab-akibat".
- missing: column with >= 20% missing.

Max 8 insights, sorted deterministically by (-strength, kind, column).
Zero causal language ("karena", "menyebabkan"). Every insight carries raw `evidence` and `explain`.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from . import analyzer
from .explain import Explain, fmt_id
from .quality import OUTLIER_MIN_COUNT, OUTLIER_MIN_N, _is_id_like

MAX_INSIGHTS = 8
TREND_MIN_PERIODS = 6
TREND_MIN_CHANGE_PCT = 10.0
TOP_CAT_MIN_UNIQUE = 2
TOP_CAT_MAX_UNIQUE = 50
TOP_CAT_SINGLE_SHARE = 0.30
TOP_CAT_TOP3_SHARE = 0.80
DOMINANT_VALUE_SHARE = 0.90
CORR_MIN_N = 30
CORR_MIN_ABS_R = 0.70
CORR_MAX_PAIRS = 3
MISSING_INSIGHT_SHARE = 0.20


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
        if TOP_CAT_MIN_UNIQUE <= uniq <= 30:
            scored.append((uniq, c))
    scored.sort(key=lambda x: (abs(x[0] - 8), x[1]))
    return [c for _, c in scored]


def _excluded_cols(df: pd.DataFrame, types: dict[str, Any]) -> set[str]:
    excluded: set[str] = set()
    non_empty = df[~df.isna().all(axis=1)].drop_duplicates()
    for c in df.columns:
        s = df[c].dropna()
        if len(s) == 0 or int(s.nunique()) <= 1:
            excluded.add(c)
            continue
        if _is_id_like(non_empty[c], str(types.get(c, "categorical"))):
            excluded.add(c)
    return excluded


def insights(df: pd.DataFrame, types: dict[str, Any]) -> list[dict[str, Any]]:
    """Compute up to 8 deterministic insights with raw evidence and Explain objects."""
    n_rows = int(len(df))
    if n_rows == 0 or len(df.columns) == 0:
        return []

    skip_cols = _excluded_cols(df, types)
    items: list[dict[str, Any]] = []

    num_cols = [
        c for c in df.columns if types.get(c) == "numeric" and c not in skip_cols and df[c].notna().sum() > 0
    ]
    num_cols_by_count = sorted(num_cols, key=lambda c: (-int(df[c].notna().sum()), c))
    cat_cols = [c for c in df.columns if types.get(c) in ("categorical", "text") and c not in skip_cols]
    date_cols = [
        c for c in df.columns if types.get(c) == "datetime" and int(df[c].notna().sum()) >= TREND_MIN_PERIODS
    ]

    # 1. Trend: primary datetime col x up to 5 numeric cols with most non-nulls
    if date_cols and num_cols_by_count:
        dt_col = sorted(date_cols, key=lambda c: (-int(df[c].notna().sum()), list(df.columns).index(c)))[0]
        dt_valid = df[dt_col].dropna()
        span_days = (pd.Timestamp(dt_valid.max()) - pd.Timestamp(dt_valid.min())).days
        freq = "month" if span_days >= 180 else ("week" if span_days >= 42 else "day")

        for ncol in num_cols_by_count[:5]:
            sub = df[[dt_col, ncol]].dropna()
            if sub.empty:
                continue
            try:
                agg_res = analyzer.aggregate_by_time(sub, dt_col, ncol, "sum", freq)
            except Exception:
                continue
            vals = [float(v) for v in agg_res["values"]]
            labels = agg_res["labels"]
            if len(vals) < TREND_MIN_PERIODS:
                continue
            k = max(1, len(vals) // 3)
            first_avg = float(np.mean(vals[:k]))
            last_avg = float(np.mean(vals[-k:]))
            if first_avg == 0:
                continue
            change_pct = ((last_avg - first_avg) / abs(first_avg)) * 100.0
            if abs(change_pct) < TREND_MIN_CHANGE_PCT:
                continue
            direction = "naik" if change_pct > 0 else "turun"
            strength = min(1.0, abs(change_pct) / 50.0)
            freq_id = {"month": "bulan", "week": "minggu", "day": "hari"}[freq]
            used = int(len(sub))
            exp = (
                Explain()
                .uses([dt_col, ncol])
                .step(
                    f"Agregasi per {freq_id}",
                    f"Jumlahkan '{ncol}' per {freq_id} pada {fmt_id(used)} baris "
                    f"({fmt_id(len(vals))} periode).",
                )
                .step(
                    "Bandingkan sepertiga awal dan akhir",
                    f"Rata-rata {k} {freq_id} pertama ({fmt_id(first_avg)}) vs {k} {freq_id} terakhir "
                    f"({fmt_id(last_avg)}): {direction} {fmt_id(abs(change_pct))}%.",
                )
                .rows(used)
                .exclude(f"nilai {dt_col} atau {ncol} kosong", n_rows - used)
            )
            items.append(
                {
                    "id": f"trend-{dt_col}-{ncol}",
                    "kind": "trend",
                    "column": ncol,
                    "strength": round(strength, 4),
                    "title": f"Tren {direction} pada {ncol}",
                    "detail": (
                        f"Rata-rata {ncol} per {freq_id} {direction} {fmt_id(abs(change_pct))}% "
                        f"pada {k} {freq_id} terakhir dibanding {k} {freq_id} pertama "
                        f"({labels[0]} hingga {labels[-1]})."
                    ),
                    "evidence": {
                        "freq": freq,
                        "periods": len(vals),
                        "windowSize": k,
                        "firstAvg": round(first_avg, 4),
                        "lastAvg": round(last_avg, 4),
                        "changePct": round(change_pct, 2),
                    },
                    "chartRequest": {"type": "line", "x": dt_col, "y": ncol, "agg": "sum", "freq": freq},
                    "explain": exp.to_dict(),
                }
            )

    # 2. Top category: categorical (2-50 unique) x primary numeric sum > 0
    if cat_cols and num_cols_by_count:
        primary_num = num_cols_by_count[0]
        for ccol in cat_cols:
            uniq = int(df[ccol].nunique(dropna=True))
            if not (TOP_CAT_MIN_UNIQUE <= uniq <= TOP_CAT_MAX_UNIQUE):
                continue
            sub = df[[ccol, primary_num]].dropna()
            if sub.empty:
                continue
            grouped = sub.groupby(ccol, dropna=True)[primary_num].sum().sort_values(ascending=False)
            total = float(grouped.sum())
            if total <= 0 or (grouped < 0).any():
                continue
            top1_label = str(grouped.index[0])
            top1_val = float(grouped.iloc[0])
            top1_share = top1_val / total
            top3_share = float(grouped.iloc[:3].sum()) / total
            if top1_share < TOP_CAT_SINGLE_SHARE and top3_share < TOP_CAT_TOP3_SHARE:
                continue
            used = int(len(sub))
            exp = (
                Explain()
                .uses([ccol, primary_num])
                .step(
                    "Kelompokkan dan jumlahkan",
                    f"Kelompokkan {fmt_id(used)} baris menurut '{ccol}' dan jumlahkan '{primary_num}' "
                    f"(total {fmt_id(total)}).",
                )
                .step(
                    "Hitung pangsa kategori teratas",
                    f"'{top1_label}' menyumbang {fmt_id(top1_share * 100)}%; "
                    f"tiga teratas menyumbang {fmt_id(top3_share * 100)}%.",
                )
                .rows(used)
                .exclude(f"nilai {ccol} atau {primary_num} kosong", n_rows - used)
            )
            items.append(
                {
                    "id": f"top-category-{ccol}-{primary_num}",
                    "kind": "top_category",
                    "column": ccol,
                    "strength": round(top1_share, 4),
                    "title": f"Konsentrasi nilai pada {ccol}",
                    "detail": (
                        f"Kategori '{top1_label}' menyumbang {fmt_id(top1_share * 100)}% "
                        f"dari total {primary_num} "
                        f"(tiga teratas mencapai {fmt_id(top3_share * 100)}%)."
                    ),
                    "evidence": {
                        "topCategory": top1_label,
                        "topValue": round(top1_val, 4),
                        "total": round(total, 4),
                        "topShare": round(top1_share, 4),
                        "top3Share": round(top3_share, 4),
                    },
                    "chartRequest": {"type": "bar", "x": ccol, "y": primary_num, "agg": "sum", "topN": 15},
                    "explain": exp.to_dict(),
                }
            )

    # 3. Dominant value: categorical where one value >= 90% of non-null rows
    for ccol in cat_cols:
        s = df[ccol].dropna()
        n_valid = int(len(s))
        if n_valid == 0:
            continue
        vc = s.value_counts()
        top_val = str(vc.index[0])
        top_cnt = int(vc.iloc[0])
        share = top_cnt / n_valid
        if share >= DOMINANT_VALUE_SHARE:
            exp = (
                Explain()
                .uses([ccol])
                .step(
                    "Hitung frekuensi kategori",
                    f"Dari {fmt_id(n_valid)} baris terisi pada '{ccol}', nilai '{top_val}' muncul "
                    f"{fmt_id(top_cnt)} kali ({fmt_id(share * 100)}%).",
                )
                .rows(n_valid)
                .exclude(f"nilai {ccol} kosong", n_rows - n_valid)
            )
            items.append(
                {
                    "id": f"dominant-value-{ccol}",
                    "kind": "dominant_value",
                    "column": ccol,
                    "strength": round(share, 4),
                    "title": f"Nilai dominan di {ccol}",
                    "detail": (
                        f"Sebanyak {fmt_id(share * 100)}% baris terisi di kolom '{ccol}' "
                        f"bernilai '{top_val}' ({fmt_id(top_cnt)} dari {fmt_id(n_valid)} baris)."
                    ),
                    "evidence": {
                        "value": top_val,
                        "count": top_cnt,
                        "total": n_valid,
                        "share": round(share, 4),
                    },
                    "chartRequest": {"type": "bar", "x": ccol, "agg": "count", "topN": 15},
                    "explain": exp.to_dict(),
                }
            )

    # 4. Outliers: 1.5*IQR, n >= 20, >= 3 rows
    for ncol in num_cols_by_count:
        s = df[ncol].dropna()
        n_valid = int(len(s))
        if n_valid < OUTLIER_MIN_N:
            continue
        q1 = float(s.quantile(0.25))
        q3 = float(s.quantile(0.75))
        iqr = q3 - q1
        if iqr <= 0:
            continue
        lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        out_cnt = int(((s < lo) | (s > hi)).sum())
        if out_cnt >= OUTLIER_MIN_COUNT:
            share = out_cnt / n_valid
            exp = (
                Explain()
                .uses([ncol])
                .step(
                    "Hitung rentang 1,5×IQR",
                    f"Q1 = {fmt_id(q1)}, Q3 = {fmt_id(q3)}, rentang wajar [{fmt_id(lo)} .. {fmt_id(hi)}].",
                )
                .step(
                    "Hitung baris di luar rentang",
                    f"Ditemukan {fmt_id(out_cnt)} nilai ekstrem dari {fmt_id(n_valid)} baris terisi.",
                )
                .rows(n_valid)
                .exclude(f"nilai {ncol} kosong", n_rows - n_valid)
            )
            items.append(
                {
                    "id": f"outliers-{ncol}",
                    "kind": "outliers",
                    "column": ncol,
                    "strength": round(min(1.0, share * 5.0), 4),
                    "title": f"Nilai ekstrem di {ncol}",
                    "detail": (
                        f"Terdapat {fmt_id(out_cnt)} baris ({fmt_id(share * 100)}%) pada '{ncol}' "
                        f"di luar rentang {fmt_id(lo)}–{fmt_id(hi)} (perlu diperiksa, belum tentu keliru)."
                    ),
                    "evidence": {
                        "count": out_cnt,
                        "share": round(share, 4),
                        "low": round(lo, 4),
                        "high": round(hi, 4),
                    },
                    "chartRequest": {"type": "histogram", "x": ncol},
                    "explain": exp.to_dict(),
                }
            )

    # 5. Strong correlation: numeric pairs, n >= 30, |r| >= 0.7, max 3 pairs
    if len(num_cols) >= 2:
        corr_candidates: list[tuple[float, str, str, float, int, bool]] = []
        for i, c1 in enumerate(num_cols):
            for c2 in num_cols[i + 1 :]:
                pair = df[[c1, c2]].dropna()
                n_pair = int(len(pair))
                if n_pair < CORR_MIN_N:
                    continue
                if pair[c1].nunique() <= 1 or pair[c2].nunique() <= 1:
                    continue
                r_val = float(pair[c1].corr(pair[c2]))
                if np.isnan(r_val) or abs(r_val) < CORR_MIN_ABS_R:
                    continue
                identical = bool((pair[c1].to_numpy() == pair[c2].to_numpy()).all())
                corr_candidates.append((abs(r_val), c1, c2, r_val, n_pair, identical))

        corr_candidates.sort(key=lambda x: (-x[0], x[1], x[2]))
        added_corr = 0
        for abs_r, c1, c2, r_val, n_pair, identical in corr_candidates:
            if identical:
                exp = (
                    Explain()
                    .uses([c1, c2])
                    .step(
                        "Bandingkan nilai pasangan kolom",
                        f"Pada {fmt_id(n_pair)} baris terisi, '{c1}' dan '{c2}' identik (r = 1,00).",
                    )
                    .rows(n_pair)
                    .exclude(f"nilai {c1} atau {c2} kosong", n_rows - n_pair)
                )
                items.append(
                    {
                        "id": f"duplicate-col-{c1}-{c2}",
                        "kind": "duplicate_column",
                        "column": c1,
                        "strength": 0.95,
                        "title": f"Kolom duplikat: {c1} dan {c2}",
                        "detail": (
                            f"Kolom '{c1}' dan '{c2}' berisi nilai identik pada seluruh "
                            f"{fmt_id(n_pair)} baris terisi."
                        ),
                        "evidence": {"columnA": c1, "columnB": c2, "r": 1.0, "n": n_pair},
                        "chartRequest": None,
                        "explain": exp.to_dict(),
                    }
                )
                continue
            if added_corr >= CORR_MAX_PAIRS:
                continue
            added_corr += 1
            sign = "searah (positif)" if r_val > 0 else "berlawanan (negatif)"
            exp = (
                Explain()
                .uses([c1, c2])
                .step(
                    "Hitung korelasi Pearson",
                    f"Dari {fmt_id(n_pair)} baris berpasangan terisi antara '{c1}' dan '{c2}', "
                    f"diperoleh r = {fmt_id(r_val, 2)}.",
                )
                .rows(n_pair)
                .exclude(f"nilai {c1} atau {c2} kosong", n_rows - n_pair)
            )
            items.append(
                {
                    "id": f"corr-{c1}-{c2}",
                    "kind": "strong_correlation",
                    "column": c1,
                    "strength": round(abs_r, 4),
                    "title": f"Korelasi kuat: {c1} & {c2}",
                    "detail": (
                        f"Kolom '{c1}' dan '{c2}' bergerak {sign} (Pearson r = {fmt_id(r_val, 2)}, "
                        f"n = {fmt_id(n_pair)}). Catatan: korelasi bukan sebab-akibat."
                    ),
                    "evidence": {"columnA": c1, "columnB": c2, "r": round(r_val, 4), "n": n_pair},
                    "chartRequest": {"type": "histogram", "x": c1},
                    "explain": exp.to_dict(),
                }
            )

    # 6. Missing: columns with >= 20% missing
    for col in df.columns:
        miss = int(df[col].isna().sum())
        share = miss / n_rows
        if share >= MISSING_INSIGHT_SHARE:
            exp = (
                Explain()
                .uses([col])
                .step(
                    "Hitung persentase kosong",
                    f"Kolom '{col}' memiliki {fmt_id(miss)} sel kosong dari {fmt_id(n_rows)} baris "
                    f"({fmt_id(share * 100)}%).",
                )
                .rows(n_rows)
            )
            items.append(
                {
                    "id": f"missing-{col}",
                    "kind": "missing",
                    "column": col,
                    "strength": round(share, 4),
                    "title": f"Banyak nilai kosong di {col}",
                    "detail": (
                        f"Kolom '{col}' memiliki {fmt_id(share * 100)}% nilai kosong "
                        f"({fmt_id(miss)} baris). Periksa opsi perbaikan di panel Bersihkan."
                    ),
                    "evidence": {"missing": miss, "total": n_rows, "share": round(share, 4)},
                    "chartRequest": None,
                    "explain": exp.to_dict(),
                }
            )

    items.sort(key=lambda x: (-float(x["strength"]), str(x["kind"]), str(x["column"] or "")))
    return items[:MAX_INSIGHTS]


# Backwards-compatible alias for existing v2 routes until U2 updates routes
generate_insights = insights
