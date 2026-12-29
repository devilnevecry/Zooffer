import createClient from "openapi-fetch";
import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import type { paths } from "./api";
import "./styles.css";

const client = createClient<paths>();
function Setup() {
  const [registration, set] = useState<boolean | null>(null);
  const en = document.documentElement.lang === "en";
  useEffect(() => {
    void client
      .GET("/api/v1/reference")
      .then(({ data }) => set(data?.registration ?? false))
      .catch(() => set(false));
  }, []);
  return (
    <main>
      <a href={en ? "/?lang=en" : "/"}>Zooffer</a>
      <h1>{en ? "Sign in" : "Вход"}</h1>
      <p role="status">
        {registration === null ? "…" : en ? "Account access is not open yet." : "Вход пока не открыт."}
      </p>
    </main>
  );
}
const root = document.getElementById("root");
if (root) createRoot(root).render(<Setup />);
