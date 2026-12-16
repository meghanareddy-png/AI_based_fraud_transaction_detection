"""Select a fraud threshold on validation data and evaluate the final model."""

import json
import os
from pathlib import Path
import tempfile

import joblib
import matplotlib.pyplot as plt
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
)
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler


PROJECT_FOLDER = Path(__file__).resolve().parent
DATASET_PATH = PROJECT_FOLDER / "dataset" / "creditcard.csv"
MODEL_FOLDER = PROJECT_FOLDER / "model"
MODEL_PATH = MODEL_FOLDER / "fraud_model.pkl"
SCALER_PATH = MODEL_FOLDER / "scaler.pkl"
MODEL_CONFIG_PATH = MODEL_FOLDER / "model_config.json"
PLOT_FOLDER = PROJECT_FOLDER / "plots"

TEST_SIZE = 0.2
OUTER_RANDOM_STATE = 42
VALIDATION_SIZE = 0.2
VALIDATION_RANDOM_STATE = 42
THRESHOLDS = [0.5, 0.4, 0.3, 0.2, 0.1]
SCALED_COLUMNS = ["Time", "Amount"]
RANDOM_FOREST_CONFIGURATION = {
    "n_estimators": 100,
    "random_state": 42,
    "class_weight": "balanced",
    "n_jobs": -1,
}


def create_model():
    """Create the same Random Forest configuration used by the project."""
    return RandomForestClassifier(**RANDOM_FOREST_CONFIGURATION)


def scale_columns(features, scaler, columns):
    """Return a copy with only the requested columns transformed."""
    scaled_features = features.copy()
    scaled_features.loc[:, columns] = scaler.transform(
        features.loc[:, columns]
    )
    return scaled_features


def evaluate_validation_thresholds(labels, fraud_probabilities):
    """Calculate metrics for candidate thresholds on validation data only."""
    results = []
    for threshold in THRESHOLDS:
        predictions = (fraud_probabilities >= threshold).astype(int)
        results.append(
            {
                "threshold": threshold,
                "precision": precision_score(
                    labels, predictions, zero_division=0
                ),
                "recall": recall_score(labels, predictions, zero_division=0),
                "f1_score": f1_score(labels, predictions, zero_division=0),
                "confusion_matrix": confusion_matrix(
                    labels, predictions, labels=[0, 1]
                ).tolist(),
            }
        )
    return results


def save_precision_recall_plot(labels, fraud_probabilities, average_precision):
    """Save a precision-recall plot for the final test evaluation."""
    precision_values, recall_values, _ = precision_recall_curve(
        labels, fraud_probabilities
    )
    PLOT_FOLDER.mkdir(parents=True, exist_ok=True)
    plot_path = PLOT_FOLDER / "precision_recall_curve.png"

    plt.figure(figsize=(8, 6))
    plt.plot(
        recall_values,
        precision_values,
        label="Model (Average Precision = {:.4f})".format(average_precision),
    )
    plt.axhline(
        labels.mean(),
        color="gray",
        linestyle="--",
        label="Fraud prevalence baseline ({:.4f})".format(labels.mean()),
    )
    plt.xlabel("Recall (fraction of fraud detected)")
    plt.ylabel("Precision (fraction of alerts that are fraud)")
    plt.title("Precision-Recall Curve")
    plt.xlim(0, 1)
    plt.ylim(0, 1.05)
    plt.grid(True, alpha=0.3)
    plt.legend(loc="best")
    plt.tight_layout()
    try:
        plt.savefig(plot_path, dpi=150)
    except OSError as error:
        raise OSError(
            "Could not save the precision-recall plot to {}: {}".format(
                plot_path, error
            )
        ) from error
    finally:
        plt.close()
    return plot_path


def save_final_artifacts(model, scaler, model_configuration):
    """Stage all outputs, then replace the existing artifacts."""
    MODEL_FOLDER.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(
        prefix="phase4-", dir=str(MODEL_FOLDER)
    ) as temporary_folder:
        temporary_folder = Path(temporary_folder)
        staged_model = temporary_folder / MODEL_PATH.name
        staged_scaler = temporary_folder / SCALER_PATH.name
        staged_configuration = temporary_folder / MODEL_CONFIG_PATH.name

        joblib.dump(model, staged_model)
        joblib.dump(scaler, staged_scaler)
        with staged_configuration.open("w", encoding="utf-8") as config_file:
            json.dump(model_configuration, config_file, indent=2)
            config_file.write("\n")

        # Do not replace working artifacts until all staged files were written.
        os.replace(str(staged_model), str(MODEL_PATH))
        os.replace(str(staged_scaler), str(SCALER_PATH))
        os.replace(str(staged_configuration), str(MODEL_CONFIG_PATH))


def main():
    """Run the validation-based threshold selection and final test evaluation."""
    if not DATASET_PATH.is_file():
        raise FileNotFoundError(
            "Dataset not found. Expected it at: {}".format(DATASET_PATH)
        )

    data = pd.read_csv(DATASET_PATH)
    if "Class" not in data.columns:
        raise ValueError("The dataset must contain a 'Class' target column.")

    original_row_count = len(data)
    data = data.drop_duplicates()
    removed_duplicates = original_row_count - len(data)
    features = data.drop("Class", axis=1)
    labels = data["Class"]
    feature_names = list(features.columns)

    if len(feature_names) != 30:
        raise ValueError(
            "Expected 30 input features, but found {}.".format(
                len(feature_names)
            )
        )
    if not set(SCALED_COLUMNS).issubset(feature_names):
        raise ValueError("The dataset must contain Time and Amount features.")

    # First hold out the original test set; do not use it to pick a threshold.
    X_train, X_test, y_train, y_test = train_test_split(
        features,
        labels,
        test_size=TEST_SIZE,
        random_state=OUTER_RANDOM_STATE,
        stratify=labels,
    )

    # Create a validation split only from the original training partition.
    X_model_train, X_validation, y_model_train, y_validation = train_test_split(
        X_train,
        y_train,
        test_size=VALIDATION_SIZE,
        random_state=VALIDATION_RANDOM_STATE,
        stratify=y_train,
    )

    validation_scaler = StandardScaler()
    validation_scaler.fit(X_model_train.loc[:, SCALED_COLUMNS])
    X_model_train_scaled = scale_columns(
        X_model_train,
        validation_scaler,
        SCALED_COLUMNS,
    )
    X_validation_scaled = scale_columns(
        X_validation,
        validation_scaler,
        SCALED_COLUMNS,
    )
    validation_model = create_model()
    validation_model.fit(X_model_train_scaled, y_model_train)
    fraud_class_index = list(validation_model.classes_).index(1)
    validation_probabilities = validation_model.predict_proba(
        X_validation_scaled
    )[:, fraud_class_index]

    validation_results = evaluate_validation_thresholds(
        y_validation,
        validation_probabilities,
    )
    # Prefer the highest F1 score; ties favor precision, then the higher,
    # more conservative threshold.
    selected_result = max(
        validation_results,
        key=lambda result: (
            result["f1_score"],
            result["precision"],
            result["threshold"],
        ),
    )
    selected_threshold = selected_result["threshold"]

    print("VALIDATION THRESHOLD COMPARISON")
    print("=" * 72)
    print("Duplicate rows removed: {:,}".format(removed_duplicates))
    print(
        "Original training rows: {:,} | Validation rows: {:,}".format(
            len(y_train), len(y_validation)
        )
    )
    print(
        "{:>9} {:>10} {:>10} {:>10}".format(
            "Threshold", "Precision", "Recall", "F1-score"
        )
    )
    print("-" * 44)
    for result in validation_results:
        print(
            "{:>9.1f} {:>10.4f} {:>10.4f} {:>10.4f}".format(
                result["threshold"],
                result["precision"],
                result["recall"],
                result["f1_score"],
            )
        )
        print("  Confusion matrix [[TN, FP], [FN, TP]]:")
        print("  {}".format(result["confusion_matrix"]))
    print(
        "\nSelected threshold: {:.1f} (highest validation F1; ties use "
        "higher precision, then the higher threshold).".format(
            selected_threshold
        )
    )

    # Refit scaling and the model on the complete original training partition.
    final_scaler = StandardScaler()
    final_scaler.fit(X_train.loc[:, SCALED_COLUMNS])
    X_train_scaled = scale_columns(X_train, final_scaler, SCALED_COLUMNS)
    final_model = create_model()
    final_model.fit(X_train_scaled, y_train)

    # Touch the held-out test set only now, for one final probability evaluation.
    X_test_scaled = scale_columns(X_test, final_scaler, SCALED_COLUMNS)
    final_fraud_class_index = list(final_model.classes_).index(1)
    test_probabilities = final_model.predict_proba(X_test_scaled)[
        :, final_fraud_class_index
    ]
    test_predictions = (test_probabilities >= selected_threshold).astype(int)

    final_metrics = {
        "accuracy": accuracy_score(y_test, test_predictions),
        "precision": precision_score(
            y_test, test_predictions, zero_division=0
        ),
        "recall": recall_score(y_test, test_predictions, zero_division=0),
        "f1_score": f1_score(y_test, test_predictions, zero_division=0),
        "pr_auc": average_precision_score(y_test, test_probabilities),
        "confusion_matrix": confusion_matrix(
            y_test, test_predictions, labels=[0, 1]
        ).tolist(),
    }

    print("\nFINAL TEST EVALUATION (performed once)")
    print("=" * 72)
    print("Test rows: {:,} | Fraud cases: {:,}".format(
        len(y_test), int(y_test.sum())
    ))
    print("Selected threshold: {:.1f}".format(selected_threshold))
    print("Accuracy:  {:.4f}".format(final_metrics["accuracy"]))
    print("Precision: {:.4f}".format(final_metrics["precision"]))
    print("Recall:    {:.4f}".format(final_metrics["recall"]))
    print("F1-score:  {:.4f}".format(final_metrics["f1_score"]))
    print("PR-AUC:    {:.4f}".format(final_metrics["pr_auc"]))
    print("Confusion matrix [[TN, FP], [FN, TP]]:")
    print(final_metrics["confusion_matrix"])
    print(
        "\nA lower threshold can catch more fraud but may increase false "
        "alerts. F1 balances precision and recall; production costs may "
        "justify a different validation-based choice."
    )

    plot_path = save_precision_recall_plot(
        y_test,
        test_probabilities,
        final_metrics["pr_auc"],
    )

    model_configuration = {
        "model_name": "RandomForestClassifier",
        "prediction_threshold": selected_threshold,
        "feature_names": feature_names,
        "scaled_columns": SCALED_COLUMNS,
        "training_configuration": {
            "random_forest": RANDOM_FOREST_CONFIGURATION,
            "outer_split": {
                "test_size": TEST_SIZE,
                "random_state": OUTER_RANDOM_STATE,
                "stratified": True,
            },
            "validation_split": {
                "validation_size": VALIDATION_SIZE,
                "random_state": VALIDATION_RANDOM_STATE,
                "stratified": True,
            },
            "threshold_candidates": THRESHOLDS,
            "threshold_selection_metric": "F1-score",
            "threshold_tie_breakers": [
                "higher precision",
                "higher threshold",
            ],
            "threshold_selection_data": "validation subset of training data",
            "final_training_rows": len(y_train),
            "validation_model_training_rows": len(y_model_train),
            "validation_rows": len(y_validation),
            "test_rows": len(y_test),
        },
        "validation_threshold_results": validation_results,
        "final_test_metrics": final_metrics,
    }
    save_final_artifacts(final_model, final_scaler, model_configuration)

    print("\nFinal model, scaler, and configuration saved:")
    print("  {}".format(MODEL_PATH))
    print("  {}".format(SCALER_PATH))
    print("  {}".format(MODEL_CONFIG_PATH))
    print("Precision-Recall curve saved to: {}".format(plot_path))


if __name__ == "__main__":
    main()
