"""Deterministic, replayable step-based cleaning pipeline (U2.1, D17-D19).

Contract:
- Pure functions: never mutate raw, typed, or types.
- Replaying the same step list on the same input always produces the exact same DataFrames.
- Every step returns an impact report with rowsBefore/After, columnsBefore/After, changedCells,
  completenessBefore/After, Indonesian summary message, and Explain payload.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from .cleaner import completeness_pct
from .errors import AppError
from .explain import Explain, fmt_id
from .loader import ColType, _clean_number_text, parse_number
from .quality import _fold_text

MAX_STEPS = 20

KNOWN_FIXES = {
    "trim_whitespace",
    "normalize_case_variants",
    "drop_duplicates",
    "drop_empty_columns",
    "drop_empty_rows",
    "drop_columns",
    "drop_rows_missing",
    "fill_missing",
    "unify_date_format",
    "unify_number_format",
    "combine_date_time",
}

_DAY_FIRST_FMTS = (
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%d/%m/%y",
    "%m/%d/%Y",
    "%m-%d-%Y",
)
_MONTH_FIRST_FMTS = (
    "%m/%d/%Y",
    "%m-%d-%Y",
    "%d/%m/%Y",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%d/%m/%y",
)
_EXTRA_DATE_FMTS = (
    "%Y/%m/%d",
    "%a, %b %d, %Y",
    "%b %d, %Y",
    "%d %b %Y",
    "%d %B %Y",
    "%B %d, %Y",
)


@dataclass(frozen=True)
class CleaningStep:
    id: str
    fix: str
    params: dict[str, Any] = field(default_factory=dict)


@dataclass
class ReplayResult:
    raw: pd.DataFrame
    typed: pd.DataFrame
    types: dict[str, ColType]
    impacts: list[dict[str, Any]]
    before: dict[str, int]
    after: dict[str, int]


def _require_col(df: pd.DataFrame, col: Any) -> str:
    if not isinstance(col, str) or col not in df.columns:
        raise AppError("FIX_NOT_APPLICABLE", f"Kolom '{col}' tidak ditemukan di data saat ini.", 422)
    return col


def _parse_single_date(val: str, day_first: bool) -> pd.Timestamp | None:
    s = val.strip()
    if not s:
        return None
    # ISO8601 first
    ts = pd.to_datetime(s, format="ISO8601", errors="coerce")
    if pd.notna(ts):
        return pd.Timestamp(ts)
    fmts = (_DAY_FIRST_FMTS if day_first else _MONTH_FIRST_FMTS) + _EXTRA_DATE_FMTS
    for fmt in fmts:
        ts = pd.to_datetime(s, format=fmt, errors="coerce")
        if pd.notna(ts):
            return pd.Timestamp(ts)
    return None


def _parse_mixed_number(val: str, default_decimal: str) -> float | None:
    cleaned = _clean_number_text(val)
    if cleaned is None:
        return None
    body = cleaned.lstrip("+-")
    has_c, has_d = "," in body, "." in body
    if has_c and has_d:
        dec = "," if body.rfind(",") > body.rfind(".") else "."
    elif has_c:
        parts = body.split(",")
        dec = "." if len(parts) > 2 else ("," if len(parts[-1]) != 3 else default_decimal)
    elif has_d:
        parts = body.split(".")
        dec = "," if len(parts) > 2 else ("." if len(parts[-1]) != 3 else default_decimal)
    else:
        dec = default_decimal
    return parse_number(val, dec)


def apply_step(
    raw: pd.DataFrame,
    typed: pd.DataFrame,
    types: dict[str, ColType],
    fix: str,
    params: dict[str, Any] | None = None,
    default_decimal: str = ".",
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, ColType], dict[str, Any]]:
    """Apply one pure cleaning fix and return (new_raw, new_typed, new_types, impact)."""
    if fix not in KNOWN_FIXES:
        raise AppError("FIX_UNKNOWN", f"Jenis perbaikan '{fix}' tidak dikenal.", 422)

    p = dict(params or {})
    r_out = raw.copy(deep=True)
    t_out = typed.copy(deep=True)
    types_out: dict[str, ColType] = dict(types)

    rows_before = int(len(t_out))
    cols_before = int(len(t_out.columns))
    comp_before = completeness_pct(t_out)
    changed_cells = 0
    exp = Explain()

    if fix == "trim_whitespace":
        target = p.get("columns", "all")
        if target == "all":
            cols = list(r_out.columns)
        elif isinstance(target, list):
            cols = [_require_col(r_out, c) for c in target]
        else:
            raise AppError(
                "FIX_NOT_APPLICABLE", "Parameter 'columns' harus daftar nama kolom atau 'all'.", 422
            )
        exp.uses(cols)
        for c in cols:
            s = r_out[c].astype("string")
            non_null = s.notna()
            stripped = s.str.strip()
            diff = int((non_null & (s != stripped)).sum())
            if diff > 0:
                changed_cells += diff
                r_out[c] = stripped
                if types_out.get(c) in ("categorical", "text"):
                    t_out[c] = stripped
        exp.step(
            "Hapus spasi awal dan akhir",
            f"Memangkas spasi/tab di awal dan akhir nilai pada {fmt_id(len(cols))} kolom; "
            f"{fmt_id(changed_cells)} sel berubah.",
        ).rows(rows_before)
        msg = (
            f"{fmt_id(changed_cells)} sel dirapikan spasinya."
            if changed_cells > 0
            else "Tidak ada yang berubah."
        )

    elif fix == "normalize_case_variants":
        col = _require_col(t_out, p.get("column"))
        if types_out.get(col) not in ("categorical", "text"):
            raise AppError(
                "FIX_NOT_APPLICABLE",
                f"Penyeragaman huruf hanya untuk kolom kategori/teks, bukan {types_out.get(col)}.",
                422,
            )
        canonical_mode = p.get("canonical", "most_common")
        if canonical_mode not in ("most_common", "title"):
            raise AppError(
                "FIX_NOT_APPLICABLE", "Parameter 'canonical' harus 'most_common' atau 'title'.", 422
            )

        s = r_out[col].astype("string").str.strip()
        vc = s.dropna().value_counts()
        groups: dict[str, list[tuple[str, int]]] = {}
        for val_str, cnt in vc.items():
            key = _fold_text(str(val_str))
            groups.setdefault(key, []).append((str(val_str), int(cnt)))

        mapping: dict[str, str] = {}
        for forms in groups.values():
            if len(forms) < 2:
                continue
            if canonical_mode == "title":
                forms_sorted = sorted(forms, key=lambda x: (-x[1], x[0]))
                winner = forms_sorted[0][0].title()
            else:
                # Most common; ties broken alphabetically
                forms_sorted = sorted(forms, key=lambda x: (-x[1], x[0]))
                winner = forms_sorted[0][0]
            for form_val, _ in forms:
                if form_val != winner:
                    mapping[form_val] = winner

        if mapping:
            mask = s.isin(mapping.keys())
            changed_cells = int(mask.sum())
            replaced = s.map(lambda v: mapping.get(v, v) if pd.notna(v) else v).astype("string")
            r_out[col] = replaced
            t_out[col] = replaced

        exp.uses([col]).step(
            "Seragamkan varian huruf",
            f"Menyamakan penulisan varian huruf di kolom '{col}' dengan aturan '{canonical_mode}'; "
            f"{fmt_id(changed_cells)} sel diubah.",
        ).rows(rows_before)
        msg = (
            f"{fmt_id(changed_cells)} sel pada '{col}' diseragamkan penulisannya."
            if changed_cells > 0
            else "Tidak ada yang berubah."
        )

    elif fix == "drop_duplicates":
        # Compare raw_view on string cols and typed on numeric/datetime cols so
        # whitespace-only differences are NOT treated as exact duplicates before trim_whitespace.
        cmp_cols: dict[str, pd.Series] = {}
        for c in t_out.columns:
            if types_out.get(c) in ("categorical", "text") and c in r_out.columns:
                cmp_cols[c] = r_out[c]
            else:
                cmp_cols[c] = t_out[c]
        cmp_df = pd.DataFrame(cmp_cols, index=t_out.index)
        empty_mask = t_out.isna().all(axis=1)
        dup_mask = (~empty_mask) & cmp_df.duplicated(keep="first")
        removed = int(dup_mask.sum())
        if removed > 0:
            keep_mask = ~dup_mask
            r_out = r_out.loc[keep_mask].reset_index(drop=True)
            t_out = t_out.loc[keep_mask].reset_index(drop=True)
            changed_cells = removed * cols_before
        exp.uses(list(t_out.columns)).step(
            "Hapus baris duplikat persis",
            f"Mempertahankan kemunculan pertama dan menghapus {fmt_id(removed)} baris duplikat.",
        ).rows(len(t_out)).exclude("baris duplikat", removed)
        msg = f"{fmt_id(removed)} baris duplikat dihapus." if removed > 0 else "Tidak ada yang berubah."

    elif fix == "drop_empty_columns":
        empty_cols = [c for c in t_out.columns if bool(t_out[c].isna().all())]
        if empty_cols:
            r_out = r_out.drop(columns=empty_cols)
            t_out = t_out.drop(columns=empty_cols)
            for c in empty_cols:
                types_out.pop(c, None)
            changed_cells = len(empty_cols) * rows_before
        exp.uses(empty_cols).step(
            "Hapus kolom kosong penuh",
            f"Menghapus {fmt_id(len(empty_cols))} kolom yang seluruh nilainya kosong.",
        ).rows(rows_before)
        msg = f"{fmt_id(len(empty_cols))} kolom kosong dihapus." if empty_cols else "Tidak ada yang berubah."

    elif fix == "drop_empty_rows":
        empty_mask = t_out.isna().all(axis=1)
        removed = int(empty_mask.sum())
        if removed > 0:
            keep = ~empty_mask
            r_out = r_out.loc[keep].reset_index(drop=True)
            t_out = t_out.loc[keep].reset_index(drop=True)
            changed_cells = removed * cols_before
        exp.uses(list(t_out.columns)).step(
            "Hapus baris kosong penuh",
            f"Menghapus {fmt_id(removed)} baris yang seluruh selnya kosong.",
        ).rows(len(t_out)).exclude("baris kosong penuh", removed)
        msg = f"{fmt_id(removed)} baris kosong dihapus." if removed > 0 else "Tidak ada yang berubah."

    elif fix == "drop_columns":
        target = p.get("columns")
        if not isinstance(target, list) or not target:
            raise AppError(
                "FIX_NOT_APPLICABLE", "Parameter 'columns' harus daftar kolom yang tidak kosong.", 422
            )
        cols = [_require_col(t_out, c) for c in target]
        r_out = r_out.drop(columns=cols)
        t_out = t_out.drop(columns=cols)
        for c in cols:
            types_out.pop(c, None)
        changed_cells = len(cols) * rows_before
        exp.uses(cols).step(
            "Hapus kolom terpilih",
            f"Menghapus {fmt_id(len(cols))} kolom: {', '.join(cols)}.",
        ).rows(rows_before)
        msg = f"{fmt_id(len(cols))} kolom ({', '.join(cols)}) dihapus."

    elif fix == "drop_rows_missing":
        target = p.get("columns", "any")
        if target == "any":
            cols = list(t_out.columns)
            miss_mask = t_out.isna().any(axis=1)
        elif isinstance(target, list) and target:
            cols = [_require_col(t_out, c) for c in target]
            miss_mask = t_out[cols].isna().any(axis=1)
        else:
            raise AppError("FIX_NOT_APPLICABLE", "Parameter 'columns' harus daftar kolom atau 'any'.", 422)
        removed = int(miss_mask.sum())
        if removed > 0:
            keep = ~miss_mask
            r_out = r_out.loc[keep].reset_index(drop=True)
            t_out = t_out.loc[keep].reset_index(drop=True)
            changed_cells = removed * cols_before
        exp.uses(cols).step(
            "Hapus baris bernilai kosong",
            f"Menghapus {fmt_id(removed)} baris yang memiliki nilai kosong.",
        ).rows(len(t_out)).exclude("baris dengan nilai kosong", removed)
        msg = (
            f"{fmt_id(removed)} baris dengan nilai kosong dihapus."
            if removed > 0
            else "Tidak ada yang berubah."
        )

    elif fix == "fill_missing":
        col_param = p.get("column", "all_numeric")
        strategy = p.get("strategy")
        if strategy not in ("mean", "median", "mode", "constant"):
            raise AppError(
                "FIX_NOT_APPLICABLE",
                "Strategi isi kosong harus salah satu dari: mean, median, mode, constant.",
                422,
            )

        if col_param == "all_numeric":
            if strategy not in ("mean", "median", "constant"):
                raise AppError(
                    "FIX_NOT_APPLICABLE",
                    "Untuk 'all_numeric', gunakan strategi mean, median, atau constant.",
                    422,
                )
            target_cols = [c for c in t_out.columns if types_out.get(c) == "numeric"]
        else:
            single = _require_col(t_out, col_param)
            if strategy in ("mean", "median") and types_out.get(single) != "numeric":
                raise AppError(
                    "FIX_NOT_APPLICABLE",
                    f"Strategi '{strategy}' hanya untuk kolom angka, bukan {types_out.get(single)}.",
                    422,
                )
            target_cols = [single]

        fill_const = p.get("value")
        if strategy == "constant" and fill_const is None:
            raise AppError("FIX_NOT_APPLICABLE", "Strategi 'constant' membutuhkan parameter 'value'.", 422)

        for c in target_cols:
            na_mask = t_out[c].isna()
            n_na = int(na_mask.sum())
            if n_na == 0:
                continue
            if strategy == "mean":
                s_valid = t_out[c].dropna()
                if s_valid.empty:
                    continue
                fill_val: Any = float(s_valid.mean())
            elif strategy == "median":
                s_valid = t_out[c].dropna()
                if s_valid.empty:
                    continue
                fill_val = float(s_valid.median())
            elif strategy == "mode":
                modes = t_out[c].dropna().mode()
                if modes.empty:
                    continue
                fill_val = modes.iloc[0]
            else:
                if types_out.get(c) == "numeric":
                    try:
                        fill_val = float(fill_const)
                    except (TypeError, ValueError) as exc:
                        raise AppError(
                            "FIX_NOT_APPLICABLE",
                            f"Nilai '{fill_const}' bukan angka yang valid untuk kolom '{c}'.",
                            422,
                        ) from exc
                else:
                    fill_val = str(fill_const)

            t_out.loc[na_mask, c] = fill_val
            r_out.loc[na_mask, c] = str(fill_val)
            changed_cells += n_na

        exp.uses(target_cols).step(
            f"Isi nilai kosong ({strategy})",
            f"Mengisi {fmt_id(changed_cells)} sel kosong pada {fmt_id(len(target_cols))} kolom "
            f"dengan strategi '{strategy}'.",
        ).rows(rows_before)
        has_cat_target = any(types_out.get(c) in ("categorical", "text") for c in target_cols)
        if changed_cells > 0:
            msg = f"{fmt_id(changed_cells)} sel kosong diisi dengan {strategy}."
            if has_cat_target:
                msg += " Peringatan: ini menambah nilai yang tidak ada di data asli."
        else:
            msg = "Tidak ada yang berubah."

    elif fix == "unify_date_format":
        col = _require_col(t_out, p.get("column"))
        day_first = bool(p.get("dayFirst", True))
        raw_s = r_out[col].astype("string")
        parsed_vals: list[Any] = []
        unified_raw: list[Any] = []
        failed = 0
        for v in raw_s.tolist():
            if pd.isna(v) or not str(v).strip():
                parsed_vals.append(pd.NaT)
                unified_raw.append(pd.NA)
                continue
            ts = _parse_single_date(str(v), day_first)
            if ts is None:
                failed += 1
                parsed_vals.append(pd.NaT)
                unified_raw.append(pd.NA)
            else:
                iso_str = ts.strftime("%Y-%m-%d")
                if iso_str != str(v).strip():
                    changed_cells += 1
                parsed_vals.append(ts)
                unified_raw.append(iso_str)

        t_out[col] = pd.Series(parsed_vals, index=t_out.index, dtype="datetime64[ns]")
        r_out[col] = pd.Series(unified_raw, index=r_out.index, dtype="string")
        types_out[col] = "datetime"
        valid_count = int(t_out[col].notna().sum())
        exp.uses([col]).step(
            "Seragamkan format tanggal",
            f"Membaca ulang kolom '{col}' dari teks mentah (hari-dulu={day_first}); "
            f"{fmt_id(changed_cells)} sel diseragamkan ke YYYY-MM-DD, {fmt_id(failed)} gagal.",
        ).rows(valid_count).exclude("kosong atau gagal dibaca", rows_before - valid_count)
        msg = (
            f"{fmt_id(changed_cells)} nilai tanggal di '{col}' diseragamkan."
            if changed_cells > 0
            else "Tidak ada yang berubah."
        )

    elif fix == "unify_number_format":
        col = _require_col(t_out, p.get("column"))
        raw_s = r_out[col].astype("string")
        parsed_nums: list[Any] = []
        unified_raw_nums: list[Any] = []
        failed = 0
        for v in raw_s.tolist():
            if pd.isna(v) or not str(v).strip():
                parsed_nums.append(float("nan"))
                unified_raw_nums.append(pd.NA)
                continue
            num = _parse_mixed_number(str(v), default_decimal)
            if num is None:
                failed += 1
                parsed_nums.append(float("nan"))
                unified_raw_nums.append(pd.NA)
            else:
                norm_str = f"{num:g}"
                if norm_str != str(v).strip():
                    changed_cells += 1
                parsed_nums.append(num)
                unified_raw_nums.append(norm_str)

        t_out[col] = pd.Series(parsed_nums, index=t_out.index, dtype="float64")
        r_out[col] = pd.Series(unified_raw_nums, index=r_out.index, dtype="string")
        types_out[col] = "numeric"
        valid_count = int(t_out[col].notna().sum())
        exp.uses([col]).step(
            "Seragamkan format angka",
            f"Membaca ulang kolom '{col}' dari teks mentah; "
            f"{fmt_id(changed_cells)} sel diseragamkan, {fmt_id(failed)} gagal dibaca.",
        ).rows(valid_count).exclude("kosong atau gagal dibaca", rows_before - valid_count)
        msg = (
            f"{fmt_id(changed_cells)} nilai angka di '{col}' diseragamkan."
            if changed_cells > 0
            else "Tidak ada yang berubah."
        )

    elif fix == "combine_date_time":
        dt_col = _require_col(t_out, p.get("dateColumn"))
        tm_col = _require_col(t_out, p.get("timeColumn"))
        target_col = str(p.get("targetColumn") or f"{dt_col}_waktu")
        if target_col in t_out.columns:
            raise AppError("FIX_NOT_APPLICABLE", f"Kolom '{target_col}' sudah ada.", 422)
        dt_part = pd.to_datetime(t_out[dt_col], errors="coerce").dt.strftime("%Y-%m-%d")
        tm_part = t_out[tm_col].astype("string").str.strip()
        combined_str = pd.Series(pd.NA, index=t_out.index, dtype="string")
        both_ok = dt_part.notna() & tm_part.notna() & (tm_part != "")
        combined_str.loc[both_ok] = dt_part.loc[both_ok] + " " + tm_part.loc[both_ok]
        combined_dt = pd.to_datetime(combined_str, errors="coerce")
        valid_count = int(combined_dt.notna().sum())
        t_out[target_col] = combined_dt
        r_out[target_col] = combined_dt.dt.strftime("%Y-%m-%d %H:%M:%S").astype("string")
        types_out[target_col] = "datetime"
        changed_cells = valid_count
        exp.uses([dt_col, tm_col]).step(
            "Gabungkan tanggal dan jam",
            f"Membuat kolom datetime baru '{target_col}' dari '{dt_col}' + '{tm_col}' "
            f"({fmt_id(valid_count)} baris berhasil digabungkan).",
        ).rows(valid_count).exclude("tanggal atau jam kosong", rows_before - valid_count)
        msg = (
            f"Kolom '{target_col}' dibuat dari '{dt_col}' dan '{tm_col}' ({fmt_id(valid_count)} baris)."
            if valid_count > 0
            else "Tidak ada baris yang dapat digabungkan."
        )

    impact = {
        "rowsBefore": rows_before,
        "rowsAfter": int(len(t_out)),
        "columnsBefore": cols_before,
        "columnsAfter": int(len(t_out.columns)),
        "changedCells": int(changed_cells),
        "completenessBefore": comp_before,
        "completenessAfter": completeness_pct(t_out),
        "message": msg,
        "explain": exp.to_dict(),
    }
    return r_out, t_out, types_out, impact


def replay(
    raw: pd.DataFrame,
    typed: pd.DataFrame,
    types: dict[str, ColType],
    steps: list[CleaningStep],
    default_decimal: str = ".",
) -> ReplayResult:
    """Deterministically replay a sequence of CleaningSteps on immutable originals."""
    cur_raw = raw.copy(deep=True)
    cur_typed = typed.copy(deep=True)
    cur_types: dict[str, ColType] = dict(types)
    before = {"rows": int(len(cur_typed)), "columns": int(len(cur_typed.columns))}
    impacts: list[dict[str, Any]] = []

    for step in steps:
        cur_raw, cur_typed, cur_types, impact = apply_step(
            cur_raw, cur_typed, cur_types, step.fix, step.params, default_decimal=default_decimal
        )
        impacts.append({"id": step.id, "fix": step.fix, "params": step.params, "impact": impact})

    after = {"rows": int(len(cur_typed)), "columns": int(len(cur_typed.columns))}
    return ReplayResult(
        raw=cur_raw,
        typed=cur_typed,
        types=cur_types,
        impacts=impacts,
        before=before,
        after=after,
    )


def new_step(fix: str, params: dict[str, Any] | None = None) -> CleaningStep:
    return CleaningStep(id=uuid.uuid4().hex[:10], fix=fix, params=dict(params or {}))
