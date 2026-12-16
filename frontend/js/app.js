(() => {
  function formatAmount(value) {
    return new Intl.NumberFormat(undefined, {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2
    }).format(Number(value));
  }

  function formatProbability(value) {
    return `${(Number(value) * 100).toFixed(1)}%`;
  }

  function formatDateTime(value) {
    if (!value) return "—";
    const normalized = value.includes("T") ? value : `${value.replace(" ", "T")}Z`;
    const date = new Date(normalized);
    if (Number.isNaN(date.getTime())) return value;
    return new Intl.DateTimeFormat(undefined, {
      dateStyle: "medium",
      timeStyle: "short"
    }).format(date);
  }

  function showToast(message, type = "info") {
    const region = document.getElementById("toast-region");
    if (!region) return;
    const toast = document.createElement("div");
    toast.className = `toast${type === "error" ? " is-error" : ""}${type === "success" ? " is-success" : ""}`;
    toast.setAttribute("role", type === "error" ? "alert" : "status");
    toast.textContent = message;
    region.append(toast);
    window.setTimeout(() => toast.remove(), 4500);
  }

  function setButtonLoading(button, loading, loadingLabel) {
    const label = button.querySelector(".button-label");
    const spinner = button.querySelector(".loading-spinner");
    if (!label || !spinner) return;
    if (loading) {
      button.dataset.originalLabel = label.textContent;
      label.textContent = loadingLabel || "Working…";
      spinner.hidden = false;
      button.disabled = true;
      button.setAttribute("aria-busy", "true");
    } else {
      label.textContent = button.dataset.originalLabel || label.textContent;
      spinner.hidden = true;
      button.disabled = false;
      button.removeAttribute("aria-busy");
    }
  }

  function navigateTo(viewName) {
    const validViews = new Set([
      "dashboard",
      "prediction",
      "history",
      "monitoring",
      "evaluation"
    ]);
    const view = validViews.has(viewName) ? viewName : "dashboard";
    document.querySelectorAll(".page-view").forEach((section) => {
      section.hidden = section.id !== `${view}-view`;
    });
    document.querySelectorAll("[data-view]").forEach((link) => {
      const active = link.dataset.view === view;
      link.classList.toggle("is-active", active);
      if (active && link.matches(".nav-link")) {
        link.setAttribute("aria-current", "page");
      } else {
        link.removeAttribute("aria-current");
      }
    });

    const titles = {
      dashboard: "Dashboard overview",
      prediction: "Predict a transaction",
      history: "Transaction history",
      monitoring: "Fraud monitoring",
      evaluation: "Model evaluation"
    };
    document.getElementById("page-title").textContent = titles[view];
    document.body.classList.remove("sidebar-open");
    const menuButton = document.getElementById("mobile-menu");
    menuButton.setAttribute("aria-expanded", "false");
    window.history.replaceState(null, "", `#${view}`);
    window.dispatchEvent(new CustomEvent("app:viewchange", { detail: { view } }));
  }

  async function initializeShell() {
    const authenticated = await FraudAuth.initializeProtectedPage();
    if (!authenticated) {
      if (document.getElementById("app-shell").hidden) return;
      showToast("The API is unavailable. Dashboard data will load when it reconnects.", "error");
    }

    const signedInUser = window.FraudAuthUser;
    if (signedInUser) {
      document.getElementById("signed-in-user").textContent =
        `Signed in as ${signedInUser.full_name}`;
    }

    document.querySelectorAll("[data-view]").forEach((link) => {
      link.addEventListener("click", (event) => {
        event.preventDefault();
        navigateTo(link.dataset.view);
      });
    });

    const menuButton = document.getElementById("mobile-menu");
    menuButton.addEventListener("click", () => {
      const opened = document.body.classList.toggle("sidebar-open");
      menuButton.setAttribute("aria-expanded", String(opened));
    });

    document.getElementById("logout-button").addEventListener("click", async () => {
      const confirmed = window.confirm("Sign out of FraudLens?");
      if (!confirmed) return;
      try {
        await FraudAuth.request("/auth/logout", { method: "POST" });
        window.location.replace("login.html");
      } catch (error) {
        showToast(error.message, "error");
      }
    });

    navigateTo(window.location.hash.slice(1));
  }

  window.FraudApp = {
    apiRequest: FraudAuth.request,
    formatAmount,
    formatDateTime,
    formatProbability,
    setButtonLoading,
    showToast
  };

  window.addEventListener("DOMContentLoaded", initializeShell, { once: true });
})();
