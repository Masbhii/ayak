import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AnimatedNumber } from "@/lib/motion";

describe("motion layer", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
  });

  it("renders final value immediately when prefers-reduced-motion is reduce", () => {
    vi.stubGlobal(
      "matchMedia",
      vi.fn().mockImplementation((query: string) => ({
        matches: query === "(prefers-reduced-motion: reduce)",
        media: query,
        addEventListener: vi.fn(),
        removeEventListener: vi.fn(),
      })),
    );

    render(<AnimatedNumber value={1215} />);
    expect(screen.getByText("1.215")).toBeTruthy();
  });
});
