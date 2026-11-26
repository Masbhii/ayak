"use client";

import Spinner from "@/animata/progress/spinner";

export function WarmupBanner({ visible }: { visible: boolean }) {
  if (!visible) return null;

  return (
    <output
      aria-live="polite"
      className="flex items-center gap-3 rounded-[4px] border border-rule bg-surface px-4 py-3 text-sm text-ink"
    >
      <Spinner outerSize="h-5 w-5" childSize="h-3.5 w-3.5" />
      <span>
        Server gratis sedang bangun. Biasanya 30–60 detik. Berkas Anda akan
        terunggah otomatis.
      </span>
    </output>
  );
}
