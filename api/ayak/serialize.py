from __future__ import annotations

from typing import Any

import pandas as pd


def preview_records(df: pd.DataFrame, n: int = 10) -> list[dict[str, Any]]:
    out = df.head(n).copy()
    for c in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[c]):
            non_null = out[c].dropna()
            has_time = (non_null != non_null.dt.normalize()).any() if not non_null.empty else False
            out[c] = out[c].dt.strftime("%Y-%m-%d %H:%M" if has_time else "%Y-%m-%d")
    out = out.astype(object).where(out.notna(), None)
    return out.to_dict("records")
