import { describe, expect, it } from "vitest";
import { formatIdCell, formatNumber, formatPercent } from "@/lib/format";

describe("format utilities (Update 1.1 Gate 3 & R1)", () => {
  it("formats percentages uniformly with exactly 1 decimal place", () => {
    expect(formatPercent(63.6)).toBe("63,6%");
    expect(formatPercent(63.64)).toBe("63,6%");
    expect(formatPercent(100)).toBe("100,0%");
    expect(formatPercent(0)).toBe("0,0%");
    expect(formatPercent(null)).toBe("—");
  });

  it("formats ID cells without thousands separators", () => {
    expect(formatIdCell(10200173)).toBe("10200173");
    expect(formatIdCell("00421")).toBe("00421");
    expect(formatIdCell(null)).toBe("—");
    // Regular numeric formatting still keeps id-ID thousands separator
    expect(formatNumber(10200173)).toBe("10.200.173");
  });

  it("formats small non-zero numbers with up to 4 significant digits (R17) and boundary % (R14)", () => {
    expect(formatNumber(4.096e-5)).toBe("0,00004096");
    expect(formatNumber(0.0005)).toBe("0,0005");
    expect(formatNumber(0)).toBe("0");
    expect(formatPercent(99.997)).toBe("lebih dari 99,9%");
    expect(formatPercent(0.0027)).toBe("kurang dari 0,1%");
  });
});
