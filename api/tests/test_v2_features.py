from __future__ import annotations

import json

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from ayak import board, chart_data, insights, llm
from ayak.errors import AppError
from ayak.main import create_app


def _sample_df() -> tuple[pd.DataFrame, dict[str, str]]:
    df = pd.DataFrame(
        {
            "kota": ["Jakarta", "Jakarta", "Bandung", "Surabaya", "Jakarta", "Medan"] * 3,
            "kategori": ["A", "B", "A", "B", "A", "C"] * 3,
            "tanggal": pd.to_datetime(
                [
                    "2024-01-05",
                    "2024-01-12",
                    "2024-02-04",
                    "2024-02-18",
                    "2024-03-02",
                    "2024-03-20",
                ]
                * 3
            ),
            "omzet": [100.0, 120.0, 110.0, 130.0, 105.0, 950.0] * 3,
            "biaya": [50.0, 60.0, 55.0, 65.0, 52.0, 470.0] * 3,
        }
    )
    types = {
        "kota": "categorical",
        "kategori": "categorical",
        "tanggal": "datetime",
        "omzet": "numeric",
        "biaya": "numeric",
    }
    return df, types


def test_categorical_exclude_filter_works() -> None:
    df, types = _sample_df()
    spec = chart_data.build_chart(
        df,
        types,
        {
            "type": "bar",
            "x": "kota",
            "y": "omzet",
            "agg": "sum",
            "filters": {"categoricalExclude": {"kota": ["Medan"]}},
        },
    )
    assert "Medan" not in spec["labels"]
    assert spec["rowsUsed"] == 15


def test_generate_insights_returns_factual_items() -> None:
    df, types = _sample_df()
    items = insights.generate_insights(df, types)
    kinds = {item["kind"] for item in items}
    assert "dominant_category" in kinds
    assert "trend" in kinds
    assert "correlation" in kinds
    assert "outliers" in kinds
    for item in items:
        if item["chartRequest"]:
            spec = chart_data.build_chart(df, types, item["chartRequest"])
            assert spec["rowsUsed"] > 0


def test_build_auto_board_with_and_without_filters() -> None:
    df, types = _sample_df()
    full = board.build_auto_board(df, types)
    assert full["rowsUsed"] == 18
    assert len(full["kpis"]) == 4
    assert 3 <= len(full["blocks"]) <= 4

    filtered = board.build_auto_board(df, types, {"categoricalExclude": {"kota": ["Medan"]}})
    assert filtered["rowsUsed"] == 15
    assert all(b["spec"]["rowsUsed"] == 15 for b in filtered["blocks"])


def test_llm_schema_context_contains_no_raw_rows() -> None:
    df, types = _sample_df()
    ctx = llm.build_schema_context(df, types)
    assert ctx["rowCount"] == 18
    assert len(ctx["columns"]) == 5
    serialized = json.dumps(ctx)
    assert "omzet" in serialized
    assert "950.0" in serialized  # max only, not raw row dumps


def test_llm_ask_chart_valid_and_repair_retry() -> None:
    df, types = _sample_df()
    calls = 0

    def fake_complete(_messages: list[dict[str, str]]) -> str:
        nonlocal calls
        calls += 1
        if calls == 1:
            return '{"type": "bar", "x": "kolom_salah", "y": "omzet", "agg": "sum"}'
        return (
            '```json\n{"type": "bar", "x": "kota", "y": "omzet", "agg": "sum", '
            '"note": "Total omzet per kota."}\n```'
        )

    res = llm.ask_chart("Tampilkan omzet per kota", df, types, complete=fake_complete)
    assert calls == 2
    assert res["spec"]["type"] == "bar"
    assert res["spec"]["x"] == "kota"
    assert "Total omzet" in res["note"]


def test_llm_ask_chart_raises_when_unconfigured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    df, types = _sample_df()
    with pytest.raises(AppError) as exc:
        llm.ask_chart("Omzet per kota", df, types)
    assert exc.value.code == "LLM_NOT_CONFIGURED"
    assert exc.value.status == 503


def test_v2_endpoints_via_testclient(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LLM_BASE_URL", raising=False)
    client = TestClient(create_app())

    status_res = client.get("/api/v1/llm/status")
    assert status_res.status_code == 200
    assert status_res.json()["enabled"] is False

    sample = client.post("/api/v1/datasets/sample")
    assert sample.status_code == 201
    ds_id = sample.json()["datasetId"]

    ins = client.get(f"/api/v1/datasets/{ds_id}/insights")
    assert ins.status_code == 200
    assert len(ins.json()["items"]) >= 2

    ab = client.post(f"/api/v1/datasets/{ds_id}/board/auto", json={})
    assert ab.status_code == 200
    body = ab.json()
    assert len(body["kpis"]) >= 1
    assert len(body["blocks"]) >= 2

    exp = client.get(f"/api/v1/datasets/{ds_id}/export")
    assert exp.status_code == 200
    assert "text/csv" in exp.headers["content-type"]
    assert "ayak_sample_penjualan.csv" in exp.headers["content-disposition"]

    ask_unconf = client.post(
        f"/api/v1/datasets/{ds_id}/ask", json={"question": "Total penjualan per wilayah"}
    )
    assert ask_unconf.status_code == 503
    assert ask_unconf.json()["error"]["code"] == "LLM_NOT_CONFIGURED"
