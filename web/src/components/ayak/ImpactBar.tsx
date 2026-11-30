"use client";

import type { CleaningReport, Shape } from "@/lib/api";
import { formatInt } from "@/lib/format";
import { AnimatedNumber } from "@/lib/motion";

interface ImpactBarProps {
  filename: string;
  originalRows: number;
  originalCols: number;
  view: Shape;
  report: CleaningReport | null;
  statusText?: string | null;
}

export function summarizeReport(report: CleaningReport | null): string {
  if (!report) return "Belum ada pembersihan diterapkan.";
  const parts: string[] = [];
  if (report.emptyColumnsRemoved > 0) {
    parts.push(`${formatInt(report.emptyColumnsRemoved)} kolom kosong dihapus`);
  }
  if (report.duplicatesRemoved > 0) {
    parts.push(`${formatInt(report.duplicatesRemoved)} baris duplikat dihapus`);
  }
  if (report.rowsDroppedForMissing > 0) {
    parts.push(
      `${formatInt(report.rowsDroppedForMissing)} baris dengan nilai kosong dihapus`,
    );
  }
  if (report.cellsFilled > 0) {
    parts.push(`${formatInt(report.cellsFilled)} sel angka diisi rata-rata`);
  }
  return parts.length > 0
    ? `${parts.join(". ")}.`
    : "Data masih dalam bentuk asli.";
}

export function ImpactBar({
  filename,
  originalRows,
  originalCols,
  view,
  report,
  statusText,
}: ImpactBarProps) {
  return (
    <div
      aria-live="polite"
      className="sticky top-0 z-20 border-b border-rule bg-paper/95 py-2.5 backdrop-blur-none"
    >
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
          <span className="font-medium text-ink">{filename}</span>
          <span className="num text-ink-2">
            Baris {formatInt(originalRows)} →{" "}
            <AnimatedNumber value={view.rows} />
          </span>
          <span className="num text-ink-2">
            Kolom {formatInt(originalCols)} →{" "}
            <AnimatedNumber value={view.columns} />
          </span>
        </div>
        <span className="text-ink-2">
          {statusText || summarizeReport(report)}
        </span>
      </div>
    </div>
  );
}
