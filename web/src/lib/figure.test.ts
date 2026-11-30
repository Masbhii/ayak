import { describe, expect, it } from "vitest";
import { type Tokens, toFigure } from "@/lib/figure";

const TOKENS: Tokens = {
  ink: "#1d1b16",
  ink2: "#5e5a4f",
  rule: "#d8d1c0",
  paper: "#f4f0e6",
  surface: "#fbf8f1",
  accent: "#1e6b57",
};

describe("toFigure", () => {
  it("builds histogram figure with design tokens", () => {
    const fig = toFigure(
      {
        type: "histogram",
        x: "jumlah",
        bins: [
          { start: 0, end: 10, count: 3 },
          { start: 10, end: 20, count: 5 },
        ],
        total: 8,
        rowsUsed: 8,
      },
      TOKENS,
    );
    expect(fig.data).toHaveLength(1);
    expect(fig.data[0].type).toBe("bar");
    expect(fig.data[0].marker).toEqual({ color: TOKENS.accent });
    expect(fig.layout.font?.color).toBe(TOKENS.ink);
    expect(fig.config.displayModeBar).toBe(false);
  });

  it("builds horizontal bar figure with reversed y-axis", () => {
    const fig = toFigure(
      {
        type: "bar",
        x: "wilayah",
        y: "jumlah",
        agg: "sum",
        labels: ["Jakarta", "Bandung"],
        values: [100, 60],
        hiddenCategories: 0,
        rowsUsed: 10,
      },
      TOKENS,
    );
    expect(fig.data[0].orientation).toBe("h");
    expect(fig.layout.yaxis?.autorange).toBe("reversed");
    expect(fig.data[0].marker).toEqual({ color: TOKENS.accent });
  });

  it("builds line figure with date axis and handles empty values", () => {
    const fig = toFigure(
      {
        type: "line",
        x: "tanggal",
        y: null,
        agg: "count",
        freq: "month",
        labels: [],
        values: [],
        rowsUsed: 0,
      },
      TOKENS,
    );
    expect(fig.data[0].type).toBe("scatter");
    expect(fig.layout.xaxis?.type).toBe("date");
    expect(fig.data[0].x).toEqual([]);
    expect(fig.data[0].y).toEqual([]);
  });

  it("sets logarithmic y-axis on histogram when logScale is enabled (R13)", () => {
    const fig = toFigure(
      {
        type: "histogram",
        x: "omzet",
        bins: [
          { start: 0, end: 100, count: 450 },
          { start: 100, end: 200, count: 1 },
        ],
        total: 451,
        logScale: true,
        rowsUsed: 451,
      },
      TOKENS,
    );
    expect(fig.layout.yaxis?.type).toBe("log");
  });
});
