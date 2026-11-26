"use client";

import type { ApiError } from "@/lib/errors";

interface ErrorNoticeProps {
  error:
    | ApiError
    | {
        code: string;
        message: string;
        status?: number;
        details?: Record<string, unknown>;
      }
    | null;
  actionLabel?: string;
  onAction?: () => void;
  className?: string;
}

export function ErrorNotice({
  error,
  actionLabel,
  onAction,
  className,
}: ErrorNoticeProps) {
  if (!error) return null;

  return (
    <div
      role="alert"
      className={`rounded-[4px] border border-warn bg-surface p-4 text-sm text-ink ${className ?? ""}`}
    >
      <p className="font-medium text-warn">{error.message}</p>
      {actionLabel && onAction ? (
        <button
          type="button"
          onClick={onAction}
          className="mt-2 inline-flex items-center rounded-[4px] border border-ink-2 bg-paper px-3 py-1.5 text-xs font-medium text-ink hover:border-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        >
          {actionLabel}
        </button>
      ) : null}
      <details className="mt-2 text-xs text-ink-2">
        <summary className="cursor-pointer select-none hover:text-ink">
          Detail teknis
        </summary>
        <p className="num mt-1">
          Kode: {error.code}
          {error.status ? ` (HTTP ${error.status})` : ""}
        </p>
      </details>
    </div>
  );
}
