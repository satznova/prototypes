FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /gcp_cloud_run_app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY hello-world-gcp-cloud-run.py .

# Run as non-root
RUN useradd --create-home appuser && chown -R appuser /gcp_cloud_run_app
USER appuser

# Cloud Run injects $PORT (default 8080); fall back to 8080 locally
ENV PORT=8080
EXPOSE 8080

# Shell form so ${PORT} is expanded
CMD uvicorn hello-world-gcp-cloud-run:app --host 0.0.0.0 --port ${PORT}
