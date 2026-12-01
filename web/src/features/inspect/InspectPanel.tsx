"use client";

import { useEffect, useRef } from "react";
import GaugeChart from "@/animata/graphs/gauge-chart";
import Counter from "@/animata/text/counter";
import { ErrorNotice } from "@/components/ayak/ErrorNotice";
import type { ColType, DatasetMeta } from "@/lib/api";
import type { ApiError } from "@/lib/errors";
import {
  formatCell,
  formatIdCell,
  formatInt,
  formatPercent,
} from "@/lib/format";
import { useStaggerIn } from "@/lib/motion";

const TYPE_OPTIONS: { value: ColType; label: string }[] = [
  { value: "numeric", label: "Angka (numeric)" },
  { value: "datetime", label: "Tanggal (datetime)" },
  { value: "time", label: "Jam (time)" },
  { value: "categorical", label: "Kategori (categorical)" },
  { value: "text", label: "Teks (text)" },
];

interface InspectPanelProps {
  dataset: DatasetMeta;
  isUpdating: boolean;
  error: ApiError | null;
  onOverrideType: (column: string, nextType: ColType) => void;
  onFlipDayFirst: () => void;
  onNext: () => void;
}

export function InspectPanel({
  dataset,
  isUpdating,
  error,
  onOverrideType,
  onFlipDayFirst,
  onNext,
}: InspectPanelProps) {
  const chipsRef = useRef<HTMLDivElement>(null);
  const headingRef = useRef<HTMLHeadingElement>(null);
  useStaggerIn(chipsRef, ".stat-chip", dataset.datasetId);

  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  const sepLabel =
    dataset.delimiter === "\t"
      ? "TAB"
      : dataset.delimiter === ","
        ? "koma (,)"
        : dataset.delimiter;

  return (
    <section aria-labelledby="heading-periksa" className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-rule pb-4">
        <div className="space-y-1">
          <h2
            ref={headingRef}
            id="heading-periksa"
            tabIndex={-1}
            className="font-display text-2xl font-medium text-ink focus:outline-none"
          >
            2. Periksa
          </h2>
          <p className="text-sm text-ink-2">
            Periksa deteksi encoding, pemisah, tipe kolom, dan 10 baris pertama.
          </p>
        </div>
        <button
          type="button"
          onClick={onNext}
          className="rounded-[4px] border border-accent bg-accent px-4 py-2 text-xs font-medium text-accent-ink hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          Lanjut ke Bersihkan
        </button>
      </div>

      {/* Parse stats + completeness ring */}
      <div className="flex flex-wrap items-center justify-between gap-6 rounded-[4px] border border-rule bg-surface p-4">
        <div ref={chipsRef} className="flex flex-wrap items-center gap-6">
          <div className="stat-chip space-y-0.5">
            <div className="text-xs uppercase tracking-wide text-ink-2">
              Baris asli
            </div>
            <div className="text-xl">
              <Counter targetValue={dataset.rowsOriginal} />
            </div>
          </div>
          <div className="stat-chip space-y-0.5">
            <div className="text-xs uppercase tracking-wide text-ink-2">
              Kolom
            </div>
            <div className="text-xl">
              <Counter targetValue={dataset.columns.length} />
            </div>
          </div>
          <div className="stat-chip space-y-0.5">
            <div className="text-xs uppercase tracking-wide text-ink-2">
              Encoding
            </div>
            <div className="num text-sm font-medium text-ink">
              {dataset.encoding}
            </div>
          </div>
          <div className="stat-chip space-y-0.5">
            <div className="text-xs uppercase tracking-wide text-ink-2">
              Pemisah
            </div>
            <div className="num text-sm font-medium text-ink">{sepLabel}</div>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <GaugeChart
            size={68}
            gap={40}
            progress={dataset.completenessPct}
            showValue
            circleWidth={6}
            progressWidth={6}
            progressClassName="text-accent"
            trackClassName="text-rule"
          />
          <div className="text-xs text-ink-2">
            <div className="font-medium text-ink">Kelengkapan</div>
            <div>sel terisi</div>
          </div>
        </div>
      </div>

      <ErrorNotice error={error} />

      {/* Warnings */}
      {dataset.warnings.length > 0 ? (
        <div className="space-y-2 rounded-[4px] border border-rule bg-surface p-4">
          <h3 className="text-xs font-medium uppercase tracking-wide text-ink-2">
            Catatan deteksi ({formatInt(dataset.warnings.length)})
          </h3>
          <ul className="space-y-2 text-sm">
            {dataset.warnings.map((w, idx) => (
              <li
                key={`${w.code}-${w.column ?? "all"}-${idx}`}
                className="flex flex-wrap items-center justify-between gap-2 border-t border-rule pt-2 first:border-t-0 first:pt-0"
              >
                <span className="text-ink">
                  {w.column ? (
                    <strong className="font-medium">{w.column}: </strong>
                  ) : null}
                  {w.message}
                </span>
                {w.code === "DATE_FORMAT_AMBIGUOUS" ? (
                  <button
                    type="button"
                    disabled={isUpdating}
                    onClick={onFlipDayFirst}
                    className="rounded-[4px] border border-ink-2 bg-paper px-2.5 py-1 text-xs font-medium text-ink hover:border-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50"
                  >
                    Baca sebagai bulan/hari
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
        </div>
      ) : null}

      {/* Column types table */}
      <div className="space-y-2">
        <h3 className="text-xs font-medium uppercase tracking-wide text-ink-2">
          Tipe kolom (dapat dikoreksi)
        </h3>
        <div className="overflow-x-auto rounded-[4px] border border-rule bg-surface">
          <table className="w-full border-collapse text-left text-sm">
            <thead>
              <tr className="border-b border-rule text-xs uppercase tracking-wide text-ink-2">
                <th className="px-3 py-2.5 font-medium">Nama normalisasi</th>
                <th className="px-3 py-2.5 font-medium">Nama asli</th>
                <th className="px-3 py-2.5 font-medium">Tipe</th>
                <th className="px-3 py-2.5 text-right font-medium">Kosong</th>
              </tr>
            </thead>
            <tbody>
              {dataset.columns.map((col) => (
                <tr
                  key={col.name}
                  className="border-b border-rule last:border-b-0"
                >
                  <td className="num px-3 py-2 font-medium text-ink">
                    <span className="inline-flex items-center gap-1.5">
                      <span>{col.name}</span>
                      {col.role === "id" ? (
                        <span className="rounded-[3px] border border-rule bg-paper px-1.5 py-0.5 text-[10px] font-medium uppercase tracking-wide text-ink-2">
                          ID
                        </span>
                      ) : null}
                    </span>
                  </td>
                  <td
                    className="max-w-[220px] truncate px-3 py-2 text-ink-2"
                    title={col.originalName}
                  >
                    {col.originalName || "—"}
                  </td>
                  <td className="px-3 py-2">
                    <select
                      aria-label={`Tipe kolom ${col.name}`}
                      disabled={isUpdating}
                      value={col.type}
                      onChange={(e) =>
                        onOverrideType(col.name, e.target.value as ColType)
                      }
                      className="rounded-[4px] border border-ink-2 bg-paper px-2 py-1 text-xs text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50"
                    >
                      {TYPE_OPTIONS.map((opt) => (
                        <option key={opt.value} value={opt.value}>
                          {opt.label}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td
                    className={`num px-3 py-2 text-right ${
                      col.missing > 0 ? "font-medium text-warn" : "text-ink-2"
                    }`}
                  >
                    {formatInt(col.missing)} ({formatPercent(col.missingPct)})
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* Preview 10 rows */}
      <div className="space-y-2">
        <h3 className="text-xs font-medium uppercase tracking-wide text-ink-2">
          Pratinjau 10 baris pertama
        </h3>
        <div className="overflow-x-auto rounded-[4px] border border-rule bg-surface">
          <table className="w-full border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-rule uppercase tracking-wide text-ink-2">
                {dataset.columns.map((col) => (
                  <th
                    key={col.name}
                    className={`whitespace-nowrap px-3 py-2.5 font-medium ${
                      col.type === "numeric" && col.role !== "id"
                        ? "text-right"
                        : ""
                    }`}
                  >
                    {col.name}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {dataset.preview.map((row, rIdx) => (
                <tr
                  key={`preview-${rIdx}-${String(row[dataset.columns[0]?.name ?? ""] ?? "")}`}
                  className="border-b border-rule last:border-b-0"
                >
                  {dataset.columns.map((col) => {
                    const val = row[col.name];
                    const isId = col.role === "id";
                    const isNum =
                      !isId &&
                      col.type === "numeric" &&
                      typeof val === "number";
                    return (
                      <td
                        key={col.name}
                        className={`max-w-[220px] truncate px-3 py-2 ${
                          isId
                            ? "num text-left text-ink"
                            : isNum
                              ? "num text-right text-ink"
                              : "text-ink"
                        } ${val === null || val === undefined || val === "" ? "text-ink-2" : ""}`}
                        title={
                          val !== null && val !== undefined
                            ? String(val)
                            : undefined
                        }
                      >
                        {isId ? formatIdCell(val) : formatCell(val)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </section>
  );
}
