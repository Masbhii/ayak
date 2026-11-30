import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { SummaryTables } from "./SummaryTables";

const emptySummary = {
  numeric: [],
  categorical: [],
  datetime: [],
};

describe("SummaryTables (Temuan otomatis block)", () => {
  it("renders friendly empty state and disclaimer when there are no insights", () => {
    render(
      <SummaryTables
        summary={emptySummary}
        insights={[]}
        isLoading={false}
        error={null}
        onNext={vi.fn()}
      />,
    );

    expect(
      screen.getByText(/Temuan berbasis aturan sederhana, bukan analisis/i),
    ).toBeTruthy();
    expect(screen.getByText(/Belum ada temuan yang menonjol/i)).toBeTruthy();
  });

  it("renders insights with Cara menghitung disclosure", () => {
    render(
      <SummaryTables
        summary={emptySummary}
        insights={[
          {
            id: "trend-1",
            kind: "trend",
            column: "omzet",
            strength: 0.8,
            title: "Tren naik pada omzet",
            detail: "Rata-rata omzet per bulan naik 40%.",
            chartRequest: null,
            explain: {
              steps: [{ label: "Agregasi", detail: "Jumlahkan per bulan." }],
              columns: ["tanggal", "omzet"],
              filters: [],
              rowsUsed: 36,
              rowsExcluded: {},
            },
          },
        ]}
        isLoading={false}
        error={null}
        onNext={vi.fn()}
      />,
    );

    expect(screen.getByText("Tren naik pada omzet")).toBeTruthy();
    expect(
      screen.getByRole("button", { name: /Cara menghitung/i }),
    ).toBeTruthy();
  });
});
