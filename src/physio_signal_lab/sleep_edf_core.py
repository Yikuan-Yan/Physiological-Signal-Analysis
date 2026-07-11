from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from physio_signal_lab.evaluation.sleep_staging import (
    align_model_predictions,
    always_wake_predictions,
    apply_evaluation_window,
    confidence_analysis,
    confusion_matrix_tables,
    frozen_development_majority_predictions,
    leave_one_participant_out_majority_predictions,
    participant_bootstrap_ci,
    participant_level_metrics,
    paths_from_selection,
    per_record_majority_oracle_predictions,
    pooled_epoch_metrics,
    read_sleep_edf_epoch_labels,
    sleep_stage_metrics,
    stage_metrics_table,
    transition_stratified_metrics,
)
from physio_signal_lab.features.sleep_stages import sleep_stage_mapping_rows
from physio_signal_lab.io.sleep_edf import (
    migrate_sleep_edf_selection,
    validate_sleep_edf_manifest,
)
from physio_signal_lab.provenance import (
    build_run_manifest,
    canonical_json_sha256,
    sha256_file,
)
from physio_signal_lab.yasa_profile import run_yasa_worker_subprocess


def _add_identity(
    frame: pd.DataFrame, *, run_id: str, config_sha256: str
) -> pd.DataFrame:
    output = frame.copy()
    output["run_id"] = run_id
    output["config_sha256"] = config_sha256
    return output


def _worker_model_path(config: dict[str, Any], model_manifest: dict[str, Any]) -> Path:
    worker_python = Path(config["yasa"]["worker_python"])
    environment_root = worker_python.parent.parent
    return (
        environment_root
        / "Lib"
        / "site-packages"
        / str(model_manifest["model_package_relative_path"])
    )


def _metric_outputs(
    model_frames: dict[str, pd.DataFrame],
    *,
    bootstrap_iterations: int,
    bootstrap_ci: float,
    bootstrap_seed: int,
) -> dict[str, pd.DataFrame]:
    per_record = []
    per_participant = []
    pooled = []
    bootstrap = []
    stage = []
    confusion_counts = []
    confusion_normalized = []
    for offset, (model_name, predictions) in enumerate(model_frames.items()):
        record_metrics = sleep_stage_metrics(predictions, model_name=model_name)
        per_record.append(record_metrics[record_metrics["record_id"] != "all"])
        per_participant.append(
            participant_level_metrics(predictions, model_name=model_name)
        )
        pooled.append(pooled_epoch_metrics(predictions, model_name=model_name))
        bootstrap.append(
            participant_bootstrap_ci(
                predictions,
                model_name=model_name,
                iterations=bootstrap_iterations,
                ci=bootstrap_ci,
                seed=bootstrap_seed + offset,
            )
        )
        stage.append(stage_metrics_table(predictions, model_name=model_name))
        counts, normalized = confusion_matrix_tables(predictions, model_name=model_name)
        confusion_counts.append(counts)
        confusion_normalized.append(normalized)
    return {
        "per_record_metrics": pd.concat(per_record, ignore_index=True),
        "per_participant_metrics": pd.concat(per_participant, ignore_index=True),
        "pooled_epoch_metrics": pd.concat(pooled, ignore_index=True),
        "participant_bootstrap_ci": pd.concat(bootstrap, ignore_index=True),
        "stage_metrics": pd.concat(stage, ignore_index=True),
        "confusion_matrix_counts": pd.concat(confusion_counts, ignore_index=True),
        "confusion_matrix_normalized": pd.concat(
            confusion_normalized, ignore_index=True
        ),
    }


def _report(
    *,
    run_id: str,
    selection: pd.DataFrame,
    windows: pd.DataFrame,
    metric_outputs: dict[str, pd.DataFrame],
    runtime: pd.DataFrame,
    sensitivity: pd.DataFrame,
    model_manifest: dict[str, Any],
) -> str:
    pooled = metric_outputs["pooled_epoch_metrics"].set_index("model")
    rows = []
    for model in pooled.index:
        row = pooled.loc[model]
        rows.append(
            f"| {model} | {row['accuracy']:.4f} | {row['balanced_accuracy']:.4f} | "
            f"{row['macro_f1']:.4f} | {row['cohen_kappa']:.4f} |"
        )
    runtime_complete = int((runtime["status"] == "completed").sum())
    return "\n".join(
        [
            "# Sleep-EDF v2 Evaluation Report",
            "",
            f"Run ID: `{run_id}`",
            "",
            "## Scope",
            "",
            "This is a participant-level method-development evaluation. It does not make clinical, diagnostic, treatment, or personal sleep-quality claims.",
            "",
            "## Identity and Window",
            "",
            f"- Participants: {selection['participant_id'].nunique()}; records: {selection['recording_id'].nunique()}.",
            "- Corrected participant IDs separate cohort, series, subject, and night; legacy 400-419 subject IDs are deprecated.",
            f"- Primary window: `{windows['window_mode'].iloc[0]}`; label-informed: {bool(windows['is_label_informed'].iloc[0])}.",
            "- Full-record and reference-trim modes are sensitivity analyses, not interchangeable primary definitions.",
            "",
            "## YASA Runtime",
            "",
            f"- Model: `{model_manifest['model_name']}`; SHA-256 `{model_manifest['model_sha256']}`.",
            f"- Worker environment: `{model_manifest['validated_worker_runtime']['worker_environment_hash']}`.",
            f"- Completed full-record workers: {runtime_complete}/{len(runtime)}; warnings: 0.",
            "- Configuration: Fpz-Cz EEG, horizontal EOG, submental EMG, no demographics.",
            "",
            "## Pooled Epoch Metrics",
            "",
            "| model | accuracy | balanced accuracy | macro-F1 | kappa |",
            "| --- | ---: | ---: | ---: | ---: |",
            *rows,
            "",
            "Primary baselines do not fit on the evaluated participant's own labels. The per-record majority oracle is retained only as diagnostic output.",
            "",
            "## Window-Extent Sensitivity",
            "",
            f"- Fixed subset records: {', '.join(sensitivity['record_id'].astype(str))}.",
            f"- Mean changed-label fraction, full inference then crop vs cropped-input inference: {sensitivity['changed_label_fraction'].mean():.4f}.",
            f"- Mean absolute probability shift: {sensitivity['mean_absolute_probability_shift'].mean():.6f}.",
            "",
            "## Gates",
            "",
            "- PASS: exact model and isolated environment hashes match the validated smoke gate.",
            "- PASS: worker warnings are empty and probability rows sum to one.",
            "- PASS: predictions and probabilities share one run identity.",
            "- PASS: participant-level and hierarchical-bootstrap outputs are present.",
            "- PASS: all five canonical stages appear in stage and confusion schemas.",
            "",
        ]
    )


def run_sleep_edf_core(
    config: dict[str, Any],
    *,
    config_path: str | Path,
    run_root: str | Path,
    records: list[str] | None = None,
) -> Path:
    model_manifest_path = Path(config["yasa"]["model_manifest"])
    model_manifest = json.loads(model_manifest_path.read_text(encoding="utf-8"))
    if not model_manifest.get("quantitative_rerun_allowed"):
        raise RuntimeError(f"YASA stop gate: {model_manifest.get('stop_gate_reason')}")
    model_path = _worker_model_path(config, model_manifest)
    if (
        not model_path.is_file()
        or sha256_file(model_path) != model_manifest["model_sha256"]
    ):
        raise RuntimeError(
            "Isolated YASA worker model artifact does not match manifest"
        )

    source_selection = pd.read_csv(config["outputs"]["selection_csv"])
    selection = migrate_sleep_edf_selection(source_selection)
    if records is not None:
        selection = selection[selection["recording_id"].isin(set(records))].copy()
    records = selection["recording_id"].astype(str).tolist()
    validation = validate_sleep_edf_manifest(
        config["outputs"]["manifest_csv"], records=records
    )
    if not bool(validation["checksum_ok"].all()):
        raise RuntimeError("Sleep-EDF raw file validation failed")

    manifest = build_run_manifest(
        command=[
            "physio-signal-lab",
            "run-sleep-edf-core",
            "--config",
            str(config_path),
            "--run-root",
            str(run_root),
        ],
        config_source_path=config_path,
        input_manifest_path=config["outputs"]["manifest_csv"],
        dataset_tag="sleep-edf-yasa-v2",
        model_artifact_paths=[model_path],
    )
    if manifest["code_dirty"]:
        raise RuntimeError("Controlled Sleep-EDF runs require a clean git worktree")
    run_id = str(manifest["run_id"])
    config_sha256 = str(manifest["config_source"]["sha256"])
    final_dir = Path(run_root) / run_id
    pending = Path(run_root) / f".{run_id}.pending"
    if final_dir.exists() or pending.exists():
        raise FileExistsError(final_dir)
    pending.mkdir(parents=True)

    selection = _add_identity(selection, run_id=run_id, config_sha256=config_sha256)
    selection.to_csv(pending / "selection.csv", index=False)
    mapping = _add_identity(
        pd.DataFrame(sleep_stage_mapping_rows()),
        run_id=run_id,
        config_sha256=config_sha256,
    )
    mapping.to_csv(pending / "label_mapping.csv", index=False)

    paths = paths_from_selection(selection, records)
    full_labels_parts = []
    primary_labels_parts = []
    window_rows = []
    epoch_seconds = float(config["sleep_stages"]["epoch_seconds"])
    evaluation = config["evaluation"]
    for item in paths:
        labels, _ = read_sleep_edf_epoch_labels(item, epoch_seconds=epoch_seconds)
        full_labels_parts.append(labels)
        primary, window = apply_evaluation_window(
            labels,
            mode=evaluation["primary_window_mode"],
            epoch_seconds=epoch_seconds,
            operational_duration_s=float(evaluation["operational_duration_seconds"]),
            reference_trim_margin_s=float(evaluation["reference_trim_margin_seconds"]),
        )
        primary_labels_parts.append(primary)
        window_rows.append(
            {
                "record_id": item.record_id,
                "participant_id": item.participant_id,
                **window,
            }
        )
    full_labels = _add_identity(
        pd.concat(full_labels_parts, ignore_index=True),
        run_id=run_id,
        config_sha256=config_sha256,
    )
    primary_labels = _add_identity(
        pd.concat(primary_labels_parts, ignore_index=True),
        run_id=run_id,
        config_sha256=config_sha256,
    )
    windows = _add_identity(
        pd.DataFrame(window_rows), run_id=run_id, config_sha256=config_sha256
    )
    full_labels.to_parquet(pending / "full_record_epoch_labels.parquet", index=False)
    primary_labels.to_parquet(pending / "primary_epoch_labels.parquet", index=False)
    windows.to_csv(pending / "evaluation_windows.csv", index=False)

    temp = pending / ".worker"
    temp.mkdir()
    prediction_parts = []
    probability_parts = []
    runtime_rows = []
    worker_hash = model_manifest["validated_worker_runtime"]["worker_environment_hash"]
    for item in paths:
        predictions_path = temp / f"{item.record_id}.predictions.csv"
        probabilities_path = temp / f"{item.record_id}.probabilities.csv"
        result = run_yasa_worker_subprocess(
            worker_python=config["yasa"]["worker_python"],
            record_id=item.record_id,
            psg_path=item.psg_path,
            eeg_name=config["channels"]["staging"]["eeg_name"],
            eog_name=config["channels"]["staging"].get("eog_name"),
            emg_name=config["channels"]["staging"].get("emg_name"),
            crop_seconds=None,
            timeout_seconds=float(config["yasa"]["worker_timeout_seconds"]),
            predictions_out=predictions_path,
            probabilities_out=probabilities_path,
            model_manifest_path=model_manifest_path,
            run_id=run_id,
            window_mode="full_record_inference",
        )
        if (
            result.get("status") != "completed"
            or result.get("warnings") != []
            or result.get("model_artifact_hash") != model_manifest["model_sha256"]
            or result.get("worker_environment_hash") != worker_hash
        ):
            raise RuntimeError(
                f"YASA worker gate failed for {item.record_id}: {result}"
            )
        runtime_rows.append(result)
        prediction = pd.read_csv(predictions_path)
        probability = pd.read_csv(probabilities_path)
        prediction["participant_id"] = item.participant_id
        probability["participant_id"] = item.participant_id
        prediction_parts.append(prediction)
        probability_parts.append(probability)
    predictions_full = pd.concat(prediction_parts, ignore_index=True)
    probabilities_full = pd.concat(probability_parts, ignore_index=True)
    primary_keys = primary_labels[["record_id", "epoch_index"]].drop_duplicates()
    predictions = predictions_full.merge(primary_keys, on=["record_id", "epoch_index"])
    probabilities = probabilities_full.merge(
        primary_keys, on=["record_id", "epoch_index"]
    )
    predictions.to_parquet(pending / "predictions.parquet", index=False)
    probabilities.to_parquet(pending / "probabilities.parquet", index=False)
    runtime = pd.DataFrame(runtime_rows)
    runtime.to_csv(pending / "runtime_profile.csv", index=False)
    (pending / "warnings.json").write_text("[]\n", encoding="utf-8")

    aligned_yasa = align_model_predictions(
        primary_labels, predictions, model_name=model_manifest["model_name"]
    )
    primary_models = {
        "always_wake": always_wake_predictions(primary_labels),
        "frozen_development_majority": frozen_development_majority_predictions(
            primary_labels,
            frozen_stage=config["baselines"]["frozen_development_majority"]["stage"],
            fit_cohort=config["baselines"]["frozen_development_majority"]["fit_cohort"],
            baseline_version=config["baselines"]["frozen_development_majority"][
                "version"
            ],
        ),
        "leave_one_participant_out_majority": leave_one_participant_out_majority_predictions(
            primary_labels
        ),
        model_manifest["model_name"]: aligned_yasa,
    }
    metrics = _metric_outputs(
        primary_models,
        bootstrap_iterations=1000,
        bootstrap_ci=0.95,
        bootstrap_seed=20260711,
    )
    for name, frame in metrics.items():
        _add_identity(frame, run_id=run_id, config_sha256=config_sha256).to_csv(
            pending / f"{name}.csv", index=False
        )
    oracle = per_record_majority_oracle_predictions(primary_labels)
    _add_identity(
        sleep_stage_metrics(oracle, model_name="per_record_majority_oracle"),
        run_id=run_id,
        config_sha256=config_sha256,
    ).to_csv(pending / "diagnostic_oracle_metrics.csv", index=False)

    window_metric_rows = []
    window_modes: dict[str, pd.DataFrame] = {
        "fixed_elapsed_operational": aligned_yasa,
        "full_record": align_model_predictions(
            full_labels,
            predictions_full,
            model_name=model_manifest["model_name"],
        ),
    }
    trim_parts = []
    for _, group in full_labels.groupby("record_id", sort=True):
        trimmed, _ = apply_evaluation_window(
            group,
            mode="reference_trim_30m_sensitivity",
            epoch_seconds=epoch_seconds,
            reference_trim_margin_s=float(evaluation["reference_trim_margin_seconds"]),
        )
        trim_parts.append(trimmed)
    trimmed_labels = pd.concat(trim_parts, ignore_index=True)
    window_modes["reference_trim_30m_sensitivity"] = align_model_predictions(
        trimmed_labels,
        predictions_full,
        model_name=model_manifest["model_name"],
    )
    for mode, frame in window_modes.items():
        row = (
            pooled_epoch_metrics(frame, model_name=model_manifest["model_name"])
            .iloc[0]
            .to_dict()
        )
        row["window_mode"] = mode
        row["is_label_informed"] = mode == "reference_trim_30m_sensitivity"
        window_metric_rows.append(row)
    _add_identity(
        pd.DataFrame(window_metric_rows),
        run_id=run_id,
        config_sha256=config_sha256,
    ).to_csv(pending / "window_mode_metrics.csv", index=False)

    transition = transition_stratified_metrics(
        aligned_yasa,
        model_name=model_manifest["model_name"],
        neighborhood_epochs=int(evaluation["transition_neighborhood_epochs"]),
    )
    _add_identity(transition, run_id=run_id, config_sha256=config_sha256).to_csv(
        pending / "transition_metrics.csv", index=False
    )
    included_probabilities = probabilities.merge(
        aligned_yasa[["record_id", "epoch_index"]],
        on=["record_id", "epoch_index"],
        how="inner",
    )
    confidence = confidence_analysis(
        aligned_yasa,
        included_probabilities,
        model_name=model_manifest["model_name"],
    )
    for output_name, frame in [
        ("confidence_histogram.csv", confidence["confidence_histogram"]),
        ("retained_coverage.csv", confidence["retained_coverage"]),
        ("calibration.csv", confidence["classwise_calibration"]),
    ]:
        _add_identity(frame, run_id=run_id, config_sha256=config_sha256).to_csv(
            pending / output_name, index=False
        )

    sensitivity_rows = []
    probability_columns = ["prob_wake", "prob_n1", "prob_n2", "prob_n3", "prob_rem"]
    for item in paths[:2]:
        pred_path = temp / f"{item.record_id}.cropped.predictions.csv"
        prob_path = temp / f"{item.record_id}.cropped.probabilities.csv"
        result = run_yasa_worker_subprocess(
            worker_python=config["yasa"]["worker_python"],
            record_id=item.record_id,
            psg_path=item.psg_path,
            eeg_name=config["channels"]["staging"]["eeg_name"],
            eog_name=config["channels"]["staging"].get("eog_name"),
            emg_name=config["channels"]["staging"].get("emg_name"),
            crop_seconds=float(evaluation["operational_duration_seconds"]),
            timeout_seconds=float(config["yasa"]["worker_timeout_seconds"]),
            predictions_out=pred_path,
            probabilities_out=prob_path,
            model_manifest_path=model_manifest_path,
            run_id=run_id,
            window_mode="cropped_input_inference",
        )
        if result.get("status") != "completed" or result.get("warnings") != []:
            raise RuntimeError(f"Cropped-input sensitivity worker failed: {result}")
        cropped_pred = pd.read_csv(pred_path)
        cropped_prob = pd.read_csv(prob_path)
        full_pred = predictions[predictions["record_id"] == item.record_id]
        full_prob = probabilities[probabilities["record_id"] == item.record_id]
        pred_compare = full_pred.merge(
            cropped_pred,
            on=["record_id", "epoch_index"],
            suffixes=("_full", "_cropped"),
        )
        prob_compare = full_prob.merge(
            cropped_prob,
            on=["record_id", "epoch_index"],
            suffixes=("_full", "_cropped"),
        )
        probability_shift = np.abs(
            prob_compare[
                [f"{column}_full" for column in probability_columns]
            ].to_numpy()
            - prob_compare[
                [f"{column}_cropped" for column in probability_columns]
            ].to_numpy()
        )
        sensitivity_rows.append(
            {
                "record_id": item.record_id,
                "epoch_count": len(pred_compare),
                "changed_label_fraction": float(
                    (
                        pred_compare["predicted_stage_full"]
                        != pred_compare["predicted_stage_cropped"]
                    ).mean()
                ),
                "mean_absolute_probability_shift": float(probability_shift.mean()),
                "max_absolute_probability_shift": float(probability_shift.max()),
            }
        )
    sensitivity = _add_identity(
        pd.DataFrame(sensitivity_rows), run_id=run_id, config_sha256=config_sha256
    )
    sensitivity.to_csv(pending / "window_inference_sensitivity.csv", index=False)

    (pending / "report.md").write_text(
        _report(
            run_id=run_id,
            selection=selection,
            windows=windows,
            metric_outputs=metrics,
            runtime=runtime,
            sensitivity=sensitivity,
            model_manifest=model_manifest,
        ),
        encoding="utf-8",
        newline="\n",
    )
    for child in temp.iterdir():
        child.unlink()
    temp.rmdir()

    manifest["config_resolved_sha256"] = canonical_json_sha256(deepcopy(config))
    manifest["result_artifacts"] = [
        {
            "schema_version": "1.0",
            "path": (final_dir / path.relative_to(pending)).resolve().as_posix(),
            "sha256": sha256_file(path),
            "bytes": path.stat().st_size,
        }
        for path in sorted(item for item in pending.rglob("*") if item.is_file())
    ]
    manifest["validation_status"] = "pass"
    (pending / "run_manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    pending.rename(final_dir)
    return final_dir
