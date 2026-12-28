import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { AccountCompletion } from "@/components/account-completion";
import { getMe } from "@/lib/api";
import { needsAccountCompletion, safeNext } from "@/lib/navigation";
export const metadata: Metadata = {
  title: "Настройка аккаунта",
  robots: { index: false, follow: false },
};
export default async function CompleteAccountPage({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const params = await searchParams;
  const next = safeNext(typeof params.next === "string" ? params.next : null);
  const me = await getMe();
  if (!me) redirect(`/login?next=${encodeURIComponent(next)}`);
  if (!needsAccountCompletion(me.user)) redirect(next);
  return (
    <div className="page completion-page">
      <AccountCompletion next={next} />
    </div>
  );
}
