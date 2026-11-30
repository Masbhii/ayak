from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from .analyzer import ColRole
from .cleaner import MissingStrategy
from .loader import ColType


class CamelModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class HealthResponse(CamelModel):
    status: str
    version: str


class ColumnMeta(CamelModel):
    name: str
    original_name: str
    type: ColType
    role: ColRole = "dimension"
    missing: int
    missing_pct: float


class WarningItem(CamelModel):
    code: str
    column: str | None = None
    message: str


class CleaningOptionsSchema(CamelModel):
    drop_empty_columns: bool = False
    drop_duplicates: bool = False
    missing: MissingStrategy = "leave"


class ShapeSchema(CamelModel):
    rows: int
    columns: int


class DatasetMeta(CamelModel):
    dataset_id: str
    source: Literal["upload", "sample"]
    filename: str
    encoding: str
    delimiter: str
    rows_original: int
    columns: list[ColumnMeta]
    completeness_pct: float
    warnings: list[WarningItem]
    cleaning: CleaningOptionsSchema
    cleaning_steps: int = 0
    version: int = 1
    view: ShapeSchema
    preview: list[dict[str, Any]]


class TypeOverrideRequest(CamelModel):
    overrides: dict[str, ColType] = Field(default_factory=dict)
    day_first: bool | None = None


class CleaningReportSchema(CamelModel):
    empty_columns_removed: int
    duplicates_removed: int
    rows_dropped_for_missing: int
    cells_filled: int


class CleaningResponse(CamelModel):
    before: ShapeSchema
    after: ShapeSchema
    report: CleaningReportSchema
    completeness_pct: float


class DateRangeFilter(CamelModel):
    start: str | None = None
    end: str | None = None


class NumericRangeFilter(CamelModel):
    min: float | None = None
    max: float | None = None


class ChartFilters(CamelModel):
    categorical: dict[str, list[str]] | None = None
    categorical_exclude: dict[str, list[str]] | None = None
    date: dict[str, DateRangeFilter] | None = None
    numeric: dict[str, NumericRangeFilter] | None = None


class ChartRequest(CamelModel):
    type: Literal["histogram", "bar", "line"]
    x: str
    y: str | None = None
    agg: Literal["sum", "mean", "median", "count"] = "sum"
    freq: Literal["day", "week", "month"] = "month"
    top_n: int = 15
    trim_top_pct: float | None = None
    log_scale: bool = False
    filters: ChartFilters | None = None


class AutoBoardRequest(CamelModel):
    filters: ChartFilters | None = None


class AskRequest(CamelModel):
    question: str = Field(..., min_length=2, max_length=400)


class ExplainRequest(CamelModel):
    spec: dict[str, Any]


class LlmStatusResponse(CamelModel):
    enabled: bool
    provider: str | None = None
    model: str | None = None


class CleaningStepRequest(CamelModel):
    fix: str
    params: dict[str, Any] = Field(default_factory=dict)
