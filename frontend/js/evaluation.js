(() => {
  let importanceChart;

  function percent(value) {
    return `${(Number(value) * 100).toFixed(2)}%`;
  }

  function renderConfusionMatrix(matrix) {
    const body = document.getElementById("confusion-matrix");
    body.replaceChildren();
    const labels = ["Actual 0 · not fraudulent", "Actual 1 · fraud"];
    matrix.forEach((values, index) => {
      const row = body.insertRow();
      const label = row.insertCell();
      label.textContent = labels[index];
      values.forEach((value) => {
        const cell = row.insertCell();
        cell.textContent = Number(value).toLocaleString();
        cell.className = "confusion-value";
      });
    });
  }

  async function loadEvaluation() {
    const error = document.getElementById("evaluation-error");
    error.hidden = true;
    try {
      const data = await FraudApp.apiRequest("/api/model-evaluation");
      const metrics = data.metrics;
      document.getElementById("evaluation-model-name").textContent =
        `${data.model_name} · held-out test`;
      document.getElementById("eval-accuracy").textContent = percent(metrics.accuracy);
      document.getElementById("eval-precision").textContent = percent(metrics.precision);
      document.getElementById("eval-recall").textContent = percent(metrics.recall);
      document.getElementById("eval-f1").textContent = percent(metrics.f1_score);
      document.getElementById("eval-pr-auc").textContent =
        Number(metrics.pr_auc).toFixed(4);
      document.getElementById("eval-threshold").textContent =
        Number(data.prediction_threshold).toFixed(2);
      renderConfusionMatrix(metrics.confusion_matrix);

      const curve = await FraudAuth.getBlob(
        "/api/model-evaluation/precision-recall-curve"
      );
      const image = document.getElementById("pr-curve-image");
      if (image.dataset.objectUrl) URL.revokeObjectURL(image.dataset.objectUrl);
      image.dataset.objectUrl = URL.createObjectURL(curve);
      image.src = image.dataset.objectUrl;
      image.hidden = false;
      document.getElementById("pr-curve-empty").hidden = true;

      document.getElementById("importance-method").textContent =
        data.feature_importance_method;
      const topFeatures = data.feature_importance.slice(0, 12);
      if (importanceChart) importanceChart.destroy();
      const empty = document.getElementById("importance-empty");
      if (!window.Chart) {
        empty.textContent = "Chart.js could not load; numeric metrics remain available.";
        empty.hidden = false;
      } else {
        empty.hidden = true;
        importanceChart = new window.Chart(
          document.getElementById("importance-chart"),
          {
            type: "bar",
            data: {
              labels: topFeatures.map((item) => item.feature),
              datasets: [{
                label: "Impurity-based importance",
                data: topFeatures.map((item) => item.importance),
                backgroundColor: "#4b8ff5",
                borderRadius: 4
              }]
            },
            options: {
              indexAxis: "y",
              responsive: true,
              maintainAspectRatio: false,
              plugins: { legend: { display: false } },
              scales: { x: { beginAtZero: true } }
            }
          }
        );
      }
    } catch (exception) {
      error.textContent = exception.message;
      error.hidden = false;
    }
  }

  document.getElementById("explain-last-prediction").addEventListener("click", async (event) => {
    const transaction = FraudAuth.getLastPrediction();
    if (!transaction) return;
    const button = event.currentTarget;
    const output = document.getElementById("explanation-output");
    FraudApp.setButtonLoading(button, true, "Explaining…");
    output.textContent = "Calculating SHAP contributions for the saved model…";
    try {
      const explanation = await FraudApp.apiRequest("/api/model-explain", {
        method: "POST",
        body: JSON.stringify(transaction)
      });
      const sorted = [...explanation.contributions]
        .sort((left, right) => Math.abs(right.value) - Math.abs(left.value))
        .slice(0, 10);
      const list = document.createElement("ol");
      list.className = "contribution-list";
      sorted.forEach((item) => {
        const entry = document.createElement("li");
        const label = document.createElement("span");
        label.textContent = item.feature;
        const amount = document.createElement("strong");
        amount.className = item.value >= 0 ? "contribution-positive" : "contribution-negative";
        amount.textContent = `${item.value >= 0 ? "+" : ""}${item.value.toFixed(5)}`;
        entry.append(label, amount);
        list.append(entry);
      });
      const summary = document.createElement("p");
      summary.textContent =
        `Base value ${explanation.base_value.toFixed(5)} + contributions ` +
        `${explanation.contribution_sum.toFixed(5)} = fraud probability ` +
        `${explanation.reconstructed_probability.toFixed(5)}.`;
      const note = document.createElement("p");
      note.className = "muted";
      note.textContent = explanation.note;
      output.replaceChildren(summary, list, note);
    } catch (exception) {
      output.textContent = exception.message;
    } finally {
      FraudApp.setButtonLoading(button, false);
    }
  });

  window.addEventListener("app:viewchange", (event) => {
    if (event.detail.view === "evaluation") loadEvaluation();
  });
})();
