# Polyglot image: Python 3.12 (server.py + mcp-use) + Node 20 (render_doc.js).
# Manufact's auto-buildpack chose node:22-alpine for this repo because of
# package.json, but the server entrypoint is Python. Pinning a Dockerfile
# here so the build is reproducible regardless of which buildpack triggers.

FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    NODE_MAJOR=20 \
    PORT=8000

# Node from NodeSource, plus tini for clean signal handling.
RUN apt-get update \
 && apt-get install -y --no-install-recommends curl ca-certificates gnupg tini \
 && curl -fsSL https://deb.nodesource.com/setup_${NODE_MAJOR}.x | bash - \
 && apt-get install -y --no-install-recommends nodejs \
 && apt-get purge -y curl gnupg \
 && apt-get autoremove -y \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Install Python deps first so they stay cached on package.json-only changes.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Install Node deps (only the runtime `docx` package — devDeps not needed in prod).
COPY package.json ./
RUN npm install --omit=dev --no-audit --no-fund

# App code.
COPY server.py ./
COPY template_formatter ./template_formatter
COPY skills ./skills

EXPOSE 8000

ENTRYPOINT ["tini", "--"]
CMD ["python", "server.py"]
