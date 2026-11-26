"use client";

import { useEffect, useRef } from "react";
import { ErrorNotice } from "@/components/ayak/ErrorNotice";
import { summarizeReport } from "@/components/ayak/ImpactBar";
import type {
  CleaningOptions,
  CleaningReport,
  MissingStrategy,
} from "@/lib/api";
import type { ApiError } from "@/lib/errors";

const DEFAULT_OPTIONS: CleaningOptions = {
  dropEmptyColumns: false,
  dropDuplicates: false,
  missing: "leave",
};

interface CleaningPanelProps {
  options: CleaningOptions;
  report: CleaningReport | null;
  isUpdating: boolean;
  error: ApiError | null;
  onChange: (next: CleaningOptions) => void;
  onNext: () => void;
}

export function CleaningPanel({
  options,
  report,
  isUpdating,
  error,
  onChange,
  onNext,
}: CleaningPanelProps) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  const isDirty =
    options.dropEmptyColumns ||
    options.dropDuplicates ||
    options.missing !== "leave";

  return (
    <section aria-labelledby="heading-bersihkan" className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-4 border-b border-rule pb-4">
        <div className="space-y-1">
          <h2
            ref={headingRef}
            id="heading-bersihkan"
            tabIndex={-1}
            className="font-display text-2xl font-medium text-ink focus:outline-none"
          >
            3. Bersihkan
          </h2>
          <p className="text-sm text-ink-2">
            Tidak ada yang diubah otomatis. Pilih pembersihan yang Anda
            perlukan.
          </p>
        </div>
        <button
          type="button"
          onClick={onNext}
          className="rounded-[4px] border border-accent bg-accent px-4 py-2 text-xs font-medium text-accent-ink hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          Lanjut ke Ringkasan
        </button>
      </div>

      <div className="space-y-5 rounded-[4px] border border-rule bg-surface p-5">
        <div className="space-y-3">
          <label className="flex cursor-pointer items-center gap-3 text-sm text-ink">
            <input
              type="checkbox"
              disabled={isUpdating}
              checked={options.dropEmptyColumns}
              onChange={(e) =>
                onChange({ ...options, dropEmptyColumns: e.target.checked })
              }
              className="size-4 accent-accent"
            />
            <span>Hapus kolom yang kosong seluruhnya</span>
          </label>

          <label className="flex cursor-pointer items-center gap-3 text-sm text-ink">
            <input
              type="checkbox"
              disabled={isUpdating}
              checked={options.dropDuplicates}
              onChange={(e) =>
                onChange({ ...options, dropDuplicates: e.target.checked })
              }
              className="size-4 accent-accent"
            />
            <span>Hapus baris duplikat</span>
          </label>
        </div>

        <fieldset className="space-y-2 border-t border-rule pt-4">
          <legend className="text-xs font-medium uppercase tracking-wide text-ink-2">
            Nilai kosong
          </legend>
          <div className="flex flex-col gap-2.5 pt-1">
            {(
              [
                { value: "leave", label: "Biarkan" },
                { value: "drop_rows", label: "Hapus barisnya" },
                {
                  value: "fill_mean",
                  label: "Isi dengan rata-rata (kolom angka saja)",
                },
              ] as { value: MissingStrategy; label: string }[]
            ).map((opt) => (
              <label
                key={opt.value}
                className="flex cursor-pointer items-center gap-3 text-sm text-ink"
              >
                <input
                  type="radio"
                  name="missing-strategy"
                  disabled={isUpdating}
                  checked={options.missing === opt.value}
                  onChange={() => onChange({ ...options, missing: opt.value })}
                  className="size-4 accent-accent"
                />
                <span>{opt.label}</span>
              </label>
            ))}
          </div>
        </fieldset>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-rule pt-4 text-sm">
          <p className="text-ink-2">{summarizeReport(report)}</p>
          <button
            type="button"
            disabled={!isDirty || isUpdating}
            onClick={() => onChange(DEFAULT_OPTIONS)}
            className="rounded-[4px] border border-ink-2 bg-paper px-3 py-1.5 text-xs font-medium text-ink hover:border-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-45"
          >
            Kembalikan ke data asli
          </button>
        </div>
      </div>

      <ErrorNotice error={error} />
    </section>
  );
}
