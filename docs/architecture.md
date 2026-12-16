# FraudLens architecture and data flow

## Components

```text
Browser (frontend/)
  ├─ Static HTML, CSS, modular JavaScript, Chart.js
  └─ Credentialed fetch + CSRF header
       │ restricted CORS: http://127.0.0.1:5173
       ▼
Flask application (backend/)
  ├─ /auth/*          account and session operations
  ├─ /predict         authenticated model prediction
  ├─ /api/*           account-owned analytics, history, evaluation
  ├─ services/        saved-artifact model validation and inference
  └─ database.py      parameterized SQLite queries
       ├─ SQLite: users and transactions
       ├─ FileSystemCache: opaque server-side session data
       └─ Existing model/scaler/config and PR curve files
```

`backend/app.py` is the Flask application factory and local entry point.
`backend/config.py` holds environment-based settings. `backend/routes/auth.py`
implements registration, login, logout, CSRF-token retrieval, and session
status. `backend/routes/prediction.py` owns health, prediction, dashboard,
history, export, details, monitoring data, saved evaluation, and SHAP routes.
The frontend is a static application served separately; it never receives
model binaries, the SQLite file, or the Flask secret.

## Authentication and request security

- Registration hashes passwords using Werkzeug's password-hashing API and
  rejects duplicate normalized email addresses.
- Flask-Session stores session contents server-side in the local
  `backend/instance/sessions` cache. The browser only receives an opaque
  session identifier marked HttpOnly and SameSite=Lax.
- Successful login clears and regenerates the session identifier.
- `Flask-WTF` protects unsafe requests with a CSRF token. Browser requests send
  it as `X-CSRFToken` and include credentials.
- Login, registration, prediction, and explanation have request limits.
  The local in-memory limiter is for a single development process.
- CORS allows an explicit local-origin allowlist and credentials; it is not an
  authentication mechanism.
- API errors avoid returning stack traces. Security headers are applied to API
  responses.
- SQL values are parameterized. Sort columns use a fixed server-side allowlist.

The SQLite database remains local and is not encrypted at rest. Existing
transactions are migrated with a nullable `user_id`; old rows remain intact
and are excluded from account queries rather than being assigned to a new
user.

## Prediction flow

1. A signed-in user submits exactly `Time`, `V1`–`V28`, and `Amount`.
2. The API validates the JSON object and finite numeric values.
3. The saved scaler transforms configured columns (`Time`, `Amount`) in the
   configured feature order.
4. The saved Random Forest computes a fraud probability; the saved
   `prediction_threshold` determines class 0 or 1.
5. The API stores only user ID, time, amount, prediction, probability, and
   timestamp. It does not persist the 28 PCA features.
6. Dashboard, monitoring, and history queries are restricted to the session's
   account.

CSV uploads are validated in the browser and each row is submitted through
the same prediction endpoint. A valid row is stored after successful inference.

## Dashboard, monitoring, and history

Dashboard counters, charts, recent activity, monitoring rows, date filters,
history search/sort/pagination, detail dialogs, and CSV export read saved
SQLite predictions. Empty ranges and empty accounts show empty/zero states,
not sample values. Dates use inclusive `YYYY-MM-DD` boundaries against the
database-generated timestamp.

Risk probability bands are **descriptive only** and are not the Random Forest
decision threshold:

- Low: probability below 0.25
- Elevated: probability from 0.25 up to (but not including) 0.75
- High: probability at least 0.75

The model's class is still calculated independently using the saved threshold.

## Evaluation and explanations

The evaluation page reads the saved final test metrics from
`model/model_config.json` and serves the existing
`plots/precision_recall_curve.png`. It does not use prediction history as a
test set or retrain the model. Global feature importance is the model's
impurity-based importance and may be biased; it is not causal.

SHAP TreeExplainer runs against the saved Random Forest and one validated
transaction. The API checks that the SHAP base value plus fraud-class
contributions reconstruct the model's predicted fraud probability (tolerance
`1e-5`) before returning an explanation. This is an explanation of the model's
output, not proof or causation. V1–V28 are anonymized PCA features; this project
does not infer their real-world meaning. The feature payload used for an
explanation is not stored.

## Routes

| Route | Access | Purpose |
|---|---|---|
| `GET /health` | Public | Model/database status |
| `GET /auth/csrf` | Public | Start a CSRF-protected session |
| `GET /auth/session` | Public | Check session and return safe user identity |
| `POST /auth/register` | CSRF + rate limited | Create a local account |
| `POST /auth/login` | CSRF + rate limited | Authenticate and rotate session |
| `POST /auth/logout` | CSRF + authenticated | Clear the session |
| `POST /predict` | CSRF + authenticated + rate limited | Predict and persist one row |
| `GET /api/dashboard-summary` | Authenticated | Account-scoped chart aggregates |
| `GET /api/transactions` | Authenticated | Search, filter, sort, and paginate |
| `GET /api/transactions/<id>` | Authenticated | Read one owned record |
| `GET /api/transactions/export.csv` | Authenticated | Export matching owned records |
| `GET /api/model-evaluation` | Authenticated | Saved test results and feature importance |
| `GET /api/model-evaluation/precision-recall-curve` | Authenticated | Existing PR curve image |
| `POST /api/model-explain` | CSRF + authenticated + rate limited | Verified SHAP contributions |

`GET /` is a basic API process status endpoint.

## Local-demo limitations

- No email verification or password reset provider is configured.
- The filesystem session cache and in-memory rate limiter are for one local
  development process. A production deployment should use HTTPS, a shared
  server-side session store, shared rate-limit storage, a production WSGI
  server, backups, monitoring, and operational access controls.
- SQLite is suitable for local coursework, not concurrent production traffic.
- The static frontend references Chart.js from jsDelivr; charts need access to
  that CDN. Prediction and persistence calls stay on the local backend.
