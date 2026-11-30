"""Update 1.2 regression & boundary tests (R9–R13).

Verifies ragged footer handling (R9), mixed number formats (R10), discrete/share-capped
outliers (R11), accurate case_variants/id_like/empty_columns units & counts (R12),
and histogram trimming/log scale + Pearson-vs-Spearman correlation notes (R13).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ayak.analyzer import histogram_bins
from ayak.chart_data import build_chart
from ayak.errors import AppError
from ayak.insights import insights
from ayak.loader import load_csv
from ayak.pipeline import apply_step
from ayak.quality import quality_report

FIXTURES = Path(__file__).parent / "fixtures"


def test_r9_ragged_and_padded_footers_and_true_file_line_numbers() -> None:
    padded_bytes = (FIXTURES / "transaksi.csv").read_bytes()
    truth = json.loads((FIXTURES / "transaksi.truth.json").read_text(encoding="utf-8"))

    # 1. Padded footer (original transaksi.csv)
    res_padded = load_csv(padded_bytes)
    assert len(res_padded.typed) == truth["rows"]
    assert len(res_padded.typed.columns) == truth["columns"]
    padded_footer = next(w for w in res_padded.warnings if w["code"] == "FOOTER_SKIPPED")
    assert "3 baris catatan kaki dilewati" in padded_footer["message"]

    # 2. Ragged footer (1 blank line + 2 single-cell footnote lines)
    lines = padded_bytes.decode("utf-8").splitlines()
    ragged_lines = lines[:-3] + [
        "",
        '"Catatan: dokumen ini dibuat otomatis dan merupakan data contoh."',
        '"Halaman 1 dari 1"',
    ]
    res_ragged = load_csv(("\n".join(ragged_lines) + "\n").encode("utf-8"))
    assert len(res_ragged.typed) == truth["rows"]
    assert len(res_ragged.typed.columns) == truth["columns"]
    ragged_footer = next(w for w in res_ragged.warnings if w["code"] == "FOOTER_SKIPPED")
    assert "3 baris catatan kaki dilewati" in ragged_footer["message"]

    # 3. Ragged row in middle of data block -> CSV_PARSE_FAILED with true 1-based file line number,
    #    actionable hint, and NO leaked row content (D24)
    secret_token = "RAHASIA_ISI_BARIS_999"
    # Preamble is 7 lines, header is line 8, data row 1 is line 9 -> insert at index 107 (file line 108)
    mid_lines = lines[:107] + [f'"{secret_token}","hanya_dua_sel"'] + lines[107:-3]
    with pytest.raises(AppError) as exc_info:
        load_csv(("\n".join(mid_lines) + "\n").encode("utf-8"))
    err = exc_info.value
    assert err.code == "CSV_PARSE_FAILED"
    assert err.details["lines"] == [108]
    assert "108" in err.message
    assert "catatan kaki atau tanda kutip yang tidak ditutup" in err.message
    assert secret_token not in err.message

    # 4. Boundary: trailing ragged row with 2 non-empty cells is stripped, but 3 non-empty cells is NOT
    base_csv = "a,b,c,d\n1,2,3,4\n5,6,7,8\n"
    res_two = load_csv((base_csv + "Catatan,Ringkas\n").encode("utf-8"))
    assert len(res_two.typed) == 2
    assert any(w["code"] == "FOOTER_SKIPPED" for w in res_two.warnings)

    with pytest.raises(AppError) as exc_three:
        load_csv((base_csv + "sel1,sel2,sel3\n").encode("utf-8"))
    assert exc_three.value.code == "CSV_PARSE_FAILED"
    assert exc_three.value.details["lines"] == [4]


def test_r10_mixed_number_formats_detected_and_unified_without_value_change() -> None:
    # 145 Indonesian formatted ('12.000,00') + 360 plain ('12000') -> 505 rows
    raw_vals = ["12.000,00"] * 145 + ["12000"] * 360
    df_raw = pd.DataFrame({"harga": pd.Series(raw_vals, dtype="string")})
    df_typed = pd.DataFrame({"harga": pd.Series([12000.0] * 505, dtype="float64")})
    types = {"harga": "numeric"}

    q = quality_report(df_raw, df_typed, types)
    mnf = [i for i in q["issues"] if i["code"] == "mixed_number_formats"]
    assert len(mnf) == 1
    assert mnf[0]["severity"] == "problem"
    assert mnf[0]["count"] == 145
    assert mnf[0]["fix"] == {"fix": "unify_number_format", "params": {"column": "harga"}}
    assert "Kolom 'harga' mencampur 2 format angka (145 baris berbeda dari pola utama)." == mnf[0]["message"]

    # After unify_number_format, issue disappears and numeric values stay identical
    r_after, t_after, types_after, _ = apply_step(
        df_raw, df_typed, types, "unify_number_format", {"column": "harga"}
    )
    q_after = quality_report(r_after, t_after, types_after)
    assert not any(i["code"] == "mixed_number_formats" for i in q_after["issues"])
    assert (t_after["harga"] == 12000.0).all()

    # Single format -> no issue
    single_raw = pd.DataFrame({"harga": pd.Series(["12000"] * 100, dtype="string")})
    single_typed = pd.DataFrame({"harga": pd.Series([12000.0] * 100, dtype="float64")})
    assert not any(
        i["code"] == "mixed_number_formats"
        for i in quality_report(single_raw, single_typed, {"harga": "numeric"})["issues"]
    )

    # Harmless standard float + int ('100.5' + '100') -> no false positive
    float_int_raw = pd.DataFrame({"harga": pd.Series(["100.5"] * 50 + ["100"] * 50, dtype="string")})
    float_int_typed = pd.DataFrame({"harga": pd.Series([100.5] * 50 + [100.0] * 50, dtype="float64")})
    assert not any(
        i["code"] == "mixed_number_formats"
        for i in quality_report(float_int_raw, float_int_typed, {"harga": "numeric"})["issues"]
    )

    # Exact 2% threshold (2 of 100 -> flagged) vs 1 below (1 of 100 -> not flagged)
    at_thresh_raw = pd.DataFrame({"harga": pd.Series(["12.000,00"] * 2 + ["12000"] * 98, dtype="string")})
    at_thresh_typed = pd.DataFrame({"harga": pd.Series([12000.0] * 100, dtype="float64")})
    assert any(
        i["code"] == "mixed_number_formats"
        for i in quality_report(at_thresh_raw, at_thresh_typed, {"harga": "numeric"})["issues"]
    )

    below_thresh_raw = pd.DataFrame({"harga": pd.Series(["12.000,00"] * 1 + ["12000"] * 99, dtype="string")})
    assert not any(
        i["code"] == "mixed_number_formats"
        for i in quality_report(below_thresh_raw, at_thresh_typed, {"harga": "numeric"})["issues"]
    )


def test_r11_outliers_skip_discrete_and_high_share_columns() -> None:
    # 1. Discrete price list (5 distinct values, 92 rows at 48000 = 18.2%) -> NO outlier, info few_distinct
    prices = [9000.0] * 100 + [12000.0] * 120 + [15500.0] * 100 + [25000.0] * 93 + [48000.0] * 92
    df_disc = pd.DataFrame({"harga": prices})
    q_disc = quality_report(df_disc.astype("string"), df_disc, {"harga": "numeric"})
    assert not any(i["code"] == "outliers" for i in q_disc["issues"])
    fd = [i for i in q_disc["issues"] if i["code"] == "few_distinct_values"]
    assert len(fd) == 1
    assert "5 nilai berbeda" in fd[0]["message"]
    assert not any(i["kind"] == "outliers" for i in insights(df_disc, {"harga": "numeric"}))

    # 2. Continuous (>=20 distinct): 4% outliers (4 of 100) -> REPORTED; 6% outliers (6 of 100) -> SUPPRESSED
    base = np.linspace(100.0, 200.0, 96).tolist()
    df_4pct = pd.DataFrame({"jumlah": base + [900.0, 950.0, 1000.0, 1050.0]})
    q_4 = quality_report(df_4pct.astype("string"), df_4pct, {"jumlah": "numeric"})
    assert any(i["code"] == "outliers" and i["count"] == 4 for i in q_4["issues"])
    assert any(i["kind"] == "outliers" for i in insights(df_4pct, {"jumlah": "numeric"}))

    base94 = np.linspace(100.0, 200.0, 94).tolist()
    df_6pct = pd.DataFrame({"omzet": base94 + [900.0, 950.0, 1000.0, 1050.0, 1100.0, 1150.0]})
    q_6 = quality_report(df_6pct.astype("string"), df_6pct, {"omzet": "numeric"})
    assert not any(i["code"] == "outliers" for i in q_6["issues"])
    assert not any(i["kind"] == "outliers" for i in insights(df_6pct, {"omzet": "numeric"}))


def test_r12_case_variants_changed_count_id_share_and_empty_column_unit() -> None:
    # 505 rows: 4 cities with 12 raw spellings, exactly 54 non-canonical rows
    kota = (
        ["Jakarta"] * 150
        + ["jakarta"] * 12
        + ["JAKARTA"] * 8
        + ["Bandung"] * 120
        + ["bandung"] * 10
        + ["BANDUNG"] * 5
        + ["Surabaya"] * 100
        + ["surabaya"] * 9
        + ["SURABAYA"] * 4
        + ["Medan"] * 81
        + ["medan"] * 4
        + ["MEDAN"] * 2
    )
    assert len(kota) == 505
    # 480 unique IDs across 505 filled rows -> 480/505 = 95.05% (95,0%)
    ids = [f"TX-{i:04d}" for i in range(480)] + [f"TX-{i:04d}" for i in range(25)]
    cols: dict[str, list] = {
        "id": ids,
        "kota": kota,
        "kolom_kosong": [pd.NA] * 505,
    }
    for k in range(8):
        cols[f"c{k}"] = [float(i + k) for i in range(505)]
    df = pd.DataFrame(cols)
    assert len(df.columns) == 11
    types = {c: ("categorical" if c in ("id", "kota", "kolom_kosong") else "numeric") for c in df.columns}
    types["id"] = "text"

    q = quality_report(df.astype("string"), df, types)
    by_code = {(i["code"], i["column"]): i for i in q["issues"]}

    cv = by_code[("case_variants", "kota")]
    assert cv["count"] == 54
    assert cv["details"]["rawForms"] == 12
    assert cv["details"]["groups"] == 4
    assert cv["unit"] == "baris"
    assert "12 penulisan untuk 4 nilai" in cv["message"]
    assert "54 baris akan diseragamkan" in cv["message"]

    id_iss = by_code[("id_like", "id")]
    assert id_iss["count"] == 480
    assert abs(id_iss["share"] - (480 / 505)) < 0.001
    assert id_iss["unit"] == "baris"

    emp_iss = by_code[("empty_columns", "kolom_kosong")]
    assert emp_iss["count"] == 1
    assert emp_iss["unit"] == "kolom"
    assert "1 dari 11 kolom" in emp_iss["message"]


def test_r13_histogram_skew_hint_trim_and_spearman_correlation_note() -> None:
    # 1. Histogram skewHint & trimTopPct (ceil at small n=10 -> hides 1)
    small_df = pd.DataFrame({"x": [10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 16.0, 17.0, 18.0, 10_000.0]})
    h_raw = histogram_bins(small_df, "x")
    assert h_raw["hiddenTopCount"] == 0
    # 9 of 10 = 90.0%, let's test 19 normal + 1 huge -> 95% in 1 bin -> skewHint triggers
    skew_df = pd.DataFrame({"omzet": [100.0 + i for i in range(19)] + [100_000_000.0]})
    spec_raw = build_chart(skew_df, {"omzet": "numeric"}, {"type": "histogram", "x": "omzet"})
    assert spec_raw["skewHint"] is not None
    assert "potong 1% teratas" in spec_raw["skewHint"]

    spec_trim = build_chart(
        skew_df,
        {"omzet": "numeric"},
        {"type": "histogram", "x": "omzet", "trimTopPct": 1.0, "logScale": True},
    )
    assert spec_trim["hiddenTopCount"] == 1  # ceil(20 * 0.01) == 1
    assert spec_trim["total"] == 19
    assert spec_trim["logScale"] is True
    assert len(skew_df) == 20  # original untouched
    assert spec_trim["explain"]["rowsUsed"] == 19
    assert sum(spec_trim["explain"]["rowsExcluded"].values()) == 1

    # 2. Spearman vs Pearson: outlier-pulled pair vs clean linear pair
    rng = np.random.default_rng(7)
    x_uncorr = rng.normal(10.0, 2.0, size=50)
    y_uncorr = rng.normal(10.0, 2.0, size=50)
    x_pulled = np.append(x_uncorr, [45.0, 50.0])
    y_pulled = np.append(y_uncorr, [42.0, 55.0])
    df_pulled = pd.DataFrame({"a": x_pulled, "b": y_pulled})
    ins_pulled = insights(df_pulled, {"a": "numeric", "b": "numeric"})
    corr_p = next(i for i in ins_pulled if i["kind"] == "strong_correlation")
    assert "dipengaruhi nilai ekstrem" in corr_p["detail"]
    assert "Spearman" in corr_p["detail"]
    assert corr_p["evidence"]["outlierInfluenced"] is True

    x_clean = np.linspace(10.0, 100.0, 50)
    y_clean = 2.0 * x_clean + rng.normal(0.0, 10.0, size=50)
    df_clean = pd.DataFrame({"a": x_clean, "b": y_clean})
    ins_clean = insights(df_clean, {"a": "numeric", "b": "numeric"})
    corr_c = next(i for i in ins_clean if i["kind"] == "strong_correlation")
    assert "dipengaruhi nilai ekstrem" not in corr_c["detail"]
    assert corr_c["evidence"]["outlierInfluenced"] is False


def test_gate2_unify_date_format_unlocks_trend_and_time_chart() -> None:
    # Mixed date formats cause initial column to be categorical/text -> after unify_date_format,
    # it becomes datetime and unlocks trend insight + line chart!
    dates_iso = [f"2024-{m:02d}-15" for m in range(1, 7)]
    dates_dmy = [f"15/{m:02d}/2024" for m in range(7, 13)]
    raw_df = pd.DataFrame(
        {
            "tanggal": pd.Series(dates_iso + dates_dmy, dtype="string"),
            "omzet": pd.Series([str(100 + i * 25) for i in range(12)], dtype="string"),
        }
    )
    typed_df = pd.DataFrame(
        {
            "tanggal": pd.Series(dates_iso + dates_dmy, dtype="string"),
            "omzet": pd.Series([float(100 + i * 25) for i in range(12)], dtype="float64"),
        }
    )
    types = {"tanggal": "text", "omzet": "numeric"}

    _, t_after, types_after, _ = apply_step(
        raw_df, typed_df, types, "unify_date_format", {"column": "tanggal", "dayFirst": True}
    )
    assert types_after["tanggal"] == "datetime"
    ins = insights(t_after, types_after)
    assert any(i["kind"] == "trend" and i["column"] == "omzet" for i in ins)
    line_spec = build_chart(
        t_after, types_after, {"type": "line", "x": "tanggal", "y": "omzet", "agg": "sum", "freq": "month"}
    )
    assert len(line_spec["labels"]) == 12
