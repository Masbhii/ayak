"use client";

import { useQuery } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import Spinner from "@/animata/progress/spinner";
import { ErrorNotice } from "@/components/ayak/ErrorNotice";
import { ExplainDisclosure } from "@/components/ayak/ExplainDisclosure";
import {
  addCleaningStep,
  type CleaningStepsResponse,
  type FixDescriptor,
  getQualityReport,
  listCleaningSteps,
  type QualityIssue,
  type QualityResponse,
  resetCleaningSteps,
  type StepImpact,
  undoLastCleaningStep,
} from "@/lib/api";
import type { ApiError } from "@/lib/errors";
import { formatInt, formatPercent } from "@/lib/format";
import { AnimatedNumber } from "@/lib/motion";

const SEVERITY_META: Record<
  QualityIssue["severity"],
  { label: string; groupTitle: string; badgeClass: string }
> = {
  problem: {
    label: "Masalah",
    groupTitle: "Masalah format & struktur",
    badgeClass: "border-warn bg-warn/10 text-warn",
  },
  warning: {
    label: "Perhatian",
    groupTitle: "Perlu diperhatikan",
    badgeClass: "border-ink-2 bg-paper text-ink",
  },
  info: {
    label: "Info",
    groupTitle: "Informasi tambahan",
    badgeClass: "border-rule bg-paper text-ink-2",
  },
};

const FIX_LABELS: Record<string, string> = {
  trim_whitespace: "Rapikan spasi",
  normalize_case_variants: "Seragamkan huruf",
  drop_duplicates: "Hapus baris duplikat",
  drop_empty_columns: "Hapus kolom kosong",
  drop_empty_rows: "Hapus baris kosong",
  drop_columns: "Hapus kolom",
  drop_rows_missing: "Hapus baris bernilai kosong",
  fill_missing: "Isi nilai kosong",
  unify_date_format: "Seragamkan format tanggal",
  unify_number_format: "Seragamkan format angka",
  combine_date_time: "Gabungkan tanggal & jam",
};

interface CleaningPanelProps {
  datasetId: string;
  version: number;
  onDatasetMutated: (summaryMessage?: string) => Promise<void>;
  onSessionExpired: () => void;
  onNext: () => void;
}

export function CleaningPanel({
  datasetId,
  version,
  onDatasetMutated,
  onSessionExpired,
  onNext,
}: CleaningPanelProps) {
  const headingRef = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    headingRef.current?.focus();
  }, []);

  const [previewIssueId, setPreviewIssueId] = useState<string | null>(null);
  const [previewFix, setPreviewFix] = useState<FixDescriptor | null>(null);
  const [previewImpact, setPreviewImpact] = useState<StepImpact | null>(null);
  const [isBusy, setIsBusy] = useState(false);
  const [actionError, setActionError] = useState<ApiError | null>(null);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  const qualityQuery = useQuery<QualityResponse, ApiError>({
    queryKey: ["quality", datasetId, version],
    queryFn: async () => {
      try {
        return await getQualityReport(datasetId);
      } catch (err) {
        if ((err as { code?: string }).code === "DATASET_NOT_FOUND") {
          onSessionExpired();
        }
        throw err;
      }
    },
  });

  const stepsQuery = useQuery<CleaningStepsResponse, ApiError>({
    queryKey: ["cleaning-steps", datasetId, version],
    queryFn: async () => {
      try {
        return await listCleaningSteps(datasetId);
      } catch (err) {
        if ((err as { code?: string }).code === "DATASET_NOT_FOUND") {
          onSessionExpired();
        }
        throw err;
      }
    },
  });

  const handleDryRun = async (issue: QualityIssue) => {
    if (!issue.fix) return;
    setIsBusy(true);
    setActionError(null);
    setStatusMessage(null);
    try {
      const res = await addCleaningStep(datasetId, issue.fix, true);
      setPreviewIssueId(issue.id);
      setPreviewFix(issue.fix);
      setPreviewImpact(res.impact);
    } catch (err) {
      if ((err as { code?: string }).code === "DATASET_NOT_FOUND") {
        onSessionExpired();
      } else {
        setActionError(err as ApiError);
      }
    } finally {
      setIsBusy(false);
    }
  };

  const handleApply = async () => {
    if (!previewFix) return;
    setIsBusy(true);
    setActionError(null);
    try {
      const res = await addCleaningStep(datasetId, previewFix, false);
      const msg =
        res.impact.changedCells === 0
          ? "Tidak ada yang berubah."
          : res.impact.message;
      setPreviewIssueId(null);
      setPreviewFix(null);
      setPreviewImpact(null);
      setStatusMessage(msg);
      await onDatasetMutated(msg);
    } catch (err) {
      if ((err as { code?: string }).code === "DATASET_NOT_FOUND") {
        onSessionExpired();
      } else {
        setActionError(err as ApiError);
      }
    } finally {
      setIsBusy(false);
    }
  };

  const handleUndo = async () => {
    setIsBusy(true);
    setActionError(null);
    setPreviewIssueId(null);
    setPreviewFix(null);
    setPreviewImpact(null);
    try {
      await undoLastCleaningStep(datasetId);
      setStatusMessage("Langkah terakhir diurungkan.");
      await onDatasetMutated("Langkah terakhir diurungkan.");
    } catch (err) {
      if ((err as { code?: string }).code === "DATASET_NOT_FOUND") {
        onSessionExpired();
      } else {
        setActionError(err as ApiError);
      }
    } finally {
      setIsBusy(false);
    }
  };

  const handleReset = async () => {
    setIsBusy(true);
    setActionError(null);
    setPreviewIssueId(null);
    setPreviewFix(null);
    setPreviewImpact(null);
    try {
      await resetCleaningSteps(datasetId);
      setStatusMessage("Data dikembalikan ke bentuk asli.");
      await onDatasetMutated("Data dikembalikan ke bentuk asli.");
    } catch (err) {
      if ((err as { code?: string }).code === "DATASET_NOT_FOUND") {
        onSessionExpired();
      } else {
        setActionError(err as ApiError);
      }
    } finally {
      setIsBusy(false);
    }
  };

  const quality = qualityQuery.data;
  const steps = stepsQuery.data?.steps ?? [];
  const groupedIssues: Record<QualityIssue["severity"], QualityIssue[]> = {
    problem: [],
    warning: [],
    info: [],
  };
  for (const issue of quality?.issues ?? []) {
    groupedIssues[issue.severity].push(issue);
  }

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
            Tidak ada perbaikan otomatis. Lihat dampaknya lebih dulu sebelum
            menerapkan, dan setiap langkah bisa diurungkan.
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

      {/* Progress summary strip */}
      {quality ? (
        <div
          aria-live="polite"
          className="grid grid-cols-1 gap-3 rounded-[4px] border border-rule bg-surface p-4 text-xs sm:grid-cols-3"
        >
          <div>
            <div className="uppercase tracking-wide text-ink-2">Baris</div>
            <div className="num mt-0.5 text-base font-medium text-ink">
              {formatInt(quality.original.rows)} →{" "}
              <AnimatedNumber value={quality.summary.rows} />
            </div>
          </div>
          <div>
            <div className="uppercase tracking-wide text-ink-2">Kolom</div>
            <div className="num mt-0.5 text-base font-medium text-ink">
              {formatInt(quality.original.columns)} →{" "}
              <AnimatedNumber value={quality.summary.columns} />
            </div>
          </div>
          <div>
            <div className="uppercase tracking-wide text-ink-2">
              Kelengkapan sel
            </div>
            <div className="num mt-0.5 text-base font-medium text-ink">
              {formatPercent(quality.original.completenessPct)} →{" "}
              {formatPercent(quality.summary.completenessPct)}
            </div>
          </div>
        </div>
      ) : null}

      {statusMessage ? (
        <output className="block rounded-[4px] border border-rule bg-surface px-4 py-2.5 text-xs text-ink">
          {statusMessage}
        </output>
      ) : null}

      <ErrorNotice error={actionError ?? qualityQuery.error ?? null} />

      {qualityQuery.isLoading ? (
        <div className="flex items-center gap-3 rounded-[4px] border border-rule bg-surface p-6 text-sm text-ink-2">
          <Spinner outerSize="h-5 w-5" childSize="h-3.5 w-3.5" />
          <span>Memeriksa kualitas data...</span>
        </div>
      ) : null}

      {/* Guided quality issues grouped by severity */}
      {quality && quality.issues.length === 0 ? (
        <div className="rounded-[4px] border border-rule bg-surface p-5 text-sm text-ink-2">
          Tidak ditemukan masalah kualitas pada data saat ini. Anda dapat
          langsung lanjut ke Ringkasan.
        </div>
      ) : null}

      {(["problem", "warning", "info"] as const).map((sev) => {
        const list = groupedIssues[sev];
        if (list.length === 0) return null;
        const meta = SEVERITY_META[sev];
        return (
          <div key={sev} className="space-y-3">
            <h3 className="text-xs font-medium uppercase tracking-wide text-ink-2">
              {meta.groupTitle} ({formatInt(list.length)})
            </h3>
            <div className="space-y-3">
              {list.map((issue) => {
                const isPreviewing = previewIssueId === issue.id;
                return (
                  <article
                    key={issue.id}
                    className="space-y-2.5 rounded-[4px] border border-rule bg-surface p-4"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0 flex-1 space-y-1">
                        <div className="flex flex-wrap items-center gap-2 text-xs">
                          <span
                            className={`rounded-[3px] border px-2 py-0.5 text-[11px] font-medium ${meta.badgeClass}`}
                          >
                            {meta.label}
                          </span>
                          {issue.column ? (
                            <code className="break-all font-mono text-[11px] text-ink">
                              {issue.column}
                            </code>
                          ) : null}
                          <span className="num text-[11px] text-ink-2">
                            {formatInt(issue.count)} {issue.unit ?? "baris"}
                            {issue.unit === "kolom" &&
                            issue.code !== "empty_columns"
                              ? ""
                              : ` (${formatPercent(issue.share * 100)})`}
                          </span>
                        </div>
                        <p className="break-words text-sm text-ink">
                          {issue.message}
                        </p>
                      </div>

                      {issue.fix ? (
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => handleDryRun(issue)}
                          className="shrink-0 rounded-[4px] border border-ink-2 bg-paper px-3 py-1.5 text-xs font-medium text-ink hover:border-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-45"
                        >
                          Perbaiki
                        </button>
                      ) : (
                        <span className="shrink-0 text-[11px] text-ink-2">
                          Periksa manual
                        </span>
                      )}
                    </div>

                    {/* Dry-run impact preview */}
                    {isPreviewing && previewImpact ? (
                      <div className="space-y-2.5 rounded-[4px] border border-accent bg-paper p-3 text-xs">
                        <div className="font-medium text-ink">
                          Pratinjau dampak (belum diterapkan):
                        </div>
                        <div className="flex flex-wrap gap-x-5 gap-y-1 text-ink-2">
                          <span className="num">
                            Baris: {formatInt(previewImpact.rowsBefore)} →{" "}
                            <strong className="text-ink">
                              {formatInt(previewImpact.rowsAfter)}
                            </strong>
                          </span>
                          <span className="num">
                            Kolom: {formatInt(previewImpact.columnsBefore)} →{" "}
                            <strong className="text-ink">
                              {formatInt(previewImpact.columnsAfter)}
                            </strong>
                          </span>
                          <span className="num">
                            Sel berubah:{" "}
                            <strong className="text-ink">
                              {formatInt(previewImpact.changedCells)}
                            </strong>
                          </span>
                          <span className="num">
                            Kelengkapan:{" "}
                            {formatPercent(previewImpact.completenessBefore)} →{" "}
                            <strong className="text-ink">
                              {formatPercent(previewImpact.completenessAfter)}
                            </strong>
                          </span>
                        </div>
                        <p className="text-ink">{previewImpact.message}</p>
                        <div className="flex flex-wrap gap-2 pt-1">
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={handleApply}
                            className="rounded-[4px] border border-accent bg-accent px-3.5 py-1.5 text-xs font-medium text-accent-ink hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-45"
                          >
                            Terapkan
                          </button>
                          <button
                            type="button"
                            disabled={isBusy}
                            onClick={() => {
                              setPreviewIssueId(null);
                              setPreviewFix(null);
                              setPreviewImpact(null);
                            }}
                            className="rounded-[4px] border border-ink-2 bg-surface px-3 py-1.5 text-xs font-medium text-ink hover:border-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                          >
                            Batal
                          </button>
                        </div>
                      </div>
                    ) : null}

                    <ExplainDisclosure explain={issue.explain} />
                  </article>
                );
              })}
            </div>
          </div>
        );
      })}

      {/* Step History with Undo & Reset */}
      <div className="space-y-3 rounded-[4px] border border-rule bg-surface p-4">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rule pb-3">
          <div>
            <h3 className="text-xs font-medium uppercase tracking-wide text-ink-2">
              Riwayat pembersihan ({formatInt(steps.length)}/20 langkah)
            </h3>
          </div>
          <div className="flex items-center gap-2">
            <button
              type="button"
              disabled={steps.length === 0 || isBusy}
              onClick={handleUndo}
              className="rounded-[4px] border border-ink-2 bg-paper px-3 py-1.5 text-xs font-medium text-ink hover:border-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-45"
            >
              Urungkan
            </button>
            <button
              type="button"
              disabled={steps.length === 0 || isBusy}
              onClick={handleReset}
              className="rounded-[4px] border border-ink-2 bg-paper px-3 py-1.5 text-xs font-medium text-ink hover:border-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-45"
            >
              Mulai ulang
            </button>
          </div>
        </div>

        {steps.length === 0 ? (
          <p className="text-xs text-ink-2">
            Belum ada langkah pembersihan yang diterapkan. Data masih dalam
            bentuk asli.
          </p>
        ) : (
          <ol className="space-y-2.5">
            {steps.map((st, idx) => (
              <li
                key={st.id}
                className="rounded-[4px] border border-rule bg-paper p-3 text-xs"
              >
                <div className="flex flex-wrap items-baseline justify-between gap-2">
                  <span className="font-medium text-ink">
                    {idx + 1}. {FIX_LABELS[st.fix] ?? st.fix}
                  </span>
                  <span className="num text-[11px] text-ink-2">
                    Baris {formatInt(st.impact.rowsBefore)} →{" "}
                    {formatInt(st.impact.rowsAfter)} · Kolom{" "}
                    {formatInt(st.impact.columnsBefore)} →{" "}
                    {formatInt(st.impact.columnsAfter)}
                  </span>
                </div>
                <p className="mt-1 text-ink-2">{st.impact.message}</p>
                <ExplainDisclosure explain={st.impact.explain} />
              </li>
            ))}
          </ol>
        )}
      </div>
    </section>
  );
}
