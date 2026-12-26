FROM python:3.12-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app

COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-install-project 

COPY src ./src
COPY tests ./tests 
RUN uv sync --frozen 

RUN uv run pytest




FROM python:3.12-slim AS production

COPY --from=builder /bin/uv /bin/uv
COPY --from=builder /bin/uvx /bin/uvx

WORKDIR /app

COPY --from=builder /app/pyproject.toml /app/uv.lock /app/README.md ./
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/src /app/src

RUN uv sync --no-dev --frozen

ENV PATH="/app/.venv/bin:$PATH"

ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn","pr_intelligence.orchestrator.main:create_app","--factory", "--host","0.0.0.0","--port","8000"]