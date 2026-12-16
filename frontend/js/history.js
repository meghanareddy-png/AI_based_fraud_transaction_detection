(() => {
  const PAGE_SIZE = 10;
  let currentPage = 1;
  let searchTimer;

  function makeStatus(prediction) {
    const status = document.createElement("span");
    status.className = `status-pill ${prediction === 1 ? "is-fraud" : "is-safe"}`;
    status.textContent = prediction === 1 ? "Potentially fraudulent" : "Not flagged (class 0)";
    return status;
  }

  function makeDetailsButton(id) {
    const button = document.createElement("button");
    button.className = "text-button";
    button.type = "button";
    button.dataset.transactionId = String(id);
    button.textContent = "Details";
    return button;
  }

  function riskPill(category) {
    const pill = document.createElement("span");
    pill.className = `risk-pill risk-${String(category || "low").toLowerCase()}`;
    pill.textContent = `${category || "Low"} probability band`;
    return pill;
  }

  function renderRows(items) {
    const body = document.getElementById("history-rows");
    body.replaceChildren();
    if (!items.length) {
      const row = body.insertRow();
      const cell = row.insertCell();
      cell.colSpan = 7;
      cell.className = "table-message";
      cell.textContent = "No matching saved predictions. Make a prediction or adjust the filters.";
      return;
    }

    items.forEach((item) => {
      const row = body.insertRow();
      const idCell = row.insertCell();
      idCell.className = "transaction-id";
      idCell.textContent = `#${item.id}`;
      row.insertCell().textContent = FraudApp.formatDateTime(item.created_at);
      row.insertCell().textContent = FraudApp.formatAmount(item.amount);
      row.insertCell().append(makeStatus(item.prediction));
      row.insertCell().textContent = FraudApp.formatProbability(item.fraud_probability);
      row.insertCell().append(riskPill(item.risk_category));
      row.insertCell().append(makeDetailsButton(item.id));
    });
  }

  async function loadHistory() {
    const errorBanner = document.getElementById("history-error");
    errorBanner.hidden = true;
    const [sortBy, sortOrder] = document.getElementById("history-sort").value.split(":");
    const params = new URLSearchParams({
      page: String(currentPage),
      per_page: String(PAGE_SIZE),
      sort_by: sortBy,
      sort_order: sortOrder
    });
    const search = document.getElementById("history-search").value.trim();
    const prediction = document.getElementById("history-filter").value;
    if (search) params.set("q", search);
    if (prediction) params.set("prediction", prediction);
    const dateFrom = document.getElementById("history-date-from").value;
    const dateTo = document.getElementById("history-date-to").value;
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    if (dateFrom && dateTo && dateFrom > dateTo) {
      errorBanner.textContent = "The start date must not be after the end date.";
      errorBanner.hidden = false;
      return;
    }

    try {
      const result = await FraudApp.apiRequest(`/api/transactions?${params.toString()}`);
      renderRows(result.items);
      const { page, total_items: totalItems, total_pages: totalPages } = result.pagination;
      document.getElementById("history-page-info").textContent =
        totalItems ? `Page ${page} of ${totalPages} · ${totalItems.toLocaleString()} saved record(s)` : "No saved records";
      document.getElementById("history-previous").disabled = page <= 1 || totalItems === 0;
      document.getElementById("history-next").disabled = page >= totalPages || totalItems === 0;
    } catch (error) {
      errorBanner.textContent = error.message;
      errorBanner.hidden = false;
      renderRows([]);
      document.getElementById("history-page-info").textContent = "History could not be loaded.";
      document.getElementById("history-previous").disabled = true;
      document.getElementById("history-next").disabled = true;
    }
  }

  document.getElementById("history-refresh").addEventListener("click", loadHistory);
  document.getElementById("history-filter").addEventListener("change", () => {
    currentPage = 1;
    loadHistory();
  });
  document.getElementById("history-sort").addEventListener("change", () => {
    currentPage = 1;
    loadHistory();
  });
  document.getElementById("history-search").addEventListener("input", () => {
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => {
      currentPage = 1;
      loadHistory();
    }, 250);
  });
  document.getElementById("history-previous").addEventListener("click", () => {
    if (currentPage > 1) {
      currentPage -= 1;
      loadHistory();
    }
  });
  document.getElementById("history-next").addEventListener("click", () => {
    currentPage += 1;
    loadHistory();
  });
  document.getElementById("history-date-from").addEventListener("change", () => {
    currentPage = 1;
    loadHistory();
  });
  document.getElementById("history-date-to").addEventListener("change", () => {
    currentPage = 1;
    loadHistory();
  });
  document.getElementById("history-export").addEventListener("click", async () => {
    const params = new URLSearchParams();
    const search = document.getElementById("history-search").value.trim();
    const prediction = document.getElementById("history-filter").value;
    const dateFrom = document.getElementById("history-date-from").value;
    const dateTo = document.getElementById("history-date-to").value;
    if (search) params.set("q", search);
    if (prediction) params.set("prediction", prediction);
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    if (dateFrom && dateTo && dateFrom > dateTo) {
      FraudApp.showToast("The start date must not be after the end date.", "error");
      return;
    }
    try {
      await FraudAuth.download(
        `/api/transactions/export.csv?${params}`,
        "fraudlens-history.csv"
      );
      FraudApp.showToast("Filtered transaction history exported.", "success");
    } catch (error) {
      FraudApp.showToast(error.message, "error");
    }
  });
  document.getElementById("history-rows").addEventListener("click", async (event) => {
    const button = event.target.closest("[data-transaction-id]");
    if (!button) return;
    try {
      const { transaction } = await FraudApp.apiRequest(
        `/api/transactions/${button.dataset.transactionId}`
      );
      const dialog = document.getElementById("transaction-detail-dialog");
      const content = document.getElementById("transaction-detail-content");
      const fields = [
        ["Transaction ID", `#${transaction.id}`],
        ["Created", FraudApp.formatDateTime(transaction.created_at)],
        ["Transaction time", String(transaction.transaction_time)],
        ["Amount", FraudApp.formatAmount(transaction.amount)],
        ["Model class", transaction.prediction === 1 ? "Potentially fraudulent" : "Not flagged"],
        ["Fraud probability", FraudApp.formatProbability(transaction.fraud_probability)],
        ["Probability band", `${transaction.risk_category} (descriptive band, not the model threshold)`]
      ];
      const list = document.createElement("dl");
      list.className = "detail-list";
      fields.forEach(([label, value]) => {
        const term = document.createElement("dt");
        term.textContent = label;
        const description = document.createElement("dd");
        description.textContent = value;
        list.append(term, description);
      });
      content.replaceChildren(list);
      dialog.showModal();
    } catch (error) {
      FraudApp.showToast(error.message, "error");
    }
  });
  document.getElementById("detail-close").addEventListener("click", () => {
    document.getElementById("transaction-detail-dialog").close();
  });
  window.addEventListener("app:viewchange", (event) => {
    if (event.detail.view === "history") loadHistory();
  });
  window.addEventListener("fraud:prediction-saved", () => {
    if (!document.getElementById("history-view").hidden) {
      currentPage = 1;
      loadHistory();
    }
  });
})();
