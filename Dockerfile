# syntax=docker/dockerfile:1
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MCP_HOST=0.0.0.0 \
    PORT=8000

WORKDIR /app

COPY pyproject.toml README.md LICENSE ./
COPY spec ./spec
COPY src ./src

RUN pip install . \
    && useradd --create-home --uid 10001 appuser

USER appuser
EXPOSE 8000

# Streamable HTTP endpoint: http://<container>:${PORT}/mcp
CMD ["video-script-fidelity-mcp", "--transport", "streamable-http"]
