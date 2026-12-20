# Validation

Run from the project folder on Linux with Python 3.12.3 in a fresh virtualenv. PyYAML for parsing; pytest and ruff for checks. Manifests are synthetic; the secret values are marked SYNTH.

## Commands Run

```bash
PYTHONPATH=src <venv>/bin/python -m pytest -q
<venv>/bin/ruff check src tests
PYTHONPATH=src <venv>/bin/python -m configmap_reference_checker examples
python3 -m venv <venv2> && <venv2>/bin/pip install .
<venv2>/bin/configmap-refs examples     # diffed with examples/expected-report.md
```

## Output Produced

Tests: `9 passed`. Lint: `All checks passed!` (under the project's pyproject configuration).

Report for the folder (`examples/expected-report.md`), exit status 1. Objects 4, references 11 (6 in base, 5 in edge case), findings 4:

| Severity | Where | Rule | Message |
| --- | --- | --- | --- |
| high | base.yaml: Deployment/web/web | missing-key | ConfigMap app-config has no key CACHE_URL |
| high | edge-case.yaml: CronJob/nightly-report/report | missing-configmap | ConfigMap missing-settings is not in the input for namespace prod |
| high | edge-case.yaml: Pod/probe volume bundle | missing-key | ConfigMap report-settings has no key MISSING_ITEM |
| medium | base.yaml: Deployment/web/web | envfrom-collision | variable REGION comes from ConfigMap/app-config and ConfigMap/app-overrides |

Installed package: `pip install .` succeeded with PyYAML 6.0.3. The folder report matched the golden (diff 0).

## Why the output is correct

- `CACHE_URL` is read with `configMapKeyRef` from `app-config`, which has keys LOG_LEVEL, FEATURE_FLAGS, and REGION, so CACHE_URL is missing: high.
- `FEATURE_MODE` is read the same way but with `optional: true`, so it is not reported.
- `REGION` is set by both `envFrom` sources (`app-config` and `app-overrides`) with no prefix: a collision (medium).
- `DB_PASSWORD` reads an existing key from `app-secrets`, so it is fine. The secret value is never printed.
- The CronJob's `envFrom` ConfigMap exists, and its `secretRef` is optional, so neither is reported. Its `configMapKeyRef` names `missing-settings`, which is not in the input: high.
- The Pod's projected volume asks for `MISSING_ITEM`, which `report-settings` does not have: high. Its optional Secret source is not reported.
- Tests cover the namespace boundary, a projected item, a CronJob pod template, a prefix that removes the collision, invalid YAML, and a non-mapping document.

## Environment

- Python 3.12.3; PyYAML 6.0.3.

## Not Verified

- Real cluster manifests or Helm-rendered output from a real chart.
- Python versions other than 3.12.3.
- The demo recording.
