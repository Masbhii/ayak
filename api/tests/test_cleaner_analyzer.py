import concurrent.futures

import pandas as pd
import pytest

from ayak import analyzer
from ayak.chart_data import apply_filters, build_chart
from ayak.cleaner import CleaningOptions, apply_cleaning, completeness_pct, compute_view
from ayak.errors import AppError
from ayak.loader import load_csv
from ayak.store import DatasetSession, DatasetStore

SALES = (
    b"produk,wilayah,tanggal,jumlah\n"
    b"A,Jakarta,2024-01-05,10\nA,Jakarta,2024-01-05,10\nB,Bandung,2024-01-20,5\n"
    b"B,Jakarta,2024-02-03,\nC,Bandung,2024-02-10,8\nC,Surabaya,2024-03-01,12\n"
)


@pytest.fixture
def ds():
    return load_csv(SALES)


def test_cleaning_never_mutates_the_original(ds) -> None:
    snapshot = ds.typed.copy()
    apply_cleaning(ds.typed, CleaningOptions(drop_duplicates=True, missing="drop_rows"), ds.types)
    pd.testing.assert_frame_equal(ds.typed, snapshot)


def test_drop_duplicates_removes_exactly_the_duplicates(ds) -> None:
    r = apply_cleaning(ds.typed, CleaningOptions(drop_duplicates=True), ds.types)
    assert r.before["rows"] - r.after["rows"] == 1 == r.report["duplicatesRemoved"]


def test_fill_mean_only_touches_missing_numeric_cells(ds) -> None:
    r = apply_cleaning(ds.typed, CleaningOptions(missing="fill_mean"), ds.types)
    assert r.report["cellsFilled"] == 1
    complete = ds.typed["jumlah"].notna()
    assert (r.df.loc[complete, "jumlah"] == ds.typed.loc[complete, "jumlah"]).all()
    assert r.df["jumlah"].isna().sum() == 0


def test_drop_rows_reports_impact(ds) -> None:
    r = apply_cleaning(ds.typed, CleaningOptions(missing="drop_rows"), ds.types)
    assert r.after["rows"] == 5 and r.report["rowsDroppedForMissing"] == 1


def test_summary_is_adaptive_and_json_safe(ds) -> None:
    s = analyzer.summarize(ds.typed, ds.types)
    assert [x["column"] for x in s["numeric"]] == ["jumlah"]
    assert s["numeric"][0]["missing"] == 1 and s["numeric"][0]["max"] == 12.0
    assert {x["column"] for x in s["categorical"]} == {"produk", "wilayah"}
    assert s["datetime"][0]["min"].startswith("2024-01-05")


def test_bar_sum_sorted_desc_and_top_n(ds) -> None:
    spec = build_chart(
        ds.typed,
        ds.types,
        {"type": "bar", "x": "produk", "y": "jumlah", "agg": "sum", "topN": 2},
    )
    assert spec["labels"] == ["A", "C"] and spec["values"] == [20.0, 20.0]  # tie broken alphabetically
    assert spec["hiddenCategories"] == 1


def test_bar_count_needs_no_y(ds) -> None:
    spec = build_chart(ds.typed, ds.types, {"type": "bar", "x": "wilayah", "agg": "count"})
    assert dict(zip(spec["labels"], spec["values"], strict=True))["Jakarta"] == 3.0


def test_line_monthly_and_weekly(ds) -> None:
    m = build_chart(
        ds.typed,
        ds.types,
        {"type": "line", "x": "tanggal", "y": "jumlah", "agg": "sum", "freq": "month"},
    )
    assert m["labels"] == ["2024-01-01", "2024-02-01", "2024-03-01"] and m["values"] == [25.0, 8.0, 12.0]
    w = build_chart(
        ds.typed,
        ds.types,
        {"type": "line", "x": "tanggal", "y": "jumlah", "agg": "sum", "freq": "week"},
    )
    assert all(pd.Timestamp(d).dayofweek == 0 for d in w["labels"])  # weeks start on Monday


def test_histogram(ds) -> None:
    h = build_chart(ds.typed, ds.types, {"type": "histogram", "x": "jumlah"})
    assert sum(b["count"] for b in h["bins"]) == h["total"] == 5


def test_type_mismatch_is_a_friendly_error_not_a_crash(ds) -> None:
    with pytest.raises(AppError) as e:
        build_chart(ds.typed, ds.types, {"type": "bar", "x": "produk", "y": "wilayah", "agg": "sum"})
    assert e.value.code == "COLUMN_TYPE_MISMATCH"
    with pytest.raises(AppError) as e:
        build_chart(ds.typed, ds.types, {"type": "bar", "x": "nope", "y": "jumlah"})
    assert e.value.code == "COLUMN_NOT_FOUND"


def test_filters_compose_and_date_end_is_inclusive(ds) -> None:
    f = {
        "categorical": {"wilayah": ["Jakarta"]},
        "date": {"tanggal": {"start": "2024-01-01", "end": "2024-01-05"}},
    }
    out = apply_filters(ds.typed, f, ds.types)
    assert len(out) == 2  # both duplicate rows on 2024-01-05
    with pytest.raises(AppError) as e:
        apply_filters(ds.typed, {"categorical": {"wilayah": []}}, ds.types)
    assert e.value.code == "FILTER_EMPTY_SELECTION"


def test_filter_to_zero_rows_gives_no_data(ds) -> None:
    with pytest.raises(AppError) as e:
        build_chart(
            ds.typed,
            ds.types,
            {"type": "histogram", "x": "jumlah", "filters": {"categorical": {"produk": ["ZZZ"]}}},
        )
    assert e.value.code == "NO_DATA"


def test_store_ttl_and_lru() -> None:
    t = [0.0]
    s = DatasetStore(ttl_seconds=10, max_items=2, clock=lambda: t[0])
    a, b = s.put("a"), s.put("b")
    t[0] = 5
    assert s.get(a) == "a"  # touching a refreshes its TTL
    c = s.put("c")  # exceeds max -> evicts least recently used (b)
    with pytest.raises(AppError):
        s.get(b)
    t[0] = 14  # a touched at 5 -> still alive; c created at 5 too
    assert s.get(a) == "a"
    t[0] = 40
    with pytest.raises(AppError) as e:
        s.get(c)
    assert e.value.code == "DATASET_NOT_FOUND" and e.value.status == 404


# ---------- Phase 3 extended tests ----------


def test_completeness_pct_and_compute_view_cache(ds) -> None:
    assert completeness_pct(ds.typed) == round(23 / 24 * 100.0, 1)
    assert completeness_pct(ds.typed.iloc[0:0]) == 0.0
    v = compute_view(ds.typed, CleaningOptions(drop_duplicates=True), ds.types)
    assert v.after["rows"] == 5

    session = DatasetSession(
        dataset_id="abc",
        filename="sales.csv",
        source="upload",
        raw=ds.raw,
        typed=ds.typed,
        types=ds.types,
        original_names=ds.original_names,
        meta=ds.meta,
        warnings=ds.warnings,
    )
    v1 = session.get_view()
    v2 = session.get_view()
    assert v1 is v2  # cached
    session.cleaning = CleaningOptions(drop_duplicates=True)
    v3 = session.get_view()
    assert v3 is not v1 and v3.after["rows"] == 5


def test_column_values_for_each_type(ds) -> None:
    cat = analyzer.column_values(ds.typed, ds.types, "wilayah", limit=2)
    assert len(cat["values"]) == 2
    assert cat["values"][0] == {"value": "Jakarta", "count": 3}

    num = analyzer.column_values(ds.typed, ds.types, "jumlah")
    assert num == {"min": 5.0, "max": 12.0}

    dt = analyzer.column_values(ds.typed, ds.types, "tanggal")
    assert dt == {"min": "2024-01-05", "max": "2024-03-01"}

    with pytest.raises(AppError) as e:
        analyzer.column_values(ds.typed, ds.types, "nope")
    assert e.value.code == "COLUMN_NOT_FOUND"


def test_numeric_filter_and_mean_median_aggregations(ds) -> None:
    filtered = apply_filters(ds.typed, {"numeric": {"jumlah": {"min": 8, "max": 10}}}, ds.types)
    assert len(filtered) == 3

    bar_mean = build_chart(ds.typed, ds.types, {"type": "bar", "x": "produk", "y": "jumlah", "agg": "mean"})
    assert dict(zip(bar_mean["labels"], bar_mean["values"], strict=True))["C"] == 10.0

    bar_med = build_chart(ds.typed, ds.types, {"type": "bar", "x": "produk", "y": "jumlah", "agg": "median"})
    assert dict(zip(bar_med["labels"], bar_med["values"], strict=True))["A"] == 10.0


@pytest.mark.parametrize("bad_top_n", [0, 1])
def test_top_n_boundaries_raise_invalid_request(ds, bad_top_n: int) -> None:
    with pytest.raises(AppError) as e:
        build_chart(
            ds.typed,
            ds.types,
            {"type": "bar", "x": "produk", "y": "jumlah", "agg": "sum", "topN": bad_top_n},
        )
    assert e.value.code == "INVALID_REQUEST"


def test_weekly_boundaries_around_year_change() -> None:
    csv_data = b"tgl,nilai\n2023-12-30,10\n2023-12-31,20\n2024-01-01,30\n2024-01-02,40\n"
    res = load_csv(csv_data)
    w = build_chart(
        res.typed,
        res.types,
        {"type": "line", "x": "tgl", "y": "nilai", "agg": "sum", "freq": "week"},
    )
    assert all(pd.Timestamp(d).dayofweek == 0 for d in w["labels"])
    assert w["labels"] == ["2023-12-25", "2024-01-01"]
    assert w["values"] == [30.0, 70.0]


def test_line_count_without_y_and_empty_df_after_cleaning() -> None:
    res = load_csv(SALES)
    line_cnt = build_chart(
        res.typed,
        res.types,
        {"type": "line", "x": "tanggal", "agg": "count", "freq": "month"},
    )
    assert line_cnt["y"] is None
    assert sum(v for v in line_cnt["values"] if v is not None) == 6

    only_missing = load_csv(b"a,b\n1,\n2,\n")
    cleaned = apply_cleaning(only_missing.typed, CleaningOptions(missing="drop_rows"), only_missing.types)
    assert cleaned.df.empty
    with pytest.raises(AppError) as e:
        build_chart(cleaned.df, only_missing.types, {"type": "histogram", "x": "a"})
    assert e.value.code == "NO_DATA"


def test_store_thread_safety_50_threads() -> None:
    store = DatasetStore(ttl_seconds=60, max_items=100)

    def worker(idx: int) -> str:
        key = store.put({"idx": idx})
        val = store.get(key)
        assert val == {"idx": idx}
        return key

    with concurrent.futures.ThreadPoolExecutor(max_workers=50) as pool:
        keys = list(pool.map(worker, range(50)))
    assert len(set(keys)) == 50
