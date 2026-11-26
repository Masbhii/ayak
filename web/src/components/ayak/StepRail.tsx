"use client";

import { cn } from "@/lib/utils";

export type StepId =
  | "berkas"
  | "periksa"
  | "bersihkan"
  | "ringkasan"
  | "grafik";

export const STEPS: { id: StepId; number: number; label: string }[] = [
  { id: "berkas", number: 1, label: "Berkas" },
  { id: "periksa", number: 2, label: "Periksa" },
  { id: "bersihkan", number: 3, label: "Bersihkan" },
  { id: "ringkasan", number: 4, label: "Ringkasan" },
  { id: "grafik", number: 5, label: "Grafik" },
];

interface StepRailProps {
  current: StepId;
  completed: Set<StepId>;
  hasDataset: boolean;
  onSelect: (step: StepId) => void;
}

export function StepRail({
  current,
  completed,
  hasDataset,
  onSelect,
}: StepRailProps) {
  return (
    <nav aria-label="Langkah eksplorasi" className="w-full lg:w-48 lg:shrink-0">
      <ol className="flex snap-x gap-2 overflow-x-auto pb-2 lg:flex-col lg:gap-1 lg:overflow-visible lg:pb-0">
        {STEPS.map((step) => {
          const isCurrent = current === step.id;
          const isDone = completed.has(step.id);
          const disabled = step.id !== "berkas" && !hasDataset;

          return (
            <li key={step.id} className="snap-start shrink-0 lg:shrink">
              <button
                type="button"
                disabled={disabled}
                aria-current={isCurrent ? "step" : undefined}
                onClick={() => onSelect(step.id)}
                className={cn(
                  "flex w-full items-center justify-between gap-3 rounded-[4px] border-l-2 px-3 py-2 text-left text-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background",
                  isCurrent
                    ? "border-accent bg-surface font-medium text-ink"
                    : "border-transparent text-ink-2 hover:text-ink",
                  disabled && "cursor-not-allowed opacity-45 hover:text-ink-2",
                )}
              >
                <span className="flex items-center gap-2.5">
                  <span className="num text-xs text-ink-2">{step.number}</span>
                  <span>{step.label}</span>
                </span>
                {isDone ? (
                  <span className="num text-xs text-accent">
                    <span aria-hidden="true">✓</span>
                    <span className="sr-only">selesai</span>
                  </span>
                ) : null}
              </button>
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
