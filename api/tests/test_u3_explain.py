"""Phase U3 correctness tests: Explain invariants & recalculate-from-explain verification."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from ayak.loader import load_csv
from ayak.main import create_app
from ayak.sample import load_sample_bytes


def _assert_invariant(explain: dict, view_rows: int) -> None:
    excluded = sum(int(v) for v in explain["rowsExcluded"].values())
    assert explain["rowsUsed"] + excluded == view_rows


def test_explain_invariant_across_summary_charts_quality_and_insights() -> None:
    client = TestClient(create_app())
    meta = client.post("/api/v1/datasets/sample").json()
    ds_id = meta["datasetId"]
    view_rows = meta["view"]["rows"]

    # 1. Summary (numeric, categorical, datetime)
    summary = client.get(f"/api/v1/datasets/{ds_id}/summary").json()
    for group in ("numeric", "categorical", "datetime"):
        for col_stat in summary[group]:
            assert "explain" in col_stat
            _assert_invariant(col_stat["explain"], view_rows)
            if group == "numeric":
                steps_text = " ".join(s["detail"] for s in col_stat["explain"]["steps"])
                assert "ddof=1" in steps_text

    # 2. Charts (histogram, bar, line) unfiltered AND filtered
    chart_requests = [
        {"type": "histogram", "x": "jumlah_penjualan"},
        {"type": "bar", "x": "wilayah", "y": "jumlah_penjualan", "agg": "sum", "topN": 3},
        {"type": "bar", "x": "produk", "agg": "count", "topN": 5},
        {"type": "line", "x": "tanggal", "y": "jumlah_penjualan", "agg": "mean", "freq": "week"},
        {
            "type": "bar",
            "x": "produk",
            "y": "jumlah_penjualan",
            "agg": "sum",
            "topN": 5,
            "filters": {"categorical": {"wilayah": ["Jakarta", "Bandung"]}},
        },
        {
            "type": "line",
            "x": "tanggal",
            "y": "jumlah_penjualan",
            "agg": "sum",
            "freq": "month",
            "filters": {"date": {"tanggal": {"start": "2023-01-01", "end": "2023-12-31"}}},
        },
    ]
    for req in chart_requests:
        res = client.post(f"/api/v1/datasets/{ds_id}/chart", json=req)
        assert res.status_code == 200
        spec = res.json()
        assert "explain" in spec
        _assert_invariant(spec["explain"], view_rows)

    # 3. Separate exclusion reasons when both filter and missing values apply
    filtered_bar = client.post(
        f"/api/v1/datasets/{ds_id}/chart",
        json={
            "type": "bar",
            "x": "wilayah",
            "y": "jumlah_penjualan",
            "agg": "sum",
            "filters": {"categorical": {"wilayah": ["Jakarta"]}},
        },
    ).json()
    excl = filtered_bar["explain"]["rowsExcluded"]
    assert "dikecualikan oleh filter" in excl
    assert filtered_bar["explain"]["filters"] == ["wilayah = Jakarta"]
    _assert_invariant(filtered_bar["explain"], view_rows)

    # 4. Zero-row filter returns 422 NO_DATA (no fake explanation)
    zero_res = client.post(
        f"/api/v1/datasets/{ds_id}/chart",
        json={
            "type": "histogram",
            "x": "jumlah_penjualan",
            "filters": {"numeric": {"jumlah_penjualan": {"min": 999_999_999}}},
        },
    )
    assert zero_res.status_code == 422
    assert zero_res.json()["error"]["code"] == "NO_DATA"

    # 5. Quality & Insights invariants
    qual = client.get(f"/api/v1/datasets/{ds_id}/quality").json()
    for issue in qual["issues"]:
        _assert_invariant(issue["explain"], view_rows)

    ins = client.get(f"/api/v1/datasets/{ds_id}/insights").json()
    for item in ins["items"]:
        _assert_invariant(item["explain"], view_rows)


def test_recalculate_from_explain_matches_api_exactly() -> None:
    """Independently recompute 1 summary stat, 1 bar chart, and 1 line chart using plain pandas."""
    loaded = load_csv(load_sample_bytes())
    df = loaded.typed

    client = TestClient(create_app())
    ds_id = client.post("/api/v1/datasets/sample").json()["datasetId"]

    # (a) Numeric summary recalculation
    summary = client.get(f"/api/v1/datasets/{ds_id}/summary").json()
    num_stat = summary["numeric"][0]
    col = num_stat["explain"]["columns"][0]
    s = df[col].dropna()
    assert num_stat["explain"]["rowsUsed"] == len(s)
    assert num_stat["mean"] == pytest.approx(float(s.mean()))
    assert num_stat["median"] == pytest.approx(float(s.median()))
    assert num_stat["std"] == pytest.approx(float(s.std(ddof=1)))

    # (b) Bar chart recalculation (with filter & topN=3)
    bar_spec = client.post(
        f"/api/v1/datasets/{ds_id}/chart",
        json={
            "type": "bar",
            "x": "produk",
            "y": "jumlah_penjualan",
            "agg": "sum",
            "topN": 3,
            "filters": {"categorical": {"wilayah": ["Jakarta"]}},
        },
    ).json()
    x_col, y_col = bar_spec["explain"]["columns"]
    f_df = df[df["wilayah"].isin(["Jakarta"])]
    recomputed_bar = (
        f_df.dropna(subset=[x_col])
        .groupby(x_col)[y_col]
        .sum()
        .dropna()
        .sort_index()
        .sort_values(ascending=False, kind="stable")
        .head(3)
    )
    assert bar_spec["labels"] == [str(i) for i in recomputed_bar.index]
    assert bar_spec["values"] == pytest.approx([float(v) for v in recomputed_bar.values])

    # (c) Line chart recalculation (monthly sum)
    line_spec = client.post(
        f"/api/v1/datasets/{ds_id}/chart",
        json={"type": "line", "x": "tanggal", "y": "jumlah_penjualan", "agg": "sum", "freq": "month"},
    ).json()
    dt_col, val_col = line_spec["explain"]["columns"]
    recomputed_line = df.dropna(subset=[dt_col]).set_index(dt_col)[val_col].resample("MS").sum()
    assert line_spec["labels"] == [t.date().isoformat() for t in recomputed_line.index]
    assert line_spec["values"] == pytest.approx([float(v) for v in recomputed_line.values])
