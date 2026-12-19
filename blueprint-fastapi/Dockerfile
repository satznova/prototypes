# Base image: small Debian-based Python 3.11 runtime
FROM python:3.11-slim

# PYTHONDONTWRITEBYTECODE: don't write .pyc files (keeps image smaller)
# PYTHONUNBUFFERED: send logs straight to stdout/stderr so Cloud Run logging shows them immediately
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Set the working directory inside the container (created if missing)
WORKDIR /gcp_cloud_run_app

# Copy only requirements first so the pip layer is cached
# and only rebuilt when dependencies change
COPY requirements.txt .

# Install dependencies; --no-cache-dir avoids storing pip's download cache in the image
RUN pip install --no-cache-dir -r requirements.txt

# Copy only the app source file (not the other tutorial files)
# COPY . .
COPY hello-world-gcp-cloud-run.py .

# Create an unprivileged user and give it ownership of the app dir
# Non-root user is a security precaution, not a requirement.
RUN useradd --create-home appuser && chown -R appuser /gcp_cloud_run_app
# Run everything after this (including the container process) as that user, not root
USER appuser

# ONE image for BOTH local Docker/Podman and Cloud Run. Only the port source differs:
#   - Local : nothing injects PORT, so this default (8080) is used.
#             Publish it yourself: docker run -p 9000:8080 <image>
#   - Cloud : Cloud Run sets PORT=<service "Container port"> (default 8080) at runtime,
#             overriding this default. The container port setting MUST match what the app binds.
# Keep the port >= 1024: the non-root user above cannot bind 80/443 ("permission denied").
ENV PORT=8080

# Documentation only: doesn't publish the port and Cloud Run ignores it.
# Multiple ports are allowed here (EXPOSE 8080 9090), but Cloud Run routes traffic to just one ($PORT).
EXPOSE 8080

# Start the server: <python_file_without_.py>:<FastAPI_instance_var>
# --host 0.0.0.0  : listen on all interfaces (required inside a container; 127.0.0.1 is unreachable)
# --port ${PORT}  : the ONLY place the listening port is decided; read at container start
# --proxy-headers : trust X-Forwarded-* from Cloud Run's front end (correct client IP / https scheme)
# Shell form so ${PORT} expands at runtime; `exec` replaces the shell with uvicorn so it is PID 1
# and receives SIGTERM from Cloud Run / `docker stop` for a graceful shutdown.
CMD exec uvicorn hello-world-gcp-cloud-run:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'
