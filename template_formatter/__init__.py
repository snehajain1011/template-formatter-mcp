"""Template Formatter MCP package."""

from .core import (
    extract_docx,
    format_docx_with_template,
    health_check,
    render_docx_from_spec,
)

__all__ = [
    "extract_docx",
    "format_docx_with_template",
    "health_check",
    "render_docx_from_spec",
]
