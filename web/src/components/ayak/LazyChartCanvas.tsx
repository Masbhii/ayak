"use client";

import dynamic from "next/dynamic";

export const LazyChartCanvas = dynamic(
  () => import("@/components/ayak/ChartCanvas").then((m) => m.ChartCanvas),
  {
    ssr: false,
    loading: () => (
      <output
        aria-busy="true"
        aria-label="Memuat grafik"
        className="block h-[360px] w-full rounded-[4px] border border-rule bg-surface"
      />
    ),
  },
);
