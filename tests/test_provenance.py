from datetime import datetime, timezone
import json
from pathlib import Path

import pytest

from physio_signal_lab.artifact_status import (
    artifact_group_for_path,
    assert_artifact_status,
    load_artifact_registry,
)
from physio_signal_lab.provenance import (
    build_run_id,
    canonical_json_sha256,
    sha256_file,
    write_artifact_inventory_immutable,
    write_json_immutable,
)


def test_build_run_id_is_deterministic_and_utc_normalized():
    run_id = build_run_id(
        created_at_utc=datetime(2026, 7, 11, 0, 6, 58, tzinfo=timezone.utc),
        code_commit="1d5125cd5890d93e5f3a83c43be052b414049522",
        config_sha256="bf9046c5e47456fc7ba82048d41d8aeb84430543dfd23e8ca0659739e1a56be1",
        dataset_tag="Repository Baseline",
    )

    assert run_id == "20260711T000658Z-1d5125c-bf9046c5-repository-baseline"


def test_build_run_id_rejects_naive_timestamp():
    with pytest.raises(ValueError, match="timezone-aware"):
        build_run_id(
            created_at_utc=datetime(2026, 7, 11),
            code_commit="1d5125c",
            config_sha256="bf9046c5",
            dataset_tag="hrv",
        )


def test_canonical_json_hash_is_key_order_independent():
    assert canonical_json_sha256({"b": 2, "a": 1}) == canonical_json_sha256(
        {"a": 1, "b": 2}
    )


def test_write_json_immutable_refuses_overwrite(tmp_path: Path):
    path = write_json_immutable(tmp_path / "manifest.json", {"status": "pending"})
    assert json.loads(path.read_text(encoding="utf-8")) == {"status": "pending"}
    with pytest.raises(FileExistsError, match="Immutable evidence"):
        write_json_immutable(path, {"status": "pass"})


def test_sha256_file_reads_bytes(tmp_path: Path):
    source = tmp_path / "payload.txt"
    source.write_bytes(b"abc")
    assert sha256_file(source) == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


def test_artifact_registry_classifies_legacy_domains():
    registry = load_artifact_registry("artifact_status.json")

    assert artifact_group_for_path("results/hrv/frequency/a.csv", registry)[
        "status"
    ] == ("superseded")
    assert artifact_group_for_path("reports/sleep_edf/a.md", registry)["status"] == (
        "superseded"
    )
    assert artifact_group_for_path("figures/mit_bih_psg/a.png", registry)["status"] == (
        "superseded"
    )


def test_artifact_registry_fails_closed_for_superseded_output():
    registry = load_artifact_registry("artifact_status.json")

    with pytest.raises(RuntimeError, match="superseded"):
        assert_artifact_status(
            "results/hrv/frequency/frequency_window_metrics.csv",
            registry,
            allowed_statuses={"valid"},
        )


def test_write_artifact_inventory_immutable(tmp_path: Path):
    row = {
        "path": "results/hrv/a.csv",
        "sha256": "a" * 64,
        "bytes": 1,
        "artifact_group": "legacy_hrv_outputs",
        "status": "invalidated",
        "reason_codes": "[]",
        "source_commit": "1" * 40,
    }
    path = write_artifact_inventory_immutable(tmp_path / "inventory.csv", [row])
    assert "results/hrv/a.csv" in path.read_text(encoding="utf-8")
    with pytest.raises(FileExistsError, match="Immutable evidence"):
        write_artifact_inventory_immutable(path, [row])


def test_committed_baseline_manifest_has_complete_identity_fields():
    path = Path(
        "runs/20260711T000658Z-1d5125c-bf9046c5-repository-baseline/run_manifest.json"
    )
    manifest = json.loads(path.read_text(encoding="utf-8"))

    expected = build_run_id(
        created_at_utc=datetime.fromisoformat(manifest["created_at_utc"]),
        code_commit=manifest["code_commit"],
        config_sha256=manifest["config_source"]["sha256"],
        dataset_tag=manifest["dataset_tag"],
    )
    assert manifest["run_id"] == expected
    assert manifest["code_dirty"] is False
    assert manifest["validation_status"] == "pass"
    assert len(manifest["result_artifacts"]) >= 3


def test_committed_hrv_topology_audit_manifest_and_results_are_consistent():
    run_dir = Path("runs/20260711T003201Z-fb439c0-ec8aceba-hrv-topology-audit/")
    path = run_dir / "run_manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))

    expected = build_run_id(
        created_at_utc=datetime.fromisoformat(manifest["created_at_utc"]),
        code_commit=manifest["code_commit"],
        config_sha256=manifest["config_source"]["sha256"],
        dataset_tag=manifest["dataset_tag"],
    )
    assert manifest["run_id"] == expected
    assert manifest["code_dirty"] is False
    assert manifest["validation_status"] == "pass"
    for artifact in manifest["result_artifacts"]:
        artifact_path = run_dir / Path(artifact["path"]).name
        assert artifact_path.stat().st_size == artifact["bytes"]
        assert sha256_file(artifact_path) == artifact["sha256"]


def test_committed_hrv_v2_run_manifest_and_results_are_consistent():
    run_dir = Path("runs/20260711T024725Z-636a46c-fb6eb468-fantasia-hrv-core-v2")
    manifest = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
    expected = build_run_id(
        created_at_utc=datetime.fromisoformat(manifest["created_at_utc"]),
        code_commit=manifest["code_commit"],
        config_sha256=manifest["config_source"]["sha256"],
        dataset_tag=manifest["dataset_tag"],
    )
    assert manifest["run_id"] == expected == run_dir.name
    assert manifest["code_dirty"] is False
    assert manifest["validation_status"] == "pass"
    assert len(manifest["result_artifacts"]) == 16
    for artifact in manifest["result_artifacts"]:
        assert artifact["schema_version"] == "1.0"
        recorded = Path(artifact["path"])
        run_index = recorded.parts.index(run_dir.name)
        artifact_path = run_dir / Path(*recorded.parts[run_index + 1 :])
        assert artifact_path.stat().st_size == artifact["bytes"]
        assert sha256_file(artifact_path) == artifact["sha256"]


def test_committed_sleep_v2_run_manifest_and_results_are_consistent():
    run_dir = Path("runs/20260711T025413Z-362ee60-efd6fb3f-sleep-edf-yasa-v2")
    manifest = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
    expected = build_run_id(
        created_at_utc=datetime.fromisoformat(manifest["created_at_utc"]),
        code_commit=manifest["code_commit"],
        config_sha256=manifest["config_source"]["sha256"],
        dataset_tag=manifest["dataset_tag"],
    )
    assert manifest["run_id"] == expected == run_dir.name
    assert manifest["code_dirty"] is False
    assert manifest["validation_status"] == "pass"
    assert len(manifest["result_artifacts"]) == 24
    for artifact in manifest["result_artifacts"]:
        assert artifact["schema_version"] == "1.0"
        artifact_path = run_dir / Path(artifact["path"]).name
        assert artifact_path.stat().st_size == artifact["bytes"]
        assert sha256_file(artifact_path) == artifact["sha256"]


def test_committed_mit_v2_run_manifest_and_results_are_consistent():
    run_dir = Path(
        "runs/20260711T030031Z-888a1b4-29093352-mit-bih-psg-exploratory-proxy-v2"
    )
    manifest = json.loads((run_dir / "run_manifest.json").read_text(encoding="utf-8"))
    expected = build_run_id(
        created_at_utc=datetime.fromisoformat(manifest["created_at_utc"]),
        code_commit=manifest["code_commit"],
        config_sha256=manifest["config_source"]["sha256"],
        dataset_tag=manifest["dataset_tag"],
    )
    assert manifest["run_id"] == expected == run_dir.name
    assert manifest["code_dirty"] is False
    assert manifest["validation_status"] == "pass"
    assert len(manifest["result_artifacts"]) == 47
    for artifact in manifest["result_artifacts"]:
        assert artifact["schema_version"] == "1.0"
        recorded = Path(artifact["path"])
        run_index = recorded.parts.index(run_dir.name)
        artifact_path = run_dir / Path(*recorded.parts[run_index + 1 :])
        assert artifact_path.stat().st_size == artifact["bytes"]
        assert sha256_file(artifact_path) == artifact["sha256"]
