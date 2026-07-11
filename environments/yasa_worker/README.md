# Isolated YASA Worker

This environment exists to load the exact bundled YASA classifier without an
`InconsistentVersionWarning`. The model manifest records that its embedded
`LabelEncoder` was serialized by scikit-learn 0.24.2, so quantitative inference
must not use the main project environment's newer scikit-learn.

The isolated worker uses YASA 0.6.5 because YASA 0.7.0 requires Python 3.10+
while the serialized scikit-learn 0.24.2 runtime is supported on Python 3.9.
Model identity is determined by SHA-256, not merely by the YASA package version.

Create the worker on Windows:

```powershell
uv python install 3.9
uv venv environments/yasa_worker/.venv --python 3.9
uv pip install --python environments/yasa_worker/.venv/Scripts/python.exe `
  -r environments/yasa_worker/requirements.resolved.txt
```

The parent process must validate `model_manifest.json`, pass a versioned
request to the worker, and reject warnings, identity/hash mismatches,
non-deterministic output, incomplete class probabilities, or probability rows
that do not sum to one.
