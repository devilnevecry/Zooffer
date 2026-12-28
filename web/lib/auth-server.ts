import { headers } from "next/headers";
import { redirect } from "next/navigation";

import { accountCompletionPath, needsAccountCompletion, safeNext } from "./navigation";
import { getMe } from "./api";
import type { MeResponse } from "./types";

export async function requireMe(nextPath = "/account"): Promise<MeResponse> {
  const requestPath = safeNext((await headers()).get("x-zooffer-request-path"), nextPath);
  const me = await getMe();
  if (!me) {
    redirect(`/login?next=${encodeURIComponent(requestPath)}`);
  }
  if (needsAccountCompletion(me.user)) redirect(accountCompletionPath(requestPath));
  return me;
}
