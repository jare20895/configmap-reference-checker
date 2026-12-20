# configmap-reference-checker

A Kubernetes workload that reads a ConfigMap or Secret fails at start-up when the object or the key is missing, and in an overlay it is easy to miss until the rollout. `configmap-refs` reads rendered manifests, collects every ConfigMap and Secret reference a pod makes (environment variables, `envFrom`, volumes, and projected volumes), checks that each referenced object and key exists in the same namespace, and flags environment variable names that two `envFrom` sources would both set.

It reads files only. It never contacts a cluster and never prints a secret value: it reports names and key names only.

It uses Python and PyYAML (as the plan specifies).

## Input

One or more YAML files or folders of YAML files. Each file can hold several documents (`---`). Pod templates are read from:

- `Pod` (`spec`),
- `Deployment`, `StatefulSet`, `DaemonSet`, `Job`, `ReplicaSet` (`spec.template.spec`),
- `CronJob` (`spec.jobTemplate.spec.template.spec`).

Containers, `initContainers`, and `ephemeralContainers` are all checked. Objects are ConfigMaps and Secrets in the input. A reference with no namespace is in `default`.

## What is checked

| Reference | Checked |
| --- | --- |
| `env[].valueFrom.configMapKeyRef` / `secretKeyRef` | the object and the key |
| `envFrom[].configMapRef` / `secretRef` | the object (its keys become variables; `prefix` applies) |
| `volumes[].configMap` / `secret` | the object, and `items[].key` if given |
| `volumes[].projected.sources[]` | the object, and `items[].key` if given |

| Rule | Severity | Fires when |
| --- | --- | --- |
| `missing-configmap` / `missing-secret` | high | the object is not in the input, in the same namespace |
| `missing-key` | high | the key is not in the object's `data`, `stringData`, or `binaryData` |
| `envfrom-collision` | medium | two `envFrom` sources in one container set the same variable |

`optional: true` on a reference suppresses its object and key findings. A collision is computed only when both sources' objects are in the input, because their keys are then known.

## Usage

```bash
configmap-refs MANIFEST.yaml [MANIFEST.yaml ...] [--out FILE]
```

Or, from the project folder without installing:

```bash
PYTHONPATH=src python3 -m configmap_reference_checker examples
```

Folders are read recursively for `.yaml` and `.yml` files. Exit 0 with no findings, 1 with findings, 2 for invalid YAML, a non-mapping document, a missing path, or a file that is not UTF-8.

## Examples

- `examples/base.yaml`: a staging overlay. `web` reads `CACHE_URL`, which `app-config` does not define (`missing-key`), and `app-config` and `app-overrides` both set `REGION` through `envFrom` (`envfrom-collision`). Its `FEATURE_MODE` key is optional and is not reported.
- `examples/edge-case.yaml`: a CronJob that references a ConfigMap that is not in the input (`missing-configmap`), and a Pod whose projected volume asks for a key that does not exist (`missing-key`). Its optional Secret references are not reported.
- `examples/expected-report.md`: the report for the folder, which covers both files.

## Safe boundary

Synthetic manifests. The example secret values are marked `SYNTH` and are not real credentials. The report prints object names and key names only.

## Non-goals

- No cluster connection and no check of live objects.
- No check of Helm templates; the input must be rendered manifests.
- No check that a secret's value is valid, only that its key is present.

## Limits

- The collision check covers `envFrom` sources only. A variable from `envFrom` that an explicit `env` entry also sets is not reported.
- Objects are matched by kind, name, and namespace in the input. An object created by a controller or an operator is not seen, so its references show as missing.
- `items` on a volume is checked; a volume without `items` is not checked for file-level collisions.

## Tests and checks

```bash
PYTHONPATH=src python3 -m pytest -q      # with pytest and PyYAML installed
ruff check src tests                     # with ruff installed
```

## License

MIT. See `LICENSE`.
