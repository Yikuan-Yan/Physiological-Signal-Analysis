from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any
import re

import numpy as np
import pandas as pd
from sklearn.metrics import cohen_kappa_score
from sklearn.metrics import confusion_matrix
from sklearn.metrics import precision_recall_fscore_support

from physio_signal_lab.features.sleep_stages import (
    SLEEP_STAGE_MAPPING_VERSION,
    map_rk_label,
)
from physio_signal_lab.io.sleep_edf import parse_sleep_edf_filename


SLEEP_STAGE_DESCRIPTION_RE = re.compile(r"^Sleep stage (?P<label>[W1234RM?])$")
STAGE_ORDER = ("WAKE", "N1", "N2", "N3", "REM")
YASA_TO_STAGE = {
    "W": "WAKE",
    "WAKE": "WAKE",
    "N1": "N1",
    "N2": "N2",
    "N3": "N3",
    "R": "REM",
    "REM": "REM",
}
PROBABILITY_COLUMNS = {
    "WAKE": "prob_wake",
    "N1": "prob_n1",
    "N2": "prob_n2",
    "N3": "prob_n3",
    "REM": "prob_rem",
}


@dataclass(frozen=True)
class SleepEdfPaths:
    record_id: str
    participant_id: str
    subject_id: int
    night_id: int
    psg_path: Path
    hypnogram_path: Path


def parse_sleep_stage_description(description: str) -> str:
    if str(description) == "Movement time":
        return "M"
    match = SLEEP_STAGE_DESCRIPTION_RE.match(str(description))
    if match is None:
        raise ValueError(
            f"Unsupported Sleep-EDF annotation description: {description!r}"
        )
    return match.group("label")


def expand_stage_annotations(
    annotations: pd.DataFrame,
    *,
    record_id: str,
    signal_duration_seconds: float,
    epoch_seconds: float,
    mapping_version: str = SLEEP_STAGE_MAPPING_VERSION,
) -> pd.DataFrame:
    if signal_duration_seconds <= 0:
        raise ValueError("signal_duration_seconds must be positive")
    if epoch_seconds <= 0:
        raise ValueError("epoch_seconds must be positive")

    expected_epochs = int(np.floor(signal_duration_seconds / epoch_seconds + 1e-9))
    rows_by_epoch: dict[int, dict[str, Any]] = {}
    for _, annotation in annotations.sort_values("onset").iterrows():
        onset = float(annotation["onset"])
        duration = float(annotation["duration"])
        if duration <= 0 or onset >= signal_duration_seconds:
            continue
        onset_index_float = onset / epoch_seconds
        onset_index = int(round(onset_index_float))
        if not np.isclose(onset_index_float, onset_index, atol=1e-6):
            raise ValueError(
                f"Annotation onset is not aligned to {epoch_seconds:g} s epochs "
                f"for {record_id}: {onset:g}"
            )
        stop = min(onset + duration, signal_duration_seconds)
        n_epochs = int(np.floor((stop - onset) / epoch_seconds + 1e-9))
        if n_epochs <= 0:
            continue
        rk_label = parse_sleep_stage_description(str(annotation["description"]))
        mapped = map_rk_label(rk_label)
        for offset in range(n_epochs):
            epoch_index = onset_index + offset
            if epoch_index >= expected_epochs:
                break
            if epoch_index in rows_by_epoch:
                raise ValueError(
                    f"Overlapping Sleep-EDF annotations at epoch {epoch_index} for {record_id}"
                )
            rows_by_epoch[epoch_index] = {
                "record_id": record_id,
                "epoch_index": epoch_index,
                "onset_seconds": float(epoch_index) * float(epoch_seconds),
                "duration_seconds": float(epoch_seconds),
                "rk_label": rk_label,
                "source_label": rk_label,
                "mapped_stage": mapped if mapped is not None else "",
                "canonical_label": mapped if mapped is not None else "",
                "included": mapped is not None,
                "missing_or_excluded_reason": ""
                if mapped is not None
                else "excluded_source_stage",
                "mapping_version": mapping_version,
            }

    rows = []
    for epoch_index in range(expected_epochs):
        rows.append(
            rows_by_epoch.get(
                epoch_index,
                {
                    "record_id": record_id,
                    "epoch_index": epoch_index,
                    "onset_seconds": float(epoch_index) * float(epoch_seconds),
                    "duration_seconds": float(epoch_seconds),
                    "rk_label": "",
                    "source_label": "",
                    "mapped_stage": "",
                    "canonical_label": "",
                    "included": False,
                    "missing_or_excluded_reason": "missing_annotation",
                    "mapping_version": mapping_version,
                },
            )
        )
    labels = pd.DataFrame(rows)
    if labels.empty:
        raise ValueError(f"No epoch labels expanded for {record_id}")
    if int(labels["epoch_index"].max()) + 1 > expected_epochs:
        raise ValueError(f"Expanded labels exceed signal duration for {record_id}")
    return labels


def apply_evaluation_window(
    labels: pd.DataFrame,
    *,
    mode: str,
    epoch_seconds: float,
    operational_duration_s: float = 12 * 60 * 60,
    external_start_s: float | None = None,
    external_end_s: float | None = None,
    reference_trim_margin_s: float = 30 * 60,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    if epoch_seconds <= 0:
        raise ValueError("epoch_seconds must be positive")
    if labels.empty or labels["record_id"].nunique() != 1:
        raise ValueError("evaluation window requires exactly one non-empty record")
    ordered = labels.sort_values("epoch_index", kind="stable").copy()
    if ordered["epoch_index"].duplicated().any():
        raise ValueError("epoch_index must be unique within a record")
    full_start = int(ordered["epoch_index"].min())
    full_end = int(ordered["epoch_index"].max()) + 1
    is_label_informed = False

    if mode == "full_record":
        start_epoch, end_epoch = full_start, full_end
        source = "full_record"
    elif mode == "fixed_elapsed_operational":
        if operational_duration_s <= 0:
            raise ValueError("operational_duration_s must be positive")
        start_epoch = full_start
        duration_epochs = int(np.floor(operational_duration_s / epoch_seconds))
        end_epoch = min(full_end, start_epoch + duration_epochs)
        source = "preregistered_fixed_elapsed_from_record_start"
    elif mode == "external_sleep_opportunity":
        if external_start_s is None or external_end_s is None:
            raise ValueError(
                "external_sleep_opportunity requires start and end boundaries"
            )
        if external_end_s <= external_start_s:
            raise ValueError("external sleep-opportunity end must follow start")
        start_float = external_start_s / epoch_seconds
        end_float = external_end_s / epoch_seconds
        if not np.isclose(start_float, round(start_float), atol=1e-9) or not np.isclose(
            end_float, round(end_float), atol=1e-9
        ):
            raise ValueError("external boundaries must align to epoch grid")
        start_epoch = max(full_start, int(round(start_float)))
        end_epoch = min(full_end, int(round(end_float)))
        source = "external_sleep_opportunity"
    elif mode == "reference_trim_30m_sensitivity":
        sleep = ordered[
            ordered["included"] & (ordered["mapped_stage"].astype(str) != "WAKE")
        ]
        if sleep.empty:
            raise ValueError(
                "reference trim requires at least one included sleep epoch"
            )
        margin_epochs = int(round(reference_trim_margin_s / epoch_seconds))
        start_epoch = max(full_start, int(sleep["epoch_index"].min()) - margin_epochs)
        end_epoch = min(
            full_end,
            int(sleep["epoch_index"].max()) + 1 + margin_epochs,
        )
        source = "reference_first_last_sleep_plus_margin"
        is_label_informed = True
    else:
        raise ValueError(f"Unsupported evaluation window mode: {mode}")
    if end_epoch <= start_epoch:
        raise ValueError("evaluation window contains no epochs")

    selected = ordered[
        (ordered["epoch_index"] >= start_epoch) & (ordered["epoch_index"] < end_epoch)
    ].copy()
    metadata = {
        "window_mode": mode,
        "window_source": source,
        "window_start_epoch": start_epoch,
        "window_end_epoch": end_epoch,
        "window_start_s": float(start_epoch * epoch_seconds),
        "window_end_s": float(end_epoch * epoch_seconds),
        "window_duration_s": float((end_epoch - start_epoch) * epoch_seconds),
        "is_label_informed": is_label_informed,
    }
    for key, value in metadata.items():
        selected[key] = value
    return selected, metadata


def read_sleep_edf_epoch_labels(
    paths: SleepEdfPaths,
    *,
    epoch_seconds: float,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    try:
        import mne
    except ImportError as exc:
        raise RuntimeError(
            "MNE is required for Sleep-EDF EDF/hypnogram reading. "
            "Install with `uv sync --extra sleep --extra dev`."
        ) from exc

    raw = mne.io.read_raw_edf(paths.psg_path, preload=False, verbose="ERROR")
    annotations = mne.read_annotations(paths.hypnogram_path)
    annotation_frame = pd.DataFrame(
        {
            "onset": annotations.onset,
            "duration": annotations.duration,
            "description": annotations.description.astype(str),
        }
    )
    duration_seconds = float(raw.n_times / raw.info["sfreq"])
    labels = expand_stage_annotations(
        annotation_frame,
        record_id=paths.record_id,
        signal_duration_seconds=duration_seconds,
        epoch_seconds=epoch_seconds,
    )
    labels.insert(1, "participant_id", paths.participant_id)
    labels.insert(2, "subject_id", paths.subject_id)
    labels.insert(3, "night_id", paths.night_id)
    metadata = {
        "record_id": paths.record_id,
        "participant_id": paths.participant_id,
        "subject_id": paths.subject_id,
        "night_id": paths.night_id,
        "sampling_rate_hz": float(raw.info["sfreq"]),
        "duration_seconds": duration_seconds,
        "raw_epoch_count": int(np.floor(duration_seconds / epoch_seconds + 1e-9)),
        "expanded_epoch_count": int(len(labels)),
        "included_epoch_count": int(labels["included"].sum()),
        "excluded_epoch_count": int((~labels["included"]).sum()),
        "channel_names": ";".join(raw.ch_names),
    }
    return labels, metadata


def map_yasa_stage(stage: str) -> str:
    value = str(stage).strip()
    if value not in YASA_TO_STAGE:
        raise ValueError(f"Unsupported YASA sleep stage label: {stage!r}")
    return YASA_TO_STAGE[value]


def run_yasa_predictions(
    paths: SleepEdfPaths,
    *,
    eeg_name: str,
    eog_name: str | None,
    emg_name: str | None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    try:
        import mne
        import yasa
    except ImportError as exc:
        raise RuntimeError(
            "YASA and MNE are required for YASA sleep staging. "
            "Use Python 3.12 with `uv sync --python 3.12 --extra sleep --extra dev`."
        ) from exc

    raw = mne.io.read_raw_edf(paths.psg_path, preload=True, verbose="ERROR")
    staging = yasa.SleepStaging(
        raw,
        eeg_name=eeg_name,
        eog_name=eog_name,
        emg_name=emg_name,
    )
    predicted = staging.predict()
    if hasattr(predicted, "hypno"):
        predicted_raw = predicted.hypno.astype(str).tolist()
    else:
        predicted_raw = [str(stage) for stage in predicted]
    predictions = pd.DataFrame(
        {
            "record_id": paths.record_id,
            "participant_id": paths.participant_id,
            "epoch_index": np.arange(len(predicted_raw), dtype=int),
            "yasa_stage_raw": predicted_raw,
            "predicted_stage": [map_yasa_stage(stage) for stage in predicted_raw],
        }
    )

    if hasattr(predicted, "proba") and predicted.proba is not None:
        probability = predicted.proba
    else:
        probability = staging.predict_proba()
    probability = probability.rename(
        columns={
            column: f"prob_{map_yasa_stage(str(column)).lower()}"
            for column in probability.columns
        }
    )
    probability.insert(0, "epoch_index", np.arange(len(probability), dtype=int))
    probability.insert(0, "participant_id", paths.participant_id)
    probability.insert(0, "record_id", paths.record_id)
    return predictions, probability


def paths_from_selection(
    selection: pd.DataFrame, records: list[str]
) -> list[SleepEdfPaths]:
    if not records:
        raise ValueError("At least one Sleep-EDF record must be requested")
    wanted = set(records)
    source = selection.copy()
    if "included" in source.columns:
        source = source[source["included"].astype(str).str.lower() == "true"].copy()
    selected = source[source["recording_id"].isin(wanted)].copy()
    found = set(selected["recording_id"].astype(str))
    missing = sorted(wanted - found)
    if missing:
        raise ValueError(f"Requested Sleep-EDF records are not selected: {missing}")
    if selected.empty:
        raise ValueError("No selected Sleep-EDF records found")
    output = []
    for _, row in selected.iterrows():
        psg_filename = row.get("psg_filename")
        if psg_filename is None or pd.isna(psg_filename):
            psg_filename = f"{row['recording_id']}E0-PSG.edf"
        parsed = parse_sleep_edf_filename(str(psg_filename))
        participant_value = row.get("participant_id", parsed.participant_id)
        participant_id = (
            parsed.participant_id
            if pd.isna(participant_value)
            else str(participant_value)
        )
        subject_id = int(row.get("subject_id", parsed.subject_id))
        if subject_id == parsed.legacy_subject_id:
            subject_id = parsed.subject_id
        night_id = int(row.get("night_id", row.get("night", parsed.night_id)))
        output.append(
            SleepEdfPaths(
                record_id=str(row["recording_id"]),
                participant_id=participant_id,
                subject_id=subject_id,
                night_id=night_id,
                psg_path=Path(str(row["psg_local_path"])),
                hypnogram_path=Path(str(row["hypnogram_local_path"])),
            )
        )
    return output


def per_record_majority_oracle_predictions(labels: pd.DataFrame) -> pd.DataFrame:
    included = labels[labels["included"]].copy()
    if included.empty:
        raise ValueError("No included sleep-stage epochs available")
    rows: list[pd.DataFrame] = []
    for record_id, group in included.groupby("record_id", sort=True):
        counts = group["mapped_stage"].value_counts()
        majority_stage = str(counts.sort_values(ascending=False).index[0])
        predicted = group.copy()
        predicted["predicted_stage"] = majority_stage
        predicted["baseline_type"] = "per_record_majority_oracle"
        rows.append(predicted)
    return pd.concat(rows, ignore_index=True)


def _majority_stage(values: pd.Series) -> str:
    counts = values.astype(str).value_counts()
    return max(
        STAGE_ORDER,
        key=lambda stage: (int(counts.get(stage, 0)), -STAGE_ORDER.index(stage)),
    )


def always_wake_predictions(
    labels: pd.DataFrame,
    *,
    baseline_version: str = "always-wake-v1.0",
) -> pd.DataFrame:
    included = labels[labels["included"]].copy()
    if included.empty:
        raise ValueError("No included sleep-stage epochs available")
    included["predicted_stage"] = "WAKE"
    included["baseline_type"] = "always_wake"
    included["baseline_version"] = baseline_version
    included["fit_cohort"] = "none"
    included["split"] = "fixed_rule"
    included["seed"] = 0
    return included


def frozen_development_majority_predictions(
    labels: pd.DataFrame,
    *,
    frozen_stage: str,
    fit_cohort: str,
    baseline_version: str,
) -> pd.DataFrame:
    if frozen_stage not in STAGE_ORDER:
        raise ValueError(f"Unsupported frozen majority stage: {frozen_stage}")
    included = labels[labels["included"]].copy()
    if included.empty:
        raise ValueError("No included sleep-stage epochs available")
    included["predicted_stage"] = frozen_stage
    included["baseline_type"] = "frozen_development_majority"
    included["baseline_version"] = baseline_version
    included["fit_cohort"] = fit_cohort
    included["split"] = "frozen_external_development"
    included["seed"] = 0
    return included


def leave_one_participant_out_majority_predictions(
    labels: pd.DataFrame,
    *,
    baseline_version: str = "lopo-majority-v1.0",
) -> pd.DataFrame:
    required = {"participant_id", "included", "mapped_stage"}
    missing = sorted(required - set(labels.columns))
    if missing:
        raise ValueError(f"Missing participant baseline columns: {missing}")
    included = labels[labels["included"]].copy()
    participants = sorted(included["participant_id"].astype(str).unique())
    if len(participants) < 2:
        raise ValueError("LOPO majority baseline requires at least two participants")
    rows = []
    for participant_id in participants:
        test = included[included["participant_id"].astype(str) == participant_id].copy()
        fit = included[included["participant_id"].astype(str) != participant_id]
        majority = _majority_stage(fit["mapped_stage"])
        test["predicted_stage"] = majority
        test["baseline_type"] = "leave_one_participant_out_majority"
        test["baseline_version"] = baseline_version
        test["fit_cohort"] = ";".join(
            sorted(fit["participant_id"].astype(str).unique())
        )
        test["split"] = f"held_out:{participant_id}"
        test["seed"] = 0
        rows.append(test)
    return pd.concat(rows, ignore_index=True)


def global_majority_stage_predictions(labels: pd.DataFrame) -> pd.DataFrame:
    included = labels[labels["included"]].copy()
    if included.empty:
        raise ValueError("No included sleep-stage epochs available")
    counts = included["mapped_stage"].value_counts()
    majority_stage = str(counts.sort_values(ascending=False).index[0])
    predicted = included.copy()
    predicted["predicted_stage"] = majority_stage
    predicted["baseline_type"] = "global_majority"
    return predicted


def majority_stage_predictions(labels: pd.DataFrame) -> pd.DataFrame:
    return per_record_majority_oracle_predictions(labels)


def align_model_predictions(
    labels: pd.DataFrame,
    predictions: pd.DataFrame,
    *,
    model_name: str,
) -> pd.DataFrame:
    included = labels[labels["included"]].copy()
    merged = included.merge(
        predictions[["record_id", "epoch_index", "predicted_stage"]],
        on=["record_id", "epoch_index"],
        how="inner",
    )
    if len(merged) != len(included):
        raise ValueError(
            f"{model_name} predictions do not cover all included epochs: "
            f"{len(merged)} matched vs {len(included)} labels"
        )
    merged["model"] = model_name
    return merged


def _metrics_row(
    *,
    record_id: str,
    y_true: list[str],
    y_pred: list[str],
    model_name: str,
) -> dict[str, Any]:
    precision, recall, f1, support = precision_recall_fscore_support(
        y_true,
        y_pred,
        labels=list(STAGE_ORDER),
        zero_division=0,
    )
    present = support > 0
    balanced_accuracy = (
        float(np.mean(recall[present])) if np.any(present) else float("nan")
    )
    unique_labels = set(y_true) | set(y_pred)
    kappa = (
        float(cohen_kappa_score(y_true, y_pred, labels=list(STAGE_ORDER)))
        if len(unique_labels) >= 2
        else float("nan")
    )
    row: dict[str, Any] = {
        "record_id": record_id,
        "model": model_name,
        "epoch_count": len(y_true),
        "majority_reference_stage": pd.Series(y_true).mode().sort_values().iloc[0],
        "predicted_majority_stage": pd.Series(y_pred).mode().sort_values().iloc[0],
        "accuracy": float(np.mean(np.asarray(y_true) == np.asarray(y_pred))),
        "balanced_accuracy": balanced_accuracy,
        "cohen_kappa": kappa,
        "macro_f1": float(np.mean(f1)),
    }
    for stage, p, r, f, n in zip(STAGE_ORDER, precision, recall, f1, support):
        key = stage.lower()
        row[f"{key}_precision"] = float(p)
        row[f"{key}_recall"] = float(r)
        row[f"{key}_f1"] = float(f)
        row[f"{key}_support"] = int(n)
    return row


def sleep_stage_metrics(predictions: pd.DataFrame, *, model_name: str) -> pd.DataFrame:
    rows = []
    for record_id, group in predictions.groupby("record_id", sort=True):
        rows.append(
            _metrics_row(
                record_id=str(record_id),
                y_true=group["mapped_stage"].astype(str).tolist(),
                y_pred=group["predicted_stage"].astype(str).tolist(),
                model_name=model_name,
            )
        )
    rows.append(
        _metrics_row(
            record_id="all",
            y_true=predictions["mapped_stage"].astype(str).tolist(),
            y_pred=predictions["predicted_stage"].astype(str).tolist(),
            model_name=model_name,
        )
    )
    return pd.DataFrame(rows)


def participant_level_metrics(
    predictions: pd.DataFrame,
    *,
    model_name: str,
) -> pd.DataFrame:
    if "participant_id" not in predictions:
        raise ValueError("participant_id is required for participant-level metrics")
    rows = []
    for participant_id, group in predictions.groupby("participant_id", sort=True):
        row = _metrics_row(
            record_id=str(participant_id),
            y_true=group["mapped_stage"].astype(str).tolist(),
            y_pred=group["predicted_stage"].astype(str).tolist(),
            model_name=model_name,
        )
        row["participant_id"] = str(participant_id)
        row["record_count"] = int(group["record_id"].nunique())
        rows.append(row)
    return pd.DataFrame(rows).drop(columns="record_id")


def pooled_epoch_metrics(
    predictions: pd.DataFrame,
    *,
    model_name: str,
) -> pd.DataFrame:
    row = _metrics_row(
        record_id="pooled_epochs",
        y_true=predictions["mapped_stage"].astype(str).tolist(),
        y_pred=predictions["predicted_stage"].astype(str).tolist(),
        model_name=model_name,
    )
    row["participant_count"] = int(predictions["participant_id"].nunique())
    row["record_count"] = int(predictions["record_id"].nunique())
    row["aggregation_level"] = "pooled_epoch"
    return pd.DataFrame([row])


def stage_metrics_table(
    predictions: pd.DataFrame,
    *,
    model_name: str,
) -> pd.DataFrame:
    y_true = predictions["mapped_stage"].astype(str).tolist()
    y_pred = predictions["predicted_stage"].astype(str).tolist()
    precision, recall, f1, support = precision_recall_fscore_support(
        y_true,
        y_pred,
        labels=list(STAGE_ORDER),
        zero_division=0,
    )
    return pd.DataFrame(
        {
            "model": model_name,
            "stage": STAGE_ORDER,
            "precision": precision.astype(float),
            "recall": recall.astype(float),
            "f1": f1.astype(float),
            "support": support.astype(int),
        }
    )


def confusion_matrix_tables(
    predictions: pd.DataFrame,
    *,
    model_name: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    matrix = confusion_matrix(
        predictions["mapped_stage"].astype(str),
        predictions["predicted_stage"].astype(str),
        labels=list(STAGE_ORDER),
    )
    counts = pd.DataFrame(matrix, index=STAGE_ORDER, columns=STAGE_ORDER)
    denominator = matrix.sum(axis=1, keepdims=True)
    normalized_values = np.divide(
        matrix,
        denominator,
        out=np.zeros_like(matrix, dtype=np.float64),
        where=denominator > 0,
    )
    normalized = pd.DataFrame(normalized_values, index=STAGE_ORDER, columns=STAGE_ORDER)
    for table in (counts, normalized):
        table.index.name = "reference_stage"
        table.reset_index(inplace=True)
        table.insert(0, "model", model_name)
    return counts, normalized


def participant_bootstrap_ci(
    predictions: pd.DataFrame,
    *,
    model_name: str,
    iterations: int,
    ci: float,
    seed: int,
) -> pd.DataFrame:
    required = {"participant_id", "record_id", "mapped_stage", "predicted_stage"}
    missing = sorted(required - set(predictions.columns))
    if missing:
        raise ValueError(f"Missing bootstrap columns: {missing}")
    if iterations <= 0 or not 0 < ci < 1:
        raise ValueError("iterations must be positive and ci must be in (0, 1)")
    participants = sorted(predictions["participant_id"].astype(str).unique())
    if not participants:
        raise ValueError("participant bootstrap requires non-empty predictions")
    record_matrices: dict[str, dict[str, np.ndarray]] = {}
    for (participant_id, record_id), group in predictions.groupby(
        ["participant_id", "record_id"], sort=True
    ):
        record_matrices.setdefault(str(participant_id), {})[str(record_id)] = (
            confusion_matrix(
                group["mapped_stage"].astype(str),
                group["predicted_stage"].astype(str),
                labels=list(STAGE_ORDER),
            ).astype(np.int64)
        )

    def metrics_from_matrix(matrix: np.ndarray) -> dict[str, float]:
        total = int(matrix.sum())
        row_sum = matrix.sum(axis=1)
        column_sum = matrix.sum(axis=0)
        diagonal = np.diag(matrix).astype(np.float64)
        recall = np.divide(
            diagonal,
            row_sum,
            out=np.zeros(len(STAGE_ORDER), dtype=np.float64),
            where=row_sum > 0,
        )
        precision = np.divide(
            diagonal,
            column_sum,
            out=np.zeros(len(STAGE_ORDER), dtype=np.float64),
            where=column_sum > 0,
        )
        f1 = np.divide(
            2.0 * precision * recall,
            precision + recall,
            out=np.zeros(len(STAGE_ORDER), dtype=np.float64),
            where=(precision + recall) > 0,
        )
        accuracy = float(diagonal.sum() / total)
        expected = float(np.dot(row_sum, column_sum) / (total * total))
        kappa = (
            float((accuracy - expected) / (1.0 - expected))
            if expected < 1.0
            else np.nan
        )
        return {
            "accuracy": accuracy,
            "balanced_accuracy": float(recall[row_sum > 0].mean()),
            "macro_f1": float(f1.mean()),
            "cohen_kappa": kappa,
        }

    rng = np.random.default_rng(seed)
    estimates = {
        name: []
        for name in ["accuracy", "balanced_accuracy", "macro_f1", "cohen_kappa"]
    }
    for _ in range(iterations):
        sampled_parts = rng.choice(participants, size=len(participants), replace=True)
        sample_matrix = np.zeros((len(STAGE_ORDER), len(STAGE_ORDER)), dtype=np.int64)
        for participant_id in sampled_parts:
            records = sorted(record_matrices[str(participant_id)])
            sampled_records = rng.choice(records, size=len(records), replace=True)
            for record_id in sampled_records:
                sample_matrix += record_matrices[str(participant_id)][str(record_id)]
        row = metrics_from_matrix(sample_matrix)
        for name in estimates:
            estimates[name].append(float(row[name]))

    point = _metrics_row(
        record_id="point",
        y_true=predictions["mapped_stage"].astype(str).tolist(),
        y_pred=predictions["predicted_stage"].astype(str).tolist(),
        model_name=model_name,
    )
    alpha = 1.0 - ci
    rows = []
    for metric, values in estimates.items():
        array = np.asarray(values, dtype=np.float64)
        finite = array[np.isfinite(array)]
        low, high = (
            np.quantile(finite, [alpha / 2.0, 1.0 - alpha / 2.0])
            if finite.size
            else (np.nan, np.nan)
        )
        rows.append(
            {
                "model": model_name,
                "metric": metric,
                "point_estimate": float(point[metric]),
                "ci_low": float(low),
                "ci_high": float(high),
                "ci": ci,
                "iterations": iterations,
                "seed": seed,
                "participant_count": len(participants),
                "record_count": int(predictions["record_id"].nunique()),
                "resampling_unit": "participant_then_night_with_replacement",
            }
        )
    return pd.DataFrame(rows)


def annotate_transition_neighborhood(
    predictions: pd.DataFrame,
    *,
    neighborhood_epochs: int,
) -> pd.DataFrame:
    if neighborhood_epochs < 0:
        raise ValueError("neighborhood_epochs must be non-negative")
    frames = []
    for _, group in predictions.groupby("record_id", sort=True):
        ordered = group.sort_values("epoch_index", kind="stable").copy()
        stages = ordered["mapped_stage"].astype(str).to_numpy()
        transition_positions = np.flatnonzero(stages[1:] != stages[:-1]) + 1
        near = np.zeros(len(ordered), dtype=bool)
        for position in transition_positions:
            start = max(0, int(position) - neighborhood_epochs)
            stop = min(len(ordered), int(position) + neighborhood_epochs + 1)
            near[start:stop] = True
        ordered["near_reference_transition"] = near
        ordered["transition_neighborhood_epochs"] = neighborhood_epochs
        frames.append(ordered)
    return pd.concat(frames, ignore_index=True)


def transition_stratified_metrics(
    predictions: pd.DataFrame,
    *,
    model_name: str,
    neighborhood_epochs: int,
) -> pd.DataFrame:
    annotated = annotate_transition_neighborhood(
        predictions,
        neighborhood_epochs=neighborhood_epochs,
    )
    rows = []
    for near_transition, group in annotated.groupby(
        "near_reference_transition", sort=True
    ):
        row = _metrics_row(
            record_id="transition_neighborhood" if near_transition else "stable_epochs",
            y_true=group["mapped_stage"].astype(str).tolist(),
            y_pred=group["predicted_stage"].astype(str).tolist(),
            model_name=model_name,
        )
        row["epoch_subset"] = "transition_neighborhood" if near_transition else "stable"
        row["transition_neighborhood_epochs"] = neighborhood_epochs
        rows.append(row)
    return pd.DataFrame(rows).drop(columns="record_id")


def confidence_analysis(
    predictions: pd.DataFrame,
    probabilities: pd.DataFrame,
    *,
    model_name: str,
    calibration_bins: int = 10,
    retained_thresholds: tuple[float, ...] = (0.0, 0.5, 0.6, 0.7, 0.8, 0.9),
    probability_tolerance: float = 1e-6,
) -> dict[str, pd.DataFrame]:
    if calibration_bins <= 1:
        raise ValueError("calibration_bins must exceed 1")
    probability_columns = list(PROBABILITY_COLUMNS.values())
    missing = sorted(set(probability_columns) - set(probabilities.columns))
    if missing:
        raise ValueError(f"Missing canonical probability columns: {missing}")
    keys = ["record_id", "epoch_index"]
    for table_name, table in [
        ("predictions", predictions),
        ("probabilities", probabilities),
    ]:
        if table.duplicated(keys).any():
            raise ValueError(f"Duplicate {table_name} record/epoch rows")
    if "run_id" in predictions or "run_id" in probabilities:
        if "run_id" not in predictions or "run_id" not in probabilities:
            raise ValueError("predictions and probabilities must both contain run_id")
        prediction_runs = set(predictions["run_id"].astype(str))
        probability_runs = set(probabilities["run_id"].astype(str))
        if len(prediction_runs) != 1 or prediction_runs != probability_runs:
            raise ValueError("predictions and probabilities must share one run_id")

    merged = predictions.merge(
        probabilities[keys + probability_columns],
        on=keys,
        how="inner",
        validate="one_to_one",
    )
    if len(merged) != len(predictions) or len(merged) != len(probabilities):
        raise ValueError("predictions and probabilities must cover identical epochs")
    matrix = merged[probability_columns].to_numpy(dtype=np.float64)
    if not np.isfinite(matrix).all() or np.any(matrix < 0) or np.any(matrix > 1):
        raise ValueError("probabilities must be finite and in [0, 1]")
    row_sums = matrix.sum(axis=1)
    if not np.allclose(row_sums, 1.0, rtol=0.0, atol=probability_tolerance):
        raise ValueError("probability rows must sum to one")
    argmax_index = np.argmax(matrix, axis=1)
    argmax_stage = np.asarray(STAGE_ORDER, dtype=object)[argmax_index]
    if not np.array_equal(
        argmax_stage, merged["predicted_stage"].astype(str).to_numpy()
    ):
        raise ValueError("predicted_stage must match probability argmax")
    merged["confidence"] = matrix.max(axis=1)

    histogram_rows = []
    bin_index = np.minimum(
        (merged["confidence"].to_numpy() * calibration_bins).astype(int),
        calibration_bins - 1,
    )
    for index in range(calibration_bins):
        mask = bin_index == index
        histogram_rows.append(
            {
                "model": model_name,
                "bin_index": index,
                "confidence_low": index / calibration_bins,
                "confidence_high": (index + 1) / calibration_bins,
                "epoch_count": int(mask.sum()),
            }
        )

    coverage_rows = []
    for threshold in retained_thresholds:
        retained = merged[merged["confidence"] >= threshold]
        if retained.empty:
            accuracy = np.nan
            macro_f1 = np.nan
        else:
            row = _metrics_row(
                record_id="retained",
                y_true=retained["mapped_stage"].astype(str).tolist(),
                y_pred=retained["predicted_stage"].astype(str).tolist(),
                model_name=model_name,
            )
            accuracy = row["accuracy"]
            macro_f1 = row["macro_f1"]
        coverage_rows.append(
            {
                "model": model_name,
                "confidence_threshold": threshold,
                "retained_epochs": int(len(retained)),
                "retained_coverage": len(retained) / len(merged),
                "accuracy": accuracy,
                "macro_f1": macro_f1,
            }
        )

    calibration_rows = []
    for stage, column in PROBABILITY_COLUMNS.items():
        probabilities_for_stage = merged[column].to_numpy(dtype=np.float64)
        class_bin = np.minimum(
            (probabilities_for_stage * calibration_bins).astype(int),
            calibration_bins - 1,
        )
        observed = (merged["mapped_stage"].astype(str).to_numpy() == stage).astype(
            float
        )
        for index in range(calibration_bins):
            mask = class_bin == index
            calibration_rows.append(
                {
                    "model": model_name,
                    "stage": stage,
                    "bin_index": index,
                    "probability_low": index / calibration_bins,
                    "probability_high": (index + 1) / calibration_bins,
                    "epoch_count": int(mask.sum()),
                    "mean_predicted_probability": float(
                        probabilities_for_stage[mask].mean()
                    )
                    if mask.any()
                    else np.nan,
                    "observed_frequency": float(observed[mask].mean())
                    if mask.any()
                    else np.nan,
                }
            )
    calibration = pd.DataFrame(calibration_rows)
    calibration["absolute_calibration_error"] = (
        calibration["mean_predicted_probability"] - calibration["observed_frequency"]
    ).abs()
    return {
        "epochs": merged,
        "confidence_histogram": pd.DataFrame(histogram_rows),
        "retained_coverage": pd.DataFrame(coverage_rows),
        "classwise_calibration": calibration,
    }


def stage_summary(labels: pd.DataFrame, metadata: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for record_id, group in labels.groupby("record_id", sort=True):
        included = group[group["included"]]
        counts = included["mapped_stage"].value_counts().to_dict()
        row = {
            "record_id": record_id,
            "total_epochs": int(len(group)),
            "included_epochs": int(len(included)),
            "excluded_epochs": int((~group["included"]).sum()),
        }
        for stage in STAGE_ORDER:
            row[f"{stage.lower()}_epochs"] = int(counts.get(stage, 0))
        rows.append(row)
    summary = pd.DataFrame(rows)
    return summary.merge(metadata, on="record_id", how="left")
