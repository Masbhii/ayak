# Ayak HTTP API (`/api/v1`)

Interactive OpenAPI documentation is served at `/docs` when running the API server.

All JSON request and response bodies use `camelCase`. All errors follow the standard envelope:

```json
{
  "error": {
    "code": "DATASET_NOT_FOUND",
    "message": "Sesi data berakhir. Unggah ulang file Anda.",
    "details": {}
  }
}
```

## Endpoints

| Method & Path | Purpose | Status |
|---|---|---|
| `GET /api/v1/health` | Liveness check | `200` |
| `POST /api/v1/datasets` | Upload a CSV (`multipart/form-data`, field `file`, max 10 MB / 100,000 rows, rate limit 20/hour/IP) | `201` |
| `POST /api/v1/datasets/sample` | Load the bundled sample dataset (`sample_penjualan.csv`) | `201` |
| `GET /api/v1/datasets/{id}` | Get current metadata and 10-row preview of the cleaned view | `200` |
| `PUT /api/v1/datasets/{id}/types` | Override column types (`overrides`) and/or date order (`dayFirst`) from raw strings | `200` |
| `PUT /api/v1/datasets/{id}/cleaning` | Update opt-in cleaning options and return before/after impact report | `200` |
| `GET /api/v1/datasets/{id}/summary` | Get adaptive summary statistics for numeric, categorical/text, and datetime columns | `200` |
| `GET /api/v1/datasets/{id}/columns/{name}/values?limit=200` | Get distinct top values (categorical/text) or min/max range (numeric/datetime) for filters | `200` |
| `POST /api/v1/datasets/{id}/chart` | Build a `ChartSpec` (`histogram`, `bar`, or `line`) with optional filters | `200` |
| `DELETE /api/v1/datasets/{id}` | Discard dataset session immediately | `204` |

## `curl` Walk-Through (verified against `uvicorn`)

```bash
# 1. Health check
curl -s http://localhost:8000/api/v1/health
# {"status":"ok","version":"1.0.0"}

# 2. Load bundled sample dataset
curl -s -X POST http://localhost:8000/api/v1/datasets/sample
# 201 -> {"datasetId":"770d20c5b1a14bf5938a181f0b71b0ac","source":"sample","filename":"sample_penjualan.csv","encoding":"utf-8","delimiter":",","rowsOriginal":1215,...}

# 3. Apply opt-in cleaning
curl -s -X PUT http://localhost:8000/api/v1/datasets/770d20c5b1a14bf5938a181f0b71b0ac/cleaning \
  -H "Content-Type: application/json" \
  -d '{"dropEmptyColumns":false,"dropDuplicates":true,"missing":"drop_rows"}'
# {"before":{"rows":1215,"columns":4},"after":{"rows":1168,"columns":4},"report":{"emptyColumnsRemoved":0,"duplicatesRemoved":17,"rowsDroppedForMissing":30,"cellsFilled":0},"completenessPct":100.0}

# 4. Build bar chart spec
curl -s -X POST http://localhost:8000/api/v1/datasets/770d20c5b1a14bf5938a181f0b71b0ac/chart \
  -H "Content-Type: application/json" \
  -d '{"type":"bar","x":"wilayah","y":"jumlah_penjualan","agg":"sum","topN":5}'
# {"type":"bar","x":"wilayah","rowsUsed":1168,"y":"jumlah_penjualan","agg":"sum","labels":["Jakarta","Bandung","Surabaya","Medan","Makassar"],"values":[351701412.0,281158591.0,165699332.0,144840647.0,116264277.0],"hiddenCategories":0}

# 5. Delete session
curl -i -X DELETE http://localhost:8000/api/v1/datasets/770d20c5b1a14bf5938a181f0b71b0ac
# 204 No Content
```

## Error Codes

| Code | HTTP Status | Meaning |
|---|---|---|
| `EMPTY_FILE` | `422` | Uploaded file has no content |
| `NO_DATA_ROWS` | `422` | CSV has a header row only |
| `NOT_CSV` | `415` | Unsupported file extension/MIME type or binary content |
| `FILE_TOO_LARGE` | `413` | File exceeds 10 MB |
| `TOO_MANY_ROWS` | `413` | File exceeds 100,000 rows |
| `ENCODING_UNSUPPORTED` | `422` | File bytes could not be decoded |
| `CSV_PARSE_FAILED` | `422` | Ragged rows or invalid CSV quoting |
| `DATASET_NOT_FOUND` | `404` | Dataset ID unknown or expired (30 min idle TTL) |
| `COLUMN_NOT_FOUND` | `404` / `422` | Requested column does not exist in dataset |
| `COLUMN_TYPE_MISMATCH` | `422` | Column type incompatible with requested chart axis or filter |
| `FILTER_EMPTY_SELECTION` | `422` | Categorical filter provided with an empty value list |
| `NO_DATA` | `422` | Filtered or cleaned dataset has 0 rows |
| `INVALID_REQUEST` | `422` | Schema or parameter validation failed |
| `RATE_LIMITED` | `429` | More than 20 dataset creations per IP within 1 hour |
| `INTERNAL_ERROR` | `500` | Unexpected server error (includes `requestId` in `details`) |
