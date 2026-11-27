import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { FilterPanel } from "./FilterPanel";

vi.mock("@/lib/api", async () => {
  const actual = await vi.importActual<typeof import("@/lib/api")>("@/lib/api");
  return {
    ...actual,
    getColumnValues: vi.fn().mockResolvedValue({
      values: [
        { value: "Jakarta", count: 120 },
        { value: "Bandung", count: 80 },
      ],
    }),
  };
});

describe("FilterPanel (is / is not tag mode)", () => {
  it("writes to categoricalExclude when 'Bukan (is not)' mode is selected", async () => {
    const onChange = vi.fn();
    const qc = new QueryClient({
      defaultOptions: { queries: { retry: false } },
    });
    render(
      <QueryClientProvider client={qc}>
        <FilterPanel
          datasetId="ds-1"
          columns={[
            {
              name: "wilayah",
              originalName: "Wilayah",
              type: "categorical",
              missing: 0,
              missingPct: 0,
            },
          ]}
          filters={{}}
          onChange={onChange}
          onSessionExpired={vi.fn()}
        />
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText("Jakarta")).toBeTruthy();
    });

    fireEvent.click(screen.getByRole("button", { name: /Bukan \(is not\)/i }));
    fireEvent.click(screen.getByText("Jakarta"));

    expect(onChange).toHaveBeenCalledWith({
      categoricalExclude: { wilayah: ["Jakarta"] },
    });
  });
});
