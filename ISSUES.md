# mcp-use / Manufact Cloud — Issues & Rough Edges

Log of unexpected behavior, missing docs, error messages, and friction
encountered while deploying `template-formatter-mcp` against the mcp-use
framework (forked locally at `C:\dev\mcp-use`).

For each item: short title, severity (blocker / major / minor / docs), evidence
(file path + line ref to the upstream repo where relevant), and a proposed fix
to use when opening the upstream issue/PR.

---

## 1. Single-runtime assumption breaks polyglot MCP servers

- **Severity:** major (effectively a blocker for this project as-shipped)
- **Where:**
  `C:\dev\mcp-use\libraries\typescript\packages\cli\src\commands\deploy.ts`
  - `detectRuntime()` (line ~247): picks `"python"` if any of
    `requirements.txt`, `pyproject.toml`, `setup.py` exist, otherwise `"node"`.
  - `runtime: "node" | "python"` (line ~187): the only accepted runtime values.
  - `detectBuildCommand()` / `detectStartCommand()` (lines ~225–245): both read
    only `package.json` scripts. There is no Python-aware default
    (`pip install -r requirements.txt` or `python server.py`).
- **What broke:** `template-formatter-mcp` is Python (FastMCP-style server)
  *and* Node (the renderer at `skills/template-formatter/scripts/render_doc.js`
  uses the `docx` npm package and is invoked via `subprocess.run(["node", …])`
  in `template_formatter/core.py`). With `requirements.txt` present, deploy
  picks `runtime=python`, and the Python base image is very unlikely to ship
  with Node + the `docx` npm package installed.
- **What the user sees:** `health_check` returns `node` version as empty /
  raises `Command not found while running 'node'`. `format_docx_with_template`
  also fails at render time.
- **Proposed upstream fix:** either
  - support a `runtime: "polyglot"` / `docker` mode that respects a
    user-provided `Dockerfile`, OR
  - document explicitly that the managed Python base image does not include
    Node, and surface a warning during `deploy` if it sees both
    `requirements.txt` AND a `package.json` with non-dev dependencies.
- **Docs gap:** the cloud README/CLI README never describes what's installed
  in the Python base image (apt packages, Node, system libs, etc.).

## 2. `isMcpProject()` only inspects `package.json`

- **Severity:** minor (UX papercut)
- **Where:** `deploy.ts` line ~199, `isMcpProject()` checks only
  `package.json` for `mcp-use` / `@modelcontextprotocol/sdk`.
- **What broke:** Python projects (where `mcp-use` is in `requirements.txt`
  or `pyproject.toml`) trigger
  > ⚠️  This doesn't look like an MCP server project.
  > Continue anyway? (y/n):
- **Proposed fix:** when `detectRuntime() === "python"`, additionally scan
  `requirements.txt` / `pyproject.toml` for `mcp-use` / `mcp` packages before
  warning.

## 3. No `mcp-use.config.json` or similar project-level deploy manifest

- **Severity:** docs / DX
- **Observation:** the CLI's `deploy` flow drives everything through CLI
  flags + auto-detection + a post-deploy `.mcp-use/project.json` link file.
  There is no committed manifest that records "this project deploys with
  runtime=python, port=8000, build-cmd=…, start-cmd=…". That means
  collaborators and CI can't reproduce a deploy without re-supplying flags
  every time, and the npm script approach (we use `mcp:deploy` in
  `package.json`) is the only durable record.
- **Proposed fix:** read a `mcp-use.json` / `[tool.mcp-use]` block from
  `pyproject.toml` for default `port`, `runtime`, `build`, `start`, `region`,
  etc., so `mcp-use deploy` becomes a no-arg command for committed configs.

## 4. Default `--port 3000` conflicts with Python convention

- **Severity:** minor
- **Where:** `deploy.ts` line ~1197 sets `port = options.port || 3000`.
- **What broke:** the Python `MCPServer` docs and our `server.py` default to
  port `8000`. Without `--port 8000`, the deployed container exposes 3000
  while the server listens on 8000 → 502 from the proxy.
- **Mitigation:** Manufact passes `PORT` env to the container, and our
  `server.py` already reads `os.environ.get("PORT", "8000")`. So the actual
  bind aligns with whatever Manufact opens. The friction is purely the
  surface: the CLI's `--port` flag's role (proxy-side vs server-side) is not
  documented.
- **Proposed fix:** docs note + CLI hint: "this is the public port the
  platform exposes; `PORT` env is forwarded to your process."

## 5. Inspector / `/openmcp.json` only enabled when `debug=True`

- **Severity:** docs
- **Where:** `mcp_use.server.MCPServer.run(debug=...)` in
  `C:\dev\mcp-use\libraries\python\mcp_use\server\server.py` — debug routes
  (`/inspector`, `/openmcp.json`, `/docs`) are gated on debug mode.
- **Observation:** Manufact's deploy dashboard prints an Inspector URL
  (`https://inspector.manufact.com/inspector?autoConnect=…`) after a
  successful deploy, but the inspector landing page needs the upstream server
  to expose `/openmcp.json` to discover tools. If the user ships `debug=False`
  in production, the inspector experience silently degrades.
- **Proposed fix:** either expose `/openmcp.json` unconditionally (it's
  effectively MCP metadata, not a debug surface), or call this out loudly
  in the deploy success message.

## 6. `host="0.0.0.0"` + DNS rebinding rule is non-obvious

- **Severity:** docs (already documented in `docs/python/server/running.mdx`
  but easy to miss)
- **Observation:** the docs explain that `host="0.0.0.0"` (default) disables
  DNS rebinding protection, which is the correct behavior behind a Manufact
  proxy. Worth pinning in the `Deploy` section of every server template's
  README, not only in `running.mdx`.

## 7. Codex-generated README claims a CLI flag set that doesn't match
    `@mcp-use/cli` v3.2

- **Severity:** minor (project-side, but framework can help)
- **Where:** our `README.md` lines 50–55:
  ```
  npx @mcp-use/cli login
  npx @mcp-use/cli deploy --runtime python --name template-formatter --port 8000
  ```
- **What the CLI actually accepts** (per `deploy.ts`):
  `--name`, `--port`, `--runtime`, `--open`, `--new`, `--env`, `--env-file`,
  `--root-dir`, `--org`, `--yes`, `--region`, `--build-command`,
  `--start-command`. The flags above all exist — but `--build-command` and
  `--start-command` are exactly what we need for Python and they aren't in
  the README the model emitted.
- **Proposed fix on framework side:** add a "Deploy a Python server" section
  to the docs with the canonical command:
  ```
  mcp-use deploy --runtime python \
    --build-command "pip install -r requirements.txt" \
    --start-command "python server.py" \
    --port 8000
  ```

## 8. `MCPServer.tool()` accepts `dict[str, Any]` returns without warning

- **Severity:** minor (informational)
- **Where:** our `server.py` returns `dict[str, Any]` from every tool.
- **Observation:** mcp-use serializes this to a JSON content block. For an
  MCP App that wants a typed widget, you instead need `pydantic.BaseModel`
  return types to get a `structuredContent` block. The framework happily
  accepts both shapes but doesn't surface which one a given client expects.
  Tools that produce base64-encoded DOCX (`output_docx_base64`) can be very
  large — a `Content` block with `mimeType: "application/...docx"` would be a
  more idiomatic return.
- **Proposed fix:** doc page that maps "return type → MCP content type"
  and warns about embedding huge base64 blobs in tool results.

## 9. `@mcp-use/cli` v3.2.0 crashes on startup due to vite ESM/CJS clash

- **Severity:** **blocker** for the CLI flow on Node < 20.19 / < 22.12 — every
  command (`--version`, `login`, `deploy`) fails immediately.
- **Where:**
  `node_modules/@mcp-use/cli/dist/index.cjs:1150`
  ```
  var import_vite_plugin_singlefile = require("vite-plugin-singlefile");
  ```
  is at top-level of the CJS bundle. `vite-plugin-singlefile@2.3.x` is CJS and
  does `require("vite")`. `vite@^8.0.5` (a dep of the CLI itself) is ESM-only.
  Result, even for `npx @mcp-use/cli --version`:
  ```
  Error [ERR_REQUIRE_ESM]: require() of ES Module …/vite/dist/node/index.js
  from …/vite-plugin-singlefile/dist/cjs/index.js not supported.
  ```
  Reproduced with both `latest` (3.2.0) and `canary` (3.2.1-canary.4).
- **Two upstream bugs:**
  1. The build-only dep `vite-plugin-singlefile` is imported eagerly at the
     top of the compiled CLI. It should be lazy-imported only inside the
     `build` / `dev` commands so `login`, `deploy`, `whoami`, and `--version`
     don't depend on the widget toolchain at all.
  2. The package's `engines.node` field is missing or weak. The first
     transitive failure is actually:
     ```
     npm warn EBADENGINE package: 'rolldown@1.0.1',
       required: { node: '^20.19.0 || >=22.12.0' }, current: 'v20.18.0'
     ```
     i.e. Node 20.18 is silently unsupported, but the CLI's `package.json`
     doesn't declare this so users hit an opaque ESM error instead of a clear
     "upgrade Node" message.
- **Proposed fix on framework side:**
  - Move `vite-plugin-singlefile` (and any other `vite*` deps) into a lazy
    `import()` inside `build`/`dev` only.
  - Add `engines.node: "^20.19.0 || >=22.12.0"` to `@mcp-use/cli`'s
    `package.json` so npm/npx warns up-front.
  - Pin `vite-plugin-singlefile` to a version that ships ESM, or fork to use
    `await import("vite")`.
- **User-side workarounds we tried:**
  - `NODE_OPTIONS="--experimental-require-module"` on Node 20.18 → still
    crashes, deeper in `node:internal/validators`. Not a stable workaround.
  - `npx @mcp-use/cli@canary` → same crash.
  - Path forward for this deploy: either upgrade local Node to ≥ 20.19.0 /
    ≥ 22.12.0, or skip the CLI and use the GitHub-connected web dashboard
    (https://manufact.com/cloud) which deploys on push without invoking the
    local CLI.

## 10. Manufact's auto-buildpack picks Node when `package.json` is present,
    ignoring `requirements.txt` even when the project is Python-primary

- **Severity:** major (silent / surprising default)
- **Evidence:** first Manufact dashboard deploy of this repo, 2026-05-17.
  Build base image was `mirror.gcr.io/library/node:22-alpine`, and the
  auto-generated build script ran `npm install` then `npm start`. No Python
  toolchain was provisioned, despite `requirements.txt` existing at the root.
- **Note:** the `@mcp-use/cli`'s `detectRuntime()` returns `python` for the
  same project (it checks Python files first). So the dashboard's
  auto-buildpack and the CLI's auto-detect disagree, and there's no
  documented way to make them line up.
- **Proposed fix on framework side:**
  - Document explicitly which runtime gets picked when both `package.json`
    and `requirements.txt`/`pyproject.toml` are present.
  - Expose a runtime override in the dashboard "create server" form (or
    surface it during the GitHub connect step).
  - Long term: support a committed `mcp-use.json` manifest (see #3) that
    pins `runtime`, `buildCommand`, `startCommand`, `port`.

## 11. Build fails when `package.json` lists a platform-pinned native dep
    as a direct dep — npm error is opaque to the user

- **Severity:** minor (and partly a Codex/scaffolder issue, not strictly
  mcp-use's bug — but it surfaces during an `mcp-use` deploy so it belongs
  in the upstream issues list)
- **Evidence:** same deploy as #10. The Codex-generated `package.json` had:
  ```json
  "devDependencies": {
    "@mcp-use/cli": "^3.2.0",
    "@rolldown/binding-win32-x64-msvc": "^1.0.1"
  }
  ```
  `@rolldown/binding-win32-x64-msvc` is a Windows-only native binding that
  rolldown's own `package.json` lists under `optionalDependencies`. When
  Codex installed `@mcp-use/cli` on Windows it captured this binding into
  the user's `package.json` as a direct dep. On `npm install` in
  `node:22-alpine` the build failed with:
  ```
  npm error code EBADPLATFORM
  npm error notsup Unsupported platform for @rolldown/binding-win32-x64-msvc@1.0.1:
    wanted {"os":"win32","cpu":"x64"} (current: {"os":"linux","cpu":"x64"})
  ```
- **Why this hit us:** see issue #9 — `@mcp-use/cli` depends transitively on
  rolldown via vite/tsup. Scaffolders that aren't careful will pin the host
  platform's native binding into the project's lockfile or package.json.
- **Proposed fix on framework side:**
  - `@mcp-use/cli` should not encourage being installed as a project
    `devDependency`; it's a global tool. The docs and `create-mcp-use-app`
    template should run it via `npx @mcp-use/cli@latest …` from a `scripts`
    block, not list it as a devDep.
  - Or: ship `@mcp-use/cli` with its native deps bundled (`bun build` /
    `pkg`) so the consumer never has rolldown/vite in their tree.
  - The CLI should also detect this exact failure mode during `deploy`
    pre-flight and warn the user.
- **Fix in this repo:** removed `@rolldown/binding-win32-x64-msvc` from
  `devDependencies` and deleted `package-lock.json` so Manufact's Linux
  `npm install` regenerates it cleanly.

---

## Deploy attempt log

### Attempt 1 — 2026-05-17 (Manufact dashboard, auto-buildpack)

- Outcome: **build failed** at `npm install` step.
- Root cause: issue #11 (Windows-only native dep in `package.json`).
- Surprise: issue #10 — runtime auto-detected as Node, not Python.
- Fix applied locally: removed Windows-pinned dep, deleted lockfile,
  re-pushed.
- Next anticipated failure: even with `npm install` succeeding, the
  Node base image has no Python interpreter, so `npm start`
  (which is `python server.py` per our `package.json`) will fail with
  `python: not found`. See #1 (single-runtime assumption) — we now have
  a concrete confirmation that Manufact's managed builders are
  single-runtime by default.

### Attempt 2 prep — 2026-05-17

- Added a polyglot `Dockerfile` at the repo root (`python:3.12-slim` +
  Node 20 from NodeSource + `pip install requirements.txt` +
  `npm install --omit=dev` + `CMD python server.py`) and a `.dockerignore`.

### Attempt 2 — 2026-05-17 (Manufact dashboard, auto-buildpack with
  custom Build command, root-level `Dockerfile` present)

- Outcome: **build failed**.
- The build log shows `[stage-1 1/5] FROM mirror.gcr.io/library/node:22-alpine`
  again, same 5-stage pattern as Attempt 1. The committed `Dockerfile`
  (which is `FROM python:3.12-slim` + NodeSource setup) was **never used**.
- Step 4/5 (`npm install`) now passes — the Windows-pinned dep fix from
  commit `d9af4e1` is good.
- Step 5/5 ran the dashboard-set Build command:
  ```
  Running: pip install -r requirements.txt && npm install
  /bin/sh: pip: not found
  ```
  i.e. Manufact ran the user-supplied build command **inside the
  auto-detected Node alpine base image**, which has no Python.
- Confirms issue #1 (single-runtime assumption) is enforced at the
  build-pipeline level, and also surfaces issue #12 below.

## 12. Manufact's auto-buildpack ignores a root-level `Dockerfile`

- **Severity:** **major** — for any non-trivial server with system deps,
  this is a hard blocker.
- **Evidence:** Attempt 2 above. `Dockerfile` and `.dockerignore` are at
  the repo root on `main` (commit `641c911`), yet the build output shows
  Manufact's own auto-generated 5-stage Dockerfile with `node:22-alpine`
  base. No mention of our `Dockerfile` anywhere in the build log; no
  warning that it was found-and-ignored.
- **Where:** Manufact's build pipeline (closed-source). The
  `@mcp-use/cli/src/commands/deploy.ts` accepts only `runtime: "node" |
  "python"` and there is no `dockerfile` flag. The web dashboard's
  Build/Start command fields don't expose a "Use Dockerfile" toggle
  either (verified visually as of 2026-05-17).
- **What users expect:** Industry convention (Railway, Fly.io, Render,
  Vercel, etc.) is "if a `Dockerfile` exists at the repo root, use it
  for the build." Silently overriding with an internal buildpack is
  surprising. Polyglot apps and apps needing system-level deps
  (libcairo, ffmpeg, headless chromium, …) cannot be deployed at all
  without this.
- **Proposed fix on framework side:**
  - Respect root-level `Dockerfile` by default. Or:
  - Surface a clear toggle in the dashboard ("Build mode: Buildpack |
    Dockerfile") and add a `--dockerfile` / `--build-mode=dockerfile`
    flag to `mcp-use deploy`. Or at minimum:
  - Emit a warning during build when a `Dockerfile` is detected but
    being ignored — `info: Dockerfile detected at repo root but
    Manufact deploys use the auto-buildpack; remove it to silence this
    warning, or contact support to opt into Dockerfile mode.`
- **Docs gap:** the public docs do not mention whether `Dockerfile`s
  are supported. `@mcp-use/cli/CLAUDE.md`, `libraries/typescript/packages/cli/README.md`,
  and `docs/python/server/running.mdx` are all silent on this.
