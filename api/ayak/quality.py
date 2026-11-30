"""Pure data-quality analyzer for Ayak Update 1 (U1.2).

Contract: never mutates inputs; never references domain column names;
every issue carries a stable id, severity, optional fix descriptor, and Explain object.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from typing import Any

import numpy as np
import pandas as pd

from .cleaner import completeness_pct
from .explain import Explain, fmt_id
from .loader import _clean_number_text

SEVERITY_ORDER = {"problem": 0, "warning": 1, "info": 2}

MISSING_INFO_SHARE = 0.20
MISSING_WARN_SHARE = 0.50
MIXED_FORMAT_MIN_SHARE = 0.02
MIXED_FORMAT_MIN_COVERAGE = 0.80
OUTLIER_MIN_N = 20
OUTLIER_MIN_COUNT = 3
ID_LIKE_MIN_N = 20
ID_LIKE_UNIQUE_RATIO = 0.95

_DATE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("iso", re.compile(r"^\d{4}-\d{1,2}-\d{1,2}(?:[T\s].*)?$")),
    ("slash", re.compile(r"^\d{1,2}/\d{1,2}/\d{2,4}$")),
    ("dash_dmy", re.compile(r"^\d{1,2}-\d{1,2}-\d{2,4}$")),
    ("dot", re.compile(r"^\d{1,2}\.\d{1,2}\.\d{2,4}$")),
    ("ymd_slash", re.compile(r"^\d{4}/\d{1,2}/\d{1,2}$")),
    ("eng_text", re.compile(r"^(?:[A-Za-z]{3,9},\s+)?[A-Za-z]{3,9}\s+\d{1,2},\s+\d{4}$")),
    ("dmy_text", re.compile(r"^\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4}$")),
)


def _stable_id(code: str, column: str | None, params: dict[str, Any] | None = None) -> str:
    payload = json.dumps({"code": code, "column": column, "params": params or {}}, sort_keys=True)
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:12]


def _fold_text(text: str) -> str:
    ascii_str = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")
    return ascii_str.casefold()


def _classify_number_pattern(raw_val: str) -> str | None:
    cleaned = _clean_number_text(raw_val)
    if cleaned is None:
        return None
    body = cleaned.lstrip("+-")
    has_c, has_d = "," in body, "." in body
    if has_c and has_d:
        return "comma_decimal" if body.rfind(",") > body.rfind(".") else "dot_decimal"
    if has_c:
        parts = body.split(",")
        if len(parts) > 2:
            return "dot_decimal"
        return "comma_decimal" if len(parts[-1]) != 3 else None
    if has_d:
        parts = body.split(".")
        if len(parts) > 2:
            return "comma_decimal"
        return "dot_decimal" if len(parts[-1]) != 3 else None
    return "plain"


def _is_id_like(series: pd.Series, col_type: str) -> bool:
    if col_type == "datetime":
        return False
    s = series.dropna()
    n = len(s)
    if n < ID_LIKE_MIN_N:
        return False
    if col_type == "numeric":
        arr = s.to_numpy(dtype=float, copy=False)
        if not np.all(np.isfinite(arr)) or not np.all(arr == np.floor(arr)):
            return False
    return (int(s.nunique()) / n) > ID_LIKE_UNIQUE_RATIO


def quality_report(
    raw: pd.DataFrame,
    typed: pd.DataFrame,
    types: dict[str, Any],
) -> dict[str, Any]:
    """Compute a deterministic QualityReport from raw strings and typed DataFrame."""
    n_rows = int(len(typed))
    n_cols = int(len(typed.columns))
    comp = completeness_pct(typed)
    issues: list[dict[str, Any]] = []
    id_like_cols: list[str] = []
    constant_cols: list[str] = []

    if n_rows == 0 or n_cols == 0:
        return {
            "summary": {"rows": n_rows, "columns": n_cols, "completenessPct": comp},
            "issues": [],
            "idLikeColumns": [],
            "constantColumns": [],
        }

    # --- Dataset-level checks ---
    empty_row_mask = typed.isna().all(axis=1)
    empty_row_count = int(empty_row_mask.sum())
    if empty_row_count > 0:
        fix = {"fix": "drop_empty_rows", "params": {}}
        exp = (
            Explain()
            .uses(list(typed.columns))
            .step(
                "Periksa baris kosong penuh",
                f"Dari {fmt_id(n_rows)} baris, ditemukan {fmt_id(empty_row_count)} baris kosong penuh.",
            )
            .rows(n_rows)
        )
        issues.append(
            {
                "id": _stable_id("empty_rows", None, fix["params"]),
                "code": "empty_rows",
                "severity": "warning",
                "column": None,
                "count": empty_row_count,
                "share": round(empty_row_count / n_rows, 4),
                "message": f"Ada {fmt_id(empty_row_count)} baris yang kosong seluruhnya.",
                "fix": fix,
                "explain": exp.to_dict(),
            }
        )

    non_empty_typed = typed[~empty_row_mask]
    dup_count = int(non_empty_typed.duplicated(keep="first").sum())
    if dup_count > 0:
        fix = {"fix": "drop_duplicates", "params": {}}
        exp = (
            Explain()
            .uses(list(typed.columns))
            .step(
                "Bandingkan baris identik",
                f"Dari {fmt_id(len(non_empty_typed))} baris tidak kosong, "
                f"{fmt_id(dup_count)} baris sama persis dengan baris sebelumnya.",
            )
            .rows(len(non_empty_typed))
            .exclude("baris kosong penuh", empty_row_count)
        )
        issues.append(
            {
                "id": _stable_id("duplicates", None, fix["params"]),
                "code": "duplicates",
                "severity": "warning",
                "column": None,
                "count": dup_count,
                "share": round(dup_count / n_rows, 4),
                "message": f"Ditemukan {fmt_id(dup_count)} baris duplikat persis.",
                "fix": fix,
                "explain": exp.to_dict(),
            }
        )

    empty_cols = [c for c in typed.columns if bool(typed[c].isna().all())]
    if empty_cols:
        fix = {"fix": "drop_empty_columns", "params": {}}
        exp = (
            Explain()
            .uses(empty_cols)
            .step(
                "Periksa kolom kosong",
                f"{fmt_id(len(empty_cols))} kolom tanpa nilai terisi: {', '.join(empty_cols)}.",
            )
            .rows(n_rows)
        )
        issues.append(
            {
                "id": _stable_id(
                    "empty_columns", empty_cols[0] if len(empty_cols) == 1 else None, fix["params"]
                ),
                "code": "empty_columns",
                "severity": "warning",
                "column": empty_cols[0] if len(empty_cols) == 1 else None,
                "count": len(empty_cols),
                "share": round(len(empty_cols) / n_cols, 4),
                "message": (
                    f"Kolom '{empty_cols[0]}' kosong seluruhnya."
                    if len(empty_cols) == 1
                    else f"Ada {fmt_id(len(empty_cols))} kolom yang kosong seluruhnya."
                ),
                "fix": fix,
                "details": {"columns": empty_cols},
                "explain": exp.to_dict(),
            }
        )

    dedup_non_empty = non_empty_typed.drop_duplicates()

    # --- Column-level checks ---
    for col in typed.columns:
        if col in empty_cols:
            continue
        col_type = str(types.get(col, "categorical"))
        t_series = typed[col]
        r_series = raw[col] if col in raw.columns else t_series.astype("string")

        # 1. Missing values (>=20% info, >=50% warning)
        miss_count = int(t_series.isna().sum())
        miss_share = miss_count / n_rows
        if miss_share >= MISSING_INFO_SHARE:
            sev = "warning" if miss_share >= MISSING_WARN_SHARE else "info"
            strategy = "median" if col_type == "numeric" else "mode"
            fix = {"fix": "fill_missing", "params": {"column": col, "strategy": strategy}}
            exp = (
                Explain()
                .uses([col])
                .step(
                    "Hitung sel kosong",
                    f"Kolom '{col}' memiliki {fmt_id(miss_count)} sel kosong dari {fmt_id(n_rows)} baris "
                    f"({fmt_id(miss_share * 100)}%).",
                )
                .rows(n_rows)
            )
            issues.append(
                {
                    "id": _stable_id("missing", col, fix["params"]),
                    "code": "missing",
                    "severity": sev,
                    "column": col,
                    "count": miss_count,
                    "share": round(miss_share, 4),
                    "message": (
                        f"Kolom '{col}' memiliki {fmt_id(miss_count)} nilai kosong "
                        f"({fmt_id(miss_share * 100)}%)."
                    ),
                    "fix": fix,
                    "explain": exp.to_dict(),
                }
            )

        # Raw non-null string checks (whitespace, case_variants, mixed formats)
        raw_non_null = r_series.dropna().astype("string")
        n_raw = int(len(raw_non_null))

        # 2. Whitespace (leading/trailing spaces, tabs, NBSP)
        if n_raw > 0:
            stripped_raw = raw_non_null.str.strip()
            ws_count = int((raw_non_null != stripped_raw).sum())
            if ws_count > 0:
                fix = {"fix": "trim_whitespace", "params": {"columns": [col]}}
                exp = (
                    Explain()
                    .uses([col])
                    .step(
                        "Bandingkan teks mentah dan hasil trim",
                        f"Dari {fmt_id(n_raw)} nilai terisi di '{col}', {fmt_id(ws_count)} nilai "
                        "memiliki spasi atau tab di awal/akhir.",
                    )
                    .rows(n_raw)
                    .exclude("nilai kosong", n_rows - n_raw)
                )
                issues.append(
                    {
                        "id": _stable_id("whitespace", col, fix["params"]),
                        "code": "whitespace",
                        "severity": "warning",
                        "column": col,
                        "count": ws_count,
                        "share": round(ws_count / n_rows, 4),
                        "message": (
                            f"{fmt_id(ws_count)} nilai di kolom '{col}' punya spasi di awal atau akhir."
                        ),
                        "fix": fix,
                        "explain": exp.to_dict(),
                    }
                )

            # 3. Case variants (after strip, grouped by casefold + accent-folded)
            if col_type in ("categorical", "text"):
                val_counts = stripped_raw.value_counts()
                groups: dict[str, dict[str, int]] = {}
                for val_str, cnt in val_counts.items():
                    key = _fold_text(str(val_str))
                    groups.setdefault(key, {})[str(val_str)] = int(cnt)
                variant_groups = {k: v for k, v in groups.items() if len(v) >= 2}
                if variant_groups:
                    affected_rows = sum(sum(v.values()) for v in variant_groups.values())
                    example_group = next(iter(variant_groups.values()))
                    sample_forms = ", ".join(f"'{k}'" for k in list(example_group.keys())[:3])
                    fix = {
                        "fix": "normalize_case_variants",
                        "params": {"column": col, "canonical": "most_common"},
                    }
                    exp = (
                        Explain()
                        .uses([col])
                        .step(
                            "Kelompokkan varian huruf",
                            f"Setelah trim dan menyamakan huruf besar/kecil serta aksen, ditemukan "
                            f"{fmt_id(len(variant_groups))} kelompok varian di '{col}' "
                            f"(contoh: {sample_forms}) mencakup {fmt_id(affected_rows)} baris.",
                        )
                        .rows(n_raw)
                        .exclude("nilai kosong", n_rows - n_raw)
                    )
                    issues.append(
                        {
                            "id": _stable_id("case_variants", col, fix["params"]),
                            "code": "case_variants",
                            "severity": "warning",
                            "column": col,
                            "count": affected_rows,
                            "share": round(affected_rows / n_rows, 4),
                            "message": (
                                f"Kolom '{col}' punya {fmt_id(len(variant_groups))} kelompok varian huruf "
                                f"({sample_forms}) pada {fmt_id(affected_rows)} baris."
                            ),
                            "fix": fix,
                            "details": {"groups": len(variant_groups), "variants": variant_groups},
                            "explain": exp.to_dict(),
                        }
                    )

            # 4. Mixed date formats (>=2 patterns each >=2% of non-missing, total >=80%)
            if col_type != "numeric" and n_raw >= 5:
                vc_date = stripped_raw.value_counts()
                date_buckets: dict[str, int] = {}
                matched_total = 0
                for v, cnt in vc_date.items():
                    v_str = str(v)
                    for pname, pat in _DATE_PATTERNS:
                        if pat.match(v_str):
                            c_int = int(cnt)
                            date_buckets[pname] = date_buckets.get(pname, 0) + c_int
                            matched_total += c_int
                            break
                sig_date = {
                    k: cnt for k, cnt in date_buckets.items() if (cnt / n_raw) >= MIXED_FORMAT_MIN_SHARE
                }
                if len(sig_date) >= 2 and (matched_total / n_raw) >= MIXED_FORMAT_MIN_COVERAGE:
                    sorted_counts = sorted(sig_date.values(), reverse=True)
                    minority_count = sum(sorted_counts[1:])
                    fix = {"fix": "unify_date_format", "params": {"column": col, "dayFirst": True}}
                    exp = (
                        Explain()
                        .uses([col])
                        .step(
                            "Periksa pola tanggal mentah",
                            f"Ditemukan {fmt_id(len(sig_date))} pola tanggal berbeda di '{col}' "
                            f"({', '.join(sig_date.keys())}); {fmt_id(minority_count)} baris berbeda.",
                        )
                        .rows(n_raw)
                        .exclude("nilai kosong", n_rows - n_raw)
                    )
                    issues.append(
                        {
                            "id": _stable_id("mixed_date_formats", col, fix["params"]),
                            "code": "mixed_date_formats",
                            "severity": "problem",
                            "column": col,
                            "count": minority_count,
                            "share": round(minority_count / n_rows, 4),
                            "message": (
                                f"Kolom '{col}' mencampur {fmt_id(len(sig_date))} format tanggal "
                                f"({fmt_id(minority_count)} baris berbeda dari pola utama)."
                            ),
                            "fix": fix,
                            "details": {"patterns": sig_date},
                            "explain": exp.to_dict(),
                        }
                    )

            # 5. Mixed number formats (comma_decimal vs dot_decimal, each >=2% of non-missing)
            if (
                col_type != "datetime"
                and n_raw >= 5
                and stripped_raw.str.contains(",", regex=False).any()
                and stripped_raw.str.contains(".", regex=False).any()
            ):
                vc_num = stripped_raw.value_counts()
                num_buckets: dict[str, int] = {}
                num_matched = 0
                for v, cnt in vc_num.items():
                    kind = _classify_number_pattern(str(v))
                    if kind is not None:
                        c_int = int(cnt)
                        num_matched += c_int
                        if kind in ("comma_decimal", "dot_decimal"):
                            num_buckets[kind] = num_buckets.get(kind, 0) + c_int
                sig_num = {
                    k: cnt for k, cnt in num_buckets.items() if (cnt / n_raw) >= MIXED_FORMAT_MIN_SHARE
                }
                if len(sig_num) >= 2 and (num_matched / n_raw) >= MIXED_FORMAT_MIN_COVERAGE:
                    sorted_counts = sorted(sig_num.values(), reverse=True)
                    minority_count = sum(sorted_counts[1:])
                    fix = {"fix": "unify_number_format", "params": {"column": col}}
                    exp = (
                        Explain()
                        .uses([col])
                        .step(
                            "Periksa pemisah desimal mentah",
                            f"Kolom '{col}' mencampur desimal koma dan desimal titik; "
                            f"{fmt_id(minority_count)} baris memakai pola minoritas.",
                        )
                        .rows(n_raw)
                        .exclude("nilai kosong", n_rows - n_raw)
                    )
                    issues.append(
                        {
                            "id": _stable_id("mixed_number_formats", col, fix["params"]),
                            "code": "mixed_number_formats",
                            "severity": "problem",
                            "column": col,
                            "count": minority_count,
                            "share": round(minority_count / n_rows, 4),
                            "message": (
                                f"Kolom '{col}' mencampur format angka koma dan titik "
                                f"({fmt_id(minority_count)} baris berbeda dari pola utama)."
                            ),
                            "fix": fix,
                            "details": {"patterns": sig_num},
                            "explain": exp.to_dict(),
                        }
                    )

        # 6. Coerced values (raw non-null that became null in typed numeric/datetime)
        if col_type in ("numeric", "datetime"):
            n_typed = int(t_series.notna().sum())
            coerced_count = max(0, n_raw - n_typed)
            if coerced_count > 0:
                exp = (
                    Explain()
                    .uses([col])
                    .step(
                        "Bandingkan nilai mentah dan hasil konversi",
                        f"{fmt_id(coerced_count)} nilai di '{col}' bukan {col_type} dan dikosongkan.",
                    )
                    .rows(n_typed)
                    .exclude("nilai gagal konversi", coerced_count)
                    .exclude("nilai kosong asli", n_rows - n_raw)
                )
                issues.append(
                    {
                        "id": _stable_id("coerced", col),
                        "code": "coerced",
                        "severity": "warning",
                        "column": col,
                        "count": coerced_count,
                        "share": round(coerced_count / n_rows, 4),
                        "message": (
                            f"{fmt_id(coerced_count)} nilai di kolom '{col}' gagal dibaca sebagai "
                            f"{col_type} dan dikosongkan."
                        ),
                        "fix": None,
                        "explain": exp.to_dict(),
                    }
                )

        # 7. Outliers (1.5 * IQR, n >= 20, count >= 3; report only, fix=None per D19)
        if col_type == "numeric":
            num_s = t_series.dropna()
            n_num = int(len(num_s))
            if n_num >= OUTLIER_MIN_N:
                q1 = float(num_s.quantile(0.25))
                q3 = float(num_s.quantile(0.75))
                iqr = q3 - q1
                if iqr > 0:
                    lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
                    out_count = int(((num_s < lo) | (num_s > hi)).sum())
                    if out_count >= OUTLIER_MIN_COUNT:
                        exp = (
                            Explain()
                            .uses([col])
                            .step(
                                "Hitung batas 1,5×IQR",
                                f"Q1 = {fmt_id(q1)}, Q3 = {fmt_id(q3)}, IQR = {fmt_id(iqr)}; "
                                f"batas wajar [{fmt_id(lo)} .. {fmt_id(hi)}]. "
                                f"Ditemukan {fmt_id(out_count)} nilai di luar rentang.",
                            )
                            .rows(n_num)
                            .exclude("nilai kosong", n_rows - n_num)
                        )
                        issues.append(
                            {
                                "id": _stable_id("outliers", col),
                                "code": "outliers",
                                "severity": "info",
                                "column": col,
                                "count": out_count,
                                "share": round(out_count / n_rows, 4),
                                "message": (
                                    f"Ada {fmt_id(out_count)} nilai ekstrem (outlier) di kolom '{col}' "
                                    f"di luar rentang {fmt_id(lo)}–{fmt_id(hi)}. Periksa dulu."
                                ),
                                "fix": None,
                                "details": {
                                    "q1": round(q1, 4),
                                    "q3": round(q3, 4),
                                    "low": round(lo, 4),
                                    "high": round(hi, 4),
                                },
                                "explain": exp.to_dict(),
                            }
                        )

        # 8. Constant column (1 unique non-null value, >= 2 rows)
        n_non_null = int(t_series.notna().sum())
        if n_non_null >= 2 and int(t_series.nunique(dropna=True)) == 1:
            constant_cols.append(col)
            only_val = str(t_series.dropna().iloc[0])
            exp = (
                Explain()
                .uses([col])
                .step(
                    "Hitung nilai unik",
                    f"Seluruh {fmt_id(n_non_null)} baris terisi di '{col}' bernilai sama ('{only_val}').",
                )
                .rows(n_non_null)
                .exclude("nilai kosong", n_rows - n_non_null)
            )
            issues.append(
                {
                    "id": _stable_id("constant", col),
                    "code": "constant",
                    "severity": "info",
                    "column": col,
                    "count": n_non_null,
                    "share": round(n_non_null / n_rows, 4),
                    "message": f"Kolom '{col}' hanya punya satu nilai ('{only_val}') di seluruh baris.",
                    "fix": None,
                    "explain": exp.to_dict(),
                }
            )

        # 9. ID-like column (unique ratio > 0.95 on deduplicated non-empty rows)
        col_issue_codes = {i["code"] for i in issues if i["column"] == col}
        if not (col_issue_codes & {"mixed_date_formats", "mixed_number_formats"}) and _is_id_like(
            dedup_non_empty[col], col_type
        ):
            id_like_cols.append(col)
            uniq_n = int(dedup_non_empty[col].nunique(dropna=True))
            denom = int(dedup_non_empty[col].notna().sum())
            exp = (
                Explain()
                .uses([col])
                .step(
                    "Periksa rasio keunikan",
                    f"{fmt_id(uniq_n)} dari {fmt_id(denom)} baris unik berbeda "
                    f"({fmt_id((uniq_n / denom) * 100)}%); ditandai seperti ID.",
                )
                .rows(denom)
                .exclude("duplikat atau kosong", n_rows - denom)
            )
            issues.append(
                {
                    "id": _stable_id("id_like", col),
                    "code": "id_like",
                    "severity": "info",
                    "column": col,
                    "count": uniq_n,
                    "share": round(uniq_n / denom, 4),
                    "message": (
                        f"Kolom '{col}' hampir seluruhnya unik (seperti ID) "
                        "dan tidak dimasukkan ke temuan otomatis."
                    ),
                    "fix": None,
                    "explain": exp.to_dict(),
                }
            )

    issues.sort(key=lambda x: (SEVERITY_ORDER.get(x["severity"], 9), -int(x["count"]), x["column"] or ""))
    return {
        "summary": {"rows": n_rows, "columns": n_cols, "completenessPct": comp},
        "issues": issues,
        "idLikeColumns": id_like_cols,
        "constantColumns": constant_cols,
    }
