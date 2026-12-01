# Ayak — Quality Assurance Report

## 1. Performance & Bundle Measurements

### API (100,000 rows x 15 columns, 9,031,160 bytes CSV)
Measured locally on Python 3.12 / pandas 3.1.1 (Dell E7280 laptop CPU):
- `load_csv` (decode + sniff + rectangular check + type inference): **4.459 s** (reduced from 22.072 s via vectorized integer/plain-float fast-paths, `startswith` leading-zero filter, and mathematically exact 95%-threshold prefix probes in `try_numeric` and `try_datetime`; note: slightly above the ~3 s target on this local dual-core laptop, dominated by pandas `str.strip` + `na_mask` + `csv.reader` rectangular check across 1.5M cells).
- `summarize` (15 columns): **0.340 s** (budget: < 0.5 s).
- `build_chart` (`bar`, 100k rows): **0.032 s** (budget: < 0.5 s).
- `build_chart` (`histogram`, 100k rows): **0.011 s** (budget: < 0.5 s).
- `build_chart` (`line`, monthly, 100k rows): **0.050 s** (budget: < 0.5 s).

### Web (`next build`, Next.js 16.4.6 Turbopack production bundle)
- **First-load JS for `/`** (all `<script>` chunks referenced in rendered `index.html`): **216.5 kB gzip** (679.9 kB raw) — within the **<= 250 kB gzip** budget (reduced from 269.1 kB gzip by lazy-loading steps 2–5 with `next/dynamic` and scoping `MotionConfig` to `FluidTabs`).
- **Lazy Plotly chunk** (`plotly.js-basic-dist-min`, loaded via `next/dynamic` `ssr: false` only on step 5): **371.6 kB gzip** (excluded from first load).

## 2. Test Matrix (Appendix K)

| # | Scenario | Expected | Observed | Status |
|---|---|---|---|---|
| 1 | UTF-8 with BOM | Loads; first column has no BOM artifact | Verified via `test_loader.py::test_utf8_bom_has_no_artifact_in_header` | PASS |
| 2 | Latin-1 with accents (`José`, `São Paulo`) | Loads; accents intact | Verified via `test_loader.py::test_latin1_file_is_decoded_not_crashed` and live UI upload (`hasJose=true`, `hasSao=true`) | PASS |
| 3 | Semicolon-delimited, decimal comma | Delimiter `;` detected; numbers numeric | Verified via `test_loader.py::test_semicolon_delimiter_defaults_to_decimal_comma` and live UI upload (`hasSemicolon=true`) | PASS |
| 4 | Indonesian dates `15/01/2024` (some days > 12) | Datetime, no ambiguity warning | Verified via `test_loader.py::test_indonesian_dates_day_first_without_warning_when_unambiguous` | PASS |
| 5 | Ambiguous dates (all <= 12) + `dayFirst: false` switch | Day-first + `DATE_FORMAT_AMBIGUOUS`; switch flips to month-first | Verified via `test_loader.py`, `test_api.py`, and live UI click on "Baca sebagai bulan/hari" (`shown=true`, `clearedAfterFlip=true`) | PASS |
| 6 | European numbers `1.234,56` and `Rp 1.250.000` | Numeric, exact values | Verified via `test_loader.py::test_european_number_format`, `test_infer_decimal_and_parse_number_edges`, and live UI upload | PASS |
| 7 | Leading-zero IDs (`00123`) | Stays text/categorical | Verified via `test_loader.py::test_leading_zero_ids_stay_text` | PASS |
| 8 | Single column | Loads; histogram works; bar/line disabled with reason | Verified via `test_loader.py::test_single_column_file` and `ChartExplorer.test.tsx` | PASS |
| 9 | 1,000+ rows (bundled sample 1,215 rows) | All 5 steps fast and accurate | Verified via `test_sample.py`, `test_api.py`, and Playwright `e2e/smoke.spec.ts` | PASS |
| 10 | 100,000 rows (15 cols) | Loads, summarizes, and charts cleanly | Benchmarked locally: `load=4.459s`, `summarize=0.340s`, `bar=0.032s`, `hist=0.011s`, `line=0.050s` (see §1) | PASS |
| 11 | 100,001 rows | `413 TOO_MANY_ROWS`, friendly message, no partial load | Verified via `test_api.py::test_upload_and_domain_error_codes` | PASS |
| 12 | > 10 MB file | `413 FILE_TOO_LARGE` before parsing | Verified via `test_loader.py::test_oversized_file_rejected_before_parsing`, `test_api.py`, and `UploadZone.test.tsx` | PASS |
| 13 | Many missing values + `fill_mean` / `drop_rows` | Warnings sensible; numeric-only fill; impact accurate | Verified via `test_cleaner_analyzer.py` (`test_fill_mean_only_touches_missing_numeric_cells`, `test_drop_rows_reports_impact`) | PASS |
| 14 | All-missing column | `EMPTY_COLUMN` warning; drop removes it | Verified via `test_loader.py::test_all_empty_column_is_flagged` and `test_cleaner_analyzer.py` | PASS |
| 15 | Duplicate headers | `_2` suffix + original names shown | Verified via `test_loader.py::test_duplicate_headers_get_unique_normalized_names` | PASS |
| 16 | Ragged rows | `422 CSV_PARSE_FAILED` with offending record numbers | Verified via `test_loader.py::test_bad_files_raise_friendly_errors` | PASS |
| 17 | Header-only / empty / whitespace | `NO_DATA_ROWS` / `EMPTY_FILE` | Verified via `test_loader.py::test_bad_files_raise_friendly_errors` | PASS |
| 18 | Binary file renamed `.csv` | `415 NOT_CSV` | Verified via `test_loader.py::test_bad_files_raise_friendly_errors` and `test_api.py` | PASS |
| 19 | 60 columns, long names, long category labels | No horizontal page scroll; layout holds | Verified via `test_loader.py::test_wide_file_60_columns` and live Chrome check (`scrollWidth=1440`, `innerWidth=1440`, `overflows=false`) | PASS |
| 20 | Server restart mid-session | `404 DATASET_NOT_FOUND` -> banner -> one-click re-upload | Verified via `test_api.py::test_rate_limit_and_dataset_expiry` and `api.test.ts` | PASS |
| 21 | Reduced motion on (`prefers-reduced-motion: reduce`) | No animations; all content visible | Verified via `motion.test.tsx` and live Chrome (`h1="Ayak"`, `opacity=1`) | PASS |
| 22 | Keyboard-only flow + axe WCAG 2.1 AA | Zero serious/critical axe issues; focus moves on step change | Verified via headless Chrome + `axe-core@4.14.1` (0 violations across all 10 views; focus lands on `#heading-periksa`, `#heading-bersihkan`, `#heading-ringkasan`, `#heading-grafik`; Tab + Enter reaches sample button) | PASS |

## 3. Accessibility Audit (`axe-core@4.14.1`, WCAG 2.1 AA)

Executed in headless Chrome (`1440x900`) against the running Next.js production server + FastAPI backend across every step in both light and dark modes:

| Step | Light Theme Violations | Dark Theme Violations | Focus Target Verified |
|---|---|---|---|
| 1. Berkas | 0 (0 serious/critical) | 0 (0 serious/critical) | Initial document load |
| 2. Periksa | 0 (0 serious/critical) | 0 (0 serious/critical) | `#heading-periksa` |
| 3. Bersihkan | 0 (0 serious/critical) | 0 (0 serious/critical) | `#heading-bersihkan` |
| 4. Ringkasan | 0 (0 serious/critical) | 0 (0 serious/critical) | `#heading-ringkasan` |
| 5. Grafik | 0 (0 serious/critical) | 0 (0 serious/critical) | `#heading-grafik` |

Console errors during full run: **0**. Uncaught page errors: **0**.

## 4. Edge-Case Checklist (Appendix L)

- [x] No traceback or file path ever reaches the browser (`test_api.py::_assert_error_envelope`, `test_loader.py::test_fuzz_200_random_inputs_never_escape_with_traceback`).
- [x] Original DataFrame never mutated (`test_cleaner_analyzer.py::test_cleaning_never_mutates_the_original`); "Kembalikan ke data asli" resets to default options.
- [x] Number parsing is column-level; odd cells become missing and emit `VALUES_COERCED`.
- [x] Type override re-parses from `raw` string DataFrame (`test_loader.py::test_reinfer_override_to_text_and_back_preserves_raw_strings`).
- [x] No hard-coded domain column names outside `scripts/make_sample.py`, `sample.py`, and test fixtures.
- [x] Filters only narrow scope; invalid column/type combinations return stable error codes (`COLUMN_TYPE_MISMATCH`, `FILTER_EMPTY_SELECTION`, `NO_DATA`).
- [x] Empty selection filter, zero-row result, one-row result, constant-value histogram all handled cleanly (`test_cleaner_analyzer.py`).
- [x] Weekly aggregation starts Monday (`W-SUN` floored to Monday); month labels are first-of-month; date filter end is inclusive.
- [x] CORS restricted to `WEB_ORIGIN`; rate limit `429 RATE_LIMITED` after 20 uploads/hour; streaming upload cap enforces `MAX_BYTES + 1` while reading.
- [x] Expired session (`404 DATASET_NOT_FOUND`) triggers `SessionExpiredBanner` from every step.
- [x] `useAnimeScope` reverts anime.js scopes on cleanup; React Strict Mode causes no leaks.
- [x] Charts re-theme seamlessly on light/dark toggle without page reload (verified visually in `05-grafik-light.png` vs `05-grafik-dark.png`).

## 5. Anti-Slop Review & Screenshots (Appendix M)

Screenshots captured at `1440x900` in both light and dark modes under `docs/screenshots/`:
- `01-berkas-light.png` / `01-berkas-dark.png`
- `02-periksa-light.png` / `02-periksa-dark.png`
- `03-bersihkan-light.png` / `03-bersihkan-dark.png`
- `04-ringkasan-light.png` / `04-ringkasan-dark.png`
- `05-grafik-light.png` / `05-grafik-dark.png`

Checklist verification:
- [x] No purple/pink/violet/indigo/blue gradients (`Select-String` across `web/src/` returns 0 matches).
- [x] No glassmorphism/blur cards, neon glows, emoji icons, centered 3-card SaaS hero, hype copy, lorem ipsum, `rounded-2xl`, heavy drop shadows, or looping decorative animations.
- [x] Ledger look preserved in both themes: warm paper (`#F4F0E6` / `#15140F`), hairline `--rule` borders, Newsreader serif display headings, IBM Plex Mono tabular numerals (`.num`), single accent (`#1E6B57` / `#6FC0A7`), native `color-scheme` matched in dark mode.
- [x] Real data numbers in every state (`1.215` rows -> `1.198` after deduplicating 17 rows, `Rp`-scale sales sums, 99% completeness).
- [x] Concrete Bahasa Indonesia copy from Appendix H; visible focus rings; accessible `<figure>` + `<figcaption>` and table toggle on charts.

## 6. Automated Test Summary

- **API (`uv run pytest -q`):** 58 passed (unit, fuzz 200 inputs, cleaner/analyzer/store thread-safety, sample dataset, FastAPI integration).
- **Web unit/component (`pnpm test`):** 8 files, 15 passed (`UploadZone`, `ImpactBar`, `ChartExplorer`, `ErrorNotice`, `motion`, `api`, `figure`, `smoke`).
- **Web E2E (`pnpm test:e2e`):** 1 passed (`e2e/smoke.spec.ts`: load sample -> apply deduplication -> verify summary tables -> render histogram, bar, line charts -> toggle accessible table).

## 7. API Smoke Script Verification (`scripts/smoke.py`)

Verified locally against `uvicorn ayak.main:app --host 127.0.0.1 --port 8000` with CORS origin `http://localhost:3000` (production run pending Render/Vercel deploy):

```text
[PASS] GET /health -> {'status': 'ok', 'version': '1.0.0'}
[PASS] POST /datasets/sample -> id=a101b99c... rows=1215 cols=4
[PASS] PUT /cleaning -> 1215 -> 1198 rows (duplicatesRemoved=17)
[PASS] GET /summary -> numeric=1 categorical=2 datetime=1
[PASS] POST /chart (histogram) -> bins=29 rowsUsed=1198
[PASS] POST /chart (bar) -> labels=10 rowsUsed=1198
[PASS] POST /chart (line) -> points=24 rowsUsed=1198
[PASS] DELETE /datasets/a101b99c... -> 204
All smoke checks passed in 0.35s.
```

## 8. Update 1 (U1–U5): Ground-Truth Detection, 100k x 30 Benchmarks & Accessibility

### a. Ground-Truth Match (`berantakan.csv` vs `berantakan.truth.json`)
Verified in `api/tests/test_u1_quality_insights.py::test_berantakan_fixture_matches_ground_truth_exactly` (**10/10 defect classes exact match**):

| Defect Class | `truth.json` | Observed | Status |
|---|---|---|---|
| Exact duplicates (`duplicates`) | 37 | 37 | EXACT |
| Completely empty rows (`empty_rows`) | 3 | 3 | EXACT |
| Completely empty column (`empty_columns`) | `catatan_kosong` | `catatan_kosong` | EXACT |
| Whitespace (`nama` / `kota`) | 12 / 10 | 12 / 10 | EXACT |
| Case variants (`kota`) | 1 group, 50 rows (`25/15/10`) | 1 group, 50 rows (`25/15/10`) | EXACT |
| Mixed date formats (`tanggal`) | 60 minority rows | 60 | EXACT |
| Mixed number formats (`harga`) | 60 minority rows | 60 | EXACT |
| Outliers 1.5xIQR (`skor`, report-only) | 5 | 5 (`fix: null`) | EXACT |
| Constant column (`mata_uang`) | `mata_uang` | `mata_uang` | EXACT |
| ID-like column (`kode_transaksi`) | `kode_transaksi` | `kode_transaksi` | EXACT |

- **False positives on `bersih.csv`:** 0 `warning`/`problem` issues (`test_zero_false_positives_on_bersih_and_sample`).
- **False positives on `sample_penjualan.csv`:** 0 false `warning`/`problem` issues (only the real intentionally injected `duplicates` is flagged).
- **E2E fix verification (`test_u2_pipeline_api.py`):** Applying every suggested fix on `berantakan.csv` eliminates all fixable issues in `GET /quality`, leaves `outliers` report-only, and promotes `tanggal` -> `datetime` and `harga` -> `numeric`.
- **"Cara menghitung" verification (`test_u3_explain.py`):** `rowsUsed + sum(rowsExcluded) == view_rows` verified across summary, charts (filtered & unfiltered), quality issues, and insights; 3 independent recalculate-from-explain tests match API results exactly.

### b. Performance on 100,000 rows x 30 columns (angka mesin pengembangan)
Measured locally on **Intel Core 7th-gen (`Intel64 Family 6 Model 142 Stepping 9`), Windows 10, Python 3.12.16, pandas 3.1.1** (5 consecutive cold runs; production/session reads after the first call are served from the per-version cache in < 1 ms per D22):
- `quality_report` (100k x 30): **p50 = 9.907 s**, **p95 = 11.783 s** (reduced from p50 27.355 s / p95 40.233 s via `value_counts` and C-level separator pre-checks; exceeds the 1.5 s planning target on this dual-core laptop CPU due to 30-column `drop_duplicates` + `str.strip` across 3M cells).
- `insights` (100k x 30): **p50 = 2.020 s**, **p95 = 2.176 s** (reduced from p50 5.961 s / p95 8.236 s via vectorized `DataFrame.corr()`).

### c. Update 1 UI Accessibility, Screenshots & E2E
- `axe-core@4.14.1` (WCAG 2.1 AA) on `berantakan-before.png`, `berantakan-after.png`, and `ringkasan-temuan.png`: **0 violations (0 serious/critical)**.
- Updated Playwright E2E (`web/e2e/smoke.spec.ts` using `Perbaiki` -> `Pratinjau dampak` -> `Terapkan`): **1 passed (11.7 s)**.
- **External unassisted manual usability test:** Pending a session with a first-time human tester outside this automated environment.
- **Total automated test counts:** **75 pytest** (API) · **20 Vitest** (Web, 12 files) · **1 Playwright E2E**.

---

## Update 1.1 — Uji Data Nyata (Sintetis-Struktur: `transaksi.csv`)

Synthetic fixture `api/tests/fixtures/transaksi.csv` (442 rows x 21 columns, 7-line report preamble, 3-line trailing footnote, zero PII; generated by `api/scripts/make_transaksi.py` with `transaksi.truth.json`) verifies all 6 real-data accuracy fixes (R1–R6), clean export parity (R7), PII guard (R8), and uniform 1-decimal percentage formatting (Gate 3):

| Rule | Check on `transaksi.csv` + edge cases | Status |
|---|---|---|
| R1 (ID vs measure) | `order_number` classified `role="id"`, excluded from Auto-Board/insights/default X-Y, `mean/median/std = null` (`—`), rendered without thousands separator; random integer metrics stay `measure` | PASS |
| R2 (Trend guard, Opsi 2A) | Sparse `fees` (14/35 months, near-zero start) produces 0 trend insights; boundary `<60%` filled or `<5%` baseline suppressed; valid `>1000%` displays `"lebih dari 10 kali lipat"` | PASS |
| R3 (Empty & high missing) | Single `empty_columns` issue for `trigger_price`/`tp`/`sl` (`drop_empty_columns`); `>=80%` missing (`usd_idr_conversion_rate`, `taxes`, `fees`) offers `drop_columns`; `50–80%` (`paid_to`) offers no auto-fill; `20–50%` (`source`) offers `fill_missing` with dry-run warning; `<=1` consolidated missing insight | PASS |
| R4 (Derived & duplicate cols) | `fees`/`taxes` (11% ratio) reported as `derived_column` in `quality_report` (not `strong_correlation` with `r = 1`); identical columns reported as `duplicate_column` in `quality_report`; genuine correlations format `r` with 2 decimals (`0,79`) | PASS |
| R5 (`top_category` denominator) | `source` top share computed over all 442 rows (`65,2%`, not `93%`), explicitly reporting 151 empty rows (`30%` of total) and `(kosong)` group in `Explain` | PASS |
| R6 (Units & dispersion) | Mixed `currency` (`IDR`/`USD`) attaches `unitNote` to summary, insights, and Auto-Board; `quantity` (`max/median > 1000`) flagged `high_dispersion` (`info`, no fix); 0 false positives on `bersih.csv` | PASS |
| R7 (Export & AI opt-in, Opsi 7A) | `GET /export` matches cleaned `view` (442x18 after dropping 3 empty cols) with zero preamble/PII; `AskAiBar` starts opted-out by default until user checks per-session consent | PASS |
| R8 & Gate 3 (PII guard & `%`) | PII scan across `api/tests/fixtures/`, `README.md`, and `docs/` finds 0 real emails; `formatPercent` and `GaugeChart` uniformly render 1 decimal (`63,6%`, `100,0%`, `0,0%`) | PASS |

- **Updated automated test counts:** **83 pytest** (API) · **24 Vitest** (Web, 14 files) · **1 Playwright E2E**.

---

## Update 1.2 — Uji Perbaikan Dummy (R9–R13)

Automated regression & boundary suite [test_u12_dummy_fixes.py](file:///c:/Users/Dell%20E7280/ayak/api/tests/test_u12_dummy_fixes.py) + Web unit test [figure.test.ts](file:///c:/Users/Dell%20E7280/ayak/web/src/lib/figure.test.ts) verify all five Update 1.2 requirements:

| Rule | Verification | Status |
|---|---|---|
| R9 (Ragged footer & true line #) | Both padded (`transaksi.csv`) and ragged-footer variants parse cleanly as 442 × 21 with `"3 baris catatan kaki dilewati."`; mid-block ragged row raises `CSV_PARSE_FAILED` with exact 1-based file line number and zero leaked content; boundary tested at 2 vs 3 non-empty cells | PASS |
| R10 (`mixed_number_formats`) | `12.000,00` (145) + `12000` (360) flagged as `problem` with `count = 145` and `unify_number_format`; exact 2% vs <2% boundary verified; harmless float+int (`100.5` + `100`) has 0 false positives; after `unify_number_format`, issue disappears and numeric values are unchanged | PASS |
| R11 (Discrete & >5% outliers) | 5-value discrete price column produces 0 `outliers` and emits `few_distinct_values` info; continuous column with 4% outliers is reported in both `quality_report` and `insights`, while 6% (>5% cap) is suppressed | PASS |
| R12 (Units, `case_variants`, `id_like`) | `case_variants` reports `54` changed rows / `12` raw forms / `4` values; `id_like` computes `480/505 = 95,0%` against filled rows; `empty_columns` includes `"1 dari 11 kolom"` with `unit: "kolom"` | PASS |
| R13 (Histogram & Spearman) | Skewed histogram (>90% in 1 bin) returns `skewHint`; `trimTopPct=1` hides `ceil(n * 0.01)` top values without mutating data and logs them in `Explain`; `logScale=true` sets Plotly `yaxis.type = "log"`; outlier-pulled correlation (`|r - ρ| >= 0.2`) adds `"dipengaruhi nilai ekstrem"` while clean pair does not | PASS |
| Gate 2 E2E (`unify_date_format`) | Unifying mixed `tanggal` promotes column to `datetime` and unlocks `trend` insight + `line` time-series chart | PASS |

- **Updated automated test counts:** **89 pytest** (API) · **25 Vitest** (Web, 14 files) · **1 Playwright E2E**.

---

## Update 1.3 — Uji Perbaikan Dummy Transaksi (R14–R19)

Automated regression & parity suite [test_u13_transaksi_fixes.py](file:///c:/Users/Dell%20E7280/ayak/api/tests/test_u13_transaksi_fixes.py) + Web unit test [format.test.ts](file:///c:/Users/Dell%20E7280/ayak/web/src/lib/format.test.ts) verify all six Update 1.3 requirements and Gate 2 parity:

| Rule | Verification | Status |
|---|---|---|
| R14 (Unit banner, `top_category`, `%` bounds) | No `top_category` on `currency` or `<=2` categories; `"tiga teratas"` only for `>=4` categories; single top banner + short card note (`"Menggabungkan IDR dan USD."`); `99,997%` -> `"lebih dari 99,9%"`, `0,0027%` -> `"kurang dari 0,1%"` | PASS |
| R15 (Median trend, D32) | Clean linear slope emits median trend accurately; flat series with 3 large spikes is suppressed; `quantity` spike does not emit `-99,9%` | PASS |
| R16 (`time` type & `combine_date_time`) | `order_time` inferred as `time` (no ID chip / no `id_like`); `summarize.time` reports earliest/latest/peak hour; opt-in `combine_date_time` verified with dryRun (no state change), apply (`datetime` col created), and undo | PASS |
| R17 (Scientific notation & small nums) | `4.096e-05`, `1e5`, `1E+3`, `-2.5e3` parse cleanly with 0 coerced warnings; `"abc"` still fails; `4.096e-05` formats as `"0,00004096"` in API & Web | PASS |
| R18 (`duplicate_ids`) | `order_number` with repeated ID emits `duplicate_ids` info issue without leaking ID values in messages/logs; unique ID column emits 0 issues | PASS |
| R19 (Units & merged cards) | `high_dispersion` uses `unit: "kolom"`, `count: 1`; `order_type` (`missing` + `constant`) merges into 1 card with `"di semua baris yang terisi"` | PASS |
| Gate 2 Parity | Padded-footer vs ragged-footer transaction CSV produce byte-identical `meta`, `quality`, and `insights` JSON | PASS |

- **Updated automated test counts:** **95 pytest** (API) · **26 Vitest** (Web, 14 files) · **1 Playwright E2E**.
