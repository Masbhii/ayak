"use client";

import { useQuery } from "@tanstack/react-query";
import { animate } from "animejs";
import { useEffect, useMemo, useRef, useState } from "react";
import Spinner from "@/animata/progress/spinner";
import FluidTabs from "@/animata/tabs/fluid-tabs";
import { ErrorNotice } from "@/components/ayak/ErrorNotice";
import { LazyChartCanvas } from "@/components/ayak/LazyChartCanvas";
import { FilterPanel } from "@/features/chart/FilterPanel";
import {
  buildChart,
  type ChartFilters,
  type ChartRequest,
  type DatasetMeta,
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

  const [chartType, setChartType] = useState<"histogram" | "bar" | "line">(
    "histogram",
  );
  const [xCol, setXCol] = useState<string>(numericCols[0]?.name ?? "");
  const [yCol, setYCol] = useState<string>(numericCols[0]?.name ?? "");
  const [agg, setAgg] = useState<Agg>("sum");
  const [freq, setFreq] = useState<Freq>("month");
  const [topN, setTopN] = useState<number>(15);
  const [filters, setFilters] = useState<ChartFilters>({});
  const [showTable, setShowTable] = useState(false);

  const validXCols = useMemo(() => {
    if (chartType === "histogram") return numericCols;
    if (chartType === "bar") return catCols;
    return dateCols;
  }, [chartType, numericCols, catCols, dateCols]);

  // Keep selected X/Y valid whenever columns or chartType change
  useEffect(() => {
    if (validXCols.length > 0 && !validXCols.some((c) => c.name === xCol)) {
      setXCol(validXCols[0].name);
    }
    if (numericCols.length > 0 && !numericCols.some((c) => c.name === yCol)) {
      setYCol(numericCols[0].name);
    }
    if (numericCols.length === 0 && agg !== "count") {
      setAgg("count");
    }
  }, [validXCols, numericCols, xCol, yCol, agg]);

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
            Semua pilihan sumbu dan filter diturunkan langsung dari kolom berkas
            Anda.
          </p>
        </div>

        <FluidTabs
          activeIndex={CHART_TYPES.indexOf(chartType)}
          onActiveIndexChange={(idx) =>
            setChartType(CHART_TYPES[idx] ?? "histogram")
          }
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
      </div>

      {/* Controls */}
      <div className="flex flex-wrap items-end gap-4 rounded-[4px] border border-rule bg-surface p-4 text-xs">
        <label className="flex flex-col gap-1">
          <span className="uppercase tracking-wide text-ink-2">Sumbu X</span>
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
                  {c.name}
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
                    disabled={opt.value !== "count" && numericCols.length === 0}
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
                      {c.name}
                    </option>
                  ))
                )}
              </select>
            </label>
          </>
        ) : null}

        {chartType === "bar" ? (
          <label className="flex flex-col gap-1">
            <span className="uppercase tracking-wide text-ink-2">Teratas</span>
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
            <span className="uppercase tracking-wide text-ink-2">Periode</span>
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

      {/* Filters */}
      <FilterPanel
        datasetId={dataset.datasetId}
        columns={dataset.columns}
        filters={filters}
        onChange={setFilters}
        onSessionExpired={onSessionExpired}
      />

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

      {spec ? (
        <figure
          ref={chartBoxRef}
          className="space-y-3 rounded-[4px] border border-rule bg-surface p-4"
        >
          {showTable ? (
            <ChartSpecTable spec={spec} />
          ) : (
            <LazyChartCanvas spec={spec} ariaLabel={ariaLabel} />
          )}

          <figcaption aria-live="polite" className="text-xs text-ink-2">
            <span className="num">{formatInt(spec.rowsUsed)}</span> baris
            digunakan.
            {spec.type === "bar" && spec.hiddenCategories > 0
              ? ` Menampilkan ${formatInt(spec.labels.length)} kategori teratas; ${formatInt(spec.hiddenCategories)} kategori lainnya tidak ditampilkan.`
              : null}
          </figcaption>
        </figure>
      ) : null}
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
