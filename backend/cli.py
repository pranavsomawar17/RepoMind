#!/usr/bin/env python3
"""RepoMind CLI — analyze any local directory or GitHub repository from the terminal."""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.services.analyzer import analyze_repository
from app.services.comparator import compare_repositories
from app.services.ingestion import IngestionError, ingest_repository
from app.services.report import build_markdown_report


def cmd_analyze(args: argparse.Namespace) -> int:
    try:
        ingested = ingest_repository(args.source, github_token=args.token)
    except IngestionError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    analysis, _ = analyze_repository(ingested)
    health = analysis["insights"]["health"]["score"]

    if args.json:
        print(json.dumps(analysis, indent=2))
    elif args.report:
        Path(args.report).write_text(build_markdown_report(analysis), encoding="utf-8")
        print(f"Wrote Markdown report to {args.report}")
    else:
        _print_summary(analysis)

    if args.fail_under is not None and health < args.fail_under:
        print(f"\nFAIL: health {health} is below --fail-under {args.fail_under}", file=sys.stderr)
        return 2
    return 0


def _print_summary(analysis: dict) -> None:
    ins, audit = analysis["insights"], analysis["resume_audit"]
    h = ins["health"]
    print(f"\n=== RepoMind Analysis: {analysis['full_name']} ===")
    print(f"Health        : {h['score']}/100 ({h['grade']} - {h['label']})")
    for c in h["categories"]:
        print(f"  {c['name']:<16} {c['score']:>3}  {c['summary']}")
    print(f"Files / LOC   : {len(analysis['files_meta'])} files, {analysis['total_lines']:,} lines (depth {analysis['max_depth']})")
    print(f"Quality Score : {analysis['quality_score']}/100 ({len(analysis['issues'])} finding(s))   Portfolio: {audit['overall_score']}/100 ({audit['tier']})")

    print("\nKey findings:")
    for x in ins["headlines"]:
        print(f"  [{x['tone'].upper():<4}] {x['title']}")
    print("\nAction plan (highest impact first):")
    for a in ins["action_plan"][:8]:
        print(f"  [{a['priority']}] {a['title']}  (effort {a['effort']}, ~+{a['gain']} health)")
        for e in a["evidence"][:2]:
            print(f"        {e['file']}:{e['line']}")
    proj = ins["projection"]
    print(f"\nProjection: top 3 actions -> ~{proj['after_top3']}, all quick wins -> ~{proj['after_quick_wins']}")
    print("\nGrounded resume bullets:")
    for b in audit["resume_bullets"]:
        print(f"  * {b}")
    print("\nTip: add --report report.md for a full checklist, or --fail-under 70 to gate CI.")


def cmd_compare(args: argparse.Namespace) -> int:
    try:
        a_ing = ingest_repository(args.repo_a, github_token=args.token)
        b_ing = ingest_repository(args.repo_b, github_token=args.token)
    except IngestionError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    a_an, _ = analyze_repository(a_ing)
    b_an, _ = analyze_repository(b_ing)
    result = compare_repositories(a_an, b_an)
    print(f"\n=== Head-to-Head Repo Judge ===")
    print(f"Winner : {result['winner']}")
    print(f"Verdict: {result['verdict']}\n")
    for row in result["metrics_table"]:
        print(f"  {row['dimension']:<26} | {row['repo_a']:<28} | {row['repo_b']}")
    print("\nRecommendations for Repo A:")
    for rec in result["recommendations_for_repo_a"]:
        print(f"  - {rec}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(prog="repomind", description="RepoMind — AI-Powered Repository Intelligence CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_an = sub.add_parser("analyze", help="Analyze a local path or GitHub repository URL")
    p_an.add_argument("source", help="Local folder path or GitHub URL")
    p_an.add_argument("--token", default=None, help="Optional GitHub PAT")
    p_an.add_argument("--json", action="store_true", help="Output raw JSON report")
    p_an.add_argument("--report", metavar="FILE", help="Write a Markdown improvement report (checklist) to FILE")
    p_an.add_argument("--fail-under", type=int, metavar="N", help="Exit with code 2 if health score is below N (for CI gates)")
    p_an.set_defaults(func=cmd_analyze)

    p_cmp = sub.add_parser("compare", help="Compare two repositories head-to-head")
    p_cmp.add_argument("repo_a", help="Your repository (local path or GitHub URL)")
    p_cmp.add_argument("repo_b", help="Benchmark repository (local path or GitHub URL)")
    p_cmp.add_argument("--token", default=None, help="Optional GitHub PAT")
    p_cmp.set_defaults(func=cmd_compare)

    args = parser.parse_args()
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
