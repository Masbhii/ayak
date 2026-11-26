import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ChartExplorer } from "@/features/chart/ChartExplorer";
import type { DatasetMeta } from "@/lib/api";

const SINGLE_NUMERIC_DATASET: DatasetMeta = {
  datasetId: "ds-1",
  source: "upload",
  filename: "nilai.csv",
  encoding: "utf-8",
  delimiter: ",",
  rowsOriginal: 3,
  columns: [
    {
      name: "nilai",
      originalName: "Nilai",
      type: "numeric",
      missing: 0,
      missingPct: 0,
    },
  ],
  completenessPct: 100,
  warnings: [],
  cleaning: {
    dropEmptyColumns: false,
    dropDuplicates: false,
    missing: "leave",
  },
  view: { rows: 3, columns: 1 },
  preview: [{ nilai: 1 }, { nilai: 2 }, { nilai: 3 }],
};

describe("ChartExplorer", () => {
  it("prevents invalid bar/line selections when dataset has only numeric columns", () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(
          JSON.stringify({
            type: "histogram",
            x: "nilai",
            bins: [{ start: 1, end: 3, count: 3 }],
            total: 3,
            rowsUsed: 3,
          }),
          { status: 200, headers: { "Content-Type": "application/json" } },
        ),
      ),
    );

    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={qc}>
        <ChartExplorer
          dataset={SINGLE_NUMERIC_DATASET}
          cleaningKey="k"
          onSessionExpired={vi.fn()}
        />
      </QueryClientProvider>,
    );

    // Switch to Bar tab
    fireEvent.click(screen.getByRole("tab", { name: "Batang" }));
    const xSelect = screen.getByLabelText("Sumbu X") as HTMLSelectElement;
    expect(xSelect.disabled).toBe(true);
    expect(screen.getByText(/membutuhkan kolom kategori\/teks/i)).toBeTruthy();

    // Switch to Line tab
    fireEvent.click(screen.getByRole("tab", { name: "Garis" }));
    expect(screen.getByText(/membutuhkan kolom tanggal/i)).toBeTruthy();

    vi.unstubAllGlobals();
  });
});
