(() => {
  const errorBox = document.getElementById("auth-error");

  function showError(message) {
    errorBox.textContent = message;
    errorBox.hidden = false;
  }

  function setLoading(button, loading) {
    button.disabled = loading;
    button.setAttribute("aria-busy", String(loading));
    button.querySelector(".loading-spinner").hidden = !loading;
    button.querySelector(".button-label").textContent = loading
      ? "Please wait…"
      : button.form.id === "login-form" ? "Sign in" : "Create account";
  }

  document.querySelectorAll("[data-toggle-password]").forEach((button) => {
    button.addEventListener("click", () => {
      const input = document.getElementById(button.dataset.togglePassword);
      const visible = input.type === "password";
      input.type = visible ? "text" : "password";
      button.textContent = visible ? "Hide" : "Show";
      button.setAttribute("aria-label", visible ? "Hide password" : "Show password");
    });
  });

  const forgotDialog = document.getElementById("forgot-dialog");
  document.getElementById("forgot-password")?.addEventListener("click", () => {
    forgotDialog.showModal();
  });
  document.getElementById("forgot-close")?.addEventListener("click", () => {
    forgotDialog.close();
  });

  const loginForm = document.getElementById("login-form");
  if (loginForm) {
    const reason = new URLSearchParams(window.location.search).get("reason");
    if (reason === "expired") showError("Your session has expired. Please sign in again.");
    loginForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      errorBox.hidden = true;
      if (!loginForm.reportValidity()) return;
      const button = loginForm.querySelector('button[type="submit"]');
      setLoading(button, true);
      try {
        await FraudAuth.request("/auth/login", {
          method: "POST",
          body: JSON.stringify({
            email: loginForm.elements.email.value.trim(),
            password: loginForm.elements.password.value,
            remember: loginForm.elements.remember.checked
          })
        });
        await FraudAuth.refreshCsrf();
        window.location.replace("index.html#dashboard");
      } catch (error) {
        showError(error.message);
      } finally {
        setLoading(button, false);
      }
    });
  }

  const registerForm = document.getElementById("register-form");
  if (registerForm) {
    const password = registerForm.elements.password;
    const confirmation = registerForm.elements.confirm_password;
    const strengthMeter = document.getElementById("strength-meter");
    const strengthLabel = document.getElementById("strength-label");
    password.addEventListener("input", () => {
      const value = password.value;
      const checks = [
        value.length >= 12,
        /[a-z]/.test(value) && /[A-Z]/.test(value),
        /\d/.test(value),
        /[^A-Za-z0-9]/.test(value)
      ];
      const score = checks.filter(Boolean).length;
      strengthMeter.dataset.strength = String(score);
      strengthLabel.textContent = value.length < 12
        ? "Use at least 12 characters."
        : ["", "Weak", "Fair", "Good", "Strong"][score];
    });

    registerForm.addEventListener("submit", async (event) => {
      event.preventDefault();
      errorBox.hidden = true;
      if (password.value !== confirmation.value) {
        showError("The password confirmation does not match.");
        confirmation.focus();
        return;
      }
      if (!registerForm.reportValidity()) return;
      const button = registerForm.querySelector('button[type="submit"]');
      setLoading(button, true);
      try {
        const result = await FraudAuth.request("/auth/register", {
          method: "POST",
          body: JSON.stringify({
            full_name: registerForm.elements.full_name.value.trim(),
            email: registerForm.elements.email.value.trim(),
            password: password.value
          })
        });
        window.location.replace(
          `login.html?registered=${encodeURIComponent(result.message)}`
        );
      } catch (error) {
        showError(error.message);
      } finally {
        setLoading(button, false);
      }
    });
  }

  if (window.location.pathname.endsWith("/login.html")) {
    const registered = new URLSearchParams(window.location.search).get("registered");
    if (registered) {
      const notice = document.createElement("div");
      notice.className = "auth-success";
      notice.setAttribute("role", "status");
      notice.textContent = registered;
      errorBox.before(notice);
    }
  }
})();
