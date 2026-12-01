"""Update 1.3 regression, boundary, and parity tests (R14–R19).

Verifies:
- R14: mixed-unit short card note, no tautological top_category on currency or <=2 values,
  top-3 clause only for >=4 categories, boundary % formatting ("lebih dari 99,9%", "kurang dari 0,1%").
- R15: median-based trend resistant to spikes (clean trend kept; flat + 3 spikes suppressed).
- R16: time column detection (HH:MM / HH:MM:SS), never id_like, summarize.time stats,
  opt-in combine_date_time with dryRun & undo.
- R17: scientific notation (4.096e-05, 1e5, 1E+3) parsed cleanly; "abc" still fails;
  small non-zero numbers (<0.01) formatted with up to 4 significant digits.
- R18: duplicate_ids info issue on ID columns with repeated IDs; absent when all IDs unique.
- R19: constant wording when missing exists, column-level units ("kolom"), merged missing+constant card.
- Gate 2 parity: padded-footer vs ragged-footer transaction CSV produce identical meta, quality, insights.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
from fastapi.testclient import TestClient

from ayak.analyzer import column_roles, summarize
from ayak.explain import fmt_id, fmt_pct_id
from ayak.insights import insights
from ayak.loader import load_csv, parse_number
from ayak.main import app
from ayak.quality import quality_report

FIXTURES = Path(__file__).parent / "fixtures"


def test_r14_unit_banner_top_category_guards_and_boundary_percent() -> None:
    assert fmt_pct_id(99.997) == "lebih dari 99,9%"
    assert fmt_pct_id(0.0027) == "kurang dari 0,1%"
    assert fmt_pct_id(100.0) == "100%"
    assert fmt_pct_id(63.6) == "63,6%"

    # transaksi.csv: currency is the unit column -> must NOT produce top_category on currency
    loaded = load_csv((FIXTURES / "transaksi.csv").read_bytes())
    ins = insights(loaded.typed, loaded.types)
    assert not any(i["kind"] == "top_category" and i["column"] == "currency" for i in ins)
    # Cards that aggregate across mixed units use concise shortNote, not the long multi-sentence banner
    for item in ins:
        if item["kind"] in ("trend", "top_category") and item.get("unitNote"):
            assert item["unitNote"].startswith("Menggabungkan ")
            assert "mungkin tidak bermakna" not in item["detail"]

    # Category with 5 distinct values STILL includes "tiga teratas mencapai", while 3 values does NOT
    df5 = pd.DataFrame(
        {
            "kat": ["A"] * 20 + ["B"] * 10 + ["C"] * 5 + ["D"] * 3 + ["E"] * 2,
            "nilai": [100.5 + (i % 7) * 12.3 for i in range(40)],
        }
    )
    ins5 = insights(df5, {"kat": "categorical", "nilai": "numeric"})
    tc5 = next(i for i in ins5 if i["kind"] == "top_category")
    assert "tiga teratas mencapai" in tc5["detail"]

    df3 = pd.DataFrame(
        {
            "kat": ["A"] * 20 + ["B"] * 10 + ["C"] * 5,
            "nilai": [100.5 + (i % 7) * 12.3 for i in range(35)],
        }
    )
    ins3 = insights(df3, {"kat": "categorical", "nilai": "numeric"})
    tc3 = next(i for i in ins3 if i["kind"] == "top_category")
    assert "tiga teratas mencapai" not in tc3["detail"]

    # Category with <=2 distinct values does NOT produce top_category
    df2 = pd.DataFrame({"kat": ["A"] * 30 + ["B"] * 5, "nilai": [100.5 + (i % 7) * 12.3 for i in range(35)]})
    ins2 = insights(df2, {"kat": "categorical", "nilai": "numeric"})
    assert not any(i["kind"] == "top_category" for i in ins2)


def test_r15_median_trend_resists_spikes_and_keeps_clean_slope() -> None:
    dates = pd.date_range("2023-01-01", periods=12, freq="MS")

    # 1. Clean slope -> trend emitted with median stat
    clean_df = pd.DataFrame(
        {
            "tanggal": dates,
            "omzet": [100.0, 110.0, 120.0, 130.0, 140.0, 150.0, 180.0, 200.0, 220.0, 240.0, 260.0, 280.0],
        }
    )
    ins_clean = insights(clean_df, {"tanggal": "datetime", "omzet": "numeric"})
    tr = next(i for i in ins_clean if i["kind"] == "trend" and i["column"] == "omzet")
    assert tr["evidence"]["stat"] == "median"
    assert "Median" in tr["detail"]

    # 2. Flat series (5 rows/month = 100.0) with 3 huge spikes in early months -> NO trend
    rows = []
    for m_idx, dt in enumerate(dates):
        for r in range(5):
            val = 100_000.0 if (m_idx < 3 and r == 0) else 100.0
            rows.append({"tanggal": dt, "quantity": val})
    flat_spike_df = pd.DataFrame(rows)
    ins_spike = insights(flat_spike_df, {"tanggal": "datetime", "quantity": "numeric"})
    assert not any(i["kind"] == "trend" and i["column"] == "quantity" for i in ins_spike)


def test_r16_time_column_not_id_and_combine_date_time_opt_in_undo() -> None:
    loaded = load_csv((FIXTURES / "transaksi.csv").read_bytes())
    assert loaded.types["order_time"] == "time"
    roles = column_roles(loaded.typed, loaded.types)
    assert roles["order_time"] != "id"

    q = quality_report(loaded.raw, loaded.typed, loaded.types)
    assert "order_time" not in q["idLikeColumns"]
    assert not any(i["code"] == "id_like" and i["column"] == "order_time" for i in q["issues"])
    sep_dt = [i for i in q["issues"] if i["code"] == "separate_date_time"]
    assert len(sep_dt) == 1
    assert sep_dt[0]["fix"]["fix"] == "combine_date_time"

    summ = summarize(loaded.typed, loaded.types)
    t_row = next(r for r in summ["time"] if r["column"] == "order_time")
    assert t_row["min"] is not None
    assert t_row["max"] is not None
    assert t_row["topHour"] is not None

    # API dryRun does not mutate; apply creates datetime col; undo removes it
    client = TestClient(app)
    up = client.post(
        "/api/v1/datasets",
        files={"file": ("transaksi.csv", (FIXTURES / "transaksi.csv").read_bytes(), "text/csv")},
    )
    assert up.status_code == 201
    ds_id = up.json()["datasetId"]
    cols_before = up.json()["view"]["columns"]

    params = sep_dt[0]["fix"]["params"]
    dry = client.post(
        f"/api/v1/datasets/{ds_id}/cleaning/steps?dryRun=true",
        json={"fix": "combine_date_time", "params": params},
    )
    assert dry.status_code == 200
    assert dry.json()["impact"]["columnsAfter"] == cols_before + 1
    assert client.get(f"/api/v1/datasets/{ds_id}").json()["view"]["columns"] == cols_before

    applied = client.post(
        f"/api/v1/datasets/{ds_id}/cleaning/steps",
        json={"fix": "combine_date_time", "params": params},
    )
    assert applied.status_code == 200
    meta_after = client.get(f"/api/v1/datasets/{ds_id}").json()
    assert meta_after["view"]["columns"] == cols_before + 1
    new_col = next(c for c in meta_after["columns"] if c["name"] == params["targetColumn"])
    assert new_col["type"] == "datetime"

    undone = client.delete(f"/api/v1/datasets/{ds_id}/cleaning/steps/last")
    assert undone.status_code == 200
    assert client.get(f"/api/v1/datasets/{ds_id}").json()["view"]["columns"] == cols_before


def test_r17_scientific_notation_and_small_number_formatting() -> None:
    assert parse_number("4.096e-05", ".") == 4.096e-5
    assert parse_number("1e5", ".") == 100_000.0
    assert parse_number("1E+3", ".") == 1000.0
    assert parse_number("-2.5e3", ".") == -2500.0
    assert parse_number("abc", ".") is None

    assert fmt_id(4.096e-5) == "0,00004096"
    assert fmt_id(0.0005) == "0,0005"
    assert fmt_id(12000) == "12.000"

    # CSV containing 4.096e-05 parses cleanly as numeric with 0 coerced values
    csv_text = "qty\n" + "\n".join(["0.5"] * 20 + ["4.096e-05", "1e5", "1E+3"]) + "\n"
    res = load_csv(csv_text.encode("utf-8"))
    assert res.types["qty"] == "numeric"
    assert not any(w["code"] == "VALUES_COERCED" for w in res.warnings)
    assert abs(float(res.typed["qty"].min()) - 4.096e-5) < 1e-12


def test_r18_duplicate_ids_and_r19_units_and_merged_cards() -> None:
    # 1. transaksi.csv has shared order_number IDs -> duplicate_ids reported without exposing ID in message
    loaded = load_csv((FIXTURES / "transaksi.csv").read_bytes())
    q = quality_report(loaded.raw, loaded.typed, loaded.types)
    dup_id_iss = [i for i in q["issues"] if i["code"] == "duplicate_ids" and i["column"] == "order_number"]
    assert len(dup_id_iss) == 1
    assert dup_id_iss[0]["fix"] is None
    assert "muncul lebih dari sekali" in dup_id_iss[0]["message"]

    # 2. Unique ID column -> NO duplicate_ids issue
    df_uniq = pd.DataFrame({"order_id": [10000 + i for i in range(40)], "val": np.linspace(1, 40, 40)})
    q_uniq = quality_report(df_uniq.astype("string"), df_uniq, {"order_id": "numeric", "val": "numeric"})
    assert not any(i["code"] == "duplicate_ids" for i in q_uniq["issues"])

    # 3. R19: high_dispersion uses unit='kolom', count=1 (never 442 baris)
    hd = [i for i in q["issues"] if i["code"] == "high_dispersion"]
    assert len(hd) >= 1
    for item in hd:
        assert item["unit"] == "kolom"
        assert item["count"] == 1

    # 4. R19: order_type (constant 'MARKET' + 41.2% missing) merged into ONE card, not two
    ot_issues = [i for i in q["issues"] if i["column"] == "order_type"]
    assert len(ot_issues) == 1
    assert ot_issues[0]["code"] == "missing"
    assert "semua baris yang terisi" in ot_issues[0]["message"]
    assert ot_issues[0]["details"]["mergedCodes"] == ["missing", "constant"]


def test_gate2_parity_padded_vs_ragged_footer_transaction_csv() -> None:
    padded_bytes = (FIXTURES / "transaksi.csv").read_bytes()
    lines = padded_bytes.decode("utf-8").splitlines()
    ragged_bytes = (
        "\n".join(
            lines[:-3]
            + [
                "",
                '"Catatan: dokumen ini dibuat otomatis dan merupakan data contoh."',
                '"Halaman 1 dari 1"',
            ]
        )
        + "\n"
    ).encode("utf-8")

    client = TestClient(app)
    up1 = client.post("/api/v1/datasets", files={"file": ("padded.csv", padded_bytes, "text/csv")})
    up2 = client.post("/api/v1/datasets", files={"file": ("ragged.csv", ragged_bytes, "text/csv")})
    assert up1.status_code == 201 and up2.status_code == 201
    m1, m2 = up1.json(), up2.json()
    id1, id2 = m1["datasetId"], m2["datasetId"]

    # Compare meta (excluding datasetId & filename)
    for key in ("encoding", "delimiter", "rowsOriginal", "columns", "completenessPct", "warnings", "view"):
        assert m1[key] == m2[key], f"Meta mismatch on {key}"

    q1 = client.get(f"/api/v1/datasets/{id1}/quality").json()
    q2 = client.get(f"/api/v1/datasets/{id2}/quality").json()
    assert q1 == q2

    i1 = client.get(f"/api/v1/datasets/{id1}/insights").json()
    i2 = client.get(f"/api/v1/datasets/{id2}/insights").json()
    assert i1 == i2
