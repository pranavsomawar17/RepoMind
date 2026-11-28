# repomind:ignore-file  (this module defines the scanner's own detection patterns and examples)
import ast
import math
import re
from typing import Any, Dict, List

SUPPRESS_MARKER = "repomind:ignore"
SUPPRESS_FILE_MARKER = "repomind:ignore-file"


def is_file_suppressed(content: str) -> bool:
    """`repomind:ignore-file` in the first 5 lines disables pattern rules for that file (fixtures, rule tables)."""
    return any(SUPPRESS_FILE_MARKER in l for l in content.splitlines()[:5])

# `aggregate` rules produce one finding per file (with an occurrence count) instead of one per line.
# `example` holds a short corrected snippet shown in the UI: "py" for Python, "js" for everything else.
ISSUE_RULES = [
    {
        "id": "sql-injection", "severity": "high", "category": "Security",
        "title": "Potential SQL String Interpolation",
        "regex": re.compile(
            r"(?:SELECT\b.+?\bFROM|INSERT\s+INTO|UPDATE\s+\S+\s+SET|DELETE\s+FROM)\b.*(?:\{[^}]+\}|\$\{[^}]+\}|%\s*s|%\(\w+\)s|[\"']\s*\+\s*\w+)",
            re.IGNORECASE),
        "advice": "Replace string interpolation with parameterized queries (?, $1, :param) to prevent SQL injection.",
        "example": {
            "py": 'cur.execute("SELECT * FROM users WHERE name = ?", (name,))',
            "js": 'await db.query("SELECT * FROM users WHERE name = $1", [name]);',
        },
    },
    {
        "id": "xss-sink", "severity": "high", "category": "Security",
        "title": "Unsanitized HTML Injection Sink",
        "regex": re.compile(r"dangerouslySetInnerHTML|\.innerHTML\s*="),
        "advice": "Sanitize untrusted markup with DOMPurify or render safe text/JSX nodes.",
        "example": {"js": "el.textContent = userInput;  // or: el.innerHTML = DOMPurify.sanitize(userInput);"},
    },
    {
        "id": "hardcoded-secret", "severity": "high", "category": "Security",
        "title": "Hardcoded Fallback Secret or Credential",
        "regex": re.compile(r"(?:secret|api_key|password|token)\s*[:=].*[\"'][^\"']*(?:dev-secret|changeme|12345|sk-|ghp_)[^\"']*[\"']", re.IGNORECASE),
        "advice": "Load secrets strictly from environment variables and fail fast in production if missing.",
        "example": {
            "py": 'SECRET = os.environ["APP_SECRET"]  # raises KeyError if unset instead of using a weak default',
            "js": "const secret = process.env.APP_SECRET;\nif (!secret) throw new Error('APP_SECRET is required');",
        },
    },
    {
        "id": "token-literal", "severity": "high", "category": "Security",
        "title": "Credential-Like Token Committed in Source",
        "regex": re.compile(r"AKIA[0-9A-Z]{16}|-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----|\bghp_[A-Za-z0-9]{30,}|\bxox[baprs]-[A-Za-z0-9-]{10,}|AIza[0-9A-Za-z_\-]{35}|\bsk-[A-Za-z0-9]{24,}"),
        "advice": "Revoke and rotate this credential immediately (it is in git history), then load it from the environment or a secrets manager.",
        "example": {"py": 'API_KEY = os.environ["SERVICE_API_KEY"]', "js": "const apiKey = process.env.SERVICE_API_KEY;"},
    },
    {
        "id": "eval-exec", "severity": "high", "category": "Security",
        "title": "Dynamic Code Execution (eval/exec)",
        "regex": re.compile(r"\b(?:eval|exec)\s*\("),
        "advice": "Avoid eval/exec on dynamic input; use safe parsers (ast.literal_eval, JSON.parse).",
        "example": {"py": "value = ast.literal_eval(text)", "js": "const value = JSON.parse(text);"},
    },
    {
        "id": "shell-true", "severity": "medium", "category": "Security",
        "title": "Subprocess With shell=True",
        "regex": re.compile(r"subprocess\.\w+\(.*shell\s*=\s*True"),
        "advice": "Pass an argument list and drop shell=True so user input can never be interpreted by a shell.",
        "example": {"py": 'subprocess.run(["git", "clone", url], check=True)'},
    },
    {
        "id": "tls-verify-off", "severity": "medium", "category": "Security",
        "title": "TLS Certificate Verification Disabled",
        "regex": re.compile(r"verify\s*=\s*False|rejectUnauthorized\s*:\s*false", re.IGNORECASE),
        "advice": "Keep certificate verification on; trust a custom CA bundle instead of disabling checks.",
        "example": {"py": 'requests.get(url, verify="/path/to/ca-bundle.pem")'},
    },
    {
        "id": "unsafe-deserialize", "severity": "medium", "category": "Security",
        "title": "Unsafe Deserialization (pickle / yaml.load)",
        "regex": re.compile(r"\bpickle\.loads?\(|\byaml\.load\((?!.*Loader)"),
        "advice": "Never unpickle untrusted data; use yaml.safe_load and JSON for data exchange.",
        "example": {"py": "data = yaml.safe_load(stream)"},
    },
    {
        "id": "debug-enabled", "severity": "medium", "category": "Security",
        "title": "Debug Mode Hard-Enabled",
        "regex": re.compile(r"^\s*DEBUG\s*=\s*True\b"),
        "advice": "Drive debug mode from an environment variable that defaults to off.",
        "example": {"py": 'DEBUG = os.getenv("DEBUG", "0") == "1"'},
    },
    {
        "id": "cors-wildcard", "severity": "medium", "category": "Security",
        "title": "CORS Allows Every Origin",
        "regex": re.compile(r"allow_origins\s*=\s*\[\s*[\"']\*[\"']\s*\]"),
        "advice": "List the exact frontend origins; wildcard CORS plus credentials exposes authenticated APIs.",
        "example": {"py": 'allow_origins=["https://app.example.com"]'},
    },
    {
        "id": "weak-hash", "severity": "low", "category": "Security",
        "title": "Weak Hash Algorithm (MD5/SHA-1)",
        "regex": re.compile(r"hashlib\.(?:md5|sha1)\("),
        "advice": "Use SHA-256+ for integrity, and bcrypt/argon2 for passwords.",
        "example": {"py": "hashlib.sha256(data).hexdigest()"},
    },
    {
        "id": "bare-except", "severity": "medium", "category": "Reliability",
        "title": "Overly Broad Exception Handler (Bare except)",
        "regex": re.compile(r"^\s*except\s*:\s*$"),
        "advice": "Catch specific exception types and log or handle failures explicitly.",
        "example": {"py": "except (KeyError, ValueError) as exc:\n    logger.warning(\"lookup failed: %s\", exc)\n    return None"},
    },
    {
        "id": "empty-catch", "severity": "medium", "category": "Reliability",
        "title": "Empty catch Block Swallows Errors",
        "regex": re.compile(r"catch\s*(?:\([^)]*\))?\s*\{\s*\}"),
        "advice": "Log or surface the error; silent failures make production bugs invisible.",
        "example": {"js": "catch (err) {\n  console.error('save failed', err);\n  showToast('Could not save');\n}"},
    },
    {
        "id": "wildcard-import", "severity": "low", "category": "Maintainability",
        "title": "Wildcard Import Hides Name Origins",
        "regex": re.compile(r"^\s*from\s+[\w.]+\s+import\s+\*"),
        "advice": "Import only the names you use so readers and tools can trace them.",
        "example": {"py": "from app.models import User, Order"},
    },
    {
        "id": "debug-print", "severity": "low", "category": "Maintainability",
        "title": "Raw Console/Debug Output in Source",
        "regex": re.compile(r"\bconsole\.log\s*\("),
        "advice": "Use a structured logger with configurable log levels instead of raw console.log.",
        "aggregate": True, "min_count": 1,
        "example": {"js": "logger.info('order created', { orderId });"},
    },
    {
        "id": "print-debug", "severity": "low", "category": "Maintainability",
        "title": "print() Used Instead of Logging",
        "regex": re.compile(r"^\s*print\s*\("),
        "advice": "Use the logging module so output can be filtered, formatted and shipped.",
        "aggregate": True, "min_count": 4, "langs": {"Python"}, "skip_names": ("cli", "script", "manage", "__main__", "setup", "demo"),
        "example": {"py": 'logger = logging.getLogger(__name__)\nlogger.info("processed %d items", n)'},
    },
    {
        "id": "todo-debt", "severity": "low", "category": "Technical Debt",
        "title": "Unresolved TODO / FIXME Marker",
        "regex": re.compile(r"(?:#|//|/\*|\*|<!--)\s*(TODO|FIXME|HACK|XXX)\b[:\s-]*(.*)"),
        "advice": "Convert inline TODO/FIXME items into tracked issues or resolve before release.",
    },
]

SECURITY_RULES_SKIPPED_IN_TESTS = {r["id"] for r in ISSUE_RULES if r["category"] == "Security"} | {"debug-print", "print-debug"}
ENV_FILE_RE = re.compile(r"(?:^|/)\.env(?:\.(?:local|production|prod|development|staging))?$")


def _example_for(rule: Dict[str, Any], lang: str):
    ex = rule.get("example") or {}
    return ex.get("py") if lang == "Python" and "py" in ex else ex.get("js") or ex.get("py")


def _issue(f, line_no, rule_id, severity, category, title, snippet, advice, example=None, count=1):
    snip = snippet.strip()[:160]
    return {
        "id": f"{f['path']}:{line_no}:{rule_id}",
        "rule": rule_id,
        "fp": f"{f['path']}|{rule_id}|{snip}",
        "severity": severity,
        "category": category,
        "title": title,
        "file": f["path"],
        "line": line_no,
        "snippet": snip,
        "advice": advice,
        "example": example,
        "count": count,
    }


def scan_deep_issues(files: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    issues: List[Dict[str, Any]] = []

    for f in files:
        # A committed .env is the most common real-world leak, so it gets a file-level rule.
        if ENV_FILE_RE.search(f["path"]):
            issues.append(_issue(
                f, 1, "committed-env", "high", "Security", "Environment File Committed to Repository",
                f"{f['path']} ({len(f['content'].splitlines())} lines)",
                "Remove it from git (git rm --cached), rotate every value inside, add it to .gitignore and commit a sanitized .env.example instead.",
                "echo '.env' >> .gitignore\ngit rm --cached .env",
            ))
        if f["lang"] in {"Markdown", "JSON"}:
            continue

        is_test = f.get("role") == "Test Suite"
        base = f["path"].rsplit("/", 1)[-1].lower()
        lines = f["content"].splitlines()
        aggregates: Dict[str, List[int]] = {}

        suppressed_file = is_file_suppressed(f["content"])
        for idx, line in enumerate(lines, start=1):
            if suppressed_file or SUPPRESS_MARKER in line:
                continue
            for rule in ISSUE_RULES:
                if is_test and rule["id"] in SECURITY_RULES_SKIPPED_IN_TESTS:
                    continue
                if rule.get("langs") and f["lang"] not in rule["langs"]:
                    continue
                if not rule["regex"].search(line):
                    continue
                if rule.get("aggregate"):
                    aggregates.setdefault(rule["id"], []).append(idx)
                    continue
                issues.append(_issue(
                    f, idx, rule["id"], rule["severity"], rule["category"], rule["title"],
                    line, rule["advice"], _example_for(rule, f["lang"]),
                ))

        for rule in ISSUE_RULES:
            hits = aggregates.get(rule["id"])
            if not hits or len(hits) < rule.get("min_count", 1):
                continue
            if any(k in base for k in rule.get("skip_names", ())):
                continue
            title = rule["title"] + (f" ({len(hits)} occurrences)" if len(hits) > 1 else "")
            issues.append(_issue(f, hits[0], rule["id"], rule["severity"], rule["category"], title,
                                 lines[hits[0] - 1], rule["advice"], _example_for(rule, f["lang"]), count=len(hits)))

        # Metrics-driven findings (all languages)
        metrics = f.get("metrics") or {}
        approx = " (approx.)" if metrics.get("approximate") else ""
        complex_lines = {fn["line"] for fn in metrics.get("functions", []) if fn["complexity"] >= 15}
        for fn in metrics.get("functions", []):
            if fn["complexity"] >= 15:
                issues.append(_issue(
                    f, fn["line"], "high-complexity", "medium", "Maintainability",
                    f"High Cyclomatic Complexity in `{fn['name']}` ({fn['complexity']}{approx})",
                    f"{fn['name']}(...) — {fn['length']} lines, complexity {fn['complexity']}",
                    "Split into smaller single-purpose functions, replace long if/elif chains with lookup tables or early returns, and unit-test each piece.",
                ))
            if f["lang"] != "Python" and fn["length"] > 80 and fn["line"] not in complex_lines:
                issues.append(_issue(
                    f, fn["line"], "long-fn", "medium", "Maintainability",
                    f"Long Function `{fn['name']}` ({fn['length']} lines{approx})",
                    f"{fn['name']}(...)",
                    "Break long functions/components into focused, independently testable pieces.",
                ))

        # Python AST checks for long functions, mutable defaults and silently swallowed exceptions
        if f["lang"] == "Python":
            try:
                tree = ast.parse(f["content"])
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    end_line = getattr(node, "end_lineno", node.lineno)
                    if end_line - node.lineno > 65 and node.lineno not in complex_lines:
                        issues.append(_issue(
                            f, node.lineno, "long-fn", "medium", "Maintainability",
                            f"Long Function `{node.name}` ({end_line - node.lineno} lines)", f"def {node.name}(...)",
                            "Break long functions into focused, unit-testable helper functions."))
                    for default in node.args.defaults:
                        if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                            snippet = lines[node.lineno - 1] if node.lineno <= len(lines) else node.name
                            issues.append(_issue(
                                f, node.lineno, "mutable-default", "medium", "Reliability",
                                f"Mutable Default Argument in `{node.name}`", snippet,
                                "Use None as default and initialize a new list/dict inside the function body.",
                                f"def {node.name}(items=None):\n    items = [] if items is None else items"))
                elif isinstance(node, ast.ExceptHandler) and node.type is not None:
                    if all(isinstance(s, ast.Pass) for s in node.body) and not (node.lineno <= len(lines) and SUPPRESS_MARKER in lines[node.lineno - 1]):
                        issues.append(_issue(
                            f, node.lineno, "silent-except", "medium", "Reliability",
                            "Exception Silently Swallowed (except ... pass)",
                            lines[node.lineno - 1] if node.lineno <= len(lines) else "except ...: pass",
                            "At minimum log the exception; silent failures hide data corruption and outages.",
                            "except OSError as exc:\n    logger.warning(\"cleanup failed: %s\", exc)"))

    sev_rank = {"high": 0, "medium": 1, "low": 2}
    issues.sort(key=lambda x: (sev_rank.get(x["severity"], 3), x["file"], x["line"]))
    return issues


def compute_quality_score(issues: List[Dict[str, Any]], total_lines: int) -> int:
    """Density-aware: a big repo isn't punished the same as a tiny one for the same finding count."""
    weights = {"high": 10.0, "medium": 3.0, "low": 0.5}
    soft_rules = {"high-complexity", "long-fn"}  # numerous + correlated with each other; scored separately under Maintainability
    penalty = sum(1.2 if i["rule"] in soft_rules else weights.get(i["severity"], 0) for i in issues)
    return max(15, round(100 * math.exp(-penalty / (60 + 0.01 * total_lines))))


def grade_resume_and_practical_readiness(
    repo: Dict[str, Any],
    files: List[Dict[str, Any]],
    deps: List[Dict[str, str]],
    edges: List[Dict[str, str]],
    issues: List[Dict[str, Any]],
    endpoints: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Evaluates how strong the repository is for practical production use, portfolio, and resume impact."""
    paths_lower = [f["path"].lower() for f in files]
    names_lower = {f["name"].lower() for f in files}

    has_readme = any(n.startswith("readme") for n in names_lower)
    readme_file = next((f for f in files if f["name"].lower().startswith("readme")), None)
    readme_rich = bool(readme_file and len(readme_file["content"]) > 400 and "```" in readme_file["content"])
    has_tests = any(f["role"] == "Test Suite" for f in files)
    has_docker = "dockerfile" in names_lower or "docker-compose.yml" in names_lower
    has_ci = any(".github/workflows" in p for p in paths_lower)
    has_env_example = ".env.example" in names_lower
    has_modular_structure = len({f["dir"] for f in files}) >= 3 and len(edges) >= 2
    high_issues = [i for i in issues if i["severity"] == "high"]

    dimensions = [
        {
            "name": "Documentation & Setup Clarity",
            "score": 95 if readme_rich else (68 if has_readme else 25),
            "verdict": "Strong README with runnable code blocks." if readme_rich else ("Basic README present; add setup steps & architecture diagram." if has_readme else "Missing README.md — recruiters won't know what the project does."),
        },
        {
            "name": "Architecture & Modularity",
            "score": 90 if has_modular_structure else 60,
            "verdict": f"Clean multi-layer layout with {len(edges)} internal module links." if has_modular_structure else "Flat structure; separate routes/UI, services, and data layers.",
        },
        {
            "name": "Testing & Verification",
            "score": 88 if has_tests else 28,
            "verdict": "Automated test suite detected." if has_tests else "No automated tests found — adding unit/API tests is the fastest way to boost engineering credibility.",
        },
        {
            "name": "Production & DevOps Readiness",
            "score": min(100, 40 + (25 if has_docker else 0) + (20 if has_ci else 0) + (15 if has_env_example else 0)),
            "verdict": ", ".join(
                [x for x in ["Dockerized" if has_docker else "", "CI/CD workflow" if has_ci else "", ".env.example included" if has_env_example else ""] if x]
            ) or "Missing Dockerfile, CI workflow, and .env.example for one-command reproducibility.",
        },
        {
            "name": "Security & Code Hygiene",
            "score": max(35, 95 - len(high_issues) * 18 - min(30, len([i for i in issues if i["severity"] == "medium"]) * 4)),
            "verdict": f"{len(high_issues)} high-severity security/bug finding(s) require fixing." if high_issues else "No high-severity security issues detected by static analysis.",
        },
    ]

    overall = round(sum(d["score"] for d in dimensions) / len(dimensions))
    tier = (
        "Production / Recruiter Standout" if overall >= 85
        else "Strong Portfolio Project" if overall >= 70
        else "Promising — Needs Polish" if overall >= 55
        else "Early Prototype"
    )

    code_langs = [f["lang"] for f in files if f["lang"] not in {"Markdown", "JSON", "YAML", "Docker", "Other"}]
    primary_lang = max(set(code_langs), key=code_langs.count) if code_langs else (files[0]["lang"] if files else "Software")
    top_deps = ", ".join(d["name"] for d in deps[:4]) or primary_lang
    resume_bullets = [
        f"Built {repo['name']}, a modular {primary_lang} application ({len(files)} source files, {sum(f['lines_count'] for f in files):,} LOC) using {top_deps}.",
    ]
    if endpoints:
        resume_bullets.append(f"Designed and implemented {len(endpoints)} REST endpoint(s) including {', '.join(e['method'] + ' ' + e['path'] for e in endpoints[:3])}.")
    if has_docker or has_ci:
        resume_bullets.append("Containerized and automated build/deployment workflows for reproducible local and cloud execution.")
    if has_tests:
        resume_bullets.append("Implemented automated unit/integration tests to verify core business logic and prevent regressions.")

    return {
        "overall_score": overall,
        "tier": tier,
        "practical_usability": "Ready for deployment with minor hardening." if overall >= 80 else "Usable locally; add tests, error handling, and deployment configs before production.",
        "dimensions": dimensions,
        "resume_bullets": resume_bullets,
        "quick_wins": [d["verdict"] for d in dimensions if d["score"] < 75][:4],
    }


def suggest_missing_features(
    files: List[Dict[str, Any]],
    deps: List[Dict[str, str]],
    endpoints: List[Dict[str, Any]],
    issues: List[Dict[str, Any]],
) -> List[Dict[str, str]]:
    """Recommends concrete high-value features the project should add next."""
    names_lower = {f["name"].lower() for f in files}
    all_text = "\n".join(f["content"].lower() for f in files[:40])
    recs: List[Dict[str, str]] = []

    if not any(f["role"] == "Test Suite" for f in files):
        recs.append({
            "priority": "High",
            "title": "Automated Test Suite (Unit + API Integration)",
            "why": "No test files were detected. Automated tests catch regressions and dramatically strengthen resume/production credibility.",
            "how": "Add a `tests/` directory covering core service functions and critical edge cases.",
        })
    if endpoints and not any(k in all_text for k in ("ratelimit", "rate_limit", "slowapi", "limiter")):
        recs.append({
            "priority": "High",
            "title": "API Rate Limiting & Abuse Protection",
            "why": f"Found {len(endpoints)} HTTP endpoint(s) without visible rate-limiting middleware.",
            "how": "Add per-IP token-bucket or sliding-window rate limiting middleware before route handlers.",
        })
    if endpoints and not any(k in all_text for k in ("jwt", "oauth", "bearer", "api_key", "auth")):
        recs.append({
            "priority": "High",
            "title": "Authentication & Access Control",
            "why": "Exposed routes have no detected authentication or API key verification layer.",
            "how": "Introduce JWT or API-key dependency injection on mutating endpoints.",
        })
    if "dockerfile" not in names_lower:
        recs.append({
            "priority": "Medium",
            "title": "Docker & One-Command Compose Setup",
            "why": "Adding a Dockerfile and docker-compose.yml lets anyone run your project without dependency mismatches.",
            "how": "Add a multi-stage Dockerfile and `.env.example` documenting required variables.",
        })
    if not any(".github/workflows" in f["path"].lower() for f in files):
        recs.append({
            "priority": "Medium",
            "title": "GitHub Actions CI Pipeline",
            "why": "No CI workflow found under `.github/workflows/`.",
            "how": "Add a workflow that runs linting and tests automatically on every push and pull request.",
        })
    if not any(k in all_text for k in ("logging", "structlog", "winston", "pino", "slog")):
        recs.append({
            "priority": "Medium",
            "title": "Structured Observability & Health Metrics",
            "why": "Structured JSON logging and latency metrics make debugging production failures far easier.",
            "how": "Replace ad-hoc print/console logs with structured logging and a `/health` readiness endpoint.",
        })
    if any(i["severity"] == "high" for i in issues):
        recs.insert(0, {
            "priority": "Critical",
            "title": "Remediate High-Severity Static Security Findings",
            "why": f"Static analysis flagged {len([i for i in issues if i['severity'] == 'high'])} high-severity security issue(s).",
            "how": "Fix parameterized SQL queries, secret handling, and HTML sanitization before deploying.",
        })
    return recs[:6]


def generate_interview_questions(repo: Dict[str, Any], files: List[Dict[str, Any]], edges: List[Dict[str, str]], issues: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    entry = next((f["path"] for f in files if f["role"] == "Entry Point"), files[0]["path"])
    qs = [
        {
            "topic": "Architecture",
            "question": f"Walk me through what happens from the moment `{entry}` starts to serving a user request in {repo['name']}.",
            "tip": "Trace the entry point, core service layer, and data/state persistence boundary clearly.",
        },
        {
            "topic": "Scalability",
            "question": f"If traffic to {repo['name']} grew 10x overnight, which module would become the first bottleneck and how would you redesign it?",
            "tip": "Discuss database/storage locking, synchronous I/O, caching, and horizontal scaling.",
        },
    ]
    if issues:
        qs.append({
            "topic": "Security & Reliability",
            "question": f"Static analysis flagged '{issues[0]['title']}' in `{issues[0]['file']}:{issues[0]['line']}`. How would you fix and test this safely?",
            "tip": issues[0]["advice"],
        })
    if edges:
        qs.append({
            "topic": "Modularity",
            "question": f"Why did you split `{edges[0]['from']}` and `{edges[0]['to']}` into separate modules?",
            "tip": "Explain separation of concerns, independent testing, and dependency direction.",
        })
    return qs


def evaluate_repository(
    repo: Dict[str, Any],
    files: List[Dict[str, Any]],
    deps: List[Dict[str, str]],
    edges: List[Dict[str, str]],
    endpoints: List[Dict[str, Any]],
    env_vars: List[str],
) -> Dict[str, Any]:
    issues = scan_deep_issues(files)
    quality_score = compute_quality_score(issues, sum(f["lines_count"] for f in files))
    resume_audit = grade_resume_and_practical_readiness(repo, files, deps, edges, issues, endpoints)
    missing_features = suggest_missing_features(files, deps, endpoints, issues)
    interview_questions = generate_interview_questions(repo, files, edges, issues)
    return {
        "quality_score": quality_score,
        "issues": issues,
        "resume_audit": resume_audit,
        "missing_features": missing_features,
        "interview_questions": interview_questions,
    }
