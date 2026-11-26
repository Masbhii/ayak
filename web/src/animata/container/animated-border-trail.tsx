import { cn } from "@/lib/utils";

import "./animated-border-trail.css";

interface AnimatedTrailProps extends React.HTMLAttributes<HTMLDivElement> {
  duration?: string;
  contentClassName?: string;
  trailColor?: string;
  trailSize?: "sm" | "md" | "lg";
  active?: boolean;
}

const sizes = {
  sm: 5,
  md: 10,
  lg: 20,
};

export default function AnimatedBorderTrail({
  children,
  className,
  duration = "4s",
  trailColor = "var(--accent)",
  trailSize = "md",
  active = false,
  contentClassName,
  ...props
}: AnimatedTrailProps) {
  return (
    <div
      {...props}
      className={cn(
        "relative overflow-hidden rounded-[6px] bg-rule p-px",
        className,
      )}
    >
      {active ? (
        <div
          aria-hidden
          className="absolute inset-0 h-full w-full motion-reduce:hidden"
          style={{
            animation: `border-trail ${duration} linear infinite`,
            background: `conic-gradient(from var(--border-trail-angle) at 50% 50%, transparent ${100 - sizes[trailSize]}%, ${trailColor})`,
          }}
        />
      ) : null}
      <div
        className={cn(
          "relative h-full w-full overflow-hidden rounded-[5px] bg-surface",
          contentClassName,
        )}
      >
        {children}
      </div>
    </div>
  );
}
