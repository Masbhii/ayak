# Ayak — Engineering Case Study (STAR)

## Situation

Data analysts and operations teams frequently receive ad-hoc CSV exports every week from different vendors, ERPs, and spreadsheets. Those files rarely share a single convention: some use UTF-8 with BOM, others use Latin-1 or Windows-1252; some separate columns with semicolons and decimals with commas (`1.234,56`, `Rp 1.250.000`); dates arrive as `15/01/2024` or ambiguous `01/02/2024`; and IDs like `00123` lose leading zeros the moment they are opened in a spreadsheet. Repeating manual inspection, deduplication, summary tables, and charts for every file is tedious and prone to silent data corruption.

## Task

Build **Ayak** (*sieve*), a portfolio-grade, generic CSV exploration web application that:
- Accepts any CSV up to 10 MB / 100,000 rows with zero domain-specific assumptions (no hard-coded column names).
- Never leaks a Python traceback or silently mutates user data.
- Exposes detected types, warnings, and cleaning impact transparently.
- Delivers a calm, accessible, ledger-inspired UI in Bahasa Indonesia (light and dark) using Animata and anime.js.

## Action (5 Key Engineering Decisions)

### 1. Defensive CSV Loader with Strict Rectangular Validation
Instead of letting `pandas.read_csv` silently infer an index column when a row has extra fields, `api/ayak/loader.py` decodes bytes in a deterministic fallback chain (`utf-8-sig` → `cp1252` → `latin-1`), rejects binary files containing null bytes (`415 NOT_CSV`), sniffs the delimiter among `, ; TAB |`, and runs a rectangularity check that reports the first offending record numbers (`422 CSV_PARSE_FAILED`). A 200-input fuzz test verifies that no random byte stream or malformed CSV ever escapes `load_csv` with anything other than a structured `AppError`.

### 2. Column-Level Number Parsing (Never Per-Cell)
Per-cell number parsing silently corrupts columns that mix formats or contain stray text. Ayak decides the decimal separator **once per column** (`infer_decimal`): mixed separators use the rightmost separator as decimal, repeated groups (`1.234.567`) vote for thousands, and leading-zero tokens (`00123`) disqualify numeric inference immediately so IDs stay text. Currency prefixes (`Rp`, `$`, `€`) and trailing `%` are stripped cleanly, and a column must reach ≥ 95% valid parses to claim `numeric`—any remaining unparseable cells become missing and emit `VALUES_COERCED`. For 100k-row files, mathematically exact 95%-threshold prefix probes and vectorized fast-paths reduced load + inference time from 22.07 s to 4.46 s locally.

### 3. Honest Ambiguity Policy with a User Switch
When every date component in a column is ≤ 12 (e.g., `01/02/2024`), no algorithm can prove whether it is day-first or month-first. Ayak defaults to Indonesian day-first order, attaches a non-fatal `DATE_FORMAT_AMBIGUOUS` warning, and renders an inline **"Baca sebagai bulan/hari"** button that calls `PUT /datasets/{id}/types` with `dayFirst: false`. Because Ayak retains the immutable raw string DataFrame, every type override or date-order flip re-parses from the original strings—never from already-coerced values.

### 4. Opt-In, Immutable Cleaning with Live Impact Reporting
Nothing is cleaned automatically on upload. `apply_cleaning(typed, options)` always returns a new DataFrame in a fixed, predictable order (empty columns → duplicates → missing values, where `fill_mean` only touches numeric columns) and computes a structured `CleaningReport`. The sticky `ImpactBar` announces row/column before → after counts via `aria-live="polite"`, and **"Kembalikan ke data asli"** restores the exact original view.

### 5. Python API + Next.js Split & Data-Only ChartSpec
The UI required Animata (React + Tailwind + `motion`) and `anime.js`, which Streamlit cannot host cleanly without iframe workarounds. Splitting into FastAPI (`api/`) + Next.js 16 (`web/`) kept 100% of data processing in Python/pandas while giving the browser full control over accessibility, theming, and bundle size. The API returns plain aggregated `ChartSpec` JSON (bins, labels, values, `hiddenCategories`) rather than Plotly figure objects; the frontend constructs the Plotly figure from CSS custom properties (`toFigure`), so switching light/dark themes re-skins charts instantaneously with zero extra API calls.

### 6. Ground-Truth Quality Detection, Not Vibes (Update 1)
Instead of eyeballing whether a quality checker "looks right," I generated a deterministic messy fixture (`berantakan.csv` + `berantakan.truth.json`) with exact injected defect counts plus a clean control (`bersih.csv`). `quality_report` matches **10/10 defect classes exactly** (37 duplicates, 3 empty rows, 12+10 whitespace cells, 1 case-variant group across 50 rows, 60 mixed dates, 60 mixed numbers, 5 IQR outliers, 1 constant col, 1 ID-like col) with **0 false-positive warnings/problems** on `bersih.csv` and `sample_penjualan.csv`. **Rejected trade-off:** I explicitly rejected automatic "one-click clean everything" in favor of opt-in `dryRun` impact previews, replayable step history (up to 20 steps with undo/reset), and report-only outliers so the analyst stays in control.

### 7. Explanations Built by the Calculating Code (Update 1)
Every summary stat, chart, quality issue, cleaning step, and rule-based insight constructs its own `Explain` object *inside* the function that computes the numbers. Tests enforce the exact accounting invariant `rowsUsed + sum(rowsExcluded) == view_rows` (separating filter exclusions from missing-value exclusions) and independently **recalculate** a numeric summary, filtered bar chart, and monthly line chart in plain pandas solely from `explain` metadata to prove zero drift. **Rejected trade-off:** I rejected hand-written UI help copy or LLM-generated formula descriptions because prose written separately from the calculation inevitably drifts when logic changes.

## What Went Wrong (Real Debugging Story)

When I ran the first ground-truth test against `berantakan.csv`, `quality_report` detected **6 whitespace defects instead of 12** in column `nama`. Digging in revealed that `pd.read_csv(..., skipinitialspace=True)` was silently stripping leading spaces on unquoted CSV fields (like `, Budi Santoso`) *before* `raw_unstripped` was even captured—so only the 6 rows with trailing spaces survived! Because `load_csv` already strips whitespace explicitly when building `raw`/`typed`, changing `pd.read_csv` to `skipinitialspace=False` preserved 100% of leading and trailing whitespace in `raw_unstripped` without altering a single existing test, bringing detection to **12/12 exact**. That single bug paid for the entire `berantakan.truth.json` fixture.

## Result

- **Correctness:** 75 Python tests (`pytest`, including 200-input fuzzing, 50-thread store safety, 10/10 exact ground-truth quality detection, E2E guided fix replay, and 3 recalculate-from-explain tests), 20 frontend component/unit tests (`Vitest` + Testing Library), 1 Playwright end-to-end smoke test, and an automated API smoke script (`scripts/smoke.py`).
- **Accessibility:** **0 WCAG 2.1 AA violations** (`axe-core@4.14.1`) across all 5 steps in both light and dark modes, deterministic focus movement on step changes, keyboard-only traversal, `prefers-reduced-motion` support, and accessible table views for every chart.
- **Performance:** First-load JS for `/` is **216.5 kB gzip** (within the 250 kB budget; Plotly is lazy-loaded at 371.6 kB gzip only on step 5). On a 100,000-row × 15-column CSV (9.03 MB), `load_csv` completes in 4.46 s, `summarize` in 0.34 s, and chart aggregations in 11–50 ms.

## What I Would Do Next

1. **Streaming cleaned CSV export** (`GET /datasets/{id}/export`) so analysts can take cleaned files into downstream tools.
2. **Saved sessions & multi-file joins** backed by object storage + a relational metadata store when moving beyond free-tier ephemeral memory.
3. **Production observability** (structured JSON request timings and error-code counters without logging file contents).

---

## Hard Questions I Expect (Interview Prep)

### 1. Why did you build a FastAPI + Next.js stack instead of Streamlit?
Streamlit is great for internal prototypes, but this project had explicit requirements for custom motion (`anime.js` + Animata), strict WCAG 2.1 AA keyboard/focus behavior, light/dark ledger theming without flash, and a ≤ 250 kB first-load JS budget. Separating a thin FastAPI JSON API from Next.js let Python own 100% of pandas logic (cleanly unit-tested without any UI harness) while letting React own layout, accessibility, and Plotly theming.

### 2. How do you handle a column whose values all look like `1.234`?
A single value like `1.234` is genuinely ambiguous: in English it is 1.234 (decimal), while in Indonesian/European notation it is 1,234 (thousands). Rather than guessing per cell, `infer_decimal` inspects the whole column for disambiguating evidence (e.g., `1.234,56`, `1.234.567`, or `1.25`). If no value resolves the ambiguity, Ayak falls back to the file's delimiter convention (`,` decimal when `;`-delimited, else `.`) **and** emits `NUMBER_FORMAT_AMBIGUOUS` so the user knows an assumption was made.

### 3. What happens when a free-tier server sleeps or restarts mid-session?
Because datasets live in an in-memory LRU+TTL store (30 min idle, max 20 datasets) with no database, expiry is treated as a normal UX state rather than an error crash. Any API call for a missing ID returns `404 DATASET_NOT_FOUND`. The web client retains the uploaded `File` object in React state (or knows the user loaded the bundled sample), shows `SessionExpiredBanner`, and offers one-click re-upload to restore the session immediately.
