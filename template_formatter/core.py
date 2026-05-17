from __future__ import annotations

import base64
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path
from typing import Any

try:
    from mcp.types import SamplingMessage, TextContent
except Exception:  # pragma: no cover - import shape depends on installed SDK
    SamplingMessage = None  # type: ignore
    TextContent = None  # type: ignore


ROOT = Path(__file__).resolve().parents[1]
SKILL_DIR = ROOT / "skills" / "template-formatter"
EXTRACT_SCRIPT = SKILL_DIR / "scripts" / "extract_doc.py"
RENDER_SCRIPT = SKILL_DIR / "scripts" / "render_doc.js"
SPEC_REFERENCE = SKILL_DIR / "reference" / "spec.md"
WORK_DIR = ROOT / "work"


def health_check() -> dict[str, Any]:
    """Return runtime health details for the formatter MCP server."""
    return {
        "ok": True,
        "python": sys.version.split()[0],
        "node": _run(["node", "--version"]).stdout.strip(),
        "extract_script": str(EXTRACT_SCRIPT),
        "extract_script_exists": EXTRACT_SCRIPT.exists(),
        "render_script": str(RENDER_SCRIPT),
        "render_script_exists": RENDER_SCRIPT.exists(),
        "spec_reference": str(SPEC_REFERENCE),
        "spec_reference_exists": SPEC_REFERENCE.exists(),
    }


def extract_docx(
    docx_path: str | None = None,
    docx_base64: str | None = None,
    output_dir: str | None = None,
    filename: str = "input.docx",
) -> dict[str, Any]:
    """Extract ordered text/image blocks from a DOCX path or base64 payload."""
    work = Path(output_dir) if output_dir else _new_work_dir("extract")
    work.mkdir(parents=True, exist_ok=True)
    source = _resolve_docx_input(docx_path, docx_base64, work, filename)
    extracted_dir = work / "extracted"

    _run([sys.executable, str(EXTRACT_SCRIPT), str(source), str(extracted_dir)])
    blocks_path = extracted_dir / "blocks.json"
    blocks = _read_json(blocks_path)

    return {
        "blocks_json_path": str(blocks_path),
        "media_dir": str(extracted_dir / "media"),
        "source_docx_path": str(source),
        "image_count": blocks.get("image_count", 0),
        "text_block_count": blocks.get("text_block_count", 0),
        "blocks": blocks.get("blocks", []),
    }


def render_docx_from_spec(
    spec: dict[str, Any] | None = None,
    spec_path: str | None = None,
    output_docx_path: str | None = None,
    media_dir: str | None = None,
) -> dict[str, Any]:
    """Render a formatter JSON spec into a DOCX file."""
    work = _new_work_dir("render")
    if spec_path:
        spec_file = Path(spec_path)
    else:
        spec_file = work / "spec.json"
        spec_file.write_text(json.dumps(spec or {}, ensure_ascii=False, indent=2), encoding="utf-8")

    output_file = Path(output_docx_path) if output_docx_path else work / "output.docx"
    output_file.parent.mkdir(parents=True, exist_ok=True)

    command = ["node", str(RENDER_SCRIPT), str(spec_file), str(output_file)]
    if media_dir:
        command.append(media_dir)
    _run(command)
    _assert_docx(output_file)

    return {
        "output_docx_path": str(output_file),
        "output_docx_base64": _file_to_base64(output_file),
        "size_bytes": output_file.stat().st_size,
    }


async def format_docx_with_template(
    template_docx_path: str | None = None,
    draft_docx_path: str | None = None,
    template_docx_base64: str | None = None,
    draft_docx_base64: str | None = None,
    output_name: str = "formatted.docx",
    metadata: dict[str, str] | None = None,
    use_sampling: bool = True,
    ctx: Any | None = None,
) -> dict[str, Any]:
    """Run the full template formatter workflow and return the generated DOCX."""
    work = _new_work_dir("format")
    template_path = _resolve_docx_input(
        template_docx_path,
        template_docx_base64,
        work,
        "template.docx",
    )
    draft_path = _resolve_docx_input(
        draft_docx_path,
        draft_docx_base64,
        work,
        "draft.docx",
    )

    template = extract_docx(str(template_path), output_dir=str(work / "template"))
    draft = extract_docx(str(draft_path), output_dir=str(work / "draft"))

    warnings: list[str] = []
    spec: dict[str, Any] | None = None
    if use_sampling and ctx is not None:
        try:
            spec = await _sample_spec(template, draft, metadata or {}, ctx)
        except Exception as exc:
            warnings.append(f"Sampling failed; used heuristic formatter instead: {exc}")

    if spec is None:
        spec = _heuristic_spec(template, draft, metadata or {})
        warnings.append("Used heuristic formatter because no valid sampled spec was available.")

    spec_path = work / "spec.json"
    spec_path.write_text(json.dumps(spec, ensure_ascii=False, indent=2), encoding="utf-8")

    safe_output_name = re.sub(r"[^A-Za-z0-9_.-]+", "_", output_name).strip("._") or "formatted.docx"
    if not safe_output_name.lower().endswith(".docx"):
        safe_output_name += ".docx"
    output_path = work / safe_output_name
    rendered = render_docx_from_spec(
        spec_path=str(spec_path),
        output_docx_path=str(output_path),
        media_dir=draft["media_dir"],
    )

    return {
        **rendered,
        "spec": spec,
        "spec_path": str(spec_path),
        "work_dir": str(work),
        "template_summary": _summary(template),
        "draft_summary": _summary(draft),
        "warnings": warnings,
    }


async def _sample_spec(
    template: dict[str, Any],
    draft: dict[str, Any],
    metadata: dict[str, str],
    ctx: Any,
) -> dict[str, Any]:
    if SamplingMessage is None or TextContent is None:
        raise RuntimeError("mcp.types sampling classes are unavailable")

    reference = SPEC_REFERENCE.read_text(encoding="utf-8")
    prompt = f"""
You are converting a rough draft DOCX into the JSON spec consumed by render_doc.js.

Rules:
- Return only valid JSON, no markdown fence.
- The output must conform to this spec reference:
{reference}

Metadata to fill when matching labels:
{json.dumps(metadata, ensure_ascii=False)}

Template extracted blocks:
{json.dumps(_compact_blocks(template["blocks"]), ensure_ascii=False)}

Draft extracted blocks:
{json.dumps(_compact_blocks(draft["blocks"]), ensure_ascii=False)}

Important:
- Use the template's institutional/header style and labels where evident.
- Place each draft image immediately after the draft text it originally followed.
- Reference images by their existing filename from the draft extraction.
- Keep captions short and useful.
- Include RESULT and CONCLUSION rows when the draft implies them.
"""
    message = SamplingMessage(role="user", content=TextContent(type="text", text=prompt))
    response = await ctx.sample(messages=[message])
    text = response.content.text if isinstance(response.content, TextContent) else str(response.content)
    parsed = _extract_json_object(text)
    if not isinstance(parsed.get("blocks"), list):
        raise ValueError("sampled JSON did not include a top-level blocks array")
    return parsed


def _heuristic_spec(
    template: dict[str, Any],
    draft: dict[str, Any],
    metadata: dict[str, str],
) -> dict[str, Any]:
    template_texts = [b["text"] for b in template["blocks"] if b.get("type") == "text"]
    draft_blocks = draft["blocks"]
    draft_texts = [b["text"] for b in draft_blocks if b.get("type") == "text"]
    title_lines = _header_lines(template_texts)
    info_labels = _info_labels(template_texts)
    aim = _first_nonempty(
        metadata.get("AIM"),
        metadata.get("Aim"),
        f"To document and verify the procedure described in the draft using the provided reference template.",
    )

    blocks: list[dict[str, Any]] = [
        {"type": "centered", "text": line, "size_pt": 14 if i < 2 else 11, "bold": i < 2}
        for i, line in enumerate(title_lines)
    ]
    if blocks:
        blocks[-1]["space_after"] = 240

    if info_labels:
        blocks.append(
            {
                "type": "table",
                "label_col_width_dxa": 2400,
                "rows": [
                    {
                        "type": "lv",
                        "label": label,
                        "value": [{"type": "p", "text": metadata.get(label, "")}],
                    }
                    for label in info_labels
                ],
            }
        )
        blocks.append({"type": "spacer"})

    rows: list[dict[str, Any]] = [
        {"type": "lv", "label": "AIM:", "value": [{"type": "p", "text": aim}]},
        {
            "type": "lv",
            "label": "PROBLEM STATEMENT:",
            "value": [{"type": "p", "text": _problem_statement(draft_texts)}],
        },
        {
            "type": "lv",
            "label": "PROCEDURE / COMMANDS & OUTPUT:",
            "value": _draft_to_content_blocks(draft_blocks),
        },
        {
            "type": "lv",
            "label": "RESULT:",
            "value": [{"type": "p", "text": "The documented procedure was completed and the captured outputs were placed with their corresponding steps."}],
        },
        {
            "type": "lv",
            "label": "CONCLUSION:",
            "value": [{"type": "p", "text": "The exercise demonstrates the required workflow using the supplied draft evidence and preserves the visual structure of the reference template."}],
        },
    ]
    blocks.append({"type": "table", "label_col_width_dxa": 2600, "rows": rows})
    return {
        "page": {"size": "us-letter", "margins_inches": 0.75},
        "fonts": {"body": "Calibri", "header": "Times New Roman", "code": "Consolas"},
        "blocks": blocks,
    }


def _draft_to_content_blocks(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    result: list[dict[str, Any]] = []
    image_index = 1
    for block in blocks:
        if block.get("type") == "image":
            image_block = {
                "type": "image",
                "filename": block["filename"],
                "max_width_px": 430,
            }
            if block.get("width"):
                image_block["width"] = block["width"]
            if block.get("height"):
                image_block["height"] = block["height"]
            result.append(image_block)
            result.append({"type": "caption", "text": f"Screenshot {image_index}: captured output from the draft."})
            image_index += 1
            continue

        text = (block.get("text") or "").strip()
        if not text:
            continue
        if _looks_like_heading(text):
            result.append({"type": "code_comment", "text": f"# {text}"})
        elif _looks_like_code(text):
            for line in text.splitlines():
                result.append({"type": "code", "text": line})
        else:
            result.append({"type": "p", "text": text})
    return result or [{"type": "p", "text": "No draft content was extracted."}]


def _looks_like_heading(text: str) -> bool:
    upper = text.upper()
    return (
        len(text) < 90
        and (
            upper.startswith(("TASK", "STEP", "AIM", "PROGRAM", "RESULT", "CONCLUSION"))
            or text.endswith(":")
        )
    )


def _looks_like_code(text: str) -> bool:
    code_prefixes = ("$", ">", "sudo ", "python ", "pip ", "npm ", "node ", "git ", "cd ", "ls ", "mkdir ")
    return text.startswith(code_prefixes) or bool(re.search(r"\b(--?[A-Za-z0-9-]+|[A-Za-z0-9_.-]+\.(py|js|json|yaml|yml))\b", text))


def _header_lines(texts: list[str]) -> list[str]:
    lines = [t for t in texts[:8] if 3 <= len(t) <= 120]
    return lines[:4] or ["Template Formatter Report"]


def _info_labels(texts: list[str]) -> list[str]:
    common = ["Name", "UID no.", "Experiment No.", "Date", "Class", "Batch"]
    found = []
    for label in common:
        if any(label.lower().rstrip(".:") in t.lower() for t in texts[:40]):
            found.append(label)
    return found or ["Name", "UID no.", "Experiment No."]


def _problem_statement(texts: list[str]) -> str:
    useful = [t for t in texts if not _looks_like_heading(t) and len(t) > 25]
    if useful:
        return useful[0][:700]
    return "Format the supplied draft content according to the reference template and preserve the supporting screenshots."


def _compact_blocks(blocks: list[dict[str, Any]], max_text_chars: int = 1600) -> list[dict[str, Any]]:
    compact = []
    for block in blocks:
        if block.get("type") == "text":
            compact.append({"type": "text", "text": (block.get("text") or "")[:max_text_chars]})
        else:
            compact.append(block)
    return compact


def _summary(extraction: dict[str, Any]) -> dict[str, Any]:
    return {
        "text_block_count": extraction.get("text_block_count", 0),
        "image_count": extraction.get("image_count", 0),
        "blocks_json_path": extraction.get("blocks_json_path"),
        "media_dir": extraction.get("media_dir"),
    }


def _resolve_docx_input(
    docx_path: str | None,
    docx_base64: str | None,
    work: Path,
    filename: str,
) -> Path:
    if docx_path:
        path = Path(docx_path).expanduser().resolve()
        if not path.exists():
            raise FileNotFoundError(f"DOCX path does not exist: {path}")
        return path
    if docx_base64:
        path = work / filename
        path.write_bytes(base64.b64decode(docx_base64))
        return path
    raise ValueError("Provide either docx_path or docx_base64")


def _new_work_dir(prefix: str) -> Path:
    WORK_DIR.mkdir(exist_ok=True)
    path = WORK_DIR / f"{prefix}-{uuid.uuid4().hex[:12]}"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _run(command: list[str]) -> subprocess.CompletedProcess[str]:
    try:
        return subprocess.run(
            command,
            cwd=ROOT,
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise RuntimeError(f"Command not found while running {command[0]!r}: {exc}") from exc
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            f"Command failed: {' '.join(command)}\nSTDOUT:\n{exc.stdout}\nSTDERR:\n{exc.stderr}"
        ) from exc


def _read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _file_to_base64(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode("ascii")


def _assert_docx(path: Path) -> None:
    if not path.exists() or path.stat().st_size == 0:
        raise RuntimeError(f"Renderer did not create a DOCX at {path}")
    import zipfile

    if not zipfile.is_zipfile(path):
        raise RuntimeError(f"Rendered file is not a valid DOCX zip: {path}")


def _extract_json_object(text: str) -> dict[str, Any]:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start == -1 or end == -1 or end <= start:
            raise
        return json.loads(text[start : end + 1])


def _first_nonempty(*values: str | None) -> str:
    for value in values:
        if value:
            return value
    return ""
