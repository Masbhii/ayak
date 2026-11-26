"use client";

import { animate } from "animejs";
import { useRef } from "react";
import { DUR, EASE, useAnimeScope } from "@/lib/motion";
import { cn } from "@/lib/utils";

export interface MaskRevealUpProps {
  text: string;
  className?: string;
}

/**
 * One-time title reveal (adapted from Animata text/mask-reveal-up to run once
 * without looping and to honor prefers-reduced-motion).
 */
export default function MaskRevealUp({ text, className }: MaskRevealUpProps) {
  const rootRef = useRef<HTMLSpanElement>(null);

  useAnimeScope(rootRef, () => {
    animate(".mask-reveal-line", {
      opacity: [0, 1],
      translateY: [16, 0],
      duration: DUR.slow,
      ease: EASE.out,
    });
  }, []);

  return (
    <span
      ref={rootRef}
      className={cn("inline-block overflow-hidden", className)}
    >
      <span className="mask-reveal-line inline-block">{text}</span>
    </span>
  );
}
