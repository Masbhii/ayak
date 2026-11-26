"use client";

import { MoveRight } from "lucide-react";
import type React from "react";

import { cn } from "@/lib/utils";

interface ArrowButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement> {
  text: string;
  textColor?: string;
  buttonOverlayColor?: string;
  borderColor?: string;
  iconColor?: string;
  className?: string;
}

export default function ArrowButton({
  text,
  textColor = "var(--accent)",
  buttonOverlayColor = "var(--accent)",
  borderColor = "var(--accent)",
  iconColor = "var(--accent-ink)",
  className,
  ...props
}: ArrowButtonProps) {
  return (
    <button
      type="button"
      style={{ borderColor }}
      {...props}
      className={cn(
        "group relative inline-flex items-center justify-center overflow-hidden rounded-[4px] border bg-surface px-5 py-2.5 text-sm font-medium transition-transform duration-200 ease-out focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:pointer-events-none disabled:opacity-50 motion-reduce:transition-none",
        className,
      )}
    >
      <span
        aria-hidden
        style={{ background: buttonOverlayColor }}
        className="absolute inset-0 flex h-full w-full -translate-x-full items-center justify-center duration-200 group-hover:translate-x-0 motion-reduce:hidden"
      >
        <MoveRight className="size-4" style={{ color: iconColor }} />
      </span>
      <span
        style={{ color: textColor }}
        className="relative flex items-center justify-center font-medium transition-transform duration-200 ease-in-out group-hover:translate-x-full motion-reduce:transition-none motion-reduce:group-hover:translate-x-0"
      >
        {text}
      </span>
    </button>
  );
}
