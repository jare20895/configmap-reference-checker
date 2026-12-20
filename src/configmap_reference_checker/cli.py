"""Command-line entry point.

  configmap-refs MANIFEST.yaml [MANIFEST.yaml ...] [--out FILE]

Folders are read recursively for .yaml and .yml files. Exit 0 with no findings, 1 with findings, 2
for invalid input.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .core import CheckError, scan
from .report import render_markdown


def _files(paths: list[Path]) -> dict[str, str]:
    found: dict[str, str] = {}
    for p in paths:
        if p.is_dir():
            for f in sorted(p.rglob("*")):
                if f.is_file() and f.suffix in (".yaml", ".yml"):
                    found[f.relative_to(p).as_posix()] = f.read_text(encoding="utf-8")
        elif p.is_file():
            found[p.name] = p.read_text(encoding="utf-8")
        else:
            raise FileNotFoundError(str(p))
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="configmap-refs",
        description="Check that ConfigMap and Secret references in Kubernetes manifests resolve, "
        "and find envFrom collisions. Reads files only; never prints secret values.",
    )
    parser.add_argument("paths", type=Path, nargs="+", help="manifest files or folders")
    parser.add_argument("--out", type=Path, help="write the report here instead of stdout")
    args = parser.parse_args(argv)
    try:
        report = scan(_files(args.paths))
    except FileNotFoundError as exc:
        print(f"error: no such file or folder: {exc.args[0]}", file=sys.stderr)
        return 2
    except UnicodeDecodeError:
        print("error: a manifest is not UTF-8 text", file=sys.stderr)
        return 2
    except CheckError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    output = render_markdown(report)
    if args.out:
        args.out.write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)
    return 1 if report.findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
