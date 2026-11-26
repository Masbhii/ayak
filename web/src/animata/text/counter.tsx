"use client";

import {
  useInView,
  useMotionValue,
  useMotionValueEvent,
  useSpring,
} from "motion/react";
import { useEffect, useRef } from "react";
import { useMotionAllowed } from "@/lib/motion";
import { cn } from "@/lib/utils";

interface CounterProps {
  format?: (value: number) => string;
  targetValue: number;
  direction?: "up" | "down";
  delay?: number;
  className?: string;
}

export const Formatter = {
  number: (value: number) =>
    Intl.NumberFormat("id-ID").format(+value.toFixed(0)),
  currency: (value: number) =>
    Intl.NumberFormat("id-ID", {
      style: "currency",
      currency: "IDR",
      maximumFractionDigits: 0,
    }).format(+value.toFixed(0)),
};

export default function Counter({
  format = Formatter.number,
  targetValue,
  direction = "up",
  delay = 0,
  className,
}: CounterProps) {
  const ref = useRef<HTMLSpanElement>(null);
  const allowed = useMotionAllowed();
  const isGoingUp = direction === "up";
  const motionValue = useMotionValue(isGoingUp ? 0 : targetValue);

  const springValue = useSpring(motionValue, {
    damping: 35,
    stiffness: 220,
  });
  const isInView = useInView(ref, { margin: "0px", once: true });

  useEffect(() => {
    if (!allowed) {
      if (ref.current) {
        ref.current.textContent = format(targetValue);
      }
      return;
    }
    if (!isInView) {
      return;
    }

    const timer = setTimeout(() => {
      motionValue.set(isGoingUp ? targetValue : 0);
    }, delay);

    return () => clearTimeout(timer);
  }, [allowed, isInView, delay, isGoingUp, targetValue, motionValue, format]);

  useMotionValueEvent(springValue, "change", (value) => {
    if (ref.current && allowed) {
      ref.current.textContent = format(value);
    }
  });

  const initialDisplay = allowed
    ? format(isGoingUp ? 0 : targetValue)
    : format(targetValue);

  return (
    <span ref={ref} className={cn("num font-medium text-ink", className)}>
      {initialDisplay}
    </span>
  );
}
