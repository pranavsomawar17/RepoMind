"""Turns analysis signals into a prioritized, evidence-backed action plan with copy-paste starter files."""
import json
import re
from collections import defaultdict
from typing import Any, Dict, List, Optional

from app.services.health_model import EFFORT_RANK, PRIO_RANK, WEIGHTS, clean_dep


# ───────────────────────── starter-file generators ─────────────────────────

def _manifests(files):
    out = []
    for f in files:
        n = f["name"].lower()
        d = f["dir"] if f["dir"] != "(root)" else "."
        if n in {"requirements.txt", "pyproject.toml"}:
            out.append({"kind": "python", "dir": d, "file": f})
        elif n == "package.json":
            try:
                scripts = (json.loads(f["content"]).get("scripts") or {})
            except Exception:
                scripts = {}
            out.append({"kind": "node", "dir": d, "file": f, "scripts": scripts})
    return out


def _ci_snippet(files, deps) -> Optional[Dict[str, str]]:
    manifests = _manifests(files)
    if not manifests:
        return None
    dep_names = {clean_dep(d["name"]) for d in deps}
    uses_pytest = "pytest" in dep_names or any("import pytest" in f["content"] for f in files if f["role"] == "Test Suite")
    jobs, seen = [], set()
    for m in manifests:
        key = (m["kind"], m["dir"])
        if key in seen:
            continue
        seen.add(key)
        label = "root" if m["dir"] == "." else m["dir"].replace("/", "-")
        wd = f"    defaults:\n      run:\n        working-directory: {m['dir']}\n" if m["dir"] != "." else ""
        if m["kind"] == "python":
            req = f"{m['dir']}/requirements.txt" if m["dir"] != "." else "requirements.txt"
            test_dirs = sorted({t["dir"].rsplit("/", 1)[-1] for t in files if t["role"] == "Test Suite" and t["path"].startswith(m["dir"] if m["dir"] != "." else "")})
            cmd = "pytest -q" if uses_pytest else (f"python -m unittest discover -s {test_dirs[0]} -v" if test_dirs else "python -m compileall -q .")
            jobs.append(f"  {label}:\n    runs-on: ubuntu-latest\n{wd}    steps:\n      - uses: actions/checkout@v4\n"
                        f"      - uses: actions/setup-python@v5\n        with:\n          python-version: \"3.12\"\n          cache: pip\n          cache-dependency-path: {req}\n"
                        f"      - run: pip install -r requirements.txt\n      - run: {cmd}\n")
        else:
            steps = "      - run: npm install\n"
            if "build" in m["scripts"]:
                steps += "      - run: npm run build\n"
            steps += "      - run: npm test --if-present\n"
            jobs.append(f"  {label}:\n    runs-on: ubuntu-latest\n{wd}    steps:\n      - uses: actions/checkout@v4\n"
                        f"      - uses: actions/setup-node@v4\n        with:\n          node-version: 20\n{steps}")
    code = "name: CI\non:\n  push:\n    branches: [main]\n  pull_request:\njobs:\n" + "\n".join(jobs)
    return {"filename": ".github/workflows/ci.yml", "language": "yaml", "code": code}


def _env_snippet(env_vars: List[str], existing: bool) -> Optional[Dict[str, str]]:
    if not env_vars:
        return None
    body = "# Variables the code reads from the environment (detected automatically)\n" + "\n".join(f"{v}=" for v in env_vars) + "\n"
    return {"filename": ".env.example", "language": "dotenv", "code": body}


def _test_snippet(files, target: Dict[str, Any], manifests) -> Optional[Dict[str, str]]:
    path, lang = target["path"], target["lang"]
    fns = [s["name"] for s in target.get("symbols", []) if s["kind"] == "function" and not s["name"].startswith("_")][:3]
    if not fns:
        return None
    if lang == "Python":
        root = next((m["dir"] for m in manifests if m["kind"] == "python" and m["dir"] != "." and path.startswith(m["dir"] + "/")), ".")
        rel = path[len(root) + 1:] if root != "." else path
        module = re.sub(r"\.py$", "", rel).replace("/", ".")
        stem = module.rsplit(".", 1)[-1]
        body = f"from {module} import {', '.join(fns)}\n\n\n" + "\n\n".join(
            f"def test_{fn}_basic():\n    # Arrange: build the smallest realistic input for {fn}\n    # Act / Assert: call it and check the contract\n    assert {fn} is not None  # replace with a real assertion\n" for fn in fns)
        return {"filename": f"{root + '/' if root != '.' else ''}tests/test_{stem}.py", "language": "python", "code": body}
    if lang in {"TypeScript", "TypeScript JSX", "JavaScript", "React JSX"}:
        stem = re.sub(r"\.[^.]+$", "", target["name"])
        body = f"import {{ describe, it, expect }} from 'vitest';\nimport {{ {', '.join(fns)} }} from './{stem}';\n\n" + "\n\n".join(
            f"describe('{fn}', () => {{\n  it('handles the happy path', () => {{\n    expect({fn}).toBeDefined(); // replace with a real assertion\n  }});\n}});" for fn in fns)
        return {"filename": re.sub(r"\.[^.]+$", ".test.ts", path), "language": "typescript", "code": body}
    return None


def _readme_snippet(repo, setup_cmd: str, missing: List[str]) -> Dict[str, str]:
    parts = [f"# {repo['name']}\n", "One-paragraph description: what problem it solves and for whom.\n"]
    if "install" in missing:
        parts.append("## Getting started\n\n```bash\n" + (setup_cmd or "# install & run commands") + "\n```\n")
    if "usage" in missing:
        parts.append("## Usage\n\nShow the 2–3 most common tasks with real commands or screenshots.\n")
    if "architecture" in missing:
        parts.append("## Architecture\n\nShort diagram or bullet list: entry point → services → storage.\n")
    if "testing" in missing:
        parts.append("## Running tests\n\n```bash\n# test command\n```\n")
    if "license" in missing:
        parts.append("## License\n\nMIT (see LICENSE).\n")
    return {"filename": "README.md (add these sections)", "language": "markdown", "code": "\n".join(parts)}


# ───────────────────────── action plan ─────────────────────────

def _loc(i: Dict[str, Any]) -> Dict[str, Any]:
    return {"file": i["file"], "line": i["line"], "note": i["snippet"][:90]}


def _slug(text: str, n: int = 32) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:n]


class _Plan:
    """Collects actions; each theme function below adds the ones it has evidence for."""

    def __init__(self, repo, files, issues, deps, endpoints, env_vars, parts):
        self.repo, self.files, self.issues, self.deps = repo, files, issues, deps
        self.endpoints, self.env_vars, self.parts = endpoints, env_vars, parts
        self.manifests = _manifests(files)
        self.by_path = {f["path"]: f for f in files}
        self.items: List[Dict[str, Any]] = []

    def add(self, aid, prio, title, why, how, cat, effort, delta, evidence=None, snippet=None):
        self.items.append({
            "id": aid, "priority": prio, "title": title, "why": why, "how": how, "category": cat,
            "effort": effort, "delta": delta, "evidence": (evidence or [])[:6], "snippet": snippet,
        })


def _plan_security(p: _Plan) -> None:
    by_rule: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for i in p.issues:
        if i["severity"] == "high" and i["category"] == "Security":
            by_rule[i["rule"]].append(i)
    for rule, items in sorted(by_rule.items(), key=lambda kv: -len(kv[1]))[:3]:
        first = items[0]
        lang = "python" if first["file"].endswith(".py") else "javascript"
        snippet = {"filename": "suggested fix", "language": lang, "code": first["example"]} if first.get("example") else None
        p.add(f"sec-{rule}", "P0", f"Fix {len(items)} × {first['title'].lower()}", f"High-severity: {first['advice']}", first["advice"],
              "security", "S" if len(items) <= 3 else "M", min(60, 25 * len(items)), [_loc(i) for i in items], snippet)
    medium = [i for i in p.issues if i["severity"] == "medium" and i["category"] == "Security"]
    if medium:
        kinds = "; ".join(sorted({i["title"] for i in medium})[:3])
        p.add("sec-medium", "P1", f"Harden {len(medium)} medium-risk security pattern(s)",
              f"Exploitable only in some contexts, but cheap to fix now: {kinds}.",
              "Work through the listed locations — each finding links to a corrected snippet.", "security", "S",
              min(40, 8 * len(medium)), [_loc(i) for i in medium])


def _plan_structure(p: _Plan) -> None:
    for idx, cyc in enumerate(p.parts["architecture"]["cycles"][:2]):
        p.add(f"cycle-{idx}", "P1", f"Break the circular dependency across {len(cyc['members'])} modules",
              "Cycles make modules impossible to test or reuse in isolation and often cause import-time crashes.",
              "Move the shared types/functions into a new lower-level module that both sides import, or invert one direction with a callback/interface.",
              "architecture", "M", 30, [{"file": m, "line": 1, "note": "in cycle"} for m in cyc["path"][:-1]],
              {"filename": "cycle path", "language": "text", "code": "  →  ".join(cyc["path"])})
    for h in [x for x in p.parts["hotspots"] if x["risk"] >= 50][:2]:
        f = p.by_path[h["path"]]
        fns = [fn for fn in f["metrics"]["functions"] if fn["complexity"] >= 10 or fn["length"] >= 60][:4]
        if fns:
            how = "Split the heaviest functions into single-purpose helpers and test each: " + ", ".join(f"`{fn['name']}` (cx {fn['complexity']}, {fn['length']} lines)" for fn in fns) + "."
        elif f["lang"] in {"TypeScript JSX", "React JSX"} and f["lines_count"] > 300:
            how = "Extract each tab/section into its own component file and move shared state into hooks; keep this file as a thin orchestrator."
        else:
            how = "Group related functions by responsibility and move each group into its own module with a narrow public API."
        evidence = [{"file": h["path"], "line": fn["line"], "note": f"{fn['name']} · complexity {fn['complexity']} · {fn['length']} lines"} for fn in fns]
        p.add(f"hot-{_slug(h['path'])}", "P1" if h["risk"] >= 70 else "P2", f"Refactor hotspot `{h['path']}`",
              "Highest combined risk in this repo: " + "; ".join(h["reasons"][:4]) + ".", how, "maintainability",
              "L" if h["lines"] > 500 else "M", 25, evidence or [{"file": h["path"], "line": 1, "note": f"{h['lines']} lines"}])


def _plan_testing(p: _Plan) -> None:
    t = p.parts["testing"]
    if not t["has_tests"] and t["source_files"] >= 2:
        hot = p.parts["hotspots"]
        core = p.by_path.get(hot[0]["path"]) if hot else None
        p.add("tests-none", "P1", "Add an automated test suite",
              f"{t['source_files']} source files and no tests: every change is a gamble and reviewers can't verify behaviour.",
              "Start with the riskiest module, test the happy path + one failure per public function, then run it in CI.",
              "testing", "M", 55, [{"file": h["path"], "line": 1} for h in hot[:3]], _test_snippet(p.files, core, p.manifests) if core else None)
    elif t["untested"] and t["referenced_ratio"] < 0.8:
        top = t["untested"][:5]
        target = p.by_path.get(top[0]["path"])
        p.add("tests-gap", "P2", f"Add direct tests for {len(t['untested'])} module(s) no test references",
              f"Only {round(t['referenced_ratio'] * 100)}% of modules are named in any test. End-to-end tests may exercise them indirectly, but failures won't point at the right file.",
              "Add focused unit tests, starting with the most complex module below.", "testing", "M", 30,
              [{"file": u["path"], "line": 1, "note": f"{u['lines']} lines · max complexity {u['max_complexity']}"} for u in top],
              _test_snippet(p.files, target, p.manifests) if target else None)


def _plan_devops(p: _Plan) -> None:
    d = p.parts["devops"]
    if not d["ci"]:
        p.add("devops-ci", "P1", "Add a CI workflow that runs on every push",
              "Without CI, broken builds and failing tests reach main unnoticed — the cheapest credibility boost available.",
              "Commit the workflow below (generated from your detected manifests and test layout).", "devops", "S", 40, [], _ci_snippet(p.files, p.deps))
    if not d["env_example"] and p.env_vars:
        p.add("devops-env", "P2", f"Document {len(p.env_vars)} environment variable(s) in .env.example",
              "New contributors can't run the project without reading the source for config names.",
              "Commit the generated template and reference it in the README.", "devops", "S", 25, [], _env_snippet(p.env_vars, False))
    elif d["undocumented_env"]:
        p.add("devops-env-gap", "P3", f"{len(d['undocumented_env'])} variable(s) missing from .env.example",
              "Read by the code but absent from your template: " + ", ".join(d["undocumented_env"][:6]) + ".",
              "Add them (with safe placeholder values) so setup is reproducible.", "devops", "S", 15, [],
              {"filename": ".env.example (append)", "language": "dotenv", "code": "\n".join(f"{v}=" for v in d["undocumented_env"])})
    if not d["docker"] and any(f["role"] == "Entry Point" for f in p.files):
        p.add("devops-docker", "P3", "Containerize the app with a Dockerfile",
              "One command to run anywhere; removes 'works on my machine' from onboarding and deploys.",
              "Use a slim base image, install dependencies before copying source (layer caching), run as non-root.", "devops", "M", 25)
    if not d["gitignore"]:
        p.add("devops-gitignore", "P2", "Add a .gitignore", "Without one, virtualenvs, build output and secrets are easy to commit by accident.",
              "Generate one for your stack at gitignore.io and include .env.", "devops", "S", 20)


def _setup_commands(manifests) -> str:
    cmds = []
    for m in manifests[:2]:
        pre = f"cd {m['dir']} && " if m["dir"] != "." else ""
        cmds.append(pre + ("pip install -r requirements.txt" if m["kind"] == "python" else "npm install && npm run dev"))
    return "\n".join(cmds)


def _plan_docs(p: _Plan) -> None:
    docs = p.parts["docs"]
    missing = [k for k, v in docs["sections"].items() if not v and k != "license"]
    if not docs["has_readme"]:
        p.add("docs-readme", "P1", "Write a README", "It is the first (often only) thing anyone reads about your project.",
              "Cover what it does, how to run it, and how it's structured.", "documentation", "S", 45, [],
              _readme_snippet(p.repo, _setup_commands(p.manifests), ["install", "usage", "architecture", "testing"]))
    elif len(missing) >= 2 or "install" in missing:
        p.add("docs-sections", "P2", f"README is missing {', '.join(missing)} section(s)",
              "A complete README answers 'what is it, how do I run it, how does it work' without opening the code.",
              "Add the sections in the starter below.", "documentation", "S", 20, [{"file": "README.md", "line": 1}],
              _readme_snippet(p.repo, _setup_commands(p.manifests), missing))
    if not docs["has_license"]:
        p.add("docs-license", "P3", "Add a LICENSE file", "Without a license, nobody can legally reuse or contribute to the code.",
              "Pick MIT or Apache-2.0 at choosealicense.com and commit it as LICENSE.", "documentation", "S", 12)
    pct = docs["docstring_pct"]
    if pct is not None and pct < 50 and docs["public_defs"] >= 10:
        p.add("docs-docstrings", "P3", f"Only {pct}% of public Python APIs have docstrings",
              "Docstrings power IDE hints and generated docs, and force you to state each function's contract.",
              "Document public functions/classes — start with the files with the most gaps.", "documentation", "M", 25,
              [{"file": u["path"], "line": 1, "note": f"{u['missing']} undocumented"} for u in docs["undocumented_by_file"]])


def _plan_hygiene(p: _Plan) -> None:
    rel = [i for i in p.issues if i["rule"] in {"bare-except", "silent-except", "empty-catch", "mutable-default"}]
    if rel:
        p.add("rel-patterns", "P2", f"Fix {len(rel)} error-handling / reliability pattern(s)",
              "Swallowed exceptions and mutable defaults produce the kind of bugs that only appear in production.",
              "Catch specific exceptions, log them, and use None-defaults. Each finding has a corrected example.",
              "maintainability", "S", min(30, 6 * len(rel)), [_loc(i) for i in rel])
    dep = p.parts["dependencies"]
    if dep["dev_in_runtime"]:
        names = ", ".join(d["name"] for d in dep["dev_in_runtime"][:4])
        p.add("deps-dev", "P3", f"Move dev tooling out of runtime dependencies ({names})",
              "Test/lint tools in production requirements bloat images and widen the attack surface.",
              "Split into requirements-dev.txt (Python) or devDependencies (Node).", "devops", "S", 12,
              [{"file": d["source"], "line": 1, "note": d["name"]} for d in dep["dev_in_runtime"]])
    loose = dep["unpinned"] + dep["loose"]
    if dep["unpinned"] or len(dep["loose"]) >= 3:
        p.add("deps-pin", "P3", f"Pin {len(loose)} loosely-versioned dependenc{'y' if len(loose) == 1 else 'ies'}",
              "Open-ended versions mean a fresh install next month can behave differently than today's.",
              "Pin exact versions (or use a lockfile / pip-compile) and let Dependabot propose upgrades.", "devops", "S", 15,
              [{"file": d["source"], "line": 1, "note": f"{d['name']} {d.get('version', 'unpinned')}"} for d in loose])


def _plan_api_gaps(p: _Plan, missing_features) -> None:
    for m in missing_features:
        t = m["title"]
        if any(k in t for k in ("Test Suite", "Docker", "GitHub Actions", "Remediate")):
            continue  # covered above with real evidence + snippets
        cat = "security" if any(k in t for k in ("Authentication", "Rate Limit")) else "devops"
        p.add("gap-" + _slug(t), "P2", t, m["why"], m["how"], cat, "M", 25,
              [{"file": e["file"], "line": e["line"], "note": f"{e['method']} {e['path']}"} for e in p.endpoints[:4]])


def _plan_housekeeping(p: _Plan) -> None:
    arch = p.parts["architecture"]
    if arch["orphans"]:
        p.add("arch-orphans", "P3", f"Review {len(arch['orphans'])} file(s) nothing imports",
              "Likely dead code (import detection is heuristic, so verify before deleting).",
              "Delete what is unused, or wire it in / move it to scripts/.", "architecture", "S", 15, [{"file": o, "line": 1} for o in arch["orphans"]])
    todos = [i for i in p.issues if i["rule"] == "todo-debt"]
    if len(todos) >= 5:
        p.add("debt-todos", "P3", f"Triage {len(todos)} TODO/FIXME markers into tracked issues", "Comments get stale; issues get prioritized.",
              "Create one issue per marker, link it in the comment or delete the comment.", "maintainability", "S", 10, [_loc(i) for i in todos])
    refactored = " ".join(a["title"] for a in p.items if a["id"].startswith("hot-"))
    big = [b for b in p.parts["complexity"]["big_files"] if b["path"] not in refactored]
    if big:
        p.add("size-big-files", "P3", f"Split {len(big)} oversized file(s) (500+ lines)",
              "Large files hide unrelated responsibilities and attract merge conflicts.", "Extract cohesive groups of functions into separate modules.",
              "maintainability", "M", 15, [{"file": b["path"], "line": 1, "note": f"{b['lines']} lines"} for b in big])


def build_action_plan(repo, files, issues, deps, endpoints, env_vars, missing_features, parts, scores) -> List[Dict[str, Any]]:
    p = _Plan(repo, files, issues, deps, endpoints, env_vars, parts)
    for theme in (_plan_security, _plan_structure, _plan_testing, _plan_devops, _plan_docs, _plan_hygiene, _plan_housekeeping):
        theme(p)
    _plan_api_gaps(p, missing_features)
    for a in p.items:
        room = 100 - scores[a["category"]]["score"]
        a["gain"] = round(WEIGHTS[a["category"]] * min(a["delta"], room) / 100, 1)
        a["quick_win"] = a["effort"] == "S" and a["gain"] >= 1
    p.items.sort(key=lambda a: (PRIO_RANK[a["priority"]], -a["gain"], EFFORT_RANK[a["effort"]]))
    return p.items
