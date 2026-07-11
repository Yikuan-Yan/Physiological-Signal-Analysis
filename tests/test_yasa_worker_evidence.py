from __future__ import annotations

from pathlib import Path
import json

import pytest

from physio_signal_lab.yasa_worker_evidence import validate_yasa_worker_evidence


MODEL = Path("environments/yasa_worker/model_manifest.json")
SMOKE = Path("environments/yasa_worker/smoke_validation.json")


def test_committed_yasa_worker_evidence_is_warning_free_and_bound():
    assert validate_yasa_worker_evidence(MODEL, SMOKE) == {
        "records": 2,
        "warnings": 0,
    }


def test_yasa_worker_evidence_rejects_warnings(tmp_path):
    smoke = json.loads(SMOKE.read_text(encoding="utf-8"))
    smoke["records"][0]["warnings"] = ["InconsistentVersionWarning"]
    changed = tmp_path / "smoke.json"
    changed.write_text(json.dumps(smoke), encoding="utf-8")
    with pytest.raises(RuntimeError, match="Worker warning"):
        validate_yasa_worker_evidence(MODEL, changed)
