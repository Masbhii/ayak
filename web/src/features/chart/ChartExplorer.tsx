"use client";

import { useQuery } from "@tanstack/react-query";
import { animate } from "animejs";
import { useEffect, useMemo, useRef, useState } from "react";
import Spinner from "@/animata/progress/spinner";
import FluidTabs from "@/animata/tabs/fluid-tabs";
import { ErrorNotice } from "@/components/ayak/ErrorNotice";
import { ExplainDisclosure } from "@/components/ayak/ExplainDisclosure";
import { LazyChartCanvas } from "@/components/ayak/LazyChartCanvas";
import { AskAiBar } from "@/features/chart/AskAiBar";
import { AutoBoardPanel } from "@/features/chart/AutoBoardPanel";
import { FilterPanel } from "@/features/chart/FilterPanel";
import {
  buildChart,
  type ChartFilters,
  type ChartRequest,
  type DatasetMeta,
  explainDatasetChart,
  getExportCsvUrl,
  getLlmStatus,
} from "@/lib/api";
import type { ApiError } from "@/lib/errors";
import type { Agg, ChartSpec, Freq } from "@/lib/figure";
import { formatInt, formatNumber } from "@/lib/format";
import { DUR, EASE, useAnimeScope } from "@/lib/motion";

const CHART_TYPES: ("histogram" | "bar" | "line")[] = [
  "histogram",
  "bar",
  "line",
];

const AGG_OPTIONS: { value: Agg; label: string }[] = [
  { value: "sum", label: "Jumlah (sum)" },
  { value: "mean", label: "Rata-rata (mean)" },
  { value: "median", label: "Median" },
  { value: "count", label: "Banyak baris (count)" },
];

const FREQ_OPTIONS: { value: Freq; label: string }[] = [
  { value: "day", label: "Harian" },
  { value: "week", label: "Mingguan (Senin)" },
  { value: "month", label: "Bulanan" },
];

interface ChartExplorerProps {
  dataset: DatasetMeta;
  cleaningKey: string;
  onSessionExpired: () => void;
}

export function ChartExplorer({
  dataset,
  cleaningKey,
  onSessionExpired,
}: ChartExplorerProps) {
  const numericCols = useMemo(
    () => dataset.columns.filter((c) => c.type === "numeric"),
    [dataset.columns],
  );
  const measureCols = useMemo(
    () =>
      numericCols.filter(
        (c) =>
          c.role === "measure" ||
          (c.role === undefined && c.missing < dataset.view.rows),
      ),
    [numericCols, dataset.view.rows],
  );
  const defaultNumericCol = measureCols[0]?.name ?? numericCols[0]?.name ?? "";
  const catCols = useMemo(
    () =>
      dataset.columns.filter(
        (c) => c.type === "categorical" || c.type === "text",
      ),
    [dataset.columns],
  );
  const dateCols = useMemo(
    () => dataset.columns.filter((c) => c.type === "datetime"),
    [dataset.columns],
  );

  const headingRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  const [viewMode, setViewMode] = useState<"explore" | "board">("explore");
  const [chartType, setChartType] = useState<"histogram" | "bar" | "line">(
    "histogram",
  );
  const [xCol, setXCol] = useState<string>(defaultNumericCol);
  const [yCol, setYCol] = useState<string>(defaultNumericCol);
  const [agg, setAgg] = useState<Agg>("sum");
  const [freq, setFreq] = useState<Freq>("month");
  const [topN, setTopN] = useState<number>(15);
  const [filters, setFilters] = useState<ChartFilters>({});
  const [showTable, setShowTable] = useState(false);
  const [trimTop1, setTrimTop1] = useState(false);
  const [logScale, setLogScale] = useState(false);
  const [aiOptedIn, setAiOptedIn] = useState(false);
  const [explanation, setExplanation] = useState<string | null>(null);
  const [explainError, setExplainError] = useState<ApiError | null>(null);
  const [isExplaining, setIsExplaining] = useState(false);

  const { data: llmStatus } = useQuery({
    queryKey: ["llm-status"],
    queryFn: getLlmStatus,
    staleTime: 60_000,
  });

  const applyChartRequest = (req: ChartRequest) => {
    setChartType(req.type);
    setXCol(req.x);
    if (req.y) setYCol(req.y);
    if (req.agg) setAgg(req.agg);
    if (req.freq) setFreq(req.freq);
    if (req.topN) setTopN(req.topN);
    if (req.filters) setFilters(req.filters);
    setExplanation(null);
    setViewMode("explore");
  };

  const handleBarCrossFilter = (column: string, label: string) => {
    setFilters((prev) => {
      const current = prev.categorical?.[column] ?? [];
      const exists = current.includes(label);
      const nextList = exists
        ? current.filter((v) => v !== label)
        : [...current, label];
      const nextCat = { ...(prev.categorical ?? {}) };
      if (nextList.length === 0) {
        delete nextCat[column];
      } else {
        nextCat[column] = nextList;
      }
      return {
        ...prev,
        categorical: Object.keys(nextCat).length ? nextCat : undefined,
      };
    });
  };

  const validXCols = useMemo(() => {
    if (chartType === "histogram") return numericCols;
    if (chartType === "bar") return catCols;
    return dateCols;
  }, [chartType, numericCols, catCols, dateCols]);

  // Keep selected X/Y valid whenever columns or chartType change
  useEffect(() => {
    if (validXCols.length > 0 && !validXCols.some((c) => c.name === xCol)) {
      const preferred =
        chartType === "histogram"
          ? (measureCols[0]?.name ?? validXCols[0].name)
          : validXCols[0].name;
      setXCol(preferred);
    }
    if (numericCols.length > 0 && !numericCols.some((c) => c.name === yCol)) {
      setYCol(defaultNumericCol);
    }
    if (numericCols.length === 0 && agg !== "count") {
      setAgg("count");
    }
  }, [
    validXCols,
    numericCols,
    measureCols,
    defaultNumericCol,
    chartType,
    xCol,
    yCol,
    agg,
  ]);

  const canQuery =
    validXCols.length > 0 &&
    validXCols.some((c) => c.name === xCol) &&
    (chartType === "histogram" ||
      agg === "count" ||
      numericCols.some((c) => c.name === yCol));

  const requestBody: ChartRequest | null = canQuery
    ? {
        type: chartType,
        x: xCol,
        y: chartType === "histogram" || agg === "count" ? null : yCol,
        agg: chartType === "histogram" ? undefined : agg,
        freq: chartType === "line" ? freq : undefined,
        topN: chartType === "bar" ? topN : undefined,
        trimTopPct: chartType === "histogram" && trimTop1 ? 1.0 : undefined,
        logScale: chartType === "histogram" ? logScale : undefined,
        filters,
      }
    : null;

  const {
    data: spec,
    isLoading,
    error,
  } = useQuery<ChartSpec, ApiError>({
    queryKey: ["chart", dataset.datasetId, cleaningKey, requestBody],
    queryFn: async () => {
      if (!requestBody) throw new Error("Invalid chart request");
      try {
        return await buildChart(dataset.datasetId, requestBody);
      } catch (err) {
        if ((err as { code?: string }).code === "DATASET_NOT_FOUND") {
          onSessionExpired();
        }
        throw err;
      }
    },
    enabled: Boolean(requestBody),
  });

  const chartBoxRef = useRef<HTMLElement>(null);
  useAnimeScope(chartBoxRef, () => {
    if (!spec) return;
    animate(chartBoxRef.current as HTMLElement, {
      opacity: [0, 1],
      translateY: [6, 0],
      duration: DUR.base,
      ease: EASE.out,
    });
  }, [spec]);

  const ariaLabel = spec
    ? `Grafik ${spec.type} untuk kolom ${spec.x}${spec.type !== "histogram" && spec.y ? ` terhadap ${spec.y}` : ""}`
    : "Grafik eksplorasi";

  return (
    <section aria-labelledby="heading-grafik" className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-rule pb-4">
        <div className="space-y-1">
          <h2
            ref={headingRef}
            id="heading-grafik"
            tabIndex={-1}
            className="font-display text-2xl font-medium text-ink focus:outline-none"
          >
            5. Grafik
          </h2>
          <p className="text-sm text-ink-2">
            Semua pilihan sumbu, papan otomatis, dan filter diturunkan langsung
            dari kolom berkas Anda.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <fieldset
            aria-label="Mode tampilan"
            className="inline-flex rounded-[4px] border border-ink-2 bg-paper p-0.5 text-xs"
          >
            <button
              type="button"
              onClick={() => setViewMode("explore")}
              className={`rounded-[3px] px-3 py-1 font-medium transition-colors ${
                viewMode === "explore"
                  ? "bg-accent text-accent-ink"
                  : "text-ink-2 hover:text-ink"
              }`}
            >
              Eksplorasi
            </button>
            <button
              type="button"
              onClick={() => setViewMode("board")}
              className={`rounded-[3px] px-3 py-1 font-medium transition-colors ${
                viewMode === "board"
                  ? "bg-accent text-accent-ink"
                  : "text-ink-2 hover:text-ink"
              }`}
            >
              Papan otomatis
            </button>
          </fieldset>

          <a
            href={getExportCsvUrl(dataset.datasetId)}
            download
            className="rounded-[4px] border border-ink-2 bg-paper px-3 py-1.5 text-xs font-medium text-ink hover:border-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            Unduh CSV bersih
          </a>
        </div>
      </div>

      {/* Opt-in Free LLM Bar (Ollama / Hugging Face) */}
      <AskAiBar
        datasetId={dataset.datasetId}
        optedIn={aiOptedIn}
        onOptInChange={setAiOptedIn}
        onResult={(res) => applyChartRequest(res.request)}
        onSessionExpired={onSessionExpired}
      />

      {/* Shared Tag Filters (is / is not) */}
      <FilterPanel
        datasetId={dataset.datasetId}
        columns={dataset.columns}
        filters={filters}
        onChange={setFilters}
        onSessionExpired={onSessionExpired}
      />

      {viewMode === "board" ? (
        <AutoBoardPanel
          datasetId={dataset.datasetId}
          cleaningKey={cleaningKey}
          filters={filters}
          onBarCrossFilter={handleBarCrossFilter}
          onOpenInExplorer={applyChartRequest}
          onSessionExpired={onSessionExpired}
        />
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <FluidTabs
              activeIndex={CHART_TYPES.indexOf(chartType)}
              onActiveIndexChange={(idx) => {
                setChartType(CHART_TYPES[idx] ?? "histogram");
                setExplanation(null);
              }}
              className="max-w-xs"
            >
              <FluidTabs.List aria-label="Jenis grafik">
                <FluidTabs.Tab>
                  <FluidTabs.Label>Histogram</FluidTabs.Label>
                </FluidTabs.Tab>
                <FluidTabs.Tab>
                  <FluidTabs.Label>Batang</FluidTabs.Label>
                </FluidTabs.Tab>
                <FluidTabs.Tab>
                  <FluidTabs.Label>Garis</FluidTabs.Label>
                </FluidTabs.Tab>
              </FluidTabs.List>
            </FluidTabs>

            {llmStatus?.enabled && aiOptedIn && spec ? (
              <button
                type="button"
                disabled={isExplaining}
                onClick={async () => {
                  setIsExplaining(true);
                  setExplainError(null);
                  try {
                    const res = await explainDatasetChart(
                      dataset.datasetId,
                      spec,
                    );
                    setExplanation(res.explanation);
                  } catch (err) {
                    if (
                      (err as { code?: string }).code === "DATASET_NOT_FOUND"
                    ) {
                      onSessionExpired();
                    } else {
                      setExplainError(err as ApiError);
                    }
                  } finally {
                    setIsExplaining(false);
                  }
                }}
                className="rounded-[4px] border border-ink-2 bg-paper px-3 py-1.5 text-xs font-medium text-ink hover:border-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-45"
              >
                {isExplaining ? "Menjelaskan..." : "Jelaskan grafik ini"}
              </button>
            ) : null}
          </div>

          {explanation ? (
            <div className="rounded-[4px] border border-rule bg-surface p-3.5 text-xs leading-relaxed text-ink">
              <div className="mb-1 text-[11px] font-medium uppercase tracking-wide text-ink-2">
                Ringkasan AI (dari angka grafik)
              </div>
              {explanation}
            </div>
          ) : null}
          <ErrorNotice error={explainError} />

          {/* Controls */}
          <div className="flex flex-wrap items-end gap-4 rounded-[4px] border border-rule bg-surface p-4 text-xs">
            <label className="flex flex-col gap-1">
              <span className="uppercase tracking-wide text-ink-2">
                Sumbu X
              </span>
              <select
                aria-label="Sumbu X"
                disabled={validXCols.length === 0}
                value={xCol}
                onChange={(e) => setXCol(e.target.value)}
                className="rounded-[4px] border border-ink-2 bg-paper px-2.5 py-1.5 text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-45"
              >
                {validXCols.length === 0 ? (
                  <option value="">Tidak ada kolom yang cocok</option>
                ) : (
                  validXCols.map((c) => (
                    <option key={c.name} value={c.name}>
                      {c.role === "id" ? `${c.name} (ID)` : c.name}
                    </option>
                  ))
                )}
              </select>
            </label>

            {chartType !== "histogram" ? (
              <>
                <label className="flex flex-col gap-1">
                  <span className="uppercase tracking-wide text-ink-2">
                    Agregasi
                  </span>
                  <select
                    aria-label="Agregasi"
                    value={agg}
                    onChange={(e) => setAgg(e.target.value as Agg)}
                    className="rounded-[4px] border border-ink-2 bg-paper px-2.5 py-1.5 text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    {AGG_OPTIONS.map((opt) => (
                      <option
                        key={opt.value}
                        value={opt.value}
                        disabled={
                          opt.value !== "count" && numericCols.length === 0
                        }
                      >
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </label>

                <label className="flex flex-col gap-1">
                  <span className="uppercase tracking-wide text-ink-2">
                    Sumbu Y
                  </span>
                  <select
                    aria-label="Sumbu Y"
                    disabled={agg === "count" || numericCols.length === 0}
                    value={yCol}
                    onChange={(e) => setYCol(e.target.value)}
                    className="rounded-[4px] border border-ink-2 bg-paper px-2.5 py-1.5 text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-45"
                  >
                    {numericCols.length === 0 ? (
                      <option value="">Tidak ada kolom angka</option>
                    ) : (
                      numericCols.map((c) => (
                        <option key={c.name} value={c.name}>
                          {c.role === "id" ? `${c.name} (ID)` : c.name}
                        </option>
                      ))
                    )}
                  </select>
                </label>
              </>
            ) : null}

            {chartType === "bar" ? (
              <label className="flex flex-col gap-1">
                <span className="uppercase tracking-wide text-ink-2">
                  Teratas
                </span>
                <select
                  aria-label="Jumlah kategori teratas"
                  value={topN}
                  onChange={(e) => setTopN(Number(e.target.value))}
                  className="num rounded-[4px] border border-ink-2 bg-paper px-2.5 py-1.5 text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {[5, 10, 15, 25].map((n) => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}

            {chartType === "line" ? (
              <label className="flex flex-col gap-1">
                <span className="uppercase tracking-wide text-ink-2">
                  Periode
                </span>
                <select
                  aria-label="Periode waktu"
                  value={freq}
                  onChange={(e) => setFreq(e.target.value as Freq)}
                  className="rounded-[4px] border border-ink-2 bg-paper px-2.5 py-1.5 text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  {FREQ_OPTIONS.map((opt) => (
                    <option key={opt.value} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </label>
            ) : null}

            {chartType === "histogram" ? (
              <div className="flex flex-wrap items-center gap-4 pb-1">
                <label className="inline-flex items-center gap-1.5 text-xs text-ink">
                  <input
                    type="checkbox"
                    checked={trimTop1}
                    onChange={(e) => setTrimTop1(e.target.checked)}
                    className="h-3.5 w-3.5 rounded-[3px] border-ink-2 accent-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  />
                  <span>Potong 1% teratas</span>
                </label>
                <label className="inline-flex items-center gap-1.5 text-xs text-ink">
                  <input
                    type="checkbox"
                    checked={logScale}
                    onChange={(e) => setLogScale(e.target.checked)}
                    className="h-3.5 w-3.5 rounded-[3px] border-ink-2 accent-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  />
                  <span>Skala log</span>
                </label>
              </div>
            ) : null}

            {spec ? (
              <button
                type="button"
                onClick={() => setShowTable((v) => !v)}
                className="ml-auto rounded-[4px] border border-ink-2 bg-paper px-3 py-1.5 font-medium text-ink hover:border-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                {showTable ? "Lihat sebagai grafik" : "Lihat sebagai tabel"}
              </button>
            ) : null}
          </div>

          {/* Chart / Empty / Error */}
          {!canQuery ? (
            <div className="rounded-[4px] border border-rule bg-surface p-6 text-sm text-ink-2">
              Grafik {chartType} membutuhkan kolom{" "}
              {chartType === "histogram"
                ? "angka"
                : chartType === "bar"
                  ? "kategori/teks"
                  : "tanggal"}
              . Pilih jenis grafik lain yang sesuai dengan kolom berkas Anda.
            </div>
          ) : null}

          <ErrorNotice error={error ?? null} />

          {isLoading ? (
            <div className="flex h-[360px] items-center justify-center gap-3 rounded-[4px] border border-rule bg-surface text-sm text-ink-2">
              <Spinner outerSize="h-5 w-5" childSize="h-3.5 w-3.5" />
              <span>Menyusun grafik...</span>
            </div>
          ) : null}

          {spec && spec.type === "histogram" && spec.skewHint && !trimTop1 ? (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-[4px] border border-rule bg-paper px-3.5 py-2 text-xs text-ink-2">
              <span>{spec.skewHint}</span>
              <button
                type="button"
                onClick={() => setTrimTop1(true)}
                className="rounded-[4px] border border-ink-2 bg-surface px-2.5 py-1 text-xs font-medium text-ink hover:border-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                Potong 1% teratas
              </button>
            </div>
          ) : null}

          {spec ? (
            <figure
              ref={chartBoxRef}
              className="space-y-3 rounded-[4px] border border-rule bg-surface p-4"
            >
              {showTable ? (
                <ChartSpecTable spec={spec} />
              ) : (
                <LazyChartCanvas
                  spec={spec}
                  ariaLabel={ariaLabel}
                  onBarClick={
                    spec.type === "bar"
                      ? (label) => handleBarCrossFilter(spec.x, label)
                      : undefined
                  }
                />
              )}

              <figcaption aria-live="polite" className="text-xs text-ink-2">
                <span className="num">{formatInt(spec.rowsUsed)}</span> baris
                digunakan.
                {spec.type === "bar" && spec.hiddenCategories > 0
                  ? ` Menampilkan ${formatInt(spec.labels.length)} kategori teratas; ${formatInt(spec.hiddenCategories)} kategori lainnya tidak ditampilkan.`
                  : null}
                {spec.type === "bar"
                  ? " Klik batang untuk menyaring kategori."
                  : null}
              </figcaption>
              <ExplainDisclosure explain={spec.explain} />
            </figure>
          ) : null}
        </>
      )}
    </section>
  );
}

function ChartSpecTable({ spec }: { spec: ChartSpec }) {
  if (spec.type === "histogram") {
    return (
      <div className="max-h-[360px] overflow-auto">
        <table className="w-full border-collapse text-xs">
          <thead>
            <tr className="border-b border-rule text-left uppercase tracking-wide text-ink-2">
              <th className="px-3 py-2 font-medium">Rentang {spec.x}</th>
              <th className="px-3 py-2 text-right font-medium">Jumlah baris</th>
            </tr>
          </thead>
          <tbody>
            {spec.bins.map((b) => (
              <tr
                key={`${b.start}-${b.end}`}
                className="border-b border-rule last:border-b-0"
              >
                <td className="num px-3 py-1.5 text-ink">
                  {formatNumber(b.start)} – {formatNumber(b.end)}
                </td>
                <td className="num px-3 py-1.5 text-right text-ink">
                  {formatInt(b.count)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    );
  }

  return (
    <div className="max-h-[360px] overflow-auto">
      <table className="w-full border-collapse text-xs">
        <thead>
          <tr className="border-b border-rule text-left uppercase tracking-wide text-ink-2">
            <th className="px-3 py-2 font-medium">{spec.x}</th>
            <th className="px-3 py-2 text-right font-medium">
              {spec.agg}
              {spec.y ? ` (${spec.y})` : ""}
            </th>
          </tr>
        </thead>
        <tbody>
          {spec.labels.map((label, i) => (
            <tr key={label} className="border-b border-rule last:border-b-0">
              <td className="px-3 py-1.5 text-ink">{label}</td>
              <td className="num px-3 py-1.5 text-right text-ink">
                {formatNumber(spec.values[i])}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
