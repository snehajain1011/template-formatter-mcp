from __future__ import annotations

import asyncio
import zipfile
from pathlib import Path

from docx import Document

from template_formatter.core import format_docx_with_template, health_check


def _make_template(path: Path) -> None:
    doc = Document()
    doc.add_paragraph("BHARATIYA VIDYA BHAVAN'S")
    doc.add_paragraph("SARDAR PATEL INSTITUTE OF TECHNOLOGY")
    doc.add_paragraph("Department of Computer Engineering")
    table = doc.add_table(rows=3, cols=2)
    table.cell(0, 0).text = "Name"
    table.cell(1, 0).text = "UID no."
    table.cell(2, 0).text = "Experiment No."
    doc.add_paragraph("AIM:")
    doc.add_paragraph("PROBLEM STATEMENT:")
    doc.add_paragraph("RESULT:")
    doc.add_paragraph("CONCLUSION:")
    doc.save(path)


def _make_draft(path: Path) -> None:
    doc = Document()
    doc.add_paragraph("Task 1: Build an MCP app")
    doc.add_paragraph("Step 1: Install dependencies")
    doc.add_paragraph("pip install mcp-use")
    doc.add_paragraph("Step 2: Run the server")
    doc.add_paragraph("python server.py")
    doc.add_paragraph("The server exposes a streamable HTTP MCP endpoint.")
    doc.save(path)


def test_health_check() -> None:
    result = health_check()
    assert result["ok"] is True
    assert result["extract_script_exists"] is True
    assert result["render_script_exists"] is True


def test_full_formatter_heuristic(tmp_path: Path) -> None:
    template = tmp_path / "template.docx"
    draft = tmp_path / "draft.docx"
    _make_template(template)
    _make_draft(draft)

    result = asyncio.run(
        format_docx_with_template(
            template_docx_path=str(template),
            draft_docx_path=str(draft),
            output_name="out.docx",
            metadata={"Name": "Test User", "UID no.": "42", "Experiment No.": "1"},
            use_sampling=False,
        )
    )

    output = Path(result["output_docx_path"])
    assert output.exists()
    assert result["output_docx_base64"]
    assert result["draft_summary"]["text_block_count"] >= 4
    assert zipfile.is_zipfile(output)
