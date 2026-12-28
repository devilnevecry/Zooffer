"use client";

import { useEffect } from "react";

function currentTheme(): "light" | "dark" {
  try {
    const stored = localStorage.getItem("zooffer-theme");
    if (stored === "light" || stored === "dark") return stored;
  } catch {
    // Respect the system even when storage is unavailable.
  }
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

export function ThemeToggle() {
  useEffect(() => {
    const apply = () => {
      document.documentElement.dataset.theme = currentTheme();
    };
    apply();
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    media.addEventListener("change", apply);
    window.addEventListener("storage", apply);
    return () => {
      media.removeEventListener("change", apply);
      window.removeEventListener("storage", apply);
    };
  }, []);

  const toggle = () => {
    const existing = document.documentElement.dataset.theme ?? currentTheme();
    const next = existing === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    try {
      localStorage.setItem("zooffer-theme", next);
    } catch {
      // The theme remains active for this page.
    }
  };

  return (
    <button type="button" onClick={toggle} aria-label="Переключить тему" className="theme-toggle">
      <span className="theme-moon" aria-hidden="true">
        ☾
      </span>
      <span className="theme-sun" aria-hidden="true">
        ☀
      </span>
    </button>
  );
}
