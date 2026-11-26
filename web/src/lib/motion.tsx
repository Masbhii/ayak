"use client";

import { animate, createScope, stagger } from "animejs";
import { type RefObject, useEffect, useRef, useState } from "react";

/** true when the user did NOT ask for reduced motion. SSR-safe (defaults to false until mounted). */
export function useMotionAllowed(): boolean {
  const [allowed, setAllowed] = useState(false);
  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const update = () => setAllowed(!mq.matches);
    update();
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);
  return allowed;
}

export const EASE = { out: "outExpo", inOut: "inOutQuad" } as const;
export const DUR = { fast: 180, base: 320, slow: 520 } as const;

/** Runs `build` inside an anime.js scope bound to `root`; always reverts on unmount / dep change. */
export function useAnimeScope(
  root: RefObject<HTMLElement | null>,
  build: () => void,
  deps: unknown[] = [],
) {
  const allowed = useMotionAllowed();
  // biome-ignore lint/correctness/useExhaustiveDependencies: deps are caller-controlled
  useEffect(() => {
    if (!root.current || !allowed) return; // reduced motion: leave final state untouched
    const scope = createScope({ root }).add(() => build());
    return () => scope.revert();
  }, [allowed, ...deps]);
}

/** Stagger-in for children matching `selector` (e.g. column type chips). */
export function useStaggerIn(
  root: RefObject<HTMLElement | null>,
  selector: string,
  key: unknown,
) {
  useAnimeScope(root, () => {
    animate(selector, {
      opacity: [0, 1],
      translateY: [8, 0],
      duration: DUR.base,
      ease: EASE.out,
      delay: stagger(24),
    });
  }, [key]);
}

/** Number that eases from its previous value to `value` (impact bar: rows 1200 -> 1187). */
export function AnimatedNumber({
  value,
  format = (n: number) => Intl.NumberFormat("id-ID").format(Math.round(n)),
}: {
  value: number;
  format?: (n: number) => string;
}) {
  const ref = useRef<HTMLSpanElement>(null);
  const prev = useRef(value);
  const allowed = useMotionAllowed();
  // biome-ignore lint/correctness/useExhaustiveDependencies: format is stable by contract
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    if (!allowed || prev.current === value) {
      el.textContent = format(value);
      prev.current = value;
      return;
    }
    const state = { n: prev.current };
    const anim = animate(state, {
      n: value,
      duration: DUR.slow,
      ease: EASE.out,
      onUpdate: () => {
        el.textContent = format(state.n);
      },
    });
    prev.current = value;
    return () => {
      anim.cancel();
    };
  }, [value, allowed]);
  return (
    <span ref={ref} className="tabular-nums">
      {format(value)}
    </span>
  );
}
