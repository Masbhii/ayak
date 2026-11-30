import type { Config, Layout, PlotData } from "plotly.js";

export type Agg = "sum" | "mean" | "median" | "count";
export type Freq = "day" | "week" | "month";

export type ExplainPayload = {
  steps: { label: string; detail: string }[];
  columns: string[];
  filters: string[];
  rowsUsed: number;
  rowsExcluded: Record<string, number>;
};

export type ChartSpec =
  | {
      type: "histogram";
      x: string;
      bins: { start: number; end: number; count: number }[];
      total: number;
      hiddenTopCount?: number;
      skewHint?: string | null;
      logScale?: boolean;
      rowsUsed: number;
      explain?: ExplainPayload;
    }
  | {
      type: "bar";
      x: string;
      y: string | null;
      agg: Agg;
      labels: string[];
      values: number[];
      hiddenCategories: number;
      rowsUsed: number;
      explain?: ExplainPayload;
    }
  | {
      type: "line";
      x: string;
      y: string | null;
      agg: Agg;
      freq: Freq;
      labels: string[];
      values: (number | null)[];
      rowsUsed: number;
      explain?: ExplainPayload;
    };

export type Tokens = {
  ink: string;
  ink2: string;
  rule: string;
  paper: string;
  surface: string;
  accent: string;
};

/** Read design tokens from CSS variables so charts follow light/dark without a second palette. */
export function readTokens(el: HTMLElement = document.documentElement): Tokens {
  const css = getComputedStyle(el);
  const v = (n: string) => css.getPropertyValue(n).trim();
  return {
    ink: v("--ink"),
    ink2: v("--ink-2"),
    rule: v("--rule"),
    paper: v("--paper"),
    surface: v("--surface"),
    accent: v("--accent"),
  };
}

const nf = new Intl.NumberFormat("id-ID", { maximumFractionDigits: 2 });

export function toFigure(
  spec: ChartSpec,
  t: Tokens,
): {
  data: Partial<PlotData>[];
  layout: Partial<Layout>;
  config: Partial<Config>;
} {
  const axis = {
    gridcolor: t.rule,
    linecolor: t.rule,
    zerolinecolor: t.rule,
    tickfont: { color: t.ink2 },
    title: { font: { color: t.ink2 } },
  };
  const layout: Partial<Layout> = {
    paper_bgcolor: "rgba(0,0,0,0)",
    plot_bgcolor: "rgba(0,0,0,0)",
    font: {
      family: "IBM Plex Sans, system-ui, sans-serif",
      color: t.ink,
      size: 13,
    },
    margin: { t: 16, r: 16, b: 48, l: 64 },
    hoverlabel: {
      bgcolor: t.surface,
      bordercolor: t.rule,
      font: { color: t.ink, family: "IBM Plex Mono, monospace" },
    },
    xaxis: { ...axis },
    yaxis: { ...axis },
    transition: { duration: 0, easing: "linear" }, // motion is handled once, outside Plotly
  };
  let data: Partial<PlotData>[];
  if (spec.type === "histogram") {
    data = [
      {
        type: "bar",
        x: spec.bins.map((b) => (b.start + b.end) / 2),
        y: spec.bins.map((b) => b.count),
        width: spec.bins.map((b) => (b.end - b.start) * 0.96),
        customdata: spec.bins.map(
          (b) => `${nf.format(b.start)} – ${nf.format(b.end)}`,
        ),
        hovertemplate: "%{customdata}<br>%{y} baris<extra></extra>",
        marker: { color: t.accent },
      },
    ];
    layout.xaxis = {
      ...axis,
      title: { text: spec.x, font: { color: t.ink2 } },
    };
    layout.yaxis = {
      ...axis,
      title: { text: "Jumlah baris", font: { color: t.ink2 } },
      ...(spec.logScale ? { type: "log" as const } : {}),
    };
  } else if (spec.type === "bar") {
    data = [
      {
        type: "bar",
        orientation: "h",
        x: spec.values,
        y: spec.labels,
        hovertemplate: "%{y}<br>%{x:,.2f}<extra></extra>",
        marker: { color: t.accent },
      },
    ];
    layout.yaxis = { ...axis, autorange: "reversed", automargin: true };
    layout.xaxis = {
      ...axis,
      title: {
        text: `${spec.agg}${spec.y ? ` ${spec.y}` : ""}`,
        font: { color: t.ink2 },
      },
    };
    layout.margin = { t: 16, r: 16, b: 48, l: 16 };
  } else {
    data = [
      {
        type: "scatter",
        mode: "lines+markers",
        x: spec.labels,
        y: spec.values,
        connectgaps: false,
        line: { color: t.accent, width: 2 },
        marker: { size: 5, color: t.accent },
        hovertemplate: "%{x|%d %b %Y}<br>%{y:,.2f}<extra></extra>",
      },
    ];
    layout.xaxis = { ...axis, type: "date" };
    layout.yaxis = {
      ...axis,
      title: {
        text: `${spec.agg}${spec.y ? ` ${spec.y}` : ""}`,
        font: { color: t.ink2 },
      },
    };
  }
  return { data, layout, config: { displayModeBar: false, responsive: true } };
}
