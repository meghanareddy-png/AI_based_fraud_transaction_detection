(() => {
  const storageKey = "fraudlens-theme";
  const savedTheme = window.localStorage.getItem(storageKey);

  function updateThemeButtons(isDark) {
    document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
      button.setAttribute("aria-pressed", String(isDark));
      button.setAttribute(
        "aria-label",
        isDark ? "Switch to light theme" : "Switch to dark theme"
      );
    });
  }

  function applyTheme(theme) {
    const isDark = theme === "dark";
    if (isDark) {
      document.documentElement.dataset.theme = "dark";
    } else {
      delete document.documentElement.dataset.theme;
    }
    window.localStorage.setItem(storageKey, isDark ? "dark" : "light");
    updateThemeButtons(isDark);
  }

  applyTheme(savedTheme === "dark" ? "dark" : "light");

  document.addEventListener("DOMContentLoaded", () => {
    updateThemeButtons(document.documentElement.dataset.theme === "dark");
    document.querySelectorAll("[data-theme-toggle]").forEach((button) => {
      button.addEventListener("click", () => {
        const nextTheme =
          document.documentElement.dataset.theme === "dark" ? "light" : "dark";
        applyTheme(nextTheme);
      });
    });
  });
})();
