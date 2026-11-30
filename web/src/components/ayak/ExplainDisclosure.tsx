"use client";

import { useId, useState } from "react";
import type { ExplainPayload } from "@/lib/api";
import { formatInt } from "@/lib/format";

interface ExplainDisclosureProps {
  explain?: ExplainPayload | null;
  label?: string;
}

export function formatExplainPlainText(explain: ExplainPayload): string {
  const lines: string[] = [];
  if (explain.columns.length > 0) {
    lines.push(`Kolom: ${explain.columns.join(", ")}`);
  }
  if (explain.filters.length > 0) {
    lines.push(`Filter aktif: ${explain.filters.join("; ")}`);
  }
  explain.steps.forEach((s, idx) => {
    lines.push(`${idx + 1}. ${s.label}: ${s.detail}`);
  });
  lines.push(`Baris digunakan: ${formatInt(explain.rowsUsed)}`);
  const excludedEntries = Object.entries(explain.rowsExcluded);
  if (excludedEntries.length > 0) {
    lines.push(
      `Baris dikecualikan: ${excludedEntries
        .map(([reason, count]) => `${formatInt(count)} (${reason})`)
        .join(", ")}`,
    );
  }
  return lines.join("\n");
}

export function ExplainDisclosure({
  explain,
  label = "Cara menghitung",
}: ExplainDisclosureProps) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const panelId = useId();

  if (!explain) return null;

  const excludedEntries = Object.entries(explain.rowsExcluded);

  const handleCopy = async () => {
    const text = formatExplainPlainText(explain);
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(text);
      }
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      setCopied(false);
    }
  };

  return (
    <div className="pt-1">
      <button
        type="button"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((v) => !v)}
        className="inline-flex items-center gap-1.5 text-xs font-medium text-ink-2 underline decoration-rule underline-offset-4 hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
      >
        <span aria-hidden className="font-mono text-[10px]">
          {open ? "▾" : "▸"}
        </span>
        <span>{label}</span>
      </button>

      {open ? (
        <div
          id={panelId}
          className="mt-2 space-y-2.5 rounded-[4px] border border-rule bg-paper p-3 text-xs text-ink"
        >
          {explain.filters.length > 0 ? (
            <div className="text-[11px] text-ink-2">
              <span className="font-medium text-ink">Filter aktif: </span>
              {explain.filters.join(" · ")}
            </div>
          ) : null}

          <ol className="list-decimal space-y-1 pl-4 leading-relaxed">
            {explain.steps.map((s) => (
              <li key={`${s.label}-${s.detail}`}>
                <span className="font-medium text-ink">{s.label}:</span>{" "}
                <span className="text-ink-2">{s.detail}</span>
              </li>
            ))}
          </ol>

          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-rule pt-2 text-[11px] text-ink-2">
            <div className="space-x-3">
              <span>
                Baris digunakan:{" "}
                <strong className="num font-medium text-ink">
                  {formatInt(explain.rowsUsed)}
                </strong>
              </span>
              {excludedEntries.length > 0 ? (
                <span>
                  Dikecualikan:{" "}
                  {excludedEntries
                    .map(([reason, count]) => `${formatInt(count)} (${reason})`)
                    .join(", ")}
                </span>
              ) : (
                <span>Dikecualikan: 0</span>
              )}
            </div>

            <button
              type="button"
              onClick={handleCopy}
              className="rounded-[4px] border border-ink-2 bg-surface px-2.5 py-1 text-[11px] font-medium text-ink hover:border-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              {copied ? "Tersalin" : "Salin penjelasan"}
            </button>
          </div>
          <span className="sr-only" aria-live="polite">
            {copied ? "Penjelasan berhasil disalin ke papan klip." : ""}
          </span>
        </div>
      ) : null}
    </div>
  );
}
