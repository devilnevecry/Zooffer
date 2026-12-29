import Link from "next/link";
import { BrandMark } from "./brand-mark";

export function Wordmark({ compact = false }: { compact?: boolean }) {
  return (
    <Link href="/" className="wordmark" aria-label="Zooffer — на главную">
      <span className="wordmark-mark" aria-hidden="true">
        <BrandMark width="25" height="25" />
      </span>
      {!compact && (
        <span>
          zooffer<span className="wordmark-dot">.</span>
        </span>
      )}
    </Link>
  );
}
