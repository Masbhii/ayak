# Ayak — UI Inventory

- **Animata source repo:** `https://github.com/codse/animata.git` (cloned outside repo at `../_refs/animata`)
- **Verified commit SHA:** `25c27e5a874c60a56dcc1609df3b2c4f5f8456f8` (2026-10-26)
- **Conventions:** `cn()` from `@/lib/utils`, siblings imported via `@/animata/...`, `motion/react` for motion-based components, Tailwind CSS v4 `@theme` tokens.

## Component Slot Table

| Slot | Purpose | Source / Path | Props Used | Re-skinning & Adaptation | Motion Library |
|---|---|---|---|---|---|
| S1 | One-time page title reveal | `src/animata/text/mask-reveal-up.tsx` (adapted from Animata `text/mask-reveal-up`) | `text`, `className` | Replaced Animata's looping `TextAnimator` engine with a single-pass entrance so it runs once per page load and honors `prefers-reduced-motion` | `animejs` v4 (`useAnimeScope`) |
| S2 | Parse stats count-up (rows, columns) | `src/animata/text/counter.tsx` (copied from Animata `text/counter.tsx`) | `targetValue`, `format`, `direction`, `delay`, `className` | Changed default formatter to `Intl.NumberFormat("id-ID")`, styled with `.num text-ink`, added `useMotionAllowed` reduced-motion guard | `motion/react` |
| S3 | Chart type switch | `src/animata/tabs/fluid-tabs.tsx` + `shared.ts` (copied from Animata `tabs/fluid-tabs.tsx` & `tabs/shared.ts`) | `activeIndex`, `onActiveIndexChange`, `List`, `Tab`, `Label` | Re-skinned pill container and active indicator to ledger `rounded-[4px]`, `border-ink-2`, `bg-surface`, `border-rule`, `shadow-none`; kept manual keyboard activation & ARIA roles | `motion/react` (`MotionConfig reducedMotion="user"`) |
| S4 | Dropzone drag-over emphasis | `src/animata/container/animated-border-trail.tsx` + `.css` (copied from Animata `container/animated-border-trail.tsx`) | `active`, `trailColor`, `duration`, `trailSize`, `contentClassName` | Replaced default `purple`, `bg-gray-200`, `bg-white`, `rounded-2xl` with `var(--accent)`, `bg-rule`, `bg-surface`, `rounded-[6px]`, and `active` flag (only animates while dragging) | CSS `@property` + keyframes (`motion-reduce:hidden`) |
| S5 | Warm-up / loading indicator | `src/animata/progress/spinner.tsx` (copied from Animata `progress/spinner.tsx`) | `className`, `outerSize`, `childSize` | Replaced `from-pink-500 to-blue-600` and `bg-white` with `from-accent to-rule` and `bg-paper`, added `role="status"` and `motion-reduce:animate-none` | CSS spin (`motion-reduce:animate-none`) |
| S6 | Data completeness ring | `src/animata/graphs/gauge-chart.tsx` (copied from Animata `graphs/gauge-chart.tsx`) | `progress`, `size`, `gap`, `showValue`, `progressClassName`, `trackClassName` | Replaced default `text-green-500` with `text-accent` / `text-rule`, `.num` label, and `useMotionAllowed` immediate render | CSS transition (`motion-reduce:duration-0`) |
| S7 | Primary CTA ("Pakai data contoh") | `src/animata/button/arrow-button.tsx` (copied from Animata `button/arrow-button.tsx`) | `text`, `onClick`, `disabled`, `className` | Replaced `#bf49ff`, `#c284f9`, `border-purple-400`, `bg-purple-400`, `rounded-full` with `var(--accent)`, `var(--accent-ink)`, `rounded-[4px]`, `shadow-none`, and reduced-motion classes | CSS transition (`motion-reduce:transition-none`) |

## anime.js v4 Primitives (`src/lib/motion.tsx`)

- **A1 (`useStaggerIn`):** Staggered entrance (`opacity: [0, 1]`, `translateY: [8, 0]`, 24 ms stagger) for column chips and preview rows.
- **A2 (`AnimatedNumber`):** Smooth number morph in `ImpactBar` when row/column counts change; container carries `aria-live="polite"`.
- **A3/A4 (`useAnimeScope`):** Scoped container entrance that reverts on unmount/re-run (React Strict Mode safe) and skips when `prefers-reduced-motion: reduce` is active.
