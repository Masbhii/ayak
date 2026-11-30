"""Update 1.1 regression & real-structure tests (R1–R8).

Tests deterministic behavior against synthetic `transaksi.csv` + `transaksi.truth.json`,
boundary conditions for R1–R6, R7 clean CSV export parity, and R8 PII guard.
"""

from __future__ import annotations

import io
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from ayak.analyzer import column_roles, is_id_like_series, is_measure_candidate, summarize
from ayak.board import build_auto_board
from ayak.insights import insights
from ayak.loader import load_csv
from ayak.main import app
from ayak.pipeline import apply_step
from ayak.quality import quality_report

FIXTURES = Path(__file__).parent / "fixtures"
REPO_ROOT = Path(__file__).resolve().parents[2]


def _load_transaksi() -> tuple[dict, pd.DataFrame, pd.DataFrame, dict[str, str]]:
    truth = json.loads((FIXTURES / "transaksi.truth.json").read_text(encoding="utf-8"))
    loaded = load_csv((FIXTURES / "transaksi.csv").read_bytes())
    return truth, loaded.raw, loaded.typed, loaded.types


def test_r1_id_column_never_selected_as_measure_and_no_summary_stats() -> None:
    truth, raw, typed, types = _load_transaksi()
    assert len(typed) == truth["rows"]
    assert len(typed.columns) == truth["columns"]

    roles = column_roles(typed, types)
    for id_col in truth["idColumns"]:
        assert roles[id_col] == "id"
        assert not is_measure_candidate(typed, types, id_col)

    for empty_col in truth["emptyColumns"]:
        assert roles[empty_col] == "empty"
        assert not is_measure_candidate(typed, types, empty_col)

    for const_col in truth["constantColumns"]:
        assert roles[const_col] == "constant"
        assert not is_measure_candidate(typed, types, const_col)

    # Summary: id column has role='id' and null mean/median/std
    summ = summarize(typed, types)
    order_row = next(r for r in summ["numeric"] if r["column"] == "order_number")
    assert order_row["role"] == "id"
    assert order_row["mean"] is None
    assert order_row["median"] is None
    assert order_row["std"] is None

    # Auto-board never picks order_number as measure
    board = build_auto_board(typed, types)
    assert all(
        "order_number" not in (k.get("id", "") + " " + k.get("label", "")).lower() for k in board["kpis"]
    )
    assert all(
        "order_number" not in (b.get("id", "") + " " + b.get("title", "")).lower() for b in board["blocks"]
    )

    # Insights never mention order_number as a measure or column
    ins = insights(typed, types)
    assert all(i["column"] != "order_number" for i in ins)
    assert all("order_number" not in i["detail"] for i in ins)

    # Random integer metric (not ID-named, not monotonic, not consecutive) stays measure
    rng = np.random.default_rng(7)
    s_metric = pd.Series(rng.integers(10_000, 500_000, size=100))
    assert not is_id_like_series(s_metric, "numeric", "pendapatan")


def test_r2_trend_suppresses_sparse_and_tiny_baseline_and_caps_huge_change() -> None:
    _, _, typed, types = _load_transaksi()
    ins = insights(typed, types)
    # fees is sparse (14/35 months < 60%) and starts near 0.01 -> must NOT produce trend
    fee_trends = [i for i in ins if i["kind"] == "trend" and i["column"] == "fees"]
    assert fee_trends == []

    # Synthetic healthy trend (>= 60% filled, healthy baseline) DOES produce trend
    dates = pd.date_range("2023-01-01", periods=12, freq="MS")
    healthy = pd.DataFrame(
        {
            "tanggal": dates,
            "omzet": [100.0, 110.0, 120.0, 130.0, 140.0, 150.0, 180.0, 200.0, 220.0, 240.0, 260.0, 280.0],
        }
    )
    h_ins = insights(healthy, {"tanggal": "datetime", "omzet": "numeric"})
    assert any(i["kind"] == "trend" and i["column"] == "omzet" for i in h_ins)

    # Boundary: filled periods < 60% (5 of 10 months = 50%) -> suppressed
    sparse_dates = pd.date_range("2023-01-01", periods=10, freq="MS")
    sparse_vals = [100.0, np.nan, np.nan, 150.0, np.nan, np.nan, 200.0, np.nan, 250.0, 300.0]
    sparse_df = pd.DataFrame({"tanggal": sparse_dates, "omzet": sparse_vals})
    s_ins = insights(sparse_df, {"tanggal": "datetime", "omzet": "numeric"})
    assert not any(i["kind"] == "trend" for i in s_ins)

    # Boundary: baseline < 5% of overall mean -> suppressed (Opsi 2A)
    tiny_base = pd.DataFrame(
        {
            "tanggal": dates,
            "omzet": [1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 500.0, 600.0, 700.0, 800.0, 900.0, 1000.0],
        }
    )
    tb_ins = insights(tiny_base, {"tanggal": "datetime", "omzet": "numeric"})
    assert not any(i["kind"] == "trend" for i in tb_ins)

    # Cap > 1000% (when baseline >= 5% of overall mean, e.g., 10 vs 180 -> +1700%):
    # first_avg = 10, last_avg = 180, overall_avg = 95 -> first_avg/overall_avg = 10.5% >= 5%, change = +1700%
    capped_df = pd.DataFrame(
        {
            "tanggal": dates,
            "omzet": [10.0, 10.0, 10.0, 10.0, 10.0, 10.0, 180.0, 180.0, 180.0, 180.0, 180.0, 180.0],
        }
    )
    c_ins = insights(capped_df, {"tanggal": "datetime", "omzet": "numeric"})
    c_trends = [i for i in c_ins if i["kind"] == "trend"]
    assert len(c_trends) == 1
    assert "lebih dari 10 kali lipat" in c_trends[0]["detail"]


def test_r3_empty_columns_drop_fix_and_consolidated_missing_insight() -> None:
    truth, raw, typed, types = _load_transaksi()
    q = quality_report(raw, typed, types)
    issues = q["issues"]

    # Single empty_columns issue covering all 3 100%-empty columns
    empty_issues = [i for i in issues if i["code"] == "empty_columns"]
    assert len(empty_issues) == 1
    assert set(empty_issues[0]["details"]["columns"]) == set(truth["emptyColumns"])
    assert empty_issues[0]["fix"]["fix"] == "drop_empty_columns"

    # High-missing column (>=80%, e.g. usd_idr_conversion_rate 92.3% or fees 80.1%) offers drop_columns
    high_miss = next(i for i in issues if i["code"] == "missing" and i["column"] == "usd_idr_conversion_rate")
    assert high_miss["fix"] is not None
    assert high_miss["fix"]["fix"] == "drop_columns"

    # Mid-high missing (50-80%, e.g. paid_to 65.8%) offers NO automatic fill_missing
    mid_miss = next(i for i in issues if i["code"] == "missing" and i["column"] == "paid_to")
    assert mid_miss["fix"] is None

    # Moderate missing (20-50%, e.g. source 34.2%) offers fill_missing + meaningful-missing note
    source_issue = next(i for i in issues if i["code"] == "missing" and i["column"] == "source")
    assert source_issue["fix"] is not None
    assert source_issue["fix"]["fix"] == "fill_missing"
    assert "tidak berlaku untuk jenis baris tertentu" in source_issue["message"]

    # Dry-run warning on categorical fill_missing
    _, _, _, prev_impact = apply_step(
        raw, typed, types, "fill_missing", {"column": "source", "strategy": "mode"}
    )
    assert "nilai yang tidak ada di data asli" in prev_impact["message"]

    # Applying drop_columns removes the columns cleanly
    _, new_df, new_types, step_impact = apply_step(
        raw, typed, types, "drop_columns", {"columns": truth["emptyColumns"]}
    )
    assert len(new_df.columns) == truth["columns"] - len(truth["emptyColumns"])
    assert all(c not in new_df.columns for c in truth["emptyColumns"])
    assert all(c not in new_types for c in truth["emptyColumns"])
    assert step_impact["columnsBefore"] - step_impact["columnsAfter"] == len(truth["emptyColumns"])

    # Insights: at most 1 consolidated missing insight and 100%-empty cols excluded from missing insight
    ins = insights(typed, types)
    miss_ins = [i for i in ins if i["kind"] == "missing"]
    assert len(miss_ins) <= 1
    for empty_col in truth["emptyColumns"]:
        assert all(empty_col not in i["detail"] for i in miss_ins)


def test_r4_derived_and_duplicate_columns_in_quality_not_strong_correlation() -> None:
    truth, raw, typed, types = _load_transaksi()
    q = quality_report(raw, typed, types)
    derived = [i for i in q["issues"] if i["code"] == "derived_column"]
    assert len(derived) >= 1
    pair_found = any(
        {i["details"]["columnA"], i["details"]["columnB"]} == set(truth["derivedPair"]) for i in derived
    )
    assert pair_found

    # Insights must NOT report fees/taxes as strong_correlation with r = 1
    ins = insights(typed, types)
    corr_ins = [i for i in ins if i["kind"] == "strong_correlation"]
    for c in corr_ins:
        assert "r = 1)" not in c["detail"]
        assert "r = 1," not in c["detail"]
        assert not (truth["derivedPair"][0] in c["detail"] and truth["derivedPair"][1] in c["detail"])

    # Synthetic duplicate + noisy correlation (r ~ 0.80) formatted with 2 decimals
    rng = np.random.default_rng(42)
    a = rng.normal(100.0, 20.0, size=60)
    b = a.copy()
    c = 0.8 * a + rng.normal(0.0, 12.0, size=60)
    df = pd.DataFrame({"a": a, "b": b, "c": c})
    ts = {"a": "numeric", "b": "numeric", "c": "numeric"}

    q2 = quality_report(df.astype("string"), df, ts)
    assert any(i["code"] == "duplicate_column" for i in q2["issues"])

    ins2 = insights(df, ts)
    corrs = [i for i in ins2 if i["kind"] == "strong_correlation"]
    assert len(corrs) >= 1
    assert all(re.search(r"r = -?0,\d{2}\b", c["detail"]) is not None for c in corrs)
    assert all(not ("'a'" in c["detail"] and "'b'" in c["detail"]) for c in corrs)


def test_r5_top_category_uses_all_view_rows_and_reports_empty_group() -> None:
    truth, _, typed, types = _load_transaksi()
    # Evaluate top_category directly on source + total_amount (in full 21-col view, top-8 cap may rank
    # higher-strength columns like status/currency above source=0.6518)
    sub_df = typed[["source", "total_amount"]]
    sub_types = {"source": types["source"], "total_amount": types["total_amount"]}
    ins = insights(sub_df, sub_types)
    src_ins = next(i for i in ins if i["kind"] == "top_category" and i["column"] == "source")
    # Share must be ~65.2%, NOT ~93% (which happens if empty rows are dropped from denominator)
    assert abs(src_ins["strength"] - truth["sourceTopShare"]) < 0.02
    assert "tidak punya nilai source" in src_ins["detail"]
    assert any("(kosong)" in s["detail"] for s in src_ins["explain"]["steps"])
    # Explain must report all rows with valid measure (442)
    assert src_ins["explain"]["rowsUsed"] == truth["rows"]


def test_r6_mixed_currency_unit_note_and_high_dispersion_and_zero_fp_on_bersih() -> None:
    truth, raw, typed, types = _load_transaksi()
    summ = summarize(typed, types)
    assert summ["unitNote"] is not None
    assert "IDR" in summ["unitNote"] and "USD" in summ["unitNote"]

    board = build_auto_board(typed, types)
    assert board["unitNote"] is not None

    q = quality_report(raw, typed, types)
    hd = [i for i in q["issues"] if i["code"] == "high_dispersion"]
    assert any(i["column"] in truth["highDispersionColumns"] for i in hd)
    for item in hd:
        assert item["severity"] == "info"
        assert item["fix"] is None

    # Zero false positives on bersih.csv for new Update 1.1 rules
    bersih = load_csv((FIXTURES / "bersih.csv").read_bytes())
    bq = quality_report(bersih.raw, bersih.typed, bersih.types)
    assert bq["issues"] == []
    bsumm = summarize(bersih.typed, bersih.types)
    assert bsumm["unitNote"] is None


def test_r7_export_matches_cleaned_view_without_preamble() -> None:
    client = TestClient(app)
    raw_bytes = (FIXTURES / "transaksi.csv").read_bytes()
    up = client.post(
        "/api/v1/datasets",
        files={"file": ("transaksi.csv", raw_bytes, "text/csv")},
    )
    assert up.status_code == 201
    ds_id = up.json()["datasetId"]

    # Apply drop_columns for the 3 empty columns
    step = client.post(
        f"/api/v1/datasets/{ds_id}/cleaning/steps",
        json={"fix": "drop_columns", "params": {"columns": ["trigger_price", "tp", "sl"]}},
    )
    assert step.status_code == 200

    exp = client.get(f"/api/v1/datasets/{ds_id}/export")
    assert exp.status_code == 200
    exported_text = exp.text

    # No preamble lines from original report
    assert "Riwayat Transaksi" not in exported_text
    assert "Nama Akun" not in exported_text

    # Parse exported CSV and verify exact shape matches cleaned view (442 rows x 18 cols)
    exported_df = pd.read_csv(io.StringIO(exported_text))
    assert len(exported_df) == 442
    assert len(exported_df.columns) == 18
    assert "trigger_price" not in exported_df.columns
    assert "tp" not in exported_df.columns
    assert "sl" not in exported_df.columns


def test_r8_pii_guard_across_fixtures_readme_and_docs() -> None:
    email_re = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
    allowed_domains = ("example.com", "example.org", "example.invalid", "ayak.local")

    scan_paths: list[Path] = []
    for p in FIXTURES.rglob("*"):
        if p.is_file() and p.suffix in {".csv", ".json", ".txt", ".md"}:
            scan_paths.append(p)
    for p in [REPO_ROOT / "README.md", *(REPO_ROOT / "docs").rglob("*.md")]:
        if p.is_file():
            scan_paths.append(p)

    violations: list[str] = []
    for path in scan_paths:
        text = path.read_text(encoding="utf-8", errors="ignore")
        for match in email_re.findall(text):
            domain = match.split("@", 1)[1].lower()
            if domain not in allowed_domains:
                violations.append(f"{path.name}: disallowed email {match}")

    assert violations == [], f"Potential PII found: {violations}"
