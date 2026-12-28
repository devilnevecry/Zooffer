export function safeNext(value: string | null | undefined, fallback = "/account"): string {
  if (
    !value ||
    !value.startsWith("/") ||
    value.startsWith("//") ||
    /[\\\u0000-\u001f\u007f]/.test(value)
  )
    return fallback;
  try {
    const parsed = new URL(value, "https://zooffer.invalid");
    if (parsed.origin !== "https://zooffer.invalid") return fallback;
    const decodedPath = decodeURIComponent(parsed.pathname);
    if (decodedPath.startsWith("//") || /[\\\u0000-\u001f\u007f]/.test(decodedPath))
      return fallback;
    if (["/complete-account", "/login", "/register"].includes(decodedPath.replace(/\/$/, "")))
      return fallback;
    return `${parsed.pathname}${parsed.search}${parsed.hash}`;
  } catch {
    return fallback;
  }
}

export function needsAccountCompletion(user: {
  onboarding_completed: boolean;
  mfa_enabled: boolean;
  mfa_required?: boolean;
}): boolean {
  return user.mfa_required === true || !user.onboarding_completed;
}

export function accountCompletionPath(next: string): string {
  return `/complete-account?next=${encodeURIComponent(safeNext(next))}`;
}
