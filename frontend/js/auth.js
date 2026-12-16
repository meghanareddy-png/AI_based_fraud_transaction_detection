(() => {
  const apiBaseMeta = document.querySelector('meta[name="fraud-api-base-url"]');
  const localFrontendPorts = new Set(["3000", "5173", "5500"]);
  const isLocalFrontend = ["localhost", "127.0.0.1"].includes(window.location.hostname)
    && localFrontendPorts.has(window.location.port);
  const apiBase = (
    apiBaseMeta.content.trim()
    || (isLocalFrontend
      ? `${window.location.protocol}//${window.location.hostname}:5000`
      : "")
  ).replace(/\/$/, "");
  let csrfToken = "";
  let lastPrediction = null;

  async function refreshCsrf() {
    const response = await fetch(`${apiBase}/auth/csrf`, {
      credentials: "include",
      cache: "no-store"
    });
    const body = await response.json();
    if (!response.ok || !body.csrf_token) {
      throw new Error(body.error || "Could not start a secure session.");
    }
    csrfToken = body.csrf_token;
    return csrfToken;
  }

  async function request(path, options = {}) {
    const method = (options.method || "GET").toUpperCase();
    const headers = new Headers(options.headers || {});
    if (options.body && !headers.has("Content-Type")) {
      headers.set("Content-Type", "application/json");
    }
    if (!["GET", "HEAD", "OPTIONS"].includes(method)) {
      if (!csrfToken) await refreshCsrf();
      headers.set("X-CSRFToken", csrfToken);
    }

    let response;
    try {
      response = await fetch(`${apiBase}${path}`, {
        ...options,
        method,
        headers,
        credentials: "include"
      });
    } catch {
      throw new Error("Cannot reach the FraudLens server. Check your connection and try again.");
    }

    let body;
    try {
      body = await response.json();
    } catch {
      throw new Error(`The API returned an unreadable response (HTTP ${response.status}).`);
    }
    if (!response.ok || body.success === false) {
      if (response.status === 401 && !window.location.pathname.endsWith("/login.html")) {
        window.location.replace("login.html?reason=expired");
      }
      throw new Error(body.error || `The API request failed (HTTP ${response.status}).`);
    }
    return body;
  }

  async function download(path, fallbackName) {
    let response;
    try {
      response = await fetch(`${apiBase}${path}`, {
        credentials: "include",
        cache: "no-store"
      });
    } catch {
      throw new Error("Cannot reach the FraudLens server. Check your connection and try again.");
    }
    if (!response.ok) {
      let error = `The API request failed (HTTP ${response.status}).`;
      try {
        const body = await response.json();
        error = body.error || error;
      } catch {
        // Keep the generic HTTP message for non-JSON download errors.
      }
      if (response.status === 401) window.location.replace("login.html?reason=expired");
      throw new Error(error);
    }
    const blob = await response.blob();
    const disposition = response.headers.get("content-disposition") || "";
    const match = disposition.match(/filename="?([^";]+)"?/i);
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = match ? match[1] : fallbackName;
    link.click();
    URL.revokeObjectURL(link.href);
  }

  async function getBlob(path) {
    let response;
    try {
      response = await fetch(`${apiBase}${path}`, {
        credentials: "include",
        cache: "no-store"
      });
    } catch {
      throw new Error("Cannot reach the FraudLens server. Check your connection and try again.");
    }
    if (!response.ok) {
      let error = `The API request failed (HTTP ${response.status}).`;
      try {
        error = (await response.json()).error || error;
      } catch {
        // Keep the generic HTTP message for non-JSON responses.
      }
      if (response.status === 401) window.location.replace("login.html?reason=expired");
      throw new Error(error);
    }
    return response.blob();
  }

  async function initializeProtectedPage() {
    const shell = document.getElementById("app-shell");
    try {
      await refreshCsrf();
      const session = await request("/auth/session");
      if (!session.authenticated) {
        window.location.replace("login.html");
        return false;
      }
      window.FraudAuthUser = session.user;
      shell.hidden = false;
      return true;
    } catch (error) {
      shell.hidden = false;
      window.dispatchEvent(new CustomEvent("fraud:api-unavailable", {
        detail: { message: error.message }
      }));
      return false;
    }
  }

  window.FraudAuth = {
    request,
    download,
    getBlob,
    refreshCsrf,
    initializeProtectedPage,
    setLastPrediction(transaction) {
      lastPrediction = transaction ? { ...transaction } : null;
    },
    getLastPrediction() {
      return lastPrediction ? { ...lastPrediction } : null;
    }
  };
})();
