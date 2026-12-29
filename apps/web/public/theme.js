(() => {
  const root = document.documentElement;
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  function sync() {
    let theme = "system";
    try { theme = localStorage.getItem("zooffer-theme") || theme; } catch {}
    root.dataset.theme = theme === "system" ? (media.matches ? "dark" : "light") : theme;
  }
  sync();
  media.addEventListener("change", sync);
  window.addEventListener("storage", sync);
  window.addEventListener("zooffer-theme", sync);
})();
