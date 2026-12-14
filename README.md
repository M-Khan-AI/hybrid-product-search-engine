# VoltMart Product Search – Docker + Streamlit

## Overview

A semantic product search stack:

| Piece | Tech | Where it runs |
|-------|------|---------------|
| Backend API (`/search`) | FastAPI in a Docker container | Local Docker, then a free container host (e.g. Render) |
| Front-end | Your existing static HTML/CSS/JS front-end | Embedded inside Streamlit |
| Web app wrapper | Streamlit (`streamlit_app.py`) | Streamlit Community Cloud (free, no credit card) |

```
Browser ──► Streamlit app (Community Cloud)
              ├─ Embedded UI: browser ──► FastAPI container (HTTPS)
              └─ Native UI:   Streamlit server ──► FastAPI container
```

A user types a query, sees a loading spinner, and receives ranked product cards
(image, name, relevance score). HTTP 4xx/5xx errors show an error banner.

> **Important:** Streamlit Community Cloud runs only the Streamlit app. It cannot run
> Docker containers. The Docker container is tested locally and deployed to a
> separate free container host; the Streamlit app calls it through the `API_URL` secret.

### Project files

```
.
├── Dockerfile               # FastAPI backend image
├── docker-compose.yml       # local run/test of the backend
├── .dockerignore
├── .gitignore
├── requirements-api.txt     # backend deps (used by Docker)
├── requirements.txt         # Streamlit deps (used by Streamlit Cloud)
├── streamlit_app.py         # Streamlit wrapper
├── index.html (+ style.css, script.js)   # your EXISTING front-end (root, or frontend/, docs/, public/ ...)
├── .streamlit/
│   └── secrets.toml.example
├── main.py                  # your existing FastAPI app (not included here)
└── README.md
```

## Local Setup

### Prerequisites
- Docker Desktop (with Compose v2)
- Python 3.10+
- Git

### 1. Backend in Docker
1. Make sure `main.py` exposes `app = FastAPI()` with a `/search?q=...` endpoint.
   If your file or object has another name, edit the last line of the `Dockerfile`.
2. Add every package your API imports to `requirements-api.txt`.
3. Enable CORS so a browser can call the API (needed for the Embedded UI):

   ```python
   import os
   from fastapi.middleware.cors import CORSMiddleware

   origins = os.getenv("ALLOWED_ORIGINS", "*").split(",")
   app.add_middleware(
       CORSMiddleware,
       allow_origins=origins,
       allow_methods=["GET"],
       allow_headers=["*"],
   )
   ```
4. Build and start:

   ```bash
   docker compose up --build
   ```
5. Test:

   ```bash
   curl "http://localhost:8000/search?q=headphones"
   ```
   Interactive docs: http://localhost:8000/docs

   Stop with `Ctrl+C`, or `docker compose down`.

### 2. Streamlit app locally
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate      macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # Windows: copy ...
streamlit run streamlit_app.py
```
Open http://localhost:8501. Search a query in both interface modes (sidebar).

### How the existing front-end is embedded
`streamlit_app.py` looks for your `index.html` in the repo root, then in `frontend/`, `docs/`,
`public/`, `static/`, `web/` and `src/` (or the folder named by `FRONTEND_DIR`). It inlines the
page's local `.css`/`.js` files and redirects the page's API calls (`fetch`/`XMLHttpRequest`
to `http://localhost:8000`, to a relative path such as `/search`, or to any address listed in
`FRONTEND_API_BASES`) to the `API_URL` secret. **You do not need to edit your front-end files.**

Limits: it works for plain HTML/CSS/vanilla JS. A React/Vite build, or JS using `type="module"`
imports, cannot be inlined; use the **Native Streamlit UI** in that case (or host the build elsewhere).

### Local testing checklist
- [ ] `docker compose up --build` succeeds and the container shows `healthy` in `docker ps`
- [ ] `curl` returns JSON results
- [ ] Streamlit shows the spinner, then cards
- [ ] Stop the container, search again: an error banner appears (no crash)
- [ ] A bad request (e.g. empty query) shows the API error message

## Deployment

### Step 1 – Push to GitHub
```bash
git init
git add .
git commit -m "Dockerise API and add Streamlit app"
git branch -M main
git remote add origin https://github.com/<your-username>/<your-repo>.git
git push -u origin main
```
The repo must be public for the free Streamlit tier (or grant Streamlit access to a private repo).

### Step 2 – Deploy the Docker backend (free container host)
Example with **Render** (free web service; it sleeps when idle, so the first request can take ~1 min):
1. Create an account at render.com and choose **New → Web Service**.
2. Connect your GitHub repo; Render detects the `Dockerfile` (Runtime: **Docker**).
3. Choose the **Free** instance type and deploy.
4. Add an environment variable `ALLOWED_ORIGINS` = your Streamlit URL
   (add it after Step 3; use `*` temporarily while testing).
5. Copy the public URL, e.g. `https://voltmart-api.onrender.com`, and check `/docs` works.

Free-tier terms (card requirements, limits) change; if Render does not suit you,
Fly.io or a Hugging Face Docker Space follow the same idea. Check their current pricing pages.

### Step 3 – Deploy Streamlit on Community Cloud
1. Go to https://share.streamlit.io and sign in with GitHub.
2. Click **Create app** → choose your repo, branch `main`, main file `streamlit_app.py`.
3. Open **Advanced settings → Secrets** and paste:
   ```toml
   API_URL = "https://voltmart-api.onrender.com"
   ```
4. Click **Deploy**. Every `git push` to `main` redeploys automatically.
5. Put your public URL here: `https://<your-app>.streamlit.app`

### Troubleshooting
| Symptom | Fix |
|---------|-----|
| Embedded UI says it can't find index.html | Move it to the repo root or `frontend/`, or set `FRONTEND_DIR`. |
| Embedded UI shows "Search failed: Failed to fetch" | CORS not enabled, or API URL is `http://` (mixed content is blocked on HTTPS pages). Use the HTTPS API URL, or switch to Native UI. |
| First search is very slow | Free container host is waking up; wait and retry. |
| `ModuleNotFoundError` in the container | Add the package to `requirements-api.txt` and rebuild. |
| Streamlit build fails | Keep heavy packages out of `requirements.txt`. |
| Port already in use | Change `8000:8000` in `docker-compose.yml`. |

## Demo Video

**Link:** `<paste your YouTube / Loom / Google Drive link here>`

Recording plan (about 2 minutes, OBS Studio):
1. (0:00–0:20) Show `docker compose up` and the container running.
2. (0:20–0:40) Open the public Streamlit URL.
3. (0:40–1:20) Type a query, show the spinner, then the ranked product cards.
4. (1:20–1:45) Try a second query and show the error banner (e.g. stop the API or use a bad query).
5. (1:45–2:00) Show the GitHub repo and the README.