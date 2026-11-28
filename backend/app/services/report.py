"""Renders an analysis as a shareable Markdown improvement report (checklist-style, paste into a PR or issue)."""
from typing import Any, Dict, List


def _evidence(items: List[Dict[str, Any]]) -> str:
    return "\n".join(f"  - `{e['file']}:{e['line']}`" + (f" — {e['note']}" if e.get("note") else "") for e in items)


def _action_block(a: Dict[str, Any]) -> str:
    head = f"- [ ] **[{a['priority']}] {a['title']}** · effort {a['effort']} · ≈ +{a['gain']} health"
    body = [head, f"  - Why: {a['why']}", f"  - How: {a['how']}"]
    if a.get("evidence"):
        body.append("  - Evidence:\n" + _evidence(a["evidence"]))
    snip = a.get("snippet")
    if snip:
        body.append(f"  - `{snip['filename']}`:\n\n    ```{snip['language']}\n" + "\n".join("    " + l for l in snip["code"].splitlines()) + "\n    ```")
    return "\n".join(body)


def build_markdown_report(analysis: Dict[str, Any]) -> str:
    ins = analysis.get("insights")
    out = [f"# RepoMind report — {analysis['full_name']}", "", f"_Analyzed {analysis['analyzed_at'][:16].replace('T', ' ')} UTC · {len(analysis['files_meta'])} files · {analysis['total_lines']:,} lines_", ""]
    if not ins:
        out.append("This analysis predates the insights engine. Re-scan the repository to generate the full report.")
        return "\n".join(out)

    h, proj = ins["health"], ins["projection"]
    out += [f"## Health: {h['score']}/100 ({h['grade']} — {h['label']})", ""]
    out += ["| Area | Score | Notes |", "|---|---|---|"] + [f"| {c['name']} | {c['score']} | {c['summary']} |" for c in h["categories"]] + [""]
    out += [f"Completing the top 3 actions should lift health to **≈{proj['after_top3']}**, all quick wins to **≈{proj['after_quick_wins']}**.", ""]

    out += ["## Key findings", ""] + [f"- **{x['title']}** — {x['detail']}" for x in ins["headlines"]] + [""]
    if ins["strengths"]:
        out += ["## What's already good", ""] + [f"- {s}" for s in ins["strengths"]] + [""]

    out += ["## Action plan", ""] + [_action_block(a) + "\n" for a in ins["action_plan"]]

    if ins["hotspots"]:
        out += ["## Hotspots (riskiest files)", "", "| File | Risk | Why |", "|---|---|---|"]
        out += [f"| `{x['path']}` | {x['risk']} | {'; '.join(x['reasons'][:3])} |" for x in ins["hotspots"][:8]] + [""]

    arch = ins["architecture"]
    if arch["cycles"]:
        out += ["## Circular dependencies", ""] + [f"- {' → '.join(c['path'])}" for c in arch["cycles"]] + [""]

    issues = analysis["issues"]
    if issues:
        out += [f"## Findings ({len(issues)})", "", "| Severity | Rule | Location | Message |", "|---|---|---|---|"]
        out += [f"| {i['severity']} | {i['rule']} | `{i['file']}:{i['line']}` | {i['title']} |" for i in issues[:60]]
        if len(issues) > 60:
            out.append(f"\n_…and {len(issues) - 60} more._")
        out.append("")
    return "\n".join(out)
