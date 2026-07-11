from __future__ import annotations

from pathlib import Path
import argparse

from physio_signal_lab.yasa_worker_evidence import validate_yasa_worker_evidence


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--model-manifest",
        type=Path,
        default=Path("environments/yasa_worker/model_manifest.json"),
    )
    parser.add_argument(
        "--smoke-validation",
        type=Path,
        default=Path("environments/yasa_worker/smoke_validation.json"),
    )
    args = parser.parse_args()
    result = validate_yasa_worker_evidence(args.model_manifest, args.smoke_validation)
    print(f"YASA worker evidence passed records={result['records']} warnings=0")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
