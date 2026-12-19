# FastAPI Blueprint

Reference for building, running and deploying the FastAPI examples: locally, in Docker/Podman, and on Google Cloud Run.

## Contents

1. [Concepts](#1-concepts)
2. [Run locally (no Docker)](#2-run-locally-no-docker)
3. [Run in Docker / Podman (local)](#3-run-in-docker--podman-local)
4. [Deploy to Cloud Run](#4-deploy-to-cloud-run)
5. [Ports: local vs Docker vs Cloud Run](#5-ports-local-vs-docker-vs-cloud-run)
6. [Dockerfile reference](#6-dockerfile-reference)
7. [Gotchas & troubleshooting](#7-gotchas--troubleshooting)

**Files:** `hello-world.py`, `path-query-param.py`, `pydantic-schema-validation.py` (tutorial apps) · `hello-world-gcp-cloud-run.py` (the containerised app) · `Dockerfile`, `.dockerignore`, `requirements.txt` (`fastapi==0.111.0`, `uvicorn[standard]==0.30.0`)

---

## 1. Concepts

```
Browser / curl / Client
         ↓
      Uvicorn          ← web server (HTTP, network, connections)
         ↓
     FastAPI           ← your Python code (routing, business logic)
```

- FastAPI is just a Python object; it can't listen on a port. **Uvicorn** is the server that receives and sends HTTP.
- Path operation decorator: `@app.get("/")` maps the function below it to path `/` with operation `GET`.
- Route ordering: declare **specific** hard-coded routes **before** parameterised ones (`/users/me` before `/users/{id}`).
- The instance variable needn't be `app`. For `api_instance = FastAPI()`, run `uvicorn hello-world:api_instance`.

**TODO:** add a POST example with a Pydantic data model.

---

## 2. Run locally (no Docker)

```bash
pip install -r requirements.txt

uvicorn hello-world:app --reload                 # http://127.0.0.1:8000
uvicorn path-query-param:app --reload --port 8000
fastapi dev hello-world.py                       # shorthand (FastAPI CLI, uses uvicorn)
```

Command format: `uvicorn <python_file_without_.py>:<fastapi_instance_var>`

- `--reload`: watch source files and restart on change (**dev only**).
- `--port N`: set the port explicitly (default `8000`).

**Auto-generated docs**

| Doc | URL |
|---|---|
| Swagger UI | http://127.0.0.1:8000/docs |
| ReDoc | http://127.0.0.1:8000/redoc |
| OpenAPI schema | http://127.0.0.1:8000/openapi.json |

---

## 3. Run in Docker / Podman (local)

`podman` is CLI-compatible with `docker`; the commands below work with either. Run from `blueprint-fastapi/`.

### 3.1 (Podman only) Start the VM

```bash
podman machine list        # empty = no VM yet
podman machine init        # one-time
podman machine start
podman info | head         # sanity check
```

### 3.2 Lint the Dockerfile (optional)

```bash
podman run --rm -i docker.io/hadolint/hadolint < Dockerfile
```

### 3.3 Build

```bash
# Native arch: fast, best for day-to-day testing on Apple Silicon
docker build -t fastapi-cloud-run:local .

# Same arch as Cloud Run (linux/amd64): slower on M-series (emulated)
docker build --platform linux/amd64 -t fastapi-cloud-run:local-amd64 .

# Behind a corporate TLS-re-signing proxy: use the internal PyPI mirror (no credentials in the URL)
docker build --build-arg PIP_INDEX_URL=<internal-mirror-simple-url> -t fastapi-cloud-run:local .
```

### 3.4 Run

```bash
docker run --rm --name fastapi-test -p 9000:8080 fastapi-cloud-run:local     # add -d, then: docker logs -f fastapi-test

# Simulate Cloud Run injecting a different PORT
docker run --rm -e PORT=9100 -p 9100:9100 fastapi-cloud-run:local
```

### 3.5 Verify (new terminal)

```bash
curl -i http://localhost:9000/
curl -i http://localhost:9000/status
open http://localhost:9000/docs
```

### 3.6 Validate the container (optional)

```bash
docker ps                                                        # Up, 0.0.0.0:9000->8080/tcp
docker exec fastapi-test whoami                                  # expect: appuser (not root)
docker exec fastapi-test env | grep PORT                         # expect: PORT=8080
docker inspect fastapi-cloud-run:local --format '{{.Config.User}}'   # expect: appuser
docker images fastapi-cloud-run                                  # image size
trivy image fastapi-cloud-run:local                              # security scan (brew install trivy)
```

### 3.7 Clean up

```bash
docker stop fastapi-test               # --rm removes the container
docker rmi fastapi-cloud-run:local
podman machine stop                    # Podman only
```

### 3.8 Podman: build, push to Docker Hub, deploy to Cloud Run

After the local checks pass (3.3–3.6), ship the same image with Podman. Skip 3.7 until done (it removes the local image). Replace `<dockerhub-username>` and `<gcp-project-id>`.

**1. Build the amd64 image** (Cloud Run is amd64 only; the native arm64 build from 3.3 will fail there):

```bash
podman build --platform linux/amd64 -t docker.io/<dockerhub-username>/fastapi-cloud-run:1.0.0 .
# behind a TLS-re-signing proxy, add: --build-arg PIP_INDEX_URL=<internal-mirror-simple-url>
```

**2. Push to Docker Hub** (repo must be **public**):

```bash
podman login docker.io
podman push docker.io/<dockerhub-username>/fastapi-cloud-run:1.0.0

# optional: also tag/push latest
podman tag  docker.io/<dockerhub-username>/fastapi-cloud-run:1.0.0 docker.io/<dockerhub-username>/fastapi-cloud-run:latest
podman push docker.io/<dockerhub-username>/fastapi-cloud-run:latest
```

**3. Deploy to Cloud Run** (`gcloud` only; Podman isn't involved). Cloud Run can't pull `docker.io` directly, so go through an Artifact Registry remote repo proxying Docker Hub:

```bash
gcloud auth login
gcloud config set project <gcp-project-id>
gcloud services enable run.googleapis.com artifactregistry.googleapis.com

# One-time (skip if dockerhub-remote already exists)
gcloud artifacts repositories create dockerhub-remote \
  --repository-format=docker --mode=remote-repository \
  --remote-docker-repo=DOCKER-HUB --location=us-central1

gcloud run deploy fastapi-cloud-run \
  --image us-central1-docker.pkg.dev/<gcp-project-id>/dockerhub-remote/<dockerhub-username>/fastapi-cloud-run:1.0.0 \
  --region us-central1 --port 8080 --allow-unauthenticated
```

**4. Verify:** `curl https://<service-url>/status` (URL printed by `gcloud`); Swagger UI at `/docs`.

**Updating:** bump the tag (`1.0.1`), repeat steps 1, 2 and 3. Don't reuse a tag: Cloud Run pins the image digest at deploy time and the remote repo may serve a cached tag.

---

## 4. Deploy to Cloud Run

Cloud Run runs containers as either **Services** (respond to web requests/events, run continuously) or **Jobs** (do work, then exit). This app is a Service.

Replace `<dockerhub-username>` and `<gcp-project-id>` below.

### 4.1 Build for linux/amd64

Cloud Run only runs **linux/amd64**. On Apple Silicon you **must** pass `--platform linux/amd64`, or the container fails to start.

```bash
docker buildx build --platform linux/amd64 -t <dockerhub-username>/fastapi-cloud-run:1.0.0 --load .
```

Test it locally first (section 3.4). The amd64 image runs emulated on M-series, so expect a platform warning.

### 4.2 Push to a registry

**Docker Hub** (the repo must be **public**):

```bash
docker login
docker buildx build --platform linux/amd64 -t <dockerhub-username>/fastapi-cloud-run:1.0.0 --push .   # build + push in one step
```

Or push an existing image:

```bash
docker tag  <dockerhub-username>/fastapi-cloud-run:1.0.0 <dockerhub-username>/fastapi-cloud-run:latest
docker push <dockerhub-username>/fastapi-cloud-run:1.0.0
docker push <dockerhub-username>/fastapi-cloud-run:latest
```

**Internal Artifactory** (Podman shown; same with Docker):

```bash
podman login <artifactory-host>
podman tag  fastapi-cloud-run:local-amd64 <artifactory-host>/<repo>/fastapi-cloud-run:1.0.0
podman push <artifactory-host>/<repo>/fastapi-cloud-run:1.0.0
```

- Push the **amd64** build, not the native arm64 one.
- A single-arch `podman push` is fine; use `podman manifest` for multi-arch.

### 4.3 Deploy

Cloud Run does not pull from `docker.io` directly. Create an Artifact Registry **remote repository** that proxies Docker Hub, then deploy through it.

```bash
gcloud auth login
gcloud config set project <gcp-project-id>
gcloud services enable run.googleapis.com artifactregistry.googleapis.com

# One-time: remote repo proxying Docker Hub
gcloud artifacts repositories create dockerhub-remote \
  --repository-format=docker \
  --mode=remote-repository \
  --remote-docker-repo=DOCKER-HUB \
  --location=us-central1

# Deploy
gcloud run deploy fastapi-cloud-run \
  --image us-central1-docker.pkg.dev/<gcp-project-id>/dockerhub-remote/<dockerhub-username>/fastapi-cloud-run:1.0.0 \
  --region us-central1 \
  --port 8080 \
  --allow-unauthenticated
```

`gcloud` prints the service URL (`https://fastapi-cloud-run-<hash>-uc.a.run.app`).

### 4.4 Verify

```bash
curl https://<service-url>/
curl https://<service-url>/status
# Swagger UI: https://<service-url>/docs
```

### 4.5 Update

1. Bump the tag (e.g. `1.0.1`), rebuild and push (4.1, 4.2).
2. Re-run `gcloud run deploy` with the new tag (4.3).

---

## 5. Ports: local vs Docker vs Cloud Run

| Where | Started with | App listens on | You reach it at |
|---|---|---|---|
| Local (no Docker) | `uvicorn hello-world-gcp-cloud-run:app --reload --port 8000` | `8000` | http://127.0.0.1:8000 |
| Docker (local) | `docker run -p 9000:8080 <image>` | `8080` (`PORT` default in `Dockerfile`) | http://localhost:9000 (host `9000` → container `8080`) |
| Cloud Run | `gcloud run deploy ... --port 8080` | `$PORT`, injected by Cloud Run (= `--port`) | `https://<service-url>` (public `443` → container `8080`) |

```
Local : Browser ─► 127.0.0.1:8000 ─► uvicorn ─► FastAPI
Docker: Browser ─► localhost:9000 ─[-p 9000:8080]─► container:8080 ─► uvicorn ─► FastAPI
Cloud : Browser ─► https://<url>:443 ─[Google Front End: TLS, routing, autoscaling]─► instance:$PORT ─► uvicorn ─► FastAPI
```

- The **inside** port is set by `PORT`; the **outside** port is chosen by whoever exposes the app (you via `-p`, or Google on `443`).
- Same image for Docker and Cloud Run; only the outside port differs.
- Docker containers have a private network. `-p HOST:CONTAINER` forwards a host port into it; the app only ever sees traffic on its own port.
- On Cloud Run you never use `-p`. Google terminates HTTPS and forwards plain HTTP to the container port, load-balancing across 0..N instances.
- To change the port, keep both sides consistent: `-e PORT=8081 -p 9000:8081` locally, `--port 8081` on Cloud Run.

### How the port is resolved

```
Local : no injection        -> PORT=8080 (ENV default)  -> uvicorn :8080 -> you map it: -p 9000:8080
Cloud : Container port = N  -> PORT=N (injected, wins)  -> uvicorn :N    -> Cloud Run routes to N
```

**Rule:** Cloud Run's container port must equal the port the app binds. `ENV` and `EXPOSE` can't make them match, because Cloud Run's injected value wins.

### Multiple ports?

- **Docker/Podman:** yes. `EXPOSE 8080 9090` and publish each with `-p`.
- **Cloud Run:** only **one** port receives traffic (`$PORT`). Extra ports are reachable only inside the instance (e.g. by a sidecar via `localhost`); multi-container services still have one ingress container. For several public ports or non-HTTP protocols, use one service per port, or GKE / Compute Engine.
- The app must still bind `$PORT` quickly at startup, or the deploy fails.

---

## 6. Dockerfile reference

One `Dockerfile` serves both local Docker/Podman and Cloud Run.

```dockerfile
ENV PORT=8080
EXPOSE 8080
CMD exec uvicorn hello-world-gcp-cloud-run:app --host 0.0.0.0 --port ${PORT} --proxy-headers --forwarded-allow-ips='*'
```

| Setting | What it does |
|---|---|
| `ENV PORT=8080` | **Default** only; used when nothing else sets `PORT` (local `docker run`). Cloud Run overrides it. |
| `EXPOSE 8080` | **Documentation only.** Doesn't publish a port; Cloud Run ignores it. |
| `CMD ... --port ${PORT}` | The **only** line that decides the listening port. Read at container start. |
| Cloud Run `--port` (Container port) | Where Cloud Run's proxy sends traffic; also injected as `PORT`. |

Other choices:

- `exec` in `CMD`: shell form leaves `sh` as PID 1, which doesn't forward `SIGTERM`. `exec` makes uvicorn PID 1 so Cloud Run / `docker stop` get a graceful shutdown.
- `--host 0.0.0.0`: `127.0.0.1` inside a container is unreachable from outside.
- `--proxy-headers --forwarded-allow-ips='*'`: trust `X-Forwarded-*` from Cloud Run's front end (correct client IP and `https` scheme). `'*'` is safe only because the front end is the sole path in; don't use it if the container is directly internet-facing.
- `USER appuser`: non-root hardening (compromised dependency doesn't get root); can't bind ports below 1024.
- `COPY` is limited to `hello-world-gcp-cloud-run.py`, so the other tutorial files aren't in the image. To run a different app, change both the `COPY` and the `CMD`.

---

## 7. Gotchas & troubleshooting

### Differences at a glance

| | Local | Docker/Podman | Cloud Run |
|---|---|---|---|
| Port | `8000` | host `9000` → `8080` | `443` → `$PORT` (`8080`) |
| Reload | `--reload` | none (rebuild image) | none (new revision) |
| Architecture | native | native or amd64 (emulated) | **amd64 only** |
| TLS | none | none | terminated by Google |
| User | you | `appuser` (non-root) | `appuser` (non-root) |
| Image source | n/a | local | Artifact Registry (remote repo proxying Docker Hub) |

### Gotchas

- **Apple Silicon:** build with `--platform linux/amd64` for Cloud Run, or you get `exec format error`.
- **Docker Hub repo must be public**, and Cloud Run must pull via an Artifact Registry remote repo (not `docker.io` directly).
- **Non-root + port < 1024:** setting Cloud Run's container port to `80` injects `PORT=80`; `appuser` can't bind it (`[Errno 13] permission denied`), uvicorn crashes, and the startup check fails with `container failed to start and listen on the port defined by PORT=80`. Fix: use `--port 8080` (Console: Edit & deploy new revision → Container port). Keep ports ≥ 1024.
- **Bind `0.0.0.0`**, never `127.0.0.1`, inside a container.
- **Cloud Run port mismatch:** container port setting ≠ port the app binds → "failed to start and listen" error.
- **Hyphenated module names** (`hello-world:app`) work with uvicorn but can't be imported with a normal Python `import`.
- **`--reload`** is for development only; don't use it in the container.

### Errors

| Error | Cause / fix |
|---|---|
| `exec format error` / container failed to start | Image is arm64. Rebuild with `--platform linux/amd64`. |
| `container failed to start and listen on the port defined by PORT` | App not binding `0.0.0.0:$PORT`, or port < 1024 as non-root, or container port ≠ app port. |
| Image pull denied | Docker Hub repo is private; make it public. |
| `Cannot connect to Podman ... connection refused` | VM stopped. `podman machine start`. |
| `curl: (52) Empty reply` / `Connection reset` | App bound to `127.0.0.1`; must be `0.0.0.0` (already in `Dockerfile`). |
| `Bind for 0.0.0.0:9000 failed: port is already allocated` | Pick another host port, e.g. `-p 9001:8080`. |
| Podman prompts for a registry for `python:3.11-slim` | Choose `docker.io`, or use `docker.io/library/python:3.11-slim`. |
| `CERTIFICATE_VERIFY_FAILED: self-signed certificate in certificate chain` during `pip install` | Corporate proxy re-signs TLS. Build with `--build-arg PIP_INDEX_URL=<internal-mirror-simple-url>` (no credentials in the URL; omit for public builds/CI). |
