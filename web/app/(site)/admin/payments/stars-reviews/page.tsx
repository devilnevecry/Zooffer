import type { Metadata } from "next";
import Link from "next/link";
import { requireMe } from "@/lib/auth-server";
import { serverFetch } from "@/lib/api";
import { StarsReviewBoard, type StarsReviewList } from "@/components/admin/stars-review-board";

export const metadata: Metadata = {
  title: "Сверка Stars",
  robots: { index: false, follow: false },
};
export default async function StarsReviewPage() {
  const { user } = await requireMe("/admin/payments/stars-reviews");
  if (!["admin", "superadmin"].includes(user.role) || !user.mfa_verified)
    return (
      <div className="empty-state">
        <h1>Нет доступа к сверке Stars</h1>
        <p>Раздел доступен администраторам с подтверждённой двухфакторной аутентификацией.</p>
        <Link href="/admin" className="btn btn-secondary">
          К панели управления
        </Link>
      </div>
    );
  const data = await serverFetch<StarsReviewList>(
    "/api/v1/admin/stars-reviews?status=open&limit=100",
  );
  return (
    <>
      <div className="account-head">
        <div>
          <span className="eyebrow">Биллинг</span>
          <h1>Сверка Stars</h1>
          <p className="muted">Проверка неподтверждённых и несопоставленных событий.</p>
        </div>
        <Link href="/admin/payments" className="btn btn-secondary btn-sm">
          К платежам
        </Link>
      </div>
      <StarsReviewBoard initial={data} />
    </>
  );
}
