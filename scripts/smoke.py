#!/usr/bin/env python3
"""Live API smoke test for Ayak.

Exercises:
  1. GET  /api/v1/health
  2. POST /api/v1/datasets/sample
  3. PUT  /api/v1/datasets/{id}/cleaning
  4. GET  /api/v1/datasets/{id}/summary
  5. POST /api/v1/datasets/{id}/chart (histogram, bar, line)
  6. DELETE /api/v1/datasets/{id}

Usage:
  python scripts/smoke.py http://127.0.0.1:8000
  python scripts/smoke.py https://your-api.onrender.com --origin https://your-app.vercel.app
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from typing import Any


def request_json(
    url: str,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    origin: str | None = None,
    timeout: float = 30.0,
) -> tuple[int, dict[str, str], Any]:
    headers: dict[str, str] = {"Accept": "application/json"}
    data: bytes | None = None
    if body is not None:
        headers["Content-Type"] = "application/json"
        data = json.dumps(body).encode("utf-8")
    if origin:
        headers["Origin"] = origin
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            hdrs = {k.lower(): v for k, v in resp.headers.items()}
            return resp.status, hdrs, json.loads(raw) if raw else None
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"{method} {url} -> HTTP {e.code}: {raw[:300]}") from e


def main() -> int:
    parser = argparse.ArgumentParser(description="Run end-to-end smoke checks against an Ayak API.")
    parser.add_argument("base_url", help="API base URL, e.g. http://127.0.0.1:8000")
    parser.add_argument("--origin", default=None, help="Optional Origin header to verify CORS allowlist")
    args = parser.parse_args()

    base = args.base_url.rstrip("/")
    api = f"{base}/api/v1"
    t_start = time.perf_counter()

    # 1. Health
    status, hdrs, health = request_json(f"{api}/health", origin=args.origin)
    assert status == 200 and health.get("status") == "ok", f"Unexpected health: {health}"
    if args.origin:
        acao = hdrs.get("access-control-allow-origin")
        assert acao == args.origin, f"CORS mismatch: expected {args.origin}, got {acao}"
    print(f"[PASS] GET /health -> {health}")

    # 2. Sample dataset
    status, _, meta = request_json(f"{api}/datasets/sample", method="POST", origin=args.origin)
    assert status == 201 and meta.get("datasetId"), f"Unexpected sample meta: {meta}"
    ds_id = meta["datasetId"]
    print(
        f"[PASS] POST /datasets/sample -> id={ds_id[:8]}... "
        f"rows={meta['rowsOriginal']} cols={len(meta['columns'])}"
    )

    try:
        # 3. Cleaning
        status, _, clean = request_json(
            f"{api}/datasets/{ds_id}/cleaning",
            method="PUT",
            body={"dropEmptyColumns": False, "dropDuplicates": True, "missing": "leave"},
            origin=args.origin,
        )
        assert status == 200 and clean["after"]["rows"] < clean["before"]["rows"]
        print(
            f"[PASS] PUT /cleaning -> {clean['before']['rows']} -> {clean['after']['rows']} rows "
            f"(duplicatesRemoved={clean['report']['duplicatesRemoved']})"
        )

        # 4. Summary
        status, _, summary = request_json(f"{api}/datasets/{ds_id}/summary", origin=args.origin)
        assert status == 200 and summary["numeric"] and summary["categorical"] and summary["datetime"]
        print(
            f"[PASS] GET /summary -> numeric={len(summary['numeric'])} "
            f"categorical={len(summary['categorical'])} datetime={len(summary['datetime'])}"
        )

        num_col = summary["numeric"][0]["column"]
        cat_col = summary["categorical"][0]["column"]
        dt_col = summary["datetime"][0]["column"]

        # 5. Three charts: histogram, bar, line
        status, _, hist = request_json(
            f"{api}/datasets/{ds_id}/chart",
            method="POST",
            body={"type": "histogram", "x": num_col},
            origin=args.origin,
        )
        assert status == 200 and hist["type"] == "histogram" and len(hist["bins"]) > 0
        print(f"[PASS] POST /chart (histogram) -> bins={len(hist['bins'])} rowsUsed={hist['rowsUsed']}")

        status, _, bar = request_json(
            f"{api}/datasets/{ds_id}/chart",
            method="POST",
            body={"type": "bar", "x": cat_col, "y": num_col, "agg": "sum", "topN": 10},
            origin=args.origin,
        )
        assert status == 200 and bar["type"] == "bar" and len(bar["labels"]) > 0
        print(f"[PASS] POST /chart (bar) -> labels={len(bar['labels'])} rowsUsed={bar['rowsUsed']}")

        status, _, line = request_json(
            f"{api}/datasets/{ds_id}/chart",
            method="POST",
            body={"type": "line", "x": dt_col, "y": num_col, "agg": "sum", "freq": "month"},
            origin=args.origin,
        )
        assert status == 200 and line["type"] == "line" and len(line["labels"]) > 0
        print(f"[PASS] POST /chart (line) -> points={len(line['labels'])} rowsUsed={line['rowsUsed']}")
    finally:
        # 6. Cleanup
        status, _, _ = request_json(f"{api}/datasets/{ds_id}", method="DELETE", origin=args.origin)
        assert status == 204
        print(f"[PASS] DELETE /datasets/{ds_id[:8]}... -> 204")

    elapsed = time.perf_counter() - t_start
    print(f"All smoke checks passed in {elapsed:.2f}s.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
