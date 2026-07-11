from __future__ import annotations

from pathlib import Path
import argparse
import hashlib
import importlib.util
from importlib.metadata import version
import json
import sys
import time
import warnings

import numpy as np
import pandas as pd

from physio_signal_lab.evaluation.sleep_staging import map_yasa_stage


def _elapsed(start: float) -> float:
    return round(time.perf_counter() - start, 6)


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _resolve_model(model_manifest_path: str | Path) -> tuple[Path, dict[str, object]]:
    manifest = json.loads(Path(model_manifest_path).read_text(encoding="utf-8"))
    yasa_spec = importlib.util.find_spec("yasa")
    if yasa_spec is None or yasa_spec.origin is None:
        raise RuntimeError("YASA package cannot be resolved")
    package_root = Path(yasa_spec.origin).resolve().parent.parent
    model_path = package_root / str(manifest["model_package_relative_path"])
    if not model_path.is_file():
        raise FileNotFoundError(model_path)
    observed = _sha256_file(model_path)
    if observed != manifest["model_sha256"]:
        raise ValueError(
            f"YASA model hash mismatch: {observed} != {manifest['model_sha256']}"
        )
    return model_path, manifest


def run_worker(args: argparse.Namespace) -> dict[str, object]:
    timings: dict[str, float] = {}
    total_start = time.perf_counter()

    stage_start = time.perf_counter()
    import mne
    import sklearn
    import yasa

    try:
        from sklearn.exceptions import InconsistentVersionWarning
    except ImportError:
        InconsistentVersionWarning = Warning

    timings["import_seconds"] = _elapsed(stage_start)

    stage_start = time.perf_counter()
    raw = mne.io.read_raw_edf(Path(args.psg_path), preload=True, verbose="ERROR")
    timings["read_edf_seconds"] = _elapsed(stage_start)
    original_duration = float(raw.n_times / raw.info["sfreq"])

    if args.crop_seconds is not None:
        stage_start = time.perf_counter()
        stop = min(float(args.crop_seconds), original_duration)
        raw.crop(tmin=0.0, tmax=stop - 1.0 / float(raw.info["sfreq"]))
        timings["crop_seconds_elapsed"] = _elapsed(stage_start)

    cropped_duration = float(raw.n_times / raw.info["sfreq"])

    stage_start = time.perf_counter()
    staging = yasa.SleepStaging(
        raw,
        eeg_name=args.eeg_name,
        eog_name=args.eog_name,
        emg_name=args.emg_name,
    )
    timings["constructor_seconds"] = _elapsed(stage_start)

    stage_start = time.perf_counter()
    model_path, model_manifest = _resolve_model(args.model_manifest)
    with warnings.catch_warnings():
        warnings.simplefilter("error", InconsistentVersionWarning)
        predictions = staging.predict(path_to_model=str(model_path))
    timings["predict_seconds"] = _elapsed(stage_start)

    stage_start = time.perf_counter()
    if hasattr(predictions, "proba") and predictions.proba is not None:
        probabilities = predictions.proba
    else:
        probabilities = staging.predict_proba()
    timings["predict_proba_seconds"] = _elapsed(stage_start)

    environment_identity = {
        "python": sys.version.split()[0],
        "mne": mne.__version__,
        "yasa": yasa.__version__,
        "scikit_learn": sklearn.__version__,
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "scipy": version("scipy"),
        "numba": version("numba"),
        "lightgbm": version("lightgbm"),
        "joblib": version("joblib"),
        "model_sha256": model_manifest["model_sha256"],
        "channels": [args.eeg_name, args.eog_name, args.emg_name],
    }
    environment_hash = hashlib.sha256(
        json.dumps(environment_identity, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()

    if hasattr(predictions, "hypno"):
        predicted_raw = predictions.hypno.astype(str).tolist()
    else:
        predicted_raw = [str(stage) for stage in predictions]
    if args.predictions_out:
        predictions_frame = pd.DataFrame(
            {
                "record_id": args.record_id,
                "run_id": args.run_id,
                "window_mode": args.window_mode,
                "model_artifact_hash": model_manifest["model_sha256"],
                "worker_environment_hash": environment_hash,
                "warnings": "",
                "epoch_index": np.arange(len(predicted_raw), dtype=int),
                "yasa_stage_raw": predicted_raw,
                "predicted_stage": [map_yasa_stage(stage) for stage in predicted_raw],
            }
        )
        predictions_out = Path(args.predictions_out)
        predictions_out.parent.mkdir(parents=True, exist_ok=True)
        predictions_frame.to_csv(predictions_out, index=False)

    if args.probabilities_out:
        probability_frame = probabilities.rename(
            columns={
                column: f"prob_{map_yasa_stage(str(column)).lower()}"
                for column in probabilities.columns
            }
        )
        probability_frame.insert(
            0, "epoch_index", np.arange(len(probability_frame), dtype=int)
        )
        probability_frame.insert(0, "worker_environment_hash", environment_hash)
        probability_frame.insert(
            0, "model_artifact_hash", model_manifest["model_sha256"]
        )
        probability_frame.insert(0, "window_mode", args.window_mode)
        probability_frame.insert(0, "run_id", args.run_id)
        probability_frame.insert(0, "record_id", args.record_id)
        probabilities_out = Path(args.probabilities_out)
        probabilities_out.parent.mkdir(parents=True, exist_ok=True)
        probability_frame.to_csv(probabilities_out, index=False)

    result: dict[str, object] = {
        "run_id": args.run_id,
        "record_id": args.record_id,
        "status": "completed",
        "python": sys.version.split()[0],
        "mne_version": mne.__version__,
        "yasa_version": yasa.__version__,
        "scikit_learn_version": sklearn.__version__,
        "model_name": model_manifest["model_name"],
        "model_artifact_hash": model_manifest["model_sha256"],
        "worker_environment_hash": environment_hash,
        "window_mode": args.window_mode,
        "psg_sha256": _sha256_file(Path(args.psg_path)),
        "channel_mapping": {
            "eeg": args.eeg_name,
            "eog": args.eog_name,
            "emg": args.emg_name,
        },
        "warnings": [],
        "sampling_rate_hz": float(raw.info["sfreq"]),
        "original_duration_seconds": original_duration,
        "cropped_duration_seconds": cropped_duration,
        "predicted_epochs": int(len(predictions)),
        "probability_rows": int(len(probabilities)),
        "predictions_out": args.predictions_out or "",
        "probabilities_out": args.probabilities_out or "",
        "total_seconds": _elapsed(total_start),
    }
    result.update(timings)
    return result


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="yasa-profile-worker")
    parser.add_argument("--record-id", required=True)
    parser.add_argument("--psg-path", required=True)
    parser.add_argument("--eeg-name", required=True)
    parser.add_argument("--eog-name", default=None)
    parser.add_argument("--emg-name", default=None)
    parser.add_argument("--model-manifest", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--window-mode", required=True)
    parser.add_argument("--crop-seconds", type=float, default=None)
    parser.add_argument("--predictions-out", default=None)
    parser.add_argument("--probabilities-out", default=None)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = run_worker(args)
    except Exception as exc:
        print(
            json.dumps(
                {
                    "run_id": args.run_id,
                    "record_id": args.record_id,
                    "status": "error",
                    "error_type": type(exc).__name__,
                    "error": str(exc),
                },
                sort_keys=True,
            )
        )
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
