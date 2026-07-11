from __future__ import annotations

from fnmatch import fnmatchcase
from pathlib import Path
from typing import Any
import json


ALLOWED_STATUSES = {
    "valid",
    "invalidated",
    "provisional",
    "exploratory_proxy",
    "superseded",
}


def load_artifact_registry(path: str | Path = "artifact_status.json") -> dict[str, Any]:
    source = Path(path)
    registry = json.loads(source.read_text(encoding="utf-8"))
    if registry.get("schema_version") != "1.0":
        raise ValueError("Unsupported artifact status schema_version")
    groups = registry.get("artifact_groups")
    if not isinstance(groups, list) or not groups:
        raise ValueError("artifact_groups must be a non-empty list")
    names: set[str] = set()
    for group in groups:
        name = str(group.get("name", ""))
        status = str(group.get("status", ""))
        patterns = group.get("path_patterns")
        reasons = group.get("reason_codes")
        if not name or name in names:
            raise ValueError(
                f"Artifact group names must be unique and non-empty: {name!r}"
            )
        if status not in ALLOWED_STATUSES:
            raise ValueError(f"Unsupported artifact status for {name}: {status!r}")
        if not isinstance(patterns, list) or not patterns:
            raise ValueError(f"Artifact group {name} must define path_patterns")
        if status != "valid" and (not isinstance(reasons, list) or not reasons):
            raise ValueError(
                f"Non-valid artifact group {name} must define reason_codes"
            )
        names.add(name)
    return registry


def artifact_group_for_path(
    path: str | Path,
    registry: dict[str, Any],
) -> dict[str, Any] | None:
    candidate = Path(path).as_posix()
    parts = Path(path).parts
    candidates = {candidate}
    candidates.update(Path(*parts[index:]).as_posix() for index in range(len(parts)))
    matches = [
        group
        for group in registry["artifact_groups"]
        if any(
            fnmatchcase(candidate_path, str(pattern))
            for pattern in group["path_patterns"]
            for candidate_path in candidates
        )
    ]
    if len(matches) > 1:
        names = [str(group["name"]) for group in matches]
        raise ValueError(
            f"Artifact path matches multiple status groups: {candidate}: {names}"
        )
    return matches[0] if matches else None


def assert_artifact_status(
    path: str | Path,
    registry: dict[str, Any],
    *,
    allowed_statuses: set[str],
) -> dict[str, Any]:
    group = artifact_group_for_path(path, registry)
    if group is None:
        raise ValueError(
            f"Artifact path has no declared status: {Path(path).as_posix()}"
        )
    if str(group["status"]) not in allowed_statuses:
        raise RuntimeError(
            f"Artifact {Path(path).as_posix()} has status {group['status']!r}; "
            f"allowed={sorted(allowed_statuses)}; reasons={group.get('reason_codes', [])}"
        )
    return group
