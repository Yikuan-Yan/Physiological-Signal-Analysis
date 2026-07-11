from __future__ import annotations

from pathlib import Path
import argparse
import copy
import importlib
import json
import sys

import numpy as np
import pandas as pd

from physio_signal_lab.config import load_config
from physio_signal_lab.evaluation.artifacts import (
    artifact_experiment,
    summarize_artifact_experiment,
)
from physio_signal_lab.evaluation.peak_benchmark import benchmark_records
from physio_signal_lab.features.rr_nn import build_reference_intervals, window_metrics
from physio_signal_lab.features.rr_nn import frequency_window_metrics
from physio_signal_lab.features.uncertainty import (
    bootstrap_uncertainty,
    record_summary,
)
from physio_signal_lab.io.fantasia import build_inventory, record_ids_from_manifest
from physio_signal_lab.manifest import validate_manifest
from physio_signal_lab.package_archive import (
    build_no_raw_data_archive,
    verify_no_raw_data_archive,
)
from physio_signal_lab.provenance import (
    build_run_manifest,
    canonical_json_sha256,
    sha256_file,
)
from physio_signal_lab.release import build_release_bundle
from physio_signal_lab.reporting import write_hrv_core_report


def _require_optional_extra(extra: str, packages: tuple[str, ...]) -> None:
    missing = []
    for package in packages:
        try:
            importlib.import_module(package)
        except ImportError:
            missing.append(package)
    if missing:
        names = ", ".join(missing)
        raise RuntimeError(
            f"Missing optional {extra!r} dependencies ({names}). "
            f"Install with: pip install 'physio-signal-lab[{extra}]'"
        )


def _csv_record_override(value: str | None) -> list[str] | None:
    if value is None:
        return None
    records = [item.strip() for item in value.split(",") if item.strip()]
    return records or None


def _record_ids(config: dict, records_override: str | None = None) -> list[str]:
    override = _csv_record_override(records_override)
    if override is not None:
        return override

    manifest = config["dataset"]["manifest"]
    all_records = record_ids_from_manifest(manifest)
    mode = config.get("records", {}).get("mode", "all")
    if mode == "all":
        return all_records
    if mode == "pilot":
        return list(config.get("records", {}).get("pilot", []))
    raise ValueError(f"Unsupported records.mode: {mode}")


def _ensure_parent(path: str | Path) -> Path:
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    return out


def _outputs_for(args: argparse.Namespace, config: dict) -> dict:
    override = getattr(args, "outputs_override", None)
    return override if override is not None else config["outputs"]


def _attach_run_identity(
    frame: pd.DataFrame,
    args: argparse.Namespace,
) -> pd.DataFrame:
    identity = getattr(args, "run_identity", None)
    if identity is None:
        return frame
    enriched = frame.copy()
    enriched["run_id"] = str(identity["run_id"])
    enriched["config_sha256"] = str(identity["config_sha256"])
    return enriched


def validate_data(args: argparse.Namespace) -> int:
    result = validate_manifest(args.manifest)
    print(f"rows={result.row_count}")
    print(f"records={result.record_count}")
    print(f"checked_files={result.checked_file_count}")
    print(f"missing_files={len(result.missing_files)}")
    print(f"checksum_mismatches={len(result.checksum_mismatches)}")
    print(f"missing_record_files={len(result.missing_record_files)}")
    if not result.ok:
        return 1
    return 0


def inventory_fantasia(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    records = _record_ids(config, args.records)
    raw_dir = config["dataset"]["raw_dir"]
    channel = config["ecg"]["channel_name"]
    outputs = _outputs_for(args, config)
    out = _ensure_parent(args.out or outputs["inventory_csv"])
    inventory = build_inventory(records, raw_dir, ecg_channel=channel)
    inventory = _attach_run_identity(inventory, args)
    inventory.to_csv(out, index=False)
    print(f"wrote {out} rows={len(inventory)}")
    return 0


def benchmark_peaks(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    records = _record_ids(config, args.records)
    raw_dir = config["dataset"]["raw_dir"]
    ecg_config = config["ecg"]
    benchmark_config = config["benchmark"]
    outputs = _outputs_for(args, config)
    out = _ensure_parent(args.out or outputs["peak_benchmark_csv"])
    plot_count = args.failure_plot_count
    if plot_count is None:
        plot_count = int(benchmark_config.get("failure_plot_count", 0))

    metrics = benchmark_records(
        records,
        raw_dir,
        tolerances_ms=[float(x) for x in benchmark_config["tolerances_ms"]],
        ecg_channel=ecg_config["channel_name"],
        clean_method=ecg_config["detector"]["clean_method"],
        peak_method=ecg_config["detector"]["peak_method"],
        failure_plot_count=plot_count,
        failure_window_seconds=float(benchmark_config["failure_window_seconds"]),
        failure_plot_dir=getattr(args, "failure_plot_dir", None)
        or outputs["failure_plot_dir"],
    )
    metrics = _attach_run_identity(metrics, args)
    metrics.to_csv(out, index=False)
    print(f"wrote {out} rows={len(metrics)}")
    return 0


def run_rr_artifacts(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    records = _record_ids(config, args.records)
    raw_dir = config["dataset"]["raw_dir"]
    rr_config = config["rr_nn"]
    artifact_config = config["artifact_experiment"]
    outputs = _outputs_for(args, config)

    intervals = build_reference_intervals(
        records,
        raw_dir,
        normal_symbols=set(rr_config["normal_symbols"]),
        valid_rr_min_ms=float(rr_config["valid_rr_ms"]["min"]),
        valid_rr_max_ms=float(rr_config["valid_rr_ms"]["max"]),
    )
    intervals = _attach_run_identity(intervals, args)
    intervals_out = _ensure_parent(outputs["reference_intervals_csv"])
    intervals.to_csv(intervals_out, index=False)
    print(f"wrote {intervals_out} rows={len(intervals)}")

    windows = window_metrics(
        intervals,
        window_seconds=float(rr_config["window_seconds"]),
    )
    windows = _attach_run_identity(windows, args)
    windows_out = _ensure_parent(outputs["window_metrics_csv"])
    windows.to_csv(windows_out, index=False)
    print(f"wrote {windows_out} rows={len(windows)}")

    sensitivity = artifact_experiment(
        intervals,
        artifact_types=list(artifact_config["types"]),
        rates=[float(rate) for rate in artifact_config["rates"]],
        repeats=int(artifact_config["repeats"]),
        strategies=list(artifact_config["strategies"]),
        seed=int(artifact_config["seed"]),
        jitter_ms=float(artifact_config["jitter_ms"]),
        ectopic_shift_fraction=float(artifact_config["ectopic_shift_fraction"]),
    )
    sensitivity = _attach_run_identity(sensitivity, args)
    sensitivity_out = _ensure_parent(outputs["artifact_sensitivity_csv"])
    sensitivity.to_csv(sensitivity_out, index=False)
    print(f"wrote {sensitivity_out} rows={len(sensitivity)}")

    summary = summarize_artifact_experiment(sensitivity)
    summary = _attach_run_identity(summary, args)
    summary_out = _ensure_parent(outputs["artifact_summary_csv"])
    summary.to_csv(summary_out, index=False)
    print(f"wrote {summary_out} rows={len(summary)}")
    return 0


def run_frequency_hrv(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    records = _record_ids(config, args.records)
    raw_dir = config["dataset"]["raw_dir"]
    rr_config = config["rr_nn"]
    freq_config = config["hrv_frequency"]
    uncertainty_config = config["uncertainty"]
    outputs = _outputs_for(args, config)

    intervals = build_reference_intervals(
        records,
        raw_dir,
        normal_symbols=set(rr_config["normal_symbols"]),
        valid_rr_min_ms=float(rr_config["valid_rr_ms"]["min"]),
        valid_rr_max_ms=float(rr_config["valid_rr_ms"]["max"]),
    )
    windows = window_metrics(
        intervals,
        window_seconds=float(rr_config["window_seconds"]),
    )
    bands = freq_config["bands_hz"]
    grid_config = freq_config["lomb_frequency_grid_hz"]
    frequency_grid = np.linspace(
        float(grid_config["min"]),
        float(grid_config["max"]),
        int(grid_config["count"]),
    )
    frequency = frequency_window_metrics(
        intervals,
        window_seconds=float(rr_config["window_seconds"]),
        interpolation_hz=float(freq_config["interpolation_hz"]),
        nperseg_seconds=float(freq_config["welch_nperseg_seconds"]),
        lf_band=(float(bands["lf"][0]), float(bands["lf"][1])),
        hf_band=(float(bands["hf"][0]), float(bands["hf"][1])),
        lomb_frequency_grid_hz=frequency_grid,
        min_nn_intervals=int(freq_config["min_nn_intervals"]),
        min_selected_segment_duration_s=float(
            freq_config["min_selected_segment_duration_s"]
        ),
        max_bridge_gap_s=float(freq_config["max_bridge_gap_s"]),
        policy_version=str(freq_config["policy_version"]),
        segment_policy=str(freq_config["segment_policy"]),
    )
    frequency = _attach_run_identity(frequency, args)
    frequency_out = _ensure_parent(outputs["frequency_window_metrics_csv"])
    frequency.to_csv(frequency_out, index=False)
    print(f"wrote {frequency_out} rows={len(frequency)}")

    records_summary = record_summary(windows, frequency)
    records_summary = _attach_run_identity(records_summary, args)
    summary_out = _ensure_parent(outputs["hrv_record_summary_csv"])
    records_summary.to_csv(summary_out, index=False)
    print(f"wrote {summary_out} rows={len(records_summary)}")

    uncertainty = bootstrap_uncertainty(
        records_summary,
        seed=int(uncertainty_config["seed"]),
        iterations=int(uncertainty_config["bootstrap_iterations"]),
        ci=float(uncertainty_config["ci"]),
    )
    uncertainty = _attach_run_identity(uncertainty, args)
    uncertainty_out = _ensure_parent(outputs["hrv_uncertainty_csv"])
    uncertainty.to_csv(uncertainty_out, index=False)
    print(f"wrote {uncertainty_out} rows={len(uncertainty)}")
    return 0


def build_report(args: argparse.Namespace) -> int:
    if args.report != "hrv-core":
        raise ValueError(f"Unsupported report: {args.report}")
    config = load_config(args.config)
    out = write_hrv_core_report(
        config,
        args.out,
        allow_legacy_invalidated=bool(args.allow_legacy_invalidated),
    )
    print(f"wrote {out}")
    return 0


def freeze_release(args: argparse.Namespace) -> int:
    if args.release != "hrv-core":
        raise ValueError(f"Unsupported release: {args.release}")
    config = load_config(args.config)
    release_dir = build_release_bundle(
        config,
        config_path=args.config,
        release_name=args.release_name,
        output_root=args.output_root,
    )
    print(f"wrote {release_dir}")
    return 0


def package_no_raw_data(args: argparse.Namespace) -> int:
    output = build_no_raw_data_archive(
        repository_root=args.repository_root,
        output_path=args.output,
        commit=args.commit,
        prefix=args.prefix,
    )
    verification = verify_no_raw_data_archive(output)
    print(f"wrote {output}")
    print(f"sha256={verification['sha256']}")
    print(f"verified_files={verification['verified_files']}")
    return 0


def sleep_edf_preflight(args: argparse.Namespace) -> int:
    from physio_signal_lab.sleep_edf_preflight import run_sleep_edf_preflight

    config = load_config(args.config)
    outputs = run_sleep_edf_preflight(config)
    print(f"wrote {outputs.selection_csv}")
    print(f"wrote {outputs.manifest_csv}")
    print(f"wrote {outputs.report_md}")
    return 0


def download_sleep_edf(args: argparse.Namespace) -> int:
    from physio_signal_lab.io.sleep_edf import (
        download_sleep_edf_selection,
        update_manifest_checksums,
    )

    config = load_config(args.config)
    outputs = config["outputs"]
    records = _csv_record_override(args.records)
    summary = download_sleep_edf_selection(
        outputs["selection_csv"],
        records=records,
        overwrite=args.overwrite,
    )
    summary_out = _ensure_parent(outputs["download_summary_csv"])
    summary.to_csv(summary_out, index=False)
    manifest_out = update_manifest_checksums(
        outputs["manifest_csv"],
        records=records,
        download_results=summary,
    )
    print(f"wrote {summary_out} rows={len(summary)}")
    print(f"updated {manifest_out}")
    print(f"bytes={int(summary['bytes'].sum())}")
    print(f"downloaded={(summary['status'].str.startswith('downloaded')).sum()}")
    print(f"skipped_existing={(summary['status'] == 'skipped_existing').sum()}")
    return 0


def validate_sleep_edf(args: argparse.Namespace) -> int:
    from physio_signal_lab.io.sleep_edf import validate_sleep_edf_manifest

    config = load_config(args.config)
    outputs = config["outputs"]
    records = _csv_record_override(args.records)
    validation = validate_sleep_edf_manifest(outputs["manifest_csv"], records=records)
    validation_out = _ensure_parent(outputs["validation_csv"])
    validation.to_csv(validation_out, index=False)
    missing = int((~validation["exists"]).sum())
    checksum_mismatches = int((~validation["checksum_ok"]).sum())
    print(f"wrote {validation_out} rows={len(validation)}")
    print(f"missing_files={missing}")
    print(f"checksum_mismatches={checksum_mismatches}")
    print(f"bytes={int(validation['bytes'].sum())}")
    return 0 if missing == 0 and checksum_mismatches == 0 else 1


def sleep_edf_pilot_benchmark(args: argparse.Namespace) -> int:
    _require_optional_extra("sleep", ("mne", "sklearn", "yasa"))
    from physio_signal_lab.sleep_edf_benchmark import run_sleep_edf_pilot_benchmark

    config = load_config(args.config)
    records = _csv_record_override(args.records)
    if records is None:
        records = [
            f"SC{int(subject):03d}1"
            for subject in config["selection"]["pilot_subjects"]
        ]
    outputs = run_sleep_edf_pilot_benchmark(
        config,
        records=records,
        include_yasa=args.include_yasa,
        output_prefix=args.output_prefix,
    )
    print(f"wrote {outputs.epoch_labels_csv}")
    print(f"wrote {outputs.baseline_metrics_csv}")
    print(f"wrote {outputs.stage_summary_csv}")
    if outputs.yasa_predictions_csv is not None:
        print(f"wrote {outputs.yasa_predictions_csv}")
    if outputs.yasa_probabilities_csv is not None:
        print(f"wrote {outputs.yasa_probabilities_csv}")
    if outputs.yasa_metrics_csv is not None:
        print(f"wrote {outputs.yasa_metrics_csv}")
    print(f"wrote {outputs.report_md}")
    return 0


def sleep_edf_core(args: argparse.Namespace) -> int:
    _require_optional_extra("sleep", ("mne", "sklearn", "yasa"))
    from physio_signal_lab.sleep_edf_core import run_sleep_edf_core

    config = load_config(args.config)
    records = _csv_record_override(args.records)
    run_dir = run_sleep_edf_core(
        config,
        config_path=args.config,
        run_root=args.run_root,
        records=records,
    )
    print(f"completed run_id={run_dir.name} path={run_dir}")
    return 0


def profile_yasa_runtime(args: argparse.Namespace) -> int:
    _require_optional_extra("sleep", ("mne", "sklearn", "yasa"))
    from physio_signal_lab.yasa_profile import run_yasa_profile

    config = load_config(args.config)
    records = _csv_record_override(args.records)
    if records is None:
        records = [
            f"SC{int(subject):03d}1"
            for subject in config["selection"]["pilot_subjects"]
        ]
    crop_seconds = None if args.full_night else args.crop_seconds
    outputs = run_yasa_profile(
        config,
        records=records,
        crop_seconds=crop_seconds,
        timeout_seconds=args.timeout_seconds,
        output_prefix=args.output_prefix,
    )
    print(f"wrote {outputs.profile_csv}")
    print(f"wrote {outputs.report_md}")
    return 0


def sleep_edf_clinical_education(args: argparse.Namespace) -> int:
    _require_optional_extra("sleep", ("mne", "sklearn", "yasa"))
    from physio_signal_lab.sleep_quality import run_sleep_edf_clinical_education

    config = load_config(args.config)
    records = _csv_record_override(args.records)
    if records is None:
        records = [
            f"SC{int(subject):03d}1"
            for subject in config["selection"]["pilot_subjects"]
        ]
    outputs = run_sleep_edf_clinical_education(
        config,
        records=records,
        output_prefix=args.output_prefix,
        include_yasa=args.include_yasa,
    )
    print(f"wrote {outputs.metrics_csv}")
    print(f"wrote {outputs.indicators_csv}")
    if outputs.discrepancy_csv is not None:
        print(f"wrote {outputs.discrepancy_csv}")
    print(f"wrote {outputs.question_ranking_csv}")
    print(f"wrote {outputs.hypnogram_plot_png}")
    print(f"wrote {outputs.architecture_plot_png}")
    print(f"wrote {outputs.report_md}")
    print("wrote reports\\sleep_edf\\clinical_learning_plan.md")
    return 0


def download_mit_bih_psg(args: argparse.Namespace) -> int:
    from physio_signal_lab.io.mit_bih_psg import (
        download_mit_bih_psg_selection,
        update_mit_bih_psg_manifest_checksums,
        write_mit_bih_psg_manifest,
    )

    config = load_config(args.config)
    records = _csv_record_override(args.records)
    manifest_out = Path(config["outputs"]["manifest_csv"])
    if not manifest_out.exists():
        manifest_out = write_mit_bih_psg_manifest(config)
    summary = download_mit_bih_psg_selection(
        config,
        records=records,
        overwrite=args.overwrite,
    )
    summary_out = _ensure_parent(config["outputs"]["download_summary_csv"])
    summary.to_csv(summary_out, index=False)
    update_mit_bih_psg_manifest_checksums(manifest_out, download_results=summary)
    print(f"wrote {summary_out} rows={len(summary)}")
    print(f"updated {manifest_out}")
    print(f"bytes={int(summary['bytes'].sum())}")
    print(f"downloaded={(summary['status'].str.startswith('downloaded')).sum()}")
    print(f"skipped_existing={(summary['status'] == 'skipped_existing').sum()}")
    return 0


def validate_mit_bih_psg(args: argparse.Namespace) -> int:
    from physio_signal_lab.io.mit_bih_psg import validate_mit_bih_psg_manifest

    config = load_config(args.config)
    records = _csv_record_override(args.records)
    validation = validate_mit_bih_psg_manifest(
        config["outputs"]["manifest_csv"],
        records=records,
    )
    validation_out = _ensure_parent(config["outputs"]["validation_csv"])
    validation.to_csv(validation_out, index=False)
    missing = int((~validation["exists"]).sum())
    checksum_mismatches = int((~validation["checksum_ok"]).sum())
    incomplete_records = int((~validation["required_file_set_complete"]).sum())
    print(f"wrote {validation_out} rows={len(validation)}")
    print(f"missing_files={missing}")
    print(f"checksum_mismatches={checksum_mismatches}")
    print(f"incomplete_required_file_rows={incomplete_records}")
    print(f"bytes={int(validation['bytes'].sum())}")
    return (
        0
        if missing == 0 and checksum_mismatches == 0 and incomplete_records == 0
        else 1
    )


def mit_bih_psg_respiratory_pilot(args: argparse.Namespace) -> int:
    from physio_signal_lab.mit_bih_psg import run_mit_bih_psg_respiratory_pilot

    config = load_config(args.config)
    records = _csv_record_override(args.records)
    outputs = run_mit_bih_psg_respiratory_pilot(
        config,
        records=records,
        output_prefix=args.output_prefix,
    )
    print(f"wrote {outputs.annotation_epochs_csv}")
    print(f"wrote {outputs.respiratory_metrics_csv}")
    print(f"wrote {outputs.source_alignment_csv}")
    print(f"wrote {outputs.oxygen_metrics_csv}")
    print(f"wrote {outputs.oxygen_artifact_review_csv}")
    print(f"wrote {outputs.dataset_readiness_csv}")
    print(f"wrote {outputs.event_windows_csv}")
    print(f"wrote {outputs.figure_name_mapping_csv}")
    print(f"wrote {outputs.manual_validation_index_csv}")
    print(f"wrote {outputs.manual_validation_samples_parquet}")
    print(f"wrote {outputs.channel_quality_csv}")
    print(f"wrote {outputs.exploratory_indicators_csv}")
    print(f"wrote {outputs.report_md}")
    print(f"wrote {outputs.dataset_decision_md}")
    return 0


def mit_bih_psg_core(args: argparse.Namespace) -> int:
    from physio_signal_lab.mit_bih_psg_core import run_mit_bih_psg_core

    config = load_config(args.config)
    run_dir = run_mit_bih_psg_core(
        config,
        config_path=args.config,
        run_root=args.run_root,
        records=_csv_record_override(args.records),
    )
    print(f"completed run_id={run_dir.name} path={run_dir}")
    return 0


def run_ecg_core(args: argparse.Namespace) -> int:
    config = load_config(args.config)
    manifest = config["dataset"]["manifest"]
    result = validate_manifest(manifest)
    if not result.ok:
        print("manifest validation failed", file=sys.stderr)
        return 1

    run_manifest = build_run_manifest(
        command=[
            "physio-signal-lab",
            "run-ecg-core",
            "--config",
            str(args.config),
            "--run-root",
            str(args.run_root),
            *(["--records", str(args.records)] if args.records else []),
        ],
        config_source_path=args.config,
        input_manifest_path=manifest,
        dataset_tag="fantasia-hrv-core-v2",
    )
    if run_manifest["code_dirty"]:
        raise RuntimeError(
            "Controlled ECG core runs require a clean git worktree; "
            f"found: {run_manifest['code_status_porcelain']}"
        )
    run_id = str(run_manifest["run_id"])
    run_root = Path(args.run_root)
    final_dir = run_root / run_id
    pending_dir = run_root / f".{run_id}.pending"
    if final_dir.exists() or pending_dir.exists():
        raise FileExistsError(f"Run directory already exists: {final_dir}")
    pending_dir.mkdir(parents=True)
    outputs = {
        "inventory_csv": str(pending_dir / "data_quality" / "fantasia_inventory.csv"),
        "peak_benchmark_csv": str(
            pending_dir / "peak_benchmark" / "peak_benchmark_by_record.csv"
        ),
        "failure_plot_dir": str(pending_dir / "peak_benchmark" / "failure_plots"),
        "reference_intervals_csv": str(
            pending_dir / "rr_nn" / "reference_intervals.csv"
        ),
        "window_metrics_csv": str(pending_dir / "rr_nn" / "window_metrics.csv"),
        "artifact_sensitivity_csv": str(
            pending_dir / "artifacts" / "artifact_sensitivity.csv"
        ),
        "artifact_summary_csv": str(pending_dir / "artifacts" / "artifact_summary.csv"),
        "frequency_window_metrics_csv": str(
            pending_dir / "frequency" / "frequency_window_metrics.csv"
        ),
        "hrv_record_summary_csv": str(
            pending_dir / "frequency" / "hrv_record_summary.csv"
        ),
        "hrv_uncertainty_csv": str(pending_dir / "frequency" / "hrv_uncertainty.csv"),
        "hrv_core_report_md": str(pending_dir / "reports" / "hrv_core_report.md"),
    }
    run_config = copy.deepcopy(config)
    run_config["outputs"] = outputs
    identity = {
        "run_id": run_id,
        "config_sha256": run_manifest["config_source"]["sha256"],
    }
    records_arg = args.records
    inventory_args = argparse.Namespace(
        config=args.config,
        records=records_arg,
        out=outputs["inventory_csv"],
        outputs_override=outputs,
        run_identity=identity,
    )
    benchmark_args = argparse.Namespace(
        config=args.config,
        records=records_arg,
        out=outputs["peak_benchmark_csv"],
        failure_plot_count=None,
        failure_plot_dir=outputs["failure_plot_dir"],
        outputs_override=outputs,
        run_identity=identity,
    )
    rr_artifact_args = argparse.Namespace(
        config=args.config,
        records=records_arg,
        outputs_override=outputs,
        run_identity=identity,
    )
    frequency_args = argparse.Namespace(
        config=args.config,
        records=records_arg,
        outputs_override=outputs,
        run_identity=identity,
    )
    inventory_fantasia(inventory_args)
    benchmark_peaks(benchmark_args)
    run_rr_artifacts(rr_artifact_args)
    run_frequency_hrv(frequency_args)
    report_path = write_hrv_core_report(
        run_config,
        outputs["hrv_core_report_md"],
        allow_legacy_invalidated=False,
    )
    report_text = Path(report_path).read_text(encoding="utf-8")
    if "**Decision:** pass " not in report_text:
        raise RuntimeError(f"HRV report gates did not pass: {report_path}")
    validation_path = pending_dir / "validation.json"
    validation_path.write_text(
        json.dumps(
            {
                "status": "pass",
                "manifest_rows": result.row_count,
                "manifest_records": result.record_count,
                "checked_files": result.checked_file_count,
                "report": Path(report_path).relative_to(pending_dir).as_posix(),
            },
            indent=2,
            sort_keys=True,
        )
        + "\n",
        encoding="utf-8",
        newline="\n",
    )

    run_manifest["config_resolved_sha256"] = canonical_json_sha256(config)
    artifacts = []
    for path in sorted(item for item in pending_dir.rglob("*") if item.is_file()):
        artifacts.append(
            {
                "path": (final_dir / path.relative_to(pending_dir))
                .resolve()
                .as_posix(),
                "sha256": sha256_file(path),
                "bytes": path.stat().st_size,
            }
        )
    run_manifest["result_artifacts"] = artifacts
    run_manifest["validation_status"] = "pass"
    (pending_dir / "run_manifest.json").write_text(
        json.dumps(run_manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    pending_dir.rename(final_dir)
    print(f"completed run_id={run_id} path={final_dir}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="physio-signal-lab")
    subparsers = parser.add_subparsers(dest="command", required=True)

    validate_parser = subparsers.add_parser("validate-data")
    validate_parser.add_argument("--manifest", default="data/manifests/fantasia.csv")
    validate_parser.set_defaults(func=validate_data)

    inventory_parser = subparsers.add_parser("inventory-fantasia")
    inventory_parser.add_argument("--config", default="configs/hrv/core.yaml")
    inventory_parser.add_argument("--records", default=None)
    inventory_parser.add_argument("--out", default=None)
    inventory_parser.set_defaults(func=inventory_fantasia)

    benchmark_parser = subparsers.add_parser("benchmark-peaks")
    benchmark_parser.add_argument("--config", default="configs/hrv/core.yaml")
    benchmark_parser.add_argument("--records", default=None)
    benchmark_parser.add_argument("--out", default=None)
    benchmark_parser.add_argument("--failure-plot-count", type=int, default=None)
    benchmark_parser.set_defaults(func=benchmark_peaks)

    rr_artifacts_parser = subparsers.add_parser("run-rr-artifacts")
    rr_artifacts_parser.add_argument("--config", default="configs/hrv/core.yaml")
    rr_artifacts_parser.add_argument("--records", default=None)
    rr_artifacts_parser.set_defaults(func=run_rr_artifacts)

    frequency_parser = subparsers.add_parser("run-frequency-hrv")
    frequency_parser.add_argument("--config", default="configs/hrv/core.yaml")
    frequency_parser.add_argument("--records", default=None)
    frequency_parser.set_defaults(func=run_frequency_hrv)

    report_parser = subparsers.add_parser("build-report")
    report_parser.add_argument("report", choices=["hrv-core"])
    report_parser.add_argument("--config", default="configs/hrv/core.yaml")
    report_parser.add_argument("--out", default=None)
    report_parser.add_argument(
        "--allow-legacy-invalidated",
        action="store_true",
        help="Build a historical comparison report from explicitly invalidated legacy artifacts.",
    )
    report_parser.set_defaults(func=build_report)

    release_parser = subparsers.add_parser("freeze-release")
    release_parser.add_argument("release", choices=["hrv-core"])
    release_parser.add_argument("--config", default="configs/hrv/core.yaml")
    release_parser.add_argument("--release-name", default="hrv-core-v0.1.0")
    release_parser.add_argument("--output-root", default="releases")
    release_parser.set_defaults(func=freeze_release)

    package_parser = subparsers.add_parser("package-no-raw-data")
    package_parser.add_argument("--repository-root", default=".")
    package_parser.add_argument("--commit", default="HEAD")
    package_parser.add_argument("--output", required=True)
    package_parser.add_argument("--prefix", default=None)
    package_parser.set_defaults(func=package_no_raw_data)

    sleep_edf_parser = subparsers.add_parser("run-sleep-edf-preflight")
    sleep_edf_parser.add_argument("--config", default="configs/sleep_edf/default.yaml")
    sleep_edf_parser.set_defaults(func=sleep_edf_preflight)

    sleep_edf_download_parser = subparsers.add_parser("download-sleep-edf")
    sleep_edf_download_parser.add_argument(
        "--config", default="configs/sleep_edf/default.yaml"
    )
    sleep_edf_download_parser.add_argument("--records", default=None)
    sleep_edf_download_parser.add_argument("--overwrite", action="store_true")
    sleep_edf_download_parser.set_defaults(func=download_sleep_edf)

    sleep_edf_validate_parser = subparsers.add_parser("validate-sleep-edf")
    sleep_edf_validate_parser.add_argument(
        "--config", default="configs/sleep_edf/default.yaml"
    )
    sleep_edf_validate_parser.add_argument("--records", default=None)
    sleep_edf_validate_parser.set_defaults(func=validate_sleep_edf)

    sleep_edf_benchmark_parser = subparsers.add_parser("run-sleep-edf-pilot-benchmark")
    sleep_edf_benchmark_parser.add_argument(
        "--config", default="configs/sleep_edf/default.yaml"
    )
    sleep_edf_benchmark_parser.add_argument("--records", default=None)
    sleep_edf_benchmark_parser.add_argument("--output-prefix", default="pilot")
    sleep_edf_benchmark_parser.add_argument("--include-yasa", action="store_true")
    sleep_edf_benchmark_parser.set_defaults(func=sleep_edf_pilot_benchmark)

    sleep_edf_core_parser = subparsers.add_parser("run-sleep-edf-core")
    sleep_edf_core_parser.add_argument(
        "--config", default="configs/sleep_edf/default.yaml"
    )
    sleep_edf_core_parser.add_argument("--records", default=None)
    sleep_edf_core_parser.add_argument("--run-root", default="runs")
    sleep_edf_core_parser.set_defaults(func=sleep_edf_core)

    yasa_profile_parser = subparsers.add_parser("profile-yasa-runtime")
    yasa_profile_parser.add_argument(
        "--config", default="configs/sleep_edf/default.yaml"
    )
    yasa_profile_parser.add_argument("--records", default=None)
    yasa_profile_parser.add_argument("--crop-seconds", type=float, default=120.0)
    yasa_profile_parser.add_argument("--full-night", action="store_true")
    yasa_profile_parser.add_argument("--timeout-seconds", type=float, default=120.0)
    yasa_profile_parser.add_argument("--output-prefix", default=None)
    yasa_profile_parser.set_defaults(func=profile_yasa_runtime)

    clinical_parser = subparsers.add_parser("run-sleep-edf-clinical-education")
    clinical_parser.add_argument("--config", default="configs/sleep_edf/default.yaml")
    clinical_parser.add_argument("--records", default=None)
    clinical_parser.add_argument("--output-prefix", default="pilot")
    clinical_parser.add_argument("--include-yasa", action="store_true")
    clinical_parser.set_defaults(func=sleep_edf_clinical_education)

    mit_download_parser = subparsers.add_parser("download-mit-bih-psg")
    mit_download_parser.add_argument(
        "--config", default="configs/mit_bih_psg/default.yaml"
    )
    mit_download_parser.add_argument("--records", default=None)
    mit_download_parser.add_argument("--overwrite", action="store_true")
    mit_download_parser.set_defaults(func=download_mit_bih_psg)

    mit_validate_parser = subparsers.add_parser("validate-mit-bih-psg")
    mit_validate_parser.add_argument(
        "--config", default="configs/mit_bih_psg/default.yaml"
    )
    mit_validate_parser.add_argument("--records", default=None)
    mit_validate_parser.set_defaults(func=validate_mit_bih_psg)

    mit_pilot_parser = subparsers.add_parser("run-mit-bih-psg-respiratory-pilot")
    mit_pilot_parser.add_argument(
        "--config", default="configs/mit_bih_psg/default.yaml"
    )
    mit_pilot_parser.add_argument("--records", default=None)
    mit_pilot_parser.add_argument("--output-prefix", default=None)
    mit_pilot_parser.set_defaults(func=mit_bih_psg_respiratory_pilot)

    mit_core_parser = subparsers.add_parser("run-mit-bih-psg-core")
    mit_core_parser.add_argument("--config", default="configs/mit_bih_psg/default.yaml")
    mit_core_parser.add_argument("--records", default=None)
    mit_core_parser.add_argument("--run-root", default="runs")
    mit_core_parser.set_defaults(func=mit_bih_psg_core)

    run_parser = subparsers.add_parser("run-ecg-core")
    run_parser.add_argument("--config", default="configs/hrv/core.yaml")
    run_parser.add_argument("--records", default=None)
    run_parser.add_argument("--run-root", default="runs")
    run_parser.set_defaults(func=run_ecg_core)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
