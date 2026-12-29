import type { SVGProps } from "react";

/** Two different ears, one conversation. The tail of the bubble is also a collar. */
export function BrandMark(props: SVGProps<SVGSVGElement>) {
  return (
    <svg viewBox="0 0 64 64" fill="none" aria-hidden="true" {...props}>
      <path
        d="M12 30V12Q12 8 16 11L27 20Q33 18 39 20L47 10Q50 7 52 12L55 29C57 45 45 55 31 55H26L15 60L17 49Q8 43 12 30Z"
        fill="currentColor"
      />
      <circle cx="25" cy="33" r="2.8" fill="var(--mark-cutout, #244c3c)" />
      <circle cx="43" cy="33" r="2.8" fill="var(--mark-cutout, #244c3c)" />
      <path
        d="M30 41Q34 45 38 41"
        stroke="var(--mark-cutout, #244c3c)"
        strokeWidth="2.8"
        strokeLinecap="round"
      />
    </svg>
  );
}
