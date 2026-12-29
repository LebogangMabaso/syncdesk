# One image with the dashboard and the API. Only the dashboard's port is reachable.
FROM node:24-slim AS web
WORKDIR /web
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# The build contains everything it needs, so node_modules stays behind.
RUN npm run build

FROM python:3.14-slim
COPY --from=ghcr.io/astral-sh/uv:0.14.0 /uv /bin/
COPY --from=web /usr/local/bin/node /usr/local/bin/node

WORKDIR /app/backend
COPY backend/pyproject.toml backend/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache
COPY backend/ ./

COPY --from=web /web/build /app/frontend/build
COPY --from=web /web/package.json /app/frontend/
COPY scripts/start.sh /app/

RUN useradd --create-home syncdesk
USER syncdesk
ENV PATH="/app/backend/.venv/bin:$PATH" PYTHONUNBUFFERED=1 NODE_ENV=production PORT=3000
EXPOSE 3000
CMD ["/app/start.sh"]
