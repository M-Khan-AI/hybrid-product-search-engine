# ---- FastAPI backend image ----
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install dependencies first so Docker can cache this layer
COPY requirements-api.txt .
RUN pip install --upgrade pip && pip install -r requirements-api.txt

# Copy the backend code (see .dockerignore for what is excluded)
COPY . .

# Run as a non-root user
RUN useradd --create-home appuser && chown -R appuser /app
USER appuser

EXPOSE 8000

# Container is healthy when the interactive docs page responds
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import os,urllib.request; urllib.request.urlopen('http://localhost:%s/docs' % os.getenv('PORT','8000'))" || exit 1

# "main:app" = file main.py, FastAPI object named app. Change if yours differs.
# ${PORT:-8000} lets hosts such as Render inject their own port.
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT:-8000}"]