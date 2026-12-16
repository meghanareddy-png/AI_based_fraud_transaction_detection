"""API, authentication, and account-isolation tests using temporary SQLite."""

import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from backend import database
from backend.app import create_app
from backend.config import Config
from backend.services.model_service import ModelService
from werkzeug.security import generate_password_hash


class FraudApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temporary_directory = tempfile.TemporaryDirectory()
        cls.database_path = Path(cls.temporary_directory.name) / "test.db"
        cls.app = create_app(
            {
                "TESTING": True,
                "DATABASE_PATH": cls.database_path,
                "CORS_ALLOWED_ORIGINS": ["http://127.0.0.1:5173"],
                "SECRET_KEY": "test-key-not-for-production",
                "RATELIMIT_ENABLED": True,
                "SESSION_CACHE_DIR": Path(cls.temporary_directory.name) / "sessions",
            }
        )
        cls.client = cls.app.test_client()
        cls.ip_counter = 10

    @classmethod
    def tearDownClass(cls):
        cls.temporary_directory.cleanup()

    def setUp(self):
        type(self).ip_counter += 1
        self.client.environ_base["REMOTE_ADDR"] = (
            "192.0.2.{}".format(type(self).ip_counter)
        )
        connection = sqlite3.connect(str(self.database_path))
        try:
            connection.execute("DELETE FROM transactions")
            connection.execute("DELETE FROM users")
            connection.commit()
        finally:
            connection.close()
        with self.client.session_transaction() as current_session:
            current_session.clear()
        self.csrf_token = self.fetch_csrf_token()
        self.register_account()
        self.login_account()

    def fetch_csrf_token(self, client=None):
        response = (client or self.client).get("/auth/csrf")
        self.assertEqual(response.status_code, 200)
        return response.get_json()["csrf_token"]

    def csrf_headers(self):
        return {"X-CSRFToken": self.csrf_token}

    def register_account(self, client=None, email="analyst@example.test"):
        response = (client or self.client).post(
            "/auth/register",
            json={
                "full_name": "Test Analyst",
                "email": email,
                "password": "secure-test-password-42",
            },
            headers=self.csrf_headers(),
        )
        return response

    def login_account(self, client=None, email="analyst@example.test"):
        response = (client or self.client).post(
            "/auth/login",
            json={
                "email": email,
                "password": "secure-test-password-42",
                "remember": False,
            },
            headers=self.csrf_headers(),
        )
        self.assertEqual(response.status_code, 200)
        if client is None:
            self.csrf_token = self.fetch_csrf_token()
        return response

    @staticmethod
    def valid_transaction():
        return {
            "Time": 10000,
            "V1": -1.2,
            "V2": 0.5,
            "V3": 1.1,
            "V4": -0.4,
            "V5": 0.8,
            "V6": -0.3,
            "V7": 0.6,
            "V8": 0.2,
            "V9": -0.5,
            "V10": 0.4,
            "V11": 0.7,
            "V12": -0.2,
            "V13": 0.1,
            "V14": -0.8,
            "V15": 0.3,
            "V16": 0.2,
            "V17": -0.4,
            "V18": 0.6,
            "V19": 0.1,
            "V20": -0.2,
            "V21": 0.3,
            "V22": 0.5,
            "V23": -0.1,
            "V24": 0.2,
            "V25": 0.4,
            "V26": -0.3,
            "V27": 0.1,
            "V28": 0.2,
            "Amount": 150,
        }

    def test_registration_hashes_password_and_rejects_duplicate_account(self):
        connection = sqlite3.connect(str(self.database_path))
        try:
            stored_hash = connection.execute(
                "SELECT password_hash FROM users WHERE email = ?",
                ("analyst@example.test",),
            ).fetchone()[0]
        finally:
            connection.close()
        self.assertNotEqual(stored_hash, "secure-test-password-42")
        self.assertTrue(stored_hash.startswith("scrypt:"))

        duplicate = self.register_account()
        self.assertEqual(duplicate.status_code, 409)

    def test_login_rejects_incorrect_password_and_session_is_http_only(self):
        with self.client.session_transaction() as current_session:
            current_session.clear()
        self.csrf_token = self.fetch_csrf_token()
        response = self.client.post(
            "/auth/login",
            json={"email": "analyst@example.test", "password": "incorrect"},
            headers=self.csrf_headers(),
        )
        self.assertEqual(response.status_code, 401)

        success = self.login_account()
        self.assertIn("HttpOnly", success.headers["Set-Cookie"])
        self.assertIn("SameSite=Lax", success.headers["Set-Cookie"])

    def test_logout_clears_session_and_protected_routes_require_login(self):
        logout = self.client.post("/auth/logout", headers=self.csrf_headers())
        self.assertEqual(logout.status_code, 200)
        self.assertFalse(self.client.get("/auth/session").get_json()["authenticated"])
        self.assertEqual(self.client.get("/api/dashboard-summary").status_code, 401)
        self.csrf_token = self.fetch_csrf_token()
        self.assertEqual(
            self.client.post(
                "/predict",
                json=self.valid_transaction(),
                headers=self.csrf_headers(),
            ).status_code,
            401,
        )

    def test_csrf_is_required_and_cors_credentials_are_restricted(self):
        response = self.client.post("/auth/logout")
        self.assertEqual(response.status_code, 400)
        self.assertIn("CSRF", response.get_json()["error"])

        allowed = self.client.get(
            "/auth/session",
            headers={"Origin": "http://127.0.0.1:5173"},
        )
        self.assertEqual(
            allowed.headers["Access-Control-Allow-Origin"],
            "http://127.0.0.1:5173",
        )
        self.assertEqual(
            allowed.headers["Access-Control-Allow-Credentials"],
            "true",
        )
        blocked = self.client.get(
            "/auth/session",
            headers={"Origin": "https://not-allowed.example"},
        )
        self.assertNotIn("Access-Control-Allow-Origin", blocked.headers)

    def test_authentication_rate_limit(self):
        limited_client = self.app.test_client()
        limited_client.environ_base["REMOTE_ADDR"] = "198.51.100.44"
        token = self.fetch_csrf_token(limited_client)
        headers = {"X-CSRFToken": token}
        responses = [
            limited_client.post(
                "/auth/login",
                json={"email": "unknown@example.test", "password": "invalid"},
                headers=headers,
            )
            for _ in range(6)
        ]
        self.assertEqual([response.status_code for response in responses[:5]], [401] * 5)
        self.assertEqual(responses[5].status_code, 429)

    def test_status_health_and_model_schema(self):
        homepage = self.client.get("/")
        self.assertEqual(homepage.status_code, 200)
        self.assertIn(b"FraudLens", homepage.data)
        self.assertIn(
            "script-src 'self'",
            homepage.headers["Content-Security-Policy"],
        )
        self.assertTrue(
            (Path(self.temporary_directory.name) / "sessions").is_dir()
        )
        homepage.close()

        status = self.client.get("/api/status")
        self.assertEqual(status.status_code, 200)
        self.assertEqual(status.get_json()["status"], "running")

        for page in ("/login.html", "/register.html", "/js/auth.js"):
            response = self.client.get(page)
            self.assertEqual(response.status_code, 200)
            response.close()

        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.get_json()["database"], "available")
        self.assertEqual(response.get_json()["model"], "loaded")

        service = self.app.extensions["model_service"]
        self.assertEqual(len(service.feature_names), 30)
        self.assertEqual(
            tuple(service.model.feature_names_in_),
            tuple(service.feature_names),
        )
        self.assertEqual(tuple(service.scaled_columns), ("Time", "Amount"))

    def test_valid_transaction_predicts_and_persists_for_owner(self):
        response = self.client.post(
            "/predict",
            json=self.valid_transaction(),
            headers=self.csrf_headers(),
        )
        body = response.get_json()

        self.assertEqual(response.status_code, 200)
        self.assertTrue(body["success"])
        self.assertIn(body["prediction"], (0, 1))
        self.assertGreaterEqual(body["fraud_probability"], 0)
        self.assertLessEqual(body["fraud_probability"], 1)
        self.assertEqual(body["threshold_used"], 0.5)
        self.assertIn("not proof", body["message"])

        connection = sqlite3.connect(str(self.database_path))
        try:
            row = connection.execute(
                "SELECT user_id, transaction_time, amount, prediction, "
                "fraud_probability FROM transactions"
            ).fetchone()
        finally:
            connection.close()
        self.assertIsNotNone(row)
        self.assertIsInstance(row[0], int)
        self.assertEqual(row[1:3], (10000.0, 150.0))
        self.assertEqual(row[3], body["prediction"])
        self.assertAlmostEqual(row[4], body["fraud_probability"])

    def test_missing_extra_invalid_and_negative_values_are_rejected(self):
        missing = self.valid_transaction()
        missing.pop("V28")
        response = self.client.post(
            "/predict",
            json=missing,
            headers=self.csrf_headers(),
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("V28", response.get_json()["error"])

        extra = self.valid_transaction()
        extra["card_number"] = 123456
        response = self.client.post(
            "/predict",
            json=extra,
            headers=self.csrf_headers(),
        )
        self.assertEqual(response.status_code, 400)
        self.assertIn("card_number", response.get_json()["error"])

        for field, invalid_value in (
            ("Amount", "150"),
            ("Amount", True),
            ("Amount", float("nan")),
            ("Amount", float("inf")),
            ("Amount", -1),
            ("Time", -1),
        ):
            with self.subTest(field=field, value=invalid_value):
                transaction = self.valid_transaction()
                transaction[field] = invalid_value
                response = self.client.post(
                    "/predict",
                    json=transaction,
                    headers=self.csrf_headers(),
                )
                self.assertEqual(response.status_code, 400)

    def test_dashboard_history_detail_and_csv_use_account_records(self):
        response = self.client.post(
            "/predict",
            json=self.valid_transaction(),
            headers=self.csrf_headers(),
        )
        self.assertEqual(response.status_code, 200)

        dashboard = self.client.get("/api/dashboard-summary").get_json()
        self.assertEqual(dashboard["summary"]["total_transactions"], 1)
        self.assertEqual(dashboard["summary"]["genuine_transactions"], 1)

        history = self.client.get("/api/transactions")
        self.assertEqual(history.status_code, 200)
        item = history.get_json()["items"][0]
        self.assertEqual(item["amount"], 150.0)
        self.assertIn(item["risk_category"], {"Low", "Elevated", "High"})

        detail = self.client.get("/api/transactions/{}".format(item["id"]))
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(
            detail.get_json()["transaction"]["id"],
            item["id"],
        )

        export = self.client.get("/api/transactions/export.csv")
        self.assertEqual(export.status_code, 200)
        self.assertIn("text/csv", export.content_type)
        self.assertIn("transaction_id,created_at,amount", export.get_data(as_text=True))

    def test_account_isolation_and_legacy_rows_are_not_exposed(self):
        self.client.post(
            "/predict",
            json=self.valid_transaction(),
            headers=self.csrf_headers(),
        )
        second_user_id = database.create_user(
            self.database_path,
            "Other Analyst",
            "other@example.test",
            generate_password_hash("another-secure-password-54"),
        )
        database.store_prediction(
            self.database_path,
            second_user_id,
            1,
            999,
            1,
            0.9,
        )
        other_transaction_id = database.get_transactions(
            self.database_path,
            second_user_id,
        )["items"][0]["id"]
        self.assertEqual(
            self.client.get("/api/dashboard-summary").get_json()["summary"][
                "total_transactions"
            ],
            1,
        )
        self.assertEqual(
            self.client.get("/api/transactions").get_json()["pagination"][
                "total_items"
            ],
            1,
        )
        self.assertEqual(
            self.client.get(
                "/api/transactions/{}".format(other_transaction_id)
            ).status_code,
            404,
        )

    def test_date_filters_and_invalid_ranges(self):
        self.client.post(
            "/predict",
            json=self.valid_transaction(),
            headers=self.csrf_headers(),
        )
        filtered = self.client.get(
            "/api/dashboard-summary?date_from=2030-01-01&date_to=2030-01-02"
        )
        self.assertEqual(filtered.status_code, 200)
        self.assertEqual(
            filtered.get_json()["summary"]["total_transactions"],
            0,
        )
        invalid = self.client.get(
            "/api/transactions?date_from=2030-02-01&date_to=2030-01-01"
        )
        self.assertEqual(invalid.status_code, 400)

    def test_model_evaluation_returns_saved_results_not_retrained_metrics(self):
        response = self.client.get("/api/model-evaluation")
        body = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(body["prediction_threshold"], 0.5)
        self.assertEqual(body["metrics"]["pr_auc"], 0.8011957643870846)
        self.assertIn("impurity-based", body["feature_importance_method"])
        self.assertEqual(len(body["feature_importance"]), 30)

    def test_shap_explanation_matches_probability_without_saving_features(self):
        response = self.client.post(
            "/api/model-explain",
            json=self.valid_transaction(),
            headers=self.csrf_headers(),
        )
        body = response.get_json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(body["contributions"]), 30)
        self.assertAlmostEqual(
            body["base_value"] + body["contribution_sum"],
            body["fraud_probability"],
            places=5,
        )
        self.assertIn("anonymized PCA", body["note"])
        self.assertEqual(
            self.client.get("/api/dashboard-summary").get_json()["summary"][
                "total_transactions"
            ],
            0,
        )

    def test_threshold_uses_saved_configuration(self):
        with Path(Config.MODEL_CONFIG_PATH).open(
            "r", encoding="utf-8"
        ) as config_file:
            model_config = json.load(config_file)
        model_config["prediction_threshold"] = 0.4

        with tempfile.TemporaryDirectory() as temporary_directory:
            config_path = Path(temporary_directory) / "model_config.json"
            config_path.write_text(json.dumps(model_config), encoding="utf-8")
            service = ModelService(
                Config.MODEL_PATH,
                Config.SCALER_PATH,
                config_path,
            )

        self.assertEqual(service.threshold, 0.4)

    def test_model_configuration_migration_preserves_legacy_rows(self):
        legacy_path = Path(self.temporary_directory.name) / "legacy.db"
        connection = sqlite3.connect(str(legacy_path))
        try:
            connection.execute(
                """
                CREATE TABLE transactions (
                    id INTEGER PRIMARY KEY,
                    transaction_time REAL NOT NULL,
                    amount REAL NOT NULL,
                    prediction INTEGER NOT NULL,
                    fraud_probability REAL NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            connection.execute(
                "INSERT INTO transactions "
                "(transaction_time, amount, prediction, fraud_probability) "
                "VALUES (10, 25, 0, 0.1)"
            )
            connection.commit()
        finally:
            connection.close()
        database.initialize_database(legacy_path)
        connection = sqlite3.connect(str(legacy_path))
        try:
            columns = {
                row[1] for row in connection.execute("PRAGMA table_info(transactions)")
            }
            row = connection.execute(
                "SELECT user_id, amount FROM transactions"
            ).fetchone()
        finally:
            connection.close()
        self.assertIn("user_id", columns)
        self.assertEqual(row, (None, 25.0))


if __name__ == "__main__":
    unittest.main()
