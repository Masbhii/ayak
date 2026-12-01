interface AyakLogoProps {
  size?: number;
  className?: string;
}

/**
 * Geometric monochrome cube-frame monogram for Ayak (ledger frame + architectural 'A' + sieve bar).
 * Uses theme tokens so it stays crisp in both light and dark modes.
 */
export function AyakLogo({ size = 28, className = "" }: AyakLogoProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      aria-hidden="true"
      className={className}
    >
      <rect
        x="2"
        y="2"
        width="28"
        height="28"
        rx="6"
        className="fill-surface stroke-ink"
        strokeWidth="2.2"
      />
      <path
        d="M16 7.5L9.5 23.5H12.7L14.2 19.6H17.8L19.3 23.5H22.5L16 7.5Z"
        className="fill-ink"
      />
      <path d="M15 17.2L16 14.3L17 17.2H15Z" className="fill-surface" />
      <line
        x1="8.5"
        y1="21.5"
        x2="23.5"
        y2="21.5"
        className="stroke-accent"
        strokeWidth="1.6"
        strokeLinecap="round"
      />
    </svg>
  );
}
