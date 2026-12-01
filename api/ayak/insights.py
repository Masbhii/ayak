"""Deterministic, rule-based automatic insights (U1.4, U2.3, Update 1.1 R1-R6).

Rules & named thresholds:
- R1: Only measure candidates (analyzer.is_measure_candidate) are selected automatically.
- R2 (Opsi 2A): trend requires >=6 periods, >=60% filled periods (no zero-filling),
  baseline >= 5% of overall mean (else suppressed), |change| >= 10%;
  >1000% displayed as "lebih dari 10 kali lipat".
- R3: 100% empty columns excluded from insights; >=20% missing columns consolidated into 1 insight.
- R4: |r| >= 0.999 excluded from strong_correlation (reported in quality as derived/duplicate);
  correlation r formatted strictly with 2 decimals ("0,80").
- R5: top_category denominator is total measure across ALL rows in view with a valid measure;
  missing categories reported explicitly as "(kosong)".
- R6: Mixed currency/unit note attached to measure-aggregating insights when present.

Max 8 insights, sorted deterministically by (-strength, kind, column).
Zero causal language ("karena", "menyebabkan"). Every insight carries raw `evidence` and `explain`.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from . import analyzer
from .explain import Explain, fmt_id, fmt_pct_id
from .quality import (
    DERIVED_MIN_ABS_R,
    OUTLIER_MAX_SHARE,
    OUTLIER_MIN_COUNT,
    OUTLIER_MIN_DISTINCT,
    OUTLIER_MIN_N,
)

MAX_INSIGHTS = 8
TREND_MIN_PERIODS = 6
TREND_MIN_CHANGE_PCT = 10.0
TREND_MIN_FILLED_PERIODS_SHARE = 0.60
TREND_MIN_BASELINE_SHARE = 0.05
TREND_MAX_DISPLAY_PCT = 1000.0
TREND_MAX_MEAN_MEDIAN_RATIO = 3.0
TOP_CAT_MIN_UNIQUE = 3
TOP_CAT_TOP3_MIN_UNIQUE = 4
TOP_CAT_MAX_UNIQUE = 50
TOP_CAT_SINGLE_SHARE = 0.30
TOP_CAT_TOP3_SHARE = 0.80
DOMINANT_VALUE_SHARE = 0.90
CORR_MIN_N = 30
CORR_MIN_ABS_R = 0.70
CORR_OUTLIER_DIFF = 0.20
CORR_MAX_PAIRS = 3
MISSING_INSIGHT_SHARE = 0.20


def _primary_numeric(df: pd.DataFrame, types: dict[str, Any]) -> str | None:
    """Select the primary numeric measure candidate (never id/constant/empty per R1)."""
    roles = analyzer.column_roles(df, types)
    measure_cols = [c for c in df.columns if analyzer.is_measure_candidate(df, types, c, roles)]
    if not measure_cols:
        return None
    best = None
    best_score = -1.0
    for c in measure_cols:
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
    roles = analyzer.column_roles(df, types)
    scored: list[tuple[int, str]] = []
    for c in df.columns:
        if types.get(c) not in ("categorical", "text"):
            continue
        if roles.get(c) in ("id", "constant", "empty"):
            continue
        uniq = int(df[c].nunique(dropna=True))
        if TOP_CAT_MIN_UNIQUE <= uniq <= 30:
            scored.append((uniq, c))
    scored.sort(key=lambda x: (abs(x[0] - 8), x[1]))
    return [c for _, c in scored]


def _fmt_r(val: float) -> str:
    return f"{val:.2f}".replace(".", ",")


def insights(df: pd.DataFrame, types: dict[str, Any]) -> list[dict[str, Any]]:
    """Compute up to 8 deterministic insights with raw evidence and Explain objects."""
    n_rows = int(len(df))
    if n_rows == 0 or len(df.columns) == 0:
        return []

    roles = analyzer.column_roles(df, types)
    unit_info = analyzer.detect_unit_column(df, types)
    unit_col = str(unit_info["column"]) if unit_info else None
    short_unit_note = str(unit_info["shortNote"]) if unit_info else None
    items: list[dict[str, Any]] = []

    num_cols = [c for c in df.columns if analyzer.is_measure_candidate(df, types, c, roles)]
    num_cols_by_count = sorted(num_cols, key=lambda c: (-int(df[c].notna().sum()), c))
    cat_cols = [
        c for c in df.columns if types.get(c) in ("categorical", "text") and roles.get(c) == "dimension"
    ]
    date_cols = [
        c for c in df.columns if types.get(c) == "datetime" and int(df[c].notna().sum()) >= TREND_MIN_PERIODS
    ]

    # 1. Trend (R2 + R15: period median; suppress if sparse, tiny baseline, or outlier-driven)
    if date_cols and num_cols_by_count:
        dt_col = sorted(date_cols, key=lambda c: (-int(df[c].notna().sum()), list(df.columns).index(c)))[0]
        dt_valid = df[dt_col].dropna()
        span_days = (pd.Timestamp(dt_valid.max()) - pd.Timestamp(dt_valid.min())).days
        freq = "month" if span_days >= 180 else ("week" if span_days >= 42 else "day")
        freq_code = analyzer.FREQS[freq]
        kw: dict[str, str] = {"label": "left", "closed": "left"} if freq == "week" else {}
        freq_id = {"month": "bulan", "week": "minggu", "day": "hari"}[freq]

        for ncol in num_cols_by_count[:5]:
            sub = df[[dt_col, ncol]].dropna()
            if sub.empty:
                continue
            indexed = sub.set_index(dt_col)[ncol]
            rs_med = indexed.resample(freq_code, **kw).median()
            rs_mean = indexed.resample(freq_code, **kw).mean()
            total_periods = int(len(rs_med))
            filled_med = rs_med.dropna()
            filled_periods = int(len(filled_med))
            if total_periods < TREND_MIN_PERIODS or filled_periods < TREND_MIN_PERIODS:
                continue
            if (filled_periods / total_periods) < TREND_MIN_FILLED_PERIODS_SHARE:
                continue

            filled_mean = rs_mean.loc[filled_med.index]
            vals_med = [float(v) for v in filled_med.values]
            vals_mean = [float(v) for v in filled_mean.values]
            labels = [t.date().isoformat() for t in filled_med.index]
            k = max(1, len(vals_med) // 3)

            first_med = float(np.median(vals_med[:k]))
            last_med = float(np.median(vals_med[-k:]))
            overall_med = float(np.median(np.abs(vals_med)))
            if overall_med == 0 or abs(first_med) < (overall_med * TREND_MIN_BASELINE_SHARE):
                continue

            change_med = ((last_med - first_med) / abs(first_med)) * 100.0
            if abs(change_med) < TREND_MIN_CHANGE_PCT:
                continue

            first_mean = float(np.mean(vals_mean[:k]))
            last_mean = float(np.mean(vals_mean[-k:]))
            change_mean = ((last_mean - first_mean) / abs(first_mean)) * 100.0 if abs(first_mean) > 0 else 0.0
            # R15 (D32): suppress when mean & median disagree in direction or magnitude (>3x)
            if abs(change_mean) >= TREND_MIN_CHANGE_PCT:
                if (change_med * change_mean) < 0:
                    continue
                hi_chg = max(abs(change_med), abs(change_mean))
                lo_chg = max(1.0, min(abs(change_med), abs(change_mean)))
                if (hi_chg / lo_chg) > TREND_MAX_MEAN_MEDIAN_RATIO:
                    continue

            direction = "naik" if change_med > 0 else "turun"
            strength = min(1.0, abs(change_med) / 50.0)
            used = int(len(sub))
            change_text = (
                "lebih dari 10 kali lipat"
                if abs(change_med) > TREND_MAX_DISPLAY_PCT
                else fmt_pct_id(abs(change_med))
            )
            sparse_note = (
                f" (berdasarkan {fmt_id(used)} dari {fmt_id(n_rows)} baris terisi)"
                if (used / n_rows) < 0.5
                else ""
            )
            detail = (
                f"Median {ncol} per {freq_id} {direction} {change_text} "
                f"pada {k} {freq_id} terakhir dibanding {k} {freq_id} pertama "
                f"({labels[0]} hingga {labels[-1]}){sparse_note}."
            )
            if short_unit_note:
                detail = f"{detail} {short_unit_note}"

            exp = (
                Explain()
                .uses([dt_col, ncol])
                .step(
                    f"Agregasi median per {freq_id}",
                    f"Hitung median '{ncol}' per {freq_id} pada {fmt_id(used)} baris "
                    f"({fmt_id(filled_periods)} dari {fmt_id(total_periods)} periode terisi; "
                    "periode tanpa data tidak diisi nol).",
                )
                .step(
                    "Bandingkan sepertiga awal dan akhir (median)",
                    f"Median {k} {freq_id} terisi pertama ({fmt_id(first_med)}) vs "
                    f"{k} {freq_id} terisi terakhir ({fmt_id(last_med)}): {direction} {change_text} "
                    f"(pembanding rata-rata: {fmt_id(first_mean)} → {fmt_id(last_mean)}).",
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
                    "detail": detail,
                    "unitNote": short_unit_note,
                    "evidence": {
                        "freq": freq,
                        "stat": "median",
                        "totalPeriods": total_periods,
                        "filledPeriods": filled_periods,
                        "windowSize": k,
                        "firstMedian": round(first_med, 4),
                        "lastMedian": round(last_med, 4),
                        "firstAvg": round(first_mean, 4),
                        "lastAvg": round(last_mean, 4),
                        "changePct": round(change_med, 2),
                        "meanChangePct": round(change_mean, 2),
                    },
                    "chartRequest": {
                        "type": "line",
                        "x": dt_col,
                        "y": ncol,
                        "agg": "median",
                        "freq": freq,
                    },
                    "explain": exp.to_dict(),
                }
            )

    # 2. Top category (R5 + R14: skip unit column & <=2 categories; top-3 clause only if >=4)
    if cat_cols and num_cols_by_count:
        primary_num = num_cols_by_count[0]
        for ccol in cat_cols:
            if unit_col and ccol == unit_col:
                continue
            uniq = int(df[ccol].nunique(dropna=True))
            if not (TOP_CAT_MIN_UNIQUE <= uniq <= TOP_CAT_MAX_UNIQUE):
                continue
            sub = df[[ccol, primary_num]].dropna(subset=[primary_num])
            if sub.empty:
                continue
            total = float(sub[primary_num].sum())
            if total <= 0:
                continue
            labeled = sub[ccol].astype("string").fillna("(kosong)")
            grouped = sub.groupby(labeled, dropna=False)[primary_num].sum().sort_values(ascending=False)
            if (grouped < 0).any():
                continue

            non_empty_grouped = grouped.drop(labels=["(kosong)"], errors="ignore")
            if non_empty_grouped.empty:
                continue
            top1_label = str(non_empty_grouped.index[0])
            top1_val = float(non_empty_grouped.iloc[0])
            top1_share = top1_val / total
            top3_share = float(non_empty_grouped.iloc[:3].sum()) / total

            empty_cat_rows = int(sub[ccol].isna().sum())
            empty_cat_val = float(grouped.get("(kosong)", 0.0))
            empty_cat_share = empty_cat_val / total
            empty_row_share = empty_cat_rows / len(sub)

            if top1_share < TOP_CAT_SINGLE_SHARE and top3_share < TOP_CAT_TOP3_SHARE:
                continue

            used = int(len(sub))
            top3_clause = (
                f" (tiga teratas mencapai {fmt_pct_id(top3_share * 100)})"
                if uniq >= TOP_CAT_TOP3_MIN_UNIQUE
                else ""
            )
            empty_clause = (
                f" Sebanyak {fmt_pct_id(empty_row_share * 100)} baris ({fmt_id(empty_cat_rows)} baris) "
                f"tidak punya nilai {ccol} ({fmt_pct_id(empty_cat_share * 100)} dari total)."
                if empty_cat_rows > 0
                else ""
            )
            detail = (
                f"Kategori '{top1_label}' menyumbang {fmt_pct_id(top1_share * 100)} "
                f"dari total {primary_num}{top3_clause}.{empty_clause}"
            )
            if short_unit_note:
                detail = f"{detail} {short_unit_note}"

            exp = (
                Explain()
                .uses([ccol, primary_num])
                .step(
                    "Kelompokkan seluruh baris terisi ukuran",
                    f"Menggunakan {fmt_id(used)} baris yang punya nilai '{primary_num}' "
                    f"(total {fmt_id(total)}), termasuk {fmt_id(empty_cat_rows)} baris "
                    f"dengan '{ccol}' kosong.",
                )
                .step(
                    "Hitung pangsa terhadap seluruh baris",
                    f"'{top1_label}' = {fmt_id(top1_val)} "
                    f"({fmt_id(top1_share * 100, 3)}% dari {fmt_id(total)}); "
                    f"kelompok '(kosong)' = {fmt_id(empty_cat_val)} ({fmt_id(empty_cat_share * 100, 3)}%).",
                )
                .rows(used)
                .exclude(f"nilai {primary_num} kosong", n_rows - used)
            )
            items.append(
                {
                    "id": f"top-category-{ccol}-{primary_num}",
                    "kind": "top_category",
                    "column": ccol,
                    "strength": round(top1_share, 4),
                    "title": f"Konsentrasi nilai pada {ccol}",
                    "detail": detail,
                    "unitNote": short_unit_note,
                    "evidence": {
                        "topCategory": top1_label,
                        "topValue": round(top1_val, 4),
                        "total": round(total, 4),
                        "topShare": round(top1_share, 4),
                        "top3Share": round(top3_share, 4),
                        "emptyCategoryRows": empty_cat_rows,
                        "emptyCategoryShare": round(empty_cat_share, 4),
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

    # 4. Outliers (R11: 1.5*IQR only when >=20 distinct values AND outliers <=5% of non-null)
    for ncol in num_cols_by_count:
        s = df[ncol].dropna()
        n_valid = int(len(s))
        if n_valid < OUTLIER_MIN_N or int(s.nunique()) < OUTLIER_MIN_DISTINCT:
            continue
        q1 = float(s.quantile(0.25))
        q3 = float(s.quantile(0.75))
        iqr = q3 - q1
        if iqr <= 0:
            continue
        lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
        out_cnt = int(((s < lo) | (s > hi)).sum())
        share = out_cnt / n_valid
        if out_cnt >= OUTLIER_MIN_COUNT and share <= OUTLIER_MAX_SHARE:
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

    # 5. Strong correlation (R4: exclude |r| >= 0.999; R13: compare Pearson vs Spearman)
    if len(num_cols) >= 2:
        corr_matrix = df[num_cols].corr(numeric_only=True)
        corr_candidates: list[tuple[float, str, str, float, float, int]] = []
        for i, c1 in enumerate(num_cols):
            for c2 in num_cols[i + 1 :]:
                raw_r = corr_matrix.loc[c1, c2]
                if pd.isna(raw_r):
                    continue
                abs_r = abs(float(raw_r))
                if abs_r < CORR_MIN_ABS_R or abs_r >= DERIVED_MIN_ABS_R:
                    continue
                pair = df[[c1, c2]].dropna()
                n_pair = int(len(pair))
                if n_pair < CORR_MIN_N:
                    continue
                raw_rho = pair[c1].rank().corr(pair[c2].rank())
                rho_val = float(raw_rho) if not pd.isna(raw_rho) else float(raw_r)
                corr_candidates.append((abs_r, c1, c2, float(raw_r), rho_val, n_pair))

        corr_candidates.sort(key=lambda x: (-x[0], x[1], x[2]))
        for abs_r, c1, c2, r_val, rho_val, n_pair in corr_candidates[:CORR_MAX_PAIRS]:
            sign = "searah (positif)" if r_val > 0 else "berlawanan (negatif)"
            r_str = _fmt_r(r_val)
            rho_str = _fmt_r(rho_val)
            outlier_pulled = abs(r_val - rho_val) >= CORR_OUTLIER_DIFF
            if outlier_pulled:
                detail_corr = (
                    f"Kolom '{c1}' dan '{c2}' bergerak {sign} (Pearson r = {r_str}, "
                    f"Spearman ρ = {rho_str}, n = {fmt_id(n_pair)}; dipengaruhi nilai ekstrem). "
                    "Catatan: korelasi bukan sebab-akibat."
                )
            else:
                detail_corr = (
                    f"Kolom '{c1}' dan '{c2}' bergerak {sign} (Pearson r = {r_str}, "
                    f"n = {fmt_id(n_pair)}). Catatan: korelasi bukan sebab-akibat."
                )
            exp = (
                Explain()
                .uses([c1, c2])
                .step(
                    "Hitung korelasi Pearson dan Spearman",
                    f"Dari {fmt_id(n_pair)} baris berpasangan terisi antara '{c1}' dan '{c2}', "
                    f"diperoleh Pearson r = {r_str} dan Spearman ρ = {rho_str}"
                    + (" (selisih ≥ 0,20, dipengaruhi nilai ekstrem)." if outlier_pulled else "."),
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
                    "detail": detail_corr,
                    "evidence": {
                        "columnA": c1,
                        "columnB": c2,
                        "r": round(r_val, 4),
                        "rSpearman": round(rho_val, 4),
                        "outlierInfluenced": outlier_pulled,
                        "n": n_pair,
                    },
                    "chartRequest": {"type": "histogram", "x": c1},
                    "explain": exp.to_dict(),
                }
            )

    # 6. Consolidated missing summary (R3: exclude 100% empty columns; at most 1 concise insight)
    partial_missing: list[tuple[str, int, float]] = []
    for col in df.columns:
        if roles.get(col) == "empty":
            continue
        miss = int(df[col].isna().sum())
        share = miss / n_rows
        if MISSING_INSIGHT_SHARE <= share < 1.0:
            partial_missing.append((col, miss, share))

    if partial_missing:
        partial_missing.sort(key=lambda x: (-x[2], x[0]))
        cols_list = [c for c, _, _ in partial_missing]
        top_col, top_miss, top_share = partial_missing[0]
        names_preview = ", ".join(cols_list[:4])
        more = f" (+{len(cols_list) - 4} lainnya)" if len(cols_list) > 4 else ""
        exp = (
            Explain()
            .uses(cols_list)
            .step(
                "Ringkas kolom bernilai kosong tinggi",
                f"Ditemukan {fmt_id(len(cols_list))} kolom dengan ≥ 20% nilai kosong "
                f"(tertinggi: '{top_col}' {fmt_id(top_share * 100)}%).",
            )
            .rows(n_rows)
        )
        items.append(
            {
                "id": "missing-summary",
                "kind": "missing",
                "column": top_col,
                "strength": round(top_share, 4),
                "title": f"{fmt_id(len(cols_list))} kolom punya banyak nilai kosong",
                "detail": (
                    f"Kolom dengan ≥ 20% nilai kosong: {names_preview}{more} "
                    f"(tertinggi '{top_col}' {fmt_id(top_share * 100)}%). "
                    "Tinjau opsi perbaikan di panel Bersihkan."
                ),
                "evidence": {
                    "columns": cols_list,
                    "topColumn": top_col,
                    "topMissing": top_miss,
                    "topShare": round(top_share, 4),
                },
                "chartRequest": None,
                "explain": exp.to_dict(),
            }
        )

    items.sort(key=lambda x: (-float(x["strength"]), str(x["kind"]), str(x["column"] or "")))
    return items[:MAX_INSIGHTS]


generate_insights = insights
