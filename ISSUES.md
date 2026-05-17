# mcp-use / Manufact Cloud — Upstream Issue Report

Findings from attempting to deploy a Python-primary MCP server
(`template-formatter-mcp`, https://github.com/snehajain1011/template-formatter-mcp)
to Manufact Cloud via the mcp-use framework. Each item below is formatted to
drop directly into a GitHub issue against
[`mcp-use/mcp-use`](https://github.com/mcp-use/mcp-use).

**Reproduction repo:** https://github.com/snehajain1011/template-formatter-mcp
(branch `main`, HEAD `35e28cb` at time of filing).

**Common environment** (used unless an issue says otherwise):

- OS: Windows 11 Home Single Language 10.0.26200 (x64)
- Node: v20.18.0
- npm: 10.8.2
- Python: 3.13.9 (project requires >=3.11)
- mcp-use (Python): 1.7.0
- `@mcp-use/cli`: 3.2.0 (latest); also tested 3.2.1-canary.4
- mcp-use upstream fork HEAD: `0a5c118b` (2026-05-14)
- Manufact Cloud build infra: Depot (per build logs)
- Date: 2026-05-17

---

## Issue 1 — Manufact's auto-buildpack ignores a root-level `Dockerfile`

**Severity:** Critical
**Component:** Manufact Cloud build pipeline / `@mcp-use/cli` deploy

### Description

A `Dockerfile` committed to the root of a Manufact-deployed repository is
silently ignored. The auto-buildpack always generates its own internal
Dockerfile based on detected runtime, even when a project-author-provided
`Dockerfile` exists. There is no warning, no override flag in the CLI, and
no toggle in the dashboard (as of 2026-05-17). For any non-trivial MCP
server with system dependencies — polyglot apps, apps that need libcairo /
ffmpeg / chromium / image libs — Manufact deploys are blocked.

### Steps to Reproduce

1. Create a polyglot MCP server (Python entrypoint + Node subprocess, or
   any mix that needs a custom base image).
2. Commit a working `Dockerfile` at the repo root, e.g. `FROM python:3.12-slim`
   with apt/pip/npm installs and `CMD ["python", "server.py"]`.
3. Push to GitHub.
4. From the Manufact dashboard at https://manufact.com/cloud, connect the
   repo and click Deploy.
5. Watch the build log.

### Expected Behavior

Industry-standard PaaS behavior (Railway, Fly.io, Render, Vercel,
Cloud Run) when a root-level `Dockerfile` is present is **"use it as the
build spec."** Either Manufact should follow that convention, or it should
emit a clear log line on detection: `info: Dockerfile found at repo root
but Manufact uses an internal buildpack; remove the file or contact support
to opt into Dockerfile mode.`

### Actual Behavior

Build log shows the auto-buildpack's stages, with no reference to the
committed `Dockerfile`:

```
[stage-1 1/5] FROM mirror.gcr.io/library/node:22-alpine@sha256:968df39ae…
[stage-1 2/5] WORKDIR /app
[stage-1 3/5] COPY --from=source /src ./
[stage-1 4/5] RUN npm install
[stage-1 5/5] RUN pip install -r requirements.txt && npm install
/bin/sh: pip: not found
```

The committed `Dockerfile` is `FROM python:3.12-slim` — never used. No
warning was surfaced anywhere in the build log or dashboard about
"Dockerfile detected, ignored."

### Environment

(common environment above)

Repo state at time of failure: commit `641c911` on `main`, includes
[`Dockerfile`](https://github.com/snehajain1011/template-formatter-mcp/blob/main/Dockerfile)
and `.dockerignore` at repo root.

### Suggested Fix

In order of decreasing preference:

1. **Respect root-level `Dockerfile` by default** when present. Match the
   convention every other major PaaS uses.
2. Add a `--build-mode dockerfile` flag to
   [`@mcp-use/cli/src/commands/deploy.ts`](https://github.com/mcp-use/mcp-use/blob/main/libraries/typescript/packages/cli/src/commands/deploy.ts)
   and a corresponding "Build mode: Buildpack | Dockerfile" toggle in the
   dashboard's server-create form.
3. At minimum, **emit a warning** during build when a `Dockerfile` is
   present but the auto-buildpack is being used. Silent override is the
   worst-of-all-worlds.
4. **Document this in the cloud docs** (`docs/python/server/`,
   `libraries/typescript/packages/cli/README.md`). The string "Dockerfile"
   appears nowhere in the user-facing deploy docs as of the fork HEAD.

### Additional Context

- `@mcp-use/cli/src/commands/deploy.ts` `interface DeployOptions` only
  accepts `runtime: "node" | "python"`. There is no `dockerfile` or
  `buildMode` option.
- Manufact's underlying Depot service supports Dockerfile builds natively
  — this is a Manufact-layer policy decision, not a Depot limitation.
- The mcp-use project README touts Manufact deploy as a key value-add,
  so making the build pipeline open to polyglot apps would meaningfully
  expand the addressable surface.

---

## Issue 2 — `@mcp-use/cli` 3.2.0 crashes on every invocation (vite ESM/CJS)

**Severity:** Critical
**Component:** `@mcp-use/cli`

### Description

Every command in `@mcp-use/cli@3.2.0` — including `--version`, `login`,
`whoami`, `deploy` — crashes at module-load time on Node `<20.19.0` or
`<22.12.0`. The CLI eagerly `require()`s `vite-plugin-singlefile`
(CommonJS), which then `require()`s `vite@^8` (ESM-only), triggering
`ERR_REQUIRE_ESM`. Two underlying problems: (a) the CLI's `package.json`
does not declare its real Node version requirement via `engines.node`, so
users get an opaque ESM error instead of a clear "upgrade Node" message;
(b) `vite-plugin-singlefile` is a build-only dependency but is imported
at the top of the CLI bundle, so even commands that don't touch the
widget toolchain (`login`, `deploy`, `whoami`) inherit the failure.

### Steps to Reproduce

1. Install Node 20.18.0 (or any version `<20.19` / `<22.12`).
2. In a project directory: `npx @mcp-use/cli --version`
3. Observe crash.

Also reproduced with `npx @mcp-use/cli@canary` (3.2.1-canary.4) — same
failure path.

### Expected Behavior

Either: (a) the CLI works on the Node version it appears to support, or
(b) `npm`/`npx` emits a clear `engines.node` mismatch warning **before**
attempting to run, e.g.:

```
npm warn EBADENGINE Unsupported engine for @mcp-use/cli@3.2.0:
  required: { node: '^20.19.0 || >=22.12.0' }, current: 'v20.18.0'
```

### Actual Behavior

```
$ npx --yes @mcp-use/cli@latest --version
npm warn EBADENGINE
npm warn EBADENGINE   package: 'rolldown@1.0.1',
npm warn EBADENGINE   required: { node: '^20.19.0 || >=22.12.0' },
npm warn EBADENGINE   current: { node: 'v20.18.0', npm: '10.8.2' }
npm warn EBADENGINE }

…/node_modules/vite-plugin-singlefile/dist/cjs/index.js:9
const vite_1 = require("vite");
               ^

Error [ERR_REQUIRE_ESM]: require() of ES Module …/vite/dist/node/index.js
from …/vite-plugin-singlefile/dist/cjs/index.js not supported.
Instead change the require of …/vite/dist/node/index.js in
…/vite-plugin-singlefile/dist/cjs/index.js to a dynamic import() which is
available in all CommonJS modules.
    at Object.<anonymous> (…/vite-plugin-singlefile/dist/cjs/index.js:9:16)
{ code: 'ERR_REQUIRE_ESM' }
```

Workaround attempt `NODE_OPTIONS=--experimental-require-module` does not
help on Node 20.18 (fails deeper, in `node:internal/validators`).

The `EBADENGINE` warning only fires for a transitive dep (`rolldown`), so
users have to read carefully to understand that Node version is the root
cause. The CLI itself doesn't declare the constraint.

### Environment

- Node: v20.18.0 (also tested via `npx --yes @mcp-use/cli@canary`)
- npm: 10.8.2
- `@mcp-use/cli`: 3.2.0 and 3.2.1-canary.4
- OS: Windows 11 (also reproducible on macOS / Linux on Node `<20.19`)

### Suggested Fix

1. **Declare `engines.node`** in `libraries/typescript/packages/cli/package.json`:
   ```json
   "engines": { "node": "^20.19.0 || >=22.12.0" }
   ```
   This makes the constraint visible to `npm` / `npx` / `pnpm` before any
   import runs.
2. **Move `vite-plugin-singlefile`, `vite`, `@vitejs/plugin-react`,
   `@tailwindcss/vite` to a lazy `import()`** inside the `build` / `dev`
   commands only. The compiled `dist/index.cjs:1150` does
   `var import_vite_plugin_singlefile = require("vite-plugin-singlefile")`
   at module top-level; this should be:
   ```ts
   // inside build/dev command handlers only
   const { viteSingleFile } = await import("vite-plugin-singlefile");
   ```
   So that `login` / `deploy` / `whoami` / `--version` don't depend on
   the widget toolchain.
3. **Add a `tsup` config** that splits the CLI bundle into per-command
   chunks, so the bundler doesn't hoist `require` calls of build deps
   into the main entry.

### Additional Context

- Source: `libraries/typescript/packages/cli/package.json` — declares
  `"vite": "^8.0.5"` and `"vite-plugin-singlefile": "^2.3.2"`.
  `vite-plugin-singlefile@2.x` is CommonJS but `vite@8.x` is ESM-only, an
  upstream incompatibility on its own.
- The compiled bundle is at
  `node_modules/@mcp-use/cli/dist/index.cjs` after `npm install`; line
  1150 has the offending top-level `require`.

---

## Issue 3 — Cloud deploy enforces single-runtime base images, breaking
polyglot MCP servers

**Severity:** Major
**Component:** Manufact Cloud build pipeline / `@mcp-use/cli` deploy

### Description

Manufact's auto-buildpack picks one of two base images (Node alpine or
Python slim) based on file-detection, and never installs the other
toolchain. MCP servers that mix runtimes — a common pattern when the
"best" library for one job (e.g. DOCX rendering, headless browser, ML
inference) lives in a different language than the server entrypoint —
cannot be deployed at all without first being collapsed to a single
runtime. This is a strict subset of Issue 1, but it's worth filing
separately because even fixing #1 (respect Dockerfiles) wouldn't address
this for users who don't write their own Dockerfile.

### Steps to Reproduce

1. Make an MCP server with `server.py` (mcp-use Python) and a vendored
   Node script that the server `subprocess.run`s (e.g. for DOCX rendering
   with the `docx` npm package).
2. Add both `requirements.txt` and `package.json` (with non-dev deps).
3. Deploy via dashboard or `mcp-use deploy`.

### Expected Behavior

Either:
- The platform installs both Python and Node when both manifests are
  detected (with a build-time warning explaining the slow build), or
- The CLI rejects the deploy upfront with a clear error: `error: detected
  both requirements.txt and package.json with runtime deps; the auto-
  buildpack supports only one runtime. Please commit a Dockerfile (see
  docs/…) or remove one manifest.`

### Actual Behavior

`detectRuntime()` in `@mcp-use/cli/src/commands/deploy.ts` returns
`"python"` if any of `requirements.txt` / `pyproject.toml` / `setup.py`
exist; otherwise `"node"`. The dashboard's auto-detect returns `"node"`
for the same project (apparently checks `package.json` first). The two
auto-detects disagree. There is no documented mode to install both.

### Environment

(common environment above)

### Suggested Fix

1. Define and document a clear precedence rule for runtime auto-detection.
2. Surface a `--runtime` override in the dashboard's server-create form
   (the CLI already accepts `--runtime`).
3. Document the base images publicly — what's installed, what package
   manager, whether `apt-get` / `apk` are available, whether the runtime
   container has `python3` / `node` as auxiliary binaries.
4. Long-term, see Issue 1 (Dockerfile support) as the clean solution.

### Additional Context

- `detectRuntime()`:
  [`libraries/typescript/packages/cli/src/commands/deploy.ts:247`](https://github.com/mcp-use/mcp-use/blob/main/libraries/typescript/packages/cli/src/commands/deploy.ts#L247)
- The Node alpine base image used by the auto-buildpack has no `python3`,
  no `pip`, no `apk add` budget for the heavier Python interpreter without
  a rebuild — confirmed by attempt #2 in this repo.

---

## Issue 4 — Auto-detected runtime differs between CLI and dashboard

**Severity:** Major
**Component:** `@mcp-use/cli` deploy / Manufact dashboard

### Description

When a project contains both `package.json` and `requirements.txt`, the
CLI's `detectRuntime()` returns `"python"` (it checks Python files first),
but Manufact's dashboard auto-buildpack returns `"node"` (it appears to
prioritize `package.json`). Same repo, same files, two different
runtime choices. Users who script `mcp-use deploy` locally and also
test from the dashboard will see different builds for the same commit.

### Steps to Reproduce

1. In a project with both `package.json` and `requirements.txt`, run
   `mcp-use deploy --yes` and note the runtime field in the printed
   configuration.
2. Create the same deploy from the dashboard for the same repo. Note the
   base image in the build log.

### Expected Behavior

The CLI's local auto-detect should match the cloud's server-side
auto-detect, byte-for-byte. Or the cloud should accept and honor the
runtime field the CLI sends, exactly as documented.

### Actual Behavior

CLI says `python`; cloud builds with `node:22-alpine`. The mismatch is
not surfaced to the user.

### Environment

(common environment above)

### Suggested Fix

Either:
1. Move runtime auto-detection entirely server-side and have the CLI
   query the platform for the chosen runtime before deploying, or
2. Move it entirely client-side and have the platform honor the CLI's
   `runtime` field unconditionally.

### Additional Context

- Source: `libraries/typescript/packages/cli/src/commands/deploy.ts` —
  `detectRuntime()` line ~247 and `createServer()` POST body line ~1386.
- The mismatch hides issue #3 (polyglot apps) — users see different
  failure modes between CLI and dashboard.

---

## Issue 5 — Opaque `EBADPLATFORM` when a platform-pinned native dep is
captured as a direct devDependency

**Severity:** Medium
**Component:** `@mcp-use/cli` / `create-mcp-use-app` scaffolding guidance

### Description

When `@mcp-use/cli` is installed on Windows as a project devDependency,
its transitive native-binary dep (`@rolldown/binding-win32-x64-msvc`)
sometimes gets captured into the consumer's `package.json` as a direct
dep. On `npm install` in Linux (e.g. Manufact's `node:22-alpine`
build), npm fails with `EBADPLATFORM`. This is partly a scaffolder issue
and partly an npm-ecosystem footgun, but the error message gives users
no clue that the fix is "delete this one line from your `package.json`."

### Steps to Reproduce

1. On Windows, scaffold an MCP server (e.g. via Codex or
   `create-mcp-use-app`) where `@mcp-use/cli` ends up in `devDependencies`.
2. Inspect `package.json`; if a `@rolldown/binding-*` line appears under
   `devDependencies`, you're affected.
3. Push to GitHub; deploy via Manufact dashboard.
4. Watch `npm install` fail in the Linux container with:

```
npm error code EBADPLATFORM
npm error notsup Unsupported platform for @rolldown/binding-win32-x64-msvc@1.0.1:
  wanted {"os":"win32","cpu":"x64"} (current: {"os":"linux","cpu":"x64"})
```

### Expected Behavior

Either:
- The CLI should not be installed as a project devDep at all (it's a
  global tool), in which case the framework should explicitly steer users
  toward `npx @mcp-use/cli@latest …` from `package.json` `scripts`.
- The scaffolder should never write `@rolldown/binding-*` lines into the
  consumer's `package.json`.
- The cloud build's npm error handler should detect this specific failure
  and surface a more actionable message.

### Actual Behavior

Cryptic `EBADPLATFORM` error during build; no hint that the fix is in
the user's own `package.json`. Time-to-resolution after diagnosing was
~5 minutes (remove the line + delete `package-lock.json`), but figuring
out that "this Windows binary was captured by accident during a local
`npm install`" took longer.

### Environment

(common environment above)
Also reproduces with `@rolldown/binding-darwin-*` if scaffolded on macOS
and deployed to Linux, by symmetry.

### Suggested Fix

1. In `libraries/typescript/packages/cli/README.md`, the "Project
   dependency" install instruction is:
   ```
   npm install --save-dev @mcp-use/cli
   ```
   Change this guidance to use `npx` only, or pin
   `--no-save` / `--save-exact --legacy-peer-deps` to reduce the chance
   of platform-binding capture. Better yet, ship the CLI as a single
   self-contained binary (`bun build --compile` / `pkg`) so its rolldown
   tree never reaches the consumer's lockfile.
2. Add a deploy pre-flight check in
   `@mcp-use/cli/src/commands/deploy.ts` that scans the user's
   `package.json` for any direct dep whose name matches
   `/^@rolldown\/binding-/` or `/-(win32|darwin|linux)-(x64|arm64)/` and
   warns:
   ```
   warn: Found platform-specific native binding in package.json
   ('@rolldown/binding-win32-x64-msvc'). This will break the Linux build.
   Run `npm uninstall @rolldown/binding-win32-x64-msvc` and re-deploy.
   ```

### Additional Context

- See also Issue 2 (cli's rolldown/vite tree being heavy in the first
  place). Fixing #2 likely shrinks the surface here.

---

## Issue 6 — Inspector / `/openmcp.json` only enabled in `debug=True`

**Severity:** Medium
**Component:** mcp-use Python server framework

### Description

In `mcp_use.server.MCPServer.run()`, the routes `/inspector`,
`/openmcp.json`, and `/docs` are gated on `debug=True`. Manufact's
deploy success message prints an Inspector URL pointing at the deployed
server — but that URL needs the upstream server to expose `/openmcp.json`
to enumerate tools. In production (`debug=False`), the inspector
experience silently degrades: users see "no tools detected" and don't
know why.

### Steps to Reproduce

1. Deploy any mcp-use Python server with the default `server.run()`
   (i.e. `debug` unset / `False`).
2. Open the Inspector URL printed by the deploy command:
   `https://inspector.manufact.com/inspector?autoConnect=https://<deployment>.deploy.mcp-use.com/mcp`.
3. Observe that tool discovery fails or shows zero tools, with no
   user-facing explanation.

### Expected Behavior

`/openmcp.json` is server metadata, not debug data. It should be exposed
unconditionally (or behind a separate `expose_metadata=True` flag that
defaults to `True`). The inspector is the one piece of UX that ties
deploy → usable demo, and it's silently broken without env tuning.

### Actual Behavior

Without `DEBUG=1` env var set on the deployed instance, the routes are
404. Users who follow the documented deploy flow see a non-working
inspector and have to read `docs/python/server/running.mdx` carefully
to find the workaround.

### Environment

- mcp-use Python: 1.7.0
- mcp-use upstream fork HEAD: `0a5c118b`

### Suggested Fix

1. Decouple `/openmcp.json` from `debug`. It's MCP metadata, comparable
   to `robots.txt` or `/.well-known/*` — always expose.
2. Keep `/inspector` and `/docs` gated on `debug` (those serve UI
   bundles that may want gating), but emit a log line on startup when
   they're off and an inspector-style request hits them.
3. In the deploy success message printed by
   `displayDeploymentProgress()` in
   `@mcp-use/cli/src/commands/deploy.ts:417`, add a note when the
   server is being deployed without `DEBUG=1`:
   ```
   ⚠️  Inspector will not be able to discover tools unless DEBUG=1 is set.
      Add it via: mcp-use servers env set DEBUG=1
   ```

### Additional Context

- Source: `libraries/python/mcp_use/server/server.py` — the
  `MCPServer.run(debug=…)` parameter.
- Docs: `docs/python/server/running.mdx` lines 113–127.

---

## Issue 7 — No project-level deploy manifest; redeploys depend on shell
history

**Severity:** Medium
**Component:** `@mcp-use/cli`

### Description

The deploy CLI accepts ~10 configurable options (`--runtime`, `--port`,
`--build-command`, `--start-command`, `--region`, `--env-file`, etc.),
but there's no project-level manifest to record them. The only durable
record of a deploy's configuration ends up in a `package.json` `scripts`
field with a long `mcp-use deploy …` invocation. Collaborators and CI
need to either re-discover or copy-paste those flags. This compounds
issue #4 (CLI vs dashboard auto-detect divergence).

### Steps to Reproduce

1. Run `mcp-use deploy --runtime python --port 8000 --build-command "…"
   --start-command "…" --region US`.
2. Look for where that configuration is stored after deploy.

### Expected Behavior

A committed `mcp-use.json` (or a `[tool.mcp-use]` block in
`pyproject.toml`, or both) that pins `runtime`, `port`,
`build-command`, `start-command`, `region`. `mcp-use deploy` with no
flags reads this file and deploys reproducibly. CI uses the same file.

### Actual Behavior

Only `.mcp-use/project.json` is written after a successful deploy, and
it just records `serverId`, `deploymentId`, `deploymentName`, `linkedAt`
— **not** the actual deploy configuration (runtime, port, build/start
commands, region, env). It's a link, not a manifest.

### Environment

(common environment above)

### Suggested Fix

1. Add support for reading a `mcp-use.json` / `mcp.config.json` at the
   project root in `deployCommand()`
   ([`deploy.ts:684`](https://github.com/mcp-use/mcp-use/blob/main/libraries/typescript/packages/cli/src/commands/deploy.ts#L684)).
   Schema:
   ```json
   {
     "name": "my-server",
     "runtime": "python",
     "port": 8000,
     "buildCommand": "pip install -r requirements.txt",
     "startCommand": "python server.py",
     "region": "US",
     "rootDir": ".",
     "env": { "DEBUG": "1" }
   }
   ```
2. Make `mcp-use deploy` with no args read the manifest. CLI flags
   override manifest values.
3. After a successful first deploy, write the resolved manifest into the
   user's repo (alongside `.mcp-use/project.json`) and prompt them to
   commit it.

### Additional Context

- `deploy.ts` has `getProjectLink()` / `saveProjectLink()` for the
  ID-only link file but nothing analogous for configuration.

---

## Issue 8 — `isMcpProject()` only inspects `package.json`

**Severity:** Minor (UX)
**Component:** `@mcp-use/cli`

### Description

`@mcp-use/cli/src/commands/deploy.ts:199` checks whether the current
directory is an MCP project by looking only at `package.json`'s deps for
`mcp-use` or `@modelcontextprotocol/sdk`. Python projects — where
`mcp-use` is in `requirements.txt` or `pyproject.toml` — always trip the
"this doesn't look like an MCP server project. Continue anyway?" prompt.

### Steps to Reproduce

1. In a directory with `requirements.txt` containing `mcp-use` (and no
   `package.json`, or a `package.json` without mcp-use as a Node dep),
   run `mcp-use deploy`.

### Expected Behavior

The CLI silently confirms this is an MCP project and proceeds.

### Actual Behavior

```
⚠️  This doesn't look like an MCP server project.
Continue anyway? (y/n):
```

### Environment

(common environment above)

### Suggested Fix

Extend `isMcpProject()` to also scan `requirements.txt`,
`pyproject.toml`, and `setup.py` for the strings `mcp-use` / `mcp_use` /
`mcp >=`. When `detectRuntime()` returns `"python"`, default to scanning
those files; gate Node-manifest scanning behind `detectRuntime() ===
"node"`.

### Additional Context

- Source:
  [`deploy.ts:199`](https://github.com/mcp-use/mcp-use/blob/main/libraries/typescript/packages/cli/src/commands/deploy.ts#L199).

---

## Issue 9 — Default `--port 3000` conflicts with Python convention and
docs

**Severity:** Minor (docs / DX)
**Component:** `@mcp-use/cli`

### Description

`@mcp-use/cli` defaults `--port` to `3000`. The mcp-use Python docs and
generated starter (`mcp_use.server.MCPServer`) default to port `8000`.
The flag's semantics are also undocumented: does `--port` set the proxy
exposure, the env `PORT` forwarded to the container, or both?

### Steps to Reproduce

1. `mcp-use deploy --runtime python` (omit `--port`).
2. Watch what port the container's `PORT` env is set to and what port
   the proxy exposes.

### Expected Behavior

Default port should match the runtime convention: `8000` when
`runtime=python`, `3000` when `runtime=node`. Or at minimum, the
docstring of `--port` should say "this is the proxy-side public port and
becomes the container's `PORT` env."

### Actual Behavior

Hardcoded `port = options.port || 3000` regardless of runtime.

### Environment

(common environment above)

### Suggested Fix

```ts
const defaultPort = runtime === "python" ? 8000 : 3000;
const port = options.port || defaultPort;
```

Update CLI help text to explain that `--port` is forwarded as the `PORT`
env var to the container.

### Additional Context

- Source:
  [`deploy.ts:1197`](https://github.com/mcp-use/mcp-use/blob/main/libraries/typescript/packages/cli/src/commands/deploy.ts#L1197).
- Our project's `server.py` reads `os.environ.get("PORT", "8000")` and
  binds to that — so the actual server-side bind aligns with whatever
  Manufact forwards. Friction was purely in figuring out which side of
  the proxy the flag controls.

---

## Issue 10 — `mcp-use deploy` has no Python-aware build/start
auto-detection

**Severity:** Minor (DX)
**Component:** `@mcp-use/cli`

### Description

`detectBuildCommand()` and `detectStartCommand()` in deploy.ts read only
`package.json`'s `scripts` and `main` fields. There is no equivalent
detection for Python projects — no scanning of `pyproject.toml`
`[project.scripts]`, no default `pip install -r requirements.txt`, no
default `python server.py` / `python -m <pkg>`. Python users always have
to pass `--build-command` and `--start-command` explicitly.

### Steps to Reproduce

1. In a Python-only mcp-use project with `requirements.txt` and
   `server.py`, run `mcp-use deploy --runtime python` (no `--build-command`,
   no `--start-command`).
2. Observe what's auto-detected.

### Expected Behavior

When `runtime === "python"`:
- Default build = `pip install -r requirements.txt` if requirements.txt
  exists, else `pip install -e .` if `pyproject.toml` / `setup.py` exists.
- Default start = `python server.py` if `server.py` exists, else
  `python main.py`, else `python -m <package>` (read from
  `pyproject.toml`'s `[project.scripts]` if present).

### Actual Behavior

Auto-detection returns `undefined` for both. The deploy proceeds with no
build step, then fails to start because no start command is set.

### Environment

(common environment above)

### Suggested Fix

Implement `detectPythonBuildCommand()` and `detectPythonStartCommand()`
helpers and wire them into the main `if (runtime === "python")` branch
in `deployCommand()`. Reading
[`libraries/python/mcp_use/server/templates/starter/`](https://github.com/mcp-use/mcp-use/tree/main/libraries/python/mcp_use/server/templates/starter)
suggests the canonical answer is `python server.py`.

### Additional Context

- Source:
  [`deploy.ts:225` (`detectBuildCommand`)](https://github.com/mcp-use/mcp-use/blob/main/libraries/typescript/packages/cli/src/commands/deploy.ts#L225) and
  [`deploy.ts:235` (`detectStartCommand`)](https://github.com/mcp-use/mcp-use/blob/main/libraries/typescript/packages/cli/src/commands/deploy.ts#L235).

---

## Issue 11 — Cloud base images are undocumented

**Severity:** Minor (docs)
**Component:** Manufact Cloud / docs

### Description

The user-facing docs do not state, for each auto-buildpack runtime
(node, python):
- Which exact base image is used (we discovered `node:22-alpine` from
  the build log; users shouldn't have to deploy-and-fail to learn this).
- Which package manager is available (`apt`, `apk`, neither).
- Whether `python3` / `node` are also present as auxiliary binaries.
- The default working directory, user, exposed ports, available disk.
- Resource limits (CPU, memory, ephemeral storage).

Without these, users can't predict whether their `subprocess.run([...])`
calls or system-dependent libraries will work in production.

### Suggested Fix

Add a page `docs/cloud/base-images.mdx` documenting each base image,
ideally with a small `apt list --installed` / `apk info` dump and the
known auxiliary binaries. Link from
`docs/typescript/server/deploy` (or wherever the canonical deploy doc
lives — currently the closest is the CLI README).

### Additional Context

- Discovered via deploy log inspection on 2026-05-17. `node:22-alpine`
  by SHA `968df39aedcea65eeb078fb336ed7191baf48f972b4479711397108be0966920`.

---

## Issue 12 — Tool return type docs don't explain MCP content-type mapping

**Severity:** Minor (docs)
**Component:** mcp-use Python server framework

### Description

`@server.tool()`-decorated functions in mcp-use Python accept arbitrary
return types: `str`, `dict`, `pydantic.BaseModel`, etc. The framework
serializes them all, but the mapping to MCP content blocks
(`TextContent`, `ImageContent`, `ResourceContent`, structuredContent) is
not documented. Result: users embed large base64-encoded binary payloads
into `dict` return values (e.g. `{"output_docx_base64": "..."}`) without
realizing there's a better path (a `ResourceContent` block or a
`structuredContent` with a `Resource` reference). This bloats LLM
context and can blow past tool-output size limits.

### Steps to Reproduce

1. Write a tool that returns a DOCX/PDF as base64 inside a dict.
2. Run it through a client and observe the size of the resulting
   `tool_result` content.

### Expected Behavior

A doc page that maps each return-type pattern to its serialized MCP
content:

| Python return                   | MCP content block(s)         |
| ------------------------------- | ---------------------------- |
| `str`                           | `TextContent`                |
| `dict`                          | `TextContent` (JSON-encoded) |
| `BaseModel`                     | `structuredContent`          |
| `bytes` w/ `mimeType` annotation| `ResourceContent` (inline)   |

…and a warning about embedding large binaries in `dict` returns.

### Actual Behavior

`docs/python/server/tools.mdx` covers parameter typing in depth but says
nothing about return-side content-type mapping.

### Environment

- mcp-use Python: 1.7.0

### Suggested Fix

Add the table above to `docs/python/server/tools.mdx`. Add a runtime
warning when a `dict` tool return contains a value > N KB that's
base64-looking (`re.fullmatch(r'[A-Za-z0-9+/=]+', s)` and `len > N`), so
users get nudged toward `ResourceContent`.

---

## Appendix A — Build logs

### Attempt 1 (commit `f6fe03c`, 2026-05-17)

```
[stage-1 1/5] FROM mirror.gcr.io/library/node:22-alpine@sha256:968df39ae…
[stage-1 2/5] WORKDIR /app
[stage-1 3/5] COPY --from=source /src ./
Running: npm install
npm error code EBADPLATFORM
npm error notsup Unsupported platform for @rolldown/binding-win32-x64-msvc@1.0.1:
  wanted {"os":"win32","cpu":"x64"} (current: {"os":"linux","cpu":"x64"})
ERROR: process "/bin/sh -c npm install" did not complete successfully: exit code: 1
```

→ Diagnosed in Issue 5.

### Attempt 2 (commit `641c911`, 2026-05-17 — Dockerfile present)

```
[stage-1 1/5] FROM mirror.gcr.io/library/node:22-alpine@sha256:968df39ae…
[stage-1 2/5] WORKDIR /app
[stage-1 3/5] COPY --from=source /src ./
Running: npm install       (PASSED)
added 394 packages, and audited 395 packages in 16s
Running: pip install -r requirements.txt && npm install
/bin/sh: pip: not found
ERROR: process "/bin/sh -c pip install -r requirements.txt && npm install"
did not complete successfully: exit code: 127
```

→ Diagnosed in Issues 1, 3, and 4. Confirms Dockerfile is ignored.

---

## Appendix B — Local CLI failure

```
$ npx --yes @mcp-use/cli@canary --version
npm warn EBADENGINE
npm warn EBADENGINE   package: 'rolldown@1.0.1',
npm warn EBADENGINE   required: { node: '^20.19.0 || >=22.12.0' },
npm warn EBADENGINE   current: { node: 'v20.18.0', npm: '10.8.2' }
…/node_modules/vite-plugin-singlefile/dist/cjs/index.js:9
const vite_1 = require("vite");
               ^
Error [ERR_REQUIRE_ESM]: require() of ES Module …/vite/dist/node/index.js
from …/vite-plugin-singlefile/dist/cjs/index.js not supported.
```

→ Diagnosed in Issue 2.

---

## Summary table

| #   | Title                                            | Severity | Component             |
| --- | ------------------------------------------------ | -------- | --------------------- |
| 1   | Manufact ignores root-level Dockerfile           | Critical | Cloud / CLI           |
| 2   | `@mcp-use/cli` crashes on Node <20.19            | Critical | CLI                   |
| 3   | Single-runtime base images break polyglot apps   | Major    | Cloud / CLI           |
| 4   | CLI vs dashboard runtime auto-detect mismatch    | Major    | CLI / Cloud           |
| 5   | Opaque EBADPLATFORM from captured native binding | Medium   | CLI / scaffolding     |
| 6   | `/openmcp.json` gated on debug mode              | Medium   | Python server         |
| 7   | No project-level deploy manifest                 | Medium   | CLI                   |
| 8   | `isMcpProject()` only checks package.json        | Minor    | CLI                   |
| 9   | Default port 3000 conflicts with Python (8000)   | Minor    | CLI                   |
| 10  | No Python-aware build/start auto-detection       | Minor    | CLI                   |
| 11  | Cloud base images undocumented                   | Minor    | Docs                  |
| 12  | Tool return → MCP content mapping undocumented   | Minor    | Python server / docs  |
