import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { CleaningPanel } from "./CleaningPanel";

const mockAddStep = vi.fn();
const mockUndo = vi.fn();
const mockReset = vi.fn();

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    getQualityReport: vi.fn().mockResolvedValue({
      summary: { rows: 500, columns: 8, completenessPct: 86.2 },
      original: { rows: 500, columns: 8, completenessPct: 86.2 },
      issues: [
        {
          id: "dup-1",
          code: "duplicates",
          severity: "warning",
          column: null,
          count: 37,
          share: 0.074,
          message: "Ditemukan 37 baris duplikat persis.",
          fix: { fix: "drop_duplicates", params: {} },
          explain: {
            steps: [{ label: "Cek duplikat", detail: "37 baris identik." }],
            columns: ["nama"],
            filters: [],
            rowsUsed: 497,
            rowsExcluded: { "baris kosong penuh": 3 },
          },
        },
        {
          id: "out-1",
          code: "outliers",
          severity: "info",
          column: "skor",
          count: 5,
          share: 0.01,
          message: "Ada 5 nilai ekstrem di skor.",
          fix: null,
          explain: {
            steps: [{ label: "IQR", detail: "5 nilai di luar batas." }],
            columns: ["skor"],
            filters: [],
            rowsUsed: 460,
            rowsExcluded: { "nilai kosong": 40 },
          },
        },
      ],
      idLikeColumns: [],
      constantColumns: [],
      version: 1,
    }),
    listCleaningSteps: vi.fn().mockResolvedValue({
      steps: [
        {
          id: "st-1",
          fix: "trim_whitespace",
          params: { columns: ["nama"] },
          impact: {
            rowsBefore: 500,
            rowsAfter: 500,
            columnsBefore: 8,
            columnsAfter: 8,
            changedCells: 12,
            completenessBefore: 86.2,
            completenessAfter: 86.2,
            message: "12 sel dirapikan spasinya.",
            explain: {
              steps: [{ label: "Trim", detail: "12 sel." }],
              columns: ["nama"],
              filters: [],
              rowsUsed: 500,
              rowsExcluded: {},
            },
          },
        },
      ],
      view: { rows: 500, columns: 8 },
      completenessPct: 86.2,
      version: 1,
    }),
    addCleaningStep: (...args: unknown[]) => mockAddStep(...args),
    undoLastCleaningStep: (...args: unknown[]) => mockUndo(...args),
    resetCleaningSteps: (...args: unknown[]) => mockReset(...args),
  };
});

describe("CleaningPanel (guided quality & step history)", () => {
  it("runs dryRun preview then applies fix, and supports undo/reset", async () => {
    mockAddStep
      .mockResolvedValueOnce({
        dryRun: true,
        fix: "drop_duplicates",
        params: {},
        impact: {
          rowsBefore: 500,
          rowsAfter: 463,
          columnsBefore: 8,
          columnsAfter: 8,
          changedCells: 296,
          completenessBefore: 86.2,
          completenessAfter: 86.5,
          message: "37 baris duplikat dihapus.",
          explain: {
            steps: [{ label: "Hapus duplikat", detail: "37 dihapus." }],
            columns: [],
            filters: [],
            rowsUsed: 463,
            rowsExcluded: { "baris duplikat": 37 },
          },
        },
        completenessPct: 86.5,
        version: 1,
      })
      .mockResolvedValueOnce({
        dryRun: false,
        step: { id: "st-2", fix: "drop_duplicates", params: {} },
        impact: {
          rowsBefore: 500,
          rowsAfter: 463,
          columnsBefore: 8,
          columnsAfter: 8,
          changedCells: 296,
          completenessBefore: 86.2,
          completenessAfter: 86.5,
          message: "37 baris duplikat dihapus.",
          explain: {
            steps: [],
            columns: [],
            filters: [],
            rowsUsed: 463,
            rowsExcluded: {},
          },
        },
        view: { rows: 463, columns: 8 },
        completenessPct: 86.5,
        version: 2,
      });
    mockUndo.mockResolvedValue({
      steps: [],
      view: { rows: 500, columns: 8 },
      completenessPct: 86.2,
      version: 3,
    });
    mockReset.mockResolvedValue({
      steps: [],
      view: { rows: 500, columns: 8 },
      completenessPct: 86.2,
      version: 4,
    });

    const onMutated = vi.fn().mockResolvedValue(undefined);
    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });

    render(
      <QueryClientProvider client={qc}>
        <CleaningPanel
          datasetId="ds-1"
          version={1}
          onDatasetMutated={onMutated}
          onSessionExpired={vi.fn()}
          onNext={vi.fn()}
        />
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText(/37 baris duplikat persis/i)).toBeTruthy();
    });
    // Non-fixable outlier shows manual hint instead of fix button
    expect(screen.getByText(/Periksa manual/i)).toBeTruthy();

    // Click Perbaiki -> dryRun preview
    fireEvent.click(screen.getByRole("button", { name: /^Perbaiki$/i }));
    await waitFor(() => {
      expect(screen.getByText(/Pratinjau dampak/i)).toBeTruthy();
    });
    expect(mockAddStep).toHaveBeenCalledWith(
      "ds-1",
      { fix: "drop_duplicates", params: {} },
      true,
    );

    // Click Terapkan -> commit step
    fireEvent.click(screen.getByRole("button", { name: /^Terapkan$/i }));
    await waitFor(() => {
      expect(onMutated).toHaveBeenCalledWith("37 baris duplikat dihapus.");
    });

    // Click Urungkan and Mulai ulang
    fireEvent.click(screen.getByRole("button", { name: /^Urungkan$/i }));
    await waitFor(() => {
      expect(mockUndo).toHaveBeenCalledWith("ds-1");
    });

    fireEvent.click(screen.getByRole("button", { name: /^Mulai ulang$/i }));
    await waitFor(() => {
      expect(mockReset).toHaveBeenCalledWith("ds-1");
    });
  });
});
