from pathlib import Path

import pandas as pd
import pytest

from physio_signal_lab.config import load_config
from physio_signal_lab.features.sleep_stages import (
    count_mapped_stages,
    map_rk_label,
    sleep_stage_mapping_rows,
    validate_epoch_alignment,
)
from physio_signal_lab.io.sleep_edf import (
    build_sleep_cassette_selection,
    download_file,
    extract_edf_filenames,
    migrate_sleep_edf_selection,
    parse_sleep_edf_filename,
    update_manifest_checksums,
    validate_sleep_edf_manifest,
)
from physio_signal_lab.manifest import MANIFEST_COLUMNS
from physio_signal_lab.evaluation.sleep_staging import (
    align_model_predictions,
    always_wake_predictions,
    apply_evaluation_window,
    expand_stage_annotations,
    frozen_development_majority_predictions,
    confusion_matrix_tables,
    confidence_analysis,
    global_majority_stage_predictions,
    majority_stage_predictions,
    leave_one_participant_out_majority_predictions,
    per_record_majority_oracle_predictions,
    map_yasa_stage,
    paths_from_selection,
    parse_sleep_stage_description,
    participant_bootstrap_ci,
    participant_level_metrics,
    pooled_epoch_metrics,
    sleep_stage_metrics,
    stage_metrics_table,
    annotate_transition_neighborhood,
    transition_stratified_metrics,
)
from physio_signal_lab.sleep_edf_preflight import run_sleep_edf_preflight
from physio_signal_lab.sleep_outputs import (
    clean_output_prefix,
    scoped_sleep_edf_output_path,
)
from physio_signal_lab.sleep_quality import (
    build_clinical_question_ranking,
    build_yasa_discrepancy_table,
    build_clinical_indicators,
    sleep_quality_metrics,
)
from physio_signal_lab.yasa_profile import build_yasa_profile_report


FIXTURE_FILENAMES = [
    "SC4001E0-PSG.edf",
    "SC4001EC-Hypnogram.edf",
    "SC4002E0-PSG.edf",
    "SC4002EC-Hypnogram.edf",
    "SC4011E0-PSG.edf",
    "SC4011EH-Hypnogram.edf",
    "SC4021E0-PSG.edf",
    "SC4021EH-Hypnogram.edf",
    "SC4031E0-PSG.edf",
    "SC4031EC-Hypnogram.edf",
    "SC4041E0-PSG.edf",
    "SC4041EC-Hypnogram.edf",
    "SC4051E0-PSG.edf",
    "SC4051EC-Hypnogram.edf",
    "SC4061E0-PSG.edf",
    "SC4061EC-Hypnogram.edf",
    "SC4071E0-PSG.edf",
    "SC4071EC-Hypnogram.edf",
    "SC4081E0-PSG.edf",
    "SC4081EC-Hypnogram.edf",
    "SC4091E0-PSG.edf",
    "SC4091EC-Hypnogram.edf",
    "SC4101E0-PSG.edf",
    "SC4101EC-Hypnogram.edf",
    "SC4111E0-PSG.edf",
    "SC4111EC-Hypnogram.edf",
    "SC4121E0-PSG.edf",
    "SC4121EC-Hypnogram.edf",
    "SC4131E0-PSG.edf",
    "SC4131EC-Hypnogram.edf",
    "SC4141E0-PSG.edf",
    "SC4141EU-Hypnogram.edf",
    "SC4151E0-PSG.edf",
    "SC4151EC-Hypnogram.edf",
    "SC4161E0-PSG.edf",
    "SC4161EC-Hypnogram.edf",
    "SC4171E0-PSG.edf",
    "SC4171EU-Hypnogram.edf",
    "SC4181E0-PSG.edf",
    "SC4181EC-Hypnogram.edf",
    "SC4191E0-PSG.edf",
    "SC4191EP-Hypnogram.edf",
    "ST7011J0-PSG.edf",
    "ST7011JP-Hypnogram.edf",
]


def test_parse_sleep_edf_filename_for_psg_and_hypnogram():
    psg = parse_sleep_edf_filename("SC4001E0-PSG.edf")
    hypnogram = parse_sleep_edf_filename("SC4001EC-Hypnogram.edf")

    assert psg.cohort == "sleep-cassette"
    assert psg.cohort_code == "SC"
    assert psg.series_id == 4
    assert psg.subject_id == 0
    assert psg.participant_id == "SC4-00"
    assert psg.night_id == 1
    assert psg.kind == "PSG"
    assert psg.recording_id == "SC4001"
    assert psg.original_filename == "SC4001E0-PSG.edf"
    assert psg.legacy_subject_id == 400
    assert hypnogram.kind == "Hypnogram"
    assert hypnogram.file_code == "EC"
    assert hypnogram.participant_id == psg.participant_id


def test_parse_sleep_edf_filename_groups_two_nights_for_one_participant():
    first = parse_sleep_edf_filename("SC4001E0-PSG.edf")
    second = parse_sleep_edf_filename("SC4002E0-PSG.edf")
    assert first.participant_id == second.participant_id == "SC4-00"
    assert (first.night_id, second.night_id) == (1, 2)
    assert (first.recording_id, second.recording_id) == ("SC4001", "SC4002")


def test_parse_sleep_edf_filename_fails_closed_for_malformed_name():
    for filename in ["SC4001.edf", "SC4001E0-PSG.txt", "SC40001E0-PSG.edf"]:
        with pytest.raises(ValueError, match="Unsupported Sleep-EDF filename"):
            parse_sleep_edf_filename(filename)


def test_extract_edf_filenames_from_physionet_style_index():
    html = '<a href="SC4001E0-PSG.edf">SC4001E0-PSG.edf</a>'
    html += '<a href="SC4001EC-Hypnogram.edf">SC4001EC-Hypnogram.edf</a>'
    assert extract_edf_filenames(html) == [
        "SC4001E0-PSG.edf",
        "SC4001EC-Hypnogram.edf",
    ]


def test_sleep_cassette_selection_uses_first_available_night_and_excludes_st():
    selection = build_sleep_cassette_selection(
        FIXTURE_FILENAMES,
        benchmark_subjects=[0, 1],
        pilot_subjects=[0],
        source_base_url="https://physionet.org/files/sleep-edfx/1.0.0",
        raw_dir="data/raw/sleep-edfx/1.0.0",
    )

    assert selection["subject_id"].tolist() == [0, 1]
    assert selection["participant_id"].tolist() == ["SC4-00", "SC4-01"]
    assert selection["night_id"].tolist() == [1, 1]
    assert selection["legacy_subject_id"].tolist() == [400, 401]
    assert selection["legacy_subject_id_deprecated"].all()
    assert selection["role"].tolist() == ["pilot", "benchmark"]
    assert selection["psg_filename"].tolist() == [
        "SC4001E0-PSG.edf",
        "SC4011E0-PSG.edf",
    ]
    assert selection["hypnogram_filename"].tolist() == [
        "SC4001EC-Hypnogram.edf",
        "SC4011EH-Hypnogram.edf",
    ]
    assert "ST7011J0-PSG.edf" not in selection["psg_filename"].tolist()


def test_legacy_selection_migration_preserves_recording_and_corrects_participant():
    legacy = pd.DataFrame(
        {
            "recording_id": ["SC4001", "SC4002"],
            "subject_id": [400, 400],
            "night": [1, 2],
            "psg_filename": ["SC4001E0-PSG.edf", "SC4002E0-PSG.edf"],
            "hypnogram_filename": [
                "SC4001EC-Hypnogram.edf",
                "SC4002EC-Hypnogram.edf",
            ],
        }
    )
    migrated = migrate_sleep_edf_selection(legacy)
    assert migrated["subject_id"].tolist() == [0, 0]
    assert migrated["participant_id"].tolist() == ["SC4-00", "SC4-00"]
    assert migrated["night_id"].tolist() == [1, 2]
    assert migrated["legacy_subject_id"].tolist() == [400, 400]
    assert "night" not in migrated


def test_sleep_stage_mapping_and_epoch_alignment():
    assert map_rk_label("W") == "WAKE"
    assert map_rk_label("3") == "N3"
    assert map_rk_label("4") == "N3"
    assert map_rk_label("?") is None
    assert count_mapped_stages(["W", "1", "2", "3", "4", "R", "M", "?"]) == {
        "WAKE": 1,
        "N1": 1,
        "N2": 1,
        "N3": 2,
        "REM": 1,
        "excluded": 2,
    }
    summary = validate_epoch_alignment(signal_duration_seconds=300, epoch_count=10)
    assert summary.aligned
    assert summary.duration_delta_seconds == 0


def test_sleep_stage_mapping_rejects_unknown_label():
    with pytest.raises(ValueError):
        map_rk_label("N2")


def test_versioned_sleep_stage_mapping_is_complete_and_explicit():
    mapping = pd.DataFrame(sleep_stage_mapping_rows())
    assert set(mapping["source_label"]) == {"W", "1", "2", "3", "4", "R", "M", "?"}
    assert mapping["mapping_version"].nunique() == 1
    assert mapping.loc[
        mapping["source_label"].isin(["3", "4"]), "canonical_label"
    ].tolist() == [
        "N3",
        "N3",
    ]
    assert set(mapping.loc[~mapping["included"], "exclusion_reason"]) == {
        "excluded_source_stage"
    }


def test_expand_stage_annotations_maps_and_crops_to_signal_duration():
    annotations = [
        {"onset": 0.0, "duration": 60.0, "description": "Sleep stage W"},
        {"onset": 60.0, "duration": 30.0, "description": "Sleep stage 3"},
        {"onset": 90.0, "duration": 60.0, "description": "Sleep stage ?"},
        {"onset": 150.0, "duration": 60.0, "description": "Sleep stage R"},
    ]

    labels = expand_stage_annotations(
        pd.DataFrame(annotations),
        record_id="SC4001",
        signal_duration_seconds=180.0,
        epoch_seconds=30.0,
    )

    assert len(labels) == 6
    assert labels["epoch_index"].tolist() == list(range(6))
    assert labels["mapped_stage"].tolist() == ["WAKE", "WAKE", "N3", "", "", "REM"]
    assert labels["included"].tolist() == [True, True, True, False, False, True]
    assert labels["duration_seconds"].tolist() == [30.0] * 6


def test_expand_stage_annotations_preserves_gaps_and_rejects_bad_onsets():
    labels = expand_stage_annotations(
        pd.DataFrame(
            [
                {"onset": 0.0, "duration": 30.0, "description": "Sleep stage W"},
                {"onset": 90.0, "duration": 30.0, "description": "Sleep stage 2"},
            ]
        ),
        record_id="SC4001",
        signal_duration_seconds=120.0,
        epoch_seconds=30.0,
    )
    assert labels["epoch_index"].tolist() == [0, 1, 2, 3]
    assert labels["included"].tolist() == [True, False, False, True]
    assert labels["missing_or_excluded_reason"].tolist() == [
        "",
        "missing_annotation",
        "missing_annotation",
        "",
    ]

    with pytest.raises(ValueError, match="not aligned"):
        expand_stage_annotations(
            pd.DataFrame(
                [{"onset": 15.0, "duration": 30.0, "description": "Sleep stage W"}]
            ),
            record_id="SC4001",
            signal_duration_seconds=60.0,
            epoch_seconds=30.0,
        )


def test_evaluation_window_modes_separate_operational_and_label_informed_use():
    labels = pd.DataFrame(
        {
            "record_id": ["SC4001"] * 6,
            "epoch_index": list(range(6)),
            "mapped_stage": ["WAKE", "WAKE", "N2", "N2", "WAKE", "WAKE"],
            "included": [True] * 6,
        }
    )
    operational, operational_meta = apply_evaluation_window(
        labels,
        mode="fixed_elapsed_operational",
        epoch_seconds=30.0,
        operational_duration_s=120.0,
    )
    assert operational["epoch_index"].tolist() == [0, 1, 2, 3]
    assert not operational_meta["is_label_informed"]
    assert operational_meta["window_source"] == (
        "preregistered_fixed_elapsed_from_record_start"
    )

    full, full_meta = apply_evaluation_window(
        labels, mode="full_record", epoch_seconds=30.0
    )
    assert len(full) == 6
    assert full_meta["window_duration_s"] == 180.0

    trimmed, trim_meta = apply_evaluation_window(
        labels,
        mode="reference_trim_30m_sensitivity",
        epoch_seconds=30.0,
        reference_trim_margin_s=30.0,
    )
    assert trimmed["epoch_index"].tolist() == [1, 2, 3, 4]
    assert trim_meta["is_label_informed"]

    with pytest.raises(ValueError, match="requires start and end"):
        apply_evaluation_window(
            labels,
            mode="external_sleep_opportunity",
            epoch_seconds=30.0,
        )

    with pytest.raises(ValueError, match="Overlapping"):
        expand_stage_annotations(
            pd.DataFrame(
                [
                    {"onset": 0.0, "duration": 60.0, "description": "Sleep stage W"},
                    {"onset": 30.0, "duration": 30.0, "description": "Sleep stage 1"},
                ]
            ),
            record_id="SC4001",
            signal_duration_seconds=90.0,
            epoch_seconds=30.0,
        )


def test_parse_sleep_stage_description_rejects_non_stage_annotations():
    assert parse_sleep_stage_description("Sleep stage R") == "R"
    assert parse_sleep_stage_description("Movement time") == "M"
    with pytest.raises(ValueError):
        parse_sleep_stage_description("Lights off")


def test_majority_baselines_distinguish_oracle_and_global():
    labels = pd.DataFrame(
        [
            {"record_id": "SC4001", "mapped_stage": "WAKE", "included": True},
            {"record_id": "SC4001", "mapped_stage": "WAKE", "included": True},
            {"record_id": "SC4001", "mapped_stage": "N2", "included": True},
            {"record_id": "SC4011", "mapped_stage": "N2", "included": True},
            {"record_id": "SC4011", "mapped_stage": "REM", "included": True},
            {"record_id": "SC4011", "mapped_stage": "", "included": False},
        ]
    )

    predictions = per_record_majority_oracle_predictions(labels)
    global_predictions = global_majority_stage_predictions(labels)
    compatibility_predictions = majority_stage_predictions(labels)
    metrics = sleep_stage_metrics(predictions, model_name="per_record_majority_oracle")

    assert predictions[predictions["record_id"] == "SC4001"][
        "predicted_stage"
    ].unique().tolist() == ["WAKE"]
    assert set(predictions["baseline_type"]) == {"per_record_majority_oracle"}
    assert set(global_predictions["baseline_type"]) == {"global_majority"}
    assert set(global_predictions["predicted_stage"]) == {"WAKE"}
    assert compatibility_predictions.equals(predictions)
    assert set(metrics["record_id"]) == {"SC4001", "SC4011", "all"}
    overall = metrics[metrics["record_id"] == "all"].iloc[0]
    assert overall["epoch_count"] == 5
    assert 0.0 <= overall["macro_f1"] <= 1.0


def test_primary_baselines_do_not_read_held_out_participant_labels():
    rows = []
    for record_id, participant_id, stage, count in [
        ("p1n1", "p1", "WAKE", 5),
        ("p1n2", "p1", "WAKE", 5),
        ("p2n1", "p2", "N2", 2),
        ("p3n1", "p3", "N2", 1),
    ]:
        rows.extend(
            {
                "record_id": record_id,
                "participant_id": participant_id,
                "epoch_index": index,
                "mapped_stage": stage,
                "included": True,
            }
            for index in range(count)
        )
    labels = pd.DataFrame(rows)

    always = always_wake_predictions(labels)
    frozen = frozen_development_majority_predictions(
        labels,
        frozen_stage="N2",
        fit_cohort="external-development",
        baseline_version="frozen-v1",
    )
    lopo = leave_one_participant_out_majority_predictions(labels)
    assert set(always["predicted_stage"]) == {"WAKE"}
    assert set(frozen["predicted_stage"]) == {"N2"}
    assert set(lopo.loc[lopo["participant_id"] == "p1", "predicted_stage"]) == {"N2"}
    assert set(lopo.loc[lopo["participant_id"] == "p2", "predicted_stage"]) == {"WAKE"}
    assert set(lopo.loc[lopo["participant_id"] == "p1", "fit_cohort"]) == {"p2;p3"}
    assert (
        not lopo["fit_cohort"]
        .str.split(";")
        .combine(lopo["participant_id"], lambda fitted, held: held in fitted)
        .any()
    )


def test_participant_outputs_and_hierarchical_bootstrap_are_deterministic():
    predictions = pd.DataFrame(
        [
            {
                "record_id": record,
                "participant_id": participant,
                "epoch_index": epoch,
                "mapped_stage": truth,
                "predicted_stage": predicted,
            }
            for record, participant, values in [
                ("p1n1", "p1", [("WAKE", "WAKE"), ("N2", "N2")]),
                ("p1n2", "p1", [("N2", "WAKE"), ("REM", "REM")]),
                ("p2n1", "p2", [("N2", "N2"), ("N3", "N2")]),
            ]
            for epoch, (truth, predicted) in enumerate(values)
        ]
    )
    participants = participant_level_metrics(predictions, model_name="synthetic")
    pooled = pooled_epoch_metrics(predictions, model_name="synthetic")
    stages = stage_metrics_table(predictions, model_name="synthetic")
    counts, normalized = confusion_matrix_tables(predictions, model_name="synthetic")
    first = participant_bootstrap_ci(
        predictions,
        model_name="synthetic",
        iterations=100,
        ci=0.95,
        seed=17,
    )
    second = participant_bootstrap_ci(
        predictions,
        model_name="synthetic",
        iterations=100,
        ci=0.95,
        seed=17,
    )
    assert len(participants) == 2
    assert participants.set_index("participant_id").loc["p1", "record_count"] == 2
    assert pooled.iloc[0]["participant_count"] == 2
    assert pooled.iloc[0]["record_count"] == 3
    assert stages["stage"].tolist() == ["WAKE", "N1", "N2", "N3", "REM"]
    assert stages.loc[stages["stage"] == "N1", "support"].iloc[0] == 0
    assert counts.shape == normalized.shape == (5, 7)
    assert first.equals(second)
    assert set(first["resampling_unit"]) == {"participant_then_night_with_replacement"}


def test_transition_neighborhood_marks_epochs_around_reference_change():
    predictions = pd.DataFrame(
        {
            "record_id": ["r1"] * 6,
            "epoch_index": list(range(6)),
            "mapped_stage": ["WAKE", "WAKE", "N2", "N2", "REM", "REM"],
            "predicted_stage": ["WAKE"] * 6,
        }
    )
    marked = annotate_transition_neighborhood(predictions, neighborhood_epochs=1)
    assert marked["near_reference_transition"].tolist() == [
        False,
        True,
        True,
        True,
        True,
        True,
    ]
    stratified = transition_stratified_metrics(
        predictions,
        model_name="synthetic",
        neighborhood_epochs=1,
    )
    assert set(stratified["epoch_subset"]) == {"stable", "transition_neighborhood"}


def test_confidence_analysis_validates_identity_probability_and_calibration():
    predictions = pd.DataFrame(
        {
            "run_id": ["run-1"] * 4,
            "record_id": ["r1"] * 4,
            "participant_id": ["p1"] * 4,
            "epoch_index": [0, 1, 2, 3],
            "mapped_stage": ["WAKE", "N1", "N2", "REM"],
            "predicted_stage": ["WAKE", "N1", "N2", "N3"],
        }
    )
    probabilities = pd.DataFrame(
        {
            "run_id": ["run-1"] * 4,
            "record_id": ["r1"] * 4,
            "epoch_index": [0, 1, 2, 3],
            "prob_wake": [0.8, 0.05, 0.05, 0.05],
            "prob_n1": [0.05, 0.7, 0.05, 0.05],
            "prob_n2": [0.05, 0.1, 0.7, 0.1],
            "prob_n3": [0.05, 0.1, 0.1, 0.6],
            "prob_rem": [0.05, 0.05, 0.1, 0.2],
        }
    )
    output = confidence_analysis(
        predictions,
        probabilities,
        model_name="synthetic",
        calibration_bins=5,
        retained_thresholds=(0.0, 0.75),
    )
    assert len(output["confidence_histogram"]) == 5
    assert len(output["classwise_calibration"]) == 25
    coverage = output["retained_coverage"].set_index("confidence_threshold")
    assert coverage.loc[0.0, "retained_coverage"] == 1.0
    assert coverage.loc[0.75, "retained_epochs"] == 1

    wrong_run = probabilities.copy()
    wrong_run["run_id"] = "run-2"
    with pytest.raises(ValueError, match="share one run_id"):
        confidence_analysis(predictions, wrong_run, model_name="synthetic")
    bad_sum = probabilities.copy()
    bad_sum.loc[0, "prob_wake"] = 0.7
    with pytest.raises(ValueError, match="sum to one"):
        confidence_analysis(predictions, bad_sum, model_name="synthetic")


def test_yasa_stage_mapping_and_alignment():
    assert [
        map_yasa_stage(stage) for stage in ["W", "WAKE", "N1", "N2", "N3", "R"]
    ] == [
        "WAKE",
        "WAKE",
        "N1",
        "N2",
        "N3",
        "REM",
    ]
    labels = pd.DataFrame(
        [
            {
                "record_id": "SC4001",
                "epoch_index": 0,
                "mapped_stage": "WAKE",
                "included": True,
            },
            {
                "record_id": "SC4001",
                "epoch_index": 1,
                "mapped_stage": "N1",
                "included": True,
            },
            {
                "record_id": "SC4001",
                "epoch_index": 2,
                "mapped_stage": "",
                "included": False,
            },
        ]
    )
    predictions = pd.DataFrame(
        [
            {"record_id": "SC4001", "epoch_index": 0, "predicted_stage": "WAKE"},
            {"record_id": "SC4001", "epoch_index": 1, "predicted_stage": "N2"},
            {"record_id": "SC4001", "epoch_index": 2, "predicted_stage": "N3"},
        ]
    )

    aligned = align_model_predictions(labels, predictions, model_name="yasa")
    assert aligned["predicted_stage"].tolist() == ["WAKE", "N2"]
    assert aligned["model"].tolist() == ["yasa", "yasa"]


def test_paths_from_selection_requires_exact_included_records():
    selection = pd.DataFrame(
        [
            {
                "recording_id": "SC4001",
                "psg_local_path": "a.edf",
                "hypnogram_local_path": "a-hyp.edf",
                "included": "true",
            },
            {
                "recording_id": "SC4011",
                "psg_local_path": "b.edf",
                "hypnogram_local_path": "b-hyp.edf",
                "included": "false",
            },
        ]
    )

    assert [item.record_id for item in paths_from_selection(selection, ["SC4001"])] == [
        "SC4001"
    ]
    with pytest.raises(ValueError, match="not selected"):
        paths_from_selection(selection, ["SC4001", "SC9991"])
    with pytest.raises(ValueError, match="not selected"):
        paths_from_selection(selection, ["SC4011"])
    with pytest.raises(ValueError, match="At least one"):
        paths_from_selection(selection, [])


def test_yasa_stage_mapping_rejects_unknown_label():
    with pytest.raises(ValueError):
        map_yasa_stage("UNKNOWN")


def test_yasa_profile_report_summarizes_runtime_gate_rows():
    profile = pd.DataFrame(
        [
            {
                "record_id": "SC4001",
                "status": "completed",
                "crop_seconds": 120,
                "timeout_seconds": 60,
                "wall_seconds": 12.5,
                "predicted_epochs": 4,
                "total_seconds": 12.0,
            },
            {
                "record_id": "SC4011",
                "status": "timeout",
                "crop_seconds": 120,
                "timeout_seconds": 60,
                "wall_seconds": 60.1,
            },
            {
                "record_id": "SC4021",
                "status": "error",
                "crop_seconds": 120,
                "timeout_seconds": 60,
                "wall_seconds": 1.0,
            },
        ]
    )

    report = build_yasa_profile_report(profile)
    assert "completed: 1" in report
    assert "timed out: 1" in report
    assert "errored: 1" in report
    assert "runtime gate, not a sleep-stage benchmark" in report


def test_sleep_quality_metrics_compute_continuity_from_stage_epochs():
    epochs = pd.DataFrame(
        [
            {
                "record_id": "SC4001",
                "epoch_index": 0,
                "mapped_stage": "WAKE",
                "included": True,
            },
            {
                "record_id": "SC4001",
                "epoch_index": 1,
                "mapped_stage": "WAKE",
                "included": True,
            },
            {
                "record_id": "SC4001",
                "epoch_index": 2,
                "mapped_stage": "N1",
                "included": True,
            },
            {
                "record_id": "SC4001",
                "epoch_index": 3,
                "mapped_stage": "N2",
                "included": True,
            },
            {
                "record_id": "SC4001",
                "epoch_index": 4,
                "mapped_stage": "WAKE",
                "included": True,
            },
            {
                "record_id": "SC4001",
                "epoch_index": 5,
                "mapped_stage": "N3",
                "included": True,
            },
            {
                "record_id": "SC4001",
                "epoch_index": 6,
                "mapped_stage": "REM",
                "included": True,
            },
            {
                "record_id": "SC4001",
                "epoch_index": 7,
                "mapped_stage": "WAKE",
                "included": True,
            },
            {
                "record_id": "SC4001",
                "epoch_index": 8,
                "mapped_stage": "WAKE",
                "included": True,
            },
            {
                "record_id": "SC4001",
                "epoch_index": 9,
                "mapped_stage": "WAKE",
                "included": True,
            },
            {
                "record_id": "SC4001",
                "epoch_index": 10,
                "mapped_stage": "",
                "included": False,
            },
        ]
    )

    metrics = sleep_quality_metrics(
        epochs,
        stage_column="mapped_stage",
        source="reference",
        epoch_seconds=30.0,
    )
    row = metrics.iloc[0]
    assert row["included_minutes"] == pytest.approx(5.0)
    assert row["elapsed_minutes"] == pytest.approx(5.5)
    assert row["missing_epoch_count"] == 1
    assert row["missing_minutes"] == pytest.approx(0.5)
    assert row["total_sleep_time_minutes"] == pytest.approx(2.0)
    assert row["recording_sleep_efficiency_pct"] == pytest.approx(100.0 * 2.0 / 5.5)
    assert row["observed_recording_sleep_efficiency_pct"] == pytest.approx(40.0)
    assert row["sleep_onset_latency_proxy_minutes"] == pytest.approx(1.0)
    assert row["sleep_period_minutes"] == pytest.approx(2.5)
    assert row["sleep_period_efficiency_pct"] == pytest.approx(80.0)
    assert row["waso_minutes"] == pytest.approx(0.5)
    assert row["terminal_wake_minutes"] == pytest.approx(1.5)
    assert row["rem_latency_minutes"] == pytest.approx(2.0)
    assert row["awakening_count"] == 1
    assert row["longest_wake_bout_after_sleep_onset_minutes"] == pytest.approx(0.5)
    assert row["stage_transition_count"] == 4
    assert row["missing_epochs_within_sleep_period"] == 0
    assert row["continuity_break_count"] == 0
    assert row["n3_pct_tst"] == pytest.approx(25.0)
    assert row["rem_pct_tst"] == pytest.approx(25.0)


def test_sleep_quality_metrics_do_not_cross_gap_transitions():
    epochs = pd.DataFrame(
        [
            {
                "record_id": "SC4001",
                "epoch_index": 0,
                "mapped_stage": "WAKE",
                "included": True,
            },
            {
                "record_id": "SC4001",
                "epoch_index": 1,
                "mapped_stage": "N2",
                "included": True,
            },
            {
                "record_id": "SC4001",
                "epoch_index": 2,
                "mapped_stage": "",
                "included": "false",
            },
            {
                "record_id": "SC4001",
                "epoch_index": 3,
                "mapped_stage": "WAKE",
                "included": True,
            },
            {
                "record_id": "SC4001",
                "epoch_index": 4,
                "mapped_stage": "REM",
                "included": True,
            },
        ]
    )

    row = sleep_quality_metrics(
        epochs,
        stage_column="mapped_stage",
        source="reference",
        epoch_seconds=30.0,
    ).iloc[0]

    assert row["sleep_period_minutes"] == pytest.approx(2.0)
    assert row["observed_sleep_period_minutes"] == pytest.approx(1.5)
    assert row["missing_epochs_within_sleep_period"] == 1
    assert row["continuity_break_count"] == 1
    assert row["awakening_count"] == 0
    assert row["stage_transition_count"] == 1


def test_clinical_indicators_mark_disease_domains_as_not_diagnosed():
    metrics = pd.DataFrame(
        [
            {
                "record_id": "SC4001",
                "source": "reference",
                "total_sleep_time_minutes": 320.0,
                "sleep_period_efficiency_pct": 80.0,
                "waso_minutes": 70.0,
                "sleep_onset_latency_proxy_minutes": 35.0,
                "rem_latency_minutes": 45.0,
            }
        ]
    )

    indicators = build_clinical_indicators(metrics)
    statuses = set(indicators["status"])
    assert "screen_positive" in statuses
    assert "cannot_assess_from_stage_metrics" in statuses
    assert "cannot_diagnose_from_psg_alone" in statuses
    assert "not_recommended_from_this_dataset" in statuses


def test_scoped_sleep_edf_output_prefix_paths_are_validated():
    assert scoped_sleep_edf_output_path(
        "five_record", "epoch_labels.csv"
    ).as_posix() == ("results/sleep_edf/five_record_epoch_labels.csv")
    assert clean_output_prefix("pilot-1") == "pilot-1"
    with pytest.raises(ValueError):
        clean_output_prefix("../bad")


def test_yasa_discrepancy_table_counts_stage_pairs():
    labels = pd.DataFrame(
        [
            {
                "record_id": "SC4001",
                "epoch_index": 0,
                "mapped_stage": "WAKE",
                "included": True,
            },
            {
                "record_id": "SC4001",
                "epoch_index": 1,
                "mapped_stage": "N2",
                "included": True,
            },
            {
                "record_id": "SC4001",
                "epoch_index": 2,
                "mapped_stage": "REM",
                "included": True,
            },
        ]
    )
    yasa = pd.DataFrame(
        [
            {"record_id": "SC4001", "epoch_index": 0, "predicted_stage": "WAKE"},
            {"record_id": "SC4001", "epoch_index": 1, "predicted_stage": "WAKE"},
            {"record_id": "SC4001", "epoch_index": 2, "predicted_stage": "REM"},
        ]
    )

    discrepancy = build_yasa_discrepancy_table(labels, yasa)
    assert set(discrepancy["pair_type"]) == {"agreement", "discrepancy"}
    n2_to_wake = discrepancy[
        (discrepancy["reference_stage"] == "N2") & (discrepancy["yasa_stage"] == "WAKE")
    ].iloc[0]
    assert n2_to_wake["epoch_count"] == 1
    assert n2_to_wake["pct_record_epochs"] == pytest.approx(100.0 / 3.0)


def test_clinical_question_ranking_prioritizes_low_continuity():
    metrics = pd.DataFrame(
        [
            {
                "record_id": "SC4001",
                "source": "reference",
                "total_sleep_time_minutes": 450.0,
                "sleep_period_efficiency_pct": 60.0,
                "waso_minutes": 180.0,
                "sleep_onset_latency_proxy_minutes": 20.0,
                "rem_latency_minutes": 90.0,
                "awakening_count": 30,
                "rem_pct_tst": 20.0,
                "n3_pct_tst": 15.0,
            }
        ]
    )

    ranking = build_clinical_question_ranking(metrics)
    top = ranking[ranking["rank"] == 1].iloc[0]
    assert top["clinical_question"] == "Is sleep continuity poor?"
    assert top["priority_score"] > 0


def test_run_sleep_edf_preflight_writes_selection_manifest_and_report(tmp_path):
    config = load_config("configs/sleep_edf/default.yaml")
    config["outputs"] = {
        "selection_csv": str(tmp_path / "results" / "sleep_edf_selection.csv"),
        "manifest_csv": str(tmp_path / "data/manifests/sleep_edf.csv"),
        "preflight_report_md": str(tmp_path / "reports" / "sleep_edf_preflight.md"),
    }

    outputs = run_sleep_edf_preflight(config, filenames=FIXTURE_FILENAMES)

    assert outputs.selection_csv.exists()
    assert outputs.manifest_csv.exists()
    assert outputs.report_md.exists()
    selection_lines = outputs.selection_csv.read_text(encoding="utf-8").splitlines()
    manifest_lines = outputs.manifest_csv.read_text(encoding="utf-8").splitlines()
    report = outputs.report_md.read_text(encoding="utf-8")
    assert len(selection_lines) == 21
    assert len(manifest_lines) == 41
    assert "first_available_night_for_first_20_sorted_sleep_cassette_subjects" in report
    assert "event-detector accuracy claims" in report
    written_manifest = pd.read_csv(outputs.manifest_csv)
    first_local = (
        outputs.manifest_csv.parent / written_manifest.iloc[0]["local_path"]
    ).resolve()
    assert first_local.is_relative_to(Path(config["dataset"]["raw_dir"]).resolve())


def test_sleep_edf_preflight_rerun_preserves_checksum_evidence(tmp_path):
    config = load_config("configs/sleep_edf/default.yaml")
    config["outputs"] = {
        "selection_csv": str(tmp_path / "results" / "sleep_edf_selection.csv"),
        "manifest_csv": str(tmp_path / "data/manifests/sleep_edf.csv"),
        "preflight_report_md": str(tmp_path / "reports" / "sleep_edf_preflight.md"),
    }
    first = run_sleep_edf_preflight(config, filenames=FIXTURE_FILENAMES)
    manifest = pd.read_csv(first.manifest_csv, keep_default_na=False)
    manifest.loc[0, "declared_sha256"] = "a" * 64
    manifest.loc[0, "declared_sha256_origin"] = "upstream-test"
    manifest.loc[1, "observed_sha256"] = "b" * 64
    manifest.to_csv(first.manifest_csv, index=False)

    run_sleep_edf_preflight(config, filenames=FIXTURE_FILENAMES)
    rerun = pd.read_csv(first.manifest_csv, keep_default_na=False)

    assert rerun.loc[0, "declared_sha256"] == "a" * 64
    assert rerun.loc[0, "declared_sha256_origin"] == "upstream-test"
    assert rerun.loc[1, "observed_sha256"] == "b" * 64
    stable_bytes = {
        path: path.read_bytes()
        for path in (first.selection_csv, first.manifest_csv, first.report_md)
    }
    run_sleep_edf_preflight(config, filenames=FIXTURE_FILENAMES)
    assert all(path.read_bytes() == payload for path, payload in stable_bytes.items())


def test_download_updates_and_validates_manifest_checksums(tmp_path):
    source = tmp_path / "source.edf"
    source.write_bytes(b"edf bytes")
    local = tmp_path / "raw" / "SC4001E0-PSG.edf"

    result = download_file(source.resolve().as_uri(), local)
    assert result["status"] == "downloaded"
    assert local.read_bytes() == b"edf bytes"

    manifest = tmp_path / "manifest.csv"
    missing = tmp_path / "raw" / "SC4011E0-PSG.edf"
    manifest.write_text(
        "\n".join(
            [
                ",".join(MANIFEST_COLUMNS),
                f"2.0,Sleep-EDF,1.0.0,doi,license,2026-06-22,{source.resolve().as_uri()},SC4001,{local.as_posix()},,,,true,",
                f"2.0,Sleep-EDF,1.0.0,doi,license,2026-06-22,{source.resolve().as_uri()},SC4011,{missing.as_posix()},,,,true,",
            ]
        )
        + "\n",
        encoding="utf-8",
    )

    update_manifest_checksums(
        manifest, records=["SC4001"], download_results=pd.DataFrame([result])
    )
    validation = validate_sleep_edf_manifest(manifest, records=["SC4001"])
    assert validation["exists"].tolist() == [True]
    assert validation["checksum_ok"].tolist() == [True]
    updated_manifest = manifest.read_text(encoding="utf-8")
    assert result["local_observed_sha256"] in updated_manifest


def test_skipped_existing_download_does_not_update_expected_checksum(tmp_path):
    source = tmp_path / "source.edf"
    source.write_bytes(b"correct bytes")
    local = tmp_path / "raw" / "SC4001E0-PSG.edf"
    local.parent.mkdir(parents=True)
    local.write_bytes(b"corrupted bytes")

    result = download_file(source.resolve().as_uri(), local)
    assert result["status"] == "skipped_existing"
    assert result["local_observed_sha256"]

    manifest = tmp_path / "manifest.csv"
    manifest.write_text(
        "\n".join(
            [
                ",".join(MANIFEST_COLUMNS),
                f"2.0,Sleep-EDF,1.0.0,doi,license,2026-06-22,{source.resolve().as_uri()},SC4001,{local.as_posix()},,,,true,",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    update_manifest_checksums(
        manifest, records=["SC4001"], download_results=pd.DataFrame([result])
    )
    validation = validate_sleep_edf_manifest(manifest, records=["SC4001"])

    assert validation["exists"].tolist() == [True]
    assert validation["checksum_ok"].tolist() == [False]
    assert result["local_observed_sha256"] not in manifest.read_text(encoding="utf-8")
