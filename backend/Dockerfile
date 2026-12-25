FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.11.24 /uv /usr/local/bin/uv
WORKDIR /srv
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
ENV PATH="/srv/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
COPY app app
COPY migrations migrations
COPY alembic.ini .
USER 10001:10001
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--no-access-log"]
