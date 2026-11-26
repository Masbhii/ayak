"use client";

import { useEffect, useRef, useState } from "react";
import Spinner from "@/animata/progress/spinner";
import { ErrorNotice } from "@/components/ayak/ErrorNotice";
import type {
  CategoricalSummary,
  DatetimeSummary,
  NumericSummary,
  SummaryResponse,
} from "@/lib/api";
import type { ApiError } from "@/lib/errors";
import { formatInt, formatNumber } from "@/lib/format";

type SortDir = "asc" | "desc";

function sortRows<T extends Record<string, unknown>>(
  rows: T[],
  key: keyof T,
  dir: SortDir,
): T[] {
  return [...rows].sort((a, b) => {
    const va = a[key];
    const vb = b[key];
    if (va === null || va === undefined) return 1;
    if (vb === null || vb === undefined) return -1;
    let cmp = 0;
    if (typeof va === "number" && typeof vb === "number") {
      cmp = va - vb;
    } else {
      cmp = String(va).localeCompare(String(vb), "id-ID");
    }
    return dir === "asc" ? cmp : -cmp;
  });
}

function SortHeader({
  label,
  active,
  dir,
  alignRight,
  onClick,
}: {
  label: string;
  active: boolean;
  dir: SortDir;
  alignRight?: boolean;
  onClick: () => void;
}) {
  return (
    <th
      aria-sort={active ? (dir === "asc" ? "ascending" : "descending") : "none"}
      className={`px-3 py-2.5 font-medium ${alignRight ? "text-right" : "text-left"}`}
    >
      <button
        type="button"
        onClick={onClick}
        className="inline-flex items-center gap-1 uppercase tracking-wide hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <span>{label}</span>
        {active ? (
          <span className="num text-[10px]">{dir === "asc" ? "↑" : "↓"}</span>
        ) : null}
      </button>
    </th>
  );
}

interface SummaryTablesProps {
  summary: SummaryResponse | undefined;
  isLoading: boolean;
  error: ApiError | null;
  onNext: () => void;
}

export function SummaryTables({
  summary,
  isLoading,
  error,
  onNext,
}: SummaryTablesProps) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  const [numSort, setNumSort] = useState<{
    key: keyof NumericSummary;
    dir: SortDir;
  }>({
    key: "column",
    dir: "asc",
  });
  const [catSort, setCatSort] = useState<{
    key: keyof CategoricalSummary;
    dir: SortDir;
  }>({
    key: "column",
    dir: "asc",
  });
  const [dtSort, setDtSort] = useState<{
    key: keyof DatetimeSummary;
    dir: SortDir;
  }>({
    key: "column",
    dir: "asc",
  });

  const toggle = <T,>(
    cur: { key: keyof T; dir: SortDir },
    key: keyof T,
    set: (next: { key: keyof T; dir: SortDir }) => void,
  ) => {
    set({
      key,
      dir: cur.key === key && cur.dir === "asc" ? "desc" : "asc",
    });
  };

  return (
    <section aria-labelledby="heading-ringkasan" className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-rule pb-4">
        <div className="space-y-1">
          <h2
            ref={headingRef}
            id="heading-ringkasan"
            tabIndex={-1}
            className="font-display text-2xl font-medium text-ink focus:outline-none"
          >
            4. Ringkasan
          </h2>
          <p className="text-sm text-ink-2">
            Statistik deskriptif dihitung dari data setelah pembersihan. Klik
            header kolom untuk mengurutkan.
          </p>
        </div>
        <button
          type="button"
          onClick={onNext}
          className="rounded-[4px] border border-accent bg-accent px-4 py-2 text-xs font-medium text-accent-ink hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          Lanjut ke Grafik
        </button>
      </div>

      <ErrorNotice error={error} />

      {isLoading ? (
        <div className="flex items-center gap-3 rounded-[4px] border border-rule bg-surface p-6 text-sm text-ink-2">
          <Spinner outerSize="h-5 w-5" childSize="h-3.5 w-3.5" />
          <span>Menghitung statistik ringkasan...</span>
        </div>
      ) : null}

      {summary ? (
        <div className="space-y-6">
          {/* Numeric */}
          {summary.numeric.length > 0 ? (
            <div className="space-y-2">
              <h3 className="text-xs font-medium uppercase tracking-wide text-ink-2">
                Kolom angka ({formatInt(summary.numeric.length)})
              </h3>
              <div className="overflow-x-auto rounded-[4px] border border-rule bg-surface">
                <table className="w-full border-collapse text-xs">
                  <thead>
                    <tr className="border-b border-rule text-ink-2">
                      <SortHeader
                        label="Kolom"
                        active={numSort.key === "column"}
                        dir={numSort.dir}
                        onClick={() => toggle(numSort, "column", setNumSort)}
                      />
                      <SortHeader
                        label="Terisi"
                        alignRight
                        active={numSort.key === "count"}
                        dir={numSort.dir}
                        onClick={() => toggle(numSort, "count", setNumSort)}
                      />
                      <SortHeader
                        label="Kosong"
                        alignRight
                        active={numSort.key === "missing"}
                        dir={numSort.dir}
                        onClick={() => toggle(numSort, "missing", setNumSort)}
                      />
                      <SortHeader
                        label="Rata-rata"
                        alignRight
                        active={numSort.key === "mean"}
                        dir={numSort.dir}
                        onClick={() => toggle(numSort, "mean", setNumSort)}
                      />
                      <SortHeader
                        label="Median"
                        alignRight
                        active={numSort.key === "median"}
                        dir={numSort.dir}
                        onClick={() => toggle(numSort, "median", setNumSort)}
                      />
                      <SortHeader
                        label="Min"
                        alignRight
                        active={numSort.key === "min"}
                        dir={numSort.dir}
                        onClick={() => toggle(numSort, "min", setNumSort)}
                      />
                      <SortHeader
                        label="Maks"
                        alignRight
                        active={numSort.key === "max"}
                        dir={numSort.dir}
                        onClick={() => toggle(numSort, "max", setNumSort)}
                      />
                    </tr>
                  </thead>
                  <tbody>
                    {sortRows(summary.numeric, numSort.key, numSort.dir).map(
                      (r) => (
                        <tr
                          key={r.column}
                          className="border-b border-rule last:border-b-0"
                        >
                          <td className="num px-3 py-2 font-medium text-ink">
                            {r.column}
                          </td>
                          <td className="num px-3 py-2 text-right text-ink">
                            {formatInt(r.count)}
                          </td>
                          <td
                            className={`num px-3 py-2 text-right ${r.missing > 0 ? "font-medium text-warn" : "text-ink-2"}`}
                          >
                            {formatInt(r.missing)}
                          </td>
                          <td className="num px-3 py-2 text-right text-ink">
                            {formatNumber(r.mean)}
                          </td>
                          <td className="num px-3 py-2 text-right text-ink">
                            {formatNumber(r.median)}
                          </td>
                          <td className="num px-3 py-2 text-right text-ink">
                            {formatNumber(r.min)}
                          </td>
                          <td className="num px-3 py-2 text-right text-ink">
                            {formatNumber(r.max)}
                          </td>
                        </tr>
                      ),
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}

          {/* Categorical / Text */}
          {summary.categorical.length > 0 ? (
            <div className="space-y-2">
              <h3 className="text-xs font-medium uppercase tracking-wide text-ink-2">
                Kolom kategori &amp; teks (
                {formatInt(summary.categorical.length)})
              </h3>
              <div className="overflow-x-auto rounded-[4px] border border-rule bg-surface">
                <table className="w-full border-collapse text-xs">
                  <thead>
                    <tr className="border-b border-rule text-ink-2">
                      <SortHeader
                        label="Kolom"
                        active={catSort.key === "column"}
                        dir={catSort.dir}
                        onClick={() => toggle(catSort, "column", setCatSort)}
                      />
                      <SortHeader
                        label="Terisi"
                        alignRight
                        active={catSort.key === "count"}
                        dir={catSort.dir}
                        onClick={() => toggle(catSort, "count", setCatSort)}
                      />
                      <SortHeader
                        label="Kosong"
                        alignRight
                        active={catSort.key === "missing"}
                        dir={catSort.dir}
                        onClick={() => toggle(catSort, "missing", setCatSort)}
                      />
                      <SortHeader
                        label="Unik"
                        alignRight
                        active={catSort.key === "unique"}
                        dir={catSort.dir}
                        onClick={() => toggle(catSort, "unique", setCatSort)}
                      />
                      <SortHeader
                        label="Terbanyak"
                        active={catSort.key === "top"}
                        dir={catSort.dir}
                        onClick={() => toggle(catSort, "top", setCatSort)}
                      />
                      <SortHeader
                        label="Frekuensi"
                        alignRight
                        active={catSort.key === "topCount"}
                        dir={catSort.dir}
                        onClick={() => toggle(catSort, "topCount", setCatSort)}
                      />
                    </tr>
                  </thead>
                  <tbody>
                    {sortRows(
                      summary.categorical,
                      catSort.key,
                      catSort.dir,
                    ).map((r) => (
                      <tr
                        key={r.column}
                        className="border-b border-rule last:border-b-0"
                      >
                        <td className="num px-3 py-2 font-medium text-ink">
                          {r.column}
                        </td>
                        <td className="num px-3 py-2 text-right text-ink">
                          {formatInt(r.count)}
                        </td>
                        <td
                          className={`num px-3 py-2 text-right ${r.missing > 0 ? "font-medium text-warn" : "text-ink-2"}`}
                        >
                          {formatInt(r.missing)}
                        </td>
                        <td className="num px-3 py-2 text-right text-ink">
                          {formatInt(r.unique)}
                        </td>
                        <td
                          className="max-w-[200px] truncate px-3 py-2 text-ink"
                          title={r.top ?? undefined}
                        >
                          {r.top ?? "—"}
                        </td>
                        <td className="num px-3 py-2 text-right text-ink">
                          {formatInt(r.topCount)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}

          {/* Datetime */}
          {summary.datetime.length > 0 ? (
            <div className="space-y-2">
              <h3 className="text-xs font-medium uppercase tracking-wide text-ink-2">
                Kolom tanggal ({formatInt(summary.datetime.length)})
              </h3>
              <div className="overflow-x-auto rounded-[4px] border border-rule bg-surface">
                <table className="w-full border-collapse text-xs">
                  <thead>
                    <tr className="border-b border-rule text-ink-2">
                      <SortHeader
                        label="Kolom"
                        active={dtSort.key === "column"}
                        dir={dtSort.dir}
                        onClick={() => toggle(dtSort, "column", setDtSort)}
                      />
                      <SortHeader
                        label="Terisi"
                        alignRight
                        active={dtSort.key === "count"}
                        dir={dtSort.dir}
                        onClick={() => toggle(dtSort, "count", setDtSort)}
                      />
                      <SortHeader
                        label="Kosong"
                        alignRight
                        active={dtSort.key === "missing"}
                        dir={dtSort.dir}
                        onClick={() => toggle(dtSort, "missing", setDtSort)}
                      />
                      <SortHeader
                        label="Paling awal"
                        active={dtSort.key === "min"}
                        dir={dtSort.dir}
                        onClick={() => toggle(dtSort, "min", setDtSort)}
                      />
                      <SortHeader
                        label="Paling akhir"
                        active={dtSort.key === "max"}
                        dir={dtSort.dir}
                        onClick={() => toggle(dtSort, "max", setDtSort)}
                      />
                    </tr>
                  </thead>
                  <tbody>
                    {sortRows(summary.datetime, dtSort.key, dtSort.dir).map(
                      (r) => (
                        <tr
                          key={r.column}
                          className="border-b border-rule last:border-b-0"
                        >
                          <td className="num px-3 py-2 font-medium text-ink">
                            {r.column}
                          </td>
                          <td className="num px-3 py-2 text-right text-ink">
                            {formatInt(r.count)}
                          </td>
                          <td
                            className={`num px-3 py-2 text-right ${r.missing > 0 ? "font-medium text-warn" : "text-ink-2"}`}
                          >
                            {formatInt(r.missing)}
                          </td>
                          <td className="num px-3 py-2 text-ink">
                            {r.min ? r.min.slice(0, 10) : "—"}
                          </td>
                          <td className="num px-3 py-2 text-ink">
                            {r.max ? r.max.slice(0, 10) : "—"}
                          </td>
                        </tr>
                      ),
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
