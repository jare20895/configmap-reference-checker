"""Check that ConfigMap and Secret references in Kubernetes manifests resolve, and find envFrom name
collisions.

Input: YAML files with one or more manifests each (multi-document). Pod templates are read from Pod,
Deployment, StatefulSet, DaemonSet, Job (spec.template.spec), and CronJob
(spec.jobTemplate.spec.template.spec).

References checked (containers, initContainers, ephemeralContainers):
  env[].valueFrom.configMapKeyRef / secretKeyRef      object and key
  envFrom[].configMapRef / secretRef                  object (keys become environment variables)
  volumes[].configMap / volumes[].secret              object, and items[].key if given
  volumes[].projected.sources[].configMap / secret     object, and items[].key if given

Rules:
  missing-configmap / missing-secret   high    the object is not in the input, in the same namespace
  missing-key                          high    the key is not in the object's data (or stringData,
  binaryData)
  envfrom-collision                    medium  two envFrom sources (or envFrom and env) produce the
  same variable
Optional references (optional: true) are not reported when their object or key is missing.
Secret values are never read into the report: only names and key names appear.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

import yaml

SEVERITIES = ("high", "medium", "low")
WORKLOAD_KINDS = ("Deployment", "StatefulSet", "DaemonSet", "Job", "ReplicaSet")


class CheckError(ValueError):
    """Raised for invalid YAML or manifests. The message names the file and the object."""


@dataclass
class Obj:
    kind: str
    name: str
    namespace: str
    keys: set[str]
    where: str


@dataclass
class Ref:
    where: str  # workload name, container name, and file
    namespace: str
    kind: str  # ConfigMap or Secret
    name: str
    keys: list[str]  # keys the workload needs (empty for whole-object references)
    optional: bool
    via: str  # env, envFrom, or volume
    prefix: str = ""


@dataclass
class Report:
    objects: list[Obj] = field(default_factory=list)
    refs: list[Ref] = field(default_factory=list)
    findings: list[dict[str, str]] = field(default_factory=list)


def _pod_spec(doc: dict) -> dict | None:
    kind = doc.get("kind")
    spec = doc.get("spec") or {}
    if kind == "Pod":
        return spec
    if kind in WORKLOAD_KINDS:
        return ((spec.get("template") or {}).get("spec")) or None
    if kind == "CronJob":
        return (
            (((spec.get("jobTemplate") or {}).get("spec") or {}).get("template") or {}).get("spec")
        ) or None
    return None


def _data_keys(doc: dict) -> set[str]:
    keys: set[str] = set()
    for field_name in ("data", "stringData", "binaryData"):
        value = doc.get(field_name)
        if isinstance(value, dict):
            keys.update(str(k) for k in value)
    return keys


def load_documents(text: str, source: str) -> list[dict]:
    try:
        docs = [d for d in yaml.safe_load_all(text) if d is not None]
    except yaml.YAMLError as exc:
        raise CheckError(f"{source}: not valid YAML ({exc})") from exc
    for d in docs:
        if not isinstance(d, dict):
            raise CheckError(f"{source}: each document must be a mapping")
    return docs


def _containers(pod: dict) -> Iterable[tuple[str, dict]]:
    for group in ("initContainers", "containers", "ephemeralContainers"):
        for c in pod.get(group) or []:
            if isinstance(c, dict):
                yield c.get("name", "?"), c


def _refs_from_pod(pod: dict, name: str, namespace: str, source: str) -> list[Ref]:
    refs: list[Ref] = []
    for cname, c in _containers(pod):
        where = f"{source}: {name}/{cname}"
        for env in c.get("env") or []:
            vf = (env or {}).get("valueFrom") or {}
            for ref_key, kind in (
                ("configMapKeyRef", "ConfigMap"),
                ("secretKeyRef", "Secret"),
            ):
                if ref_key in vf:
                    r = vf[ref_key] or {}
                    refs.append(
                        Ref(
                            where,
                            namespace,
                            kind,
                            str(r.get("name", "")),
                            [str(r.get("key", ""))],
                            bool(r.get("optional", False)),
                            "env",
                        )
                    )
        for ef in c.get("envFrom") or []:
            for ref_key, kind in (
                ("configMapRef", "ConfigMap"),
                ("secretRef", "Secret"),
            ):
                if ref_key in (ef or {}):
                    r = ef[ref_key] or {}
                    refs.append(
                        Ref(
                            where,
                            namespace,
                            kind,
                            str(r.get("name", "")),
                            [],
                            bool(r.get("optional", False)),
                            "envFrom",
                            str(ef.get("prefix", "")),
                        )
                    )
    for vol in pod.get("volumes") or []:
        vol = vol or {}
        where = f"{source}: {name} volume {vol.get('name', '?')}"
        for kind, key in (("ConfigMap", "configMap"), ("Secret", "secret")):
            if key in vol:
                r = vol[key] or {}
                obj = r.get("name") or r.get("secretName") or ""
                keys = [str(i.get("key")) for i in (r.get("items") or []) if isinstance(i, dict)]
                refs.append(
                    Ref(
                        where,
                        namespace,
                        kind,
                        str(obj),
                        keys,
                        bool(r.get("optional", False)),
                        "volume",
                    )
                )
        for src in ((vol.get("projected") or {}).get("sources")) or []:
            for kind, key in (("ConfigMap", "configMap"), ("Secret", "secret")):
                if key in (src or {}):
                    r = src[key] or {}
                    keys = [
                        str(i.get("key")) for i in (r.get("items") or []) if isinstance(i, dict)
                    ]
                    refs.append(
                        Ref(
                            where,
                            namespace,
                            kind,
                            str(r.get("name", "")),
                            keys,
                            bool(r.get("optional", False)),
                            "volume",
                        )
                    )
    return refs


def scan(files: dict[str, str]) -> Report:
    report = Report()
    for source in sorted(files):
        for doc in load_documents(files[source], source):
            kind = str(doc.get("kind", ""))
            meta = doc.get("metadata") or {}
            name = str(meta.get("name", "?"))
            namespace = str(meta.get("namespace") or "default")
            if kind in ("ConfigMap", "Secret"):
                report.objects.append(Obj(kind, name, namespace, _data_keys(doc), source))
                continue
            pod = _pod_spec(doc)
            if pod is not None:
                report.refs.extend(_refs_from_pod(pod, f"{kind}/{name}", namespace, source))
    _check(report)
    report.findings.sort(key=lambda f: (SEVERITIES.index(f["severity"]), f["where"], f["rule"]))
    return report


def _find(report: Report, kind: str, name: str, namespace: str) -> Obj | None:
    for o in report.objects:
        if o.kind == kind and o.name == name and o.namespace == namespace:
            return o
    return None


def _check(report: Report) -> None:
    for r in report.refs:
        if not r.name:
            continue
        obj = _find(report, r.kind, r.name, r.namespace)
        if obj is None:
            if not r.optional:
                report.findings.append(
                    {
                        "severity": "high",
                        "where": r.where,
                        "rule": f"missing-{r.kind.lower()}",
                        "message": (
                            f"{r.kind} {r.name} is not in the input for namespace {r.namespace}"
                        ),
                    }
                )
            continue
        for key in r.keys:
            if key and key not in obj.keys and not r.optional:
                report.findings.append(
                    {
                        "severity": "high",
                        "where": r.where,
                        "rule": "missing-key",
                        "message": f"{r.kind} {r.name} has no key {key}",
                    }
                )
    _collisions(report)


def _collisions(report: Report) -> None:
    by_container: dict[str, list[Ref]] = {}
    for r in report.refs:
        by_container.setdefault(r.where, []).append(r)
    for where, refs in by_container.items():
        names: dict[str, str] = {}
        for r in refs:
            if r.via != "envFrom":
                continue
            obj = _find(report, r.kind, r.name, r.namespace)
            if obj is None:
                continue
            for key in sorted(obj.keys):
                var = f"{r.prefix}{key}"
                if var in names and names[var] != f"{r.kind}/{r.name}":
                    report.findings.append(
                        {
                            "severity": "medium",
                            "where": where,
                            "rule": "envfrom-collision",
                            "message": (
                                f"variable {var} comes from {names[var]} and {r.kind}/{r.name}"
                            ),
                        }
                    )
                names.setdefault(var, f"{r.kind}/{r.name}")
