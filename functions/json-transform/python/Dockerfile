FROM docker.io/library/python:3.12-alpine AS builder
COPY --from=ghcr.io/astral-sh/uv:0.13.13 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock ./
# Install locked dependencies, then the SDK from the verified build context.
RUN uv sync --frozen --no-dev --no-install-package nanofaas-sdk --compile-bytecode
COPY .nanofaas/sdk/sdks/python/ /tmp/sdk/
RUN uv pip install --no-deps --compile-bytecode /tmp/sdk/

FROM docker.io/library/python:3.12-alpine
WORKDIR /app
COPY --from=builder /app/.venv /app/.venv
COPY handler.py ./
ENV HANDLER_MODULE=handler PORT=8080 PATH="/app/.venv/bin:${PATH}"
EXPOSE 8080
CMD ["python", "-m", "uvicorn", "nanofaas.runtime.app:app", "--host", "0.0.0.0", "--port", "8080"]
