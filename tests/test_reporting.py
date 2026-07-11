from pathlib import Path

import pandas as pd
import pytest

from physio_signal_lab.config import load_config
from physio_signal_lab.manifest import (
    MANIFEST_COLUMNS,
    ManifestValidation,
    validate_manifest,
)
from physio_signal_lab.reporting import (
    _gate_rows,
    build_hrv_core_report,
    write_hrv_core_report,
)


REQUIRED_RESULTS = [
    Path("results/hrv/data_quality/fantasia_inventory.csv"),
    Path("results/hrv/peak_benchmark/peak_benchmark_by_record.csv"),
    Path("results/hrv/rr_nn/reference_intervals.csv"),
    Path("results/hrv/rr_nn/window_metrics.csv"),
    Path("results/hrv/artifacts/artifact_sensitivity.csv"),
    Path("results/hrv/artifacts/artifact_summary.csv"),
    Path("results/hrv/frequency/frequency_window_metrics.csv"),
    Path("results/hrv/frequency/hrv_record_summary.csv"),
    Path("results/hrv/frequency/hrv_uncertainty.csv"),
]


pytestmark = pytest.mark.skipif(
    not all(path.exists() for path in REQUIRED_RESULTS),
    reason="Generated result CSVs are not available in this environment",
)


def test_build_hrv_core_report_contains_gate_and_limitations():
    config = load_config("configs/hrv/core.yaml")
    report = build_hrv_core_report(config, allow_legacy_invalidated=True)
    assert "# HRV Core Report" in report
    assert "Core Gate Decision" in report
    manifest = validate_manifest(config["dataset"]["manifest"])
    if manifest.raw_data_available:
        assert "pass the current public-data HRV core implementation gate" in report
    else:
        assert "| Raw files available and checksum-consistent | fail |" in report
        assert "fail the current public-data HRV core implementation gate" in report
    assert "does not make medical, diagnostic" in report
    assert "LF/HF is reported only as a secondary descriptive metric" in report


def test_build_hrv_core_report_fails_gate_on_manifest_checksum_mismatch(tmp_path):
    config = load_config("configs/hrv/core.yaml")
    bad_file = tmp_path / "raw.dat"
    bad_file.write_text("not the expected content", encoding="utf-8")
    manifest = tmp_path / "manifest.csv"
    manifest.write_text(
        "\n".join(
            [
                ",".join(MANIFEST_COLUMNS),
                f"2.0,Fantasia,1.0.0,doi,license,2026-06-23,file://source,_metadata,{bad_file.as_posix()},,,{'0' * 64},true,",
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    config["dataset"]["manifest"] = str(manifest)

    report = build_hrv_core_report(config, allow_legacy_invalidated=True)

    assert "| Manifest structure validated | pass |" in report
    assert "| Raw files available and checksum-consistent | fail |" in report
    assert "**Decision:** fail" in report


def test_write_hrv_core_report(tmp_path):
    config = load_config("configs/hrv/core.yaml")
    out = tmp_path / "hrv_core_report.md"
    written = write_hrv_core_report(config, out, allow_legacy_invalidated=True)
    assert written == out
    assert out.exists()
    assert out.read_text(encoding="utf-8").startswith("# HRV Core Report")


def test_build_hrv_core_report_rejects_invalidated_legacy_inputs():
    config = load_config("configs/hrv/core.yaml")

    with pytest.raises(RuntimeError, match="invalidated legacy artifacts"):
        build_hrv_core_report(config)


def test_remediated_hrv_gates_require_topology_and_shared_provenance():
    config = load_config("configs/hrv/core.yaml")
    identity = {"run_id": "run-1", "config_sha256": "a" * 64}
    manifest = ManifestValidation(40, 40, 120, (), (), (), (), ())
    inventory = pd.DataFrame({"record_id": [f"r{i}" for i in range(40)]})
    peak = pd.DataFrame(
        {
            "record_id": [f"r{i}" for i in range(40)],
            "tolerance_ms": [50.0] * 40,
            "f1": [1.0] * 40,
        }
    )
    intervals = pd.DataFrame({"is_nn": [True], "exclusion_reason": [""], **identity})
    windows = pd.DataFrame({"pnn50_fraction": [0.1], **identity})
    artifacts = pd.DataFrame(
        {
            "artifact_type": [
                "missed_beat",
                "spurious_extra_beat",
                "timestamp_jitter",
                "ectopic_short_long",
            ],
            "strategy": ["oracle_topology_repair"] * 4,
            "topology_restored": [True] * 4,
            "reference_intervals": [10] * 4,
            "corrected_intervals": [10] * 4,
            "reference_beats": [11] * 4,
            "corrected_beats": [11] * 4,
            "ref_pnn50_fraction": [0.1] * 4,
            "test_pnn50_fraction": [0.1] * 4,
            **{key: [value] * 4 for key, value in identity.items()},
        }
    )
    frequency = pd.DataFrame(
        {
            "frequency_valid": [True],
            "selected_segment_duration_s": [240.0],
            "false_successive_pair_count": [0],
            "accepted_bridged_gap_count": [0],
            "welch_lf_power_ms2": [1.0],
            "lomb_lf_hf_ratio": [1.0],
            **identity,
        }
    )
    uncertainty = pd.DataFrame(
        {
            "metric": ["pnn50_fraction"] * 9,
            **{key: [value] * 9 for key, value in identity.items()},
        }
    )

    gates = _gate_rows(
        config,
        manifest,
        inventory,
        peak,
        intervals,
        windows,
        artifacts,
        frequency,
        uncertainty,
        legacy_mode=False,
    )
    remediated = gates[-6:]
    assert {gate["status"] for gate in remediated} == {"pass"}
