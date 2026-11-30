import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AskAiBar } from "@/features/chart/AskAiBar";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    getLlmStatus: vi.fn().mockResolvedValue({
      enabled: true,
      provider: "ollama",
      model: "qwen2.5:7b",
    }),
    askDatasetChart: vi.fn().mockResolvedValue({
      question: "Total per kategori",
      request: { type: "bar", x: "kategori", y: "total", agg: "sum" },
      spec: { type: "bar", x: "kategori", labels: [], values: [] },
      note: "Grafik disusun dari skema.",
    }),
  };
});

describe("AskAiBar (R7 Opsi 7A opt-in)", () => {
  it("starts opted-out by default and only shows query form after explicit consent", async () => {
    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={qc}>
        <AskAiBar
          datasetId="ds-1"
          onResult={vi.fn()}
          onSessionExpired={vi.fn()}
        />
      </QueryClientProvider>,
    );

    const checkbox = await screen.findByRole("checkbox", {
      name: /Aktifkan Mode Tanya AI untuk sesi ini/i,
    });
    expect((checkbox as HTMLInputElement).checked).toBe(false);
    expect(screen.queryByLabelText("Pertanyaan untuk AI")).toBeNull();

    fireEvent.click(checkbox);
    await waitFor(() => {
      expect(screen.getByLabelText("Pertanyaan untuk AI")).toBeTruthy();
    });
  });
});
