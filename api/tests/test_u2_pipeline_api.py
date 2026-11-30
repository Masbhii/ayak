from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from ayak.main import create_app
from ayak.pipeline import MAX_STEPS, new_step, replay
from ayak.store import DatasetStore

FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"


def test_replay_is_deterministic_and_order_sensitive() -> None:
    # Two rows differing ONLY in leading/trailing spaces on 'nama'
    raw = pd.DataFrame({"nama": ["Budi", "  Budi  ", "Siti"], "nilai": ["10", "10", "20"]}).astype("string")
    typed = pd.DataFrame({"nama": ["Budi", "Budi", "Siti"], "nilai": [10.0, 10.0, 20.0]})
    typed["nama"] = typed["nama"].astype("string")
    types = {"nama": "categorical", "nilai": "numeric"}

    # Order A: trim -> drop_duplicates collapses "Budi" and "  Budi  "
    steps_trim_first = [new_step("trim_whitespace", {"columns": "all"}), new_step("drop_duplicates")]
    r1 = replay(raw, typed, types, steps_trim_first)
    r2 = replay(raw, typed, types, steps_trim_first)
    pd.testing.assert_frame_equal(r1.typed, r2.typed)
    assert len(r1.typed) == 2

    # Order B: drop_duplicates -> trim keeps both rows because they differed in whitespace before trim
    steps_dup_first = [new_step("drop_duplicates"), new_step("trim_whitespace", {"columns": "all"})]
    r_dup = replay(raw, typed, types, steps_dup_first)
    assert len(r_dup.typed) == 3


def test_berantakan_e2e_apply_all_suggested_fixes_clears_issues() -> None:
    client = TestClient(create_app())
    raw_bytes = (FIXTURES_DIR / "berantakan.csv").read_bytes()
    truth = json.loads((FIXTURES_DIR / "berantakan.truth.json").read_text(encoding="utf-8"))

    up = client.post("/api/v1/datasets", files={"file": ("berantakan.csv", raw_bytes, "text/csv")})
    assert up.status_code == 201
    ds_id = up.json()["datasetId"]
    assert up.json()["version"] == 1

    # Initial quality matches ground truth
    q0 = client.get(f"/api/v1/datasets/{ds_id}/quality").json()
    assert q0["summary"]["rows"] == truth["totalRows"]
    assert q0["original"]["rows"] == truth["totalRows"]

    # Dry run does NOT mutate state or version
    fixable = [i for i in q0["issues"] if i["fix"] is not None]
    assert len(fixable) >= 7
    dry = client.post(
        f"/api/v1/datasets/{ds_id}/cleaning/steps?dryRun=true",
        json=fixable[0]["fix"],
    )
    assert dry.status_code == 200
    assert dry.json()["dryRun"] is True
    assert dry.json()["version"] == 1
    assert client.get(f"/api/v1/datasets/{ds_id}/cleaning/steps").json()["steps"] == []

    # Apply every suggested fix sequentially until no fixable issues remain
    for _ in range(15):
        q = client.get(f"/api/v1/datasets/{ds_id}/quality").json()
        next_fixable = [i for i in q["issues"] if i["fix"] is not None]
        if not next_fixable:
            break
        res = client.post(
            f"/api/v1/datasets/{ds_id}/cleaning/steps?dryRun=false",
            json=next_fixable[0]["fix"],
        )
        assert res.status_code == 200
        assert res.json()["dryRun"] is False

    q_after = client.get(f"/api/v1/datasets/{ds_id}/quality").json()
    remaining_fixable = [i for i in q_after["issues"] if i["fix"] is not None]
    assert remaining_fixable == []
    # Outliers remain reported (never auto-removed per D19)
    assert any(i["code"] == "outliers" for i in q_after["issues"])

    # Unified date/number columns now have effective types datetime & numeric
    meta_after = client.get(f"/api/v1/datasets/{ds_id}").json()
    col_types = {c["name"]: c["type"] for c in meta_after["columns"]}
    assert col_types["tanggal"] == "datetime"
    assert col_types["harga"] == "numeric"
    assert meta_after["cleaningSteps"] > 0


def test_undo_reset_noop_limits_and_error_codes() -> None:
    now = [100.0]
    store = DatasetStore(ttl_seconds=60, clock=lambda: now[0])
    client = TestClient(create_app(store=store))

    ds_id = client.post("/api/v1/datasets/sample").json()["datasetId"]

    # Undo on empty history -> 409 NOTHING_TO_UNDO
    u0 = client.delete(f"/api/v1/datasets/{ds_id}/cleaning/steps/last")
    assert u0.status_code == 409
    assert u0.json()["error"]["code"] == "NOTHING_TO_UNDO"

    # Unknown fix -> 422 FIX_UNKNOWN
    bad_fix = client.post(f"/api/v1/datasets/{ds_id}/cleaning/steps", json={"fix": "magic_clean"})
    assert bad_fix.status_code == 422
    assert bad_fix.json()["error"]["code"] == "FIX_UNKNOWN"

    # fill_missing(mean) on categorical column -> 422 FIX_NOT_APPLICABLE
    bad_col = client.post(
        f"/api/v1/datasets/{ds_id}/cleaning/steps",
        json={"fix": "fill_missing", "params": {"column": "wilayah", "strategy": "mean"}},
    )
    assert bad_col.status_code == 422
    assert bad_col.json()["error"]["code"] == "FIX_NOT_APPLICABLE"

    # No-op step succeeds with changedCells=0
    noop = client.post(
        f"/api/v1/datasets/{ds_id}/cleaning/steps",
        json={"fix": "drop_empty_columns", "params": {}},
    )
    assert noop.status_code == 200
    assert noop.json()["impact"]["changedCells"] == 0
    assert "Tidak ada yang berubah" in noop.json()["impact"]["message"]

    # Undo removes it
    u1 = client.delete(f"/api/v1/datasets/{ds_id}/cleaning/steps/last")
    assert u1.status_code == 200
    assert u1.json()["steps"] == []

    # Type override compatibility: fill_missing(mean) on numeric, then override to text -> 422
    s_fill = client.post(
        f"/api/v1/datasets/{ds_id}/cleaning/steps",
        json={"fix": "fill_missing", "params": {"column": "jumlah_penjualan", "strategy": "mean"}},
    )
    assert s_fill.status_code == 200
    bad_override = client.put(
        f"/api/v1/datasets/{ds_id}/types",
        json={"overrides": {"jumlah_penjualan": "text"}},
    )
    assert bad_override.status_code == 422
    assert bad_override.json()["error"]["code"] == "FIX_NOT_APPLICABLE"

    # Reset clears steps
    rst = client.delete(f"/api/v1/datasets/{ds_id}/cleaning/steps")
    assert rst.status_code == 200
    assert rst.json()["steps"] == []

    # MAX_STEPS (20) allowed, 21st rejected with TOO_MANY_STEPS
    for _ in range(MAX_STEPS):
        r = client.post(f"/api/v1/datasets/{ds_id}/cleaning/steps", json={"fix": "drop_empty_rows"})
        assert r.status_code == 200
    r21 = client.post(f"/api/v1/datasets/{ds_id}/cleaning/steps", json={"fix": "drop_empty_rows"})
    assert r21.status_code == 422
    assert r21.json()["error"]["code"] == "TOO_MANY_STEPS"

    # Insights response shape & stability
    ins1 = client.get(f"/api/v1/datasets/{ds_id}/insights").json()
    ins2 = client.get(f"/api/v1/datasets/{ds_id}/insights").json()
    assert ins1 == ins2
    assert "computedOn" in ins1 and "version" in ins1

    # Expiry -> 404 DATASET_NOT_FOUND
    now[0] += 120.0
    expired = client.get(f"/api/v1/datasets/{ds_id}/cleaning/steps")
    assert expired.status_code == 404
    assert expired.json()["error"]["code"] == "DATASET_NOT_FOUND"
