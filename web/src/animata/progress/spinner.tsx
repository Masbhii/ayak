import { cn } from "@/lib/utils";

interface SpinnerProps {
  className?: string;
  outerSize?: string;
  childSize?: string;
}

export default function Spinner({
  className,
  outerSize,
  childSize,
}: SpinnerProps) {
  return (
    <output
      aria-label="Memuat"
      className={cn(
        "flex h-6 w-6 animate-spin items-center justify-center rounded-full bg-linear-to-bl from-accent to-rule p-0.5 motion-reduce:animate-none",
        className,
        outerSize,
      )}
    >
      <div className={cn("h-4 w-4 rounded-full bg-paper", childSize)} />
    </output>
  );
}
