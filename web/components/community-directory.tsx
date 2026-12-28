import Link from "next/link";
import { ReportButton, type ReportTarget } from "./report-button";
import { ArrowIcon, PawIcon, ShieldIcon } from "./icons";
import { getDirectory, type DirectoryKind } from "@/lib/community";

const reportKinds: Record<DirectoryKind, ReportTarget> = {
  lost: "lost",
  places: "place",
  services: "service",
  shops: "shop",
  products: "product",
  organizations: "organization",
  channels: "channel",
  stories: "story",
  qa: "question",
  events: "event",
  video: "video",
};

type Props = {
  title: string;
  lead: string;
  path: string;
  sections: { kind: DirectoryKind; heading: string; empty: string }[];
  note?: string;
};
export async function CommunityDirectory({ title, lead, path, sections, note }: Props) {
  const results = await Promise.all(sections.map(({ kind }) => getDirectory(kind)));
  return (
    <div className="page page-tight community-page">
      <div className="container">
        <nav className="community-breadcrumb" aria-label="Хлебные крошки">
          <Link href="/">Главная</Link>
          <span aria-hidden="true">/</span>
          <Link href="/community">Сообщество</Link>
          <span aria-hidden="true">/</span>
          <span aria-current="page">{title}</span>
        </nav>
        <div className="community-heading">
          <div>
            <span className="eyebrow">Zooffer · Сообщество</span>
            <h1>{title}</h1>
            <p className="lead">{lead}</p>
          </div>
          <span className="community-mark" aria-hidden="true">
            <PawIcon width={82} height={82} />
          </span>
        </div>
        {note && (
          <aside className="community-note">
            <ShieldIcon width={22} height={22} />
            <p>{note}</p>
          </aside>
        )}
        {sections.map(({ kind, heading, empty }, index) => {
          const { items, failed } = results[index];
          return (
            <section className="community-block" key={kind} aria-labelledby={`community-${kind}`}>
              <div className="community-block-heading">
                <h2 id={`community-${kind}`}>{heading}</h2>
                {!failed && <span>{items.length} в каталоге</span>}
              </div>
              {failed ? (
                <div className="community-empty" role="status">
                  <h3>Раздел временно недоступен</h3>
                  <p>Не удалось получить данные. Попробуйте обновить страницу позже.</p>
                  <a className="btn btn-secondary btn-sm" href={path}>
                    Обновить страницу <ArrowIcon width={16} height={16} />
                  </a>
                </div>
              ) : !items.length ? (
                <div className="community-empty">
                  <PawIcon width={32} height={32} aria-hidden="true" />
                  <h3>{empty}</h3>
                  <p>Проверяйте раздел позже: новые записи появятся здесь после публикации.</p>
                  <Link href="/community" className="btn btn-secondary btn-sm">
                    Другие разделы <ArrowIcon width={16} height={16} />
                  </Link>
                </div>
              ) : (
                <ul className="community-grid">
                  {items.map((item) => (
                    <li key={item.id} className="community-card">
                      <div className="community-card-meta">
                        {item.label && (
                          <span className={`community-tag${item.attention ? " attention" : ""}`}>
                            {item.label}
                          </span>
                        )}
                        {item.verified && (
                          <span className="community-tag verified">
                            <ShieldIcon width={15} height={15} /> Отметка проверки
                          </span>
                        )}
                      </div>
                      <h3>{item.title}</h3>
                      {item.description && (
                        <p className="community-description">{item.description}</p>
                      )}
                      {!!item.details.length && (
                        <ul className="community-facts">
                          {item.details.map((fact, i) => (
                            <li key={i}>{fact}</li>
                          ))}
                        </ul>
                      )}
                      <div className="community-card-actions">
                        <ReportButton targetType={reportKinds[kind]} targetId={item.id} />
                      </div>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          );
        })}
      </div>
    </div>
  );
}
