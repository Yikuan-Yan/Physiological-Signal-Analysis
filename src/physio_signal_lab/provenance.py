from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
from typing import Any, Iterable
import csv
import json
import os
import platform
import re
import subprocess
import sys


RUN_ID_TIMESTAMP_FORMAT = "%Y%m%dT%H%M%SZ"
_HEX_RE = re.compile(r"^[0-9a-fA-F]+$")
_SLUG_RE = re.compile(r"[^a-z0-9]+")


def sha256_file(path: str | Path) -> str:
    source = Path(path)
    digest = sha256()
    with source.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def canonical_json_sha256(value: Any) -> str:
    payload = json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode("utf-8")
    return sha256(payload).hexdigest()


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _slug(value: str) -> str:
    slug = _SLUG_RE.sub("-", str(value).strip().lower()).strip("-")
    if not slug:
        raise ValueError("dataset_tag must contain at least one letter or digit")
    return slug


def build_run_id(
    *,
    created_at_utc: datetime,
    code_commit: str,
    config_sha256: str,
    dataset_tag: str,
) -> str:
    if created_at_utc.tzinfo is None or created_at_utc.utcoffset() is None:
        raise ValueError("created_at_utc must be timezone-aware")
    commit = str(code_commit).strip()
    config_hash = str(config_sha256).strip()
    if len(commit) < 7 or not _HEX_RE.fullmatch(commit):
        raise ValueError("code_commit must be a hexadecimal commit SHA")
    if len(config_hash) < 8 or not _HEX_RE.fullmatch(config_hash):
        raise ValueError("config_sha256 must be a hexadecimal SHA-256 value")
    timestamp = created_at_utc.astimezone(timezone.utc).strftime(
        RUN_ID_TIMESTAMP_FORMAT
    )
    return f"{timestamp}-{commit[:7].lower()}-{config_hash[:8].lower()}-{_slug(dataset_tag)}"


def _git_output(repository_root: Path, args: list[str]) -> str | None:
    try:
        completed = subprocess.run(
            ["git", *args],
            cwd=repository_root,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
    except (FileNotFoundError, subprocess.CalledProcessError):
        return None
    return completed.stdout.strip()


def _git_bytes(repository_root: Path, args: list[str]) -> bytes:
    try:
        completed = subprocess.run(
            ["git", *args],
            cwd=repository_root,
            check=True,
            capture_output=True,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("git is required to freeze artifact evidence") from exc
    except subprocess.CalledProcessError as exc:
        stderr = exc.stderr.decode("utf-8", errors="replace")
        raise RuntimeError(f"git {' '.join(args)} failed: {stderr}") from exc
    return completed.stdout


def git_state(repository_root: str | Path = ".") -> dict[str, Any]:
    root = Path(repository_root).resolve()
    status = _git_output(root, ["status", "--porcelain=v1"])
    return {
        "commit": _git_output(root, ["rev-parse", "HEAD"]),
        "branch": _git_output(root, ["branch", "--show-current"]),
        "dirty": bool(status),
        "status_porcelain": status or "",
    }


def _file_evidence(path: str | Path | None) -> dict[str, Any] | None:
    if path is None:
        return None
    source = Path(path).resolve()
    if not source.is_file():
        raise FileNotFoundError(source)
    return {
        "path": source.as_posix(),
        "sha256": sha256_file(source),
        "bytes": source.stat().st_size,
    }


def environment_evidence() -> dict[str, str]:
    return {
        "python_version": platform.python_version(),
        "python_executable": Path(sys.executable).resolve().as_posix(),
        "platform": platform.platform(),
    }


def build_run_manifest(
    *,
    command: Iterable[str],
    config_source_path: str | Path,
    input_manifest_path: str | Path,
    dataset_tag: str,
    repository_root: str | Path = ".",
    source_archive_path: str | Path | None = None,
    model_artifact_paths: Iterable[str | Path] = (),
    created_at_utc: datetime | None = None,
) -> dict[str, Any]:
    created = created_at_utc or utc_now()
    state = git_state(repository_root)
    commit = state["commit"]
    if commit is None:
        raise RuntimeError(
            "Cannot create a run manifest outside a readable git checkout"
        )
    config = _file_evidence(config_source_path)
    input_manifest = _file_evidence(input_manifest_path)
    assert config is not None
    assert input_manifest is not None
    run_id = build_run_id(
        created_at_utc=created,
        code_commit=commit,
        config_sha256=config["sha256"],
        dataset_tag=dataset_tag,
    )
    models = [_file_evidence(path) for path in model_artifact_paths]
    manifest: dict[str, Any] = {
        "schema_version": "1.0",
        "run_id": run_id,
        "dataset_tag": _slug(dataset_tag),
        "created_at_utc": created.astimezone(timezone.utc).isoformat(
            timespec="seconds"
        ),
        "command": [str(part) for part in command],
        "code_commit": commit,
        "code_branch": state["branch"],
        "code_dirty": bool(state["dirty"]),
        "code_status_porcelain": state["status_porcelain"],
        "source_archive": _file_evidence(source_archive_path),
        "config_source": config,
        "config_resolved_sha256": None,
        "input_manifest": input_manifest,
        "dependency_lock": _file_evidence(Path(repository_root) / "uv.lock"),
        **environment_evidence(),
        "model_artifacts": [model for model in models if model is not None],
        "result_artifacts": [],
        "validation_status": "pending",
    }
    return manifest


def write_json_immutable(path: str | Path, value: Any) -> Path:
    destination = Path(path)
    if destination.exists():
        raise FileExistsError(f"Immutable evidence already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.{os.getpid()}.tmp")
    try:
        temporary.write_text(
            json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )
        temporary.replace(destination)
    finally:
        if temporary.exists():
            temporary.unlink()
    return destination


def snapshot_git_artifacts(
    *,
    repository_root: str | Path,
    commit: str,
    roots: Iterable[str],
    registry: dict[str, Any],
) -> list[dict[str, Any]]:
    from physio_signal_lab.artifact_status import artifact_group_for_path

    root = Path(repository_root).resolve()
    root_args = [str(item) for item in roots]
    listing = _git_output(
        root, ["ls-tree", "-r", "--name-only", commit, "--", *root_args]
    )
    if listing is None:
        raise RuntimeError(f"Cannot list tracked artifacts at commit {commit}")
    rows: list[dict[str, Any]] = []
    for artifact_path in listing.splitlines():
        group = artifact_group_for_path(artifact_path, registry)
        if group is None:
            raise ValueError(
                f"Tracked artifact has no declared status: {artifact_path}"
            )
        payload = _git_bytes(root, ["show", f"{commit}:{artifact_path}"])
        rows.append(
            {
                "path": artifact_path,
                "sha256": sha256(payload).hexdigest(),
                "bytes": len(payload),
                "artifact_group": str(group["name"]),
                "status": str(group["status"]),
                "reason_codes": json.dumps(
                    group.get("reason_codes", []),
                    ensure_ascii=False,
                    separators=(",", ":"),
                ),
                "source_commit": commit,
            }
        )
    return rows


def write_artifact_inventory_immutable(
    path: str | Path,
    rows: list[dict[str, Any]],
) -> Path:
    destination = Path(path)
    if destination.exists():
        raise FileExistsError(f"Immutable evidence already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.{os.getpid()}.tmp")
    fieldnames = [
        "path",
        "sha256",
        "bytes",
        "artifact_group",
        "status",
        "reason_codes",
        "source_commit",
    ]
    try:
        with temporary.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(rows)
        temporary.replace(destination)
    finally:
        if temporary.exists():
            temporary.unlink()
    return destination
