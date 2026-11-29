🧠 RepoMind — AI-Powered GitHub Repository Intelligence Platform

<p align="center">
<img src="https://img.shields.io/badge/Version-2.1-15803d?style=for-the-badge" alt="Version 2.1">
<img src="https://img.shields.io/badge/Python-3.11+-3776AB?style=for-the-badge&logo=python&logoColor=white" alt="Python">
<img src="https://img.shields.io/badge/FastAPI-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI">
<img src="https://img.shields.io/badge/React-18-61DAFB?style=for-the-badge&logo=react&logoColor=black" alt="React">
<img src="https://img.shields.io/badge/TypeScript-5-3178C6?style=for-the-badge&logo=typescript&logoColor=white" alt="TypeScript">
<img src="https://img.shields.io/badge/SQLite-003B57?style=for-the-badge&logo=sqlite&logoColor=white" alt="SQLite">
<img src="https://img.shields.io/badge/Docker-Compose-2496ED?style=for-the-badge&logo=docker&logoColor=white" alt="Docker">
</p>

<p align="center">
<b>Understand your codebase. Identify risks. Know exactly what to fix next.</b>
</p>

<p align="center">
RepoMind is an AI-powered developer intelligence platform that transforms GitHub repositories into actionable engineering insights.
</p>

<p align="center">
Built with FastAPI, Python AST, SQLite, React, TypeScript, and Docker.
</p>

📸 Application Preview
🏠 Repository Intelligence Dashboard

<p align="center">
<img src="docs/screenshots/overview.png" alt="RepoMind Dashboard" width="100%">
</p>

🕸️ Interactive Architecture & Dependency Map

<p align="center">
<img src="docs/screenshots/dependency_map.png" alt="Interactive Dependency Map" width="100%">
</p>

🔍 Interactive Code Explorer & File Intelligence

<p align="center">
<img src="docs/screenshots/git_hub_inspect.png" alt="Code Explorer" width="100%">
</p>

⚖️ Head-to-Head Repository Comparison

<p align="center">
<img src="docs/screenshots/compare_repo.png" alt="Repository Comparison" width="100%">
</p>

## 🚀 What's New in v2.1 — Insights Engine

RepoMind v2.1 shifts from passive codebase summaries to telling you **what to fix next**:

- 🎯 **Health Score (0–100, A–E) (`insights.py`, `health_model.py`):** Weighted scoring across Security, Maintainability, Testing, Architecture, Documentation, and DevOps.
- 🛠️ **Prioritized Action Plan (`action_plan.py`):** Every recommendation includes priority (`P0–P3`), effort (`S/M/L`), estimated health gain, `file:line` evidence, and **tailored copy-paste starters** (GitHub Actions workflow from your real manifests/tests, `.env.example` from env vars read in code, test skeletons for your riskiest untested module, and README sections).
- 🔥 **Hotspot Detection:** Ranks files by `complexity × size × findings × dependents × recent git churn`.
- 📐 **Real Code Metrics (`metrics.py`):** Exact cyclomatic complexity and function length for Python via AST, brace-matched approximations for JS/TS/Go/Rust/Java, plus docstring/comment coverage.
- 🔁 **Architecture Checks:** Circular import detection via Tarjan's Strongly Connected Components (SCC), isolated/unused file detection, over-connected module alerts, and an interactive dependency graph.
- 🧪 **Test-Gap & Dependency Hygiene:** Surfaces modules no test references, unpinned/loose versions, and dev tools misplaced in runtime dependencies.
- 📈 **Progress Tracking & Export (`report.py`):** Every scan is stored in SQLite — re-scan to track health deltas, see resolved vs. introduced findings, tick off actions in the UI, and export a Markdown checklist report.
- 🔇 **Inline Suppressions:** Silence intentional patterns using `# repomind:ignore` on a line or `repomind:ignore-file` in a file's first 5 lines.
- 🎨 **Redesigned UI:** Clean forest-green, tangerine-yellow, and ivory palette where every finding, hotspot, and graph node jumps directly to the exact line in the Explorer.

---

## 🧩 Core Capabilities

| Module | File | What It Does |
| :--- | :--- | :--- |
| 📥 **Server-Side Ingestion** | `backend/app/services/ingestion.py` | Shallow `git clone` (depth controlled by `REPOMIND_CLONE_DEPTH`, default `100` for churn/authorship) and arbitrary-depth local directory traversal (3, 5, 10+ levels), auto-excluding `node_modules/`, `.git/`, lockfiles, and binaries. |
| 🧬 **AST & Multi-Language Analyzer** | `backend/app/services/analyzer.py` | Extracts classes, functions, imports, HTTP endpoints, environment variables, dependency graphs, execution flows, and a 10-part grounded project brief. |
| 🎓 **Resume & Portfolio Grader** | `backend/app/services/evaluator.py` | Scores practical & portfolio readiness (`0–100`), generates grounded resume bullets from actual code, recommends missing features, and prepares project-defense interview questions. |
| 🛡️ **Deep Issue Scanner** | `backend/app/services/evaluator.py` | Flags SQL string interpolation, XSS sinks, hardcoded secrets, `eval`/`exec`, bare `except:`, Python AST mutable defaults, and overly long functions with exact `file:line` citations. |
| ⚖️ **Head-to-Head Repo Judge** | `backend/app/services/comparator.py` | Compares two repositories side-by-side with an overlapping radar chart, composite verdict, capability gap matrix, and concrete adoption recommendations. |
| 💬 **Grounded RAG Chat** | `backend/app/services/chat_engine.py` | Persistent per-repo SQLite chat with clickable `file:line` citations, strict anti-hallucination admission when info isn't in the repo, and optional **Gemini 2.0 Flash** upgrade. |

---

## 🗂️ Project Structure

```text
RepoMind/
├── backend/
│   ├── app/
│   │   ├── core/config.py              # Environment & app settings
│   │   ├── db/database.py              # SQLite persistence (scans, files, chats)
│   │   ├── models/schemas.py           # Pydantic request/response schemas
│   │   ├── services/
│   │   │   ├── ingestion.py            # Git clone & local directory walker
│   │   │   ├── analyzer.py             # AST & multi-language parser
│   │   │   ├── metrics.py              # Cyclomatic complexity & docstring coverage
│   │   │   ├── health_model.py         # 6-axis health & grade model
│   │   │   ├── insights.py             # Hotspots, circular imports, test gaps
│   │   │   ├── action_plan.py          # P0–P3 recommendations & copy-paste starters
│   │   │   ├── evaluator.py            # Issue scanner, portfolio grader & interview prep
│   │   │   ├── comparator.py           # Head-to-head repository judge
│   │   │   ├── chat_engine.py          # Grounded RAG + optional Gemini chat
│   │   │   └── report.py               # Markdown checklist exporter
│   │   └── main.py                     # FastAPI REST endpoints
│   ├── cli.py                          # Standalone CLI & CI gate
│   ├── tests/                          # test_repomind.py & test_insights.py
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   ├── src/
│   │   ├── api/client.ts               # Typed REST API client
│   │   ├── components/ui.tsx           # Shared UI primitives & charts
│   │   ├── types/index.ts              # TypeScript interfaces
│   │   ├── views/                      # Overview, Action Plan, Findings, Architecture,
│   │   │                               # Explorer, Ask AI, Portfolio, Compare, History, Import
│   │   └── App.tsx
│   └── Dockerfile
├── docs/screenshots/                   # README screenshots
├── docker-compose.yml
└── README.md
```

---

## 🔐 Security & Robustness Hardening (v2.1)

- 🔑 **API Key Protection:** Gemini API keys are sent via HTTP headers and scrubbed from error messages so credentials are never saved into chat history or logs.
- 🧹 **Token Hygiene:** GitHub tokens are stripped from clone errors and removed from cloned `.git` remote URLs immediately after cloning.
- 🗄️ **Clean Resource Management:** SQLite connections are explicitly closed after operations.
- 🧱 **Hosted Deployment Guardrail:** Set `REPOMIND_ALLOW_LOCAL_PATHS=0` to disable local server-path analysis in hosted deployments.

---

## ⚡ Quick Start

### 1. 🐳 One-Command Docker Launch (Recommended)
```bash
git clone https://github.com/pranavsomawar17/RepoMind.git
cd RepoMind
cp .env.example .env
docker compose up --build
```
- **Web App:** `http://localhost:5173`
- **API & Swagger Docs:** `http://localhost:8000/docs`

### 2. 💻 Local Development

**Backend (FastAPI + SQLite):**
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

**Frontend (React + TypeScript + Vite):**
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.

---

## 🖥️ CLI Usage & CI Quality Gate

```bash
cd backend

# Health score, key findings, and prioritized action plan
python3 cli.py analyze /path/to/your/project

# Full Markdown checklist report
python3 cli.py analyze . --report report.md

# CI gate — exits with code 2 if health < 70
python3 cli.py analyze . --fail-under 70

# Compare two repositories head-to-head
python3 cli.py compare /path/to/your/project https://github.com/owner/benchmark-repo
```

---

## ⚙️ Configuration (`.env`)

| Variable | Default | Purpose |
| :--- | :--- | :--- |
| `GITHUB_TOKEN` | *(empty)* | Optional PAT for private repos and 5,000 req/hr GitHub rate limits. |
| `GEMINI_API_KEY` | *(empty)* | Optional key to upgrade local grounded RAG chat to live Gemini 2.0 Flash. |
| `REPOMIND_CLONE_DEPTH` | `100` | Git shallow clone depth used for commit churn and authorship hotspots. |
| `REPOMIND_ALLOW_LOCAL_PATHS` | `1` | Set to `0` in hosted deployments to disallow local server-path analysis. |

---

## 🧪 Running Automated Tests

```bash
cd backend
python3 -m unittest discover -s tests -v
```

---

## 🛠️ Tech Stack

- **Backend:** Python 3.11+, FastAPI, Pydantic, SQLite, Python `ast`, `httpx`, `uvicorn`
- **Frontend:** React 18, TypeScript, Vite, Tailwind CSS, Lucide Icons
- **DevOps:** Docker, Docker Compose, CI-ready CLI
