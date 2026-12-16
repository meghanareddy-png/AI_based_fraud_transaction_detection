(() => {
  const FEATURE_NAMES = [
    "Time",
    ...Array.from({ length: 28 }, (_, index) => `V${index + 1}`),
    "Amount"
  ];
  const form = document.getElementById("prediction-form");
  const predictButton = document.getElementById("predict-button");
  const csvButton = document.getElementById("csv-predict-button");
  const csvFile = document.getElementById("csv-file");

  function createPcaInputs() {
    const grid = document.getElementById("pca-inputs");
    const fields = Array.from({ length: 28 }, (_, index) => {
      const name = `V${index + 1}`;
      const label = document.createElement("label");
      label.className = "feature-field";
      label.htmlFor = `feature-${name}`;
      label.append(document.createTextNode(name));
      const input = document.createElement("input");
      input.id = `feature-${name}`;
      input.name = name;
      input.type = "number";
      input.step = "any";
      input.required = true;
      input.inputMode = "decimal";
      input.autocomplete = "off";
      input.dataset.feature = name;
      label.append(input);
      return label;
    });
    grid.replaceChildren(...fields);
  }

  function validateTransaction(transaction) {
    for (const feature of FEATURE_NAMES) {
      if (!Number.isFinite(transaction[feature])) {
        throw new Error(`${feature} must be a finite number.`);
      }
    }
    if (transaction.Time < 0 || transaction.Amount < 0) {
      throw new Error("Time and Amount must be zero or greater.");
    }
  }

  function readFormTransaction() {
    const fields = [...form.querySelectorAll("[name]")];
    const invalid = fields.find((field) => !field.checkValidity());
    if (invalid) {
      document.getElementById("advanced-section").open = true;
      form.reportValidity();
      throw new Error("Complete all 30 fields with valid numbers before predicting.");
    }

    const transaction = {};
    fields.forEach((field) => {
      transaction[field.name] = field.valueAsNumber;
    });
    validateTransaction(transaction);
    return transaction;
  }

  function displayPrediction(result) {
    const isFraud = result.prediction === 1;
    document.getElementById("result-placeholder").hidden = true;
    document.getElementById("prediction-result").hidden = false;
    const status = document.getElementById("result-status");
    status.className = `result-status ${isFraud ? "is-fraud" : "is-safe"}`;
    status.textContent = isFraud ? "Potentially fraudulent" : "No fraud signal detected";
    document.getElementById("result-probability").textContent =
      FraudApp.formatProbability(result.fraud_probability);
    const fill = document.getElementById("probability-fill");
    fill.value = Math.max(0, Math.min(1, result.fraud_probability));
    fill.classList.toggle("is-fraud", isFraud);
    document.getElementById("result-threshold").textContent =
      `Decision threshold: ${FraudApp.formatProbability(result.threshold_used)}`;
    document.getElementById("result-message").textContent = result.message;
  }

  function parseCsv(text) {
    const rows = [];
    let row = [];
    let field = "";
    let quoted = false;

    for (let index = 0; index < text.length; index += 1) {
      const character = text[index];
      if (character === '"') {
        if (quoted && text[index + 1] === '"') {
          field += '"';
          index += 1;
        } else {
          quoted = !quoted;
        }
      } else if (character === "," && !quoted) {
        row.push(field);
        field = "";
      } else if ((character === "\n" || character === "\r") && !quoted) {
        if (character === "\r" && text[index + 1] === "\n") index += 1;
        row.push(field);
        if (row.some((cell) => cell.trim() !== "")) rows.push(row);
        row = [];
        field = "";
      } else {
        field += character;
      }
    }
    if (quoted) throw new Error("CSV contains an unclosed quoted field.");
    row.push(field);
    if (row.some((cell) => cell.trim() !== "")) rows.push(row);
    return rows;
  }

  function parseCsvTransactions(text) {
    const rows = parseCsv(text);
    if (rows.length < 2) throw new Error("CSV needs a header and at least one transaction row.");

    const headers = rows[0].map((header) =>
      header.trim().replace(/^\uFEFF/, "")
    );
    if (new Set(headers).size !== headers.length) {
      throw new Error("CSV contains duplicate column names.");
    }
    const missing = FEATURE_NAMES.filter((name) => !headers.includes(name));
    const extra = headers.filter((name) => !FEATURE_NAMES.includes(name));
    if (missing.length || extra.length || headers.length !== FEATURE_NAMES.length) {
      const details = [];
      if (missing.length) details.push(`Missing: ${missing.join(", ")}`);
      if (extra.length) details.push(`Unexpected: ${extra.join(", ")}`);
      throw new Error(`CSV headers must match the model's 30 features. ${details.join(". ")}`);
    }

    return rows.slice(1).map((cells, rowIndex) => {
      if (cells.length !== headers.length) {
        throw new Error(`CSV row ${rowIndex + 2} has ${cells.length} values; expected ${headers.length}.`);
      }
      const transaction = {};
      headers.forEach((header, columnIndex) => {
        const rawValue = cells[columnIndex].trim();
        const value = rawValue === "" ? Number.NaN : Number(rawValue);
        if (!Number.isFinite(value)) {
          throw new Error(`CSV row ${rowIndex + 2}: ${header} must be a finite number.`);
        }
        transaction[header] = value;
      });
      validateTransaction(transaction);
      return transaction;
    });
  }

  function appendCsvResult(rowNumber, amount, result, errorMessage) {
    const tableRow = document.createElement("tr");
    const rowCell = tableRow.insertCell();
    rowCell.textContent = String(rowNumber);
    tableRow.insertCell().textContent = FraudApp.formatAmount(amount);
    const statusCell = tableRow.insertCell();
    if (result) {
      const badge = document.createElement("span");
      const isFraud = result.prediction === 1;
      badge.className = `status-pill ${isFraud ? "is-fraud" : "is-safe"}`;
      badge.textContent = isFraud ? "Potential fraud" : "Not flagged";
      statusCell.append(badge);
      tableRow.insertCell().textContent = FraudApp.formatProbability(result.fraud_probability);
    } else {
      statusCell.className = "csv-row-error";
      statusCell.textContent = errorMessage || "Prediction failed";
      tableRow.insertCell().textContent = "—";
    }
    document.getElementById("csv-results").append(tableRow);
  }

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    try {
      const transaction = readFormTransaction();
      FraudApp.setButtonLoading(predictButton, true, "Analyzing…");
      const result = await FraudApp.apiRequest("/predict", {
        method: "POST",
        body: JSON.stringify(transaction)
      });
      FraudAuth.setLastPrediction(transaction);
      document.getElementById("explain-last-prediction").disabled = false;
      displayPrediction(result);
      window.dispatchEvent(new CustomEvent("fraud:prediction-saved"));
      FraudApp.showToast("Prediction completed and saved to history.", "success");
    } catch (error) {
      FraudApp.showToast(error.message, "error");
    } finally {
      FraudApp.setButtonLoading(predictButton, false);
    }
  });

  document.getElementById("clear-form").addEventListener("click", () => {
    document.getElementById("result-placeholder").hidden = false;
    document.getElementById("prediction-result").hidden = true;
  });

  csvFile.addEventListener("change", () => {
    const file = csvFile.files[0];
    document.getElementById("csv-file-name").textContent = file ? file.name : "No file selected";
    document.getElementById("csv-message").textContent = "";
    csvButton.disabled = !file;
  });

  csvButton.addEventListener("click", async () => {
    const file = csvFile.files[0];
    const message = document.getElementById("csv-message");
    message.className = "inline-message";
    if (!file) return;

    try {
      if (file.size > 5 * 1024 * 1024) {
        throw new Error("CSV must be 5 MB or smaller for this local browser workflow.");
      }
      const transactions = parseCsvTransactions(await file.text());
      const tableWrap = document.getElementById("csv-results-wrap");
      const resultsBody = document.getElementById("csv-results");
      resultsBody.replaceChildren();
      tableWrap.hidden = false;
      message.textContent = `Validated ${transactions.length} transaction row(s). Sending each to the model…`;
      message.classList.add("is-success");
      FraudApp.setButtonLoading(csvButton, true, "Predicting rows…");

      let savedCount = 0;
      for (let index = 0; index < transactions.length; index += 1) {
        const transaction = transactions[index];
        csvButton.querySelector(".button-label").textContent =
          `Predicting ${index + 1} of ${transactions.length}…`;
        try {
          const result = await FraudApp.apiRequest("/predict", {
            method: "POST",
            body: JSON.stringify(transaction)
          });
          appendCsvResult(index + 1, transaction.Amount, result);
          savedCount += 1;
        } catch (error) {
          appendCsvResult(index + 1, transaction.Amount, null, error.message);
        }
      }
      message.textContent = `${savedCount} of ${transactions.length} row(s) were predicted and saved.`;
      message.className = `inline-message ${savedCount ? "is-success" : "is-error"}`;
      if (savedCount) window.dispatchEvent(new CustomEvent("fraud:prediction-saved"));
    } catch (error) {
      message.textContent = error.message;
      message.className = "inline-message is-error";
      document.getElementById("csv-results-wrap").hidden = true;
    } finally {
      FraudApp.setButtonLoading(csvButton, false);
    }
  });

  createPcaInputs();
})();
