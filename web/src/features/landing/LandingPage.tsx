"use client";

import Link from "next/link";
import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from "react";
import { AyakLogo } from "@/components/ayak/AyakLogo";
import { Reveal } from "@/components/ayak/Reveal";
import { ThemeToggle } from "@/components/ayak/ThemeToggle";

type PreviewTab = "inspect" | "clean" | "summary";

const PREVIEW_TABS: { id: PreviewTab; label: string }[] = [
  { id: "inspect", label: "Inspect & roles" },
  { id: "clean", label: "Guided cleaning" },
  { id: "summary", label: "Summary & trace" },
];

const AUTO_CYCLE_MS = 4500;

const WORKFLOW_PILLARS = [
  {
    step: "01",
    title: "Built for real report exports",
    body: "Skips metadata preambles and ragged footers automatically, parses scientific notation (4.096e-05), and catches mid-table column mismatches with exact file line numbers.",
  },
  {
    step: "02",
    title: "Dry-run, undoable cleaning",
    body: "Nothing mutates your raw file silently. Every fix previews exact rows, columns, and cells affected before you apply it, and replays deterministically on immutable raw strings.",
  },
  {
    step: "03",
    title: "Every number shows its work",
    body: "Summaries, quality checks, insights, and charts each carry a step-by-step calculation trail with exact rows used and rows excluded — so you can audit every figure in seconds.",
  },
];

const GUARDRAILS = [
  {
    pitfall: "Averaging ID columns",
    ayak: "Detects numeric IDs like order_number, strips thousands separators, hides mean/median/std, and never auto-plots them.",
  },
  {
    pitfall: "Summing mixed currencies silently",
    ayak: "Flags mixed units (IDR, USD) once at the top of Summary and skips tautological currency-share insights.",
  },
  {
    pitfall: "Spike-driven +232,000% trends",
    ayak: "Computes period medians and suppresses trends when outliers pull mean and median apart by more than 3x.",
  },
  {
    pitfall: "Flagging price lists as outliers",
    ayak: "Requires at least 20 distinct values and <= 5% outlier share before reporting 1.5x IQR extremes.",
  },
  {
    pitfall: "Treating timestamps as unique IDs",
    ayak: "Infers HH:MM:SS columns as first-class time values with earliest, latest, and peak-hour stats — plus opt-in date+time merge.",
  },
];

export function LandingPage() {
  const [activeTab, setActiveTab] = useState<PreviewTab>("inspect");
  const [isPaused, setIsPaused] = useState(false);
  const [cycleTick, setCycleTick] = useState(0);
  const [reducedMotion, setReducedMotion] = useState(false);

  const tabRefs = useRef<Record<PreviewTab, HTMLButtonElement | null>>({
    inspect: null,
    clean: null,
    summary: null,
  });
  const [pillStyle, setPillStyle] = useState<{
    left: number;
    width: number;
    ready: boolean;
  }>({ left: 0, width: 0, ready: false });

  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    setReducedMotion(mq.matches);
    const onChange = (e: MediaQueryListEvent) => setReducedMotion(e.matches);
    mq.addEventListener?.("change", onChange);
    return () => mq.removeEventListener?.("change", onChange);
  }, []);

  const syncPill = useCallback(() => {
    const btn = tabRefs.current[activeTab];
    if (!btn) return;
    setPillStyle({
      left: btn.offsetLeft,
      width: btn.offsetWidth,
      ready: true,
    });
  }, [activeTab]);

  useLayoutEffect(() => {
    syncPill();
  }, [syncPill]);

  useEffect(() => {
    window.addEventListener("resize", syncPill);
    return () => window.removeEventListener("resize", syncPill);
  }, [syncPill]);

  const isAutoPlaying = !isPaused && !reducedMotion;

  // Reset the interval whenever a manual click increments cycleTick (keeps auto-cycle alive!)
  // biome-ignore lint/correctness/useExhaustiveDependencies: cycleTick intentionally restarts the interval timer
  useEffect(() => {
    if (!isAutoPlaying) return;
    const timer = window.setInterval(() => {
      setActiveTab((prev) => {
        const idx = PREVIEW_TABS.findIndex((t) => t.id === prev);
        return PREVIEW_TABS[(idx + 1) % PREVIEW_TABS.length].id;
      });
    }, AUTO_CYCLE_MS);
    return () => window.clearInterval(timer);
  }, [isAutoPlaying, cycleTick]);

  const handleManualSelect = (tab: PreviewTab) => {
    setActiveTab(tab);
    setCycleTick((t) => t + 1);
  };

  return (
    <div className="min-h-screen bg-paper text-ink">
      {/* Notion-style top bar: left links, centered monogram, right pill CTA */}
      <header className="sticky top-0 z-30 border-b border-rule/80 bg-paper/90 backdrop-blur-sm">
        <div className="mx-auto grid max-w-[1160px] grid-cols-[1fr_auto_1fr] items-center px-4 py-3 sm:px-6">
          <nav
            aria-label="Primary"
            className="hidden items-center gap-6 text-sm text-ink-2 md:flex"
          >
            <a
              href="#workflow"
              className="transition-colors hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Workflow
            </a>
            <a
              href="#guardrails"
              className="transition-colors hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Guardrails
            </a>
            <a
              href="#privacy"
              className="transition-colors hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Privacy
            </a>
          </nav>

          <Link
            href="/"
            aria-label="Ayak home"
            className="col-start-2 inline-flex items-center justify-center gap-2 rounded-[6px] p-1 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <AyakLogo size={28} />
          </Link>

          <div className="flex items-center justify-end gap-2.5">
            <ThemeToggle />
            <Link
              href="/app"
              className="rounded-full bg-ink px-4 py-1.5 text-xs font-medium text-paper transition-opacity hover:opacity-85 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Open Ayak
            </Link>
          </div>
        </div>
      </header>

      <main>
        {/* Hero with quiet editorial entrance */}
        <section className="mx-auto max-w-[920px] px-4 pt-16 pb-12 text-center sm:px-6 sm:pt-24 sm:pb-16">
          <h1 className="animate-hero-rise mx-auto max-w-[16ch] font-sans text-4xl font-semibold leading-[1.04] tracking-[-0.035em] text-ink sm:text-6xl">
            Sift raw CSVs. See the real shape.
          </h1>
          <p
            style={{ animationDelay: "80ms" }}
            className="animate-hero-rise mx-auto mt-5 max-w-[54ch] text-base leading-relaxed text-ink-2 sm:text-lg"
          >
            Ayak inspects messy spreadsheets, previews every cleaning step, and
            explains every calculation — in memory, without accounts.
          </p>

          <div
            style={{ animationDelay: "150ms" }}
            className="animate-hero-rise mt-8 flex flex-wrap items-center justify-center gap-3"
          >
            <Link
              href="/app"
              className="rounded-full bg-ink px-6 py-2.5 text-sm font-medium text-paper transition-opacity hover:opacity-85 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Open Ayak free
            </Link>
            <Link
              href="/app?sample=1"
              className="rounded-full border border-rule bg-surface px-6 py-2.5 text-sm font-medium text-ink transition-colors hover:border-ink-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              Try sample data
            </Link>
          </div>
        </section>

        {/* Product Window Preview (Notion-style framed application preview) */}
        <section
          aria-label="Interactive product preview"
          onMouseEnter={() => setIsPaused(true)}
          onMouseLeave={() => setIsPaused(false)}
          onFocusCapture={() => setIsPaused(true)}
          onBlurCapture={() => setIsPaused(false)}
          style={{ animationDelay: "220ms" }}
          className="animate-hero-rise mx-auto max-w-[1080px] px-4 pb-20 sm:px-6 sm:pb-28"
        >
          <div className="rounded-[18px] border border-rule bg-gradient-to-b from-surface via-paper to-surface p-3 shadow-sm sm:p-6">
            <div className="overflow-hidden rounded-[12px] border border-rule bg-surface shadow-sm">
              {/* Window chrome */}
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rule bg-paper/70 px-4 py-2.5">
                <div className="flex items-center gap-2">
                  <span className="h-2.5 w-2.5 rounded-full bg-rule" />
                  <span className="h-2.5 w-2.5 rounded-full bg-rule" />
                  <span className="h-2.5 w-2.5 rounded-full bg-rule" />
                  <span className="num ml-2 text-[11px] text-ink-2">
                    transaction_report_2026.csv · 442 rows × 21 cols
                  </span>
                </div>

                <div
                  role="tablist"
                  aria-label="Preview views"
                  className="relative inline-flex rounded-full border border-rule bg-surface p-0.5 text-xs"
                >
                  {pillStyle.ready ? (
                    <span
                      aria-hidden="true"
                      style={{
                        transform: `translateX(${pillStyle.left - 2}px)`,
                        width: pillStyle.width,
                      }}
                      className="pointer-events-none absolute top-0.5 bottom-0.5 left-0.5 rounded-full bg-ink transition-[transform,width] duration-300 ease-out motion-reduce:transition-none"
                    />
                  ) : null}
                  {PREVIEW_TABS.map((tab) => {
                    const isActive = activeTab === tab.id;
                    return (
                      <button
                        key={tab.id}
                        ref={(el) => {
                          tabRefs.current[tab.id] = el;
                        }}
                        type="button"
                        role="tab"
                        aria-selected={isActive}
                        onClick={() => handleManualSelect(tab.id)}
                        className={`relative z-10 rounded-full px-3 py-1 font-medium transition-colors duration-200 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
                          isActive
                            ? pillStyle.ready
                              ? "text-paper"
                              : "bg-ink text-paper"
                            : "text-ink-2 hover:text-ink"
                        }`}
                      >
                        {tab.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              {/* Hairline auto-cycle progress bar */}
              <div className="h-[2px] w-full bg-rule/30">
                {isAutoPlaying ? (
                  <div
                    key={`${activeTab}-${cycleTick}`}
                    className="animate-progress-sweep h-full w-full bg-accent/70"
                  />
                ) : null}
              </div>

              {/* Window body */}
              <div className="grid min-h-[340px] md:grid-cols-[200px_1fr]">
                {/* Minimal sidebar mimicking Ayak StepRail */}
                <aside className="hidden border-r border-rule bg-paper/40 p-4 md:block">
                  <div className="mb-3 flex items-center gap-2">
                    <AyakLogo size={20} />
                    <span className="font-display text-sm font-medium text-ink">
                      Ayak
                    </span>
                  </div>
                  <ol className="space-y-1 text-xs">
                    {(
                      [
                        { num: "1", label: "File", tab: null },
                        { num: "2", label: "Inspect", tab: "inspect" },
                        { num: "3", label: "Clean", tab: "clean" },
                        { num: "4", label: "Summary", tab: "summary" },
                        { num: "5", label: "Charts", tab: null },
                      ] as {
                        num: string;
                        label: string;
                        tab: PreviewTab | null;
                      }[]
                    ).map((item) => {
                      const isActive = item.tab === activeTab;
                      const cls = `flex w-full items-center gap-2 rounded-[4px] px-2.5 py-1.5 text-left transition-all duration-200 ${
                        isActive
                          ? "bg-surface font-medium text-ink shadow-[inset_0_0_0_1px_var(--rule)]"
                          : "text-ink-2"
                      }`;
                      return (
                        <li key={item.num}>
                          {item.tab ? (
                            <button
                              type="button"
                              onClick={() =>
                                handleManualSelect(item.tab as PreviewTab)
                              }
                              className={`${cls} hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring`}
                            >
                              <span className="num text-[11px]">
                                {item.num}
                              </span>
                              <span>{item.label}</span>
                            </button>
                          ) : (
                            <div className={cls}>
                              <span className="num text-[11px]">
                                {item.num}
                              </span>
                              <span>{item.label}</span>
                            </div>
                          )}
                        </li>
                      );
                    })}
                  </ol>
                  <div className="mt-6 rounded-[4px] border border-rule bg-surface p-2.5 text-[11px] text-ink-2">
                    <div className="font-medium text-ink">Session status</div>
                    <div className="num mt-1">In-memory · 30m TTL</div>
                  </div>
                </aside>

                {/* Tab content with smooth fade + micro-slide */}
                <div
                  key={activeTab}
                  className="animate-preview-enter p-5 sm:p-6"
                >
                  {activeTab === "inspect" ? (
                    <div className="space-y-4">
                      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-rule pb-3">
                        <div>
                          <div className="text-sm font-medium text-ink">
                            Automatic structure & role detection
                          </div>
                          <div className="text-xs text-ink-2">
                            7 preamble lines skipped · 3 ragged footer lines
                            skipped · 0 values silently dropped
                          </div>
                        </div>
                        <span className="num rounded-[4px] border border-rule bg-paper px-2.5 py-1 text-xs text-ink">
                          63,6% filled
                        </span>
                      </div>

                      <div className="overflow-x-auto rounded-[6px] border border-rule">
                        <table className="w-full border-collapse text-left text-xs">
                          <thead>
                            <tr className="border-b border-rule bg-paper/60 uppercase tracking-wide text-ink-2">
                              <th className="px-3 py-2 font-medium">Column</th>
                              <th className="px-3 py-2 font-medium">Type</th>
                              <th className="px-3 py-2 font-medium">Role</th>
                              <th className="px-3 py-2 text-right font-medium">
                                Sample
                              </th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-rule">
                            <tr>
                              <td className="num px-3 py-2 font-medium text-ink">
                                order_number
                              </td>
                              <td className="px-3 py-2 text-ink-2">numeric</td>
                              <td className="px-3 py-2">
                                <span className="rounded-[3px] border border-rule bg-paper px-1.5 py-0.5 text-[10px] font-medium uppercase text-ink-2">
                                  ID
                                </span>
                              </td>
                              <td className="num px-3 py-2 text-right text-ink">
                                10280433
                              </td>
                            </tr>
                            <tr>
                              <td className="num px-3 py-2 font-medium text-ink">
                                order_time
                              </td>
                              <td className="px-3 py-2 text-ink-2">time</td>
                              <td className="px-3 py-2 text-ink-2">
                                dimension
                              </td>
                              <td className="num px-3 py-2 text-right text-ink">
                                12:17:27
                              </td>
                            </tr>
                            <tr>
                              <td className="num px-3 py-2 font-medium text-ink">
                                quantity
                              </td>
                              <td className="px-3 py-2 text-ink-2">numeric</td>
                              <td className="px-3 py-2 text-accent">measure</td>
                              <td className="num px-3 py-2 text-right text-ink">
                                0,00004096
                              </td>
                            </tr>
                            <tr>
                              <td className="num px-3 py-2 font-medium text-ink">
                                currency
                              </td>
                              <td className="px-3 py-2 text-ink-2">
                                categorical
                              </td>
                              <td className="px-3 py-2 text-ink-2">
                                unit (IDR, USD)
                              </td>
                              <td className="num px-3 py-2 text-right text-ink">
                                IDR · USD
                              </td>
                            </tr>
                          </tbody>
                        </table>
                      </div>
                    </div>
                  ) : null}

                  {activeTab === "clean" ? (
                    <div className="space-y-4">
                      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-rule pb-3">
                        <div>
                          <div className="text-sm font-medium text-ink">
                            Dry-run impact preview before anything changes
                          </div>
                          <div className="text-xs text-ink-2">
                            Every step replays from immutable raw strings and
                            can be undone cleanly.
                          </div>
                        </div>
                        <span className="num rounded-[4px] border border-rule bg-paper px-2.5 py-1 text-xs text-accent">
                          Undoable · 20 max steps
                        </span>
                      </div>

                      <div className="space-y-3">
                        <div className="rounded-[6px] border border-rule bg-paper/50 p-3.5 text-xs">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center gap-2">
                              <span className="rounded-[3px] border border-warn bg-warn/10 px-1.5 py-0.5 text-[10px] font-medium text-warn">
                                Problem
                              </span>
                              <code className="font-mono text-ink">price</code>
                              <span className="num text-ink-2">
                                145 rows (28,7%)
                              </span>
                            </div>
                            <span className="rounded-[4px] border border-ink-2 bg-surface px-2.5 py-1 text-[11px] font-medium text-ink">
                              Preview fix
                            </span>
                          </div>
                          <p className="mt-2 text-ink">
                            Column &apos;price&apos; mixes 2 number formats
                            (12.000,00 and 12000; 145 rows differ from main
                            pattern).
                          </p>
                          <div className="mt-2.5 rounded-[4px] border border-rule bg-surface px-3 py-2 text-[11px] text-ink-2">
                            <span className="font-medium text-ink">
                              Dry-run preview:{" "}
                            </span>
                            0 rows removed · 145 cells normalized · numeric
                            values unchanged.
                          </div>
                        </div>

                        <div className="rounded-[6px] border border-rule bg-paper/50 p-3.5 text-xs">
                          <div className="flex items-center gap-2">
                            <span className="rounded-[3px] border border-ink-2 bg-surface px-1.5 py-0.5 text-[10px] font-medium text-ink">
                              Warning
                            </span>
                            <code className="font-mono text-ink">city</code>
                            <span className="num text-ink-2">
                              54 rows (10,7%)
                            </span>
                          </div>
                          <p className="mt-2 text-ink">
                            Column &apos;city&apos; has 12 spellings for 4
                            values (&apos;Jakarta&apos;, &apos;jakarta&apos;,
                            &apos;JAKARTA&apos;, …); 54 rows will be
                            standardized.
                          </p>
                        </div>
                      </div>
                    </div>
                  ) : null}

                  {activeTab === "summary" ? (
                    <div className="space-y-4">
                      <div className="rounded-[6px] border border-rule bg-paper px-3.5 py-2 text-xs text-ink">
                        <strong className="font-medium">Unit notice: </strong>
                        Mixed units detected on{" "}
                        <code className="font-mono">currency</code> (IDR 422,
                        USD 20). Combined totals across units may not be
                        meaningful.
                      </div>

                      <div className="overflow-x-auto rounded-[6px] border border-rule">
                        <table className="w-full border-collapse text-xs">
                          <thead>
                            <tr className="border-b border-rule bg-paper/60 text-ink-2">
                              <th className="px-3 py-2 text-left font-medium">
                                Column
                              </th>
                              <th className="px-3 py-2 text-right font-medium">
                                Mean
                              </th>
                              <th className="px-3 py-2 text-right font-medium">
                                Median
                              </th>
                              <th className="px-3 py-2 text-right font-medium">
                                Min
                              </th>
                              <th className="px-3 py-2 text-right font-medium">
                                Max
                              </th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-rule">
                            <tr>
                              <td className="num px-3 py-2 font-medium text-ink">
                                order_number{" "}
                                <span className="ml-1 rounded-[3px] border border-rule bg-paper px-1 py-0.5 text-[10px] text-ink-2">
                                  ID
                                </span>
                              </td>
                              <td className="num px-3 py-2 text-right text-ink-2">
                                —
                              </td>
                              <td className="num px-3 py-2 text-right text-ink-2">
                                —
                              </td>
                              <td className="num px-3 py-2 text-right text-ink">
                                10280433
                              </td>
                              <td className="num px-3 py-2 text-right text-ink">
                                1343122232
                              </td>
                            </tr>
                            <tr>
                              <td className="num px-3 py-2 font-medium text-ink">
                                quantity
                              </td>
                              <td className="num px-3 py-2 text-right text-ink">
                                1.563,4
                              </td>
                              <td className="num px-3 py-2 text-right text-ink">
                                0,06
                              </td>
                              <td className="num px-3 py-2 text-right text-ink">
                                0,00004096
                              </td>
                              <td className="num px-3 py-2 text-right text-ink">
                                171.447,95
                              </td>
                            </tr>
                          </tbody>
                        </table>
                      </div>

                      <div className="rounded-[6px] border border-rule bg-paper/50 p-3 text-xs">
                        <div className="font-medium text-ink">
                          How it&apos;s calculated
                        </div>
                        <p className="mt-1 text-ink-2">
                          442 rows used · 0 rows excluded · median &amp; IQR
                          computed directly in pandas from the current cleaned
                          view.
                        </p>
                      </div>
                    </div>
                  ) : null}
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Workflow Pillars */}
        <section
          id="workflow"
          className="border-t border-rule bg-surface/50 py-20 sm:py-24"
        >
          <div className="mx-auto max-w-[1080px] px-4 sm:px-6">
            <Reveal className="max-w-[54ch]">
              <h2 className="font-sans text-2xl font-semibold tracking-[-0.025em] text-ink sm:text-3xl">
                Built for messy exports, not textbook demos.
              </h2>
              <p className="mt-3 text-sm leading-relaxed text-ink-2 sm:text-base">
                Real CSVs arrive with report banners, inconsistent decimals,
                mixed currencies, and trailing footnotes. Ayak handles them
                deterministically in Python.
              </p>
            </Reveal>

            <div className="mt-12 grid gap-8 md:grid-cols-3">
              {WORKFLOW_PILLARS.map((item, idx) => (
                <Reveal
                  key={item.step}
                  delayMs={idx * 75}
                  className="space-y-2.5 border-t border-rule pt-5"
                >
                  <div className="num text-xs text-ink-2">{item.step}</div>
                  <h3 className="text-base font-medium text-ink">
                    {item.title}
                  </h3>
                  <p className="text-sm leading-relaxed text-ink-2">
                    {item.body}
                  </p>
                </Reveal>
              ))}
            </div>
          </div>
        </section>

        {/* Guardrails Comparison */}
        <section
          id="guardrails"
          className="border-t border-rule py-20 sm:py-24"
        >
          <div className="mx-auto max-w-[1080px] px-4 sm:px-6">
            <Reveal className="max-w-[56ch]">
              <h2 className="font-sans text-2xl font-semibold tracking-[-0.025em] text-ink sm:text-3xl">
                What Ayak refuses to fake.
              </h2>
              <p className="mt-3 text-sm leading-relaxed text-ink-2 sm:text-base">
                Every rule is tested against real transaction structures so
                noisy charts and misleading summaries never slip through.
              </p>
            </Reveal>

            <div className="mt-10 divide-y divide-rule border-y border-rule">
              {GUARDRAILS.map((row, idx) => (
                <Reveal
                  key={row.pitfall}
                  delayMs={idx * 55}
                  className="grid gap-3 py-5 sm:grid-cols-[260px_1fr] sm:gap-8"
                >
                  <div className="text-sm font-medium text-ink">
                    {row.pitfall}
                  </div>
                  <div className="text-sm leading-relaxed text-ink-2">
                    {row.ayak}
                  </div>
                </Reveal>
              ))}
            </div>
          </div>
        </section>

        {/* Privacy Strip */}
        <section
          id="privacy"
          className="border-t border-rule bg-surface/50 py-16 sm:py-20"
        >
          <div className="mx-auto max-w-[1080px] px-4 sm:px-6">
            <div className="grid gap-8 sm:grid-cols-3">
              <Reveal delayMs={0} className="space-y-1">
                <div className="num text-2xl font-medium text-ink">0</div>
                <div className="text-sm font-medium text-ink">
                  Accounts, cookies, or databases
                </div>
                <p className="text-xs leading-relaxed text-ink-2">
                  Open the workspace and drop a CSV immediately. Nothing is
                  written to disk or tied to a profile.
                </p>
              </Reveal>
              <Reveal delayMs={75} className="space-y-1">
                <div className="num text-2xl font-medium text-ink">30 min</div>
                <div className="text-sm font-medium text-ink">
                  In-memory session expiry
                </div>
                <p className="text-xs leading-relaxed text-ink-2">
                  Uploaded files live strictly in server memory and expire
                  automatically after 30 minutes of inactivity.
                </p>
              </Reveal>
              <Reveal delayMs={150} className="space-y-1">
                <div className="num text-2xl font-medium text-ink">Off</div>
                <div className="text-sm font-medium text-ink">
                  Optional AI mode by default
                </div>
                <p className="text-xs leading-relaxed text-ink-2">
                  All statistics and charts run in pandas. Optional AI chart
                  queries require explicit per-session consent and never send
                  raw rows.
                </p>
              </Reveal>
            </div>
          </div>
        </section>

        {/* Bottom CTA (Notion-style centered closer) */}
        <section className="border-t border-rule py-24 text-center sm:py-28">
          <Reveal className="mx-auto max-w-[720px] px-4 sm:px-6">
            <h2 className="font-sans text-3xl font-semibold tracking-[-0.03em] text-ink sm:text-5xl">
              Start with your messiest CSV.
            </h2>
            <div className="mt-8 flex flex-wrap items-center justify-center gap-3">
              <Link
                href="/app"
                className="rounded-full bg-ink px-6 py-2.5 text-sm font-medium text-paper transition-opacity hover:opacity-85 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                Open Ayak free
              </Link>
              <Link
                href="/app?sample=1"
                className="rounded-full border border-rule bg-surface px-6 py-2.5 text-sm font-medium text-ink transition-colors hover:border-ink-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                Try sample data
              </Link>
            </div>
          </Reveal>
        </section>
      </main>

      {/* Notion-style clean footer */}
      <footer className="border-t border-rule py-14">
        <div className="mx-auto grid max-w-[1080px] gap-10 px-4 sm:grid-cols-[1.4fr_1fr_1fr_1fr] sm:px-6">
          <div className="space-y-3">
            <Link href="/" className="inline-flex items-center gap-2.5">
              <AyakLogo size={26} />
              <span className="font-sans text-base font-semibold tracking-tight text-ink">
                Ayak
              </span>
            </Link>
            <p className="max-w-[28ch] text-xs leading-relaxed text-ink-2">
              Deterministic CSV inspection, guided cleaning, and auditable
              charts.
            </p>
          </div>

          <div className="space-y-2.5 text-xs">
            <div className="font-medium text-ink">Product</div>
            <ul className="space-y-2 text-ink-2">
              <li>
                <a href="#workflow" className="hover:text-ink">
                  Workflow
                </a>
              </li>
              <li>
                <a href="#guardrails" className="hover:text-ink">
                  Guardrails
                </a>
              </li>
              <li>
                <a href="#privacy" className="hover:text-ink">
                  Privacy
                </a>
              </li>
            </ul>
          </div>

          <div className="space-y-2.5 text-xs">
            <div className="font-medium text-ink">Workspace</div>
            <ul className="space-y-2 text-ink-2">
              <li>
                <Link href="/app" className="hover:text-ink">
                  Upload a CSV
                </Link>
              </li>
              <li>
                <Link href="/app?sample=1" className="hover:text-ink">
                  Sample dataset
                </Link>
              </li>
            </ul>
          </div>

          <div className="space-y-2.5 text-xs">
            <div className="font-medium text-ink">Architecture</div>
            <ul className="space-y-2 text-ink-2">
              <li>FastAPI + pandas</li>
              <li>In-memory · 10 MB / 100k rows</li>
              <li>MIT License</li>
            </ul>
          </div>
        </div>
      </footer>
    </div>
  );
}
