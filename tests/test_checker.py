import contextlib
import io
from pathlib import Path

import pytest

from configmap_reference_checker import CheckError, scan
from configmap_reference_checker.cli import main

ROOT = Path(__file__).resolve().parent.parent
EX = ROOT / "examples"


def rules(files):
    return {(f["rule"], f["where"].split(": ", 1)[1]) for f in scan(files).findings}


CM = """apiVersion: v1
kind: ConfigMap
metadata: {name: cfg, namespace: ns}
data: {A: "1", B: "2"}
"""


def pod_with_env(extra_env="", namespace="ns", optional="false"):
    return f"""apiVersion: v1
kind: Pod
metadata: {{name: p, namespace: {namespace}}}
spec:
  containers:
    - name: c
      image: x:1
      env:
        - name: X
          valueFrom:
            configMapKeyRef: {{name: cfg, key: C, optional: {optional}}}
"""


def test_a_missing_key_is_high_unless_optional():
    assert ("missing-key", "Pod/p/c") in rules({"a.yaml": CM + "---\n" + pod_with_env()})
    assert rules({"a.yaml": CM + "---\n" + pod_with_env(optional="true")}) == set()


def test_a_missing_object_is_reported_in_its_own_namespace_only():
    findings = scan({"a.yaml": CM + "---\n" + pod_with_env(namespace="other")}).findings
    assert [f["rule"] for f in findings] == ["missing-configmap"]


def test_a_secret_key_is_checked_by_name_and_values_are_never_printed():
    secret = """apiVersion: v1
kind: Secret
metadata: {name: s, namespace: ns}
stringData: {TOKEN: SYNTH-do-not-print-this}
"""
    pod = """apiVersion: v1
kind: Pod
metadata: {name: p, namespace: ns}
spec:
  containers:
    - name: c
      image: x:1
      envFrom:
        - secretRef: {name: s}
"""
    report = scan({"s.yaml": secret, "p.yaml": pod})
    assert report.findings == []
    from configmap_reference_checker import render_markdown

    assert "SYNTH-do-not-print-this" not in render_markdown(report)


def test_projected_items_are_checked_against_the_object():
    cm = CM
    pod = """apiVersion: v1
kind: Pod
metadata: {name: p, namespace: ns}
spec:
  containers: [{name: c, image: x:1}]
  volumes:
    - name: v
      projected:
        sources:
          - configMap: {name: cfg, items: [{key: A, path: a}, {key: Z, path: z}]}
"""
    assert ("missing-key", "Pod/p volume v") in rules({"c.yaml": cm, "p.yaml": pod})


def test_cronjob_pod_templates_are_found():
    cron = """apiVersion: batch/v1
kind: CronJob
metadata: {name: j, namespace: ns}
spec:
  schedule: "* * * * *"
  jobTemplate:
    spec:
      template:
        spec:
          containers:
            - name: c
              image: x:1
              envFrom: [{configMapRef: {name: gone}}]
"""
    assert [f["rule"] for f in scan({"j.yaml": cron}).findings] == ["missing-configmap"]


def test_envfrom_collisions_respect_prefixes():
    cm2 = CM.replace("name: cfg", "name: cfg2")
    pod = """apiVersion: v1
kind: Pod
metadata: {name: p, namespace: ns}
spec:
  containers:
    - name: c
      image: x:1
      envFrom:
        - configMapRef: {name: cfg}
        - configMapRef: {name: cfg2}
"""
    report = scan({"c.yaml": CM + "---\n" + cm2 + "---\n" + pod})
    variables = sorted(f["message"].split()[1] for f in report.findings)
    assert variables == ["A", "B"]  # both ConfigMaps define A and B
    prefixed = pod.replace(
        "- configMapRef: {name: cfg2}",
        "- prefix: OTHER_\n          configMapRef: {name: cfg2}",
    )
    assert scan({"c.yaml": CM + "---\n" + cm2 + "---\n" + prefixed}).findings == []


def test_invalid_yaml_and_non_mapping_documents_are_refused():
    with pytest.raises(CheckError, match="not valid YAML"):
        scan({"bad.yaml": "kind: [\n"})
    with pytest.raises(CheckError, match="each document must be a mapping"):
        scan({"bad.yaml": "- a\n- b\n"})


def run_cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main([str(a) for a in argv])
    return code, out.getvalue(), err.getvalue()


def test_folder_golden_covers_both_fixtures():
    code, out, _ = run_cli(EX)
    assert code == 1
    assert out == (EX / "expected-report.md").read_text(encoding="utf-8")


def test_a_missing_path_exits_two():
    code, _, err = run_cli(EX / "nope.yaml")
    assert code == 2
    assert "no such file or folder" in err
