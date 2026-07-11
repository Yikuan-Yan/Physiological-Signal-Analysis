from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
import yaml


SCHEMA_VERSION = "1.0"
SCHEMA_FILES = {
    "hrv-core": "hrv-core.schema.json",
    "sleep-edf": "sleep-edf.schema.json",
    "mit-bih-psg": "mit-bih-psg.schema.json",
}
PATH_KEYS = {
    "manifest",
    "raw_dir",
    "artifact_status_registry",
    "worker_python",
    "model_manifest",
}
PATH_SUFFIXES = ("_csv", "_md", "_dir", "_path", "_parquet")


@dataclass(frozen=True)
class ConfigBundle:
    parsed: dict[str, Any]
    source_path: Path
    source_dir: Path
    resolved: dict[str, Any]
    schema_name: str


def _json_ready(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_ready(item) for item in value]
    if isinstance(value, date):
        return value.isoformat()
    return value


def _config_kind(config: dict[str, Any]) -> str:
    if "hrv_frequency" in config:
        return "hrv-core"
    if "sleep_stages" in config and "yasa" in config:
        return "sleep-edf"
    if "channel_qc" in config and "annotations" in config:
        return "mit-bih-psg"
    raise ValueError(f"config: unsupported schema discriminator value={sorted(config)}")


def _repository_root(source_path: Path) -> Path:
    for candidate in (source_path.parent, *source_path.parents):
        if (candidate / "pyproject.toml").is_file():
            return candidate.resolve()
    return source_path.parent.resolve()


def _is_path_key(key: str) -> bool:
    return key in PATH_KEYS or key.endswith(PATH_SUFFIXES)


def _resolve_paths(value: Any, *, source_dir: Path, parent_key: str = "") -> Any:
    if isinstance(value, dict):
        return {
            key: _resolve_paths(item, source_dir=source_dir, parent_key=str(key))
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [
            _resolve_paths(item, source_dir=source_dir, parent_key=parent_key)
            for item in value
        ]
    if isinstance(value, str) and _is_path_key(parent_key):
        path = Path(value).expanduser()
        if not path.is_absolute():
            path = source_dir / path
        return str(path.resolve(strict=False))
    return value


def _field(config: dict[str, Any], path: tuple[str, ...]) -> Any | None:
    node: Any = config
    for key in path:
        if not isinstance(node, dict) or key not in node:
            return None
        node = node[key]
    return node


def _raise_field(path: tuple[str, ...], value: Any, message: str) -> None:
    raise ValueError(f"{'.'.join(path)}: {message}; offending value={value!r}")


def _positive(config: dict[str, Any], path: tuple[str, ...]) -> None:
    value = _field(config, path)
    if value is not None and float(value) <= 0:
        _raise_field(path, value, "must be positive")


def _nonnegative(config: dict[str, Any], path: tuple[str, ...]) -> None:
    value = _field(config, path)
    if value is not None and float(value) < 0:
        _raise_field(path, value, "must be non-negative")


def _validate_frequency(config: dict[str, Any]) -> None:
    bands = _field(config, ("hrv_frequency", "bands_hz"))
    if not isinstance(bands, dict):
        return
    intervals = []
    for name, values in bands.items():
        if len(values) != 2:
            _raise_field(
                ("hrv_frequency", "bands_hz", name), values, "requires [low, high]"
            )
        low, high = float(values[0]), float(values[1])
        if low <= 0 or high <= low:
            _raise_field(
                ("hrv_frequency", "bands_hz", name),
                values,
                "requires 0 < low < high",
            )
        intervals.append((low, high, name))
    intervals.sort()
    for (_, previous_high, previous_name), (low, _, name) in zip(
        intervals, intervals[1:]
    ):
        if low < previous_high:
            _raise_field(
                ("hrv_frequency", "bands_hz"),
                bands,
                f"bands overlap: {previous_name} and {name}",
            )


def _validate_duration_consistency(config: dict[str, Any]) -> None:
    epoch = _field(config, ("sleep_stages", "epoch_seconds"))
    duration = _field(config, ("evaluation", "operational_duration_seconds"))
    if (
        epoch is not None
        and duration is not None
        and float(duration) % float(epoch) != 0
    ):
        _raise_field(
            ("evaluation", "operational_duration_seconds"),
            duration,
            f"must be an exact multiple of sleep_stages.epoch_seconds={epoch}",
        )
    primary = _field(config, ("evaluation", "primary_window_mode"))
    sensitivity = _field(config, ("evaluation", "sensitivity_window_modes"))
    if primary is not None and isinstance(sensitivity, list) and primary in sensitivity:
        _raise_field(
            ("evaluation", "sensitivity_window_modes"),
            sensitivity,
            f"must not repeat primary_window_mode={primary!r}",
        )


def _validate_output_paths(config: dict[str, Any], *, project_root: Path) -> None:
    outputs = config.get("outputs")
    if not isinstance(outputs, dict):
        return
    seen: dict[Path, str] = {}
    for key, value in outputs.items():
        path = Path(str(value)).resolve(strict=False)
        try:
            path.relative_to(project_root)
        except ValueError:
            _raise_field(
                ("outputs", key),
                value,
                f"must remain within project root {project_root}",
            )
        if key.endswith("_dir"):
            continue
        if path in seen:
            _raise_field(
                ("outputs", key),
                value,
                f"collides with outputs.{seen[path]}",
            )
        seen[path] = key


def validate_config(
    config: dict[str, Any],
    *,
    schema_name: str,
    project_root: Path,
) -> None:
    schema_path = project_root / "schemas" / "config" / SCHEMA_FILES[schema_name]
    if not schema_path.is_file():
        package_root = Path(__file__).resolve().parents[2]
        schema_path = package_root / "schemas" / "config" / SCHEMA_FILES[schema_name]
    if not schema_path.is_file():
        raise FileNotFoundError(f"Config schema is missing: {schema_path}")
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    errors = sorted(
        Draft202012Validator(schema).iter_errors(config),
        key=lambda error: list(error.absolute_path),
    )
    if errors:
        error = errors[0]
        dotted = ".".join(str(part) for part in error.absolute_path) or "config"
        raise ValueError(
            f"{dotted}: {error.message}; offending value={error.instance!r}"
        )

    for path in [
        ("rr_nn", "window_seconds"),
        ("sleep_stages", "epoch_seconds"),
        ("annotations", "epoch_seconds"),
        ("hrv_frequency", "interpolation_hz"),
        ("hrv_frequency", "welch_nperseg_seconds"),
        ("hrv_frequency", "min_nn_intervals"),
        ("hrv_frequency", "min_selected_segment_duration_s"),
        ("channel_qc", "window_seconds"),
        ("channel_qc", "step_seconds"),
    ]:
        _positive(config, path)
    for path in [
        ("hrv_frequency", "max_bridge_gap_s"),
        ("annotations", "grid_tolerance_seconds"),
    ]:
        _nonnegative(config, path)
    rates = _field(config, ("artifact_experiment", "rates"))
    if isinstance(rates, list):
        for value in rates:
            if float(value) < 0 or float(value) >= 1:
                _raise_field(
                    ("artifact_experiment", "rates"),
                    rates,
                    "all rates must be in [0, 1)",
                )
    _validate_frequency(config)
    _validate_duration_consistency(config)


def load_config_bundle(path: str | Path) -> ConfigBundle:
    source_path = Path(path).expanduser().resolve(strict=True)
    parsed_raw = yaml.safe_load(source_path.read_text(encoding="utf-8"))
    if not isinstance(parsed_raw, dict):
        raise ValueError(f"config: must be a mapping; offending value={parsed_raw!r}")
    parsed = _json_ready(parsed_raw)
    schema_name = _config_kind(parsed)
    project_root = _repository_root(source_path)
    validate_config(parsed, schema_name=schema_name, project_root=project_root)
    resolved = _resolve_paths(parsed, source_dir=source_path.parent)
    _validate_output_paths(resolved, project_root=project_root)
    return ConfigBundle(
        parsed=parsed,
        source_path=source_path,
        source_dir=source_path.parent,
        resolved=resolved,
        schema_name=schema_name,
    )


def load_config(path: str | Path) -> dict[str, Any]:
    return load_config_bundle(path).resolved


def project_path(value: str | Path, *, base_dir: str | Path = ".") -> Path:
    path = Path(value).expanduser()
    if path.is_absolute():
        return path.resolve(strict=False)
    return (Path(base_dir) / path).resolve(strict=False)
