"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import Spinner from "@/animata/progress/spinner";
import { ErrorNotice } from "@/components/ayak/ErrorNotice";
import { ExplainDisclosure } from "@/components/ayak/ExplainDisclosure";
import { LazyChartCanvas } from "@/components/ayak/LazyChartCanvas";
import {
  type AutoBoardResponse,
  type ChartFilters,
  type ChartRequest,
  getAutoBoard,
  getInsights,
  type InsightItem,
} from "@/lib/api";
import type { ApiError } from "@/lib/errors";
import { formatInt, formatNumber } from "@/lib/format";

interface AutoBoardPanelProps {
  datasetId: string;
  cleaningKey: string;
  filters: ChartFilters;
  onBarCrossFilter: (column: string, label: string) => void;
  onOpenInExplorer: (req: ChartRequest) => void;
  onSessionExpired: () => void;
}

export function AutoBoardPanel({
  datasetId,
  cleaningKey,
  filters,
  onBarCrossFilter,
  onOpenInExplorer,
  onSessionExpired,
}: AutoBoardPanelProps) {
  const [hiddenBlockIds, setHiddenBlockIds] = useState<Set<string>>(new Set());

  const {
    data: board,
    isLoading: boardLoading,
    error: boardError,
  } = useQuery<AutoBoardResponse, ApiError>({
    queryKey: ["auto-board", datasetId, cleaningKey, filters],
    queryFn: async () => {
      try {
        return await getAutoBoard(datasetId, filters);
      } catch (err) {
        if ((err as { code?: string }).code === "DATASET_NOT_FOUND") {
          onSessionExpired();
        }
        throw err;
      }
    },
  });

  const { data: insightsData } = useQuery<{ items: InsightItem[] }, ApiError>({
    queryKey: ["insights", datasetId, cleaningKey],
    queryFn: async () => {
      try {
        return await getInsights(datasetId);
      } catch (err) {
        if ((err as { code?: string }).code === "DATASET_NOT_FOUND") {
          onSessionExpired();
        }
        throw err;
      }
    },
  });

  const visibleBlocks = (board?.blocks ?? []).filter(
    (b) => !hiddenBlockIds.has(b.id),
  );
  const insights = insightsData?.items ?? [];

  return (
    <div className="space-y-6">
      <ErrorNotice error={boardError ?? null} />

      {board?.unitNote ? (
        <p className="rounded-[4px] border border-rule bg-paper px-3 py-2 text-xs text-ink-2">
          {board.unitNote}
        </p>
      ) : null}

      {/* KPI Strip */}
      {board && board.kpis.length > 0 ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {board.kpis.map((kpi) => (
            <div
              key={kpi.id}
              className="rounded-[4px] border border-rule bg-surface p-3.5"
            >
              <div className="text-[11px] uppercase tracking-wide text-ink-2">
                {kpi.label}
              </div>
              <div className="num mt-1 text-lg font-medium text-ink">
                {kpi.format === "int"
                  ? formatInt(kpi.value)
                  : formatNumber(kpi.value)}
              </div>
            </div>
          ))}
        </div>
      ) : null}

      {/* Deterministic Rule-Based Insights */}
      {insights.length > 0 ? (
        <section
          aria-labelledby="heading-temuan"
          className="space-y-3 rounded-[4px] border border-rule bg-surface p-4"
        >
          <div className="flex items-baseline justify-between gap-2">
            <h3
              id="heading-temuan"
              className="text-xs font-medium uppercase tracking-wide text-ink-2"
            >
              Temuan cepat (statistik otomatis)
            </h3>
            <span className="text-[11px] text-ink-2">
              Dihitung langsung di pandas, tanpa AI
            </span>
          </div>
          <div className="grid gap-3 md:grid-cols-2">
            {insights.map((item) => (
              <div
                key={item.id}
                className="flex flex-col justify-between gap-2 rounded-[4px] border border-rule bg-paper p-3 text-xs"
              >
                <div className="space-y-1">
                  <div className="font-medium text-ink">{item.title}</div>
                  <p className="leading-relaxed text-ink-2">{item.detail}</p>
                </div>
                {item.chartRequest ? (
                  <div>
                    <button
                      type="button"
                      onClick={() =>
                        item.chartRequest && onOpenInExplorer(item.chartRequest)
                      }
                      className="rounded-[4px] border border-ink-2 bg-surface px-2.5 py-1 text-[11px] font-medium text-ink hover:border-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                    >
                      Buka grafik ini
                    </button>
                  </div>
                ) : null}
              </div>
            ))}
          </div>
        </section>
      ) : null}

      {/* Multi-Chart Auto-Board */}
      {boardLoading ? (
        <div className="flex h-[240px] items-center justify-center gap-3 rounded-[4px] border border-rule bg-surface text-sm text-ink-2">
          <Spinner outerSize="h-5 w-5" childSize="h-3.5 w-3.5" />
          <span>Menyusun papan otomatis...</span>
        </div>
      ) : null}

      {hiddenBlockIds.size > 0 ? (
        <div className="flex items-center justify-between rounded-[4px] border border-rule bg-surface px-3 py-2 text-xs text-ink-2">
          <span>{hiddenBlockIds.size} blok grafik disembunyikan.</span>
          <button
            type="button"
            onClick={() => setHiddenBlockIds(new Set())}
            className="underline hover:text-ink"
          >
            Tampilkan semua
          </button>
        </div>
      ) : null}

      {visibleBlocks.length > 0 ? (
        <div className="grid gap-4 xl:grid-cols-2">
          {visibleBlocks.map((block) => (
            <figure
              key={block.id}
              className="flex flex-col justify-between space-y-2 rounded-[4px] border border-rule bg-surface p-4"
            >
              <div className="flex items-center justify-between gap-2 border-b border-rule pb-2">
                <span className="text-sm font-medium text-ink">
                  {block.title}
                </span>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => onOpenInExplorer(block.request)}
                    className="rounded-[4px] border border-rule bg-paper px-2 py-0.5 text-[11px] text-ink-2 hover:border-ink-2 hover:text-ink"
                  >
                    Eksplorasi
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      setHiddenBlockIds((prev) => new Set([...prev, block.id]))
                    }
                    className="rounded-[4px] border border-rule bg-paper px-2 py-0.5 text-[11px] text-ink-2 hover:border-ink-2 hover:text-ink"
                    aria-label={`Sembunyikan ${block.title}`}
                  >
                    Sembunyikan
                  </button>
                </div>
              </div>
              <LazyChartCanvas
                spec={block.spec}
                ariaLabel={block.title}
                className="h-[280px] w-full"
                onBarClick={
                  block.spec.type === "bar"
                    ? (label) => onBarCrossFilter(block.spec.x, label)
                    : undefined
                }
              />
              <figcaption className="text-[11px] text-ink-2">
                <span className="num">{formatInt(block.spec.rowsUsed)}</span>{" "}
                baris digunakan.
                {block.spec.type === "bar"
                  ? " Klik batang untuk menyaring seluruh papan."
                  : ""}
              </figcaption>
              <ExplainDisclosure explain={block.spec.explain} />
            </figure>
          ))}
        </div>
      ) : null}
    </div>
  );
}
