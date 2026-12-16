(() => {
  const chartInstances = new Map();
  let dashboardLoaded = false;

  function setMetric(id, value) {
    document.getElementById(id).textContent = value;
  }

  function setEmptyChart(canvasId, emptyMessage, visible) {
    const canvas = document.getElementById(canvasId);
    const empty = document.querySelector(`[data-chart-empty="${canvasId}"]`);
    canvas.hidden = !visible;
    empty.hidden = visible;
    if (chartInstances.has(canvasId)) {
      chartInstances.get(canvasId).destroy();
      chartInstances.delete(canvasId);
    }
    return canvas;
  }

  function createChart(canvasId, type, data, options, hasRecords) {
    const canvas = setEmptyChart(canvasId, "", hasRecords);
    if (!hasRecords) return;
    if (!window.Chart) {
      const empty = document.querySelector(`[data-chart-empty="${canvasId}"]`);
      canvas.hidden = true;
      empty.hidden = false;
      empty.textContent = "Charts are unavailable because Chart.js did not load.";
      return;
    }
    const empty = document.querySelector(`[data-chart-empty="${canvasId}"]`);
    empty.textContent = "";
    chartInstances.set(canvasId, new window.Chart(canvas, {
      type,
      data,
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            display: type !== "bar",
            position: "bottom",
            labels: { color: getComputedStyle(document.documentElement).getPropertyValue("--muted").trim(), usePointStyle: true, boxWidth: 7, padding: 16, font: { family: "DM Sans", size: 10 } }
          },
          tooltip: { intersect: false, mode: "index" }
        },
        scales: type === "doughnut" ? {} : {
          x: {
            grid: { display: false },
            ticks: { color: getComputedStyle(document.documentElement).getPropertyValue("--muted").trim(), font: { size: 9 } }
          },
          y: {
            beginAtZero: true,
            grid: { color: getComputedStyle(document.documentElement).getPropertyValue("--line").trim() },
            ticks: { precision: 0, color: getComputedStyle(document.documentElement).getPropertyValue("--muted").trim(), font: { size: 9 } }
          }
        },
        ...options
      }
    }));
  }

  function decisionPill(prediction) {
    const pill = document.createElement("span");
    pill.className = `status-pill ${prediction === 1 ? "is-fraud" : "is-safe"}`;
    pill.textContent = prediction === 1 ? "Potential fraud" : "Not flagged";
    return pill;
  }

  function renderRecentTransactions(items) {
    const body = document.getElementById("recent-transactions");
    body.replaceChildren();
    if (!items.length) {
      const row = body.insertRow();
      const cell = row.insertCell();
      cell.colSpan = 5;
      cell.className = "table-message";
      cell.textContent = "No saved transactions yet. Make a prediction to see activity here.";
      return;
    }

    items.forEach((item) => {
      const row = body.insertRow();
      const idCell = row.insertCell();
      idCell.className = "transaction-id";
      idCell.textContent = `#${item.id}`;
      row.insertCell().textContent = FraudApp.formatDateTime(item.created_at);
      row.insertCell().textContent = FraudApp.formatAmount(item.amount);
      row.insertCell().append(decisionPill(item.prediction));
      row.insertCell().textContent = FraudApp.formatProbability(item.fraud_probability);
    });
  }

  function renderCharts(data) {
    const summary = data.summary;
    const hasRecords = summary.total_transactions > 0;
    const colors = {
      green: getComputedStyle(document.documentElement).getPropertyValue("--green").trim(),
      red: getComputedStyle(document.documentElement).getPropertyValue("--red").trim(),
      teal: getComputedStyle(document.documentElement).getPropertyValue("--teal").trim(),
      blue: getComputedStyle(document.documentElement).getPropertyValue("--blue").trim()
    };

    createChart(
      "decision-chart",
      "doughnut",
      {
        labels: ["Not flagged (class 0)", "Potentially fraudulent (class 1)"],
        datasets: [{
          data: [summary.genuine_transactions, summary.fraudulent_transactions],
          backgroundColor: [colors.green, colors.red],
          borderWidth: 0,
          hoverOffset: 5
        }]
      },
      { cutout: "70%" },
      hasRecords
    );

    const days = data.daily_trend;
    createChart(
      "volume-chart",
      "bar",
      {
        labels: days.map((item) => item.date),
        datasets: [{
          label: "Saved predictions",
          data: days.map((item) => item.total),
          backgroundColor: colors.teal,
          borderRadius: 5,
          maxBarThickness: 26
        }]
      },
      { plugins: { legend: { display: false } } },
      days.length > 0
    );

    const probabilityBins = data.probability_distribution;
    createChart(
      "probability-chart",
      "bar",
      {
        labels: probabilityBins.map((item) => item.label),
        datasets: [{
          label: "Predictions",
          data: probabilityBins.map((item) => item.count),
          backgroundColor: colors.blue,
          borderRadius: 5,
          maxBarThickness: 34
        }]
      },
      { plugins: { legend: { display: false } } },
      hasRecords
    );

    createChart(
      "trend-chart",
      "line",
      {
        labels: days.map((item) => item.date),
        datasets: [
          {
            label: "Not flagged",
            data: days.map((item) => item.genuine),
            borderColor: colors.green,
            backgroundColor: colors.green,
            tension: 0.3
          },
          {
            label: "Potential fraud",
            data: days.map((item) => item.fraudulent),
            borderColor: colors.red,
            backgroundColor: colors.red,
            tension: 0.3
          }
        ]
      },
      {},
      days.length > 0
    );
  }

  async function loadDashboard() {
    const errorBanner = document.getElementById("dashboard-error");
    errorBanner.hidden = true;
    try {
      const filters = new URLSearchParams();
      const dateFrom = document.getElementById("dashboard-date-from").value;
      const dateTo = document.getElementById("dashboard-date-to").value;
      if (dateFrom) filters.set("date_from", dateFrom);
      if (dateTo) filters.set("date_to", dateTo);
      const summaryPath = `/api/dashboard-summary${filters.size ? `?${filters}` : ""}`;
      const historyQuery = new URLSearchParams({
        page: "1",
        per_page: "5",
        sort_by: "created_at",
        sort_order: "desc"
      });
      if (dateFrom) historyQuery.set("date_from", dateFrom);
      if (dateTo) historyQuery.set("date_to", dateTo);
      const [analytics, recent] = await Promise.all([
        FraudApp.apiRequest(summaryPath),
        FraudApp.apiRequest(`/api/transactions?${historyQuery}`)
      ]);
      const summary = analytics.summary;
      setMetric("metric-total", summary.total_transactions.toLocaleString());
      setMetric("metric-genuine", summary.genuine_transactions.toLocaleString());
      setMetric("metric-fraud", summary.fraudulent_transactions.toLocaleString());
      setMetric(
        "metric-rate",
        summary.total_transactions ? `${summary.fraud_rate.toFixed(2)}%` : "—"
      );
      renderCharts(analytics);
      renderRecentTransactions(recent.items);
      const model = await FraudApp.apiRequest("/api/model-evaluation");
      document.getElementById("dashboard-model-name").textContent = model.model_name;
      document.getElementById("dashboard-pr-auc").textContent =
        Number(model.metrics.pr_auc).toFixed(4);
      document.getElementById("dashboard-test-recall").textContent =
        `${(Number(model.metrics.recall) * 100).toFixed(1)}%`;
      document.getElementById("dashboard-threshold").textContent =
        Number(model.prediction_threshold).toFixed(2);
      document.getElementById("dashboard-updated").textContent =
        `Updated ${new Intl.DateTimeFormat(undefined, { timeStyle: "short" }).format(new Date())}`;
      dashboardLoaded = true;
    } catch (error) {
      document.getElementById("dashboard-error-text").textContent = error.message;
      errorBanner.hidden = false;
      if (!dashboardLoaded) {
        ["metric-total", "metric-genuine", "metric-fraud", "metric-rate"].forEach((id) => setMetric(id, "—"));
        renderRecentTransactions([]);
      }
    }
  }

  document.getElementById("dashboard-refresh").addEventListener("click", loadDashboard);
  document.getElementById("dashboard-retry").addEventListener("click", loadDashboard);
  document.getElementById("dashboard-apply-dates").addEventListener("click", () => {
    const from = document.getElementById("dashboard-date-from").value;
    const to = document.getElementById("dashboard-date-to").value;
    if (from && to && from > to) {
      FraudApp.showToast("The start date must not be after the end date.", "error");
      return;
    }
    loadDashboard();
  });
  window.addEventListener("app:viewchange", (event) => {
    if (event.detail.view === "dashboard") loadDashboard();
  });
  window.addEventListener("fraud:prediction-saved", () => {
    if (!document.getElementById("dashboard-view").hidden) loadDashboard();
  });
})();
