"use client";

import { useQuery } from "@tanstack/react-query";
import dynamic from "next/dynamic";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import MaskRevealUp from "@/animata/text/mask-reveal-up";
import { AyakLogo } from "@/components/ayak/AyakLogo";
import { ImpactBar } from "@/components/ayak/ImpactBar";
import { SessionExpiredBanner } from "@/components/ayak/SessionExpiredBanner";
import { type StepId, StepRail } from "@/components/ayak/StepRail";
import { ThemeToggle } from "@/components/ayak/ThemeToggle";
import { WarmupBanner } from "@/components/ayak/WarmupBanner";
import { UploadZone } from "@/features/upload/UploadZone";
import {
  type ColType,
  createSampleDataset,
  type DatasetMeta,
  getDataset,
  getInsights,
  getLlmStatus,
  getSummary,
  overrideTypes,
  uploadDataset,
  warmUp,
} from "@/lib/api";
import type { ApiError } from "@/lib/errors";

const StepSkeleton = () => (
  <div className="space-y-4">
    <div className="h-10 w-48 animate-pulse rounded-[4px] bg-rule motion-reduce:animate-none" />
    <div className="h-64 animate-pulse rounded-[4px] border border-rule bg-surface motion-reduce:animate-none" />
  </div>
);

const InspectPanel = dynamic(
  () => import("@/features/inspect/InspectPanel").then((m) => m.InspectPanel),
  { loading: StepSkeleton },
);
const CleaningPanel = dynamic(
  () => import("@/features/clean/CleaningPanel").then((m) => m.CleaningPanel),
  { loading: StepSkeleton },
);
const SummaryTables = dynamic(
  () => import("@/features/summary/SummaryTables").then((m) => m.SummaryTables),
  { loading: StepSkeleton },
);
const ChartExplorer = dynamic(
  () => import("@/features/chart/ChartExplorer").then((m) => m.ChartExplorer),
  { loading: StepSkeleton },
);

export function WorkspaceApp() {
  const [step, setStep] = useState<StepId>("berkas");
  const [dataset, setDataset] = useState<DatasetMeta | null>(null);
  const [retainedFile, setRetainedFile] = useState<File | null>(null);
  const [lastCleanMessage, setLastCleanMessage] = useState<string | null>(null);
  const [completed, setCompleted] = useState<Set<StepId>>(new Set());

  const { data: llmStatus } = useQuery({
    queryKey: ["llm-status"],
    queryFn: getLlmStatus,
    staleTime: 60_000,
    retry: false,
  });

  const [isUploading, setIsUploading] = useState(false);
  const [isWarming, setIsWarming] = useState(false);
  const [uploadError, setUploadError] = useState<ApiError | null>(null);

  const [isUpdatingTypes, setIsUpdatingTypes] = useState(false);
  const [typeError, setTypeError] = useState<ApiError | null>(null);

  const [sessionExpired, setSessionExpired] = useState(false);
  const inspectRef = useRef<HTMLDivElement>(null);

  const handleLoaded = useCallback((meta: DatasetMeta, file: File | null) => {
    setDataset(meta);
    setRetainedFile(file);
    setLastCleanMessage(null);
    setSessionExpired(false);
    setUploadError(null);
    setTypeError(null);
    setCompleted(new Set(["berkas"]));
    setStep("periksa");
    requestAnimationFrame(() => {
      const heading = document.getElementById("heading-periksa");
      heading?.focus();
      inspectRef.current?.scrollIntoView({
        behavior: "smooth",
        block: "start",
      });
    });
  }, []);

  const runWithWarmup = useCallback(
    async <T,>(fn: () => Promise<T>): Promise<T> => {
      try {
        return await fn();
      } catch (err) {
        if ((err as { code?: string }).code === "NETWORK_ERROR") {
          await warmUp(() => setIsWarming(true));
          setIsWarming(false);
          return await fn();
        }
        throw err;
      }
    },
    [],
  );

  const handleUploadFile = async (file: File) => {
    setIsUploading(true);
    setUploadError(null);
    try {
      const meta = await runWithWarmup(() => uploadDataset(file));
      handleLoaded(meta, file);
    } catch (err) {
      setIsWarming(false);
      setUploadError(err as ApiError);
    } finally {
      setIsUploading(false);
    }
  };

  const handleUseSample = useCallback(async () => {
    setIsUploading(true);
    setUploadError(null);
    try {
      const meta = await runWithWarmup(() => createSampleDataset());
      handleLoaded(meta, null);
    } catch (err) {
      setIsWarming(false);
      setUploadError(err as ApiError);
    } finally {
      setIsUploading(false);
    }
  }, [handleLoaded, runWithWarmup]);

  const autoSampleTriggered = useRef(false);
  useEffect(() => {
    if (autoSampleTriggered.current) return;
    if (
      typeof window !== "undefined" &&
      new URLSearchParams(window.location.search).get("sample") === "1"
    ) {
      autoSampleTriggered.current = true;
      void handleUseSample();
    }
  }, [handleUseSample]);

  const handleReupload = async () => {
    if (retainedFile) {
      await handleUploadFile(retainedFile);
    } else if (dataset?.source === "sample") {
      await handleUseSample();
    }
  };

  const markExpiredIfNotFound = useCallback((err: unknown): boolean => {
    if ((err as { code?: string }).code === "DATASET_NOT_FOUND") {
      setSessionExpired(true);
      return true;
    }
    return false;
  }, []);

  const handleOverrideType = async (column: string, nextType: ColType) => {
    if (!dataset) return;
    setIsUpdatingTypes(true);
    setTypeError(null);
    try {
      const updated = await overrideTypes(dataset.datasetId, {
        overrides: { [column]: nextType },
      });
      setDataset(updated);
    } catch (err) {
      if (!markExpiredIfNotFound(err)) setTypeError(err as ApiError);
    } finally {
      setIsUpdatingTypes(false);
    }
  };

  const handleFlipDayFirst = async () => {
    if (!dataset) return;
    setIsUpdatingTypes(true);
    setTypeError(null);
    try {
      const updated = await overrideTypes(dataset.datasetId, {
        dayFirst: false,
      });
      setDataset(updated);
    } catch (err) {
      if (!markExpiredIfNotFound(err)) setTypeError(err as ApiError);
    } finally {
      setIsUpdatingTypes(false);
    }
  };

  const handleDatasetMutated = async (message?: string) => {
    if (!dataset) return;
    try {
      const refreshed = await getDataset(dataset.datasetId);
      setDataset(refreshed);
      if (message) setLastCleanMessage(message);
      setCompleted((prev) => new Set([...prev, "bersihkan"]));
    } catch (err) {
      markExpiredIfNotFound(err);
    }
  };

  const cleaningKey = dataset
    ? `v${dataset.version ?? 1}-s${dataset.cleaningSteps ?? 0}-${dataset.columns.map((c) => `${c.name}:${c.type}`).join(",")}`
    : "";

  const summaryQuery = useQuery({
    queryKey: ["summary", dataset?.datasetId, cleaningKey],
    queryFn: async () => {
      if (!dataset) throw new Error("No dataset");
      try {
        return await getSummary(dataset.datasetId);
      } catch (err) {
        markExpiredIfNotFound(err);
        throw err;
      }
    },
    enabled: Boolean(dataset) && (step === "ringkasan" || step === "grafik"),
  });

  const insightsQuery = useQuery({
    queryKey: ["insights", dataset?.datasetId, cleaningKey],
    queryFn: async () => {
      if (!dataset) throw new Error("No dataset");
      try {
        return await getInsights(dataset.datasetId);
      } catch (err) {
        markExpiredIfNotFound(err);
        throw err;
      }
    },
    enabled: Boolean(dataset) && step === "ringkasan",
  });

  const goTo = (target: StepId) => {
    setCompleted((prev) => new Set([...prev, step]));
    setStep(target);
  };

  return (
    <div className="mx-auto flex min-h-screen max-w-[1320px] flex-col px-4 sm:px-6 lg:px-8">
      <header className="flex items-center justify-between border-b border-rule py-4">
        <div className="flex items-center gap-3">
          <Link
            href="/"
            className="inline-flex items-center gap-2.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <AyakLogo size={26} />
            <span className="font-display text-2xl font-medium tracking-tight text-ink">
              Ayak
            </span>
          </Link>
          <span className="hidden text-xs text-ink-2 sm:inline">
            Saring data mentah, lihat bentuknya.
          </span>
        </div>
        <ThemeToggle />
      </header>

      {dataset ? (
        <ImpactBar
          filename={dataset.filename}
          originalRows={dataset.rowsOriginal}
          originalCols={dataset.columns.length}
          view={dataset.view}
          report={null}
          statusText={lastCleanMessage}
        />
      ) : null}

      <div className="flex flex-1 flex-col gap-8 py-8 lg:flex-row lg:gap-12">
        <StepRail
          current={step}
          completed={completed}
          hasDataset={Boolean(dataset)}
          onSelect={setStep}
        />

        <main className="min-w-0 flex-1 space-y-6">
          {step === "berkas" && !dataset ? (
            <section className="max-w-[72ch] space-y-2 border-b border-rule pb-5">
              <h1 className="font-display text-3xl font-medium tracking-tight text-ink sm:text-4xl">
                <MaskRevealUp text="Ayak" />
              </h1>
              <p className="text-base text-ink-2">
                Saring data mentah, lihat bentuknya.
              </p>
            </section>
          ) : null}

          <WarmupBanner visible={isWarming} />

          <SessionExpiredBanner
            visible={sessionExpired}
            canReupload={Boolean(retainedFile || dataset?.source === "sample")}
            isLoading={isUploading}
            onReupload={handleReupload}
          />

          {step === "berkas" ? (
            <UploadZone
              isUploading={isUploading}
              error={uploadError}
              llmEnabled={Boolean(llmStatus?.enabled)}
              onSelectFile={handleUploadFile}
              onUseSample={handleUseSample}
            />
          ) : null}

          {dataset && step === "periksa" ? (
            <div ref={inspectRef}>
              <InspectPanel
                dataset={dataset}
                isUpdating={isUpdatingTypes}
                error={typeError}
                onOverrideType={handleOverrideType}
                onFlipDayFirst={handleFlipDayFirst}
                onNext={() => goTo("bersihkan")}
              />
            </div>
          ) : null}

          {dataset && step === "bersihkan" ? (
            <CleaningPanel
              datasetId={dataset.datasetId}
              version={dataset.version ?? 1}
              onDatasetMutated={handleDatasetMutated}
              onSessionExpired={() => setSessionExpired(true)}
              onNext={() => goTo("ringkasan")}
            />
          ) : null}

          {dataset && step === "ringkasan" ? (
            <SummaryTables
              summary={summaryQuery.data}
              insights={insightsQuery.data?.items}
              isLoading={summaryQuery.isLoading}
              error={summaryQuery.error as ApiError | null}
              onNext={() => goTo("grafik")}
            />
          ) : null}

          {dataset && step === "grafik" ? (
            <ChartExplorer
              dataset={dataset}
              cleaningKey={cleaningKey}
              onSessionExpired={() => setSessionExpired(true)}
            />
          ) : null}
        </main>
      </div>

      <footer className="border-t border-rule py-5 text-xs text-ink-2">
        Berkas diproses di memori server dan dihapus otomatis setelah 30 menit
        tanpa aktivitas. Tidak ada akun dan tidak ada penyimpanan permanen.
      </footer>
    </div>
  );
}
