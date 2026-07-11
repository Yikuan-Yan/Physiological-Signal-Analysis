from pathlib import Path
from zipfile import ZipFile
import subprocess

import pytest

from physio_signal_lab.package_archive import (
    build_no_raw_data_archive,
    verify_no_raw_data_archive,
)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def _fixture_repository(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")
    files = {
        "pyproject.toml": "[project]\nname='fixture'\nversion='0.0.0'\n",
        "uv.lock": "fixture-lock\n",
        "data/README.md": "materialize data\n",
        "data/manifests/test.csv": "record_id,source_url\na,https://example.test/a\n",
        "data/selections/selection_registry.json": "{}\n",
        "data/raw/secret.dat": "raw-data-must-not-ship\n",
        "data/interim/cache.bin": "interim-must-not-ship\n",
        "schemas/test.schema.json": "{}\n",
        "src/example.py": "VALUE = 1\n",
    }
    for relative, content in files.items():
        path = repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "fixture")
    return repo


def test_no_raw_data_archive_is_deterministic_and_excludes_raw(tmp_path: Path):
    repo = _fixture_repository(tmp_path)
    first = build_no_raw_data_archive(
        repository_root=repo,
        output_path=tmp_path / "first.zip",
        prefix="fixture",
    )
    second = build_no_raw_data_archive(
        repository_root=repo,
        output_path=tmp_path / "second.zip",
        prefix="fixture",
    )

    assert first.read_bytes() == second.read_bytes()
    verification = verify_no_raw_data_archive(first)
    assert verification["status"] == "pass"
    with ZipFile(first) as archive:
        names = archive.namelist()
    assert "fixture/data/manifests/test.csv" in names
    assert "fixture/data/selections/selection_registry.json" in names
    assert "fixture/schemas/test.schema.json" in names
    assert not any("/data/raw/" in name for name in names)
    assert not any("/data/interim/" in name for name in names)


def test_no_raw_data_archive_refuses_overwrite(tmp_path: Path):
    repo = _fixture_repository(tmp_path)
    output = tmp_path / "archive.zip"
    output.write_bytes(b"existing")

    with pytest.raises(FileExistsError, match="already exists"):
        build_no_raw_data_archive(repository_root=repo, output_path=output)


def test_no_raw_data_archive_requires_manifests(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Test User")
    for relative in ["pyproject.toml", "uv.lock", "data/README.md", "schemas/a.json"]:
        path = repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x\n", encoding="utf-8")
    selection = repo / "data/selections/a.json"
    selection.parent.mkdir(parents=True, exist_ok=True)
    selection.write_text("{}\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "fixture")

    with pytest.raises(ValueError, match="data/manifests"):
        build_no_raw_data_archive(
            repository_root=repo,
            output_path=tmp_path / "archive.zip",
        )
