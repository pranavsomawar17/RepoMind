import re
import uuid
from typing import Any, Dict, List, Optional
import httpx
from app.core.config import settings

STOPWORDS = {
    "the", "and", "for", "with", "how", "does", "what", "where", "this", "that",
    "file", "code", "repo", "repository", "can", "you", "explain", "about", "from",
    "into", "are", "show", "tell", "give", "should", "would", "could", "make",
}


def retrieve_relevant_files(
    analysis: Dict[str, Any],
    files: List[Dict[str, Any]],
    question: str,
    history: List[Dict[str, Any]],
    file_scope: Optional[str] = None,
) -> List[Dict[str, Any]]:
    q_lower = question.lower()
    is_follow_up = bool(re.search(r"\b(it|this|that|those|more|detail|why|above|earlier)\b", q_lower)) and len(question.split()) < 14
    recent_files = set()
    if is_follow_up:
        for msg in history[-4:]:
            for c in msg.get("citations", []):
                if c.get("file"):
                    recent_files.add(c["file"])

    terms = [t for t in set(re.findall(r"[a-z0-9_./-]{2,}", q_lower)) if t not in STOPWORDS]
    candidates = [f for f in files if f["path"] == file_scope] if file_scope else files
    fmeta_map = {m["path"]: m for m in analysis.get("files_meta", [])}

    scored = []
    for f in candidates:
        score = 0
        p_lower = f["path"].lower()
        c_lower = f["content"].lower()
        meta = fmeta_map.get(f["path"], {})

        if f["path"] in recent_files:
            score += 6
        if p_lower in q_lower or f["path"].rsplit("/", 1)[-1].lower() in q_lower:
            score += 25

        for term in terms:
            if term in p_lower:
                score += 8
            if any(term in s["name"].lower() for s in meta.get("symbols", [])):
                score += 10
            if any(term in e["path"].lower() for e in meta.get("endpoints", [])):
                score += 10
            occ = c_lower.count(term)
            if occ:
                score += min(8, occ * 2)

        if score <= 0:
            continue

        lines = f["content"].splitlines()
        best_line = 1
        best_line_score = 0
        for idx, ln in enumerate(lines, start=1):
            ln_low = ln.lower()
            ls = sum(2 for t in terms if t in ln_low)
            if ls > best_line_score:
                best_line_score = ls
                best_line = idx

        start = max(0, best_line - 3)
        end = min(len(lines), best_line + 8)
        excerpt = "\n".join(f"{start + i + 1}: {ln}" for i, ln in enumerate(lines[start:end]))
        scored.append({"file": f, "meta": meta, "score": score, "best_line": best_line, "excerpt": excerpt})

    scored.sort(key=lambda x: -x["score"])
    return scored[:4]


def answer_question(
    analysis: Dict[str, Any],
    files: List[Dict[str, Any]],
    question: str,
    history: List[Dict[str, Any]],
    file_scope: Optional[str] = None,
    gemini_api_key: Optional[str] = None,
) -> Dict[str, Any]:
    api_key = (gemini_api_key or settings.gemini_api_key or "").strip()
    hits = retrieve_relevant_files(analysis, files, question, history, file_scope)

    if api_key:
        try:
            return _query_gemini_rag(analysis, question, history, hits, api_key)
        except Exception as exc:
            reason = str(exc).replace(api_key, "***")[:160]
            local = _local_grounded_answer(analysis, question, hits, file_scope)
            local["text"] = f"*(Live Gemini call fell back to the local grounded engine: {reason})*\n\n" + local["text"]
            return local

    return _local_grounded_answer(analysis, question, hits, file_scope)


def _reply(msg_id: str, text: str, citations=None, snippets=None, provenance: str = "Verified from Repository") -> Dict[str, Any]:
    return {"id": msg_id, "role": "assistant", "provenance": provenance, "text": text, "citations": citations or [], "snippets": snippets or []}


def _answer_plan(msg_id, analysis, ins) -> Dict[str, Any]:
    proj = ins["projection"]
    top = ins["action_plan"][:4]
    lines = "\n".join(f"{i}. **[{a['priority']}] {a['title']}** (effort {a['effort']}, ≈+{a['gain']} health) — {a['why']}" for i, a in enumerate(top, 1))
    text = (f"Health is **{ins['health']['score']}/100 ({ins['health']['grade']})**. Do these first:\n\n{lines}\n\n"
            f"Finishing the top 3 should lift health to about **{proj['after_top3']}**; every quick win gets you to **{proj['after_quick_wins']}**.")
    cites = [{"file": e["file"], "line": e["line"]} for a in top for e in a["evidence"][:1]]
    return _reply(msg_id, text, cites)


def _answer_hotspot(msg_id, analysis, ins, hits) -> Dict[str, Any]:
    named = hits[0]["file"]["path"] if hits and hits[0]["score"] >= 25 else None
    spots = [h for h in ins["hotspots"] if not named or h["path"] == named]
    if not spots:
        return _reply(msg_id, f"`{named}` isn't among this repo's riskiest files — no refactor pressure on it right now.", [{"file": named, "line": 1}])
    h = spots[0]
    fm = next((f for f in analysis["files_meta"] if f["path"] == h["path"]), {})
    fns = (fm.get("metrics") or {}).get("functions", [])[:3]
    fn_text = "\n".join(f"- `{f['name']}` (line {f['line']}): complexity {f['complexity']}, {f['length']} lines" for f in fns)
    plan = next((a for a in ins["action_plan"] if h["path"] in a["title"]), None)
    text = f"**`{h['path']}`** has risk **{h['risk']}/100** (relative to this repo): " + "; ".join(h["reasons"]) + ".\n"
    if fn_text:
        text += f"\n**Heaviest functions:**\n{fn_text}\n"
    if plan:
        text += f"\n**Suggested refactor:** {plan['how']}"
    return _reply(msg_id, text, [{"file": h["path"], "line": (fns[0]["line"] if fns else 1)}])


def _answer_testing(msg_id, analysis, ins) -> Dict[str, Any]:
    t = ins["testing"]
    if not t["has_tests"]:
        return _reply(msg_id, "No test files were found. Start with the riskiest module — see the **Action Plan** tab for a ready-made test skeleton.")
    rows = "\n".join(f"- `{u['path']}` ({u['lines']} lines, max complexity {u['max_complexity']})" for u in t["untested"][:5])
    text = (f"{t['test_files']} test file(s) directly reference **{round(t['referenced_ratio'] * 100)}%** of source modules. "
            f"Not referenced by name in any test (they may be covered indirectly):\n{rows or '- none'}")
    return _reply(msg_id, text, [{"file": u["path"], "line": 1} for u in t["untested"][:5]])


def _answer_cycles(msg_id, analysis, ins) -> Dict[str, Any]:
    cycles = ins["architecture"]["cycles"]
    if not cycles:
        return _reply(msg_id, f"No circular imports among the {ins['architecture']['edge_count']} internal dependency edges detected.")
    text = "**Circular dependencies:**\n" + "\n".join(f"- {' → '.join(c['path'])}" for c in cycles[:3])
    return _reply(msg_id, text, [{"file": p, "line": 1} for p in cycles[0]["path"][:-1]])


def _insight_answer(analysis, q: str, msg_id: str, hits):
    ins = analysis.get("insights")
    if not ins:
        return None
    if re.search(r"fix first|prioriti[sz]e|next step|what should i (?:fix|do|improve|work)|roadmap|action plan|quick win|where (?:do|should) i start", q):
        return _answer_plan(msg_id, analysis, ins)
    if re.search(r"hotspot|risky|refactor|too complex|complexity|biggest file", q):
        return _answer_hotspot(msg_id, analysis, ins, hits)
    if re.search(r"\b(?:tests?|testing|coverage|untested)\b", q):
        return _answer_testing(msg_id, analysis, ins)
    if re.search(r"circular|cycle|coupling", q):
        return _answer_cycles(msg_id, analysis, ins)
    return None


def _local_grounded_answer(
    analysis: Dict[str, Any],
    question: str,
    hits: List[Dict[str, Any]],
    file_scope: Optional[str],
) -> Dict[str, Any]:
    q = question.lower()
    msg_id = f"msg_{uuid.uuid4().hex[:10]}"

    # Intent: prioritized improvements, hotspots, tests, cycles (insights engine)
    if (insight := _insight_answer(analysis, q, msg_id, hits)) is not None:
        return insight

    # Intent: Resume / Portfolio / Improvement
    if re.search(r"\b(resume|portfolio|recruiter|improv|missing|grade|score|practical)\b", q):
        audit = analysis["resume_audit"]
        missing = analysis["missing_features"][:4]
        text = (
            f"**Portfolio & Practical Readiness:** **{audit['overall_score']}/100 ({audit['tier']})**\n"
            f"{audit['practical_usability']}\n\n"
            f"**Top Recommended Improvements:**\n"
            + "\n".join(f"- **[{m['priority']}] {m['title']}**: {m['why']}" for m in missing)
        )
        return {"id": msg_id, "role": "assistant", "provenance": "Verified from Repository", "text": text, "citations": [], "snippets": []}

    # Intent: Bugs / Security / Issues
    if re.search(r"\b(bug|security|vulnerab|issue|quality|smell|todo|fixme|risk)\b", q):
        issues = [i for i in analysis["issues"] if not file_scope or i["file"] == file_scope]
        if not issues:
            return {
                "id": msg_id, "role": "assistant", "provenance": "Verified from Repository",
                "text": "No static security, reliability, or code-quality issues were detected in the scanned scope.",
                "citations": [], "snippets": [],
            }
        bullets = "\n".join(f"- **[{i['severity'].upper()}] {i['title']}** at `{i['file']}:{i['line']}` — {i['advice']}" for i in issues[:6])
        return {
            "id": msg_id, "role": "assistant", "provenance": "Verified from Repository",
            "text": f"Static analysis detected **{len(issues)} issue(s)** grounded in the source code:\n\n{bullets}",
            "citations": [{"file": i["file"], "line": i["line"]} for i in issues[:6]],
            "snippets": [{"file": i["file"], "line": i["line"], "code": f"{i['line']}: {i['snippet']}"} for i in issues[:2]],
        }

    # Intent: Architecture / Flow
    if re.search(r"\b(architecture|flow|structure|overview|bootstrap|entry\s*point)\b", q) and not any(h["score"] >= 25 for h in hits):
        flow = "\n".join(f"{s['step']}. **{s['title']}** (`{s['file']}`): {s['detail']}" for s in analysis["execution_flow"])
        return {
            "id": msg_id, "role": "assistant", "provenance": "Verified from Repository",
            "text": f"**Architecture:** {analysis['intro']['architecture_explanation']}\n\n**Execution Flow:**\n{flow}",
            "citations": [{"file": s["file"], "line": 1} for s in analysis["execution_flow"]],
            "snippets": [],
        }

    # Intent: Specific files/symbols matched
    if hits:
        top = hits[0]
        f = top["file"]
        meta = top["meta"]
        syms = ", ".join(f"`{s['name']}` ({s['kind']}, L{s['line']})" for s in meta.get("symbols", [])[:6]) or "no top-level classes/functions"
        incoming = [e["from"] for e in analysis["edges"] if e["to"] == f["path"]]
        outgoing = [e["to"] for e in analysis["edges"] if e["from"] == f["path"]]
        text = f"The closest verified match in **{analysis['full_name']}** is **`{f['path']}`** ({f['lang']}, {f['role']}, {f['lines_count']} lines).\n\n"
        text += f"- **Symbols:** {syms}\n"
        if outgoing:
            text += f"- **Imports:** {', '.join(f'`{p}`' for p in outgoing)}\n"
        if incoming:
            text += f"- **Imported By:** {', '.join(f'`{p}`' for p in incoming)}\n"
        if len(hits) > 1:
            others = ", ".join(f"`{h['file']['path']}` (L{h['best_line']})" for h in hits[1:])
            text += f"\n**Other Relevant Files:** {others}"
        return {
            "id": msg_id, "role": "assistant", "provenance": "Verified from Repository", "text": text,
            "citations": [{"file": h["file"]["path"], "line": h["best_line"]} for h in hits],
            "snippets": [{"file": h["file"]["path"], "line": h["best_line"], "code": h["excerpt"]} for h in hits[:2]],
        }

    # Strict anti-hallucination admission
    return {
        "id": msg_id, "role": "assistant", "provenance": "Not Found in Indexed Files",
        "text": f"I could not find any verified reference to **\"{question}\"** in the {len(analysis['files_meta'])} indexed files of **{analysis['full_name']}**. Rather than guessing, I can confirm this is not present in the indexed codebase.",
        "citations": [], "snippets": [],
    }


def _query_gemini_rag(analysis, question, history, hits, api_key) -> Dict[str, Any]:
    context = "\n\n".join(
        f"FILE: {h['file']['path']} ({h['file']['lang']})\n```\n{h['file']['content'][:3000]}\n```"
        for h in hits
    ) or "(No directly matching files retrieved)"

    ins = analysis.get("insights") or {}
    facts = ""
    if ins:
        top = "; ".join(f"[{a['priority']}] {a['title']}" for a in ins["action_plan"][:5])
        spots = ", ".join(f"{h['path']} (risk {h['risk']})" for h in ins["hotspots"][:3])
        facts = f" Verified analysis facts — health {ins['health']['score']}/100; top actions: {top}; hotspots: {spots}."
    system_prompt = (
        f"You are RepoMind, a strictly grounded codebase intelligence assistant analyzing {analysis['full_name']}. "
        "Never fabricate files or symbols. Always cite exact file paths. Distinguish verified code facts from architectural inferences. "
        "If information is not in the provided files, state clearly that it was not found." + facts
    )

    contents = [
        {"role": "user" if m["role"] == "user" else "model", "parts": [{"text": m["text"]}]}
        for m in history[-6:]
    ]
    contents.append({"role": "user", "parts": [{"text": f"Retrieved Codebase Context:\n{context}\n\nQuestion: {question}"}]})

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{settings.gemini_model}:generateContent"
    with httpx.Client(timeout=25.0) as client:
        resp = client.post(
            url,
            headers={"x-goog-api-key": api_key},  # header, not ?key=, so it can never leak via an exception message
            json={
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": contents,
                "generationConfig": {"temperature": 0.2, "maxOutputTokens": 1000},
            },
        )
        resp.raise_for_status()
        data = resp.json()
        text = data["candidates"][0]["content"]["parts"][0]["text"]

    return {
        "id": f"msg_{uuid.uuid4().hex[:10]}",
        "role": "assistant",
        "provenance": f"Live {settings.gemini_model} RAG (Grounded)",
        "text": text,
        "citations": [{"file": h["file"]["path"], "line": h["best_line"]} for h in hits],
        "snippets": [{"file": h["file"]["path"], "line": h["best_line"], "code": h["excerpt"]} for h in hits[:1]],
    }
