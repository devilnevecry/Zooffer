import type { Metadata } from "next";
import { CommunityDirectory } from "@/components/community-directory";

export const metadata: Metadata = {
  title: "Видео",
  description: "Публикации видеосообщества Zooffer.",
  alternates: { canonical: "/video" },
};

export default function DirectoryPage() {
  return (
    <CommunityDirectory
      title="Видео"
      lead="Публикации видеосообщества Zooffer."
      path="/video"
      sections={[{ kind: "video", heading: "Публикации", empty: "Пока нет видео" }]}
      note="Сейчас доступен каталог публикаций; воспроизведение видео пока не подключено."
    />
  );
}
