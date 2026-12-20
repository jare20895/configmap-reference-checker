"""Check that ConfigMap and Secret references in Kubernetes manifests resolve, and find envFrom
collisions."""

from .core import CheckError, Report, scan
from .report import render_markdown

__all__ = ["CheckError", "Report", "render_markdown", "scan"]
__version__ = "0.1.0"
