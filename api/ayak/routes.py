from __future__ import annotations

import re
import threading
import time
from collections import defaultdict, deque
from collections.abc import Callable
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Query, Request, Response, UploadFile

from . import analyzer, board, chart_data, llm
from .cleaner import CleaningOptions, completeness_pct
from .errors import AppError
from .loader import MAX_BYTES, load_csv, reinfer
from .pipeline import MAX_STEPS, apply_step, new_step, replay
from .sample import load_sample_bytes
from .schemas import (
    AskRequest,
    AutoBoardRequest,
    ChartRequest,
    CleaningOptionsSchema,
    CleaningResponse,
    CleaningStepRequest,
    DatasetMeta,
    ExplainRequest,
    HealthResponse,
    LlmStatusResponse,
    TypeOverrideRequest,
)
from .serialize import preview_records
from .store import DatasetSession, DatasetStore

ALLOWED_MIME_TYPES = {"text/csv", "text/plain", "application/csv"}


class RateLimiter:
    """In-memory per-IP sliding-window rate limiter."""

    def __init__(
        self,
        max_requests: int = 20,
        window_seconds: int = 3600,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._max = max_requests
        self._window = window_seconds
        self._clock = clock
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def check(self, key: str) -> None:
        now = self._clock()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > self._window:
                q.popleft()
            if len(q) >= self._max:
                raise AppError(
                    "RATE_LIMITED",
                    "Terlalu banyak unggahan dalam 1 jam. Coba lagi beberapa saat lagi.",
                    429,
                )
            q.append(now)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def get_store(request: Request) -> DatasetStore:
    return request.app.state.store  # type: ignore[no-any-return]


def enforce_upload_rate_limit(request: Request) -> None:
    limiter: RateLimiter = request.app.state.rate_limiter
    limiter.check(_client_ip(request))


def enforce_llm_rate_limit(request: Request) -> None:
    limiter: RateLimiter = request.app.state.llm_rate_limiter
    limiter.check(_client_ip(request))


def _build_meta(session: DatasetSession) -> DatasetMeta:
    view = session.get_view()
    eff_types = session.get_effective_types()
    df = view.df
    roles = analyzer.column_roles(df, eff_types)
    n_rows = len(df)
    columns = []
    for col in df.columns:
        missing = int(df[col].isna().sum())
        missing_pct = round((missing / n_rows) * 100.0, 1) if n_rows else 0.0
        columns.append(
            {
                "name": col,
                "originalName": session.original_names.get(col, col),
                "type": eff_types[col],
                "role": roles.get(col, "dimension"),
                "missing": missing,
                "missingPct": missing_pct,
            }
        )
    return DatasetMeta.model_validate(
        {
            "datasetId": session.dataset_id,
            "source": session.source,
            "filename": session.filename,
            "encoding": session.meta["encoding"],
            "delimiter": session.meta["delimiter"],
            "rowsOriginal": session.meta["rows"],
            "columns": columns,
            "completenessPct": completeness_pct(df),
            "warnings": session.warnings,
            "cleaning": {
                "dropEmptyColumns": session.cleaning.drop_empty_columns,
                "dropDuplicates": session.cleaning.drop_duplicates,
                "missing": session.cleaning.missing,
            },
            "cleaningSteps": len(session.cleaning_steps),
            "version": session.version,
            "view": view.after,
            "preview": preview_records(df),
        }
    )


def _create_session(store: DatasetStore, raw_bytes: bytes, filename: str, source: str) -> DatasetSession:
    loaded = load_csv(raw_bytes)
    session = DatasetSession(
        dataset_id="",
        filename=filename,
        source=source,
        raw=loaded.raw,
        raw_unstripped=loaded.raw_unstripped,
        typed=loaded.typed,
        types=loaded.types,
        original_names=loaded.original_names,
        meta=loaded.meta,
        warnings=loaded.warnings,
    )
    session.dataset_id = store.put(session)
    return session


StoreDep = Annotated[DatasetStore, Depends(get_store)]

router = APIRouter(prefix="/api/v1")


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Liveness check endpoint."""
    return HealthResponse(status="ok", version="1.1.0")


@router.post(
    "/datasets",
    response_model=DatasetMeta,
    status_code=201,
    dependencies=[Depends(enforce_upload_rate_limit)],
)
def upload_dataset(
    file: Annotated[UploadFile, File(...)],
    store: StoreDep,
) -> DatasetMeta:
    filename = file.filename or "dataset.csv"
    is_csv_ext = filename.lower().endswith(".csv")
    is_csv_mime = (file.content_type or "").lower() in ALLOWED_MIME_TYPES
    if not is_csv_ext and not is_csv_mime:
        raise AppError(
            "NOT_CSV",
            "Format berkas harus CSV (.csv).",
            415,
        )
    raw_bytes = file.file.read(MAX_BYTES + 1)
    if len(raw_bytes) > MAX_BYTES:
        raise AppError("FILE_TOO_LARGE", f"Ukuran file melebihi {MAX_BYTES // 1024 // 1024} MB.", 413)
    session = _create_session(store, raw_bytes, filename, "upload")
    return _build_meta(session)


@router.post(
    "/datasets/sample",
    response_model=DatasetMeta,
    status_code=201,
    dependencies=[Depends(enforce_upload_rate_limit)],
)
def create_sample_dataset(store: StoreDep) -> DatasetMeta:
    session = _create_session(store, load_sample_bytes(), "sample_penjualan.csv", "sample")
    return _build_meta(session)


@router.get("/datasets/{dataset_id}", response_model=DatasetMeta)
def get_dataset(dataset_id: str, store: StoreDep) -> DatasetMeta:
    session: DatasetSession = store.get(dataset_id)
    return _build_meta(session)


@router.put("/datasets/{dataset_id}/types", response_model=DatasetMeta)
def override_types(
    dataset_id: str,
    body: TypeOverrideRequest,
    store: StoreDep,
) -> DatasetMeta:
    session: DatasetSession = store.get(dataset_id)
    merged_overrides = {**session.overrides, **body.overrides}
    day_first = session.day_first if body.day_first is None else body.day_first
    typed, types, warnings = reinfer(
        session.raw,
        overrides=merged_overrides,
        day_first=day_first,
        default_decimal=session.meta["defaultDecimal"],
    )
    if session.cleaning_steps:
        replay(
            session.raw_for_quality(),
            typed,
            types,
            session.cleaning_steps,
            default_decimal=str(session.meta.get("defaultDecimal", ".")),
        )
    session.overrides = merged_overrides
    session.day_first = day_first
    session.typed = typed
    session.types = types
    session.warnings = warnings
    session.bump_version()
    return _build_meta(session)


@router.put("/datasets/{dataset_id}/cleaning", response_model=CleaningResponse)
def update_cleaning(
    dataset_id: str,
    body: CleaningOptionsSchema,
    store: StoreDep,
) -> CleaningResponse:
    """Legacy v1.0 shim retained for 1.1.0 compatibility (D18)."""
    session: DatasetSession = store.get(dataset_id)
    session.cleaning_steps = []
    session.cleaning = CleaningOptions(
        drop_empty_columns=body.drop_empty_columns,
        drop_duplicates=body.drop_duplicates,
        missing=body.missing,
    )
    session.bump_version()
    view = session.get_view()
    return CleaningResponse.model_validate(
        {
            "before": view.before,
            "after": view.after,
            "report": view.report,
            "completenessPct": completeness_pct(view.df),
        }
    )


@router.get("/datasets/{dataset_id}/quality")
def get_quality_report(dataset_id: str, store: StoreDep) -> dict[str, Any]:
    session: DatasetSession = store.get(dataset_id)
    report = session.get_quality()
    return {
        **report,
        "original": {
            "rows": int(len(session.typed)),
            "columns": int(len(session.typed.columns)),
            "completenessPct": completeness_pct(session.typed),
        },
        "version": session.version,
    }


@router.get("/datasets/{dataset_id}/cleaning/steps")
def list_cleaning_steps(dataset_id: str, store: StoreDep) -> dict[str, Any]:
    session: DatasetSession = store.get(dataset_id)
    rep = session.get_replay()
    return {
        "steps": rep.impacts,
        "view": rep.after,
        "completenessPct": completeness_pct(rep.typed),
        "version": session.version,
    }


@router.post("/datasets/{dataset_id}/cleaning/steps")
def add_cleaning_step(
    dataset_id: str,
    body: CleaningStepRequest,
    store: StoreDep,
    dry_run: Annotated[bool, Query(alias="dryRun")] = False,
) -> dict[str, Any]:
    session: DatasetSession = store.get(dataset_id)
    if not dry_run and len(session.cleaning_steps) >= MAX_STEPS:
        raise AppError(
            "TOO_MANY_STEPS",
            f"Maksimal {MAX_STEPS} langkah pembersihan per sesi. Urungkan atau mulai ulang dulu.",
            422,
        )
    cur = session.get_replay()
    default_dec = str(session.meta.get("defaultDecimal", "."))
    _, next_typed, _, impact = apply_step(
        cur.raw,
        cur.typed,
        cur.types,
        body.fix,
        body.params,
        default_decimal=default_dec,
    )
    if dry_run:
        return {
            "dryRun": True,
            "fix": body.fix,
            "params": body.params,
            "impact": impact,
            "completenessPct": completeness_pct(next_typed),
            "version": session.version,
        }
    step = new_step(body.fix, body.params)
    session.cleaning_steps.append(step)
    session.bump_version()
    rep = session.get_replay()
    return {
        "dryRun": False,
        "step": rep.impacts[-1],
        "impact": rep.impacts[-1]["impact"],
        "view": rep.after,
        "completenessPct": completeness_pct(rep.typed),
        "version": session.version,
    }


@router.delete("/datasets/{dataset_id}/cleaning/steps/last")
def undo_last_cleaning_step(dataset_id: str, store: StoreDep) -> dict[str, Any]:
    session: DatasetSession = store.get(dataset_id)
    if not session.cleaning_steps:
        raise AppError("NOTHING_TO_UNDO", "Belum ada langkah pembersihan untuk diurungkan.", 409)
    removed = session.cleaning_steps.pop()
    session.bump_version()
    rep = session.get_replay()
    return {
        "undone": {"id": removed.id, "fix": removed.fix, "params": removed.params},
        "steps": rep.impacts,
        "view": rep.after,
        "completenessPct": completeness_pct(rep.typed),
        "version": session.version,
    }


@router.delete("/datasets/{dataset_id}/cleaning/steps")
def reset_cleaning_steps(dataset_id: str, store: StoreDep) -> dict[str, Any]:
    session: DatasetSession = store.get(dataset_id)
    session.cleaning_steps = []
    session.cleaning = CleaningOptions()
    session.bump_version()
    rep = session.get_replay()
    return {
        "steps": [],
        "view": rep.after,
        "completenessPct": completeness_pct(rep.typed),
        "version": session.version,
    }


@router.get("/datasets/{dataset_id}/summary")
def get_summary(dataset_id: str, store: StoreDep) -> dict[str, Any]:
    session: DatasetSession = store.get(dataset_id)
    view = session.get_view()
    return analyzer.summarize(view.df, session.get_effective_types())


@router.get("/datasets/{dataset_id}/columns/{name}/values")
def get_column_values(
    dataset_id: str,
    name: str,
    store: StoreDep,
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
) -> dict[str, Any]:
    session: DatasetSession = store.get(dataset_id)
    view = session.get_view()
    return analyzer.column_values(view.df, session.get_effective_types(), name, limit=limit)


@router.post("/datasets/{dataset_id}/chart")
def build_chart_spec(
    dataset_id: str,
    body: ChartRequest,
    store: StoreDep,
) -> dict[str, Any]:
    session: DatasetSession = store.get(dataset_id)
    view = session.get_view()
    req_dict = body.model_dump(by_alias=True, exclude_none=True)
    return chart_data.build_chart(view.df, session.get_effective_types(), req_dict)


@router.delete("/datasets/{dataset_id}", status_code=204)
def delete_dataset(dataset_id: str, store: StoreDep) -> Response:
    store.delete(dataset_id)
    return Response(status_code=204)


@router.get("/datasets/{dataset_id}/insights")
def get_insights(dataset_id: str, store: StoreDep) -> dict[str, Any]:
    session: DatasetSession = store.get(dataset_id)
    view = session.get_view()
    return {
        "items": session.get_insights(),
        "computedOn": view.after,
        "version": session.version,
    }


@router.post("/datasets/{dataset_id}/board/auto")
def get_auto_board(
    dataset_id: str,
    store: StoreDep,
    body: AutoBoardRequest | None = None,
) -> dict[str, Any]:
    session: DatasetSession = store.get(dataset_id)
    view = session.get_view()
    filters_dict = (
        body.filters.model_dump(by_alias=True, exclude_none=True) if body and body.filters else None
    )
    return board.build_auto_board(view.df, session.get_effective_types(), filters_dict)


@router.get("/datasets/{dataset_id}/export")
def export_cleaned_csv(dataset_id: str, store: StoreDep) -> Response:
    session: DatasetSession = store.get(dataset_id)
    view = session.get_view()
    csv_text = view.df.to_csv(index=False)
    safe_base = re.sub(r"[^0-9A-Za-z._-]+", "_", session.filename).strip("_") or "dataset.csv"
    if not safe_base.lower().endswith(".csv"):
        safe_base = f"{safe_base}.csv"
    return Response(
        content=csv_text.encode("utf-8-sig"),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="ayak_{safe_base}"'},
    )


@router.get("/llm/status", response_model=LlmStatusResponse)
def get_llm_status() -> LlmStatusResponse:
    return LlmStatusResponse.model_validate(llm.llm_status())


@router.post(
    "/datasets/{dataset_id}/ask",
    dependencies=[Depends(enforce_llm_rate_limit)],
)
def ask_dataset_chart(
    dataset_id: str,
    body: AskRequest,
    store: StoreDep,
) -> dict[str, Any]:
    session: DatasetSession = store.get(dataset_id)
    view = session.get_view()
    return llm.ask_chart(body.question, view.df, session.types)


@router.post(
    "/datasets/{dataset_id}/explain",
    dependencies=[Depends(enforce_llm_rate_limit)],
)
def explain_dataset_chart(
    dataset_id: str,
    body: ExplainRequest,
    store: StoreDep,
) -> dict[str, Any]:
    store.get(dataset_id)
    return llm.explain_chart(body.spec)
