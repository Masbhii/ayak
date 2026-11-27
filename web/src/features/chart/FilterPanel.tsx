"use client";

import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { type ChartFilters, type ColumnMeta, getColumnValues } from "@/lib/api";
import { formatInt } from "@/lib/format";

interface FilterPanelProps {
  datasetId: string;
  columns: ColumnMeta[];
  filters: ChartFilters;
  onChange: (next: ChartFilters) => void;
  onSessionExpired: () => void;
}

export function FilterPanel({
  datasetId,
  columns,
  filters,
  onChange,
  onSessionExpired,
}: FilterPanelProps) {
  const [selectedCol, setSelectedCol] = useState<string>(
    columns[0]?.name ?? "",
  );
  const [catMode, setCatMode] = useState<"include" | "exclude">("include");
  const activeCol = columns.find((c) => c.name === selectedCol) ?? columns[0];

  const { data: colValues, isLoading } = useQuery({
    queryKey: ["column-values", datasetId, activeCol?.name],
    queryFn: async () => {
      if (!activeCol) return null;
      try {
        return await getColumnValues(datasetId, activeCol.name, 50);
      } catch (err) {
        if ((err as { code?: string }).code === "DATASET_NOT_FOUND") {
          onSessionExpired();
        }
        throw err;
      }
    },
    enabled: Boolean(activeCol),
  });

  if (!activeCol) return null;

  const hasActiveFilters =
    Object.keys(filters.categorical ?? {}).length > 0 ||
    Object.keys(filters.categoricalExclude ?? {}).length > 0 ||
    Object.keys(filters.date ?? {}).length > 0 ||
    Object.keys(filters.numeric ?? {}).length > 0;

  const toggleCatValue = (
    col: string,
    val: string,
    mode: "include" | "exclude" = catMode,
  ) => {
    const bucket = mode === "include" ? "categorical" : "categoricalExclude";
    const current = filters[bucket]?.[col] ?? [];
    const exists = current.includes(val);
    const nextList = exists
      ? current.filter((v) => v !== val)
      : [...current, val];
    const nextMap = { ...(filters[bucket] ?? {}) };
    if (nextList.length === 0) {
      delete nextMap[col];
    } else {
      nextMap[col] = nextList;
    }
    onChange({
      ...filters,
      [bucket]: Object.keys(nextMap).length ? nextMap : undefined,
    });
  };

  const updateDate = (col: string, bound: "start" | "end", value: string) => {
    const prev = filters.date?.[col] ?? {};
    const nextRange = { ...prev, [bound]: value || undefined };
    const nextDate = { ...(filters.date ?? {}) };
    if (!nextRange.start && !nextRange.end) {
      delete nextDate[col];
    } else {
      nextDate[col] = nextRange;
    }
    onChange({
      ...filters,
      date: Object.keys(nextDate).length ? nextDate : undefined,
    });
  };

  const updateNum = (col: string, bound: "min" | "max", value: string) => {
    const prev = filters.numeric?.[col] ?? {};
    const parsed = value === "" ? undefined : Number(value);
    const nextRange = {
      ...prev,
      [bound]: Number.isNaN(parsed) ? undefined : parsed,
    };
    const nextNum = { ...(filters.numeric ?? {}) };
    if (nextRange.min === undefined && nextRange.max === undefined) {
      delete nextNum[col];
    } else {
      nextNum[col] = nextRange;
    }
    onChange({
      ...filters,
      numeric: Object.keys(nextNum).length ? nextNum : undefined,
    });
  };

  const isCatCol =
    activeCol.type === "categorical" || activeCol.type === "text";

  return (
    <div className="space-y-3 rounded-[4px] border border-rule bg-surface p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <label
            htmlFor="filter-col"
            className="text-xs font-medium uppercase tracking-wide text-ink-2"
          >
            Filter kolom
          </label>
          <select
            id="filter-col"
            value={activeCol.name}
            onChange={(e) => setSelectedCol(e.target.value)}
            className="rounded-[4px] border border-ink-2 bg-paper px-2.5 py-1 text-xs text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            {columns.map((c) => (
              <option key={c.name} value={c.name}>
                {c.name} ({c.type})
              </option>
            ))}
          </select>

          {isCatCol ? (
            <fieldset
              aria-label="Mode filter kategori"
              className="inline-flex rounded-[4px] border border-ink-2 bg-paper p-0.5 text-[11px]"
            >
              <button
                type="button"
                onClick={() => setCatMode("include")}
                className={`rounded-[3px] px-2 py-0.5 font-medium transition-colors ${
                  catMode === "include"
                    ? "bg-accent text-accent-ink"
                    : "text-ink-2 hover:text-ink"
                }`}
              >
                Adalah (is)
              </button>
              <button
                type="button"
                onClick={() => setCatMode("exclude")}
                className={`rounded-[3px] px-2 py-0.5 font-medium transition-colors ${
                  catMode === "exclude"
                    ? "bg-warn text-accent-ink"
                    : "text-ink-2 hover:text-ink"
                }`}
              >
                Bukan (is not)
              </button>
            </fieldset>
          ) : null}
        </div>

        {hasActiveFilters ? (
          <button
            type="button"
            onClick={() => onChange({})}
            className="rounded-[4px] border border-ink-2 bg-paper px-2.5 py-1 text-xs text-ink hover:border-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            Hapus semua filter
          </button>
        ) : null}
      </div>

      {/* Active tag summary bar */}
      {hasActiveFilters ? (
        <div className="flex flex-wrap gap-1.5 border-b border-rule pb-2.5 text-[11px]">
          {Object.entries(filters.categorical ?? {}).flatMap(([col, vals]) =>
            vals.map((v) => (
              <button
                key={`inc-${col}-${v}`}
                type="button"
                onClick={() => toggleCatValue(col, v, "include")}
                className="inline-flex items-center gap-1 rounded-[4px] border border-accent bg-accent/10 px-2 py-0.5 text-ink hover:bg-accent/20"
                title="Klik untuk menghapus filter"
              >
                <span className="text-ink-2">{col} =</span>
                <span className="font-medium">{v}</span>
                <span aria-hidden>×</span>
              </button>
            )),
          )}
          {Object.entries(filters.categoricalExclude ?? {}).flatMap(
            ([col, vals]) =>
              vals.map((v) => (
                <button
                  key={`exc-${col}-${v}`}
                  type="button"
                  onClick={() => toggleCatValue(col, v, "exclude")}
                  className="inline-flex items-center gap-1 rounded-[4px] border border-warn bg-warn/10 px-2 py-0.5 text-ink hover:bg-warn/20"
                  title="Klik untuk menghapus filter"
                >
                  <span className="text-warn">{col} ≠</span>
                  <span className="font-medium">{v}</span>
                  <span aria-hidden>×</span>
                </button>
              )),
          )}
        </div>
      ) : null}

      {isLoading ? (
        <p className="text-xs text-ink-2">Memuat nilai filter...</p>
      ) : null}

      {colValues && "values" in colValues ? (
        <div className="flex max-h-36 flex-wrap gap-2 overflow-y-auto pt-1">
          {colValues.values.map((item) => {
            const isIncluded = (
              filters.categorical?.[activeCol.name] ?? []
            ).includes(item.value);
            const isExcluded = (
              filters.categoricalExclude?.[activeCol.name] ?? []
            ).includes(item.value);
            const active = catMode === "include" ? isIncluded : isExcluded;
            const toneClass = isExcluded
              ? "border-warn bg-warn/10 text-ink"
              : isIncluded
                ? "border-accent bg-accent/10 text-ink"
                : "border-rule bg-paper text-ink-2 hover:text-ink";
            return (
              <label
                key={item.value}
                className={`inline-flex cursor-pointer items-center gap-1.5 rounded-[4px] border px-2 py-1 text-xs transition-colors ${toneClass}`}
              >
                <input
                  type="checkbox"
                  checked={active}
                  onChange={() =>
                    toggleCatValue(activeCol.name, item.value, catMode)
                  }
                  className="size-3.5 accent-accent"
                />
                {isExcluded ? (
                  <span className="font-mono text-[10px] text-warn">≠</span>
                ) : null}
                <span className="max-w-[160px] truncate" title={item.value}>
                  {item.value}
                </span>
                <span className="num text-[10px] text-ink-2">
                  ({formatInt(item.count)})
                </span>
              </label>
            );
          })}
        </div>
      ) : null}

      {colValues && "min" in colValues && activeCol.type === "datetime" ? (
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <label className="flex items-center gap-1.5 text-ink-2">
            <span>Dari</span>
            <input
              type="date"
              value={filters.date?.[activeCol.name]?.start ?? ""}
              min={colValues.min ? String(colValues.min) : undefined}
              max={colValues.max ? String(colValues.max) : undefined}
              onChange={(e) =>
                updateDate(activeCol.name, "start", e.target.value)
              }
              className="num rounded-[4px] border border-ink-2 bg-paper px-2 py-1 text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          </label>
          <label className="flex items-center gap-1.5 text-ink-2">
            <span>Sampai</span>
            <input
              type="date"
              value={filters.date?.[activeCol.name]?.end ?? ""}
              min={colValues.min ? String(colValues.min) : undefined}
              max={colValues.max ? String(colValues.max) : undefined}
              onChange={(e) =>
                updateDate(activeCol.name, "end", e.target.value)
              }
              className="num rounded-[4px] border border-ink-2 bg-paper px-2 py-1 text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          </label>
        </div>
      ) : null}

      {colValues && "min" in colValues && activeCol.type === "numeric" ? (
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <label className="flex items-center gap-1.5 text-ink-2">
            <span>Min</span>
            <input
              type="number"
              placeholder={
                colValues.min !== null ? String(colValues.min) : undefined
              }
              value={filters.numeric?.[activeCol.name]?.min ?? ""}
              onChange={(e) => updateNum(activeCol.name, "min", e.target.value)}
              className="num w-28 rounded-[4px] border border-ink-2 bg-paper px-2 py-1 text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          </label>
          <label className="flex items-center gap-1.5 text-ink-2">
            <span>Maks</span>
            <input
              type="number"
              placeholder={
                colValues.max !== null ? String(colValues.max) : undefined
              }
              value={filters.numeric?.[activeCol.name]?.max ?? ""}
              onChange={(e) => updateNum(activeCol.name, "max", e.target.value)}
              className="num w-28 rounded-[4px] border border-ink-2 bg-paper px-2 py-1 text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            />
          </label>
        </div>
      ) : null}
    </div>
  );
}
