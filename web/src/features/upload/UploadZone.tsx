"use client";

import { useRef, useState } from "react";
import ArrowButton from "@/animata/button/arrow-button";
import AnimatedBorderTrail from "@/animata/container/animated-border-trail";
import Spinner from "@/animata/progress/spinner";
import { ErrorNotice } from "@/components/ayak/ErrorNotice";
import { ApiError } from "@/lib/errors";

const MAX_BYTES = 10 * 1024 * 1024;

interface UploadZoneProps {
  isUploading: boolean;
  error: ApiError | null;
  llmEnabled?: boolean;
  onSelectFile: (file: File) => void;
  onUseSample: () => void;
}

export function UploadZone({
  isUploading,
  error,
  llmEnabled = false,
  onSelectFile,
  onUseSample,
}: UploadZoneProps) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [clientError, setClientError] = useState<ApiError | null>(null);

  const validateAndEmit = (file: File | undefined) => {
    if (!file) return;
    setClientError(null);
    const isCsv =
      file.name.toLowerCase().endsWith(".csv") ||
      file.type === "text/csv" ||
      file.type === "text/plain";
    if (!isCsv) {
      setClientError(
        new ApiError("NOT_CSV", "Format berkas harus CSV (.csv).", 415),
      );
      return;
    }
    if (file.size === 0) {
      setClientError(
        new ApiError(
          "EMPTY_FILE",
          "File kosong. Pilih file CSV yang berisi data.",
          422,
        ),
      );
      return;
    }
    if (file.size > MAX_BYTES) {
      setClientError(
        new ApiError("FILE_TOO_LARGE", "Ukuran file melebihi 10 MB.", 413),
      );
      return;
    }
    onSelectFile(file);
  };

  const activeError = clientError ?? error;

  return (
    <section aria-labelledby="heading-berkas" className="space-y-4">
      <div className="space-y-1">
        <h2
          id="heading-berkas"
          className="font-display text-2xl font-medium text-ink"
        >
          1. Berkas
        </h2>
        <p className="text-sm text-ink-2">
          Unggah berkas CSV Anda atau coba dengan data contoh penjualan.
        </p>
      </div>

      <AnimatedBorderTrail
        active={isDragging}
        trailColor="var(--accent)"
        duration="4s"
      >
        <section
          aria-label="Area unggah berkas CSV"
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setIsDragging(false);
            validateAndEmit(e.dataTransfer.files[0]);
          }}
          className="flex flex-col items-start justify-between gap-5 p-6 sm:flex-row sm:items-center"
        >
          <div className="space-y-1.5">
            <p className="text-sm font-medium text-ink">
              Tarik berkas CSV ke sini, atau pilih dari komputer.
            </p>
            <p className="text-xs text-ink-2">
              Maksimal 10 MB dan 100.000 baris.
            </p>
            {llmEnabled ? (
              <p className="text-[11px] text-ink-2">
                Server mengaktifkan Mode Tanya AI opsional (mati secara bawaan;
                hanya mengirim nama kolom &amp; contoh kategori jika Anda
                mengaktifkannya di langkah Grafik).
              </p>
            ) : null}
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <input
              ref={inputRef}
              type="file"
              accept=".csv,text/csv"
              className="sr-only"
              aria-label="Pilih berkas CSV"
              onChange={(e) => {
                validateAndEmit(e.target.files?.[0]);
                e.target.value = "";
              }}
            />
            <button
              type="button"
              disabled={isUploading}
              onClick={() => inputRef.current?.click()}
              className="inline-flex h-10 items-center gap-2 rounded-[4px] border border-ink-2 bg-paper px-4 text-sm font-medium text-ink transition-colors hover:border-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50"
            >
              {isUploading ? (
                <Spinner outerSize="h-4 w-4" childSize="h-2.5 w-2.5" />
              ) : null}
              <span>{isUploading ? "Memproses..." : "Pilih berkas"}</span>
            </button>
            <ArrowButton
              text="Pakai data contoh"
              disabled={isUploading}
              onClick={onUseSample}
            />
          </div>
        </section>
      </AnimatedBorderTrail>

      <ErrorNotice error={activeError} />
    </section>
  );
}
