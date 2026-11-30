from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd

from ayak.insights import insights
from ayak.loader import load_csv
from ayak.quality import quality_report
from ayak.sample import load_sample_bytes

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def _assert_explain_invariant(explain: dict, total_rows: int) -> None:
    excluded_total = sum(int(v) for v in explain["rowsExcluded"].values())
    assert explain["rowsUsed"] + excluded_total == total_rows


def test_berantakan_fixture_matches_ground_truth_exactly() -> None:
    raw_bytes = (FIXTURES_DIR / "berantakan.csv").read_bytes()
    truth = json.loads((FIXTURES_DIR / "berantakan.truth.json").read_text(encoding="utf-8"))

    res = load_csv(raw_bytes)
    assert res.raw_unstripped is not None
    raw_before = res.raw_unstripped.copy(deep=True)
    typed_before = res.typed.copy(deep=True)

    rep = quality_report(res.raw_unstripped, res.typed, res.types)

    # Immutability check
    pd.testing.assert_frame_equal(res.raw_unstripped, raw_before)
    pd.testing.assert_frame_equal(res.typed, typed_before)

    assert rep["summary"]["rows"] == truth["totalRows"]
    assert rep["summary"]["columns"] == truth["totalColumns"]
    assert rep["constantColumns"] == truth["constantColumns"]
    assert rep["idLikeColumns"] == truth["idLikeColumns"]

    by_key = {(i["code"], i["column"]): i for i in rep["issues"]}

    assert by_key[("duplicates", None)]["count"] == truth["duplicates"]
    assert by_key[("empty_rows", None)]["count"] == truth["emptyRows"]
    assert by_key[("empty_columns", "catatan_kosong")]["details"]["columns"] == truth["emptyColumns"]

    for col, expected_ws in truth["whitespace"].items():
        assert by_key[("whitespace", col)]["count"] == expected_ws

    cv = by_key[("case_variants", "kota")]
    assert cv["details"]["groups"] == truth["caseVariants"]["kota"]["groups"]
    # R12: count reports rows that will change (25: 15 'jakarta' + 10 'JAKARTA'), not all 50 group members
    assert cv["count"] == 25
    assert cv["details"]["variants"]["jakarta"] == truth["caseVariants"]["kota"]["variants"]

    assert by_key[("mixed_date_formats", "tanggal")]["count"] == truth["mixedDateFormats"]["tanggal"]
    assert by_key[("mixed_number_formats", "harga")]["count"] == truth["mixedNumberFormats"]["harga"]
    assert by_key[("outliers", "skor")]["count"] == truth["outliers"]["skor"]
    assert by_key[("outliers", "skor")]["fix"] is None  # D19: outliers are report-only

    # Every issue satisfies Explain invariant
    for issue in rep["issues"]:
        _assert_explain_invariant(issue["explain"], truth["totalRows"])


def test_zero_false_positives_on_bersih_and_sample() -> None:
    bersih = load_csv((FIXTURES_DIR / "bersih.csv").read_bytes())
    assert bersih.raw_unstripped is not None
    rep_bersih = quality_report(bersih.raw_unstripped, bersih.typed, bersih.types)
    bad_bersih = [i for i in rep_bersih["issues"] if i["severity"] in ("warning", "problem")]
    assert bad_bersih == []

    sample = load_csv(load_sample_bytes())
    assert sample.raw_unstripped is not None
    rep_sample = quality_report(sample.raw_unstripped, sample.typed, sample.types)
    bad_sample = [i for i in rep_sample["issues"] if i["severity"] in ("warning", "problem")]
    # Sample dataset intentionally injects exact duplicates; no other false warning/problem should appear
    assert [i["code"] for i in bad_sample] == ["duplicates"]


def test_quality_edge_cases_and_boundaries() -> None:
    # Empty, 1-row, 1-column, all-empty DataFrames
    for df, types in [
        (pd.DataFrame(), {}),
        (pd.DataFrame({"a": [1.0]}), {"a": "numeric"}),
        (pd.DataFrame({"a": [pd.NA, pd.NA]}), {"a": "categorical"}),
    ]:
        rep = quality_report(df.astype("string"), df, types)
        assert isinstance(rep["issues"], list)

    # Accent-folded case variants + NBSP & tab whitespace
    raw_ws = pd.DataFrame({"kota": ["Jakarta", "jakart\u00e1", "\tBandung\u00a0", "Bandung"]}).astype(
        "string"
    )
    typed_ws = raw_ws.apply(lambda s: s.str.strip())
    rep_ws = quality_report(raw_ws, typed_ws, {"kota": "categorical"})
    by_code = {i["code"]: i for i in rep_ws["issues"]}
    assert by_code["whitespace"]["count"] == 1
    assert by_code["case_variants"]["details"]["groups"] == 1
    assert by_code["case_variants"]["count"] == 1  # R12: 1 row changes to canonical form

    # Outliers boundary (R11: >=20 distinct, >=3 outliers, <=5% share)
    base57 = np.linspace(50.0, 60.0, 57).tolist()
    df19 = pd.DataFrame({"x": np.linspace(50.0, 60.0, 16).tolist() + [500.0, 600.0, 700.0]})
    assert "outliers" not in {
        i["code"] for i in quality_report(df19.astype("string"), df19, {"x": "numeric"})["issues"]
    }

    df60_2 = pd.DataFrame({"x": np.linspace(50.0, 60.0, 58).tolist() + [500.0, 600.0]})
    assert "outliers" not in {
        i["code"] for i in quality_report(df60_2.astype("string"), df60_2, {"x": "numeric"})["issues"]
    }

    df60_3 = pd.DataFrame({"x": base57 + [500.0, 600.0, 700.0]})
    out60 = {
        i["code"]: i for i in quality_report(df60_3.astype("string"), df60_3, {"x": "numeric"})["issues"]
    }
    assert out60["outliers"]["count"] == 3

    # Mixed date formats boundary: 1/100 (1%, suppressed) vs 2/100 (2%, reported)
    dates_1pct = ["15/01/2024"] * 99 + ["2024-01-15"]
    raw_d1 = pd.DataFrame({"tgl": dates_1pct}).astype("string")
    assert "mixed_date_formats" not in {
        i["code"] for i in quality_report(raw_d1, raw_d1, {"tgl": "categorical"})["issues"]
    }

    dates_2pct = ["15/01/2024"] * 98 + ["2024-01-15"] * 2
    raw_d2 = pd.DataFrame({"tgl": dates_2pct}).astype("string")
    rep_d2 = {i["code"]: i for i in quality_report(raw_d2, raw_d2, {"tgl": "categorical"})["issues"]}
    assert rep_d2["mixed_date_formats"]["count"] == 2

    # Numeric id-like (unique integers) vs continuous floats
    df_id = pd.DataFrame({"user_id": [float(i) for i in range(1, 31)], "rate": [i + 0.37 for i in range(30)]})
    rep_id = quality_report(df_id.astype("string"), df_id, {"user_id": "numeric", "rate": "numeric"})
    assert rep_id["idLikeColumns"] == ["user_id"]


def test_insights_rules_boundaries_and_invariants() -> None:
    rng = np.random.default_rng(123)
    # 36 monthly rows: trend, correlation, identical col, dominant value, id_like, constant
    dates = pd.date_range("2023-01-01", periods=36, freq="MS")
    x = np.linspace(100.0, 220.0, 36)
    y = x * 2.0 + rng.normal(0, 25.0, 36)
    df = pd.DataFrame(
        {
            "id_baris": [f"ID-{i:04d}" for i in range(36)],
            "konstan": ["TETAP"] * 36,
            "tanggal": dates,
            "status": ["OK"] * 34 + ["ERR"] * 2,
            "wilayah": ["Jakarta"] * 20 + ["Bandung"] * 10 + ["Medan"] * 6,
            "omzet": x,
            "omzet_copy": x.copy(),
            "laba": y,
        }
    )
    types = {
        "id_baris": "text",
        "konstan": "categorical",
        "tanggal": "datetime",
        "status": "categorical",
        "wilayah": "categorical",
        "omzet": "numeric",
        "omzet_copy": "numeric",
        "laba": "numeric",
    }

    res1 = insights(df, types)
    res2 = insights(df, types)
    assert res1 == res2  # deterministic ordering
    assert 1 <= len(res1) <= 8

    kinds = {i["kind"] for i in res1}
    assert "trend" in kinds
    assert "top_category" in kinds
    assert "dominant_value" in kinds
    assert "strong_correlation" in kinds
    # R4: duplicate_column belongs in quality_report (Periksa), not insights
    assert "duplicate_column" not in kinds
    q_res = quality_report(df.astype("string"), df, types)
    assert "duplicate_column" in {iss["code"] for iss in q_res["issues"]}

    for item in res1:
        assert item["column"] not in ("id_baris", "konstan")
        text_lower = f"{item['title']} {item['detail']}".lower()
        assert "karena" not in text_lower
        assert "menyebabkan" not in text_lower
        if item["kind"] == "strong_correlation":
            assert "korelasi bukan sebab-akibat" in text_lower
        _assert_explain_invariant(item["explain"], len(df))

    # Small data: 5 periods -> no trend; n=29 -> no correlation; negative total -> no top_category
    small = pd.DataFrame(
        {
            "tanggal": pd.date_range("2024-01-01", periods=5, freq="MS"),
            "cat": ["A", "A", "A", "B", "B"],
            "a": [-100.0, -200.0, -300.0, -400.0, -500.0],
            "b": [-200.0, -400.0, -600.0, -800.0, -1000.0],
        }
    )
    small_res = insights(small, {"tanggal": "datetime", "cat": "categorical", "a": "numeric", "b": "numeric"})
    small_kinds = {i["kind"] for i in small_res}
    assert "trend" not in small_kinds
    assert "strong_correlation" not in small_kinds
    assert "top_category" not in small_kinds
