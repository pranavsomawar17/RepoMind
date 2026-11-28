import os
import re
import shutil
import subprocess
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse
import httpx
from app.core.config import settings

EXCLUDED_DIRS = {
    "node_modules", ".git", "dist", "build", ".next", ".nuxt", ".vite",
    "__pycache__", ".venv", "venv", "env", "vendor", "target", ".idea",
    ".vscode", "coverage", ".pytest_cache", ".mypy_cache", "out", "bin", "obj",
}

EXCLUDED_FILES = {
    "package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock",
    "cargo.lock", "go.sum", "composer.lock", "gemfile.lock", ".ds_store",
}

BINARY_EXTS = {
    "png", "jpg", "jpeg", "gif", "webp", "ico", "svg", "bmp", "pdf", "zip",
    "tar", "gz", "7z", "rar", "woff", "woff2", "ttf", "eot", "otf", "mp3",
    "mp4", "mov", "avi", "exe", "dll", "so", "dylib", "pyc", "class", "jar",
    "wasm", "db", "sqlite", "sqlite3", "pkl", "pt", "onnx",
}


class IngestionError(ValueError):
    """Raised when a repository URL or directory cannot be validated or fetched."""


def parse_github_url(raw: str) -> Tuple[str, str, str]:
    cleaned = (raw or "").strip()
    if not cleaned:
        raise IngestionError("Repository URL or local path cannot be empty.")

    if re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", cleaned):
        cleaned = f"https://github.com/{cleaned}"
    elif cleaned.lower().startswith("github.com/"):
        cleaned = f"https://{cleaned}"

    parsed = urlparse(cleaned)
    if parsed.hostname not in {"github.com", "www.github.com"}:
        raise IngestionError("Only github.com URLs or existing local folder paths are supported.")

    parts = [p for p in parsed.path.strip("/").split("/") if p]
    if len(parts) < 2:
        raise IngestionError("GitHub URL must include both owner and repository name.")

    owner = parts[0]
    repo = re.sub(r"\.git$", "", parts[1], flags=re.IGNORECASE)
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", owner) or not re.fullmatch(r"[A-Za-z0-9_.-]+", repo):
        raise IngestionError("Repository owner or name contains unsupported characters.")

    return owner, repo, f"https://github.com/{owner}/{repo}"


def is_excluded_path(rel_path: str) -> bool:
    parts = [p.lower() for p in Path(rel_path).parts]
    if any(p in EXCLUDED_DIRS for p in parts[:-1]):
        return True
    base = parts[-1] if parts else ""
    if base in EXCLUDED_FILES or base.endswith((".min.js", ".min.css", ".map")):
        return True
    ext = base.rsplit(".", 1)[1] if "." in base else ""
    return ext in BINARY_EXTS


def walk_local_directory(root_dir: Path, max_files: int = None) -> Dict[str, Any]:
    """Recursively walks a repository to arbitrary depth while filtering noisy/binary paths."""
    limit = max_files or settings.max_indexed_files
    files: List[Dict[str, str]] = []
    excluded_count = 0
    excluded_samples: List[str] = []
    max_depth_seen = 0

    all_candidates: List[Tuple[int, Path, str]] = []
    for current_root, dirnames, filenames in os.walk(root_dir):
        # Prune excluded directories in-place for speed on large repos
        kept_dirs = []
        for d in dirnames:
            if d.lower() in EXCLUDED_DIRS:
                excluded_count += 1
                if len(excluded_samples) < 8 and f"{d}/" not in excluded_samples:
                    excluded_samples.append(f"{d}/")
            else:
                kept_dirs.append(d)
        dirnames[:] = sorted(kept_dirs)

        for fname in sorted(filenames):
            full_path = Path(current_root) / fname
            rel_path = full_path.relative_to(root_dir).as_posix()
            if is_excluded_path(rel_path):
                excluded_count += 1
                continue
            try:
                size = full_path.stat().st_size
            except OSError:
                continue
            if size > settings.max_file_bytes:
                excluded_count += 1
                continue
            depth = len(Path(rel_path).parts)
            max_depth_seen = max(max_depth_seen, depth)
            # Prioritize README/manifests/entry points first, while keeping balanced coverage across all depths
            priority = _file_priority(rel_path)
            all_candidates.append((priority, full_path, rel_path))

    all_candidates.sort(key=lambda item: (-item[0], item[2]))
    for _, full_path, rel_path in all_candidates[:limit]:
        try:
            content = full_path.read_text(encoding="utf-8", errors="strict")
            if "\x00" in content:
                excluded_count += 1
                continue
            files.append({"path": rel_path, "content": content})
        except (UnicodeDecodeError, OSError):
            excluded_count += 1

    if not files:
        raise IngestionError("No readable text source files found after excluding binary and generated assets.")

    return {
        "files": files,
        "excluded_count": excluded_count,
        "excluded_samples": excluded_samples,
        "max_depth": max_depth_seen,
        "total_discovered": len(all_candidates) + excluded_count,
    }


def _file_priority(rel_path: str) -> int:
    lower = rel_path.lower()
    base = lower.rsplit("/", 1)[-1]
    if base in {"readme.md", "readme"}:
        return 100
    if base in {"package.json", "requirements.txt", "pyproject.toml", "go.mod", "cargo.toml", "dockerfile", "docker-compose.yml"}:
        return 95
    if base in {"main.py", "app.py", "index.ts", "index.tsx", "app.tsx", "main.tsx", "main.go", "main.rs", "server.ts", "server.js"}:
        return 90
    if any(k in lower for k in ("route", "api", "service", "model", "schema", "config", "test", "workflow")):
        return 75
    return 60


def ingest_local_path(local_path: str) -> Dict[str, Any]:
    root = Path(local_path).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        raise IngestionError(f"Local directory not found: {local_path}")

    walked = walk_local_directory(root)
    git_stats = _read_local_git_metadata(root)
    return {
        "id": f"local:{root.name.lower()}",
        "owner": "local",
        "name": root.name,
        "full_name": f"local/{root.name}",
        "url": str(root),
        "default_branch": git_stats.get("branch", "local"),
        "description": f"Local repository analyzed from {root.name}",
        "source_type": "local",
        "git_metadata": git_stats,
        **walked,
    }


def _git(root: Path, *args: str, timeout: int = 20) -> str:
    return subprocess.check_output(["git", "-C", str(root), *args], text=True, stderr=subprocess.DEVNULL, timeout=timeout)


def _read_local_git_metadata(root: Path) -> Dict[str, Any]:
    """Branch, commit count, recent commits, plus churn + authorship when there is enough history."""
    if not (root / ".git").exists():
        return {"has_git": False, "commit_count": 0, "branch": "local", "recent_commits": []}
    try:
        branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD").strip()
        count = int(_git(root, "rev-list", "--count", "HEAD").strip())
        log_out = _git(root, "log", "-n", "10", "--pretty=format:%h|%an|%ad|%s", "--date=short")
        commits = []
        for line in log_out.splitlines():
            parts = line.split("|", 3)
            if len(parts) == 4:
                commits.append({"hash": parts[0], "author": parts[1], "date": parts[2], "message": parts[3]})
        meta: Dict[str, Any] = {"has_git": True, "branch": branch, "commit_count": count, "recent_commits": commits}
        meta.update(_git_history_stats(root, count))
        return meta
    except Exception:
        return {"has_git": True, "commit_count": 0, "branch": "main", "recent_commits": []}


def _git_history_stats(root: Path, commit_count: int) -> Dict[str, Any]:
    """File churn (last 180 days) and author distribution. Skipped when history is too short to mean anything."""
    if commit_count < 5:
        return {}
    stats: Dict[str, Any] = {}
    try:
        names = _git(root, "log", "--since=180.days", "--name-only", "--pretty=format:", "-n", "1500", timeout=30)
        churn = Counter(n.strip() for n in names.splitlines() if n.strip())
        stats["churn"] = dict(churn.most_common(120))
    except Exception:
        pass
    try:
        out = _git(root, "log", "-n", "2000", "--pretty=format:%an|%ad", "--date=short", timeout=30)
        rows = [r.split("|", 1) for r in out.splitlines() if "|" in r]
        authors = Counter(r[0] for r in rows)
        stats["authors"] = [{"name": n, "commits": c} for n, c in authors.most_common(8)]
        stats["last_commit_date"] = rows[0][1] if rows else ""
        stats["first_commit_date"] = rows[-1][1] if rows else ""
    except Exception:
        pass
    return stats


def _scrub(text: str, secret: str) -> str:
    return text.replace(secret, "***") if secret else text


def ingest_repository(source: str, github_token: Optional[str] = None, branch_override: Optional[str] = None) -> Dict[str, Any]:
    """Ingests either a local directory path or a GitHub URL (using git clone --depth 1 with GitHub API metadata)."""
    candidate_path = Path(source).expanduser()
    if candidate_path.exists() and candidate_path.is_dir():
        if not settings.allow_local_paths:
            raise IngestionError("Analyzing local server paths is disabled (REPOMIND_ALLOW_LOCAL_PATHS=0). Use a GitHub URL.")
        return ingest_local_path(str(candidate_path))

    owner, repo, canonical_url = parse_github_url(source)
    token = (github_token or settings.github_token or "").strip()

    # Fetch repo metadata from GitHub API
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "RepoMind/2.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    meta: Dict[str, Any] = {}
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.get(f"https://api.github.com/repos/{owner}/{repo}", headers=headers)
            if resp.status_code == 404:
                raise IngestionError(f"Repository '{owner}/{repo}' not found or private. Provide a GitHub token if private.")
            if resp.status_code == 403:
                raise IngestionError("GitHub API rate limit exceeded. Add a GITHUB_TOKEN in .env or Settings.")
            if resp.is_success:
                meta = resp.json()
    except httpx.HTTPError as exc:
        raise IngestionError(f"Network error contacting GitHub: {exc}") from exc

    branch = branch_override or meta.get("default_branch") or "main"
    clone_root = Path(settings.workspace_dir) / f"{owner}__{repo}"
    if clone_root.exists():
        shutil.rmtree(clone_root, ignore_errors=True)
    clone_root.parent.mkdir(parents=True, exist_ok=True)

    clone_url = f"https://{token}@github.com/{owner}/{repo}.git" if token else f"{canonical_url}.git"
    cmd = ["git", "clone", "--depth", str(settings.clone_depth), "--branch", branch, clone_url, str(clone_root)]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
    except subprocess.TimeoutExpired as exc:
        raise IngestionError(f"git clone of {owner}/{repo} timed out after 120s.") from exc
    if proc.returncode != 0:
        raise IngestionError(f"git clone failed for {owner}/{repo}: {_scrub(proc.stderr.strip(), token)[:300]}")
    if token:  # don't leave the PAT sitting in the workspace's remote URL
        subprocess.run(["git", "-C", str(clone_root), "remote", "set-url", "origin", f"{canonical_url}.git"], capture_output=True, text=True)

    walked = walk_local_directory(clone_root)
    git_meta = _read_local_git_metadata(clone_root)
    return {
        "id": f"gh:{owner.lower()}/{repo.lower()}",
        "owner": owner,
        "name": repo,
        "full_name": f"{owner}/{repo}",
        "url": canonical_url,
        "default_branch": branch,
        "description": meta.get("description") or "",
        "stars": meta.get("stargazers_count", 0),
        "forks": meta.get("forks_count", 0),
        "license": (meta.get("license") or {}).get("spdx_id", "Unspecified"),
        "source_type": "github",
        "git_metadata": git_meta,
        **walked,
    }
