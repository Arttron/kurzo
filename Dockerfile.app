# Local AI Kit application image (see docker-compose.app.yml). Build: docker compose -f docker-compose.app.yml build
FROM node:22-slim AS ui
WORKDIR /ui
COPY ui/package.json ui/package-lock.json ./
RUN npm ci
COPY ui/ ./
# vite writes to ../src/kit/static
COPY src/kit/build.json /src/kit/build.json
RUN npm run build

FROM python:3.12-slim
ARG KIT_EXTRAS="rerank docling"
# cpu (default, small image) or cuda (keeps the NVIDIA libraries; needs a GPU runtime for the kit container)
ARG TORCH_VARIANT=cpu
RUN apt-get update \
 && apt-get install -y --no-install-recommends tesseract-ocr curl \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy UV_NO_CACHE=1 UV_PROJECT_ENVIRONMENT=/opt/venv PATH="/opt/venv/bin:$PATH"
COPY pyproject.toml uv.lock ./
COPY src ./src
COPY --from=ui /src/kit/static ./src/kit/static
RUN uv sync --frozen --no-dev $(for e in $KIT_EXTRAS; do printf -- '--extra %s ' "$e"; done) \
 && if [ "$TORCH_VARIANT" = "cpu" ] && uv pip show --python /opt/venv/bin/python torch >/dev/null 2>&1; then \
      V=$(uv pip show --python /opt/venv/bin/python torch | sed -n 's/^Version: //p' | cut -d+ -f1) \
      && uv pip install --python /opt/venv/bin/python --reinstall --no-deps "torch==$V" --index-url https://download.pytorch.org/whl/cpu \
      && uv pip freeze --python /opt/venv/bin/python | grep -iE '^(nvidia|cuda|triton)' | cut -d= -f1 | xargs -r uv pip uninstall --python /opt/venv/bin/python; \
    fi
COPY docker/entrypoint.sh /entrypoint.sh
RUN chmod +x /entrypoint.sh \
 && useradd --create-home --uid 1000 kit \
 && mkdir -p /data && chown kit /data
USER kit
ENV KIT_DATA_DIR=/data HF_HOME=/data/hf KIT_OLLAMA_URL=http://ollama:11434
VOLUME /data
EXPOSE 8710
HEALTHCHECK --interval=30s --timeout=5s --start-period=120s CMD curl -fsS http://127.0.0.1:8710/api/health || exit 1
ENTRYPOINT ["/entrypoint.sh"]
