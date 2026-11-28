import uuid
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import settings
from app.db.database import Database
from app.models.schemas import (
    ChatMessageRequest,
    CompareReposRequest,
    ExplainFileRequest,
    FeatureGuideRequest,
    ImportRepoRequest,
    SummarizeFolderRequest,
)
from app.services.analyzer import analyze_repository, explain_single_file, summarize_folder
from app.services.chat_engine import answer_question, retrieve_relevant_files
from app.services.comparator import compare_repositories
from app.services.ingestion import IngestionError, ingest_repository
from app.services.report import build_markdown_report

app = FastAPI(title=settings.app_name, version=settings.version)
db = Database()

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in settings.cors_origins.split(",") if o.strip()],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _changes_since(previous, analysis):
    """What moved since the last scan of this repo: score deltas and which findings were fixed or introduced."""
    if not previous:
        return None
    now_fp = {i["fp"] for i in analysis["issues"] if "fp" in i}
    health = (analysis.get("insights") or {}).get("health", {}).get("score")
    return {
        "previous_at": previous["analyzed_at"],
        "health_delta": (health - previous["health"]) if (health is not None and previous.get("health") is not None) else None,
        "quality_delta": analysis["quality_score"] - previous["quality"],
        "resolved": len(previous["fingerprints"] - now_fp),
        "introduced": len(now_fp - previous["fingerprints"]),
        "issue_delta": len(analysis["issues"]) - previous["issue_count"],
    }


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "version": settings.version,
        "gemini_configured": bool(settings.gemini_api_key.strip()),
        "github_token_configured": bool(settings.github_token.strip()),
    }


@app.post("/api/repos/import")
def import_repo(req: ImportRepoRequest):
    try:
        ingested = ingest_repository(req.source, github_token=req.github_token, branch_override=req.branch)
    except IngestionError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    analysis, enriched_files = analyze_repository(ingested)
    analysis["changes"] = _changes_since(db.latest_snapshot(analysis["id"]), analysis)
    db.save_repository(analysis, enriched_files)

    if not db.get_chat_history(analysis["id"]):
        db.add_chat_message(
            msg_id=f"msg_welcome_{uuid.uuid4().hex[:8]}",
            repo_id=analysis["id"],
            role="assistant",
            text=(
                f"Indexed **{analysis['full_name']}** ({len(enriched_files)} files, {analysis['total_lines']:,} LOC). "
                f"Health: **{analysis['insights']['health']['score']}/100 ({analysis['insights']['health']['grade']})**. "
                "Ask me what to fix first, why a file is risky, or how any part works."
            ),
            provenance="Verified from Repository",
            citations=[{"file": p, "line": 1} for p in analysis["entry_points"][:2]],
            snippets=[],
        )
    return analysis


@app.get("/api/repos")
def list_repos():
    return {"repositories": db.list_repositories()}


@app.get("/api/repos/{repo_id:path}/files/content")
def get_file_content(repo_id: str, path: str = Query(..., min_length=1)):
    file_row = db.get_single_file(repo_id, path)
    if not file_row:
        raise HTTPException(status_code=404, detail=f"File '{path}' not found in repository '{repo_id}'.")
    return file_row


@app.post("/api/repos/{repo_id:path}/explain-file")
def explain_file_endpoint(repo_id: str, req: ExplainFileRequest):
    analysis = db.get_repository_analysis(repo_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Repository not found.")
    return explain_single_file(analysis, req.file_path)


@app.post("/api/repos/{repo_id:path}/summarize-folder")
def summarize_folder_endpoint(repo_id: str, req: SummarizeFolderRequest):
    analysis = db.get_repository_analysis(repo_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Repository not found.")
    return summarize_folder(analysis, req.folder_path)


@app.post("/api/repos/{repo_id:path}/feature-guide")
def feature_guide_endpoint(repo_id: str, req: FeatureGuideRequest):
    analysis = db.get_repository_analysis(repo_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Repository not found.")
    entry = analysis["entry_points"][0] if analysis["entry_points"] else analysis["files_meta"][0]["path"]
    data_file = next((f["path"] for f in analysis["files_meta"] if f["role"] == "Data & State"), entry)
    logic_file = next((f["path"] for f in analysis["files_meta"] if f["role"] in {"Core Logic", "UI Component"}), entry)
    test_file = next((f["path"] for f in analysis["files_meta"] if f["role"] == "Test Suite"), "tests/test_new_feature.py")
    related = retrieve_relevant_files(analysis, db.get_repo_files(repo_id, include_content=True), req.feature_idea, [], None)
    return {
        "feature": req.feature_idea,
        "related_files": [{"path": h["file"]["path"], "line": h["best_line"], "role": h["file"]["role"]} for h in related[:4]],
        "steps": [
            {"phase": "1. Schema & State Contract", "target_file": data_file, "action": f"Define data models or state types needed for '{req.feature_idea}' in `{data_file}`."},
            {"phase": "2. Core Service / Logic", "target_file": logic_file, "action": f"Implement the core logic alongside `{logic_file}` following the repo's {analysis['intro']['architecture_pattern']}."},
            {"phase": "3. Entry Point / Route Wiring", "target_file": entry, "action": f"Expose or register the new feature in `{entry}`."},
            {"phase": "4. Automated Verification", "target_file": test_file, "action": f"Add unit and edge-case tests in `{test_file}`."},
        ],
    }


@app.get("/api/repos/{repo_id:path}/chat")
def get_chat(repo_id: str):
    if not db.get_repository_analysis(repo_id):
        raise HTTPException(status_code=404, detail="Repository not found.")
    return {"messages": db.get_chat_history(repo_id)}


@app.post("/api/repos/{repo_id:path}/chat")
def send_chat(repo_id: str, req: ChatMessageRequest):
    analysis = db.get_repository_analysis(repo_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Repository not found.")
    files = db.get_repo_files(repo_id, include_content=True)
    history = db.get_chat_history(repo_id)

    user_msg = db.add_chat_message(
        msg_id=f"msg_u_{uuid.uuid4().hex[:8]}",
        repo_id=repo_id,
        role="user",
        text=req.question.strip(),
        provenance="User",
        citations=[],
        snippets=[],
    )
    reply_data = answer_question(
        analysis=analysis,
        files=files,
        question=req.question.strip(),
        history=history + [user_msg],
        file_scope=req.file_scope,
        gemini_api_key=req.gemini_api_key,
    )
    assistant_msg = db.add_chat_message(
        msg_id=reply_data["id"],
        repo_id=repo_id,
        role="assistant",
        text=reply_data["text"],
        provenance=reply_data["provenance"],
        citations=reply_data.get("citations", []),
        snippets=reply_data.get("snippets", []),
    )
    return {"user_message": user_msg, "assistant_message": assistant_msg}


@app.delete("/api/repos/{repo_id:path}/chat")
def reset_chat(repo_id: str):
    db.clear_chat_history(repo_id)
    return {"status": "cleared"}


@app.post("/api/compare")
def compare_repos(req: CompareReposRequest):
    repo_a = db.get_repository_analysis(req.repo_a_id)
    repo_b = db.get_repository_analysis(req.repo_b_id)
    if not repo_a or not repo_b:
        raise HTTPException(status_code=404, detail="Both repositories must be analyzed before comparing.")
    return compare_repositories(repo_a, repo_b)


@app.get("/api/repos/{repo_id:path}/history")
def get_history(repo_id: str):
    if not db.get_repository_analysis(repo_id):
        raise HTTPException(status_code=404, detail="Repository not found.")
    return {"history": db.get_history(repo_id)}


@app.get("/api/repos/{repo_id:path}/report")
def get_report(repo_id: str):
    analysis = db.get_repository_analysis(repo_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Repository not found.")
    filename = f"repomind-{analysis['name']}.md".replace(" ", "-")
    return PlainTextResponse(
        build_markdown_report(analysis),
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@app.get("/api/repos/{repo_id:path}")
def get_repo(repo_id: str):
    analysis = db.get_repository_analysis(repo_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Repository not found.")
    return analysis


@app.delete("/api/repos/{repo_id:path}")
def delete_repo(repo_id: str):
    deleted = db.delete_repository(repo_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Repository not found.")
    return {"status": "deleted", "id": repo_id}
