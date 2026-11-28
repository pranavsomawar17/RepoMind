"""Insight engine: turns raw analysis signals into a health score, ranked hotspots and a prioritized action plan.

Everything here is derived from the indexed files, so each recommendation carries evidence (file + line)
that the UI can link to. Where the repo's own context lets us, we also generate copy-paste starter files
(CI workflow, .env.example, test skeleton) tailored to the detected stack.
"""
import re
from collections import Counter, defaultdict, deque
from typing import Any, Dict, List, Optional, Tuple

from app.services.action_plan import build_action_plan
from app.services.health_model import NAMES, WEIGHTS, clamp as _clamp, clean_dep as _clean_dep
from app.services.metrics import CODE_LANGS

SEV_WEIGHT = {"high": 3.0, "medium": 1.5, "low": 0.3}
SCRIPT_NAMES = {"cli.py", "manage.py", "setup.py", "conftest.py", "__main__.py", "wsgi.py", "asgi.py", "__init__.py"}
DEV_TOOLS = {"pytest", "black", "flake8", "mypy", "ruff", "pylint", "isort", "coverage", "tox", "eslint", "prettier", "jest", "vitest", "nodemon", "ts-node"}

KNOWN_STACK = {
    "fastapi": ("FastAPI", "Backend"), "flask": ("Flask", "Backend"), "django": ("Django", "Backend"),
    "express": ("Express", "Backend"), "nestjs": ("NestJS", "Backend"), "uvicorn": ("Uvicorn", "Server"),
    "react": ("React", "Frontend"), "vue": ("Vue", "Frontend"), "svelte": ("Svelte", "Frontend"),
    "next": ("Next.js", "Frontend"), "vite": ("Vite", "Tooling"), "tailwindcss": ("Tailwind CSS", "Frontend"),
    "typescript": ("TypeScript", "Language"), "lucide-react": ("Lucide Icons", "Frontend"),
    "sqlalchemy": ("SQLAlchemy", "Data"), "pydantic": ("Pydantic", "Data"), "prisma": ("Prisma", "Data"),
    "mongoose": ("Mongoose", "Data"), "redux": ("Redux", "Frontend"), "axios": ("Axios", "HTTP"),
    "httpx": ("HTTPX", "HTTP"), "requests": ("Requests", "HTTP"), "pytest": ("pytest", "Testing"),
    "jest": ("Jest", "Testing"), "vitest": ("Vitest", "Testing"), "celery": ("Celery", "Jobs"),
}
IMPORT_STORES = {"sqlite3": "SQLite", "psycopg2": "PostgreSQL", "asyncpg": "PostgreSQL", "pymongo": "MongoDB", "redis": "Redis", "mysql": "MySQL", "boto3": "AWS SDK"}


# ───────────────────────── helpers ─────────────────────────

def _is_source(f: Dict[str, Any]) -> bool:
    return f["lang"] in CODE_LANGS and f["role"] not in {"Test Suite", "Configuration", "Documentation", "CI/CD"}


def detect_tech_stack(deps: List[Dict[str, str]], files: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    seen: Dict[str, Dict[str, str]] = {}
    for d in deps:
        hit = KNOWN_STACK.get(_clean_dep(d["name"]))
        if hit:
            seen.setdefault(hit[0], {"name": hit[0], "kind": hit[1]})
    imports = {i.split(".")[0] for f in files for i in f.get("imports", [])}
    for key, label in IMPORT_STORES.items():
        if key in imports:
            seen.setdefault(label, {"name": label, "kind": "Data"})
    langs = Counter(f["lang"] for f in files if f["lang"] in CODE_LANGS)
    for lang, _ in langs.most_common(2):
        seen.setdefault(lang, {"name": lang, "kind": "Language"})
    return list(seen.values())


def find_cycles(edges: List[Dict[str, str]]) -> List[Dict[str, Any]]:
    """Tarjan SCC over internal imports. Each SCC with >1 member is a circular dependency group."""
    graph: Dict[str, List[str]] = defaultdict(list)
    nodes = set()
    for e in edges:
        graph[e["from"]].append(e["to"])
        nodes.update((e["from"], e["to"]))

    index: Dict[str, int] = {}
    low: Dict[str, int] = {}
    on_stack = set()
    stack: List[str] = []
    sccs: List[List[str]] = []
    counter = [0]

    def strong(v: str) -> None:
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on_stack.add(v)
        for w in graph[v]:
            if w not in index:
                strong(w)
                low[v] = min(low[v], low[w])
            elif w in on_stack:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            comp = []
            while True:
                w = stack.pop()
                on_stack.discard(w)
                comp.append(w)
                if w == v:
                    break
            if len(comp) > 1:
                sccs.append(comp)

    for n in sorted(nodes):
        if n not in index:
            strong(n)

    cycles = []
    for comp in sccs:
        members = set(comp)
        start = sorted(comp)[0]
        prev: Dict[str, Optional[str]] = {start: None}
        dq = deque([start])
        path: List[str] = []
        while dq and not path:
            cur = dq.popleft()
            for nxt in graph[cur]:
                if nxt not in members:
                    continue
                if nxt == start:
                    p, node = [], cur
                    while node is not None:
                        p.append(node)
                        node = prev[node]
                    path = list(reversed(p)) + [start]
                    break
                if nxt not in prev:
                    prev[nxt] = cur
                    dq.append(nxt)
        cycles.append({"members": sorted(comp), "path": path or sorted(comp) + [sorted(comp)[0]]})
    return sorted(cycles, key=lambda c: len(c["members"]))


def _norm(v: float, mx: float) -> float:
    return v / mx if mx > 0 else 0.0


# ───────────────────────── analysis sections ─────────────────────────

def compute_hotspots(files, fan_in, issues, git) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    churn = (git or {}).get("churn") or {}
    issue_w: Dict[str, float] = defaultdict(float)
    issue_n: Counter = Counter()
    for i in issues:
        issue_w[i["file"]] += SEV_WEIGHT.get(i["severity"], 0.3)
        issue_n[i["file"]] += 1

    src = [f for f in files if f["lang"] in CODE_LANGS]
    mx_cx = max((f["metrics"]["complexity_total"] for f in src), default=0)
    mx_ln = max((f["lines_count"] for f in src), default=0)
    mx_is = max((issue_w[f["path"]] for f in src), default=0)
    mx_fi = max((fan_in[f["path"]] for f in src), default=0)
    mx_ch = max((churn.get(f["path"], 0) for f in src), default=0)

    risks: Dict[str, int] = {}
    rows: List[Dict[str, Any]] = []
    for f in src:
        m, p = f["metrics"], f["path"]
        raw = (0.30 * _norm(m["complexity_total"], mx_cx) + 0.25 * _norm(f["lines_count"], mx_ln)
               + 0.25 * _norm(issue_w[p], mx_is) + 0.10 * _norm(fan_in[p], mx_fi) + 0.10 * _norm(churn.get(p, 0), mx_ch))
        risk = _clamp(raw * 100)
        risks[p] = risk
        reasons = []
        if m["max_complexity"] >= 10:
            worst = m["functions"][0]
            reasons.append(f"`{worst['name']}` has complexity {worst['complexity']}")
        if f["lines_count"] >= 300:
            reasons.append(f"{f['lines_count']} lines")
        if issue_n[p]:
            reasons.append(f"{issue_n[p]} finding(s)")
        if fan_in[p] >= 3:
            reasons.append(f"imported by {fan_in[p]} files")
        if churn.get(p, 0) >= 5:
            reasons.append(f"changed {churn[p]}× in 6 months")
        rows.append({
            "path": p, "risk": risk, "lines": f["lines_count"], "complexity": m["complexity_total"],
            "max_complexity": m["max_complexity"], "issues": issue_n[p], "fan_in": fan_in[p],
            "churn": churn.get(p, 0), "reasons": reasons or ["relatively large or central for this repo"],
        })
    rows.sort(key=lambda r: -r["risk"])
    return rows[:10], risks


def analyze_architecture(files, edges, fan_in, fan_out) -> Dict[str, Any]:
    cycles = find_cycles(edges)
    src = [f for f in files if _is_source(f)]
    entry_paths = {f["path"] for f in files if f["role"] == "Entry Point"}
    orphans = [
        f["path"] for f in src
        if fan_in[f["path"]] == 0 and fan_out[f["path"]] == 0 and f["path"] not in entry_paths
        and f["name"].lower() not in SCRIPT_NAMES and not f["endpoints"] and f["lines_count"] > 5
    ]
    heavy = sorted(
        [{"path": f["path"], "fan_out": fan_out[f["path"]]} for f in src if fan_out[f["path"]] >= 7],
        key=lambda x: -x["fan_out"])
    central = sorted(
        [{"path": f["path"], "fan_in": fan_in[f["path"]]} for f in src if fan_in[f["path"]] >= 5],
        key=lambda x: -x["fan_in"])
    layers = Counter(f["role"] for f in src)
    return {
        "cycles": cycles, "orphans": orphans[:12], "heavy_importers": heavy[:6], "central_modules": central[:6],
        "roles": dict(layers), "edge_count": len(edges), "source_files": len(src),
    }


def analyze_testing(files, risks) -> Dict[str, Any]:
    tests = [f for f in files if f["role"] == "Test Suite" and f["lang"] in CODE_LANGS]
    src = [f for f in files if _is_source(f) and f["name"].lower() not in SCRIPT_NAMES and f["lines_count"] >= 8
           and f["role"] != "Entry Point"]
    blob = "\n".join(t["content"] for t in tests)
    untested = []
    for f in src:
        stem = re.sub(r"\.[^.]+$", "", f["name"])
        syms = [s["name"] for s in f.get("symbols", []) if len(s["name"]) >= 7 and s["kind"] in {"function", "class"}][:12]
        referenced = bool(re.search(rf"\b{re.escape(stem)}\b", blob)) or any(re.search(rf"\b{re.escape(s)}\b", blob) for s in syms)
        if not referenced:
            untested.append(f)
    untested.sort(key=lambda f: -(risks.get(f["path"], 0) + f["metrics"]["max_complexity"]))
    ratio = (len(src) - len(untested)) / len(src) if src else 0.0
    return {
        "test_files": len(tests), "source_files": len(src),
        "referenced_ratio": round(ratio, 2),
        "untested": [{"path": f["path"], "lines": f["lines_count"], "max_complexity": f["metrics"]["max_complexity"]} for f in untested[:10]],
        "has_tests": bool(tests),
    }


def analyze_docs(files) -> Dict[str, Any]:
    readme = next((f for f in files if f["name"].lower().startswith("readme")), None)
    heads = ""
    if readme:
        heads = " ".join(l.lower() for l in readme["content"].splitlines() if l.lstrip().startswith("#"))
    body = readme["content"].lower() if readme else ""
    checks = {
        "install": bool(re.search(r"install|setup|getting started|quick ?start", heads)),
        "usage": bool(re.search(r"usage|example|how to|running|run ", heads)),
        "architecture": bool(re.search(r"architecture|overview|structure|design|what.s included", heads)),
        "testing": bool(re.search(r"test", heads)),
        "license": bool(re.search(r"licen[cs]e", heads)),
    }
    has_license_file = any(f["name"].lower().startswith(("license", "copying")) for f in files)
    py = [f for f in files if f["lang"] == "Python" and f["metrics"]["public_defs"] is not None]
    pub = sum(f["metrics"]["public_defs"] for f in py)
    doc = sum(f["metrics"]["documented_defs"] for f in py)
    undocumented_by_file = sorted(
        [{"path": f["path"], "missing": f["metrics"]["public_defs"] - f["metrics"]["documented_defs"]} for f in py
         if f["metrics"]["public_defs"] - f["metrics"]["documented_defs"] > 0],
        key=lambda x: -x["missing"])[:6]
    return {
        "has_readme": bool(readme), "readme_chars": len(readme["content"]) if readme else 0,
        "sections": checks, "has_license": has_license_file or checks["license"] or "license" in body[-400:],
        "has_license_file": has_license_file,
        "docstring_pct": round(100 * doc / pub) if pub >= 5 else None, "public_defs": pub,
        "undocumented_by_file": undocumented_by_file,
    }


def analyze_dependencies(deps) -> Dict[str, Any]:
    unpinned, loose, dev_in_runtime = [], [], []
    for d in deps:
        name, ver, src = _clean_dep(d["name"]), (d["version"] or "").strip(), d["source"]
        if src.endswith("requirements.txt"):
            if ver in {"", "latest"}:
                unpinned.append({"name": name, "source": src})
            elif ver.startswith((">", "~=")) and "<" not in ver and "==" not in ver:
                loose.append({"name": name, "version": ver, "source": src})
            if name in DEV_TOOLS:
                dev_in_runtime.append({"name": name, "source": src})
        elif src.endswith("package.json"):
            if ver in {"*", "latest", ""} or ver.startswith(("git", "http")):
                unpinned.append({"name": name, "source": src})
            if name in DEV_TOOLS and d["kind"] == "runtime":
                dev_in_runtime.append({"name": name, "source": src})
    return {
        "total": len(deps), "runtime": sum(1 for d in deps if d["kind"] == "runtime"),
        "dev": sum(1 for d in deps if d["kind"] == "dev"),
        "unpinned": unpinned, "loose": loose, "dev_in_runtime": dev_in_runtime,
    }


def analyze_complexity(files) -> Dict[str, Any]:
    all_fns = [{**fn, "file": f["path"]} for f in files for fn in f["metrics"]["functions"]]
    # metrics keep only each file's top 25, so count buckets from per-file function_count for the remainder
    buckets = {"simple": 0, "moderate": 0, "complex": 0, "very_complex": 0}
    for fn in all_fns:
        c = fn["complexity"]
        buckets["simple" if c <= 5 else "moderate" if c <= 10 else "complex" if c <= 20 else "very_complex"] += 1
    total_fn = sum(f["metrics"]["function_count"] for f in files)
    buckets["simple"] += max(0, total_fn - len(all_fns))  # untracked tail is by construction the simplest
    all_fns.sort(key=lambda x: (-x["complexity"], -x["length"]))
    big_files = [{"path": f["path"], "lines": f["lines_count"]} for f in files if f["lang"] in CODE_LANGS and f["lines_count"] > 500]
    return {
        "function_count": total_fn, "buckets": buckets, "top_functions": all_fns[:8],
        "avg": round(sum(f["complexity"] for f in all_fns) / len(all_fns), 1) if all_fns else 0.0,
        "big_files": sorted(big_files, key=lambda x: -x["lines"])[:6],
        "approximate": any(f["metrics"].get("approximate") for f in files),
    }


def analyze_devops(files, endpoints, env_vars) -> Dict[str, Any]:
    names = {f["name"].lower() for f in files}
    paths = [f["path"].lower() for f in files]
    text = "\n".join(f["content"] for f in files if f["lang"] in CODE_LANGS)
    env_ex = next((f for f in files if f["name"].lower() in {".env.example", ".env.sample", "env.example"}), None)
    undocumented_env = [v for v in env_vars if env_ex is not None and v not in env_ex["content"]]
    return {
        "docker": "dockerfile" in names or any(n.startswith("docker-compose") for n in names),
        "ci": any(".github/workflows" in p or p.endswith((".gitlab-ci.yml", "jenkinsfile")) for p in paths),
        "env_example": env_ex is not None, "gitignore": ".gitignore" in names,
        "health_endpoint": any(re.search(r"health|ping|status|ready", e["path"], re.I) for e in endpoints),
        "logging": bool(re.search(r"import logging|logging\.getLogger|winston|pino|structlog|loguru|\bslog\b|log\.Printf|tracing::", text)),
        "undocumented_env": undocumented_env, "env_var_count": len(env_vars),
    }


# ───────────────────────── category scores ─────────────────────────

def _score_security(issues) -> Dict[str, Any]:
    sec = [i for i in issues if i["category"] == "Security"]
    count = Counter(i["severity"] for i in sec)
    score = _clamp(100 - count["high"] * 22 - min(30, count["medium"] * 7) - min(8, count["low"] * 2))
    return {"score": score, "summary": f"{count['high']} high / {count['medium']} medium security finding(s)" if sec else "No security findings"}


def _score_maintainability(issues, complexity) -> Dict[str, Any]:
    b, n = complexity["buckets"], max(10, complexity["function_count"])
    reliability = sum(1 for i in issues if i["category"] == "Reliability")
    long_fns = sum(1 for i in issues if i["rule"] == "long-fn")
    weighted = b["very_complex"] * 2 + b["complex"] * 0.7 + len(complexity["big_files"]) * 1.5 + long_fns
    score = _clamp(100 - min(75, 100 * weighted / (n * 0.8)) - min(20, reliability * 3))
    return {"score": score, "summary": f"{b['complex'] + b['very_complex']} complex function(s), {len(complexity['big_files'])} oversized file(s)"}


def _score_testing(testing) -> Dict[str, Any]:
    src_n = max(1, testing["source_files"])
    if not testing["has_tests"]:
        return {"score": 10 if src_n >= 3 else 40, "summary": "No automated tests found"}
    breadth = min(1.0, testing["test_files"] / max(1, src_n * 0.4))
    score = _clamp(25 + breadth * 20 + testing["referenced_ratio"] * 55)
    return {"score": score, "summary": f"{testing['test_files']} test file(s); {round(testing['referenced_ratio'] * 100)}% of modules directly referenced"}


def _score_architecture(arch) -> Dict[str, Any]:
    if arch["source_files"] < 4:
        return {"score": 80, "summary": "Too small to judge structure"}
    sparse = arch["edge_count"] < arch["source_files"] * 0.3
    score = _clamp(100 - min(45, len(arch["cycles"]) * 15) - len(arch["heavy_importers"]) * 5 - min(15, len(arch["orphans"]) * 3) - (10 if sparse else 0))
    return {"score": score, "summary": f"{len(arch['cycles'])} cycle(s), {len(arch['orphans'])} isolated file(s)"}


def _score_docs(docs) -> Dict[str, Any]:
    points = 0
    if docs["has_readme"]:
        covered = sum(1 for k, v in docs["sections"].items() if v and k != "license")
        points += 20 + min(10, docs["readme_chars"] // 300) + covered * 8
    points += 10 if docs["has_license"] else 0
    points += 20 if docs["docstring_pct"] is None else round(docs["docstring_pct"] * 0.2)
    rich = docs["has_readme"] and sum(docs["sections"].values()) >= 3
    return {"score": _clamp(points), "summary": "README with key sections" if rich else "README missing or thin" if docs["has_readme"] else "No README"}


def _score_devops(devops, endpoints) -> Dict[str, Any]:
    points = 10 + (25 if devops["docker"] else 0) + (30 if devops["ci"] else 0) + (10 if devops["gitignore"] else 0)
    points += 10 if (devops["env_example"] or devops["env_var_count"] == 0) else 0
    points += 5 if devops["logging"] else 0
    points += 10 if (devops["health_endpoint"] or not endpoints) else 0
    have = [k for k, v in (("Docker", devops["docker"]), ("CI", devops["ci"]), (".env.example", devops["env_example"]), ("logging", devops["logging"])) if v]
    return {"score": _clamp(points), "summary": ", ".join(have) or "No container, CI or env template"}


def score_categories(issues, complexity, arch, testing, docs, devops, endpoints) -> Dict[str, Dict[str, Any]]:
    return {
        "security": _score_security(issues),
        "maintainability": _score_maintainability(issues, complexity),
        "testing": _score_testing(testing),
        "architecture": _score_architecture(arch),
        "documentation": _score_docs(docs),
        "devops": _score_devops(devops, endpoints),
    }


def _overall(cats: Dict[str, Dict[str, Any]]) -> int:
    return _clamp(sum(cats[k]["score"] * w for k, w in WEIGHTS.items()) / sum(WEIGHTS.values()))


def _grade(score: int) -> Tuple[str, str]:
    for cutoff, letter, label in ((85, "A", "Excellent"), (72, "B", "Solid"), (58, "C", "Needs attention"), (40, "D", "Risky")):
        if score >= cutoff:
            return letter, label
    return "E", "Critical"


def _project(scores, actions) -> Dict[str, int]:
    def apply(selected):
        cats = {k: v["score"] for k, v in scores.items()}
        for a in selected:
            cats[a["category"]] = min(100, cats[a["category"]] + a["delta"])
        return _overall({k: {"score": v} for k, v in cats.items()})
    return {
        "current": _overall(scores),
        "after_top3": apply(actions[:3]),
        "after_quick_wins": apply([a for a in actions if a["quick_win"]]),
        "after_all": apply(actions),
    }


# ───────────────────────── headlines & strengths ─────────────────────────

def _short(text: str, n: int = 48) -> str:
    return text if len(text) <= n else text[:n].rsplit(" ", 1)[0] + "…"


def _h(tone, title, detail, **extra) -> Dict[str, Any]:
    return {"tone": tone, "title": title, "detail": detail, **extra}


def _headline_overview(health, cats) -> Dict[str, Any]:
    ranked = sorted(cats.items(), key=lambda kv: kv[1]["score"])
    (weak_key, weak), (strong_key, strong) = ranked[0], ranked[-1]
    tone = "good" if health["score"] >= 72 else "warn" if health["score"] >= 50 else "bad"
    return _h(tone, f"Health {health['score']}/100 ({health['grade']}) — weakest area is {NAMES[weak_key].lower()} ({weak['score']})",
              f"Strongest: {NAMES[strong_key].lower()} ({strong['score']}). {weak['summary']}.", tab="plan")


def _headline_security(issues) -> Dict[str, Any]:
    high = [i for i in issues if i["severity"] == "high" and i["category"] == "Security"]
    if not high:
        return _h("good", "No high-severity security findings", "Static checks found no injection sinks, committed secrets or dynamic-eval usage.", tab="issues")
    top = high[0]
    return _h("bad", f"{len(high)} high-severity security finding(s)", f"Start with {top['title'].lower()} in {top['file']}:{top['line']}.", file=top["file"], line=top["line"], tab="issues")


def _headline_testing(t) -> Dict[str, Any]:
    if not t["has_tests"]:
        return _h("bad", "No automated tests", "Adding tests is usually the biggest single credibility win.", tab="plan")
    tone = "warn" if t["referenced_ratio"] < 0.5 else "good"
    detail = f"Least-covered risky module: {t['untested'][0]['path']}." if t["untested"] else "Every non-trivial module is named in at least one test."
    return _h(tone, f"{t['test_files']} test file(s) reference {round(t['referenced_ratio'] * 100)}% of modules", detail, tab="plan")


def _headline_structure(parts) -> List[Dict[str, Any]]:
    out = []
    hot = parts["hotspots"][0] if parts["hotspots"] else None
    if hot and hot["risk"] >= 40:
        out.append(_h("warn" if hot["risk"] < 70 else "bad", f"Riskiest file: {hot['path']}", "; ".join(hot["reasons"][:3]).capitalize() + ".", file=hot["path"], line=1, tab="architecture"))
    cycles = parts["architecture"]["cycles"]
    if cycles:
        path = cycles[0]["path"]
        out.append(_h("bad", f"{len(cycles)} circular dependency group(s)", " → ".join(path[:4]) + (" …" if len(path) > 4 else ""), tab="architecture"))
    c = parts["complexity"]
    hard = c["buckets"]["complex"] + c["buckets"]["very_complex"]
    if hard:
        top = c["top_functions"][0]
        out.append(_h("warn", f"{hard} function(s) above complexity 10", f"Worst: `{top['name']}` in {top['file']} (complexity {top['complexity']}).", file=top["file"], line=top["line"], tab="architecture"))
    return out


def _headline_people(actions, git) -> List[Dict[str, Any]]:
    out = []
    quick = [a for a in actions if a["quick_win"]]
    if quick:
        names = ", ".join(_short(a["title"], 38) for a in quick[:2])
        out.append(_h("good", f"{len(quick)} quick win(s) available", f"Small-effort fixes worth ≈{round(sum(a['gain'] for a in quick))} health points: {names}.", tab="plan"))
    authors = (git or {}).get("authors") or []
    total = sum(a["commits"] for a in authors)
    if authors and total >= 20 and authors[0]["commits"] / total >= 0.85:
        out.append(_h("warn", f"Bus factor 1: {authors[0]['name']} wrote {round(100 * authors[0]['commits'] / total)}% of commits",
                      "Document the architecture and get a second person reviewing changes.", tab="overview"))
    return out


def build_headlines(health, cats, parts, actions, issues, git) -> List[Dict[str, Any]]:
    out = [_headline_overview(health, cats), _headline_security(issues), _headline_testing(parts["testing"])]
    out += _headline_structure(parts) + _headline_people(actions, git)
    return out[:7]


def build_strengths(parts, issues, devops_flags) -> List[str]:
    s = []
    t, a, d, docs = parts["testing"], parts["architecture"], parts["devops"], parts["docs"]
    if t["has_tests"]:
        s.append(f"Automated tests present ({t['test_files']} file(s))")
    if not any(i["severity"] == "high" for i in issues):
        s.append("No high-severity static findings")
    if not a["cycles"] and a["source_files"] >= 4:
        s.append("No circular dependencies between modules")
    if d["docker"]:
        s.append("Containerized (Dockerfile / compose)")
    if d["ci"]:
        s.append("CI workflow configured")
    if d["env_example"]:
        s.append(".env.example documents configuration")
    if docs["has_readme"] and sum(docs["sections"].values()) >= 3:
        s.append("README covers setup, usage and architecture")
    if docs["docstring_pct"] is not None and docs["docstring_pct"] >= 70:
        s.append(f"{docs['docstring_pct']}% of public Python APIs are documented")
    if d["health_endpoint"]:
        s.append("Health endpoint exposed for monitoring")
    return s[:6]


# ───────────────────────── entry point ─────────────────────────

def build_insights(repo, files, edges, issues, deps, endpoints, env_vars, missing_features) -> Dict[str, Any]:
    git = repo.get("git_metadata") or {}
    fan_in, fan_out = Counter(), Counter()
    for e in edges:
        fan_out[e["from"]] += 1
        fan_in[e["to"]] += 1

    hotspots, risks = compute_hotspots(files, fan_in, issues, git)
    parts = {
        "hotspots": hotspots,
        "architecture": analyze_architecture(files, edges, fan_in, fan_out),
        "testing": analyze_testing(files, risks),
        "docs": analyze_docs(files),
        "dependencies": analyze_dependencies(deps),
        "complexity": analyze_complexity(files),
        "devops": analyze_devops(files, endpoints, env_vars),
    }
    cats = score_categories(issues, parts["complexity"], parts["architecture"], parts["testing"], parts["docs"], parts["devops"], endpoints)
    score = _overall(cats)
    grade, label = _grade(score)
    health = {
        "score": score, "grade": grade, "label": label,
        "categories": [{"key": k, "name": NAMES[k], "score": cats[k]["score"], "weight": WEIGHTS[k], "summary": cats[k]["summary"]} for k in WEIGHTS],
    }
    actions = build_action_plan(repo, files, issues, deps, endpoints, env_vars, missing_features, parts, cats)
    return {
        "health": health,
        "headlines": build_headlines(health, cats, parts, actions, issues, git),
        "strengths": build_strengths(parts, issues, parts["devops"]),
        "action_plan": actions,
        "projection": _project(cats, actions),
        **parts,
        "file_risk": risks,
        "fan_in": dict(fan_in), "fan_out": dict(fan_out),
        "git": {k: v for k, v in git.items() if k in {"authors", "first_commit_date", "last_commit_date", "commit_count", "has_git"}},
    }
