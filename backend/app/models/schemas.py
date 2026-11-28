from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ImportRepoRequest(BaseModel):
    source: str = Field(..., min_length=2, description="GitHub repository URL (https://github.com/owner/repo) or local directory path")
    github_token: Optional[str] = Field(default=None, description="Optional GitHub PAT for private repos or higher rate limits")
    branch: Optional[str] = Field(default=None, description="Optional branch override")


class ChatMessageRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)
    file_scope: Optional[str] = Field(default=None, description="Optional relative file path to scope retrieval")
    gemini_api_key: Optional[str] = Field(default=None, description="Optional Gemini API key override")


class CompareReposRequest(BaseModel):
    repo_a_id: str = Field(..., min_length=1, description="Primary repository ID (e.g. your project)")
    repo_b_id: str = Field(..., min_length=1, description="Benchmark/comparison repository ID")


class FeatureGuideRequest(BaseModel):
    feature_idea: str = Field(..., min_length=3, max_length=500)


class ExplainFileRequest(BaseModel):
    file_path: str = Field(..., min_length=1)


class SummarizeFolderRequest(BaseModel):
    folder_path: str = Field(..., min_length=1)


class RepoSummaryItem(BaseModel):
    id: str
    full_name: str
    source_type: str
    url: str
    default_branch: str
    description: str
    primary_language: str
    files_indexed: int
    total_lines: int
    quality_score: int
    portfolio_score: int
    health_score: Optional[int] = None
    chat_turns: int
    analyzed_at: str


class ChatMessageResponse(BaseModel):
    id: str
    role: str
    text: str
    provenance: str
    citations: List[Dict[str, Any]] = []
    snippets: List[Dict[str, Any]] = []
    created_at: str
