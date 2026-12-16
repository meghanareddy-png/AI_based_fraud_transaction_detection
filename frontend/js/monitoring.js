(() => {
  const PAGE_SIZE = 10;
  let page = 1;
  let searchTimer;

  function makeRiskPill(category) {
    const pill = document.createElement("span");
    pill.className = `risk-pill risk-${String(category || "low").toLowerCase()}`;
    pill.textContent = category || "Low";
    return pill;
  }

  function render(items) {
    const body = document.getElementById("monitor-rows");
    body.replaceChildren();
    if (!items.length) {
      const row = body.insertRow();
      const cell = row.insertCell();
      cell.colSpan = 6;
      cell.className = "table-message";
      cell.textContent = "No potentially fraudulent predictions match these filters.";
      return;
    }
    items.forEach((item, index) => {
      const row = body.insertRow();
      row.className = "monitor-row";
      row.style.setProperty("--row-index", String(index));
      row.insertCell().textContent = `#${item.id}`;
      row.insertCell().textContent = FraudApp.formatDateTime(item.created_at);
      row.insertCell().textContent = FraudApp.formatAmount(item.amount);
      const probability = row.insertCell();
      probability.className = "fraud-probability-cell";
      probability.textContent = FraudApp.formatProbability(item.fraud_probability);
      row.insertCell().append(makeRiskPill(item.risk_category));
      const details = document.createElement("button");
      details.type = "button";
      details.className = "text-button";
      details.dataset.transactionId = String(item.id);
      details.textContent = "Review";
      row.insertCell().append(details);
    });
  }

  async function loadMonitoring() {
    const errorBanner = document.getElementById("monitor-error");
    errorBanner.hidden = true;
    const sort = document.getElementById("monitor-sort").value.split(":");
    const params = new URLSearchParams({
      page: String(page),
      per_page: String(PAGE_SIZE),
      prediction: "1",
      sort_by: sort[0],
      sort_order: sort[1]
    });
    const search = document.getElementById("monitor-search").value.trim();
    const dateFrom = document.getElementById("monitor-date-from").value;
    const dateTo = document.getElementById("monitor-date-to").value;
    if (search) params.set("q", search);
    if (dateFrom) params.set("date_from", dateFrom);
    if (dateTo) params.set("date_to", dateTo);
    if (dateFrom && dateTo && dateFrom > dateTo) {
      errorBanner.textContent = "The start date must not be after the end date.";
      errorBanner.hidden = false;
      return;
    }

    try {
      const result = await FraudApp.apiRequest(`/api/transactions?${params}`);
      render(result.items);
      const { total_items: total, total_pages: pages } = result.pagination;
      document.getElementById("monitor-page-info").textContent =
        total ? `Page ${page} of ${pages} · ${total} flagged record(s)` : "No flagged records";
      document.getElementById("monitor-previous").disabled = page <= 1 || total === 0;
      document.getElementById("monitor-next").disabled = page >= pages || total === 0;
    } catch (error) {
      errorBanner.textContent = error.message;
      errorBanner.hidden = false;
      render([]);
      document.getElementById("monitor-page-info").textContent =
        "Monitoring records could not be loaded.";
    }
  }

  async function showDetails(transactionId) {
    try {
      const { transaction } = await FraudApp.apiRequest(
        `/api/transactions/${transactionId}`
      );
      const values = [
        ["Transaction ID", `#${transaction.id}`],
        ["Created", FraudApp.formatDateTime(transaction.created_at)],
        ["Transaction time", String(transaction.transaction_time)],
        ["Amount", FraudApp.formatAmount(transaction.amount)],
        ["Model decision", "Potentially fraudulent (class 1)"],
        ["Fraud probability", FraudApp.formatProbability(transaction.fraud_probability)],
        ["Probability band", `${transaction.risk_category} (descriptive; separate from model threshold)`]
      ];
      const list = document.createElement("dl");
      list.className = "detail-list";
      values.forEach(([label, value]) => {
        const term = document.createElement("dt");
        term.textContent = label;
        const description = document.createElement("dd");
        description.textContent = value;
        list.append(term, description);
      });
      document.getElementById("transaction-detail-content").replaceChildren(list);
      document.getElementById("transaction-detail-dialog").showModal();
    } catch (error) {
      FraudApp.showToast(error.message, "error");
    }
  }

  document.getElementById("monitor-refresh").addEventListener("click", loadMonitoring);
  ["monitor-date-from", "monitor-date-to", "monitor-sort"].forEach((id) => {
    document.getElementById(id).addEventListener("change", () => {
      page = 1;
      loadMonitoring();
    });
  });
  document.getElementById("monitor-search").addEventListener("input", () => {
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => {
      page = 1;
      loadMonitoring();
    }, 250);
  });
  document.getElementById("monitor-previous").addEventListener("click", () => {
    if (page > 1) {
      page -= 1;
      loadMonitoring();
    }
  });
  document.getElementById("monitor-next").addEventListener("click", () => {
    page += 1;
    loadMonitoring();
  });
  document.getElementById("monitor-rows").addEventListener("click", (event) => {
    const button = event.target.closest("[data-transaction-id]");
    if (button) showDetails(button.dataset.transactionId);
  });
  window.addEventListener("app:viewchange", (event) => {
    if (event.detail.view === "monitoring") loadMonitoring();
  });
  window.addEventListener("fraud:prediction-saved", () => {
    if (!document.getElementById("monitoring-view").hidden) loadMonitoring();
  });
})();
