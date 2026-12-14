import Link from "next/link";

export function Wordmark({ compact = false }: { compact?: boolean }) {
  return (
    <Link href="/" className="wordmark" aria-label="Zooffer — на главную">
      <span className="wordmark-mark" aria-hidden="true">
        <svg width="21" height="21" viewBox="0 0 64 64" aria-hidden="true">
          <path fill="#00539c" d="M30 56C16 47 6 38 6 26L9 6l21 13Z" />
          <path fill="#3c86c8" d="M34 19c6-6 9-11 15-11s9 8 9 18c0 12-10 21-24 30Z" />
        </svg>
      </span>
      {!compact && <span>zooffer</span>}
    </Link>
  );
}
