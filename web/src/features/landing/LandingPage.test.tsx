import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LandingPage } from "@/features/landing/LandingPage";

describe("LandingPage", () => {
  it("renders English Notion-inspired hero, navigation, and switches interactive preview tabs", () => {
    render(<LandingPage />);

    expect(
      screen.getByRole("heading", {
        name: /Sift raw CSVs\. See the real shape\./i,
      }),
    ).toBeTruthy();
    expect(
      screen.getAllByRole("link", { name: /Open Ayak/i }).length,
    ).toBeGreaterThanOrEqual(2);
    expect(
      screen.getAllByRole("link", { name: /Try sample data/i }).length,
    ).toBeGreaterThanOrEqual(2);

    // Switch preview tab to Guided cleaning
    fireEvent.click(screen.getByRole("tab", { name: /Guided cleaning/i }));
    expect(
      screen.getByText(/Dry-run impact preview before anything changes/i),
    ).toBeTruthy();

    // Switch preview tab to Summary & trace
    fireEvent.click(screen.getByRole("tab", { name: /Summary & trace/i }));
    expect(screen.getByText(/How it's calculated/i)).toBeTruthy();
  });
});
