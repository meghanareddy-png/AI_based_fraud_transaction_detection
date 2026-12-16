"""SQLite persistence for accounts and account-owned predictions."""

from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path
import sqlite3


@contextmanager
def _connection(database_path):
    path = Path(database_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(path), timeout=5)
    try:
        yield connection
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()


def initialize_database(database_path):
    """Create tables and add ownership to an existing transaction table."""
    with _connection(database_path) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE COLLATE NOCASE,
                password_hash TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER REFERENCES users(id),
                transaction_time REAL NOT NULL,
                amount REAL NOT NULL,
                prediction INTEGER NOT NULL CHECK (prediction IN (0, 1)),
                fraud_probability REAL NOT NULL
                    CHECK (fraud_probability >= 0 AND fraud_probability <= 1),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )
            """
        )
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(transactions)")
        }
        if "user_id" not in columns:
            connection.execute(
                "ALTER TABLE transactions ADD COLUMN user_id INTEGER "
                "REFERENCES users(id)"
            )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_transactions_user_created "
            "ON transactions(user_id, created_at DESC)"
        )


def create_user(database_path, full_name, email, password_hash):
    """Create an account and return its database ID."""
    with _connection(database_path) as connection:
        cursor = connection.execute(
            """
            INSERT INTO users (full_name, email, password_hash)
            VALUES (?, ?, ?)
            """,
            (full_name, email, password_hash),
        )
        return int(cursor.lastrowid)


def get_user_by_email(database_path, email):
    """Find an account by its normalized email address."""
    with _connection(database_path) as connection:
        row = connection.execute(
            """
            SELECT id, full_name, email, password_hash
            FROM users WHERE email = ? COLLATE NOCASE
            """,
            (email,),
        ).fetchone()
    if row is None:
        return None
    return {
        "id": int(row[0]),
        "full_name": row[1],
        "email": row[2],
        "password_hash": row[3],
    }


def get_user_by_id(database_path, user_id):
    """Return only the public account details needed by the current session."""
    with _connection(database_path) as connection:
        row = connection.execute(
            "SELECT id, full_name, email FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
    if row is None:
        return None
    return {"id": int(row[0]), "full_name": row[1], "email": row[2]}


def store_prediction(
    database_path,
    user_id,
    transaction_time,
    amount,
    prediction,
    fraud_probability,
):
    """Persist only the transaction values needed for history and analytics."""
    with _connection(database_path) as connection:
        connection.execute(
            """
            INSERT INTO transactions (
                user_id, transaction_time, amount, prediction,
                fraud_probability
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                user_id,
                transaction_time,
                amount,
                prediction,
                fraud_probability,
            ),
        )


def check_database(database_path):
    """Raise a SQLite error if the database cannot answer a basic query."""
    with _connection(database_path) as connection:
        connection.execute("SELECT 1").fetchone()


def _transaction_filters(user_id, date_from=None, date_to=None):
    conditions = ["user_id = ?"]
    parameters = [user_id]
    if date_from:
        conditions.append("created_at >= ?")
        parameters.append("{} 00:00:00".format(date_from))
    if date_to:
        conditions.append("created_at < ?")
        exclusive_end = date.fromisoformat(date_to) + timedelta(days=1)
        parameters.append("{} 00:00:00".format(exclusive_end.isoformat()))
    return " AND ".join(conditions), parameters


def get_dashboard_summary(
    database_path,
    user_id,
    date_from=None,
    date_to=None,
):
    """Return account-scoped aggregates, optionally for an inclusive date range."""
    where_clause, parameters = _transaction_filters(
        user_id,
        date_from=date_from,
        date_to=date_to,
    )
    trend_where = where_clause
    trend_parameters = list(parameters)
    if not date_from and not date_to:
        trend_where += " AND created_at >= datetime('now', '-13 days')"

    with _connection(database_path) as connection:
        counts = connection.execute(
            """
            SELECT
                COUNT(*),
                COALESCE(SUM(CASE WHEN prediction = 0 THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN prediction = 1 THEN 1 ELSE 0 END), 0)
            FROM transactions
            WHERE {}
            """.format(where_clause),
            parameters,
        ).fetchone()
        daily_rows = connection.execute(
            """
            SELECT
                date(created_at),
                COUNT(*),
                SUM(CASE WHEN prediction = 0 THEN 1 ELSE 0 END),
                SUM(CASE WHEN prediction = 1 THEN 1 ELSE 0 END)
            FROM transactions
            WHERE {}
            GROUP BY date(created_at)
            ORDER BY date(created_at)
            """.format(trend_where),
            trend_parameters,
        ).fetchall()
        probability_counts = connection.execute(
            """
            SELECT
                COALESCE(SUM(CASE WHEN fraud_probability < 0.10 THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN fraud_probability >= 0.10 AND fraud_probability < 0.25 THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN fraud_probability >= 0.25 AND fraud_probability < 0.50 THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN fraud_probability >= 0.50 AND fraud_probability < 0.75 THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN fraud_probability >= 0.75 AND fraud_probability < 0.90 THEN 1 ELSE 0 END), 0),
                COALESCE(SUM(CASE WHEN fraud_probability >= 0.90 THEN 1 ELSE 0 END), 0)
            FROM transactions
            WHERE {}
            """.format(where_clause),
            parameters,
        ).fetchone()

    total, not_flagged, flagged = (int(value) for value in counts)
    return {
        "summary": {
            "total_transactions": total,
            "genuine_transactions": not_flagged,
            "fraudulent_transactions": flagged,
            "fraud_rate": round(flagged / total * 100, 2) if total else 0.0,
        },
        "daily_trend": [
            {
                "date": row[0],
                "total": int(row[1]),
                "genuine": int(row[2] or 0),
                "fraudulent": int(row[3] or 0),
            }
            for row in daily_rows
        ],
        "probability_distribution": [
            {"label": label, "count": int(count)}
            for label, count in zip(
                ("0-10%", "10-25%", "25-50%", "50-75%", "75-90%", "90-100%"),
                probability_counts,
            )
        ],
    }


def get_transactions(
    database_path,
    user_id,
    page=1,
    per_page=10,
    search="",
    prediction=None,
    sort_by="created_at",
    sort_order="desc",
    date_from=None,
    date_to=None,
):
    """Return a validated, paginated slice owned by one account."""
    sort_columns = {
        "id": "id",
        "created_at": "created_at",
        "amount": "amount",
        "prediction": "prediction",
        "fraud_probability": "fraud_probability",
    }
    if sort_by not in sort_columns:
        raise ValueError("Unsupported transaction sort field.")
    if sort_order not in {"asc", "desc"}:
        raise ValueError("Sort order must be 'asc' or 'desc'.")

    where_clause, parameters = _transaction_filters(
        user_id,
        date_from=date_from,
        date_to=date_to,
    )
    conditions = [where_clause]
    if search:
        conditions.append(
            "(CAST(id AS TEXT) LIKE ? OR CAST(amount AS TEXT) LIKE ?)"
        )
        search_pattern = "%{}%".format(search)
        parameters.extend((search_pattern, search_pattern))
    if prediction is not None:
        conditions.append("prediction = ?")
        parameters.append(prediction)
    where_clause = " WHERE " + " AND ".join(conditions)

    with _connection(database_path) as connection:
        total_items = connection.execute(
            "SELECT COUNT(*) FROM transactions" + where_clause,
            parameters,
        ).fetchone()[0]
        rows = connection.execute(
            """
            SELECT id, transaction_time, amount, prediction,
                   fraud_probability, created_at
            FROM transactions
            """
            + where_clause
            + " ORDER BY {} {} LIMIT ? OFFSET ?".format(
                sort_columns[sort_by],
                sort_order.upper(),
            ),
            parameters + [per_page, (page - 1) * per_page],
        ).fetchall()

    total_pages = (total_items + per_page - 1) // per_page if total_items else 0
    return {
        "items": [
            {
                "id": int(row[0]),
                "transaction_time": float(row[1]),
                "amount": float(row[2]),
                "prediction": int(row[3]),
                "fraud_probability": float(row[4]),
                "created_at": row[5],
            }
            for row in rows
        ],
        "pagination": {
            "page": page,
            "per_page": per_page,
            "total_items": int(total_items),
            "total_pages": total_pages,
        },
    }


def get_transaction(database_path, user_id, transaction_id):
    """Return one transaction only when it belongs to the requesting account."""
    with _connection(database_path) as connection:
        row = connection.execute(
            """
            SELECT id, transaction_time, amount, prediction,
                   fraud_probability, created_at
            FROM transactions
            WHERE id = ? AND user_id = ?
            """,
            (transaction_id, user_id),
        ).fetchone()
    if row is None:
        return None
    return {
        "id": int(row[0]),
        "transaction_time": float(row[1]),
        "amount": float(row[2]),
        "prediction": int(row[3]),
        "fraud_probability": float(row[4]),
        "created_at": row[5],
    }


def iter_transactions(
    database_path,
    user_id,
    search="",
    prediction=None,
    date_from=None,
    date_to=None,
):
    """Yield account-owned records for CSV export without loading all rows."""
    where_clause, parameters = _transaction_filters(
        user_id,
        date_from=date_from,
        date_to=date_to,
    )
    conditions = [where_clause]
    if search:
        conditions.append(
            "(CAST(id AS TEXT) LIKE ? OR CAST(amount AS TEXT) LIKE ?)"
        )
        search_pattern = "%{}%".format(search)
        parameters.extend((search_pattern, search_pattern))
    if prediction is not None:
        conditions.append("prediction = ?")
        parameters.append(prediction)

    with _connection(database_path) as connection:
        cursor = connection.execute(
            """
            SELECT id, transaction_time, amount, prediction,
                   fraud_probability, created_at
            FROM transactions
            WHERE {}
            ORDER BY created_at DESC, id DESC
            """.format(" AND ".join(conditions)),
            parameters,
        )
        for row in cursor:
            yield {
                "id": int(row[0]),
                "transaction_time": float(row[1]),
                "amount": float(row[2]),
                "prediction": int(row[3]),
                "fraud_probability": float(row[4]),
                "created_at": row[5],
            }
