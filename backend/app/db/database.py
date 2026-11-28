import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from app.core.config import settings


class Database:
    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or settings.db_path
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self):
        """Yields a connection that commits on success, rolls back on error, and always closes."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS repositories (
                    id TEXT PRIMARY KEY,
                    full_name TEXT NOT NULL,
                    source_type TEXT NOT NULL,
                    url TEXT NOT NULL,
                    default_branch TEXT NOT NULL,
                    description TEXT NOT NULL,
                    primary_language TEXT NOT NULL,
                    files_indexed INTEGER NOT NULL,
                    total_lines INTEGER NOT NULL,
                    quality_score INTEGER NOT NULL,
                    portfolio_score INTEGER NOT NULL,
                    analysis_json TEXT NOT NULL,
                    analyzed_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS repo_files (
                    repo_id TEXT NOT NULL,
                    path TEXT NOT NULL,
                    lang TEXT NOT NULL,
                    role TEXT NOT NULL,
                    lines_count INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    PRIMARY KEY (repo_id, path),
                    FOREIGN KEY (repo_id) REFERENCES repositories(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS chat_messages (
                    id TEXT PRIMARY KEY,
                    repo_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    text TEXT NOT NULL,
                    provenance TEXT NOT NULL,
                    citations_json TEXT NOT NULL,
                    snippets_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (repo_id) REFERENCES repositories(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_chat_repo ON chat_messages(repo_id, created_at);

                CREATE TABLE IF NOT EXISTS analysis_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    repo_id TEXT NOT NULL,
                    analyzed_at TEXT NOT NULL,
                    health INTEGER,
                    quality INTEGER NOT NULL,
                    portfolio INTEGER NOT NULL,
                    issue_count INTEGER NOT NULL,
                    high_count INTEGER NOT NULL,
                    total_lines INTEGER NOT NULL,
                    files_count INTEGER NOT NULL,
                    fingerprints_json TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS idx_history_repo ON analysis_history(repo_id, id);
                """
            )

    def save_repository(self, analysis: Dict[str, Any], raw_files: List[Dict[str, Any]]) -> None:
        repo_id = analysis["id"]
        now = analysis.get("analyzed_at") or datetime.now(timezone.utc).isoformat()
        primary_lang = analysis["languages"][0]["name"] if analysis.get("languages") else "Multi-language"

        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO repositories (
                    id, full_name, source_type, url, default_branch, description,
                    primary_language, files_indexed, total_lines, quality_score,
                    portfolio_score, analysis_json, analyzed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    repo_id,
                    analysis["full_name"],
                    analysis["source_type"],
                    analysis["url"],
                    analysis["default_branch"],
                    analysis.get("description", ""),
                    primary_lang,
                    len(raw_files),
                    analysis["total_lines"],
                    analysis["quality_score"],
                    analysis["resume_audit"]["overall_score"],
                    json.dumps(analysis),
                    now,
                ),
            )
            conn.execute(
                """
                INSERT INTO analysis_history (repo_id, analyzed_at, health, quality, portfolio, issue_count, high_count, total_lines, files_count, fingerprints_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    repo_id, now,
                    (analysis.get("insights") or {}).get("health", {}).get("score"),
                    analysis["quality_score"], analysis["resume_audit"]["overall_score"],
                    len(analysis["issues"]), sum(1 for i in analysis["issues"] if i["severity"] == "high"),
                    analysis["total_lines"], len(raw_files),
                    json.dumps(sorted({i["fp"] for i in analysis["issues"] if "fp" in i})),
                ),
            )
            conn.execute("DELETE FROM repo_files WHERE repo_id = ?", (repo_id,))
            conn.executemany(
                """
                INSERT INTO repo_files (repo_id, path, lang, role, lines_count, content)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (repo_id, f["path"], f["lang"], f["role"], f["lines_count"], f["content"])
                    for f in raw_files
                ],
            )

    def list_repositories(self) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT r.id, r.full_name, r.source_type, r.url, r.default_branch,
                       r.description, r.primary_language, r.files_indexed, r.total_lines,
                       r.quality_score, r.portfolio_score, r.analyzed_at,
                       json_extract(r.analysis_json, '$.insights.health.score') AS health_score,
                       (SELECT COUNT(*) FROM chat_messages c WHERE c.repo_id = r.id) AS chat_turns
                FROM repositories r
                ORDER BY r.analyzed_at DESC
                """
            ).fetchall()
            return [dict(r) for r in rows]

    def get_repository_analysis(self, repo_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT analysis_json FROM repositories WHERE id = ?", (repo_id,)).fetchone()
            return json.loads(row["analysis_json"]) if row else None

    def get_repo_files(self, repo_id: str, include_content: bool = True) -> List[Dict[str, Any]]:
        query = (
            "SELECT path, lang, role, lines_count, content FROM repo_files WHERE repo_id = ? ORDER BY path ASC"
            if include_content
            else "SELECT path, lang, role, lines_count FROM repo_files WHERE repo_id = ? ORDER BY path ASC"
        )
        with self._connect() as conn:
            rows = conn.execute(query, (repo_id,)).fetchall()
            return [dict(r) for r in rows]

    def get_single_file(self, repo_id: str, file_path: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT path, lang, role, lines_count, content FROM repo_files WHERE repo_id = ? AND path = ?",
                (repo_id, file_path),
            ).fetchone()
            return dict(row) if row else None

    def delete_repository(self, repo_id: str) -> bool:
        with self._connect() as conn:
            conn.execute("DELETE FROM chat_messages WHERE repo_id = ?", (repo_id,))
            conn.execute("DELETE FROM repo_files WHERE repo_id = ?", (repo_id,))
            conn.execute("DELETE FROM analysis_history WHERE repo_id = ?", (repo_id,))
            cur = conn.execute("DELETE FROM repositories WHERE id = ?", (repo_id,))
            return cur.rowcount > 0

    def add_chat_message(
        self,
        msg_id: str,
        repo_id: str,
        role: str,
        text: str,
        provenance: str,
        citations: List[Dict[str, Any]],
        snippets: List[Dict[str, Any]],
    ) -> Dict[str, Any]:
        now = datetime.now(timezone.utc).isoformat()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO chat_messages (id, repo_id, role, text, provenance, citations_json, snippets_json, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (msg_id, repo_id, role, text, provenance, json.dumps(citations), json.dumps(snippets), now),
            )
        return {
            "id": msg_id,
            "role": role,
            "text": text,
            "provenance": provenance,
            "citations": citations,
            "snippets": snippets,
            "created_at": now,
        }

    def get_chat_history(self, repo_id: str) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, role, text, provenance, citations_json, snippets_json, created_at
                FROM chat_messages
                WHERE repo_id = ?
                ORDER BY created_at ASC
                """,
                (repo_id,),
            ).fetchall()
            return [
                {
                    "id": r["id"],
                    "role": r["role"],
                    "text": r["text"],
                    "provenance": r["provenance"],
                    "citations": json.loads(r["citations_json"]),
                    "snippets": json.loads(r["snippets_json"]),
                    "created_at": r["created_at"],
                }
                for r in rows
            ]

    def clear_chat_history(self, repo_id: str) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM chat_messages WHERE repo_id = ?", (repo_id,))

    def latest_snapshot(self, repo_id: str) -> Optional[Dict[str, Any]]:
        with self._connect() as conn:
            row = conn.execute("SELECT * FROM analysis_history WHERE repo_id = ? ORDER BY id DESC LIMIT 1", (repo_id,)).fetchone()
            if not row:
                return None
            snap = dict(row)
            snap["fingerprints"] = set(json.loads(snap.pop("fingerprints_json")))
            return snap

    def get_history(self, repo_id: str, limit: int = 30) -> List[Dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT analyzed_at, health, quality, portfolio, issue_count, high_count, total_lines, files_count
                FROM analysis_history WHERE repo_id = ? ORDER BY id DESC LIMIT ?
                """,
                (repo_id, limit),
            ).fetchall()
            return [dict(r) for r in reversed(rows)]
