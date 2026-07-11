from __future__ import annotations

from copy import deepcopy
import os
from pathlib import Path

import pytest
import yaml

from physio_signal_lab.config import (
    _validate_output_paths,
    load_config_bundle,
    validate_config,
)


ROOT = Path(__file__).resolve().parents[1]
HRV_CONFIG = ROOT / "configs/hrv/core.yaml"


def test_config_paths_are_independent_of_current_working_directory(
    tmp_path: Path,
    monkeypatch,
):
    expected = load_config_bundle(HRV_CONFIG)
    monkeypatch.chdir(tmp_path)
    actual = load_config_bundle(HRV_CONFIG)

    assert actual.source_path == expected.source_path
    assert actual.source_dir == expected.source_dir
    assert actual.resolved == expected.resolved
    assert Path(actual.resolved["dataset"]["manifest"]).is_absolute()


def test_symlinked_config_resolves_against_real_source_directory(tmp_path: Path):
    link = tmp_path / "core-link.yaml"
    try:
        os.symlink(HRV_CONFIG, link)
    except OSError as exc:
        pytest.skip(f"Symlink creation unavailable: {exc}")

    linked = load_config_bundle(link)
    direct = load_config_bundle(HRV_CONFIG)

    assert linked.source_path == direct.source_path
    assert linked.resolved == direct.resolved


def test_config_schema_rejects_unknown_field_with_exact_path_and_value():
    config = yaml.safe_load(HRV_CONFIG.read_text(encoding="utf-8"))
    config["hrv_frequency"]["mystery_policy"] = "silent-bridge"

    with pytest.raises(
        ValueError,
        match=r"hrv_frequency.*mystery_policy.*silent-bridge",
    ):
        validate_config(config, schema_name="hrv-core", project_root=ROOT)


def test_config_schema_rejects_invalid_numeric_bound():
    config = yaml.safe_load(HRV_CONFIG.read_text(encoding="utf-8"))
    config["rr_nn"]["window_seconds"] = 0

    with pytest.raises(
        ValueError,
        match=r"rr_nn\.window_seconds.*offending value=0",
    ):
        validate_config(config, schema_name="hrv-core", project_root=ROOT)


def test_output_path_containment_rejects_escape(tmp_path: Path):
    config = {
        "outputs": {
            "inside_csv": str(tmp_path / "inside.csv"),
            "escaped_csv": str(tmp_path.parent / "outside.csv"),
        }
    }

    with pytest.raises(ValueError, match=r"outputs\.escaped_csv.*outside\.csv"):
        _validate_output_paths(config, project_root=tmp_path)


def test_duration_consistency_rejects_non_epoch_multiple():
    source = ROOT / "configs/sleep_edf/default.yaml"
    config = yaml.safe_load(source.read_text(encoding="utf-8"))
    invalid = deepcopy(config)
    invalid["evaluation"]["operational_duration_seconds"] = 43_201

    with pytest.raises(
        ValueError,
        match=r"evaluation\.operational_duration_seconds.*43201",
    ):
        validate_config(invalid, schema_name="sleep-edf", project_root=ROOT)
