# Template Formatter MCP

A Python `mcp-use` MCP server that turns rough `.docx` drafts into formatted
Word documents using a reference template.

The server wraps the existing Codex `template-formatter` skill:

- extracts ordered text and image blocks from template/draft DOCX files
- asks the MCP client LLM to map draft content into the formatter JSON spec
  through MCP sampling
- falls back to a deterministic heuristic spec when sampling is unavailable
- renders the final `.docx` with the vendored Node renderer

## Tools

- `health_check`: confirms Python, Node, and vendored scripts are available.
- `extract_docx`: extracts ordered text/image blocks from a DOCX path or base64
  payload.
- `render_docx_from_spec`: renders a DOCX from a formatter JSON spec.
- `format_docx_with_template`: full workflow: template + draft -> final DOCX.

## Local Setup

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
npm install
```

## Run Locally

```powershell
.\.venv\Scripts\python server.py
```

The server starts on `http://0.0.0.0:8000` by default:

- MCP endpoint: `/mcp`
- inspector in debug mode: `/inspector`
- metadata in debug mode: `/openmcp.json`

Set `PORT` and `DEBUG` if needed:

```powershell
$env:PORT="8001"
$env:DEBUG="1"
.\.venv\Scripts\python server.py
```

## Deploy To Manufact Cloud

```powershell
npx @mcp-use/cli login
npx @mcp-use/cli deploy --runtime python --name template-formatter --port 8000
```

The deployed MCP endpoint should be:

```text
https://<deployment>.deploy.mcp-use.com/mcp
```

## Full Formatter Input

`format_docx_with_template` accepts either local paths or base64 strings:

```json
{
  "template_docx_base64": "...",
  "draft_docx_base64": "...",
  "output_name": "formatted.docx",
  "metadata": {
    "Name": "Student Name",
    "UID no.": "12345",
    "Experiment No.": "7"
  }
}
```

It returns `output_docx_base64`, the generated spec, extraction summaries, and
warnings. Local path fields are included for local development only.
