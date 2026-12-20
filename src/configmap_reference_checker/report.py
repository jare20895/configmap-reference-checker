"""Render the reference check as Markdown. Only names and key names are printed, never secret
values."""

from __future__ import annotations

from .core import Report


def render_markdown(r: Report) -> str:
    unresolved = [f for f in r.findings]
    lines = [
        "# ConfigMap and Secret reference check",
        "",
        (
            f"Objects in the input: {len(r.objects)} (ConfigMaps and Secrets). "
            f"References checked: {len(r.refs)}. Findings: {len(unresolved)}."
        ),
        "",
        "## Findings",
        "",
    ]
    if unresolved:
        lines += ["| Severity | Where | Rule | Message |", "| --- | --- | --- | --- |"]
        lines += [
            f"| {f['severity']} | {f['where']} | {f['rule']} | {f['message']} |" for f in unresolved
        ]
    else:
        lines.append("No findings. Every required reference resolves.")
    lines += [
        "",
        "Secret values are never read or printed; only names and key names appear here.",
        "",
    ]
    return "\n".join(lines)
