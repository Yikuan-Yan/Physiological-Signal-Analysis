from __future__ import annotations

import argparse
from hashlib import sha256
from importlib.metadata import version
import json
from pathlib import Path
import warnings

import joblib
import yasa


def inventory_model(*, include_demographics: bool) -> dict[str, object]:
    classifier_dir = Path(yasa.__file__).resolve().parent / "classifiers"
    stem = "clf_eeg+eog+emg"
    if include_demographics:
        stem += "+demo"
    candidates = sorted(classifier_dir.glob(f"{stem}*.joblib"))
    if not candidates:
        raise FileNotFoundError(f"No YASA classifier matches {stem}")
    model_path = candidates[-1]
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        classifier = joblib.load(model_path)
    warning_rows = [
        {"category": item.category.__name__, "message": str(item.message)}
        for item in caught
    ]
    training_version_warnings = [
        row for row in warning_rows if row["category"] == "InconsistentVersionWarning"
    ]
    feature_names = [str(item) for item in classifier.feature_name_]
    feature_names_payload = json.dumps(feature_names, separators=(",", ":")).encode(
        "utf-8"
    )
    return {
        "schema_version": "1.0",
        "model_name": (
            "yasa_3ch_age_sex" if include_demographics else "yasa_3ch_no_demographics"
        ),
        "model_package_relative_path": f"yasa/classifiers/{model_path.name}",
        "model_filename": model_path.name,
        "model_sha256": sha256(model_path.read_bytes()).hexdigest(),
        "model_bytes": model_path.stat().st_size,
        "serializer_type": "joblib_pickle",
        "classifier_type": f"{type(classifier).__module__}.{type(classifier).__name__}",
        "embedded_classes": [str(item) for item in classifier.classes_],
        "embedded_feature_count": len(classifier.feature_name_),
        "embedded_feature_names": feature_names,
        "embedded_feature_names_sha256": sha256(feature_names_payload).hexdigest(),
        "embedded_training_runtime_metadata": {
            "scikit_learn_version_from_warning": "0.24.2"
            if training_version_warnings
            else None,
            "model_filename_version": model_path.stem.rsplit("_", 1)[-1],
        },
        "inventory_runtime": {
            "yasa_version": version("yasa"),
            "scikit_learn_version": version("scikit-learn"),
            "lightgbm_version": version("lightgbm"),
            "joblib_version": version("joblib"),
        },
        "feature_channel_configuration": {
            "eeg": True,
            "eog": True,
            "emg": True,
            "age_sex_demographics": include_demographics,
        },
        "load_warnings": warning_rows,
        "quantitative_rerun_allowed": not training_version_warnings,
        "stop_gate_reason": (
            "InconsistentVersionWarning while loading exact model artifact"
            if training_version_warnings
            else ""
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Inventory the exact YASA model artifact."
    )
    parser.add_argument("--include-demographics", action="store_true")
    args = parser.parse_args()
    print(
        json.dumps(
            inventory_model(include_demographics=args.include_demographics),
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
