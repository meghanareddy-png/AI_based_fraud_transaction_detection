# FraudLens

FraudLens is a local fraud-transaction assessment demo. It combines an existing
Random Forest, a Flask API, account-scoped SQLite history, and a browser UI.
The model is an aid for review: a model class is not proof that a transaction
is genuine or fraudulent.

## What is included

- Login and registration with salted password hashes, server-side sessions,
  CSRF checks, and rate-limited authentication.
- Account-isolated prediction history and dashboard analytics.
- Transaction prediction with the saved model, scaler, feature schema, and
  threshold from `model/model_config.json`.
- CSV batch prediction, searchable/filterable history, details, and filtered
  CSV export.
- Fraud monitoring with probability bands, saved model evaluation metrics,
  the held-out precision-recall plot, Random Forest feature importance, and
  local SHAP explanations.
- Responsive light/dark dashboard with reduced-motion support.

The saved model, scaler, and evaluation results are kept in their existing
folders. The 150 MB Kaggle dataset and local prediction-history exports are not
committed. Starting the app does not load the dataset or retrain the model.
See [docs/architecture.md](docs/architecture.md) for the application flow and
data boundaries.

## Dataset for preprocessing and training scripts

The running API uses the saved model and does not need the training dataset.
To run the preprocessing, exploration, or training scripts, obtain the Kaggle
“Credit Card Fraud Detection” dataset and place `creditcard.csv` at
`dataset/creditcard.csv`. The dataset is excluded from Git because it exceeds
GitHub's regular file-size limit; follow the dataset provider's terms when
downloading and using it.

## Requirements

- Windows, macOS, or Linux
- Python 3.11+ (the project has been exercised in its Python 3.14 virtual
  environment)
- A browser with JavaScript enabled
- Internet access is optional for API/model behavior; Chart.js is fetched from
  jsDelivr for charts

## Install

From the project directory, create and activate a virtual environment if you
do not already have one:

```powershell
py -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

The current project already contains `venv`; use its interpreter if activation
is disabled:

```powershell
.\venv\Scripts\python.exe -m pip install -r requirements.txt
```

## Start FraudLens locally

Use the same host spelling in the browser as in the configured CORS origin.
The supported local pair is `127.0.0.1` for both servers.

**Terminal 1 — backend:**

```powershell
$env:FRAUDLENS_SECRET_KEY = (& ".\venv\Scripts\python.exe" -c "import secrets; print(secrets.token_hex(32))")
$env:FLASK_DEBUG = "false"
.\venv\Scripts\python.exe -m backend.app
```

Keep the terminal open. To keep sessions valid across a backend restart in the
same PowerShell session, retain the same `FRAUDLENS_SECRET_KEY`; changing it
invalidates existing sessions. Do not commit or share the key.

**Terminal 2 — frontend static server:**

```powershell
.\venv\Scripts\python.exe -m http.server 5173 --bind 127.0.0.1 --directory frontend
```

Open [http://127.0.0.1:5173](http://127.0.0.1:5173). Create a local account, then
sign in. Flask listens at `http://127.0.0.1:5000`.

The API host, CORS allowlist, artifact locations, database location, and secret
can be overridden using the environment variables in
[backend/README.md](backend/README.md). Local HTTP uses a non-Secure session
cookie; enable `SESSION_COOKIE_SECURE=true` only when serving over HTTPS.

## Deploy a public demo on Render

The repository includes a Render Blueprint in `render.yaml`. It runs the
frontend and Flask API together on a 1 CPU / 2 GB RAM web-service plan, uses
Gunicorn, and places SQLite plus server-side sessions on a 1 GB persistent
disk. The plan and disk require payment. Review the current charges in Render
before creating the service.

1. Sign in to Render and choose **New → Blueprint**.
2. Connect `meghanareddy-png/AI_based_fraud_transaction_detection` and select
   the `main` branch.
3. Review the resources and costs defined in `render.yaml`, then create the
   Blueprint. Render generates the session secret; do not replace it with a
   secret committed to Git.
4. Wait for the deployment to become live, then open the `onrender.com` URL
   shown on the Render service page and create an account.

This deployment is a public demo with open registration, not a production
fraud-prevention service. Email verification and password recovery are not
configured. Use synthetic transaction data only; do not submit real customer,
cardholder, or payment information. The hosted database is newly created and
does not upload or copy your local SQLite history.

## GitHub Pages overview

The static project overview is published from `docs/` by the GitHub Actions
workflow in `.github/workflows/pages.yml`. GitHub Pages only hosts that
overview; it does not run Flask, SQLite, or the model API. The interactive
application runs locally as described above or can be deployed separately
using the Render instructions.

## Tests

Run the API/auth/database test suite from the project directory:

```powershell
.\venv\Scripts\python.exe -m unittest discover -s backend -v
```

The tests load the saved model but use temporary SQLite and session stores.
They do not change the project's prediction history or model artifacts.

For browser verification, start both servers and use the register/login flow,
then verify the dashboard, prediction form, monitoring view, evaluation view,
history filters, details, and export.

## Data and privacy notes

- Successful predictions store account ID, transaction time, amount, class,
  probability, and database timestamp. Anonymized V1–V28 values are not stored.
- Existing predictions without an account owner are preserved during the
  database migration but are not shown to newly registered accounts.
- SQLite and local file-based sessions are for a trusted development machine,
  not a multi-user production deployment.
- Password reset email and email verification are not configured. The UI
  states this rather than implying those services work.
- SHAP explanations describe model output, not causation. V1–V28 are anonymized
  PCA features and are not given real-world labels.

## Machine-learning evaluation

The application displays evaluation values already saved in
`model/model_config.json`; it does not calculate new metrics from operational
predictions or retrain the classifier. The stored held-out metrics include
accuracy `0.9995`, fraud precision `0.9452`, recall `0.7263`, F1 `0.8214`, and
Average Precision `0.8012`, at the validation-selected threshold `0.5`.
Accuracy alone can hide missed fraud because genuine examples dominate this
dataset. Precision, recall, F1, and precision-recall performance make the
trade-offs more visible.

## More information

- [Project architecture and API](docs/architecture.md)
- [Backend setup and endpoints](backend/README.md)
