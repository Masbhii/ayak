"use client";

import type { Config, Layout, PlotData } from "plotly.js";
import { useEffect, useRef } from "react";
import { type ChartSpec, readTokens, toFigure } from "@/lib/figure";

type PlotlyModule = {
  react: (
    root: HTMLElement,
    data: Partial<PlotData>[],
    layout: Partial<Layout>,
    config: Partial<Config>,
  ) => Promise<void>;
  purge: (root: HTMLElement) => void;
  Plots: {
    resize: (root: HTMLElement) => void;
  };
};

interface ChartCanvasProps {
  spec: ChartSpec;
  ariaLabel: string;
  className?: string;
  onBarClick?: (label: string) => void;
}

type PlotlyDivElement = HTMLDivElement & {
  on?: (
    event: string,
    handler: (ev: { points?: Array<{ y?: unknown; x?: unknown }> }) => void,
  ) => void;
  removeAllListeners?: (event: string) => void;
};

export function ChartCanvas({
  spec,
  ariaLabel,
  className,
  onBarClick,
}: ChartCanvasProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const onBarClickRef = useRef(onBarClick);
  onBarClickRef.current = onBarClick;

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    let disposed = false;
    let plotlyRef: PlotlyModule | null = null;
    let resizeObserver: ResizeObserver | null = null;
    let themeObserver: MutationObserver | null = null;
    let mediaQuery: MediaQueryList | null = null;

    const renderPlot = async () => {
      if (disposed || !el) return;
      if (!plotlyRef) {
        const mod = (await import("plotly.js-basic-dist-min")) as unknown as {
          default?: PlotlyModule;
        } & PlotlyModule;
        plotlyRef = mod.default ?? mod;
      }
      if (disposed) return;
      const fig = toFigure(spec, readTokens());
      await plotlyRef.react(el, fig.data, fig.layout, fig.config);
      const plotEl = el as PlotlyDivElement;
      if (plotEl.removeAllListeners) {
        plotEl.removeAllListeners("plotly_click");
      }
      if (spec.type === "bar" && plotEl.on && onBarClickRef.current) {
        plotEl.on("plotly_click", (ev) => {
          const rawLabel = ev.points?.[0]?.y;
          if (rawLabel !== undefined && rawLabel !== null) {
            onBarClickRef.current?.(String(rawLabel));
          }
        });
      }
    };

    void renderPlot();

    resizeObserver = new ResizeObserver(() => {
      if (plotlyRef && el) {
        plotlyRef.Plots.resize(el);
      }
    });
    resizeObserver.observe(el);

    themeObserver = new MutationObserver(() => {
      void renderPlot();
    });
    themeObserver.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme"],
    });

    mediaQuery = window.matchMedia("(prefers-color-scheme: dark)");
    const onSchemeChange = () => {
      void renderPlot();
    };
    mediaQuery.addEventListener("change", onSchemeChange);

    return () => {
      disposed = true;
      resizeObserver?.disconnect();
      themeObserver?.disconnect();
      mediaQuery?.removeEventListener("change", onSchemeChange);
      if (plotlyRef && el) {
        plotlyRef.purge(el);
      }
    };
  }, [spec]);

  return (
    <div
      ref={containerRef}
      role="img"
      aria-label={ariaLabel}
      className={className ?? "h-[360px] w-full"}
    />
  );
}
