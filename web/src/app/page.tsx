"use client";

import { useState } from "react";
import MaskRevealUp from "@/animata/text/mask-reveal-up";
import { type StepId, StepRail } from "@/components/ayak/StepRail";
import { ThemeToggle } from "@/components/ayak/ThemeToggle";

export default function HomePage() {
  const [step, setStep] = useState<StepId>("berkas");

  return (
    <div className="mx-auto flex min-h-screen max-w-[1320px] flex-col px-4 sm:px-6 lg:px-8">
      <header className="flex items-center justify-between border-b border-rule py-4">
        <div className="flex items-baseline gap-3">
          <span className="font-display text-2xl font-medium tracking-tight text-ink">
            Ayak
          </span>
          <span className="hidden text-xs text-ink-2 sm:inline">
            Saring data mentah, lihat bentuknya.
          </span>
        </div>
        <ThemeToggle />
      </header>

      <div className="flex flex-1 flex-col gap-8 py-8 lg:flex-row lg:gap-12">
        <StepRail
          current={step}
          completed={new Set()}
          hasDataset={false}
          onSelect={setStep}
        />

        <main className="min-w-0 flex-1">
          <section className="max-w-[72ch] space-y-3 border-b border-rule pb-6">
            <h1 className="font-display text-3xl font-medium tracking-tight text-ink sm:text-4xl">
              <MaskRevealUp text="Ayak" />
            </h1>
            <p className="text-base text-ink-2">
              Saring data mentah, lihat bentuknya.
            </p>
          </section>
        </main>
      </div>

      <footer className="border-t border-rule py-5 text-xs text-ink-2">
        Berkas diproses di memori server dan dihapus otomatis setelah 30 menit
        tanpa aktivitas. Tidak ada akun dan tidak ada penyimpanan permanen.
      </footer>
    </div>
  );
}
