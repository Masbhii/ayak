import { ApiError, networkError, toApiError } from "@/lib/errors";
import type { Agg, ChartSpec, ExplainPayload, Freq } from "@/lib/figure";

export type { ExplainPayload };

export type ColType = "numeric" | "datetime" | "time" | "categorical" | "text";
export type ColRole = "measure" | "dimension" | "id" | "constant" | "empty";
export type MissingStrategy = "leave" | "drop_rows" | "fill_mean";

export type ColumnMeta = {
  name: string;
  originalName: string;
  type: ColType;
  role?: ColRole;
  missing: number;
  missingPct: number;
};

export type WarningItem = {
  code: string;
  column?: string | null;
  message: string;
};

export type CleaningOptions = {
  dropEmptyColumns: boolean;
  dropDuplicates: boolean;
  missing: MissingStrategy;
};

export type Shape = { rows: number; columns: number };

export type DatasetMeta = {
  datasetId: string;
  source: "upload" | "sample";
  filename: string;
  encoding: string;
  delimiter: string;
  rowsOriginal: number;
  columns: ColumnMeta[];
  completenessPct: number;
  warnings: WarningItem[];
  cleaning: CleaningOptions;
  cleaningSteps?: number;
  version?: number;
  view: Shape;
  preview: Record<string, string | number | null>[];
};

export type CleaningReport = {
  emptyColumnsRemoved: number;
  duplicatesRemoved: number;
  rowsDroppedForMissing: number;
  cellsFilled: number;
};

export type CleaningResponse = {
  before: Shape;
  after: Shape;
  report: CleaningReport;
  completenessPct: number;
};

export type NumericSummary = {
  column: string;
  role?: ColRole;
  count: number;
  missing: number;
  mean: number | null;
  median: number | null;
  std?: number | null;
  min: number | null;
  max: number | null;
  unitNote?: string | null;
  explain?: ExplainPayload;
};

export type CategoricalSummary = {
  column: string;
  type: "categorical" | "text";
  count: number;
  missing: number;
  unique: number;
  top: string | null;
  topCount: number;
  explain?: ExplainPayload;
};

export type DatetimeSummary = {
  column: string;
  count: number;
  missing: number;
  min: string | null;
  max: string | null;
  explain?: ExplainPayload;
};

export type TimeSummary = {
  column: string;
  count: number;
  missing: number;
  min: string | null;
  max: string | null;
  topHour?: string | null;
  topHourCount?: number;
  explain?: ExplainPayload;
};

export type SummaryResponse = {
  numeric: NumericSummary[];
  categorical: CategoricalSummary[];
  datetime: DatetimeSummary[];
  time?: TimeSummary[];
  unitNote?: string | null;
  shortUnitNote?: string | null;
};

export type ColumnValuesResponse =
  | { values: { value: string; count: number }[] }
  | { min: string | number | null; max: string | number | null };

export type ChartFilters = {
  categorical?: Record<string, string[]>;
  categoricalExclude?: Record<string, string[]>;
  date?: Record<string, { start?: string; end?: string }>;
  numeric?: Record<string, { min?: number; max?: number }>;
};

export type ChartRequest = {
  type: "histogram" | "bar" | "line";
  x: string;
  y?: string | null;
  agg?: Agg;
  freq?: Freq;
  topN?: number;
  trimTopPct?: number | null;
  logScale?: boolean;
  filters?: ChartFilters;
};

export type InsightItem = {
  id: string;
  kind:
    | "trend"
    | "top_category"
    | "dominant_value"
    | "outliers"
    | "strong_correlation"
    | "duplicate_column"
    | "missing";
  column?: string | null;
  strength?: number;
  title: string;
  detail: string;
  unitNote?: string | null;
  evidence?: Record<string, unknown>;
  chartRequest: ChartRequest | null;
  explain?: ExplainPayload;
};

export type InsightsResponse = {
  items: InsightItem[];
  computedOn: Shape;
  version: number;
};

export type FixDescriptor = {
  fix: string;
  params: Record<string, unknown>;
};

export type QualityIssue = {
  id: string;
  code: string;
  severity: "problem" | "warning" | "info";
  column: string | null;
  count: number;
  share: number;
  unit?: string;
  message: string;
  fix: FixDescriptor | null;
  details?: Record<string, unknown>;
  explain: ExplainPayload;
};

export type QualitySummary = {
  rows: number;
  columns: number;
  completenessPct: number;
};

export type QualityResponse = {
  summary: QualitySummary;
  original: QualitySummary;
  issues: QualityIssue[];
  idLikeColumns: string[];
  constantColumns: string[];
  version: number;
};

export type StepImpact = {
  rowsBefore: number;
  rowsAfter: number;
  columnsBefore: number;
  columnsAfter: number;
  changedCells: number;
  completenessBefore: number;
  completenessAfter: number;
  message: string;
  explain: ExplainPayload;
};

export type AppliedStep = {
  id: string;
  fix: string;
  params: Record<string, unknown>;
  impact: StepImpact;
};

export type CleaningStepsResponse = {
  steps: AppliedStep[];
  view: Shape;
  completenessPct: number;
  version: number;
};

export type DryRunStepResponse = {
  dryRun: true;
  fix: string;
  params: Record<string, unknown>;
  impact: StepImpact;
  completenessPct: number;
  version: number;
};

export type ApplyStepResponse = {
  dryRun: false;
  step: AppliedStep;
  impact: StepImpact;
  view: Shape;
  completenessPct: number;
  version: number;
};

export type BoardKpi = {
  id: string;
  label: string;
  value: number;
  format: "int" | "number";
};

export type BoardBlock = {
  id: string;
  title: string;
  request: ChartRequest;
  spec: ChartSpec;
};

export type AutoBoardResponse = {
  rowsUsed: number;
  kpis: BoardKpi[];
  blocks: BoardBlock[];
  unitNote?: string | null;
};

export type LlmStatus = {
  enabled: boolean;
  provider: string | null;
  model: string | null;
};

export type AskChartResponse = {
  question: string;
  request: ChartRequest;
  spec: ChartSpec;
  note: string;
};

export function getApiBaseUrl(): string {
  return (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(
    /\/+$/,
    "",
  );
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${getApiBaseUrl()}/api/v1${path}`;
  let response: Response;
  try {
    response = await fetch(url, init);
  } catch (err) {
    throw networkError(err);
  }
  if (!response.ok) {
    throw await toApiError(response);
  }
  if (response.status === 204) {
    return undefined as T;
  }
  try {
    return (await response.json()) as T;
  } catch {
    throw new ApiError(
      "UNEXPECTED_RESPONSE",
      "Respons server tidak berformat JSON yang valid.",
      response.status,
    );
  }
}

export async function checkHealth(): Promise<{
  status: string;
  version: string;
}> {
  return requestJson("/health");
}

export async function warmUp(
  onSlow?: () => void,
  slowThresholdMs = 2000,
  maxWaitMs = 65000,
): Promise<{ elapsedMs: number }> {
  const started = Date.now();
  let notifiedSlow = false;
  let attempt = 0;

  while (true) {
    const elapsed = Date.now() - started;
    if (!notifiedSlow && elapsed >= slowThresholdMs) {
      notifiedSlow = true;
      onSlow?.();
    }
    try {
      await checkHealth();
      return { elapsedMs: Date.now() - started };
    } catch (err) {
      const total = Date.now() - started;
      if (total >= maxWaitMs) {
        throw err;
      }
      const delayMs = Math.min(1000 * 2 ** attempt, 5000);
      attempt += 1;
      await new Promise((resolve) => setTimeout(resolve, delayMs));
      if (!notifiedSlow && Date.now() - started >= slowThresholdMs) {
        notifiedSlow = true;
        onSlow?.();
      }
    }
  }
}

export async function uploadDataset(file: File): Promise<DatasetMeta> {
  const form = new FormData();
  form.append("file", file);
  return requestJson("/datasets", { method: "POST", body: form });
}

export async function createSampleDataset(): Promise<DatasetMeta> {
  return requestJson("/datasets/sample", { method: "POST" });
}

export async function getDataset(datasetId: string): Promise<DatasetMeta> {
  return requestJson(`/datasets/${encodeURIComponent(datasetId)}`);
}

export async function overrideTypes(
  datasetId: string,
  payload: { overrides?: Record<string, ColType>; dayFirst?: boolean | null },
): Promise<DatasetMeta> {
  return requestJson(`/datasets/${encodeURIComponent(datasetId)}/types`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function updateCleaning(
  datasetId: string,
  options: CleaningOptions,
): Promise<CleaningResponse> {
  return requestJson(`/datasets/${encodeURIComponent(datasetId)}/cleaning`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(options),
  });
}

export async function getSummary(datasetId: string): Promise<SummaryResponse> {
  return requestJson(`/datasets/${encodeURIComponent(datasetId)}/summary`);
}

export async function getColumnValues(
  datasetId: string,
  columnName: string,
  limit = 200,
): Promise<ColumnValuesResponse> {
  return requestJson(
    `/datasets/${encodeURIComponent(datasetId)}/columns/${encodeURIComponent(columnName)}/values?limit=${limit}`,
  );
}

export async function buildChart(
  datasetId: string,
  body: ChartRequest,
): Promise<ChartSpec> {
  return requestJson(`/datasets/${encodeURIComponent(datasetId)}/chart`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export async function deleteDataset(datasetId: string): Promise<void> {
  return requestJson(`/datasets/${encodeURIComponent(datasetId)}`, {
    method: "DELETE",
  });
}

export async function getInsights(
  datasetId: string,
): Promise<InsightsResponse> {
  return requestJson(`/datasets/${encodeURIComponent(datasetId)}/insights`);
}

export async function getQualityReport(
  datasetId: string,
): Promise<QualityResponse> {
  return requestJson(`/datasets/${encodeURIComponent(datasetId)}/quality`);
}

export async function listCleaningSteps(
  datasetId: string,
): Promise<CleaningStepsResponse> {
  return requestJson(
    `/datasets/${encodeURIComponent(datasetId)}/cleaning/steps`,
  );
}

export async function addCleaningStep(
  datasetId: string,
  payload: FixDescriptor,
  dryRun: true,
): Promise<DryRunStepResponse>;
export async function addCleaningStep(
  datasetId: string,
  payload: FixDescriptor,
  dryRun?: false,
): Promise<ApplyStepResponse>;
export async function addCleaningStep(
  datasetId: string,
  payload: FixDescriptor,
  dryRun = false,
): Promise<DryRunStepResponse | ApplyStepResponse> {
  return requestJson(
    `/datasets/${encodeURIComponent(datasetId)}/cleaning/steps?dryRun=${dryRun ? "true" : "false"}`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    },
  );
}

export async function undoLastCleaningStep(
  datasetId: string,
): Promise<CleaningStepsResponse> {
  return requestJson(
    `/datasets/${encodeURIComponent(datasetId)}/cleaning/steps/last`,
    { method: "DELETE" },
  );
}

export async function resetCleaningSteps(
  datasetId: string,
): Promise<CleaningStepsResponse> {
  return requestJson(
    `/datasets/${encodeURIComponent(datasetId)}/cleaning/steps`,
    { method: "DELETE" },
  );
}

export async function getAutoBoard(
  datasetId: string,
  filters?: ChartFilters,
): Promise<AutoBoardResponse> {
  return requestJson(`/datasets/${encodeURIComponent(datasetId)}/board/auto`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(filters ? { filters } : {}),
  });
}

export function getExportCsvUrl(datasetId: string): string {
  return `${getApiBaseUrl()}/api/v1/datasets/${encodeURIComponent(datasetId)}/export`;
}

export async function getLlmStatus(): Promise<LlmStatus> {
  return requestJson("/llm/status");
}

export async function askDatasetChart(
  datasetId: string,
  question: string,
): Promise<AskChartResponse> {
  return requestJson(`/datasets/${encodeURIComponent(datasetId)}/ask`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
  });
}

export async function explainDatasetChart(
  datasetId: string,
  spec: ChartSpec,
): Promise<{ explanation: string }> {
  return requestJson(`/datasets/${encodeURIComponent(datasetId)}/explain`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ spec }),
  });
}
