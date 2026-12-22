FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    MEMORY_PATH=/tmp/migrate_pulse_memory.json

RUN useradd --create-home --shell /bin/bash appuser

COPY pyproject.toml ./
RUN pip install --no-cache-dir .

COPY --chown=appuser:appuser . .
USER appuser

EXPOSE 8080

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/')" || exit 1

CMD ["adk", "web", "--host", "0.0.0.0", "--port", "8080", "."]
