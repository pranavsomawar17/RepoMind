# RepoMind — AI-Powered GitHub Repository Intelligence Platform

Full-stack developer intelligence software built with **FastAPI + SQLite + Python AST** on the backend and **React + TypeScript + Vite + Tailwind CSS** on the frontend, plus a standalone **CLI** for analyzing local or remote repositories.

## What's Included

- **Server-Side Ingestion (`backend/app/services/ingestion.py`):** Shallow `git clone` (depth `REPOMIND_CLONE_DEPTH`, default 100, for churn/authorship) for GitHub URLs and direct local directory analysis to arbitrary nesting depth (3, 5, 10+ levels), automatically excluding `node_modules/`, `.git/`, lockfiles, and binaries.
- **AST & Multi-Language Analyzer (`backend/app/services/analyzer.py`):** Extracts classes, functions, imports, endpoints, environment variables, dependency graphs, execution flows, and a 10-part grounded project introduction.
- **Resume & Practical Readiness Grader (`backend/app/services/evaluator.py`):** Scores any repo 0–100 across documentation, modularity, testing, DevOps readiness, and security hygiene, generating grounded resume bullets, missing-feature recommendations, and tailored project-defense interview questions.
- **Deep Issue Scanner (`backend/app/services/evaluator.py`):** Flags SQL string interpolation, XSS sinks, hardcoded secrets, `eval`/`exec`, bare `except:`, Python AST mutable defaults, and overly long functions with exact file + line numbers.
- **Head-to-Head Repo Judge (`backend/app/services/comparator.py`):** Compares two repositories side-by-side with a composite winner verdict, capability gap matrix, and concrete adoption recommendations.
- **Grounded RAG Chat (`backend/app/services/chat_engine.py`):** Persistent per-repo SQLite conversation history with clickable file:line citations, strict anti-hallucination admission when something isn't in the repo, and optional Gemini 2.0 Flash upgrade.

## What's New in 2.1 — Insights Engine

RepoMind now tells you **what to fix next**, not just what exists.

- **Health score (0–100, A–E)** across Security, Maintainability, Testing, Architecture, Documentation and DevOps (`insights.py`).
- **Prioritized Action Plan (`action_plan.py`):** every recommendation has a priority (P0–P3), effort (S/M/L), estimated health gain, file:line evidence, and — where possible — a **tailored copy-paste starter** (GitHub Actions workflow from your real manifests/tests, `.env.example` from the variables your code reads, test skeletons for your riskiest untested module, README sections).
- **Hotspots:** files ranked by complexity × size × findings × dependents × recent git churn.
- **Real metrics (`metrics.py`):** cyclomatic complexity and function length (exact for Python via AST; brace-matched approximations for JS/TS/Go/Rust/Java…), docstring coverage.
- **Architecture checks:** circular imports (Tarjan SCC), isolated/unused files, over-connected modules, interactive dependency map.
- **Test-gap and dependency hygiene:** modules no test references; unpinned/loose versions; dev tools in runtime deps.
- **Progress tracking:** every scan is stored; re-scan to see health delta and which findings were resolved or introduced. Tick off actions in the UI; export a Markdown checklist report.
- **Suppression:** `# repomind:ignore` on a line, or `repomind:ignore-file` in a file's first 5 lines.
- **Redesigned UI** in a green / tangerine-yellow / ivory palette; every finding, hotspot and graph node jumps to the exact line in the Explorer.

Security/robustness fixes shipped with this release: Gemini API key is sent as a header and scrubbed from errors (it previously could be saved into chat history via an exception message); GitHub tokens are scrubbed from clone errors and removed from the cloned remote URL; SQLite connections are now closed; `REPOMIND_ALLOW_LOCAL_PATHS=0` disables server-path analysis for hosted deployments.

## Quick Start (Local Development)

### 1. Backend (FastAPI + SQLite)
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (React + Vite)
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

### 3. CLI Usage (Analyze Local or GitHub Repos Directly)
```bash
cd backend
python3 cli.py analyze /path/to/your/project                 # health, key findings, action plan
python3 cli.py analyze . --report report.md                  # full Markdown checklist
python3 cli.py analyze . --fail-under 70                     # exit code 2 if health < 70 (CI gate)
python3 cli.py compare /path/to/your/project https://github.com/owner/benchmark-repo
```

### 4. One-Command Docker Launch
```bash
cp .env.example .env
docker compose up --build
```

## Running Automated Backend Tests
```bash
cd backend
python3 -m unittest discover -s tests -v
```
