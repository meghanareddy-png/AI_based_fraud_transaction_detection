# FraudLens Flask API

The API reuses the saved Random Forest artifacts and SQLite database. It never
re-trains the model on startup.

## Start locally

From the project root in PowerShell:

```powershell
$env:FRAUDLENS_SECRET_KEY = (& ".\venv\Scripts\python.exe" -c "import secrets; print(secrets.token_hex(32))")
$env:FLASK_DEBUG = "false"
.\venv\Scripts\python.exe -m backend.app
```

Keep the terminal open. Retain the same secret while restarting if sessions
should remain valid. Do not commit the generated secret.

The Flask development server listens on `http://127.0.0.1:5000`. It is only
for local development. Start the frontend separately at
`http://127.0.0.1:5173`. For deployment, Flask also serves the frontend on the
same origin as the API so secure session cookies work without cross-site
browser restrictions.

The backend will refuse to start outside tests when `FRAUDLENS_SECRET_KEY` is
missing. This avoids silently using a predictable session secret.

## Authentication

Accounts are stored in the `users` table. Passwords use Werkzeug's salted
password hashing; plaintext passwords are never saved. Session contents are
server-side in the directory configured by `FRAUD_SESSION_DIR` (by default
`backend/instance/sessions`); the browser receives an HttpOnly, SameSite=Lax
session cookie. The session identifier is rotated at successful login. Set
`SESSION_COOKIE_SECURE=true` when using HTTPS.

Unsafe requests require a CSRF token. Browser clients first request
`GET /auth/csrf`, then pass the returned token as `X-CSRFToken` on `POST`
requests. Cross-origin browser requests must use credentials. CORS is
restricted to explicitly configured local frontend origins.

Registration is limited to 3 attempts/hour, login to 5 attempts/minute,
predictions to 60/minute, and SHAP explanations to 10/minute per client IP.
The limiter uses in-memory storage and does not coordinate across multiple
processes. The Render demo is configured as a single instance; configure shared
storage before scaling it.

Password reset and email verification are not configured. The UI does not
pretend to send recovery messages.

## Prediction and storage

`ModelService` loads:

- `model/fraud_model.pkl`
- `model/scaler.pkl`
- `model/model_config.json`

Startup verifies model name, class, feature order, scaler columns, and the
saved threshold. A request must contain exactly the configured 30 numeric,
finite features. The scaler is applied only to `Time` and `Amount`; the
Random Forest uses the saved threshold. Negative Time or Amount is rejected.

Successful predictions store only account ID, transaction time, amount,
prediction class, probability, and database timestamp. V1–V28 values are not
stored. Existing records from before accounts were added are retained with a
NULL owner and are not exposed to newly created accounts.

## Endpoints

| Method and path | Access | Description |
|---|---|---|
| `GET /` | Public | FraudLens dashboard entry page |
| `GET /api/status` | Public | API process status |
| `GET /health` | Public | Model and database availability |
| `GET /auth/csrf` | Public | Issue a session CSRF token |
| `GET /auth/session` | Public | Return authentication status and safe user fields |
| `POST /auth/register` | CSRF, rate limited | Create an account |
| `POST /auth/login` | CSRF, rate limited | Verify credentials and start session |
| `POST /auth/logout` | CSRF, authenticated | End current session |
| `POST /predict` | CSRF, authenticated, rate limited | Predict and persist transaction |
| `GET /api/dashboard-summary` | Authenticated | Account-scoped counts and chart data |
| `GET /api/transactions` | Authenticated | Searchable/paginated account history |
| `GET /api/transactions/<id>` | Authenticated | Read one owned transaction |
| `GET /api/transactions/export.csv` | Authenticated | Export matching account records |
| `GET /api/model-evaluation` | Authenticated | Saved test metrics and global feature importance |
| `GET /api/model-evaluation/precision-recall-curve` | Authenticated | Serve saved curve image |
| `POST /api/model-explain` | CSRF, authenticated, rate limited | Verified SHAP explanation |

### Date, search, sort, and pagination parameters

`GET /api/dashboard-summary` accepts optional `date_from` and `date_to` in
`YYYY-MM-DD` format. Both are inclusive dates.

`GET /api/transactions` supports:

- `page` (1 or greater)
- `per_page` (1-100)
- `q` (transaction ID or amount; max 100 characters)
- `prediction` (`0` or `1`)
- `sort_by` (`id`, `created_at`, `amount`, `prediction`,
  `fraud_probability`)
- `sort_order` (`asc` or `desc`)
- `date_from` and `date_to` (inclusive)

The response includes `items` and pagination metadata. Records are always
filtered to the authenticated user. Invalid query parameters receive HTTP 400.

`GET /api/transactions/export.csv` accepts `q`, `prediction`, `date_from`, and
`date_to` and streams only the current user's matching records.

### Response conventions

Prediction returns `prediction` (0/1), `transaction_status`,
`fraud_probability`, `threshold_used`, and a disclaimer that this is a model
assessment rather than proof. Missing/extra/invalid fields receive HTTP 400;
unsupported content type receives HTTP 415; unauthenticated access receives
HTTP 401.

Probability risk bands shown in monitoring are descriptive and separate from
the decision threshold: Low `<0.25`, Elevated `0.25–<0.75`, High `>=0.75`.
They do not change prediction class.

## Model evaluation and explanations

The evaluation endpoint returns only the saved held-out test values in
`model/model_config.json`; it does not retrain or select a threshold. The
precision-recall image is served from the configured existing plot file.

Global importance uses Random Forest impurity-based `feature_importances_`;
this can be biased and is not a causal explanation.

SHAP TreeExplainer produces per-transaction fraud-class contributions. The
service verifies `base value + contributions` against the saved model's fraud
probability within `1e-5`. V1–V28 are anonymized PCA features; no real-world
meaning is assigned to them. Explanation payloads are not stored.

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `FRAUDLENS_SECRET_KEY` | Required outside tests | Sign/secure Flask session handling |
| `FRAUD_DATABASE_PATH` | `backend/instance/fraud_detection.db` | SQLite file |
| `FRAUD_SESSION_DIR` | `backend/instance/sessions` | Server-side session cache |
| `FRAUD_MODEL_PATH` | `model/fraud_model.pkl` | Saved estimator |
| `FRAUD_SCALER_PATH` | `model/scaler.pkl` | Saved scaler |
| `FRAUD_MODEL_CONFIG_PATH` | `model/model_config.json` | Feature order, threshold, metrics |
| `FRAUD_PRECISION_RECALL_PLOT_PATH` | `plots/precision_recall_curve.png` | Existing plot |
| `CORS_ALLOWED_ORIGINS` | Local origins on ports 3000, 5173, 5500 | Exact trusted origins, comma-separated |
| `FLASK_HOST` | `127.0.0.1` | Bind address |
| `FLASK_PORT` | `5000` | API port |
| `FLASK_DEBUG` | `false` | Development debug mode |
| `SESSION_COOKIE_SECURE` | `false` | Enable for HTTPS only |

## Testing

Run from the project root:

```powershell
.\venv\Scripts\python.exe -m unittest discover -s backend -v
```

Tests load the real model artifacts but use temporary SQLite and session
directories. They cover registration, hashed passwords, duplicate accounts,
wrong passwords, session/logout, CSRF, rate limiting, protected routes,
validation, prediction persistence, account isolation, old-row migration,
date filters, CSV, evaluation values, and SHAP reconstruction.

## Public-demo security limitations

The Render setup is a public demonstration, not a production payment or fraud
prevention service. Registration is open, email verification and password
reset are not configured, rate limits use in-memory storage, and SQLite stores
account emails and prediction history on the attached disk. Use synthetic
transaction data only; do not enter real customer, cardholder, or payment
information. For a real production system, add verified account recovery,
shared rate-limit storage, a managed database, backups, monitoring, and an
appropriate privacy/security review. Never expose Flask's development server.
