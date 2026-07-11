from __future__ import annotations

from datetime import date
import json
from pathlib import Path
from typing import Any

import yaml


CONFIGS = {
    "hrv-core": Path("configs/hrv/core.yaml"),
    "sleep-edf": Path("configs/sleep_edf/default.yaml"),
    "mit-bih-psg": Path("configs/mit_bih_psg/default.yaml"),
}


def _schema(value: Any, path: tuple[str, ...] = ()) -> dict[str, Any]:
    if isinstance(value, dict):
        properties = {
            str(key): _schema(item, (*path, str(key))) for key, item in value.items()
        }
        return {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        }
    if isinstance(value, list):
        if not value:
            raise ValueError(f"Cannot infer empty list schema at {'.'.join(path)}")
        item_schemas = [_schema(item, (*path, "[]")) for item in value]
        unique = {json.dumps(item, sort_keys=True) for item in item_schemas}
        item_schema = item_schemas[0] if len(unique) == 1 else {"anyOf": item_schemas}
        schema: dict[str, Any] = {
            "type": "array",
            "items": item_schema,
            "minItems": 1,
        }
        if all(not isinstance(item, (dict, list)) for item in value):
            schema["uniqueItems"] = True
        return schema
    if isinstance(value, bool):
        return {"type": "boolean"}
    if isinstance(value, int):
        return {"type": "integer"}
    if isinstance(value, float):
        return {"type": "number"}
    if isinstance(value, (str, date)):
        schema = {"type": "string", "minLength": 1}
        if path == ("schema_version",):
            schema["const"] = "1.0"
        return schema
    if value is None:
        return {"type": "null"}
    raise TypeError(f"Unsupported config value at {'.'.join(path)}: {type(value)}")


def main() -> None:
    output_dir = Path("schemas/config")
    output_dir.mkdir(parents=True, exist_ok=True)
    for name, source in CONFIGS.items():
        parsed = yaml.safe_load(source.read_text(encoding="utf-8"))
        schema = _schema(parsed)
        schema.update(
            {
                "$schema": "https://json-schema.org/draft/2020-12/schema",
                "$id": f"https://physio-signal-lab.local/schemas/config/{name}-v1.json",
                "title": f"Physio Signal Lab {name} config v1",
            }
        )
        destination = output_dir / f"{name}.schema.json"
        destination.write_text(
            json.dumps(schema, indent=2, sort_keys=True) + "\n",
            encoding="utf-8",
            newline="\n",
        )


if __name__ == "__main__":
    main()
