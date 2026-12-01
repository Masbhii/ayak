"""Robust CSV loading + type inference. Pure functions, no web code.

Contract: never raise anything except AppError; never mutate inputs.
"""

from __future__ import annotations

import csv
import io
import re
import unicodedata
from dataclasses import dataclass, field
from typing import Any, Literal

import pandas as pd

from .errors import AppError

ColType = Literal["numeric", "datetime", "time", "categorical", "text"]

MAX_BYTES = 10 * 1024 * 1024
MAX_ROWS = 100_000
ENCODINGS = ("utf-8-sig", "cp1252", "latin-1")  # latin-1 never fails: it is the last resort
NA_TOKENS = {"", "na", "n/a", "nan", "null", "none", "-", "--"}
TYPE_THRESHOLD = 0.95  # share of non-missing values that must parse to claim a type
DATE_FORMATS = (
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%d/%m/%y",
    "%m/%d/%Y",
    "%m-%d-%Y",
    "%Y/%m/%d",
    "%a, %b %d, %Y",
    "%b %d, %Y",
    "%d %b %Y",
    "%d %B %Y",
    "%B %d, %Y",
)


@dataclass
class LoadResult:
    raw: pd.DataFrame  # all strings (dtype "string"), normalized column names
    typed: pd.DataFrame
    types: dict[str, ColType]
    original_names: dict[str, str]
    meta: dict[str, Any]
    warnings: list[dict[str, Any]] = field(default_factory=list)
    raw_unstripped: pd.DataFrame | None = None  # original strings before strip() for whitespace detection


# ---------- bytes -> text ----------
def decode_bytes(raw: bytes) -> tuple[str, str]:
    for enc in ENCODINGS:
        try:
            return raw.decode(enc), enc.replace("-sig", "")
        except UnicodeDecodeError:
            continue
    raise AppError(
        "ENCODING_UNSUPPORTED",
        "Encoding file tidak dikenali. Simpan ulang sebagai CSV UTF-8.",
    )


def sniff_delimiter(text: str) -> str:
    try:
        return csv.Sniffer().sniff(text[:8192], delimiters=",;\t|").delimiter
    except csv.Error:
        return ","


def _looks_like_header(row: list[str]) -> bool:
    non_empty = [c.strip() for c in row if c.strip()]
    if len(non_empty) < 2:
        return False
    text_like = sum(1 for c in non_empty if _clean_number_text(c) is None)
    return text_like / len(non_empty) >= 0.5


def detect_and_strip_preamble(text: str, sep: str) -> tuple[str, list[dict[str, Any]], int]:
    """Skip report metadata/title lines above the real table header when unambiguous."""
    try:
        reader = csv.reader(io.StringIO(text), delimiter=sep, skipinitialspace=True)
        sample: list[tuple[int, list[str]]] = []
        while len(sample) < 60:
            start_line = reader.line_num  # 0-based line index where next record starts
            row = next(reader, None)
            if row is None:
                break
            if any(cell.strip() for cell in row):
                sample.append((start_line, row))
    except csv.Error:
        return text, [], 0

    if len(sample) < 3:
        return text, [], 0

    first_width = len(sample[0][1])
    width_counts: dict[int, int] = {}
    for _, row in sample:
        w = len(row)
        width_counts[w] = width_counts.get(w, 0) + 1

    # Dominant wider table width: strictly wider than row 1, >= 3 cols, >= 50% of sampled rows
    dom_width, dom_count = max(width_counts.items(), key=lambda kv: (kv[1], kv[0]))
    if dom_width <= first_width or dom_width < 3 or dom_count < max(3, len(sample) // 2):
        return text, [], 0

    for idx, (start_line, row) in enumerate(sample[:-1]):
        if (
            len(row) == dom_width
            and len(sample[idx + 1][1]) == dom_width
            and _looks_like_header(row)
            and start_line > 0
        ):
            lines = text.splitlines(keepends=True)
            sliced = "".join(lines[start_line:])
            return (
                sliced,
                [
                    {
                        "code": "PREAMBLE_SKIPPED",
                        "column": None,
                        "message": (
                            f"{start_line} baris metadata di atas tabel dilewati; "
                            f"header dibaca mulai baris {start_line + 1}."
                        ),
                    }
                ],
                start_line,
            )
    return text, [], 0


_FOOTNOTE_PREFIX = ("*", "note", "catatan", "source", "sumber")
FOOTER_MAX_NON_EMPTY_CELLS = 2


def _is_trailing_footer_row(row: list[str], expected_cols: int) -> bool:
    """Return True if a tail row is completely empty, ragged with <=2 cells, or a padded footnote."""
    non_empty = [c.strip() for c in row if c.strip()]
    if len(non_empty) == 0:
        return True
    if len(row) != expected_cols and len(non_empty) <= FOOTER_MAX_NON_EMPTY_CELLS:
        return True
    if expected_cols >= 3 and len(row) == expected_cols and len(non_empty) == 1:
        first_val = str(row[0]).strip()
        if first_val and (first_val.lower().startswith(_FOOTNOTE_PREFIX) or len(first_val) >= 40):
            return True
    return False


def strip_footer_and_check_rectangular(
    text: str,
    sep: str,
    line_offset: int = 0,
) -> tuple[str, list[dict[str, Any]]]:
    """Strip trailing empty/ragged/padded footer rows, then verify rectangular data block (R9).

    Reports true 1-based file line numbers in CSV_PARSE_FAILED without exposing row content (D24).
    """
    lines = text.splitlines(keepends=True)
    try:
        reader = csv.reader(io.StringIO(text), delimiter=sep, skipinitialspace=False)
        header = next(reader, None) or []
        expected_cols = len(header)
        records: list[tuple[int, list[str], int]] = []
        while True:
            rec_start_0 = reader.line_num
            row = next(reader, None)
            if row is None:
                break
            records.append((line_offset + rec_start_0 + 1, row, reader.line_num))
    except csv.Error as e:
        raise AppError(
            "CSV_PARSE_FAILED",
            "Struktur CSV tidak valid.",
            details={"reason": str(e)[:200]},
        ) from e

    # Peel trailing footer lines (keeping at least 1 data row)
    trimmed = 0
    has_non_blank_footer = False
    while len(records) - trimmed > 1:
        _, row, _ = records[len(records) - 1 - trimmed]
        if _is_trailing_footer_row(row, expected_cols):
            if len(row) > 0:
                has_non_blank_footer = True
            trimmed += 1
        else:
            break

    # Only strip & report footer if there was at least one actual footer/padded-empty row
    footer_warnings: list[dict[str, Any]] = []
    if trimmed > 0 and has_non_blank_footer:
        kept_records = records[:-trimmed]
        cutoff_line = kept_records[-1][2]
        text = "".join(lines[:cutoff_line])
        footer_warnings = [
            {
                "code": "FOOTER_SKIPPED",
                "column": None,
                "message": f"{trimmed} baris catatan kaki dilewati.",
            }
        ]
    else:
        kept_records = records

    bad: list[int] = []
    for file_line_no, row, _ in kept_records:
        if row and len(row) != expected_cols:
            bad.append(file_line_no)
            if len(bad) == 5:
                break

    if bad:
        raise AppError(
            "CSV_PARSE_FAILED",
            (
                f"Jumlah kolom tidak konsisten pada baris {', '.join(map(str, bad))} "
                f"(header punya {expected_cols} kolom). "
                "Periksa apakah baris itu catatan kaki atau tanda kutip yang tidak ditutup."
            ),
            details={"lines": bad, "expected": expected_cols},
        )
    return text, footer_warnings


def check_rectangular(text: str, sep: str) -> None:
    """Compatibility wrapper for direct unit tests."""
    strip_footer_and_check_rectangular(text, sep, line_offset=0)


# ---------- column names ----------
def normalize_name(name: str) -> str:
    s = unicodedata.normalize("NFKD", str(name)).encode("ascii", "ignore").decode()
    return re.sub(r"[^0-9a-z]+", "_", s.lower()).strip("_")


def normalize_columns(cols: Any) -> tuple[list[str], dict[str, str]]:
    out: list[str] = []
    seen: dict[str, int] = {}
    mapping: dict[str, str] = {}
    for i, c in enumerate(cols, 1):
        base = normalize_name(c) or f"kolom_{i}"
        seen[base] = seen.get(base, 0) + 1
        name = base if seen[base] == 1 else f"{base}_{seen[base]}"
        out.append(name)
        mapping[name] = str(c).strip()
    return out, mapping


# ---------- numbers ----------
_CURRENCY = re.compile(r"^(?:rp\.?|idr|usd|eur|us\$|[$€£¥])\s*|\s*%$", re.I)
_SHAPE = re.compile(r"[+-]?[\d.,]*\d[\d.,]*")
_SCI_RE = re.compile(r"^[+-]?(?:\d+\.?\d*|\.\d+)[eE][+-]?\d+$")


def _clean_number_text(v: str) -> str | None:
    s = _CURRENCY.sub("", v.strip()).replace("\u00a0", "")
    if _SCI_RE.fullmatch(s):
        return s
    return s if _SHAPE.fullmatch(s) else None


def infer_decimal(values: list[str], default: str) -> tuple[str, bool]:
    """Column-level decision, never per cell. Returns (decimal_separator, ambiguous)."""
    votes = {".": 0, ",": 0}
    ambiguous = False
    for v in values:
        if _SCI_RE.fullmatch(v):
            continue
        body = v.lstrip("+-")
        has_c, has_d = "," in body, "." in body
        if has_c and has_d:
            votes["," if body.rfind(",") > body.rfind(".") else "."] += 1
        elif has_c or has_d:
            sep = "," if has_c else "."
            parts = body.split(sep)
            if len(parts) > 2:  # 1.234.567 -> sep is the thousands mark
                votes["." if sep == "," else ","] += 1
            elif len(parts[-1]) != 3:
                votes[sep] += 1
            else:  # "1.234": thousands or decimal? cannot know from this value
                ambiguous = True
    if votes[","] != votes["."]:
        return ("," if votes[","] > votes["."] else "."), False
    return default, ambiguous


def parse_number(text: str, decimal: str) -> float | None:
    s = _clean_number_text(text)
    if s is None:
        return None
    if _SCI_RE.fullmatch(s):
        val = float(s)
        return val if val == val and val not in (float("inf"), float("-inf")) else None
    sign = -1.0 if s.startswith("-") else 1.0
    body = s.lstrip("+-")
    thousands = "." if decimal == "," else ","
    if body.count(decimal) > 1:
        return None
    int_part, _, frac = body.partition(decimal)
    if thousands in int_part:
        if not re.fullmatch(rf"\d{{1,3}}(?:{re.escape(thousands)}\d{{3}})+", int_part):
            return None
        int_part = int_part.replace(thousands, "")
    if thousands in frac or not (int_part or frac):
        return None
    return sign * float(f"{int_part or '0'}.{frac or '0'}")


_LEADING_ZERO = re.compile(r"[+-]?0\d+")
_NON3_DECIMAL = re.compile(r"\.(?:\d{1,2}|\d{4,})$")


def _probe_len(n: int) -> int:
    return min(n, int(n * (1 - TYPE_THRESHOLD)) + 500)


def _has_leading_zero_id(non_null: pd.Series) -> bool:
    cand = non_null[non_null.str.startswith(("0", "+0", "-0"))]
    return bool(not cand.empty and cand.str.fullmatch(_LEADING_ZERO).any())


def try_numeric(s: pd.Series, default_decimal: str) -> tuple[pd.Series, dict[str, Any]] | None:
    non_null = s.dropna()
    n = len(non_null)
    if n == 0:
        return None
    if n > 2000:
        head = non_null.iloc[: _probe_len(n)].tolist()
        bad_head = sum(1 for v in head if _clean_number_text(v) is None)
        if (n - bad_head) / n < TYPE_THRESHOLD:
            return None
    if _has_leading_zero_id(non_null):  # IDs like 00123 stay text
        return None
    if non_null.str.isdigit().all():
        parsed = pd.to_numeric(s, errors="coerce").astype("float64")
        coerced = int(n - parsed.notna().sum())
        return parsed, {"decimal": default_decimal, "ambiguous": False, "coerced": coerced}

    # Fast path for plain decimal floats without currency/thousands/scientific notation
    if not (
        non_null.str.contains(",", regex=False).any()
        or non_null.str.contains("e", case=False, regex=False).any()
        or non_null.str.contains("_", regex=False).any()
    ):
        cand_parsed = pd.to_numeric(s, errors="coerce").astype("float64")
        if int(cand_parsed.notna().sum()) == n and not cand_parsed.isin([float("inf"), float("-inf")]).any():
            dotted = non_null[non_null.str.contains(".", regex=False)]
            if dotted.empty:
                decimal, ambiguous = default_decimal, False
            elif dotted.str.contains(_NON3_DECIMAL, regex=True).any():
                decimal, ambiguous = ".", False
            else:
                decimal, ambiguous = default_decimal, True
            if decimal == ".":
                return cand_parsed, {"decimal": decimal, "ambiguous": ambiguous, "coerced": 0}

    vals = non_null.tolist()
    cleaned = [c for c in (_clean_number_text(v) for v in vals) if c is not None]
    if len(cleaned) / n < TYPE_THRESHOLD:
        return None
    decimal, ambiguous = infer_decimal(cleaned, default_decimal)
    parsed = pd.to_numeric(
        s.astype(object).map(lambda v: None if pd.isna(v) else parse_number(v, decimal)),
        errors="coerce",
    ).astype("float64")
    coerced = int(n - parsed.notna().sum())
    if coerced / n > 1 - TYPE_THRESHOLD:
        return None
    return parsed, {"decimal": decimal, "ambiguous": ambiguous, "coerced": coerced}


# ---------- dates ----------
def _try_parse_date_format(vals: pd.Series, fmt: str) -> pd.Series | None:
    n = len(vals)
    if n > 2000:
        probe = pd.to_datetime(vals.iloc[: _probe_len(n)], format=fmt, errors="coerce")
        if (n - int(probe.isna().sum())) / n < TYPE_THRESHOLD:
            return None
    parsed = pd.to_datetime(vals, format=fmt, errors="coerce")
    if parsed.notna().mean() >= TYPE_THRESHOLD:
        return parsed
    return None


def try_datetime(s: pd.Series, day_first: bool | None = None) -> tuple[pd.Series, dict[str, Any]] | None:
    vals = s.dropna()
    if vals.empty:
        return None
    iso = _try_parse_date_format(vals, "ISO8601")
    if iso is not None:
        out = pd.Series(pd.NaT, index=s.index, dtype=iso.dtype)
        out.loc[vals.index] = iso
        return out, {
            "format": "iso",
            "ambiguous": False,
            "coerced": int(len(vals) - iso.notna().sum()),
        }
    parsed_by_fmt: dict[str, pd.Series] = {}
    for f in DATE_FORMATS:
        p = _try_parse_date_format(vals, f)
        if p is not None:
            parsed_by_fmt[f] = p
    ok = list(parsed_by_fmt)
    if not ok:
        return None
    day = [f for f in ok if f.startswith("%d")]
    month = [f for f in ok if f.startswith("%m")]
    ambiguous = False
    if day_first is True and day:
        fmt = day[0]
    elif day_first is False and month:
        fmt = month[0]
    elif day and month:
        fmt, ambiguous = day[0], True  # Indonesian default: day first, but tell the user
    else:
        fmt = ok[0]
    chosen = parsed_by_fmt[fmt]
    out = pd.Series(pd.NaT, index=s.index, dtype=chosen.dtype)
    out.loc[vals.index] = chosen
    return out, {
        "format": fmt,
        "ambiguous": ambiguous,
        "coerced": int(len(vals) - chosen.notna().sum()),
    }


# ---------- times (R16) ----------
_TIME_RE = re.compile(r"^([01]?\d|2[0-3]):([0-5]\d)(?::([0-5]\d)(?:\.\d+)?)?$")


def try_time(s: pd.Series) -> tuple[pd.Series, dict[str, Any]] | None:
    """Detect HH:MM or HH:MM:SS time-of-day columns (>=95% of non-missing match)."""
    vals = s.dropna().astype(str).str.strip()
    n = len(vals)
    if n == 0:
        return None
    matches = vals.str.match(_TIME_RE)
    matched = int(matches.sum())
    if matched / n < TYPE_THRESHOLD:
        return None

    def _norm_time(v: str) -> Any:
        m = _TIME_RE.match(v)
        if not m:
            return pd.NA
        hh, mm, ss = int(m.group(1)), int(m.group(2)), m.group(3)
        return f"{hh:02d}:{mm:02d}:{int(ss):02d}" if ss is not None else f"{hh:02d}:{mm:02d}"

    out = pd.Series(pd.NA, index=s.index, dtype="string")
    out.loc[vals.index] = [_norm_time(v) for v in vals.tolist()]
    return out, {"coerced": n - matched}


# ---------- type inference ----------
def _text_or_categorical(s: pd.Series) -> ColType:
    n, nn = s.nunique(), int(s.notna().sum())
    return "text" if nn and n > 50 and n / nn > 0.5 else "categorical"


def convert_column(
    s: pd.Series,
    to: ColType,
    default_decimal: str,
    day_first: bool | None = None,
) -> tuple[pd.Series, ColType, list[dict[str, Any]]]:
    """Returns (series, actual_type, warnings). Falls back to the string column when conversion fails."""
    warns: list[dict[str, Any]] = []
    if to == "numeric":
        r = try_numeric(s, default_decimal)
        if r:
            ser, info = r
            if info["ambiguous"]:
                warns.append(
                    {
                        "code": "NUMBER_FORMAT_AMBIGUOUS",
                        "message": "Format angka ambigu (mis. 1.234); dibaca sesuai pola file.",
                    }
                )
            if info["coerced"]:
                warns.append(
                    {
                        "code": "VALUES_COERCED",
                        "message": f"{info['coerced']} nilai bukan angka dikosongkan.",
                    }
                )
            return ser, "numeric", warns
    elif to == "datetime":
        r = try_datetime(s, day_first)
        if r:
            ser, info = r
            if info["ambiguous"]:
                warns.append(
                    {
                        "code": "DATE_FORMAT_AMBIGUOUS",
                        "message": (
                            "Tanggal bisa dibaca hari/bulan atau bulan/hari; dipakai hari/bulan/tahun."
                        ),
                    }
                )
            if info["coerced"]:
                warns.append(
                    {
                        "code": "VALUES_COERCED",
                        "message": f"{info['coerced']} nilai bukan tanggal dikosongkan.",
                    }
                )
            return ser, "datetime", warns
    elif to == "time":
        r = try_time(s)
        if r:
            ser, info = r
            if info["coerced"]:
                warns.append(
                    {
                        "code": "VALUES_COERCED",
                        "message": f"{info['coerced']} nilai bukan waktu dikosongkan.",
                    }
                )
            return ser, "time", warns
    else:
        return s.astype("string"), to, warns
    warns.append(
        {
            "code": "CONVERSION_FAILED",
            "message": f"Kolom tidak bisa dibaca sebagai {to}; tetap sebagai teks.",
        }
    )
    return s.astype("string"), _text_or_categorical(s), warns


def infer_types(
    raw: pd.DataFrame,
    default_decimal: str,
    overrides: dict[str, ColType] | None = None,
    day_first: bool | None = None,
) -> tuple[pd.DataFrame, dict[str, ColType], list[dict[str, Any]]]:
    overrides = overrides or {}
    cols: dict[str, pd.Series] = {}
    types: dict[str, ColType] = {}
    warnings: list[dict[str, Any]] = []
    for c in raw.columns:
        s = raw[c]
        if s.notna().sum() == 0:
            cols[c], types[c] = s.astype("string"), "categorical"
            warnings.append(
                {"code": "EMPTY_COLUMN", "column": c, "message": f"Kolom '{c}' kosong seluruhnya."}
            )
            continue
        if c in overrides:
            ser, t, w = convert_column(s, overrides[c], default_decimal, day_first)
        else:
            ser, t, w = s.astype("string"), _text_or_categorical(s), []
            for cand in ("numeric", "datetime", "time"):
                cand_ser, cand_t, cand_w = convert_column(s, cand, default_decimal, day_first)
                if cand_t == cand:
                    ser, t, w = cand_ser, cand_t, cand_w
                    break
        cols[c], types[c] = ser, t
        warnings += [{**x, "column": c} for x in w]
    return pd.DataFrame(cols), types, warnings


def reinfer(
    raw: pd.DataFrame,
    overrides: dict[str, ColType] | None = None,
    day_first: bool | None = None,
    default_decimal: str = ".",
) -> tuple[pd.DataFrame, dict[str, ColType], list[dict[str, Any]]]:
    """Re-infer column types from raw string DataFrame with optional user overrides."""
    overrides = overrides or {}
    for col in overrides:
        if col not in raw.columns:
            raise AppError("COLUMN_NOT_FOUND", f"Kolom '{col}' tidak ada di data.", 404)
    return infer_types(raw, default_decimal, overrides=overrides, day_first=day_first)


# ---------- entry point ----------
def load_csv(raw_bytes: bytes) -> LoadResult:
    if not raw_bytes.strip():
        raise AppError("EMPTY_FILE", "File kosong. Pilih file CSV yang berisi data.")
    if len(raw_bytes) > MAX_BYTES:
        raise AppError("FILE_TOO_LARGE", f"Ukuran file melebihi {MAX_BYTES // 1024 // 1024} MB.", 413)
    if b"\x00" in raw_bytes[:4096]:
        raise AppError(
            "NOT_CSV",
            "Ini bukan file teks CSV. Ekspor ulang dari Excel sebagai CSV.",
            415,
        )
    text, encoding = decode_bytes(raw_bytes)
    sep = sniff_delimiter(text)
    text, preamble_warnings, line_offset = detect_and_strip_preamble(text, sep)
    text, footer_warnings = strip_footer_and_check_rectangular(text, sep, line_offset=line_offset)
    try:
        df = pd.read_csv(
            io.StringIO(text),
            sep=sep,
            dtype=str,
            keep_default_na=False,
            skipinitialspace=False,
            index_col=False,
        )
    except (pd.errors.ParserError, pd.errors.EmptyDataError, csv.Error, ValueError) as e:
        raise AppError(
            "CSV_PARSE_FAILED",
            "Struktur CSV tidak valid (jumlah kolom per baris tidak konsisten).",
            details={"reason": str(e)[:200]},
        ) from e
    if df.empty:
        raise AppError("NO_DATA_ROWS", "File hanya berisi header, tanpa baris data.")
    if len(df) > MAX_ROWS:
        raise AppError(
            "TOO_MANY_ROWS",
            f"Maksimal {MAX_ROWS:,} baris untuk versi gratis.".replace(",", "."),
            413,
        )
    names, original = normalize_columns(df.columns)
    df.columns = names
    raw_str = df.astype("string")
    stripped = raw_str.apply(lambda s: s.str.strip())
    na_mask = stripped.apply(lambda s: s.str.lower().isin(NA_TOKENS))
    df_unstripped = raw_str.mask(na_mask)
    df = stripped.mask(na_mask)
    default_decimal = "," if sep == ";" else "."
    typed, types, infer_warnings = infer_types(df, default_decimal)
    warnings = preamble_warnings + footer_warnings + infer_warnings
    return LoadResult(
        raw=df,
        raw_unstripped=df_unstripped,
        typed=typed,
        types=types,
        original_names=original,
        warnings=warnings,
        meta={
            "encoding": encoding,
            "delimiter": sep,
            "rows": len(df),
            "columns": len(df.columns),
            "defaultDecimal": default_decimal,
        },
    )
