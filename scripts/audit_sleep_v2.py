from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import accuracy_score, balanced_accuracy_score, cohen_kappa_score
from sklearn.metrics import f1_score


METRICS = {
    "accuracy": accuracy_score,
    "balanced_accuracy": balanced_accuracy_score,
    "macro_f1": lambda truth, prediction: f1_score(
        truth,
        prediction,
        labels=["WAKE", "N1", "N2", "N3", "REM"],
        average="macro",
        zero_division=0,
    ),
    "cohen_kappa": cohen_kappa_score,
}
PROBABILITY_COLUMNS = ["prob_wake", "prob_n1", "prob_n2", "prob_n3", "prob_rem"]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _metric_values(frame: pd.DataFrame, prediction_column: str) -> dict[str, float]:
    truth = frame["canonical_label"]
    prediction = frame[prediction_column]
    return {
        name: float(function(truth, prediction)) for name, function in METRICS.items()
    }


def audit(run_dir: Path) -> dict[str, object]:
    manifest = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
    verified_artifacts = 0
    for artifact in manifest["result_artifacts"]:
        path = run_dir / Path(artifact["path"]).name
        if (
            path.stat().st_size != artifact["bytes"]
            or _sha256(path) != artifact["sha256"]
        ):
            raise RuntimeError(f"Manifest mismatch: {path}")
        verified_artifacts += 1

    labels = pd.read_parquet(run_dir / "primary_epoch_labels.parquet")
    labels = labels[labels["included"].astype(bool)].copy()
    predictions = pd.read_parquet(run_dir / "predictions.parquet")
    probabilities = pd.read_parquet(run_dir / "probabilities.parquet")
    primary = labels.merge(
        predictions[["record_id", "epoch_index", "predicted_stage"]],
        on=["record_id", "epoch_index"],
        validate="one_to_one",
    )

    legacy_predictions = pd.read_csv(
        "results/sleep_edf/twenty_record_yasa_predictions.csv"
    )
    legacy_probabilities = pd.read_csv(
        "results/sleep_edf/twenty_record_yasa_probabilities.csv"
    )
    legacy_primary = primary.merge(
        legacy_predictions[["record_id", "epoch_index", "predicted_stage"]],
        on=["record_id", "epoch_index"],
        suffixes=("_v2", "_legacy"),
        validate="one_to_one",
    )
    legacy_primary = legacy_primary.merge(
        legacy_probabilities,
        on=["record_id", "epoch_index"],
        validate="one_to_one",
    ).merge(
        probabilities[["record_id", "epoch_index", *PROBABILITY_COLUMNS]],
        on=["record_id", "epoch_index"],
        suffixes=("_legacy", "_v2"),
        validate="one_to_one",
    )

    legacy_metrics = _metric_values(legacy_primary, "predicted_stage_legacy")
    v2_metrics = _metric_values(legacy_primary, "predicted_stage_v2")
    metric_delta = {name: v2_metrics[name] - legacy_metrics[name] for name in METRICS}
    probability_delta = np.abs(
        legacy_primary[[f"{name}_v2" for name in PROBABILITY_COLUMNS]].to_numpy()
        - legacy_primary[[f"{name}_legacy" for name in PROBABILITY_COLUMNS]].to_numpy()
    )

    windows = pd.read_csv(run_dir / "window_mode_metrics.csv")
    window_rows = {
        str(row["window_mode"]): {
            name: int(row[name]) if name == "epoch_count" else float(row[name])
            for name in [
                "epoch_count",
                "accuracy",
                "balanced_accuracy",
                "macro_f1",
                "cohen_kappa",
            ]
        }
        for _, row in windows.iterrows()
    }
    bootstrap = pd.read_csv(run_dir / "participant_bootstrap_ci.csv")
    bootstrap = bootstrap[bootstrap["model"] == "yasa_3ch_no_demographics"]
    ci_rows = {
        str(row["metric"]): {
            "point_estimate": float(row["point_estimate"]),
            "ci_low": float(row["ci_low"]),
            "ci_high": float(row["ci_high"]),
        }
        for _, row in bootstrap.iterrows()
    }
    sensitivity = pd.read_csv(run_dir / "window_inference_sensitivity.csv")
    runtime = pd.read_csv(run_dir / "runtime_profile.csv")

    identity_files = [
        "calibration.csv",
        "confidence_histogram.csv",
        "confusion_matrix_counts.csv",
        "confusion_matrix_normalized.csv",
        "diagnostic_oracle_metrics.csv",
        "evaluation_windows.csv",
        "participant_bootstrap_ci.csv",
        "per_participant_metrics.csv",
        "per_record_metrics.csv",
        "pooled_epoch_metrics.csv",
        "retained_coverage.csv",
        "stage_metrics.csv",
        "transition_metrics.csv",
        "window_inference_sensitivity.csv",
        "window_mode_metrics.csv",
    ]
    for name in identity_files:
        frame = pd.read_csv(run_dir / name)
        if set(frame["run_id"].astype(str)) != {run_dir.name}:
            raise RuntimeError(f"Mixed run identity: {name}")
        if set(frame["config_sha256"].astype(str)) != {
            manifest["config_source"]["sha256"]
        }:
            raise RuntimeError(f"Mixed config identity: {name}")

    return {
        "run_id": run_dir.name,
        "manifest_artifacts_verified": verified_artifacts,
        "identity_tables_verified": len(identity_files),
        "participants": int(labels["participant_id"].nunique()),
        "records": int(labels["record_id"].nunique()),
        "worker_warnings": int(
            runtime["warnings"].fillna("[]").map(json.loads).map(bool).sum()
        ),
        "window_mode_metrics": window_rows,
        "participant_hierarchical_bootstrap": ci_rows,
        "legacy_warning_runtime_vs_v2_on_primary": {
            "compared_epochs": int(len(legacy_primary)),
            "changed_label_fraction": float(
                (
                    legacy_primary["predicted_stage_legacy"]
                    != legacy_primary["predicted_stage_v2"]
                ).mean()
            ),
            "mean_absolute_probability_shift": float(probability_delta.mean()),
            "metrics_legacy": legacy_metrics,
            "metrics_v2": v2_metrics,
            "metrics_delta_v2_minus_legacy": metric_delta,
        },
        "inference_extent_sensitivity": {
            "records": sensitivity["record_id"].astype(str).tolist(),
            "mean_changed_label_fraction": float(
                sensitivity["changed_label_fraction"].mean()
            ),
            "mean_absolute_probability_shift": float(
                sensitivity["mean_absolute_probability_shift"].mean()
            ),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Audit the controlled Sleep-EDF v2 run."
    )
    parser.add_argument("run_dir", type=Path)
    args = parser.parse_args()
    print(json.dumps(audit(args.run_dir), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
