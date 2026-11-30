"use client";

import { type ReactNode, useEffect, useState } from "react";
import { formatPercent } from "@/lib/format";
import { useMotionAllowed } from "@/lib/motion";
import { cn } from "@/lib/utils";

interface GaugeChartProps {
  showValue?: boolean;
  size: number;
  gap: number;
  progress: number;
  trackClassName?: string;
  progressClassName?: string;
  circleWidth?: number;
  progressWidth?: number;
  rounded?: boolean;
  className?: string;
  children?: ReactNode;
}

export default function GaugeChart({
  showValue,
  size,
  progress,
  gap,
  progressClassName = "text-accent",
  trackClassName = "text-rule",
  circleWidth = 10,
  progressWidth = 10,
  rounded = true,
  className,
  children,
}: GaugeChartProps) {
  const allowed = useMotionAllowed();
  const [shouldUseValue, setShouldUseValue] = useState(false);

  useEffect(() => {
    if (!allowed) {
      setShouldUseValue(true);
      return;
    }
    const timeout = setTimeout(() => {
      setShouldUseValue(true);
    }, 150);
    return () => clearTimeout(timeout);
  }, [allowed]);

  const radius = size / 2 - Math.max(progressWidth, circleWidth);
  const circumference = Math.PI * radius * 2;
  const adjustedProgress = shouldUseValue || !allowed ? progress : 0;
  const validatedProgress = Math.min(100, Math.max(0, adjustedProgress));
  const strokeDashoffsetProgress =
    circumference - (validatedProgress / 100) * (circumference - gap);

  return (
    <div className={className}>
      <div className="relative" style={{ width: size }}>
        <svg
          width={size}
          height={size}
          viewBox={`0 0 ${size} ${size}`}
          version="1.1"
          xmlns="http://www.w3.org/2000/svg"
          aria-hidden="true"
        >
          <title>Kelengkapan data</title>
          <circle
            r={radius}
            cx={size / 2}
            cy={size / 2}
            fill="transparent"
            stroke="currentColor"
            strokeWidth={`${circleWidth}px`}
            strokeDasharray={circumference}
            strokeDashoffset={gap}
            strokeLinecap={rounded ? "round" : "butt"}
            className={cn(
              "duration-500 motion-reduce:duration-0",
              trackClassName,
            )}
            transform={`rotate(${90 + (gap / (2 * circumference)) * 360} ${size / 2} ${size / 2})`}
          />
          <circle
            r={radius}
            cx={size / 2}
            cy={size / 2}
            stroke="currentColor"
            className={cn(
              "duration-500 motion-reduce:duration-0",
              progressClassName,
            )}
            strokeWidth={`${progressWidth}px`}
            strokeLinecap={rounded ? "round" : "butt"}
            fill="transparent"
            strokeDasharray={circumference}
            strokeDashoffset={strokeDashoffsetProgress}
            transform={`rotate(${90 + (gap / (2 * circumference)) * 360} ${size / 2} ${size / 2})`}
          />
        </svg>
        {showValue ? (
          <div
            className="num absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2 whitespace-nowrap font-medium text-ink"
            style={{ fontSize: Math.max(10, Math.round(size / 5.4)) }}
          >
            {formatPercent(progress)}
          </div>
        ) : null}
        {children}
      </div>
    </div>
  );
}
