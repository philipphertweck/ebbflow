FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.5 /uv /usr/local/bin/uv
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" UV_COMPILE_BYTECODE=1
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY alembic.ini ./
COPY ebbflow ./ebbflow
COPY migrations ./migrations
# 0.0.0.0 is the container interface only; compose publishes it on 127.0.0.1.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn ebbflow.main:app --host 0.0.0.0 --port 8000 --workers 1"]
