from __future__ import annotations

from pathlib import Path
import json


def validate_yasa_worker_evidence(
    model_manifest_path: Path, smoke_validation_path: Path
) -> dict[str, int]:
    model = json.loads(model_manifest_path.read_text(encoding="utf-8"))
    smoke = json.loads(smoke_validation_path.read_text(encoding="utf-8"))
    runtime = model["validated_worker_runtime"]
    if model["quantitative_rerun_allowed"] is not True:
        raise RuntimeError("Model manifest does not permit quantitative rerun")
    if runtime["warning_policy"] != "all warnings are errors":
        raise RuntimeError("Worker warning policy is not fail-closed")
    if smoke["status"] != "pass":
        raise RuntimeError("Worker smoke validation did not pass")
    if smoke["model_artifact_hash"] != model["model_sha256"]:
        raise RuntimeError("Smoke/model artifact hash mismatch")
    if smoke["worker_environment_hash"] != runtime["worker_environment_hash"]:
        raise RuntimeError("Smoke/worker environment hash mismatch")
    records = smoke["records"]
    if len(records) < 2:
        raise RuntimeError("Smoke evidence requires at least two records")
    for row in records:
        if row["warnings"]:
            raise RuntimeError(
                f"Worker warning for {row['record_id']}: {row['warnings']}"
            )
        if (
            not row["deterministic_predictions"]
            or not row["deterministic_probabilities"]
        ):
            raise RuntimeError(f"Non-deterministic worker output: {row['record_id']}")
        if not row["class_columns_complete"]:
            raise RuntimeError(f"Incomplete class columns: {row['record_id']}")
        if row["probability_sum_max_error"] > 1e-12:
            raise RuntimeError(f"Probability sum failure: {row['record_id']}")
        if row["predicted_epochs"] != row["probability_rows"]:
            raise RuntimeError(f"Worker row-count mismatch: {row['record_id']}")
    return {"records": len(records), "warnings": 0}
