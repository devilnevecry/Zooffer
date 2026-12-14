import Link from "next/link";

export function Wordmark({ compact = false }: { compact?: boolean }) {
  return (
    <Link href="/" className="wordmark" aria-label="Zooffer — на главную">
      <span className="wordmark-mark" aria-hidden="true">
        <svg width="21" height="21" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <g fill="currentColor">
            <ellipse cx="12" cy="16.5" rx="4.4" ry="3.4" />
            <ellipse cx="6.2" cy="12" rx="1.6" ry="2.3" transform="rotate(-18 6.2 12)" />
            <ellipse cx="9.3" cy="9.2" rx="1.7" ry="2.4" transform="rotate(-6 9.3 9.2)" />
            <ellipse cx="13.2" cy="8.4" rx="1.7" ry="2.4" transform="rotate(6 13.2 8.4)" />
            <ellipse cx="16.8" cy="9.8" rx="1.6" ry="2.3" transform="rotate(18 16.8 9.8)" />
          </g>
        </svg>
      </span>
      {!compact && <span>zooffer</span>}
    </Link>
  );
}
