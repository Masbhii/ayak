import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ImpactBar } from "@/components/ayak/ImpactBar";

describe("ImpactBar", () => {
  it("announces row/column impact via aria-live polite", () => {
    const { container } = render(
      <ImpactBar
        filename="penjualan.csv"
        originalRows={1215}
        originalCols={4}
        view={{ rows: 1200, columns: 4 }}
        report={{
          emptyColumnsRemoved: 0,
          duplicatesRemoved: 15,
          rowsDroppedForMissing: 0,
          cellsFilled: 0,
        }}
      />,
    );

    const liveRegion = container.querySelector('[aria-live="polite"]');
    expect(liveRegion).not.toBeNull();
    expect(screen.getByText("15 baris duplikat dihapus.")).toBeTruthy();
    expect(liveRegion?.textContent).toContain("1.215");
    expect(liveRegion?.textContent).toContain("1.200");
  });
});
