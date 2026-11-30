from __future__ import annotations

from fastapi.testclient import TestClient

from ayak.loader import MAX_BYTES, MAX_ROWS
from ayak.main import create_app
from ayak.routes import RateLimiter
from ayak.store import DatasetStore


def _assert_error_envelope(resp, expected_status: int, expected_code: str) -> None:
    assert resp.status_code == expected_status
    body = resp.json()
    assert "error" in body
    err = body["error"]
    assert err["code"] == expected_code
    assert isinstance(err["message"], str) and err["message"]
    raw_text = resp.text.lower()
    assert "traceback" not in raw_text
    assert "c:\\" not in raw_text
    assert "/app/" not in raw_text


def test_happy_path_sample_through_all_endpoints() -> None:
    client = TestClient(create_app())

    health = client.get("/api/v1/health")
    assert health.status_code == 200
    assert health.json() == {"status": "ok", "version": "1.1.0"}
    assert health.headers["x-content-type-options"] == "nosniff"
    assert health.headers["x-frame-options"] == "DENY"
    assert "x-request-id" in health.headers

    # Create sample dataset
    created = client.post("/api/v1/datasets/sample")
    assert created.status_code == 201
    meta = created.json()
    ds_id = meta["datasetId"]
    assert meta["source"] == "sample"
    assert meta["rowsOriginal"] >= 1215
    assert len(meta["preview"]) == 10

    # Get dataset
    fetched = client.get(f"/api/v1/datasets/{ds_id}")
    assert fetched.status_code == 200
    assert fetched.json()["datasetId"] == ds_id

    # Override type to text and back to numeric
    overridden = client.put(
        f"/api/v1/datasets/{ds_id}/types",
        json={"overrides": {"jumlah_penjualan": "text"}},
    )
    assert overridden.status_code == 200
    assert {c["name"]: c["type"] for c in overridden.json()["columns"]}["jumlah_penjualan"] == "text"

    restored = client.put(
        f"/api/v1/datasets/{ds_id}/types",
        json={"overrides": {"jumlah_penjualan": "numeric"}},
    )
    assert restored.status_code == 200
    assert {c["name"]: c["type"] for c in restored.json()["columns"]}["jumlah_penjualan"] == "numeric"

    # Cleaning
    cleaned = client.put(
        f"/api/v1/datasets/{ds_id}/cleaning",
        json={"dropEmptyColumns": False, "dropDuplicates": True, "missing": "drop_rows"},
    )
    assert cleaned.status_code == 200
    clean_body = cleaned.json()
    assert clean_body["after"]["rows"] < clean_body["before"]["rows"]
    assert clean_body["report"]["duplicatesRemoved"] >= 15
    assert clean_body["completenessPct"] == 100.0

    # Summary
    summary = client.get(f"/api/v1/datasets/{ds_id}/summary")
    assert summary.status_code == 200
    s_body = summary.json()
    assert [x["column"] for x in s_body["numeric"]] == ["jumlah_penjualan"]

    # Column values
    vals = client.get(f"/api/v1/datasets/{ds_id}/columns/wilayah/values?limit=10")
    assert vals.status_code == 200
    assert len(vals.json()["values"]) == 5

    # Charts: histogram, bar, line
    hist = client.post(
        f"/api/v1/datasets/{ds_id}/chart",
        json={"type": "histogram", "x": "jumlah_penjualan"},
    )
    assert hist.status_code == 200
    assert hist.json()["type"] == "histogram"
    assert hist.json()["total"] == clean_body["after"]["rows"]

    bar = client.post(
        f"/api/v1/datasets/{ds_id}/chart",
        json={"type": "bar", "x": "produk", "y": "jumlah_penjualan", "agg": "sum", "topN": 5},
    )
    assert bar.status_code == 200
    assert len(bar.json()["labels"]) == 5
    assert bar.json()["hiddenCategories"] == 5

    line = client.post(
        f"/api/v1/datasets/{ds_id}/chart",
        json={"type": "line", "x": "tanggal", "y": "jumlah_penjualan", "agg": "mean", "freq": "month"},
    )
    assert line.status_code == 200
    assert line.json()["freq"] == "month"
    assert len(line.json()["labels"]) > 0

    # Delete
    deleted = client.delete(f"/api/v1/datasets/{ds_id}")
    assert deleted.status_code == 204
    _assert_error_envelope(client.get(f"/api/v1/datasets/{ds_id}"), 404, "DATASET_NOT_FOUND")


def test_uploading_same_file_twice_yields_independent_datasets() -> None:
    client = TestClient(create_app())
    payload = b"a,b\n1,x\n1,x\n2,y\n"
    r1 = client.post("/api/v1/datasets", files={"file": ("data.csv", payload, "text/csv")})
    r2 = client.post("/api/v1/datasets", files={"file": ("data.csv", payload, "text/csv")})
    assert r1.status_code == 201 and r2.status_code == 201
    id1, id2 = r1.json()["datasetId"], r2.json()["datasetId"]
    assert id1 != id2

    client.put(
        f"/api/v1/datasets/{id1}/cleaning",
        json={"dropEmptyColumns": False, "dropDuplicates": True, "missing": "leave"},
    )
    assert client.get(f"/api/v1/datasets/{id1}").json()["view"]["rows"] == 2
    assert client.get(f"/api/v1/datasets/{id2}").json()["view"]["rows"] == 3


def test_upload_and_domain_error_codes() -> None:
    client = TestClient(create_app())

    _assert_error_envelope(
        client.post("/api/v1/datasets", files={"file": ("empty.csv", b"", "text/csv")}),
        422,
        "EMPTY_FILE",
    )
    _assert_error_envelope(
        client.post("/api/v1/datasets", files={"file": ("header.csv", b"a,b\n", "text/csv")}),
        422,
        "NO_DATA_ROWS",
    )
    _assert_error_envelope(
        client.post("/api/v1/datasets", files={"file": ("doc.xlsx", b"abc", "application/octet-stream")}),
        415,
        "NOT_CSV",
    )
    _assert_error_envelope(
        client.post("/api/v1/datasets", files={"file": ("fake.csv", b"\x00\x01\x02bin", "text/csv")}),
        415,
        "NOT_CSV",
    )
    _assert_error_envelope(
        client.post(
            "/api/v1/datasets",
            files={"file": ("big.csv", b"a,b\n" + b"1,2\n" * ((MAX_BYTES // 4) + 10), "text/csv")},
        ),
        413,
        "FILE_TOO_LARGE",
    )
    _assert_error_envelope(
        client.post(
            "/api/v1/datasets",
            files={"file": ("many.csv", b"a\n" + b"1\n" * (MAX_ROWS + 1), "text/csv")},
        ),
        413,
        "TOO_MANY_ROWS",
    )
    _assert_error_envelope(
        client.post("/api/v1/datasets", files={"file": ("ragged.csv", b"a,b\n1,2,3\n", "text/csv")}),
        422,
        "CSV_PARSE_FAILED",
    )

    # Valid upload for chart/filter/validation errors
    res = client.post("/api/v1/datasets", files={"file": ("ok.csv", b"k,v\nA,1\nB,2\n", "text/csv")})
    ds_id = res.json()["datasetId"]

    _assert_error_envelope(
        client.get(f"/api/v1/datasets/{ds_id}/columns/nope/values"),
        404,
        "COLUMN_NOT_FOUND",
    )
    _assert_error_envelope(
        client.post(
            f"/api/v1/datasets/{ds_id}/chart",
            json={"type": "bar", "x": "k", "y": "k", "agg": "sum"},
        ),
        422,
        "COLUMN_TYPE_MISMATCH",
    )
    _assert_error_envelope(
        client.post(
            f"/api/v1/datasets/{ds_id}/chart",
            json={"type": "histogram", "x": "v", "filters": {"categorical": {"k": []}}},
        ),
        422,
        "FILTER_EMPTY_SELECTION",
    )
    _assert_error_envelope(
        client.post(
            f"/api/v1/datasets/{ds_id}/chart",
            json={"type": "histogram", "x": "v", "filters": {"categorical": {"k": ["ZZZ"]}}},
        ),
        422,
        "NO_DATA",
    )
    _assert_error_envelope(
        client.post(
            f"/api/v1/datasets/{ds_id}/chart",
            json={"type": "invalid_kind", "x": "v"},
        ),
        422,
        "INVALID_REQUEST",
    )


def test_cors_allowlist_and_preflight(monkeypatch) -> None:
    monkeypatch.setenv("WEB_ORIGIN", "https://ayak.example")
    client = TestClient(create_app())

    allowed = client.options(
        "/api/v1/datasets",
        headers={
            "Origin": "https://ayak.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert allowed.status_code == 200
    assert allowed.headers.get("access-control-allow-origin") == "https://ayak.example"

    disallowed = client.options(
        "/api/v1/datasets",
        headers={
            "Origin": "https://evil.example",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert "access-control-allow-origin" not in disallowed.headers


def test_rate_limit_and_dataset_expiry() -> None:
    now = [0.0]
    store = DatasetStore(ttl_seconds=30, max_items=20, clock=lambda: now[0])
    limiter = RateLimiter(max_requests=20, window_seconds=3600, clock=lambda: now[0])
    client = TestClient(create_app(store=store, rate_limiter=limiter))

    last_id = ""
    for _ in range(20):
        r = client.post("/api/v1/datasets/sample")
        assert r.status_code == 201
        last_id = r.json()["datasetId"]

    # 21st upload within the hour is rate-limited
    _assert_error_envelope(client.post("/api/v1/datasets/sample"), 429, "RATE_LIMITED")

    # Expiry after TTL
    now[0] = 31.0
    _assert_error_envelope(client.get(f"/api/v1/datasets/{last_id}"), 404, "DATASET_NOT_FOUND")


def test_unhandled_exception_returns_generic_internal_error() -> None:
    app = create_app()

    @app.get("/api/v1/_boom")
    def _boom() -> None:
        raise RuntimeError("secret-internal-path C:\\secret\\file.py")

    client = TestClient(app, raise_server_exceptions=False)
    resp = client.get("/api/v1/_boom")
    _assert_error_envelope(resp, 500, "INTERNAL_ERROR")
    assert "requestId" in resp.json()["error"]["details"]
    assert "secret-internal-path" not in resp.text
