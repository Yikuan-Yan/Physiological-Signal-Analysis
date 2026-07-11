from __future__ import annotations

from hashlib import sha256
from pathlib import Path, PurePosixPath
from typing import Any, Iterable
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
import json
import os
import subprocess


PACKAGE_SCHEMA_VERSION = "1.0"
FIXED_ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
FORBIDDEN_PREFIXES = ("data/raw/", "data/interim/", ".git/", ".venv/")


def _git(repository_root: Path, args: list[str], *, text: bool) -> str | bytes:
    try:
        completed = subprocess.run(
            ["git", *args],
            cwd=repository_root,
            check=True,
            capture_output=True,
            text=text,
            encoding="utf-8" if text else None,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("git is required to build a no-raw-data archive") from exc
    except subprocess.CalledProcessError as exc:
        stderr = exc.stderr if text else exc.stderr.decode("utf-8", errors="replace")
        raise RuntimeError(f"git {' '.join(args)} failed: {stderr}") from exc
    return completed.stdout


def _tracked_paths(repository_root: Path, commit: str) -> list[str]:
    output = _git(
        repository_root,
        ["ls-tree", "-r", "--name-only", commit],
        text=True,
    )
    assert isinstance(output, str)
    return sorted(path for path in output.splitlines() if path)


def _blob(repository_root: Path, commit: str, path: str) -> bytes:
    output = _git(repository_root, ["show", f"{commit}:{path}"], text=False)
    assert isinstance(output, bytes)
    return output


def _is_forbidden(path: str) -> bool:
    normalized = PurePosixPath(path).as_posix().lstrip("./")
    return any(
        normalized == prefix.rstrip("/") or normalized.startswith(prefix)
        for prefix in FORBIDDEN_PREFIXES
    )


def _zip_info(path: str) -> ZipInfo:
    info = ZipInfo(path, date_time=FIXED_ZIP_TIMESTAMP)
    info.compress_type = ZIP_DEFLATED
    info.external_attr = 0o100644 << 16
    info.create_system = 3
    return info


def _required_contract(paths: Iterable[str]) -> None:
    available = set(paths)
    required_files = {"pyproject.toml", "uv.lock", "data/README.md"}
    missing = sorted(required_files - available)
    if missing:
        raise ValueError(f"No-raw-data archive is missing required files: {missing}")
    if not any(path.startswith("data/manifests/") for path in available):
        raise ValueError("No-raw-data archive must include data/manifests")
    if not any(path.startswith("data/selections/") for path in available):
        raise ValueError("No-raw-data archive must include frozen selection metadata")
    if not any(path.startswith("schemas/") for path in available):
        raise ValueError("No-raw-data archive must include schemas")


def build_no_raw_data_archive(
    *,
    repository_root: str | Path,
    output_path: str | Path,
    commit: str = "HEAD",
    prefix: str | None = None,
) -> Path:
    root = Path(repository_root).resolve()
    destination = Path(output_path).resolve()
    if destination.exists():
        raise FileExistsError(f"Archive already exists: {destination}")
    resolved_commit = str(
        _git(root, ["rev-parse", f"{commit}^{{commit}}"], text=True)
    ).strip()
    included_paths = [
        path
        for path in _tracked_paths(root, resolved_commit)
        if not _is_forbidden(path)
    ]
    _required_contract(included_paths)
    archive_prefix = prefix or f"physio-signal-lab-{resolved_commit[:7]}"
    archive_prefix = archive_prefix.strip("/")
    if not archive_prefix or ".." in PurePosixPath(archive_prefix).parts:
        raise ValueError("Archive prefix must be a safe relative path")

    records: list[dict[str, Any]] = []
    payloads: list[tuple[str, bytes]] = []
    for path in included_paths:
        payload = _blob(root, resolved_commit, path)
        payloads.append((path, payload))
        records.append(
            {"path": path, "sha256": sha256(payload).hexdigest(), "bytes": len(payload)}
        )

    manifest = {
        "schema_version": PACKAGE_SCHEMA_VERSION,
        "package_type": "no_raw_data",
        "source_commit": resolved_commit,
        "prefix": archive_prefix,
        "excluded_prefixes": list(FORBIDDEN_PREFIXES),
        "files": records,
    }
    manifest_bytes = (
        json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    checksums = "".join(
        f"{record['sha256']}  {record['path']}\n" for record in records
    ).encode("utf-8")

    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_name(f".{destination.name}.{os.getpid()}.tmp")
    try:
        with ZipFile(
            temporary, "w", compression=ZIP_DEFLATED, compresslevel=9
        ) as archive:
            for path, payload in payloads:
                archive.writestr(_zip_info(f"{archive_prefix}/{path}"), payload)
            archive.writestr(
                _zip_info(f"{archive_prefix}/PACKAGE_MANIFEST.json"),
                manifest_bytes,
            )
            archive.writestr(
                _zip_info(f"{archive_prefix}/checksums.sha256"),
                checksums,
            )
        temporary.replace(destination)
    finally:
        if temporary.exists():
            temporary.unlink()
    verify_no_raw_data_archive(destination)
    return destination


def verify_no_raw_data_archive(path: str | Path) -> dict[str, Any]:
    source = Path(path)
    with ZipFile(source, "r") as archive:
        names = archive.namelist()
        manifest_names = [
            name for name in names if name.endswith("/PACKAGE_MANIFEST.json")
        ]
        if len(manifest_names) != 1:
            raise ValueError("Archive must contain exactly one PACKAGE_MANIFEST.json")
        manifest = json.loads(archive.read(manifest_names[0]).decode("utf-8"))
        prefix = str(manifest["prefix"]).strip("/")
        verified = 0
        for record in manifest["files"]:
            relative = str(record["path"])
            if _is_forbidden(relative):
                raise ValueError(
                    f"Forbidden path is present in archive manifest: {relative}"
                )
            payload = archive.read(f"{prefix}/{relative}")
            if len(payload) != int(record["bytes"]):
                raise ValueError(f"Archive byte count mismatch: {relative}")
            if sha256(payload).hexdigest() != str(record["sha256"]):
                raise ValueError(f"Archive checksum mismatch: {relative}")
            verified += 1
        _required_contract(str(record["path"]) for record in manifest["files"])
        forbidden_entries = [
            name
            for name in names
            if _is_forbidden(
                name[len(prefix) + 1 :] if name.startswith(f"{prefix}/") else name
            )
        ]
        if forbidden_entries:
            raise ValueError(f"Forbidden archive entries: {forbidden_entries}")
    return {
        "archive": source.resolve().as_posix(),
        "sha256": sha256(source.read_bytes()).hexdigest(),
        "verified_files": verified,
        "source_commit": manifest["source_commit"],
        "status": "pass",
    }
