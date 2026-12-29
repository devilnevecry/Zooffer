import { hasWebviewProxy, onEvent, postEvent } from "@tma.js/bridge";
export const initData = new URLSearchParams(window.location.hash.slice(1)).get("tgWebAppData");
if (initData) {
  history.replaceState(history.state, "", location.pathname + location.search);
}
export function connectTelegram(back: boolean, go: () => void) {
  if (!initData && !hasWebviewProxy()) return;
  const root = document.documentElement;
  const cleanups = [
    onEvent("back_button_pressed", go),
    onEvent("theme_changed", ({ theme_params }) => {
      if (localStorage.getItem("zooffer-theme") && localStorage.getItem("zooffer-theme") !== "system")
        return;
      const hex = theme_params.bg_color?.slice(1);
      if (hex?.length === 6)
        root.dataset.theme = Number.parseInt(hex.slice(0, 2), 16) < 128 ? "dark" : "light";
    }),
    onEvent("content_safe_area_changed", ({ top, bottom, left, right }) => {
      for (const [edge, value] of Object.entries({ top, bottom, left, right })) {
        root.style.setProperty(`--tg-${edge}`, `${Math.max(0, Math.min(120, value))}px`);
      }
    }),
  ];
  try {
    postEvent("web_app_ready");
    postEvent("web_app_setup_back_button", { is_visible: back });
    postEvent("web_app_request_content_safe_area");
  } catch {
    /* A browser deep link may have launch data but no native bridge. */
  }
  return () => {
    for (const stop of cleanups) stop();
  };
}
