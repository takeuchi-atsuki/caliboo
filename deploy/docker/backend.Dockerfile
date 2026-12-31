FROM python:3.12-slim AS base

WORKDIR /app/backend
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY backend/pyproject.toml backend/constraints.txt ./
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install --upgrade -c constraints.txt pip \
    && useradd --create-home --uid 10001 caliboo
COPY backend/src ./src

FROM base AS test
COPY backend/tests ./tests
COPY backend/.flake8 backend/alembic.ini ./
COPY .codex/skills/caliboo-strength-run/scripts/jobs.py /app/.codex/skills/caliboo-strength-run/scripts/
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install -c constraints.txt -e ".[dev]" && chown caliboo:caliboo /app/backend
USER caliboo

FROM base AS runtime
RUN --mount=type=cache,target=/root/.cache/pip \
    python -m pip install -c constraints.txt .
USER caliboo
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "caliboo_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
