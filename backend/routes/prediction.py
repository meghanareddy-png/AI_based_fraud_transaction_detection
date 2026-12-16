"""Health, prediction, monitoring, and evaluation API endpoints."""

import csv
import io
import sqlite3
from datetime import date
from pathlib import Path

from flask import (
    Blueprint,
    Response,
    current_app,
    jsonify,
    request,
    send_file,
    stream_with_context,
)

from backend import database
from backend.auth import current_user_id, login_required
from backend.extensions import limiter
from backend.services.model_service import (
    InvalidTransactionError,
    ModelExplainabilityError,
)


api = Blueprint("api", __name__)


def _date_filters():
    date_from = request.args.get("date_from") or None
    date_to = request.args.get("date_to") or None
    for label, value in (("date_from", date_from), ("date_to", date_to)):
        if value is not None:
            try:
                parsed = date.fromisoformat(value)
            except ValueError:
                raise ValueError("{} must use YYYY-MM-DD format.".format(label))
            if parsed.isoformat() != value:
                raise ValueError("{} must use YYYY-MM-DD format.".format(label))
    if date_from and date_to and date_from > date_to:
        raise ValueError("date_from must not be later than date_to.")
    return date_from, date_to


def _optional_prediction():
    value = request.args.get("prediction")
    if value in (None, ""):
        return None
    if value not in {"0", "1"}:
        raise ValueError("Prediction filter must be 0 or 1.")
    return int(value)


def _risk_category(probability):
    """Keep probability bands separate from the model's binary threshold."""
    if probability >= 0.75:
        return "High"
    if probability >= 0.25:
        return "Elevated"
    return "Low"


def _with_risk_category(transaction):
    return {
        **transaction,
        "risk_category": _risk_category(transaction["fraud_probability"]),
    }


@api.get("/api/status")
def status():
    """Return a simple API status response."""
    return jsonify(
        {
            "success": True,
            "status": "running",
            "message": "Fraud detection API is running.",
        }
    )


@api.get("/health")
def health():
    """Check that the model service and SQLite database are available."""
    model_service = current_app.extensions.get("model_service")
    if model_service is None:
        return jsonify(
            {"success": False, "status": "unhealthy", "model": "unavailable"}
        ), 503

    try:
        database.check_database(current_app.config["DATABASE_PATH"])
    except sqlite3.Error:
        current_app.logger.exception("Database health check failed.")
        return jsonify(
            {
                "success": False,
                "status": "unhealthy",
                "model": "loaded",
                "database": "unavailable",
            }
        ), 503

    return jsonify(
        {
            "success": True,
            "status": "healthy",
            "model": "loaded",
            "database": "available",
        }
    )


@api.post("/predict")
@limiter.limit("60 per minute")
@login_required
def predict():
    """Validate, classify, and persist one transaction for this account."""
    if not request.is_json:
        return jsonify(
            {
                "success": False,
                "error": "Content-Type must be application/json.",
            }
        ), 415

    model_service = current_app.extensions["model_service"]
    try:
        transaction = model_service.validate_transaction(request.get_json())
    except InvalidTransactionError as error:
        return jsonify({"success": False, "error": str(error)}), 400

    result = model_service.predict(transaction)
    database.store_prediction(
        current_app.config["DATABASE_PATH"],
        current_user_id(),
        transaction["Time"],
        transaction["Amount"],
        result["prediction"],
        result["fraud_probability"],
    )
    return jsonify({"success": True, **result})


@api.get("/api/dashboard-summary")
@login_required
def dashboard_summary():
    """Return account-scoped statistics from SQLite."""
    try:
        date_from, date_to = _date_filters()
    except ValueError as error:
        return jsonify({"success": False, "error": str(error)}), 400
    summary = database.get_dashboard_summary(
        current_app.config["DATABASE_PATH"],
        current_user_id(),
        date_from=date_from,
        date_to=date_to,
    )
    return jsonify({"success": True, **summary})


def _history_arguments():
    try:
        page = int(request.args.get("page", "1"))
        per_page = int(request.args.get("per_page", "10"))
    except ValueError:
        raise ValueError("Page values must be integers.")
    if page < 1 or per_page < 1 or per_page > 100:
        raise ValueError("Page must be positive and per_page must be 1-100.")

    search = request.args.get("q", "").strip()
    if len(search) > 100:
        raise ValueError("Search text must be 100 characters or fewer.")
    prediction = _optional_prediction()
    date_from, date_to = _date_filters()
    sort_by = request.args.get("sort_by", "created_at")
    sort_order = request.args.get("sort_order", "desc").lower()
    return page, per_page, search, prediction, sort_by, sort_order, date_from, date_to


@api.get("/api/transactions")
@login_required
def transaction_history():
    """Return searchable and paginated prediction history for this account."""
    try:
        (
            page,
            per_page,
            search,
            prediction,
            sort_by,
            sort_order,
            date_from,
            date_to,
        ) = _history_arguments()
        result = database.get_transactions(
            current_app.config["DATABASE_PATH"],
            current_user_id(),
            page=page,
            per_page=per_page,
            search=search,
            prediction=prediction,
            sort_by=sort_by,
            sort_order=sort_order,
            date_from=date_from,
            date_to=date_to,
        )
    except ValueError as error:
        return jsonify({"success": False, "error": str(error)}), 400

    result["items"] = [
        _with_risk_category(item) for item in result["items"]
    ]
    return jsonify({"success": True, **result})


@api.get("/api/transactions/export.csv")
@login_required
def export_transactions():
    """Stream filtered account-owned prediction history as a CSV download."""
    try:
        search = request.args.get("q", "").strip()
        if len(search) > 100:
            raise ValueError("Search text must be 100 characters or fewer.")
        prediction = _optional_prediction()
        date_from, date_to = _date_filters()
    except ValueError as error:
        return jsonify({"success": False, "error": str(error)}), 400

    def generate_csv():
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(
            [
                "transaction_id",
                "created_at",
                "amount",
                "prediction",
                "fraud_probability",
                "risk_category",
            ]
        )
        yield buffer.getvalue()
        for item in database.iter_transactions(
            current_app.config["DATABASE_PATH"],
            current_user_id(),
            search=search,
            prediction=prediction,
            date_from=date_from,
            date_to=date_to,
        ):
            buffer.seek(0)
            buffer.truncate(0)
            writer.writerow(
                [
                    item["id"],
                    item["created_at"],
                    item["amount"],
                    item["prediction"],
                    item["fraud_probability"],
                    _risk_category(item["fraud_probability"]),
                ]
            )
            yield buffer.getvalue()

    return Response(
        stream_with_context(generate_csv()),
        mimetype="text/csv",
        headers={
            "Content-Disposition": 'attachment; filename="fraudlens-history.csv"'
        },
    )


@api.get("/api/transactions/<int:transaction_id>")
@login_required
def transaction_detail(transaction_id):
    """Return a minimal transaction record only to its owning account."""
    transaction = database.get_transaction(
        current_app.config["DATABASE_PATH"],
        current_user_id(),
        transaction_id,
    )
    if transaction is None:
        return jsonify(
            {"success": False, "error": "Transaction not found."}
        ), 404
    return jsonify(
        {"success": True, "transaction": _with_risk_category(transaction)}
    )


@api.get("/api/model-evaluation")
@login_required
def model_evaluation():
    """Return the saved, one-time held-out evaluation and model metadata."""
    model_service = current_app.extensions["model_service"]
    metrics = model_service.model_config.get("final_test_metrics")
    if not isinstance(metrics, dict):
        return jsonify(
            {"success": False, "error": "Saved evaluation metrics are unavailable."}
        ), 503

    importances = getattr(
        model_service.model,
        "feature_importances_",
        None,
    )
    feature_importance = []
    if importances is not None:
        feature_importance = [
            {"feature": feature, "importance": float(importance)}
            for feature, importance in sorted(
                zip(model_service.feature_names, importances),
                key=lambda item: item[1],
                reverse=True,
            )
        ]
    return jsonify(
        {
            "success": True,
            "model_name": model_service.model_config["model_name"],
            "prediction_threshold": model_service.threshold,
            "feature_names": model_service.feature_names,
            "scaled_columns": model_service.scaled_columns,
            "metrics": metrics,
            "feature_importance": feature_importance,
            "feature_importance_method": (
                "Random Forest impurity-based importance; descriptive, not "
                "causal and not a per-transaction explanation."
            ),
            "evaluation_source": "Saved final test evaluation from model_config.json.",
        }
    )


@api.post("/api/model-explain")
@limiter.limit("10 per minute")
@login_required
def explain_prediction():
    """Return local SHAP contributions without persisting input features."""
    if not request.is_json:
        return jsonify(
            {
                "success": False,
                "error": "Content-Type must be application/json.",
            }
        ), 415
    model_service = current_app.extensions["model_service"]
    try:
        transaction = model_service.validate_transaction(request.get_json())
        explanation = model_service.explain(transaction)
    except InvalidTransactionError as error:
        return jsonify({"success": False, "error": str(error)}), 400
    except ModelExplainabilityError as error:
        current_app.logger.warning("Model explanation unavailable: %s", error)
        return jsonify(
            {"success": False, "error": str(error)}
        ), 503
    return jsonify({"success": True, **explanation})


@api.get("/api/model-evaluation/precision-recall-curve")
@login_required
def precision_recall_curve_image():
    """Serve the existing evaluation plot without exposing model artifacts."""
    plot_path = Path(current_app.config["PRECISION_RECALL_PLOT_PATH"])
    if not plot_path.is_file():
        return jsonify(
            {"success": False, "error": "Precision-recall plot is unavailable."}
        ), 404
    return send_file(plot_path, mimetype="image/png", conditional=True)
