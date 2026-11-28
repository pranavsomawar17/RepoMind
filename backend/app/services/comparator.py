from typing import Any, Dict, List


def compare_repositories(repo_a: Dict[str, Any], repo_b: Dict[str, Any]) -> Dict[str, Any]:
    """Judges two repositories head-to-head across quality, portfolio readiness, architecture, and feature gaps."""
    score_a = round(repo_a["quality_score"] * 0.45 + repo_a["resume_audit"]["overall_score"] * 0.55)
    score_b = round(repo_b["quality_score"] * 0.45 + repo_b["resume_audit"]["overall_score"] * 0.55)

    if score_a > score_b + 3:
        winner = repo_a["full_name"]
        verdict = f"{repo_a['full_name']} leads overall ({score_a} vs {score_b}), driven by stronger engineering readiness and code hygiene."
    elif score_b > score_a + 3:
        winner = repo_b["full_name"]
        verdict = f"{repo_b['full_name']} leads overall ({score_b} vs {score_a}), showing higher production/portfolio maturity."
    else:
        winner = "Tie / Close Match"
        verdict = f"Both repositories are closely matched ({score_a} vs {score_b}), with different architectural trade-offs."

    def capabilities_of(r: Dict[str, Any]) -> Dict[str, bool]:
        roles = {f["role"] for f in r["files_meta"]}
        names = {f["name"].lower() for f in r["files_meta"]}
        return {
            "Automated Tests": "Test Suite" in roles,
            "Containerization (Docker)": "dockerfile" in names or "docker-compose.yml" in names,
            "CI/CD Workflows": "CI/CD" in roles,
            "REST / HTTP Endpoints": len(r.get("endpoints", [])) > 0,
            "Environment Config": len(r.get("env_vars", [])) > 0,
            "Rich Architecture (>=3 edges)": len(r.get("edges", [])) >= 3,
            "Zero High-Severity Issues": not any(i["severity"] == "high" for i in r.get("issues", [])),
        }

    cap_a = capabilities_of(repo_a)
    cap_b = capabilities_of(repo_b)

    feature_gap_matrix = [
        {
            "capability": cap,
            "repo_a_has": cap_a[cap],
            "repo_b_has": cap_b[cap],
            "gap_note": (
                f"Adopt from {repo_b['name']}" if (not cap_a[cap] and cap_b[cap])
                else f"{repo_a['name']} advantage" if (cap_a[cap] and not cap_b[cap])
                else "Both present" if cap_a[cap] else "Missing in both"
            ),
        }
        for cap in cap_a
    ]

    metrics_table = [
        {"dimension": "Primary Language", "repo_a": repo_a["languages"][0]["name"] if repo_a["languages"] else "-", "repo_b": repo_b["languages"][0]["name"] if repo_b["languages"] else "-"},
        {"dimension": "Architecture Pattern", "repo_a": repo_a["intro"]["architecture_pattern"], "repo_b": repo_b["intro"]["architecture_pattern"]},
        {"dimension": "Indexed Files / LOC", "repo_a": f"{len(repo_a['files_meta'])} files ({repo_a['total_lines']:,} LOC)", "repo_b": f"{len(repo_b['files_meta'])} files ({repo_b['total_lines']:,} LOC)"},
        {"dimension": "Max Nesting Depth", "repo_a": f"{repo_a.get('max_depth', 1)} levels", "repo_b": f"{repo_b.get('max_depth', 1)} levels"},
        {"dimension": "Static Quality Score", "repo_a": f"{repo_a['quality_score']}/100 ({len(repo_a['issues'])} issues)", "repo_b": f"{repo_b['quality_score']}/100 ({len(repo_b['issues'])} issues)"},
        {"dimension": "Resume / Portfolio Score", "repo_a": f"{repo_a['resume_audit']['overall_score']}/100 ({repo_a['resume_audit']['tier']})", "repo_b": f"{repo_b['resume_audit']['overall_score']}/100 ({repo_b['resume_audit']['tier']})"},
        {"dimension": "Dependencies", "repo_a": str(len(repo_a["dependencies"])), "repo_b": str(len(repo_b["dependencies"]))},
    ]

    ins_a, ins_b = repo_a.get("insights"), repo_b.get("insights")
    if ins_a and ins_b:
        metrics_table.insert(0, {"dimension": "Overall Health", "repo_a": f"{ins_a['health']['score']}/100 ({ins_a['health']['grade']})", "repo_b": f"{ins_b['health']['score']}/100 ({ins_b['health']['grade']})"})
        for ca, cb in zip(ins_a["health"]["categories"], ins_b["health"]["categories"]):
            metrics_table.append({"dimension": f"{ca['name']} score", "repo_a": str(ca["score"]), "repo_b": str(cb["score"])})
        metrics_table.append({"dimension": "Functions with complexity > 10", "repo_a": str(ins_a["complexity"]["buckets"]["complex"] + ins_a["complexity"]["buckets"]["very_complex"]), "repo_b": str(ins_b["complexity"]["buckets"]["complex"] + ins_b["complexity"]["buckets"]["very_complex"])})

    adopt_from_b: List[str] = [
        f"Add {row['capability']} — present in {repo_b['full_name']} but missing in {repo_a['full_name']}."
        for row in feature_gap_matrix
        if row["repo_b_has"] and not row["repo_a_has"]
    ]
    if repo_b["quality_score"] > repo_a["quality_score"]:
        adopt_from_b.append(f"Close the code hygiene gap ({repo_a['quality_score']} vs {repo_b['quality_score']}) by resolving high/medium issues in {repo_a['name']}.")

    return {
        "repo_a": {"id": repo_a["id"], "full_name": repo_a["full_name"], "composite_score": score_a, "categories": ins_a["health"]["categories"] if ins_a else []},
        "repo_b": {"id": repo_b["id"], "full_name": repo_b["full_name"], "composite_score": score_b, "categories": ins_b["health"]["categories"] if ins_b else []},
        "winner": winner,
        "verdict": verdict,
        "metrics_table": metrics_table,
        "feature_gap_matrix": feature_gap_matrix,
        "recommendations_for_repo_a": adopt_from_b or [f"{repo_a['full_name']} matches or exceeds {repo_b['full_name']} across all checked engineering capabilities."],
    }
