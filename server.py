from __future__ import annotations

import asyncio
import os
from typing import Any

from mcp_use.server import Context, MCPServer

from template_formatter.core import (
    extract_docx as extract_docx_impl,
    format_docx_with_template as format_docx_with_template_impl,
    health_check as health_check_impl,
    render_docx_from_spec as render_docx_from_spec_impl,
)


server = MCPServer(
    name="template-formatter",
    version="0.1.0",
    instructions=(
        "Formats rough DOCX drafts using a reference template. The full formatter "
        "extracts both documents, uses MCP sampling for structure mapping when the "
        "client supports it, and renders a final DOCX."
    ),
)


@server.tool()
def health_check() -> dict[str, Any]:
    """Check whether the formatter runtime, Python scripts, and Node renderer are available."""
    return health_check_impl()


@server.tool()
def extract_docx(
    docx_path: str | None = None,
    docx_base64: str | None = None,
    output_dir: str | None = None,
    filename: str = "input.docx",
) -> dict[str, Any]:
    """Extract ordered text and image blocks from a DOCX file path or base64 payload."""
    return extract_docx_impl(
        docx_path=docx_path,
        docx_base64=docx_base64,
        output_dir=output_dir,
        filename=filename,
    )


@server.tool()
def render_docx_from_spec(
    spec: dict[str, Any] | None = None,
    spec_path: str | None = None,
    output_docx_path: str | None = None,
    media_dir: str | None = None,
) -> dict[str, Any]:
    """Render a formatter JSON spec into a DOCX and return the file as base64."""
    return render_docx_from_spec_impl(
        spec=spec,
        spec_path=spec_path,
        output_docx_path=output_docx_path,
        media_dir=media_dir,
    )


@server.tool()
async def format_docx_with_template(
    template_docx_path: str | None = None,
    draft_docx_path: str | None = None,
    template_docx_base64: str | None = None,
    draft_docx_base64: str | None = None,
    output_name: str = "formatted.docx",
    metadata: dict[str, str] | None = None,
    use_sampling: bool = True,
    ctx: Context | None = None,
) -> dict[str, Any]:
    """Format a rough draft DOCX to match a reference template and return the generated DOCX as base64."""
    return await format_docx_with_template_impl(
        template_docx_path=template_docx_path,
        draft_docx_path=draft_docx_path,
        template_docx_base64=template_docx_base64,
        draft_docx_base64=draft_docx_base64,
        output_name=output_name,
        metadata=metadata,
        use_sampling=use_sampling,
        ctx=ctx,
    )


def main() -> None:
    port = int(os.environ.get("PORT", "8000"))
    debug = os.environ.get("DEBUG", "1").lower() in {"1", "true", "yes"}
    server.run(
        transport="streamable-http",
        host="0.0.0.0",
        port=port,
        reload=False,
        debug=debug,
    )


if __name__ == "__main__":
    main()
