from __future__ import annotations

import subprocess
import sys

import pytest

from physio_signal_lab import cli


def test_core_cli_help_does_not_import_sleep_extra():
    script = """
import importlib.abc
import sys

class BlockSleep(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'mne', 'yasa'}:
            raise ImportError(f'blocked optional module: {fullname}')
        return None

sys.meta_path.insert(0, BlockSleep())
from physio_signal_lab.cli import build_parser
assert 'run-ecg-core' in build_parser().format_help()
"""
    completed = subprocess.run(
        [sys.executable, "-c", script],
        check=False,
        capture_output=True,
        text=True,
    )
    assert completed.returncode == 0, completed.stderr


def test_missing_sleep_extra_message_is_actionable(monkeypatch):
    def missing(name: str):
        raise ImportError(name)

    monkeypatch.setattr(cli.importlib, "import_module", missing)
    with pytest.raises(RuntimeError, match=r"physio-signal-lab\[sleep\]"):
        cli._require_optional_extra("sleep", ("mne", "sklearn", "yasa"))
