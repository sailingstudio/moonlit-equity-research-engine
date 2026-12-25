FROM node:22-alpine AS web-build

WORKDIR /app/web
RUN corepack enable
COPY web/package.json web/pnpm-lock.yaml web/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY web/ ./
COPY LICENSE NOTICE LICENSE-SCOPE.md TRADEMARKS.md /app/
RUN pnpm build:moonlit

FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
COPY requirements-deploy.txt ./
COPY LICENSE NOTICE LICENSE-SCOPE.md TRADEMARKS.md ./
RUN pip install -r requirements-deploy.txt

COPY server/ ./server/
COPY src/ ./src/
COPY moonlit_sdk/ ./moonlit_sdk/
COPY --from=web-build /app/web/dist-moonlit ./web/dist-moonlit/
RUN mkdir -p /app/data

EXPOSE 8080
# Local-only preview; publish only to host loopback (documented command).
# Explicit acknowledgement prevents an accidental default PaaS deployment.
CMD ["sh", "-c", "if [ \"${MOONLIT_DOCKER_LOCAL_PREVIEW:-}\" != 1 ]; then echo 'Local-only preview: use explicit loopback port mapping and MOONLIT_DOCKER_LOCAL_PREVIEW=1.' >&2; exit 1; fi; exec uvicorn server.moonlit_main:app --host 0.0.0.0 --port 8080 --no-proxy-headers --no-access-log"]
