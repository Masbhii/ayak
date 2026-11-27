"use client";

import { useQuery } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { ErrorNotice } from "@/components/ayak/ErrorNotice";
import {
  type AskChartResponse,
  askDatasetChart,
  getLlmStatus,
  type LlmStatus,
} from "@/lib/api";
import type { ApiError } from "@/lib/errors";

interface AskAiBarProps {
  datasetId: string;
  onResult: (res: AskChartResponse) => void;
  onSessionExpired: () => void;
}

export function AskAiBar({
  datasetId,
  onResult,
  onSessionExpired,
}: AskAiBarProps) {
  const [question, setQuestion] = useState("");
  const [isAsking, setIsAsking] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const [error, setError] = useState<ApiError | null>(null);

  const { data: status } = useQuery<LlmStatus>({
    queryKey: ["llm-status"],
    queryFn: getLlmStatus,
    staleTime: 60_000,
  });

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    const trimmed = question.trim();
    if (!trimmed) return;
    setIsAsking(true);
    setError(null);
    setNote(null);
    try {
      const res = await askDatasetChart(datasetId, trimmed);
      setNote(res.note);
      onResult(res);
    } catch (err) {
      if ((err as { code?: string }).code === "DATASET_NOT_FOUND") {
        onSessionExpired();
      } else {
        setError(err as ApiError);
      }
    } finally {
      setIsAsking(false);
    }
  };

  if (!status?.enabled) {
    return (
      <div className="rounded-[4px] border border-rule bg-surface px-4 py-2.5 text-xs text-ink-2">
        Mode Tanya AI opsional tidak aktif (atur{" "}
        <code className="font-mono text-ink">LLM_BASE_URL</code> untuk Ollama
        atau Hugging Face di server API). Papan otomatis, temuan cepat, dan
        eksplorasi grafik tetap berjalan penuh.
      </div>
    );
  }

  return (
    <div className="space-y-2 rounded-[4px] border border-rule bg-surface p-4">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <label
          htmlFor="ask-ai-input"
          className="font-medium uppercase tracking-wide text-ink-2"
        >
          Tanya data (AI opsional)
        </label>
        <span className="num text-[11px] text-ink-2">
          {status.provider} · {status.model}
        </span>
      </div>
      <form onSubmit={handleSubmit} className="flex flex-wrap gap-2">
        <input
          id="ask-ai-input"
          type="text"
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          disabled={isAsking}
          placeholder="Contoh: Total nilai per kategori untuk 5 teratas"
          className="min-w-[220px] flex-1 rounded-[4px] border border-ink-2 bg-paper px-3 py-1.5 text-xs text-ink placeholder:text-ink-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
        />
        <button
          type="submit"
          disabled={isAsking || question.trim().length < 2}
          className="rounded-[4px] border border-accent bg-accent px-3.5 py-1.5 text-xs font-medium text-accent-ink hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-45"
        >
          {isAsking ? "Menyusun..." : "Buat grafik"}
        </button>
      </form>
      <p className="text-[11px] text-ink-2">
        Hanya nama kolom dan ringkasan skema yang dikirim ke model AI, bukan
        baris data mentah. Angka tetap dihitung oleh pandas.
      </p>
      {note ? (
        <p aria-live="polite" className="text-xs font-medium text-ink">
          {note}
        </p>
      ) : null}
      <ErrorNotice error={error} />
    </div>
  );
}
