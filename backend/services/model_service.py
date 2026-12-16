"""Load and use the trained fraud model without retraining it."""

import math
import json
from pathlib import Path

import joblib
import pandas as pd


class InvalidTransactionError(ValueError):
    """Raised when a prediction request does not match the model input schema."""


class ModelExplainabilityError(RuntimeError):
    """Raised when an individual model explanation cannot be verified."""


class ModelService:
    """Validate transactions and produce predictions from saved artifacts."""

    def __init__(self, model_path, scaler_path, model_config_path):
        model_path = Path(model_path)
        scaler_path = Path(scaler_path)
        model_config_path = Path(model_config_path)
        if not model_path.is_file():
            raise FileNotFoundError(
                "Trained model file was not found: {}".format(model_path)
            )
        if not scaler_path.is_file():
            raise FileNotFoundError(
                "Saved scaler file was not found: {}".format(scaler_path)
            )
        if not model_config_path.is_file():
            raise FileNotFoundError(
                "Model configuration file was not found: {}".format(
                    model_config_path
                )
            )

        self.model = joblib.load(model_path)
        self.scaler = joblib.load(scaler_path)
        self._shap_explainer = None
        with model_config_path.open("r", encoding="utf-8") as config_file:
            model_config = json.load(config_file)

        if not isinstance(model_config, dict):
            raise ValueError("Model configuration must be a JSON object.")
        self.model_config = model_config
        required_config_fields = {
            "model_name",
            "prediction_threshold",
            "feature_names",
            "scaled_columns",
            "training_configuration",
        }
        missing_config_fields = required_config_fields - set(model_config)
        if missing_config_fields:
            raise ValueError(
                "Model configuration is missing required fields: {}.".format(
                    ", ".join(sorted(missing_config_fields))
                )
            )

        self.feature_names = model_config["feature_names"]
        self.scaled_columns = model_config["scaled_columns"]
        threshold = model_config["prediction_threshold"]
        if (
            not isinstance(self.feature_names, list)
            or len(self.feature_names) != 30
            or any(not isinstance(name, str) for name in self.feature_names)
            or len(set(self.feature_names)) != len(self.feature_names)
        ):
            raise ValueError(
                "Model configuration must list 30 unique feature names."
            )
        if (
            not isinstance(self.scaled_columns, list)
            or not self.scaled_columns
            or any(not isinstance(name, str) for name in self.scaled_columns)
            or len(set(self.scaled_columns)) != len(self.scaled_columns)
            or not set(self.scaled_columns).issubset(self.feature_names)
        ):
            raise ValueError(
                "Model configuration contains invalid scaled columns."
            )
        if (
            isinstance(threshold, bool)
            or not isinstance(threshold, (int, float))
            or not math.isfinite(float(threshold))
            or not 0 <= threshold <= 1
        ):
            raise ValueError(
                "Configured prediction threshold must be between 0 and 1."
            )
        if not isinstance(model_config["training_configuration"], dict):
            raise ValueError(
                "Model configuration must include its training settings."
            )
        self.threshold = float(threshold)

        if not callable(getattr(self.model, "predict_proba", None)):
            raise ValueError("The saved model must support predict_proba().")
        model_features = getattr(self.model, "feature_names_in_", None)
        if (
            model_features is None
            or tuple(model_features) != tuple(self.feature_names)
            or type(self.model).__name__ != model_config["model_name"]
        ):
            raise ValueError(
                "The saved model does not match the model name or feature "
                "order in model_config.json."
            )
        if 1 not in self.model.classes_:
            raise ValueError("The saved model must contain fraud class 1.")

        scaler_features = getattr(self.scaler, "feature_names_in_", None)
        if (
            scaler_features is None
            or tuple(scaler_features) != tuple(self.scaled_columns)
            or self.scaler.n_features_in_ != len(self.scaled_columns)
        ):
            raise ValueError(
                "The saved scaler feature order does not match "
                "model_config.json."
            )

    def validate_transaction(self, payload):
        """Check field names and values, then return values in model order."""
        if not isinstance(payload, dict):
            raise InvalidTransactionError("Request JSON must be an object.")

        provided_fields = set(payload)
        expected_fields = set(self.feature_names)
        missing_fields = sorted(expected_fields - provided_fields)
        extra_fields = sorted(provided_fields - expected_fields)

        if missing_fields or extra_fields:
            details = []
            if missing_fields:
                details.append("Missing fields: {}.".format(
                    ", ".join(missing_fields)
                ))
            if extra_fields:
                details.append("Unexpected fields: {}.".format(
                    ", ".join(extra_fields)
                ))
            raise InvalidTransactionError(" ".join(details))

        validated = {}
        for feature in self.feature_names:
            value = payload[feature]
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise InvalidTransactionError(
                    "Field '{}' must be a finite JSON number.".format(feature)
                )
            try:
                numeric_value = float(value)
            except (OverflowError, ValueError):
                raise InvalidTransactionError(
                    "Field '{}' must be a finite JSON number.".format(feature)
                ) from None
            if not math.isfinite(numeric_value):
                raise InvalidTransactionError(
                    "Field '{}' must be a finite JSON number.".format(feature)
                )
            validated[feature] = numeric_value

        if validated["Time"] < 0:
            raise InvalidTransactionError("Field 'Time' must be zero or greater.")
        if validated["Amount"] < 0:
            raise InvalidTransactionError(
                "Field 'Amount' must be zero or greater."
            )

        return validated

    def _feature_frame(self, validated_transaction):
        transaction_frame = pd.DataFrame(
            [validated_transaction],
            columns=self.feature_names,
        )
        scaled_values = self.scaler.transform(
            transaction_frame.loc[:, self.scaled_columns]
        )
        transaction_frame.loc[:, self.scaled_columns] = scaled_values
        return transaction_frame

    def predict(self, validated_transaction):
        """Scale Time and Amount and return the fraud probability and label."""
        transaction_frame = self._feature_frame(validated_transaction)

        probabilities = self.model.predict_proba(transaction_frame)[0]
        fraud_class_index = list(self.model.classes_).index(1)
        fraud_probability = float(probabilities[fraud_class_index])
        if not math.isfinite(fraud_probability):
            raise RuntimeError("The model returned an invalid probability.")

        prediction = int(fraud_probability >= self.threshold)
        if prediction == 1:
            transaction_status = "Potentially fraudulent"
        else:
            transaction_status = "No fraud signal detected"

        return {
            "prediction": prediction,
            "transaction_status": transaction_status,
            "fraud_probability": fraud_probability,
            "threshold_used": self.threshold,
            "message": (
                "This is a model assessment, not proof that the transaction "
                "is genuine or fraudulent."
            ),
        }

    def explain(self, validated_transaction):
        """Return verified SHAP contributions for fraud-class probability."""
        try:
            import numpy as np
            import shap
        except ImportError as error:
            raise ModelExplainabilityError(
                "SHAP is not installed in the active environment."
            ) from error

        if self._shap_explainer is None:
            self._shap_explainer = shap.TreeExplainer(self.model)

        transaction_frame = self._feature_frame(validated_transaction)
        explanation = self._shap_explainer(transaction_frame)
        values = np.asarray(explanation.values)
        base_values = np.asarray(explanation.base_values)
        fraud_class_index = list(self.model.classes_).index(1)

        if values.ndim == 3:
            if values.shape[0] != 1 or values.shape[1] != len(self.feature_names):
                raise ModelExplainabilityError(
                    "SHAP returned an unexpected feature contribution shape."
                )
            contributions = values[0, :, fraud_class_index]
            base_value = float(base_values.reshape(1, -1)[0, fraud_class_index])
        elif values.ndim == 2:
            if values.shape != (1, len(self.feature_names)):
                raise ModelExplainabilityError(
                    "SHAP returned an unexpected feature contribution shape."
                )
            contributions = values[0]
            base_value = float(base_values.reshape(-1)[0])
        else:
            raise ModelExplainabilityError(
                "SHAP returned an unsupported explanation shape."
            )

        predicted_probability = float(
            self.model.predict_proba(transaction_frame)[0][fraud_class_index]
        )
        reconstructed_probability = base_value + float(contributions.sum())
        if (
            not np.isfinite(contributions).all()
            or not math.isfinite(base_value)
            or abs(reconstructed_probability - predicted_probability) > 1e-5
        ):
            raise ModelExplainabilityError(
                "SHAP contributions did not match the model probability."
            )

        return {
            "base_value": base_value,
            "fraud_probability": predicted_probability,
            "contribution_sum": float(contributions.sum()),
            "reconstructed_probability": reconstructed_probability,
            "contributions": [
                {
                    "feature": feature,
                    "value": float(value),
                }
                for feature, value in zip(
                    self.feature_names,
                    contributions,
                )
            ],
            "method": "SHAP TreeExplainer for the saved Random Forest.",
            "note": (
                "Contributions describe this model output, not causation or "
                "proof. V1-V28 are anonymized PCA features."
            ),
        }
