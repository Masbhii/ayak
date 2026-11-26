import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ErrorNotice } from "@/components/ayak/ErrorNotice";
import { ApiError } from "@/lib/errors";

describe("ErrorNotice", () => {
  it("renders Indonesian message and collapsible technical code", () => {
    const err = new ApiError(
      "CSV_PARSE_FAILED",
      "Jumlah kolom tidak konsisten pada baris 3.",
      422,
    );
    render(<ErrorNotice error={err} />);

    expect(screen.getByRole("alert").textContent).toContain(
      "Jumlah kolom tidak konsisten",
    );
    expect(screen.getByText("Detail teknis")).toBeTruthy();
    expect(screen.getByText(/CSV_PARSE_FAILED/)).toBeTruthy();
  });
});
