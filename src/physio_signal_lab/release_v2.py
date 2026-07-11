from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from typing import Any
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo
import gzip
import json
import os
import platform
import subprocess
import sys
import tarfile

from jsonschema import Draft202012Validator
import yaml

from physio_signal_lab.config import load_config_bundle


RELEASE_SCHEMA_VERSION = "1.0"
FIXED_ZIP_TIMESTAMP = (1980, 1, 1, 0, 0, 0)
TEXT_SUFFIXES = {
    ".cfg",
    ".csv",
    ".json",
    ".md",
    ".py",
    ".toml",
    ".txt",
    ".yaml",
    ".yml",
}
FORBIDDEN_PARTS = {"raw", ".git", ".venv", "__pycache__"}


@dataclass(frozen=True)
class ReleaseSpec:
    source_path: Path
    source_dir: Path
    repository_root: Path
    release_name: str
    version: str
    output_archive: Path
    source_commit: str
    verified_runs: dict[str, Path]
    configs: tuple[Path, ...]
    manifests: tuple[Path, ...]
    schema_dir: Path
    model_manifests: tuple[Path, ...]
    reports: tuple[Path, ...]


def _git(root: Path, args: list[str], *, binary: bool = False) -> str | bytes:
    completed = subprocess.run(
        ["git", *args],
        cwd=root,
        check=True,
        capture_output=True,
        text=not binary,
        encoding=None if binary else "utf-8",
    )
    return completed.stdout


def _repository_root(source: Path) -> Path:
    for candidate in (source.parent, *source.parents):
        if (candidate / "pyproject.toml").is_file() and (candidate / ".git").exists():
            return candidate.resolve()
    raise ValueError(f"Release config is not inside a Git repository: {source}")


def _resolve(source_dir: Path, value: str) -> Path:
    path = Path(value).expanduser()
    if not path.is_absolute():
        path = source_dir / path
    return path.resolve(strict=False)


def load_release_spec(path: str | Path) -> ReleaseSpec:
    source = Path(path).expanduser().resolve(strict=True)
    parsed = yaml.safe_load(source.read_text(encoding="utf-8"))
    root = _repository_root(source)
    schema_path = root / "schemas/release/release-config-v1.schema.json"
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    errors = sorted(
        Draft202012Validator(schema).iter_errors(parsed),
        key=lambda error: list(error.absolute_path),
    )
    if errors:
        error = errors[0]
        dotted = ".".join(str(part) for part in error.absolute_path) or "config"
        raise ValueError(
            f"{dotted}: {error.message}; offending value={error.instance!r}"
        )
    release = parsed["release"]
    include = parsed["include"]
    source_dir = source.parent
    spec = ReleaseSpec(
        source_path=source,
        source_dir=source_dir,
        repository_root=root,
        release_name=str(release["name"]),
        version=str(release["version"]),
        output_archive=_resolve(source_dir, release["output_archive"]),
        source_commit=str(release["source_commit"]),
        verified_runs={
            str(name): _resolve(source_dir, value)
            for name, value in parsed["verified_runs"].items()
        },
        configs=tuple(_resolve(source_dir, value) for value in include["configs"]),
        manifests=tuple(_resolve(source_dir, value) for value in include["manifests"]),
        schema_dir=_resolve(source_dir, include["schema_dir"]),
        model_manifests=tuple(
            _resolve(source_dir, value) for value in include["model_manifests"]
        ),
        reports=tuple(_resolve(source_dir, value) for value in include["reports"]),
    )
    for path_value in [
        *spec.verified_runs.values(),
        *spec.configs,
        *spec.manifests,
        spec.schema_dir,
        *spec.model_manifests,
        *spec.reports,
    ]:
        try:
            path_value.relative_to(root)
        except ValueError:
            raise ValueError(
                f"Release input escapes repository root: {path_value}"
            ) from None
        if not path_value.exists():
            raise FileNotFoundError(path_value)
    return spec


def _normalized_bytes(path: Path) -> bytes:
    payload = path.read_bytes()
    if path.suffix.lower() in TEXT_SUFFIXES:
        text = payload.decode("utf-8")
        return text.replace("\r\n", "\n").replace("\r", "\n").encode("utf-8")
    return payload


def _write_file(path: Path, payload: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(payload)


def _copy_file(source: Path, destination: Path) -> None:
    _write_file(destination, _normalized_bytes(source))


def _copy_tree(source: Path, destination: Path) -> None:
    for path in sorted(item for item in source.rglob("*") if item.is_file()):
        if FORBIDDEN_PARTS.intersection(path.relative_to(source).parts):
            continue
        _copy_file(path, destination / path.relative_to(source))


def _source_archive(root: Path, commit: str) -> bytes:
    tar_payload = _git(root, ["archive", "--format=tar", commit], binary=True)
    assert isinstance(tar_payload, bytes)
    return gzip.compress(tar_payload, compresslevel=9, mtime=0)


def _verify_script() -> bytes:
    return b"""from __future__ import annotations
from hashlib import sha256
from pathlib import Path
import sys

root = Path(__file__).resolve().parent
checksum_path = root / "checksums.sha256"
failures = []
verified = 0
for line in checksum_path.read_text(encoding="utf-8").splitlines():
    expected, relative = line.split("  ", 1)
    path = root / Path(relative)
    if not path.is_file():
        failures.append(f"missing:{relative}")
        continue
    actual = sha256(path.read_bytes()).hexdigest()
    if actual != expected:
        failures.append(f"checksum:{relative}")
    verified += 1
if failures:
    print("release verification failed: " + ",".join(failures), file=sys.stderr)
    raise SystemExit(1)
print(f"release verification passed files={verified}")
"""


def _checksums(bundle_root: Path) -> bytes:
    rows = []
    for path in sorted(item for item in bundle_root.rglob("*") if item.is_file()):
        relative = path.relative_to(bundle_root).as_posix()
        if relative == "checksums.sha256":
            continue
        rows.append(f"{sha256(path.read_bytes()).hexdigest()}  {relative}\n")
    return "".join(rows).encode("utf-8")


def _zip_info(path: str) -> ZipInfo:
    info = ZipInfo(path, FIXED_ZIP_TIMESTAMP)
    info.compress_type = ZIP_DEFLATED
    info.create_system = 3
    info.external_attr = 0o100644 << 16
    return info


def _write_deterministic_zip(bundle_root: Path, output: Path) -> None:
    prefix = bundle_root.name
    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=9) as archive:
        for path in sorted(item for item in bundle_root.rglob("*") if item.is_file()):
            relative = path.relative_to(bundle_root).as_posix()
            archive.writestr(_zip_info(f"{prefix}/{relative}"), path.read_bytes())


def _safe_relative(name: str, prefix: str) -> str:
    if not name.startswith(f"{prefix}/"):
        raise ValueError(f"Archive entry is outside root: {name}")
    relative = name[len(prefix) + 1 :]
    parts = PurePosixPath(relative).parts
    if not relative or ".." in parts or FORBIDDEN_PARTS.intersection(parts):
        raise ValueError(f"Unsafe archive entry: {name}")
    return relative


def verify_release_archive(path: str | Path) -> dict[str, Any]:
    source = Path(path).resolve(strict=True)
    with ZipFile(source) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)):
            raise ValueError("Release archive contains duplicate entries")
        roots = {PurePosixPath(name).parts[0] for name in names}
        if len(roots) != 1:
            raise ValueError(f"Release archive must have one root: {roots}")
        prefix = next(iter(roots))
        relative_names = {_safe_relative(name, prefix) for name in names}
        required = {
            "SOURCE_COMMIT",
            "source.tar.gz",
            "pyproject.toml",
            "uv.lock",
            "checksums.sha256",
            "verify_release.py",
            "RELEASE_MANIFEST.json",
        }
        missing = required - relative_names
        if missing:
            raise ValueError(
                f"Release archive missing required files: {sorted(missing)}"
            )
        checksums = archive.read(f"{prefix}/checksums.sha256").decode("utf-8")
        verified = 0
        checksum_names: set[str] = set()
        for line in checksums.splitlines():
            expected, relative = line.split("  ", 1)
            _safe_relative(f"{prefix}/{relative}", prefix)
            if relative in checksum_names:
                raise ValueError(f"Duplicate checksum entry: {relative}")
            checksum_names.add(relative)
            payload = archive.read(f"{prefix}/{relative}")
            if sha256(payload).hexdigest() != expected:
                raise ValueError(f"Release checksum mismatch: {relative}")
            verified += 1
        expected_checksum_names = relative_names - {"checksums.sha256"}
        if checksum_names != expected_checksum_names:
            raise ValueError(
                "Release checksum inventory mismatch: "
                f"missing={sorted(expected_checksum_names - checksum_names)} "
                f"extra={sorted(checksum_names - expected_checksum_names)}"
            )
        if any("data/raw" in name.lower() for name in relative_names):
            raise ValueError("Raw data path found in release archive")
        with archive.open(f"{prefix}/source.tar.gz") as source_stream:
            with tarfile.open(fileobj=source_stream, mode="r:gz") as source_archive:
                for member in source_archive.getmembers():
                    parts = PurePosixPath(member.name).parts
                    if (
                        ".." in parts
                        or FORBIDDEN_PARTS.intersection(parts)
                        or member.issym()
                        or member.islnk()
                    ):
                        raise ValueError(
                            f"Unsafe or raw source archive entry: {member.name}"
                        )
    return {
        "archive": source.as_posix(),
        "archive_sha256": sha256(source.read_bytes()).hexdigest(),
        "verified_files": verified,
        "root": prefix,
        "status": "pass",
    }


def build_release_archive(spec: ReleaseSpec) -> Path:
    root = spec.repository_root
    resolved_commit = str(
        _git(root, ["rev-parse", f"{spec.source_commit}^{{commit}}"])
    ).strip()
    head = str(_git(root, ["rev-parse", "HEAD"])).strip()
    status = str(_git(root, ["status", "--porcelain=v1"])).strip()
    if status:
        raise RuntimeError(f"Release build requires a clean worktree: {status}")
    if resolved_commit != head:
        raise RuntimeError(
            f"Release source_commit must equal HEAD: source={resolved_commit} head={head}"
        )
    destination = spec.output_archive
    if (
        destination.exists()
        or destination.with_suffix(destination.suffix + ".sha256").exists()
    ):
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    prefix = f"{spec.release_name}-{spec.version}"
    with TemporaryDirectory(
        prefix="physio-release-", dir=destination.parent
    ) as temp_name:
        temp = Path(temp_name)
        bundle = temp / prefix
        bundle.mkdir()
        _write_file(bundle / "SOURCE_COMMIT", f"{resolved_commit}\n".encode("utf-8"))
        _write_file(bundle / "source.tar.gz", _source_archive(root, resolved_commit))
        _copy_file(root / "pyproject.toml", bundle / "pyproject.toml")
        _copy_file(root / "uv.lock", bundle / "uv.lock")
        for source in spec.configs:
            _copy_file(source, bundle / "config" / source.name)
            resolved = load_config_bundle(source).resolved
            resolved_payload = (
                json.dumps(resolved, indent=2, sort_keys=True) + "\n"
            ).encode("utf-8")
            _write_file(
                bundle / "config" / "resolved" / f"{source.stem}.json",
                resolved_payload,
            )
        for source in spec.manifests:
            _copy_file(source, bundle / "manifests" / source.name)
        _copy_tree(spec.schema_dir, bundle / "schemas")
        for source in spec.model_manifests:
            _copy_file(source, bundle / "model_manifests" / source.name)
        for domain, source in sorted(spec.verified_runs.items()):
            _copy_tree(source, bundle / "verified_runs" / domain / source.name)
        for source in spec.reports:
            _copy_file(source, bundle / "reports" / source.name)
        environment = "\n".join(
            [
                f"python={platform.python_version()}",
                f"platform={platform.platform()}",
                f"executable={Path(sys.executable).resolve().as_posix()}",
                "",
            ]
        ).encode("utf-8")
        _write_file(bundle / "environment/runtime.txt", environment)
        run_ids = {domain: path.name for domain, path in spec.verified_runs.items()}
        release_manifest = {
            "schema_version": RELEASE_SCHEMA_VERSION,
            "release_name": spec.release_name,
            "version": spec.version,
            "source_commit": resolved_commit,
            "verified_run_ids": run_ids,
            "raw_data_policy": "excluded",
            "text_normalization": "LF",
        }
        _write_file(
            bundle / "RELEASE_MANIFEST.json",
            (json.dumps(release_manifest, indent=2, sort_keys=True) + "\n").encode(
                "utf-8"
            ),
        )
        _write_file(bundle / "verify_release.py", _verify_script())
        _write_file(bundle / "checksums.sha256", _checksums(bundle))

        internal_verification = subprocess.run(
            [sys.executable, str(bundle / "verify_release.py")],
            check=False,
            capture_output=True,
            text=True,
        )
        if internal_verification.returncode != 0:
            raise RuntimeError(
                internal_verification.stderr or internal_verification.stdout
            )
        temporary_archive = temp / f".{destination.name}.tmp"
        _write_deterministic_zip(bundle, temporary_archive)
        verify_release_archive(temporary_archive)
        extracted = temp / "extracted"
        with ZipFile(temporary_archive) as archive:
            archive.extractall(extracted)
        extracted_verifier = extracted / prefix / "verify_release.py"
        extracted_check = subprocess.run(
            [sys.executable, str(extracted_verifier)],
            check=False,
            capture_output=True,
            text=True,
        )
        if extracted_check.returncode != 0:
            raise RuntimeError(extracted_check.stderr or extracted_check.stdout)
        temporary_archive.replace(destination)
    verification = verify_release_archive(destination)
    sidecar = destination.with_suffix(destination.suffix + ".sha256")
    temporary_sidecar = sidecar.with_name(f".{sidecar.name}.{os.getpid()}.tmp")
    temporary_sidecar.write_text(
        f"{verification['archive_sha256']}  {destination.name}\n",
        encoding="utf-8",
        newline="\n",
    )
    temporary_sidecar.replace(sidecar)
    return destination
