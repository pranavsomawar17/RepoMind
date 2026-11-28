import ast
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from app.services.insights import build_insights, detect_tech_stack
from app.services.metrics import compute_file_metrics

EXT_TO_LANG = {
    "py": "Python", "js": "JavaScript", "mjs": "JavaScript", "cjs": "JavaScript",
    "jsx": "React JSX", "ts": "TypeScript", "tsx": "TypeScript JSX",
    "go": "Go", "rs": "Rust", "java": "Java", "kt": "Kotlin", "rb": "Ruby",
    "php": "PHP", "cs": "C#", "cpp": "C++", "c": "C", "h": "C/C++",
    "html": "HTML", "css": "CSS", "scss": "SCSS", "sql": "SQL",
    "json": "JSON", "yml": "YAML", "yaml": "YAML", "toml": "TOML",
    "md": "Markdown", "sh": "Shell",
}


# Matches tests/, __tests__/, test_*.py, *_test.go, *.test.ts, *.spec.tsx ... but not "latest.py" or "inspector.js"
_TEST_PATH_RE = re.compile(r"(?:^|/)(?:tests?|__tests__|specs?|e2e)/|(?:^|/)test_[^/]+$|_tests?\.\w+$|\.(?:test|spec)\.\w+$|(?:^|/)conftest\.py$")


def detect_language(path: str) -> str:
    base = Path(path).name.lower()
    if base == "dockerfile" or base.startswith("dockerfile."):
        return "Docker"
    if base == "makefile":
        return "Shell"
    if "." not in base:
        return "Other"
    return EXT_TO_LANG.get(base.rsplit(".", 1)[1], "Other")


def extract_symbols_and_imports(content: str, lang: str) -> Tuple[List[Dict[str, Any]], List[str]]:
    symbols: List[Dict[str, Any]] = []
    imports: Set[str] = set()

    if lang == "Python":
        try:
            tree = ast.parse(content)
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    symbols.append({"kind": "class", "name": node.name, "line": node.lineno})
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    symbols.append({"kind": "function", "name": node.name, "line": node.lineno})
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        imports.add(alias.name)
                elif isinstance(node, ast.ImportFrom) and node.module:
                    imports.add(node.module)
            symbols.sort(key=lambda s: s["line"])
            return symbols, sorted(imports)
        except SyntaxError:
            pass  # Fall through to regex extraction for partial/template Python files

    for idx, line in enumerate(content.splitlines(), start=1):
        if lang == "Python":
            if m := re.match(r"^\s*class\s+([A-Za-z_][A-Za-z0-9_]*)", line):
                symbols.append({"kind": "class", "name": m.group(1), "line": idx})
            elif m := re.match(r"^\s*(?:async\s+)?def\s+([A-Za-z_][A-Za-z0-9_]*)", line):
                symbols.append({"kind": "function", "name": m.group(1), "line": idx})
            if m := re.match(r"^\s*from\s+([A-Za-z0-9_.]+)\s+import", line):
                imports.add(m.group(1))
            elif m := re.match(r"^\s*import\s+([A-Za-z0-9_.]+)", line):
                imports.add(m.group(1))
        elif lang in {"JavaScript", "TypeScript", "React JSX", "TypeScript JSX"}:
            if m := re.match(r"^\s*(?:export\s+)?(?:default\s+)?class\s+([A-Za-z_][A-Za-z0-9_]*)", line):
                symbols.append({"kind": "class", "name": m.group(1), "line": idx})
            elif m := re.match(r"^\s*(?:export\s+)?interface\s+([A-Za-z_][A-Za-z0-9_]*)", line):
                symbols.append({"kind": "interface", "name": m.group(1), "line": idx})
            elif m := re.match(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?function\s+([A-Za-z_][A-Za-z0-9_]*)", line):
                symbols.append({"kind": "function", "name": m.group(1), "line": idx})
            elif m := re.match(r"^\s*(?:export\s+)?const\s+([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(?:async\s*)?(?:\(|create\()", line):
                symbols.append({"kind": "function", "name": m.group(1), "line": idx})
            if m := re.search(r"from\s+['\"]([^'\"]+)['\"]", line):
                imports.add(m.group(1))
            elif m := re.search(r"require\(['\"]([^'\"]+)['\"]\)", line):
                imports.add(m.group(1))
        elif lang == "Go":
            if m := re.match(r"^\s*type\s+([A-Za-z_][A-Za-z0-9_]*)\s+struct", line):
                symbols.append({"kind": "struct", "name": m.group(1), "line": idx})
            elif m := re.match(r"^\s*func\s+(?:\([^)]+\)\s*)?([A-Za-z_][A-Za-z0-9_]*)\s*\(", line):
                symbols.append({"kind": "function", "name": m.group(1), "line": idx})
            if m := re.match(r'^\s*"([^"]+)"', line):
                imports.add(m.group(1))
        elif lang == "Rust":
            if m := re.match(r"^\s*(?:pub\s+)?struct\s+([A-Za-z_][A-Za-z0-9_]*)", line):
                symbols.append({"kind": "struct", "name": m.group(1), "line": idx})
            elif m := re.match(r"^\s*(?:pub\s+)?(?:async\s+)?fn\s+([A-Za-z_][A-Za-z0-9_]*)", line):
                symbols.append({"kind": "function", "name": m.group(1), "line": idx})
            if m := re.match(r"^\s*use\s+([A-Za-z0-9_:]+)", line):
                imports.add(m.group(1))

    return symbols, sorted(imports)


def extract_endpoints(content: str) -> List[Dict[str, Any]]:
    endpoints = []
    for idx, line in enumerate(content.splitlines(), start=1):
        if m := re.search(r"@(?:app|router)\.(get|post|put|delete|patch)\(\s*[\"']([^\"']+)[\"']", line, re.IGNORECASE):
            endpoints.append({"method": m.group(1).upper(), "path": m.group(2), "line": idx})
        elif m := re.search(r"(?:app|router)\.(get|post|put|delete|patch)\(\s*[\"']([^\"']+)[\"']", line, re.IGNORECASE):
            endpoints.append({"method": m.group(1).upper(), "path": m.group(2), "line": idx})
        elif m := re.search(r"http\.HandleFunc\(\s*[\"']([^\"']+)[\"']", line):
            endpoints.append({"method": "HTTP", "path": m.group(1), "line": idx})
    return endpoints


_ENV_RE = re.compile(
    r"(?:os\.getenv|os\.Getenv|process\.env\.|import\.meta\.env\.)\(?[\"']?([A-Z][A-Z0-9_]{2,})[\"']?\)?"
    r"|os\.environ(?:\.get)?[\[(]\s*[\"']([A-Z][A-Z0-9_]{2,})[\"']"
)


def extract_env_vars(content: str) -> List[str]:
    """Names of environment variables read by the code (skips files/lines marked repomind:ignore)."""
    if "repomind:ignore-file" in "\n".join(content.splitlines()[:5]):
        return []
    found = set()
    for line in content.splitlines():
        if "repomind:ignore" in line:
            continue
        for m in _ENV_RE.finditer(line):
            found.add(m.group(1) or m.group(2))
    return sorted(found)


def classify_file_role(path: str, lang: str, endpoints: List[Dict[str, Any]]) -> str:
    lower = path.lower()
    base = Path(lower).name
    if base.startswith("readme") or lang == "Markdown":
        return "Documentation"
    if ".github/workflows" in lower:
        return "CI/CD"
    if base in {"package.json", "requirements.txt", "pyproject.toml", "go.mod", "cargo.toml", "tsconfig.json", "dockerfile", "docker-compose.yml"} or "config" in lower:
        return "Configuration"
    if _TEST_PATH_RE.search(lower):
        return "Test Suite"
    if re.search(r"(^|/)(main|app|index|server)\.(py|ts|tsx|js|jsx|go|rs)$", lower):
        return "Entry Point"
    if endpoints or any(k in lower for k in ("route", "controller", "api")):
        return "API / Routing"
    if any(k in lower for k in ("model", "schema", "db", "repo", "database", "store")):
        return "Data & State"
    if any(k in lower for k in ("component", "page", "view")) or "JSX" in lang:
        return "UI Component"
    if any(k in lower for k in ("service", "worker", "engine", "middleware", "proxy", "hook", "util", "evaluator", "analyzer")):
        return "Core Logic"
    return "Module"


def parse_dependencies(files: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    deps: List[Dict[str, str]] = []
    for f in files:
        name = Path(f["path"]).name.lower()
        if name == "package.json":
            try:
                data = json.loads(f["content"])
                for k, v in (data.get("dependencies") or {}).items():
                    deps.append({"name": k, "version": str(v), "kind": "runtime", "source": f["path"]})
                for k, v in (data.get("devDependencies") or {}).items():
                    deps.append({"name": k, "version": str(v), "kind": "dev", "source": f["path"]})
            except Exception:
                pass
        elif name == "requirements.txt":
            for line in f["content"].splitlines():
                clean = line.strip()
                if not clean or clean.startswith("#"):
                    continue
                if m := re.match(r"^([A-Za-z0-9_.\-\[\]]+)\s*([=<>!~]+.+)?$", clean):
                    deps.append({"name": m.group(1), "version": (m.group(2) or "latest").strip(), "kind": "runtime", "source": f["path"]})
        elif name == "go.mod":
            for line in f["content"].splitlines():
                if m := re.match(r"^\s*([a-z0-9.\-_/]+\.[a-z0-9.\-_/]+)\s+(v[0-9.]+)", line, re.IGNORECASE):
                    deps.append({"name": m.group(1), "version": m.group(2), "kind": "runtime", "source": f["path"]})
    return deps


def build_dependency_edges(files: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    edges = []
    seen = set()
    all_paths = [f["path"] for f in files]

    for src in files:
        for imp in src["imports"]:
            target = None
            if imp.startswith("."):
                base_dir = src["path"].rsplit("/", 1)[0] if "/" in src["path"] else ""
                segments = (base_dir.split("/") if base_dir else []) + imp.split("/")
                resolved: List[str] = []
                for seg in segments:
                    if seg in {"", "."}:
                        continue
                    if seg == "..":
                        if resolved:
                            resolved.pop()
                    else:
                        resolved.append(seg)
                cand = "/".join(resolved)
                target = next((p for p in all_paths if p == cand or re.sub(r"\.[^.]+$", "", p) == cand or re.sub(r"/index\.[^.]+$", "", p) == cand), None)
            else:
                slash_imp = imp.replace(".", "/")
                target = next(
                    (
                        p for p in all_paths
                        if re.sub(r"\.[^.]+$", "", p) == slash_imp
                        or re.sub(r"\.[^.]+$", "", p).endswith("/" + slash_imp)
                        or p.startswith(slash_imp + "/")
                    ),
                    None,
                )
            if target and target != src["path"]:
                key = (src["path"], target)
                if key not in seen:
                    seen.add(key)
                    edges.append({"from": src["path"], "to": target, "label": imp})
    return edges


def analyze_repository(ingested: Dict[str, Any]) -> Tuple[Dict[str, Any], List[Dict[str, Any]]]:
    """Produces full grounded analysis metadata + enriched file records."""
    from app.services.evaluator import evaluate_repository

    enriched_files: List[Dict[str, Any]] = []
    lang_totals: Dict[str, int] = {}
    total_lines = 0

    for raw in ingested["files"]:
        content = raw["content"]
        path = raw["path"]
        lang = detect_language(path)
        lines_count = len(content.splitlines())
        total_lines += lines_count
        lang_totals[lang] = lang_totals.get(lang, 0) + lines_count
        symbols, imports = extract_symbols_and_imports(content, lang)
        endpoints = extract_endpoints(content)
        role = classify_file_role(path, lang, endpoints)
        env_vars = [] if role == "Test Suite" else extract_env_vars(content)
        metrics = compute_file_metrics(content, lang, symbols)
        enriched_files.append({
            "metrics": metrics,
            "path": path,
            "name": Path(path).name,
            "dir": path.rsplit("/", 1)[0] if "/" in path else "(root)",
            "lang": lang,
            "role": role,
            "lines_count": lines_count,
            "symbols": symbols,
            "imports": imports,
            "endpoints": endpoints,
            "env_vars": env_vars,
            "content": content,
        })

    languages = [
        {"name": name, "lines": lines, "pct": round((lines / total_lines) * 100, 1) if total_lines else 0.0}
        for name, lines in sorted(lang_totals.items(), key=lambda x: -x[1])
    ]

    dependencies = parse_dependencies(enriched_files)
    edges = build_dependency_edges(enriched_files)
    in_degree: Dict[str, int] = {f["path"]: 0 for f in enriched_files}
    for e in edges:
        in_degree[e["to"]] = in_degree.get(e["to"], 0) + 1

    entry_points = [
        f["path"] for f in enriched_files
        if f["role"] == "Entry Point" or re.search(r"(^|/)(main|app|index|server)\.(py|ts|tsx|js|jsx|go|rs)$", f["path"], re.IGNORECASE)
    ]

    core_modules = sorted(
        [f for f in enriched_files if f["lang"] not in {"Markdown", "JSON", "YAML", "Docker"}],
        key=lambda f: (in_degree.get(f["path"], 0) * 2 + len(f["symbols"])),
        reverse=True,
    )[:8]

    folders_map: Dict[str, Dict[str, Any]] = {}
    for f in enriched_files:
        top = f["path"].split("/", 1)[0] if "/" in f["path"] else "(root)"
        entry = folders_map.setdefault(top, {"name": top, "files": [], "lines": 0, "roles": set()})
        entry["files"].append(f["path"])
        entry["lines"] += f["lines_count"]
        entry["roles"].add(f["role"])
    folders = sorted(
        [
            {"name": d["name"], "file_count": len(d["files"]), "lines": d["lines"], "roles": sorted(d["roles"]), "files": d["files"]}
            for d in folders_map.values()
        ],
        key=lambda x: -x["lines"],
    )

    all_endpoints = [{**ep, "file": f["path"]} for f in enriched_files for ep in f["endpoints"]]
    all_env_vars = sorted({v for f in enriched_files for v in f["env_vars"]})

    # Run evaluator (Resume/Portfolio Grader, Deep Issues, Missing Features, Interview Prep)
    evaluation = evaluate_repository(ingested, enriched_files, dependencies, edges, all_endpoints, all_env_vars)

    insights = build_insights(ingested, enriched_files, edges, evaluation["issues"], dependencies, all_endpoints, all_env_vars, evaluation["missing_features"])
    issue_counts: Dict[str, int] = {}
    for i in evaluation["issues"]:
        issue_counts[i["file"]] = issue_counts.get(i["file"], 0) + 1
    for f in enriched_files:
        f["fan_in"] = insights["fan_in"].get(f["path"], 0)
        f["fan_out"] = insights["fan_out"].get(f["path"], 0)
        f["issue_count"] = issue_counts.get(f["path"], 0)
        f["risk"] = insights["file_risk"].get(f["path"], 0)

    intro = _build_project_intro(ingested, enriched_files, languages, dependencies, folders, entry_points, core_modules, all_endpoints, all_env_vars, edges)
    execution_flow = _build_execution_flow(enriched_files, entry_points, all_endpoints)
    learning_path = _build_learning_path(enriched_files, entry_points, core_modules, dependencies)
    suggestions = _build_smart_suggestions(ingested, entry_points, core_modules, evaluation["issues"], all_endpoints, insights)

    # Strip raw file contents from analysis JSON (contents live in repo_files table)
    files_meta = [
        {k: v for k, v in f.items() if k != "content"}
        for f in enriched_files
    ]

    analysis = {
        "id": ingested["id"],
        "owner": ingested["owner"],
        "name": ingested["name"],
        "full_name": ingested["full_name"],
        "url": ingested["url"],
        "default_branch": ingested["default_branch"],
        "description": ingested.get("description", ""),
        "source_type": ingested["source_type"],
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
        "total_lines": total_lines,
        "max_depth": ingested.get("max_depth", 1),
        "excluded_count": ingested.get("excluded_count", 0),
        "excluded_samples": ingested.get("excluded_samples", []),
        "git_metadata": ingested.get("git_metadata", {}),
        "languages": languages,
        "dependencies": dependencies,
        "edges": edges,
        "entry_points": entry_points,
        "core_modules": [m["path"] for m in core_modules],
        "folders": folders,
        "endpoints": all_endpoints,
        "env_vars": all_env_vars,
        "files_meta": files_meta,
        "intro": intro,
        "execution_flow": execution_flow,
        "learning_path": learning_path,
        "suggestions": suggestions,
        "quality_score": evaluation["quality_score"],
        "insights": insights,
        "issues": evaluation["issues"],
        "resume_audit": evaluation["resume_audit"],
        "missing_features": evaluation["missing_features"],
        "interview_questions": evaluation["interview_questions"],
    }
    return analysis, enriched_files


def _readme_blurb(content: str, limit: int = 280) -> str:
    """First real prose paragraph of a README as plain text (no markdown, badges, bullets or code), cut at a sentence."""
    paragraph: list = []
    in_code = False
    for raw in content.splitlines():
        line = raw.strip()
        if line.startswith("```"):
            in_code = not in_code
            continue
        if in_code or line.startswith(("#", "![", "[![", "<", "|", "- ", "* ", ">")):
            if paragraph:
                break
            continue
        if not line:
            if paragraph:
                break
            continue
        paragraph.append(line)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", " ".join(paragraph))
    text = re.sub(r"[*_`]+", "", text).strip()
    if len(text) > limit:
        cut = text[:limit]
        stop = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
        text = cut[:stop + 1] if stop > 80 else cut.rsplit(" ", 1)[0] + "…"
    return text


def _build_project_intro(repo, files, languages, deps, folders, entry_points, core_modules, endpoints, env_vars, edges) -> Dict[str, Any]:
    primary_lang = languages[0]["name"] if languages else "Multi-language"
    readme = next((f for f in files if f["name"].lower().startswith("readme")), None)
    readme_summary = ""
    if readme:
        readme_summary = _readme_blurb(readme["content"])

    dep_names = {d["name"].lower() for d in deps}
    if any(k in dep_names for k in ("fastapi", "flask", "django", "express")):
        arch_pattern = "Layered REST API & Service Architecture"
    elif any(k in dep_names for k in ("react", "next", "vue", "svelte")):
        arch_pattern = "Component-Driven Reactive Frontend Architecture"
    elif primary_lang == "Go":
        arch_pattern = "Idiomatic Go Package-Layered Architecture"
    else:
        arch_pattern = "Modular Multi-File Architecture"

    key_features = []
    if endpoints:
        key_features.append(f"Exposes {len(endpoints)} HTTP endpoint(s): " + ", ".join(f"{e['method']} {e['path']}" for e in endpoints[:4]))
    if any(f["role"] == "Test Suite" for f in files):
        key_features.append("Includes automated test files to validate core behavior.")
    if any(f["name"].lower() == "dockerfile" for f in files):
        key_features.append("Provides containerized deployment configuration via Dockerfile.")
    for m in core_modules[:3]:
        sym_preview = ", ".join(s["name"] for s in m["symbols"][:3]) or m["role"]
        key_features.append(f"Core module `{m['path']}` implementing {sym_preview}.")

    setup_steps = []
    if readme:
        blocks = re.findall(r"```(?:bash|sh|shell)?\n([\s\S]*?)```", readme["content"])
        if blocks:
            setup_steps.append({"source": readme["path"], "command": blocks[0].strip()})
    if not setup_steps:
        if any(f["name"] == "requirements.txt" for f in files):
            setup_steps.append({"source": "requirements.txt", "command": "python -m venv .venv && source .venv/bin/activate\npip install -r requirements.txt"})
        elif any(f["name"] == "package.json" for f in files):
            setup_steps.append({"source": "package.json", "command": "npm install\nnpm run dev"})
        elif any(f["name"] == "go.mod" for f in files):
            setup_steps.append({"source": "go.mod", "command": "go mod tidy\ngo run ./..."})

    tech_stack = detect_tech_stack(deps, files)
    return {
        "tech_stack": tech_stack,
        "overview": f"{repo['full_name']} is a {primary_lang} repository with {len(files)} indexed files ({sum(f['lines_count'] for f in files):,} LOC, up to {repo.get('max_depth', 1)} directory levels deep). {repo.get('description') or readme_summary or 'It organizes source code into modular layers with clear entry points.'}",
        "purpose": readme_summary or repo.get("description") or f"Structured {primary_lang} software project centered on {entry_points[0] if entry_points else files[0]['path']}.",
        "problems_solved": [
            f"Organizes {primary_lang} logic into {len(folders)} cleanly separated top-level directory boundary(ies).",
            f"Connects modules through {len(edges)} explicit internal dependency edge(s) for maintainability.",
            f"Externalizes runtime configuration across {len(env_vars)} environment variable(s)." if env_vars else "Uses deterministic manifest-based dependency configuration.",
        ],
        "key_features": key_features[:6],
        "architecture_pattern": arch_pattern,
        "architecture_explanation": f"Follows a {arch_pattern}. Execution begins at {', '.join(entry_points[:3]) or 'the root module'} and fans out across {len(edges)} internal import edges.",
        "folder_explanations": [
            {"name": d["name"], "file_count": d["file_count"], "lines": d["lines"], "summary": f"{d['file_count']} file(s) ({d['lines']} LOC) covering {', '.join(d['roles'])}."}
            for d in folders
        ],
        "important_modules": [
            {"path": m["path"], "role": m["role"], "lines": m["lines_count"], "symbols": [s["name"] for s in m["symbols"][:5]]}
            for m in core_modules[:6]
        ],
        "setup_steps": setup_steps,
        "use_cases": [
            f"Production or reference {primary_lang} service implementing {arch_pattern.lower()}.",
            f"Extensible base for building new features around {core_modules[0]['path'] if core_modules else 'core modules'}.",
            "Rapid developer onboarding and architectural auditing.",
        ],
    }


def _build_execution_flow(files, entry_points, endpoints) -> List[Dict[str, Any]]:
    steps = []
    if entry_points:
        ef = next((f for f in files if f["path"] == entry_points[0]), files[0])
        steps.append({"step": 1, "title": "Application Bootstrap", "file": ef["path"], "detail": f"Starts in {ef['path']} ({ef['lang']}) initializing app wiring and top-level handlers."})
    if cfg := next((f for f in files if f["role"] == "Configuration" and not f["name"].endswith((".json", ".txt"))), None):
        steps.append({"step": len(steps) + 1, "title": "Configuration Loading", "file": cfg["path"], "detail": f"Loads environment settings ({', '.join(cfg['env_vars'][:4]) or 'defaults'}) from {cfg['path']}."})
    if endpoints:
        steps.append({"step": len(steps) + 1, "title": "HTTP Route Dispatch", "file": endpoints[0]["file"], "detail": "Dispatches incoming requests to routes such as " + ", ".join(f"{e['method']} {e['path']}" for e in endpoints[:3]) + "."})
    if logic := next((f for f in files if f["role"] in {"Core Logic", "UI Component"}), None):
        steps.append({"step": len(steps) + 1, "title": "Core Domain Execution", "file": logic["path"], "detail": f"Executes primary business logic in {logic['path']}."})
    if data := next((f for f in files if f["role"] == "Data & State"), None):
        steps.append({"step": len(steps) + 1, "title": "State & Persistence", "file": data["path"], "detail": f"Manages models, schemas, or persistence in {data['path']}."})
    return steps


def _build_learning_path(files, entry_points, core_modules, deps) -> List[Dict[str, str]]:
    path = []
    if readme := next((f for f in files if f["name"].lower().startswith("readme")), None):
        path.append({"stage": "Step 1: Project Context", "file": readme["path"], "why": "Understand project scope, goals, and setup instructions."})
    if manifest := next((f for f in files if f["name"].lower() in {"package.json", "requirements.txt", "go.mod", "pyproject.toml"}), None):
        path.append({"stage": "Step 2: Tech Stack", "file": manifest["path"], "why": f"Review {len(deps)} declared dependencies and runtime tooling."})
    if entry_points:
        path.append({"stage": "Step 3: Entry Point", "file": entry_points[0], "why": "Trace application initialization and request/UI wiring."})
    for m in [x for x in core_modules if x["path"] not in entry_points][:2]:
        path.append({"stage": f"Step {len(path) + 1}: Core Module", "file": m["path"], "why": f"Study {m['role'].lower()} implementation ({len(m['symbols'])} symbols)."})
    if test_file := next((f for f in files if f["role"] == "Test Suite"), None):
        path.append({"stage": f"Step {len(path) + 1}: Verification", "file": test_file["path"], "why": "Review concrete test assertions and expected contracts."})
    return path


def _build_smart_suggestions(repo, entry_points, core_modules, issues, endpoints, insights) -> List[str]:
    hot = insights["hotspots"][0]["path"] if insights["hotspots"] else None
    qs = ["What should I fix first, and why?"]
    if hot:
        qs.append(f"Why is {hot} risky and how would I refactor it?")
    qs.append(f"Walk me through how {entry_points[0]} initializes the app." if entry_points else "Which file is the primary entry point?")
    if issues:
        qs.append(f"Explain the top security or reliability issues found in {issues[0]['file']}.")
    qs.append(f"How does {endpoints[0]['method']} {endpoints[0]['path']} work end-to-end?" if endpoints else "What are the main dependencies and how are they used?")
    qs.append("Which modules lack tests and where should I start?")
    return qs[:6]


def explain_single_file(analysis: Dict[str, Any], file_path: str) -> Dict[str, Any]:
    fmeta = next((f for f in analysis["files_meta"] if f["path"] == file_path), None)
    if not fmeta:
        return {"error": f"File '{file_path}' not found in indexed repository."}
    incoming = [e["from"] for e in analysis["edges"] if e["to"] == file_path]
    outgoing = [e["to"] for e in analysis["edges"] if e["from"] == file_path]
    file_issues = [i for i in analysis["issues"] if i["file"] == file_path]
    sym_text = ", ".join(f"{s['name']} ({s['kind']}, L{s['line']})" for s in fmeta["symbols"][:8]) or "no top-level classes/functions"
    return {
        "file": file_path,
        "lang": fmeta["lang"],
        "role": fmeta["role"],
        "lines_count": fmeta["lines_count"],
        "summary": f"`{file_path}` is a {fmeta['lang']} {fmeta['role'].lower()} module ({fmeta['lines_count']} lines) defining {sym_text}.",
        "imports_internal": outgoing,
        "imported_by": incoming,
        "endpoints": fmeta["endpoints"],
        "env_vars": fmeta["env_vars"],
        "issues": file_issues,
    }


def summarize_folder(analysis: Dict[str, Any], folder_path: str) -> Dict[str, Any]:
    norm = folder_path.strip("/")
    matched = [
        f for f in analysis["files_meta"]
        if (norm == "(root)" and "/" not in f["path"]) or (norm != "(root)" and (f["path"].startswith(norm + "/") or f["dir"] == norm))
    ]
    total_lines = sum(f["lines_count"] for f in matched)
    roles = sorted({f["role"] for f in matched})
    return {
        "folder": norm,
        "file_count": len(matched),
        "total_lines": total_lines,
        "roles": roles,
        "files": [{"path": f["path"], "role": f["role"], "lines_count": f["lines_count"]} for f in matched],
        "summary": f"Directory `{norm}/` contains {len(matched)} file(s) ({total_lines:,} LOC) focused on {', '.join(roles) or 'general modules'}.",
    }
