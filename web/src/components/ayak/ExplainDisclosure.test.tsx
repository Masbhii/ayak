import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { ExplainDisclosure } from "./ExplainDisclosure";

describe("ExplainDisclosure", () => {
  it("expands with aria-expanded and copies plain explanation text", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.assign(navigator, { clipboard: { writeText } });

    render(
      <ExplainDisclosure
        explain={{
          steps: [
            {
              label: "Kelompokkan per kategori",
              detail: "Kelompokkan 1.198 baris menurut wilayah.",
            },
          ],
          columns: ["wilayah", "jumlah_penjualan"],
          filters: ["wilayah = Jakarta"],
          rowsUsed: 1198,
          rowsExcluded: { "nilai wilayah kosong": 5 },
        }}
      />,
    );

    const toggle = screen.getByRole("button", { name: /Cara menghitung/i });
    expect(toggle.getAttribute("aria-expanded")).toBe("false");

    fireEvent.click(toggle);
    expect(toggle.getAttribute("aria-expanded")).toBe("true");
    expect(screen.getByText(/Kelompokkan 1\.198 baris/i)).toBeTruthy();
    expect(screen.getByText(/nilai wilayah kosong/i)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: /Salin penjelasan/i }));
    await waitFor(() => {
      expect(writeText).toHaveBeenCalledTimes(1);
    });
    expect(writeText.mock.calls[0][0]).toContain("Baris digunakan: 1.198");
  });
});
