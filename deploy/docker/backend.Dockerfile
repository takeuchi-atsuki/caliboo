FROM python:3.12-slim

WORKDIR /app
COPY backend/pyproject.toml ./
COPY backend/src ./src
RUN pip install --no-cache-dir . \
    && useradd --create-home --uid 10001 caliboo \
    && mkdir /data \
    && chown caliboo:caliboo /data

USER caliboo
ENV CALIBOO_SQLITE_PATH=/data/caliboo.db
EXPOSE 8000
CMD ["python", "-m", "uvicorn", "caliboo_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
