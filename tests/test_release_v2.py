from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile
import subprocess

import pytest

from physio_signal_lab.release_v2 import (
    ReleaseSpec,
    build_release_archive,
    verify_release_archive,
)


def _run(root: Path, *args: str) -> None:
    subprocess.run(args, cwd=root, check=True, capture_output=True, text=True)


def _write(path: Path, payload: str = "fixture\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(payload, encoding="utf-8", newline="")
    return path


def _fixture_spec(tmp_path: Path) -> ReleaseSpec:
    root = tmp_path / "repo"
    root.mkdir()
    _run(root, "git", "init", "-q")
    _run(root, "git", "config", "user.email", "release-test@example.invalid")
    _run(root, "git", "config", "user.name", "Release Test")
    _write(root / "pyproject.toml", "[project]\nname='fixture'\nversion='1.0.0'\n")
    _write(root / "uv.lock", "version = 1\n")
    config = _write(root / "configs" / "fixture.yaml", "schema_version: '1.0'\n")
    manifest = _write(root / "data" / "manifests" / "fixture.csv", "record_id\n1\n")
    schema = _write(root / "schemas" / "fixture.json", "{}\n")
    model = _write(root / "models" / "manifest.json", "{}\n")
    report = _write(root / "reports" / "report.md", "# Verified\r\n")
    run = root / "runs" / "verified-run"
    _write(run / "run_manifest.json", '{"validation_status":"pass"}\r\n')
    _write(run / "results.csv", "metric,value\r\nx,1\r\n")
    _run(root, "git", "add", ".")
    _run(root, "git", "commit", "-qm", "fixture")
    return ReleaseSpec(
        source_path=root / "configs" / "release.yaml",
        source_dir=root / "configs",
        repository_root=root,
        release_name="fixture",
        version="1.0.0",
        output_archive=tmp_path / "first.zip",
        source_commit="HEAD",
        verified_runs={"fixture": run},
        configs=(config,),
        manifests=(manifest,),
        schema_dir=schema.parent,
        model_manifests=(model,),
        reports=(report,),
    )


def test_release_archive_is_deterministic_complete_and_lf_normalized(
    tmp_path, monkeypatch
):
    spec = _fixture_spec(tmp_path)
    monkeypatch.setattr(
        "physio_signal_lab.release_v2.load_config_bundle",
        lambda path: type("Bundle", (), {"resolved": {"source": str(path)}})(),
    )
    first = build_release_archive(spec)
    second = build_release_archive(
        replace(spec, output_archive=tmp_path / "second.zip")
    )

    assert first.read_bytes() == second.read_bytes()
    verification = verify_release_archive(first)
    assert verification["status"] == "pass"
    with ZipFile(first) as archive:
        names = archive.namelist()
        prefix = names[0].split("/", 1)[0]
        assert f"{prefix}/source.tar.gz" in names
        assert f"{prefix}/uv.lock" in names
        assert f"{prefix}/config/resolved/fixture.json" in names
        assert b"\r" not in archive.read(
            f"{prefix}/verified_runs/fixture/verified-run/results.csv"
        )
        assert not any("/raw/" in name.lower() for name in names)


def test_release_build_failure_is_atomic(tmp_path, monkeypatch):
    spec = _fixture_spec(tmp_path)
    monkeypatch.setattr(
        "physio_signal_lab.release_v2.load_config_bundle",
        lambda path: type("Bundle", (), {"resolved": {}})(),
    )

    def fail(*args, **kwargs):
        raise RuntimeError("synthetic archive failure")

    monkeypatch.setattr("physio_signal_lab.release_v2._write_deterministic_zip", fail)
    with pytest.raises(RuntimeError, match="synthetic archive failure"):
        build_release_archive(spec)
    assert not spec.output_archive.exists()
    assert not spec.output_archive.with_suffix(".zip.sha256").exists()
    assert not list(tmp_path.glob("physio-release-*"))


def test_release_verifier_rejects_checksum_tampering(tmp_path, monkeypatch):
    spec = _fixture_spec(tmp_path)
    monkeypatch.setattr(
        "physio_signal_lab.release_v2.load_config_bundle",
        lambda path: type("Bundle", (), {"resolved": {}})(),
    )
    original = build_release_archive(spec)
    tampered = tmp_path / "tampered.zip"
    with (
        ZipFile(original) as source,
        ZipFile(tampered, "w", compression=ZIP_DEFLATED) as target,
    ):
        for info in source.infolist():
            payload = source.read(info.filename)
            if info.filename.endswith("/pyproject.toml"):
                payload += b"# tampered\n"
            target.writestr(info, payload)

    with pytest.raises(ValueError, match="checksum mismatch"):
        verify_release_archive(tampered)
