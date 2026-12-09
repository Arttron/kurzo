# Dockerfile
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy
COPY pyproject.toml uv.lock /app/
COPY src /app/src
COPY tests /app/tests
COPY demo /app/demo
COPY scripts /app/scripts
COPY profiles /app/profiles
RUN uv sync --frozen
CMD ["uv","run","pytest","-q"]
