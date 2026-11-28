import os
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Settings:
    app_name: str = "RepoMind API"
    version: str = "2.1.0"
    db_path: str = os.getenv("REPOMIND_DB_PATH", str(Path(__file__).resolve().parents[2] / "repomind.db"))
    workspace_dir: str = os.getenv("REPOMIND_WORKSPACES", str(Path(__file__).resolve().parents[2] / "workspaces"))
    github_token: str = os.getenv("GITHUB_TOKEN", "")
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
    max_file_bytes: int = int(os.getenv("REPOMIND_MAX_FILE_BYTES", "250000"))
    max_indexed_files: int = int(os.getenv("REPOMIND_MAX_INDEXED_FILES", "250"))
    allow_local_paths: bool = os.getenv("REPOMIND_ALLOW_LOCAL_PATHS", "1").lower() not in {"0", "false", "no"}
    clone_depth: int = int(os.getenv("REPOMIND_CLONE_DEPTH", "100"))
    cors_origins: str = os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000")


settings = Settings()
