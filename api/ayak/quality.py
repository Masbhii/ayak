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

from .analyzer import is_id_like_series
from .cleaner import completeness_pct
from .explain import Explain, fmt_id
from .loader import _clean_number_text

SEVERITY_ORDER = {"problem": 0, "warning": 1, "info": 2}

MISSING_INFO_SHARE = 0.20
MISSING_WARN_SHARE = 0.50
MISSING_DROP_SHARE = 0.80
MIXED_FORMAT_MIN_SHARE = 0.02
MIXED_FORMAT_MIN_COVERAGE = 0.80
OUTLIER_MIN_N = 20
OUTLIER_MIN_COUNT = 3
OUTLIER_MIN_DISTINCT = 20
OUTLIER_MAX_SHARE = 0.05
FEW_DISTINCT_MAX = 10
DERIVED_MIN_N = 20
DERIVED_MIN_ABS_R = 0.999
DERIVED_MAX_RATIO_CV = 0.01
HIGH_DISPERSION_RATIO = 1000.0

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
        return "comma_decimal" if body.rfind(",") > body.rfind(".") else "dot_decimal_grouped"
    if has_c:
        parts = body.split(",")
        if len(parts) > 2:
            return "dot_decimal_grouped"
        return "comma_decimal" if len(parts[-1]) != 3 else "comma_thousands"
    if has_d:
        parts = body.split(".")
        if len(parts) > 2:
            return "comma_decimal"
        return "dot_decimal" if len(parts[-1]) != 3 else "dot_thousands"
    return "plain"


def _is_id_like(series: pd.Series, col_type: str, col_name: str = "") -> bool:
    return is_id_like_series(series, col_type, col_name=col_name)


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
                "unit": "kolom",
                "message": (
                    f"Kolom '{empty_cols[0]}' kosong seluruhnya (1 dari {fmt_id(n_cols)} kolom)."
                    if len(empty_cols) == 1
                    else f"Ada {fmt_id(len(empty_cols))} dari {fmt_id(n_cols)} kolom yang kosong seluruhnya."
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

        # 1. Missing values (>=20% info, >=50% warning; >=80% -> drop_columns, <50% -> fill_missing)
        miss_count = int(t_series.isna().sum())
        miss_share = miss_count / n_rows
        if miss_share >= MISSING_INFO_SHARE:
            sev = "warning" if miss_share >= MISSING_WARN_SHARE else "info"
            if miss_share >= MISSING_DROP_SHARE:
                fix: dict[str, Any] | None = {"fix": "drop_columns", "params": {"columns": [col]}}
            elif miss_share < MISSING_WARN_SHARE:
                strategy = "median" if col_type == "numeric" else "mode"
                fix = {"fix": "fill_missing", "params": {"column": col, "strategy": strategy}}
            else:
                fix = None
            msg = f"Kolom '{col}' memiliki {fmt_id(miss_count)} nilai kosong ({fmt_id(miss_share * 100)}%)."
            if col_type in ("categorical", "text") and miss_share < MISSING_DROP_SHARE:
                msg += (
                    " Nilai kosong bisa jadi memang tidak berlaku untuk jenis baris tertentu; "
                    "periksa sebelum mengisi."
                )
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
                    "id": _stable_id("missing", col, fix["params"] if fix else None),
                    "code": "missing",
                    "severity": sev,
                    "column": col,
                    "count": miss_count,
                    "share": round(miss_share, 4),
                    "message": msg,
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

            # 3. Case variants (R12: count = rows that will change, not total group members)
            if col_type in ("categorical", "text"):
                val_counts = stripped_raw.value_counts()
                groups: dict[str, dict[str, int]] = {}
                for val_str, cnt in val_counts.items():
                    key = _fold_text(str(val_str))
                    groups.setdefault(key, {})[str(val_str)] = int(cnt)
                variant_groups = {k: v for k, v in groups.items() if len(v) >= 2}
                if variant_groups:
                    changed_rows = 0
                    all_sample_forms: list[str] = []
                    for forms in variant_groups.values():
                        canonical = max(forms.items(), key=lambda kv: (kv[1], kv[0]))[0]
                        changed_rows += sum(c for form, c in forms.items() if form != canonical)
                        sorted_forms = sorted(forms.items(), key=lambda kv: (-kv[1], kv[0]))
                        for form, _ in sorted_forms:
                            all_sample_forms.append(form)
                    total_forms = sum(len(v) for v in variant_groups.values())
                    n_values = len(variant_groups)
                    shown_forms = [f"'{f}'" for f in all_sample_forms[:3]]
                    sample_str = ", ".join(shown_forms) + (", …" if total_forms > 3 else "")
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
                            f"{fmt_id(total_forms)} penulisan untuk {fmt_id(n_values)} nilai di '{col}' "
                            f"(contoh: {sample_str}); {fmt_id(changed_rows)} baris berbeda dari "
                            "bentuk paling sering dan akan diseragamkan.",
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
                            "count": changed_rows,
                            "share": round(changed_rows / n_raw, 4),
                            "unit": "baris",
                            "message": (
                                f"Kolom '{col}' punya {fmt_id(total_forms)} penulisan untuk "
                                f"{fmt_id(n_values)} nilai ({sample_str}); "
                                f"{fmt_id(changed_rows)} baris akan diseragamkan."
                            ),
                            "fix": fix,
                            "details": {
                                "groups": n_values,
                                "rawForms": total_forms,
                                "changedRows": changed_rows,
                                "variants": variant_groups,
                            },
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

            # 5. Mixed number formats (R10: >=2 distinct formats each >=2% of non-missing,
            # excluding harmless standard float+int mix {"dot_decimal", "plain"})
            if col_type != "datetime" and n_raw >= 5 and stripped_raw.str.contains(r"[.,]", regex=True).any():
                vc_num = stripped_raw.value_counts()
                num_buckets: dict[str, int] = {}
                num_matched = 0
                for v, cnt in vc_num.items():
                    kind = _classify_number_pattern(str(v))
                    if kind is not None:
                        c_int = int(cnt)
                        num_matched += c_int
                        num_buckets[kind] = num_buckets.get(kind, 0) + c_int
                sig_num = {
                    k: cnt for k, cnt in num_buckets.items() if (cnt / n_raw) >= MIXED_FORMAT_MIN_SHARE
                }
                is_harmless_float_int = set(sig_num.keys()) == {"dot_decimal", "plain"}
                if (
                    len(sig_num) >= 2
                    and not is_harmless_float_int
                    and (num_matched / n_raw) >= MIXED_FORMAT_MIN_COVERAGE
                ):
                    sorted_counts = sorted(sig_num.values(), reverse=True)
                    minority_count = sum(sorted_counts[1:])
                    fix = {"fix": "unify_number_format", "params": {"column": col}}
                    exp = (
                        Explain()
                        .uses([col])
                        .step(
                            "Periksa pola angka mentah",
                            f"Kolom '{col}' mencampur {fmt_id(len(sig_num))} format angka "
                            f"({', '.join(sig_num.keys())}); {fmt_id(minority_count)} baris berbeda "
                            "dari pola utama.",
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
                            "share": round(minority_count / n_raw, 4),
                            "unit": "baris",
                            "message": (
                                f"Kolom '{col}' mencampur {fmt_id(len(sig_num))} format angka "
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

        # 7. Outliers (R11: 1.5*IQR only when >=20 distinct values AND outliers <=5% of non-null)
        if col_type == "numeric":
            num_s = t_series.dropna()
            n_num = int(len(num_s))
            if n_num >= OUTLIER_MIN_N:
                n_distinct = int(num_s.nunique())
                if n_distinct < OUTLIER_MIN_DISTINCT:
                    if 2 <= n_distinct <= FEW_DISTINCT_MAX:
                        exp = (
                            Explain()
                            .uses([col])
                            .step(
                                "Hitung nilai unik kolom angka",
                                f"Dari {fmt_id(n_num)} baris terisi pada '{col}', hanya ada "
                                f"{fmt_id(n_distinct)} nilai berbeda (batas kategori diskret ≤ "
                                f"{fmt_id(FEW_DISTINCT_MAX)}).",
                            )
                            .rows(n_num)
                            .exclude("nilai kosong", n_rows - n_num)
                        )
                        issues.append(
                            {
                                "id": _stable_id("few_distinct_values", col),
                                "code": "few_distinct_values",
                                "severity": "info",
                                "column": col,
                                "count": n_distinct,
                                "share": round(n_distinct / n_num, 4),
                                "unit": "nilai unik",
                                "message": (
                                    f"Kolom '{col}' hanya punya {fmt_id(n_distinct)} nilai berbeda; "
                                    "mungkin lebih cocok dibaca sebagai kategori."
                                ),
                                "fix": None,
                                "details": {"distinct": n_distinct},
                                "explain": exp.to_dict(),
                            }
                        )
                else:
                    q1 = float(num_s.quantile(0.25))
                    q3 = float(num_s.quantile(0.75))
                    iqr = q3 - q1
                    if iqr > 0:
                        lo, hi = q1 - 1.5 * iqr, q3 + 1.5 * iqr
                        out_count = int(((num_s < lo) | (num_s > hi)).sum())
                        out_share = out_count / n_num
                        if out_count >= OUTLIER_MIN_COUNT and out_share <= OUTLIER_MAX_SHARE:
                            exp = (
                                Explain()
                                .uses([col])
                                .step(
                                    "Hitung batas 1,5×IQR",
                                    f"Q1 = {fmt_id(q1)}, Q3 = {fmt_id(q3)}, IQR = {fmt_id(iqr)}; "
                                    f"batas wajar [{fmt_id(lo)} .. {fmt_id(hi)}]. "
                                    f"Ditemukan {fmt_id(out_count)} nilai di luar rentang "
                                    f"({fmt_id(out_share * 100)}% dari {fmt_id(n_num)} baris terisi).",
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
                                    "share": round(out_share, 4),
                                    "unit": "baris",
                                    "message": (
                                        f"Ada {fmt_id(out_count)} nilai ekstrem (outlier) di kolom "
                                        f"'{col}' di luar rentang {fmt_id(lo)}–{fmt_id(hi)}. "
                                        "Periksa dulu."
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

        # 8. Constant column (R19: accurate wording when missing exists + merge with missing card)
        n_non_null = int(t_series.notna().sum())
        if n_non_null >= 2 and int(t_series.nunique(dropna=True)) == 1:
            constant_cols.append(col)
            only_val = str(t_series.dropna().iloc[0])
            has_missing_vals = n_non_null < n_rows
            existing_missing = next(
                (iss for iss in issues if iss["code"] == "missing" and iss["column"] == col),
                None,
            )
            if existing_missing is not None:
                # R19.3: merge related missing + constant into one card for the same column
                existing_missing["message"] = (
                    f"{existing_missing['message']} Selain itu, semua baris yang terisi "
                    f"({fmt_id(n_non_null)} dari {fmt_id(n_rows)}) hanya bernilai '{only_val}'."
                )
                det = dict(existing_missing.get("details") or {})
                det["mergedCodes"] = ["missing", "constant"]
                det["constantValue"] = only_val
                existing_missing["details"] = det
                existing_missing["explain"]["steps"].append(
                    {
                        "label": "Periksa nilai unik baris terisi",
                        "detail": (
                            f"Seluruh {fmt_id(n_non_null)} baris terisi di '{col}' "
                            f"bernilai sama ('{only_val}')."
                        ),
                    }
                )
            else:
                const_msg = (
                    f"Kolom '{col}' hanya punya satu nilai ('{only_val}') di semua baris yang "
                    f"terisi ({fmt_id(n_non_null)} dari {fmt_id(n_rows)})."
                    if has_missing_vals
                    else f"Kolom '{col}' hanya punya satu nilai ('{only_val}') di seluruh baris."
                )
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
                        "count": 1,
                        "share": round(1 / n_cols, 4),
                        "unit": "kolom",
                        "message": const_msg,
                        "fix": None,
                        "explain": exp.to_dict(),
                    }
                )

        # 9. ID-like column (R12: share vs filled rows; R18: duplicate_ids info issue)
        col_issue_codes = {i["code"] for i in issues if i["column"] == col}
        is_id_col = not (col_issue_codes & {"mixed_date_formats", "mixed_number_formats"}) and _is_id_like(
            dedup_non_empty[col], col_type, col_name=col
        )
        if is_id_col:
            id_like_cols.append(col)
            uniq_n = int(t_series.nunique(dropna=True))
            denom = int(t_series.notna().sum())
            share_id = round(uniq_n / denom, 4) if denom > 0 else 0.0
            exp = (
                Explain()
                .uses([col])
                .step(
                    "Periksa rasio keunikan",
                    f"{fmt_id(uniq_n)} nilai unik dari {fmt_id(denom)} baris terisi "
                    f"({fmt_id(share_id * 100)}%); ditandai seperti ID.",
                )
                .rows(denom)
                .exclude("nilai kosong", n_rows - denom)
            )
            issues.append(
                {
                    "id": _stable_id("id_like", col),
                    "code": "id_like",
                    "severity": "info",
                    "column": col,
                    "count": uniq_n,
                    "share": share_id,
                    "unit": "baris",
                    "message": (
                        f"Kolom '{col}' hampir seluruhnya unik ({fmt_id(uniq_n)} dari "
                        f"{fmt_id(denom)} baris terisi, seperti ID) dan tidak dimasukkan ke "
                        "temuan otomatis."
                    ),
                    "fix": None,
                    "explain": exp.to_dict(),
                }
            )
            # R18: report duplicate IDs without exposing ID values in message/logs (D24)
            vc_id = t_series.dropna().value_counts()
            dup_ids = vc_id[vc_id > 1]
            if len(dup_ids) > 0:
                n_dup_ids = int(len(dup_ids))
                n_dup_rows = int(dup_ids.sum())
                sample_dup = ", ".join(f"{k} ({fmt_id(int(v))} baris)" for k, v in list(dup_ids.items())[:3])
                exp_dup = (
                    Explain()
                    .uses([col])
                    .step(
                        "Hitung frekuensi tiap ID",
                        f"Ditemukan {fmt_id(n_dup_ids)} nilai ID yang muncul lebih dari sekali "
                        f"({fmt_id(n_dup_rows)} baris terlibat; contoh: {sample_dup}).",
                    )
                    .rows(denom)
                    .exclude("nilai kosong", n_rows - denom)
                )
                issues.append(
                    {
                        "id": _stable_id("duplicate_ids", col),
                        "code": "duplicate_ids",
                        "severity": "info",
                        "column": col,
                        "count": n_dup_rows,
                        "share": round(n_dup_rows / denom, 4) if denom > 0 else 0.0,
                        "unit": "baris",
                        "message": (
                            f"{fmt_id(n_dup_ids)} ID pada kolom '{col}' muncul lebih dari sekali "
                            f"({fmt_id(n_dup_rows)} baris terlibat)."
                        ),
                        "fix": None,
                        "details": {"duplicateIdCount": n_dup_ids, "involvedRows": n_dup_rows},
                        "explain": exp_dup.to_dict(),
                    }
                )

        # 10. High dispersion (R6.2 + R19.2: column-level issue, unit='kolom')
        if col_type == "numeric" and not is_id_col and col not in constant_cols:
            num_s = t_series.dropna()
            n_num = int(len(num_s))
            if n_num >= OUTLIER_MIN_N:
                med_val = float(num_s.median())
                max_val = float(num_s.max())
                if med_val > 0 and (max_val / med_val) > HIGH_DISPERSION_RATIO:
                    ratio_disp = max_val / med_val
                    exp = (
                        Explain()
                        .uses([col])
                        .step(
                            "Bandingkan maksimum dan median",
                            f"Maksimum '{col}' = {fmt_id(max_val)} vs median = {fmt_id(med_val)} "
                            f"(rasio {fmt_id(ratio_disp)}×).",
                        )
                        .rows(n_num)
                        .exclude("nilai kosong", n_rows - n_num)
                    )
                    issues.append(
                        {
                            "id": _stable_id("high_dispersion", col),
                            "code": "high_dispersion",
                            "severity": "info",
                            "column": col,
                            "count": 1,
                            "share": round(1 / n_cols, 4),
                            "unit": "kolom",
                            "message": (
                                f"Kolom '{col}' memiliki sebaran sangat lebar "
                                f"(maks {fmt_id(max_val)} vs median {fmt_id(med_val)}); "
                                "kemungkinan mencampur satuan berbeda."
                            ),
                            "fix": None,
                            "details": {"max": max_val, "median": med_val, "ratio": round(ratio_disp, 2)},
                            "explain": exp.to_dict(),
                        }
                    )

    # --- Pairwise derived / duplicate numeric column detection (R4) ---
    measure_cols = [
        c
        for c in typed.columns
        if types.get(c) == "numeric"
        and c not in empty_cols
        and c not in constant_cols
        and c not in id_like_cols
    ]
    if len(measure_cols) >= 2:
        corr_mat = typed[measure_cols].corr(numeric_only=True)
        for i, c1 in enumerate(measure_cols):
            for c2 in measure_cols[i + 1 :]:
                r_raw = corr_mat.loc[c1, c2]
                if pd.isna(r_raw) or abs(float(r_raw)) < DERIVED_MIN_ABS_R:
                    continue
                pair = typed[[c1, c2]].dropna()
                n_pair = int(len(pair))
                if n_pair < DERIVED_MIN_N:
                    continue
                a = pair[c1].to_numpy(dtype=float)
                b = pair[c2].to_numpy(dtype=float)
                if np.allclose(a, b, rtol=1e-9, atol=1e-12):
                    exp = (
                        Explain()
                        .uses([c1, c2])
                        .step(
                            "Bandingkan nilai pasangan kolom",
                            f"Pada seluruh {fmt_id(n_pair)} baris terisi, '{c1}' dan '{c2}' identik.",
                        )
                        .rows(n_pair)
                        .exclude(f"nilai {c1} atau {c2} kosong", n_rows - n_pair)
                    )
                    issues.append(
                        {
                            "id": _stable_id("duplicate_column", f"{c1}:{c2}"),
                            "code": "duplicate_column",
                            "severity": "info",
                            "column": c2,
                            "count": 1,
                            "share": round(1 / n_cols, 4),
                            "unit": "kolom",
                            "message": (
                                f"Kolom '{c2}' identik dengan '{c1}' pada seluruh "
                                f"{fmt_id(n_pair)} baris terisi."
                            ),
                            "fix": None,
                            "details": {"columnA": c1, "columnB": c2, "n": n_pair},
                            "explain": exp.to_dict(),
                        }
                    )
                    continue
                nz = a != 0
                if int(nz.sum()) >= 10:
                    ratios = b[nz] / a[nz]
                    mean_ratio = float(np.mean(ratios))
                    std_ratio = float(np.std(ratios))
                    if abs(mean_ratio) > 0 and (std_ratio / abs(mean_ratio)) < DERIVED_MAX_RATIO_CV:
                        n_nz = int(nz.sum())
                        exp = (
                            Explain()
                            .uses([c1, c2])
                            .step(
                                "Periksa rasio pasangan kolom",
                                f"Pada {fmt_id(n_nz)} baris berpasangan, rasio '{c2}/{c1}' "
                                f"konstan ≈ {fmt_id(mean_ratio, 2)} (CV < 1%).",
                            )
                            .rows(n_pair)
                            .exclude(f"nilai {c1} atau {c2} kosong", n_rows - n_pair)
                        )
                        issues.append(
                            {
                                "id": _stable_id("derived_column", f"{c1}:{c2}"),
                                "code": "derived_column",
                                "severity": "info",
                                "column": c2,
                                "count": 1,
                                "share": round(1 / n_cols, 4),
                                "unit": "kolom",
                                "message": (
                                    f"Kolom '{c2}' tampak turunan dari '{c1}' "
                                    f"(selalu ≈ {fmt_id(mean_ratio, 2)} × {c1}, {fmt_id(n_pair)} baris)."
                                ),
                                "fix": None,
                                "details": {
                                    "columnA": c1,
                                    "columnB": c2,
                                    "ratio": round(mean_ratio, 4),
                                    "n": n_pair,
                                },
                                "explain": exp.to_dict(),
                            }
                        )

    # R16: optional combine_date_time when there is exactly 1 datetime and 1 time column
    dt_cols_list = [c for c in typed.columns if types.get(c) == "datetime" and c not in empty_cols]
    time_cols_list = [c for c in typed.columns if types.get(c) == "time" and c not in empty_cols]
    if len(dt_cols_list) == 1 and len(time_cols_list) == 1:
        dt_c, tm_c = dt_cols_list[0], time_cols_list[0]
        target_c = f"{dt_c}_waktu"
        if target_c not in typed.columns:
            fix = {
                "fix": "combine_date_time",
                "params": {"dateColumn": dt_c, "timeColumn": tm_c, "targetColumn": target_c},
            }
            exp_dt = (
                Explain()
                .uses([dt_c, tm_c])
                .step(
                    "Deteksi kolom tanggal dan jam terpisah",
                    f"Terdapat tepat satu kolom tanggal ('{dt_c}') dan satu kolom jam ('{tm_c}'); "
                    f"opsional dapat digabung menjadi '{target_c}'.",
                )
                .rows(n_rows)
            )
            issues.append(
                {
                    "id": _stable_id("separate_date_time", tm_c, fix["params"]),
                    "code": "separate_date_time",
                    "severity": "info",
                    "column": tm_c,
                    "count": 2,
                    "share": round(2 / n_cols, 4),
                    "unit": "kolom",
                    "message": (
                        f"Kolom tanggal '{dt_c}' dan jam '{tm_c}' terpisah; "
                        "Anda bisa menggabungkannya menjadi satu kolom datetime (opsional)."
                    ),
                    "fix": fix,
                    "details": {"dateColumn": dt_c, "timeColumn": tm_c, "targetColumn": target_c},
                    "explain": exp_dt.to_dict(),
                }
            )

    for iss in issues:
        iss.setdefault("unit", "baris")
    issues.sort(key=lambda x: (SEVERITY_ORDER.get(x["severity"], 9), -int(x["count"]), x["column"] or ""))
    return {
        "summary": {"rows": n_rows, "columns": n_cols, "completenessPct": comp},
        "issues": issues,
        "idLikeColumns": id_like_cols,
        "constantColumns": constant_cols,
    }
