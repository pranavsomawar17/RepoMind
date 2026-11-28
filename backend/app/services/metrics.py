"""Per-file code metrics: cyclomatic complexity, function length, comment/docstring coverage.

Python uses the real AST. Brace languages (JS/TS/Go/Rust/Java/...) use a lightweight
brace-matcher, so their numbers are approximate and flagged as such in the UI.
"""
import ast
import re
from typing import Any, Dict, List, Optional

BRACE_LANGS = {
    "JavaScript", "TypeScript", "React JSX", "TypeScript JSX", "Go", "Rust",
    "Java", "Kotlin", "C#", "C++", "C", "C/C++", "PHP",
}
CODE_LANGS = BRACE_LANGS | {"Python", "Ruby", "Shell"}

# Decision points for non-Python languages (approximate cyclomatic complexity)
_DECISION_RE = re.compile(r"\b(?:if|for|while|case|catch|elif|except)\b|&&|\|\||\?\?|(?<!\?)\?(?![.?:])")
_COMMENT_PREFIXES = ("#", "//", "/*", "*", "<!--", "--")


def empty_metrics() -> Dict[str, Any]:
    return {
        "functions": [], "function_count": 0, "max_complexity": 0, "avg_complexity": 0.0,
        "max_fn_length": 0, "complexity_total": 0, "comment_ratio": 0.0,
        "public_defs": None, "documented_defs": None, "approximate": False,
    }


def _comment_ratio(lines: List[str]) -> float:
    non_blank = [l.strip() for l in lines if l.strip()]
    if not non_blank:
        return 0.0
    comments = sum(1 for l in non_blank if l.startswith(_COMMENT_PREFIXES))
    return round(comments / len(non_blank), 3)


def _py_decisions(node: ast.AST) -> int:
    if isinstance(node, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp)):
        return 1
    if isinstance(node, ast.BoolOp):
        return len(node.values) - 1
    if isinstance(node, ast.comprehension):
        return 1 + len(node.ifs)
    if hasattr(ast, "match_case") and isinstance(node, ast.match_case):
        return 1
    return 0


def _python_metrics(content: str) -> Optional[Dict[str, Any]]:
    try:
        tree = ast.parse(content)
    except SyntaxError:
        return None

    functions: List[Dict[str, Any]] = []
    public_defs = documented = 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if not node.name.startswith("_"):
                public_defs += 1
                if ast.get_docstring(node):
                    documented += 1
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end = getattr(node, "end_lineno", node.lineno)
            cc = 1 + sum(_py_decisions(n) for n in ast.walk(node) if n is not node)
            functions.append({"name": node.name, "line": node.lineno, "length": end - node.lineno + 1, "complexity": cc})

    file_cc = 1 + sum(_py_decisions(n) for n in ast.walk(tree))
    return {"functions": functions, "complexity_total": file_cc, "public_defs": public_defs, "documented_defs": documented}


def _brace_end(lines: List[str], start: int, lang: str) -> int:
    """Return 0-indexed line where the function body that begins at `start` closes."""
    quotes = "\"`" if lang == "Rust" else "\"'`"  # Rust lifetimes use a bare apostrophe
    paren = depth = 0
    started = False
    in_str: Optional[str] = None
    in_block = False
    limit = min(len(lines), start + 900)
    for i in range(start, limit):
        line = lines[i]
        j = 0
        while j < len(line):
            ch, two = line[j], line[j:j + 2]
            if in_block:
                if two == "*/":
                    in_block = False
                    j += 2
                else:
                    j += 1
                continue
            if in_str:
                if ch == "\\":
                    j += 2
                    continue
                if ch == in_str:
                    in_str = None
                j += 1
                continue
            if two == "//":
                break
            if two == "/*":
                in_block = True
                j += 2
                continue
            if ch in quotes:
                in_str = ch
            elif ch in "([":
                paren += 1
            elif ch in ")]":
                paren = max(0, paren - 1)
            elif ch == "{" and (started or paren == 0):
                started = True
                depth += 1
            elif ch == "}" and started:
                depth -= 1
                if depth == 0:
                    return i
            j += 1
        if in_str in ("\"", "'"):  # JSX text / lifetimes: quotes never span lines
            in_str = None
        if not started and i - start >= 3:  # expression-bodied arrow fn or declaration only
            return start
    return limit - 1


def _brace_metrics(content: str, lang: str, symbols: List[Dict[str, Any]]) -> Dict[str, Any]:
    lines = content.splitlines()
    functions: List[Dict[str, Any]] = []
    for sym in symbols:
        if sym.get("kind") != "function":
            continue
        start = sym["line"] - 1
        if start >= len(lines):
            continue
        end = _brace_end(lines, start, lang)
        body = "\n".join(lines[start:end + 1])
        functions.append({
            "name": sym["name"], "line": sym["line"], "length": end - start + 1,
            "complexity": 1 + len(_DECISION_RE.findall(body)),
        })
    return {"functions": functions, "complexity_total": 1 + len(_DECISION_RE.findall(content)), "public_defs": None, "documented_defs": None}


def compute_file_metrics(content: str, lang: str, symbols: List[Dict[str, Any]]) -> Dict[str, Any]:
    m = empty_metrics()
    if lang not in CODE_LANGS:
        return m
    lines = content.splitlines()
    raw: Optional[Dict[str, Any]] = None
    if lang == "Python":
        raw = _python_metrics(content)
    if raw is None and lang in BRACE_LANGS:
        raw = _brace_metrics(content, lang, symbols)
        m["approximate"] = True
    if raw is None:
        raw = {"functions": [], "complexity_total": 1 + len(_DECISION_RE.findall(content)), "public_defs": None, "documented_defs": None}
        m["approximate"] = True

    funcs = sorted(raw["functions"], key=lambda f: (-f["complexity"], -f["length"]))
    m.update({
        "functions": funcs[:25],
        "function_count": len(funcs),
        "max_complexity": funcs[0]["complexity"] if funcs else 0,
        "avg_complexity": round(sum(f["complexity"] for f in funcs) / len(funcs), 1) if funcs else 0.0,
        "max_fn_length": max((f["length"] for f in funcs), default=0),
        "complexity_total": raw["complexity_total"],
        "comment_ratio": _comment_ratio(lines),
        "public_defs": raw["public_defs"],
        "documented_defs": raw["documented_defs"],
    })
    return m
