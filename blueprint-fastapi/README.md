## FASTAPI

Reference Documentation for implementing FastAPI Application

- FastAPI on its own is just a Python object. 
- It has no ability to listen on a port or accept network connections. Uvicorn is what gives it that ability.

- Uvicorn is the Web Server that actually runs your FastAPI application
- Sits between the outside world (Users) and our Python code
- Uvicorn is the network layer that lets your FastAPI app speak HTTP with the outside world — FastAPI handles what to do with requests, Uvicorn handles receiving and sending them.

Browser / curl / Client
         ↓
      Uvicorn          ← the web server (handles HTTP, network, connections)
         ↓
     FastAPI           ← your Python code (handles routing, business logic)



#### Run FastAPI Application

- `uvicorn <PYTHON_FILE_NAME>:<FASTAPI_INSTANCE_VAR_NAME> --reload`

`uvicorn hello-world:app --reload` --> http://127.0.0.1:8000
- `-reload` : Enables Auto-reloading (Hot-reloading) during development. Tells Uvicorn to watch for changes in source code and restart the server automatically when a change detected.
- Use `--port 8000` to specify the port explicitly 

`fastapi dev hello-world.py`  --> http://127.0.0.1:8000
- Concise command provided by the fastapi-cloud-cli
- Internally uses uvicorn

- FastAPI instance variable can be something other than `app` as well.
- ```
  from fastapi import FastAPI

  api_instance = FastAPI()
  
  @api_instance.get("/")
  def read_root():
    return {"Hello": "World"}
  ```
- `uvicorn hello-world:app_instance --reload`


##### To Access Automatic Docs

- **Swagger UI** http://127.0.0.1:8000/docs
- **ReDoc** http://127.0.0.1:8000/redoc
- **OpenAPI Schema** http://127.0.0.1:8000/openapi.json

- **Path Operation Decorator** : 
  - `@app.get("/")`: This decorator tells FastAPI that the function below corresponds to the **path** / with an **operation** get.

# TODO
- Add POST with Pydantic datamodel

##### Route Ordering

`uvicorn path-query-param:app --reload` --> http://127.0.0.1:8000

- Parameterized Routes should come AFTER Specific hardcoded routes


---

## Deploy to Google Cloud Run (via Docker Hub)

App: `hello-world-gcp-cloud-run.py` | Files: `Dockerfile`, `.dockerignore`, `requirements.txt`

- Cloud Run injects a `PORT` env var (default `8080`); the `Dockerfile` binds uvicorn to `${PORT}`.
- Cloud Run only runs **linux/amd64** images. On Apple Silicon (M-series) Macs you MUST build with `--platform linux/amd64`, otherwise the container fails to start.

Replace `<dockerhub-username>` below with your Docker Hub username.

#### 1. Build the image

```bash
cd blueprint-fastapi
docker buildx build --platform linux/amd64 -t <dockerhub-username>/fastapi-cloud-run:1.0.0 --load .
```

#### 2. Test locally

```bash
docker run --rm -p 8080:8080 <dockerhub-username>/fastapi-cloud-run:1.0.0
# or on a different port
docker run --rm -e PORT=9000 -p 9000:9000 <dockerhub-username>/fastapi-cloud-run:1.0.0
```

- http://localhost:8080/
- http://localhost:8080/docs

(On Apple Silicon the amd64 image runs under emulation; expect a platform warning.)

#### 3. Push to Docker Hub

```bash
docker login
docker tag <dockerhub-username>/fastapi-cloud-run:1.0.0 <dockerhub-username>/fastapi-cloud-run:latest
docker push <dockerhub-username>/fastapi-cloud-run:1.0.0
docker push <dockerhub-username>/fastapi-cloud-run:latest
```

Or build and push in one step:

```bash
docker buildx build --platform linux/amd64 -t <dockerhub-username>/fastapi-cloud-run:1.0.0 --push .
```

- The Docker Hub repository must be **public** for Cloud Run to pull it.

#### 4. Deploy to Cloud Run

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

`gcloud` prints the service URL (`https://fastapi-cloud-run-<hash>-uc.a.run.app`) on success.

#### 5. Verify

```bash
curl https://<service-url>/
curl https://<service-url>/status
```

- Swagger UI: `https://<service-url>/docs`

#### Updating

1. Bump the tag (e.g. `1.0.1`), rebuild and push (step 3).
2. Re-run `gcloud run deploy` with the new tag (step 4).

#### Troubleshooting

- `exec format error` / container failed to start: image was built for arm64. Rebuild with `--platform linux/amd64`.
- `container failed to start and listen on the port defined by PORT`: app must bind `0.0.0.0:$PORT` (already handled in `Dockerfile`).
- Image pull denied: Docker Hub repo is private; make it public.
