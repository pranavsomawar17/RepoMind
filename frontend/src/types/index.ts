export interface RepoSummary {
  id: string;
  full_name: string;
  source_type: string;
  url: string;
  default_branch: string;
  description: string;
  primary_language: string;
  files_indexed: number;
  total_lines: number;
  quality_score: number;
  portfolio_score: number;
  health_score?: number | null;
  chat_turns: number;
  analyzed_at: string;
}

export interface FileMeta {
  path: string;
  name: string;
  dir: string;
  lang: string;
  role: string;
  lines_count: number;
  symbols: { kind: string; name: string; line: number }[];
  imports: string[];
  endpoints: { method: string; path: string; line: number }[];
  env_vars: string[];
  metrics?: {
    functions: { name: string; line: number; length: number; complexity: number }[];
    function_count: number; max_complexity: number; avg_complexity: number; max_fn_length: number;
    complexity_total: number; comment_ratio: number; approximate: boolean;
  };
  fan_in?: number; fan_out?: number; issue_count?: number; risk?: number;
}

export interface CodeIssue {
  id: string;
  severity: 'high' | 'medium' | 'low';
  category: string;
  title: string;
  file: string;
  line: number;
  snippet: string;
  advice: string;
  rule?: string;
  example?: string | null;
  count?: number;
}

export interface ResumeAudit {
  overall_score: number;
  tier: string;
  practical_usability: string;
  dimensions: { name: string; score: number; verdict: string }[];
  resume_bullets: string[];
  quick_wins: string[];
}

export interface MissingFeature {
  priority: string;
  title: string;
  why: string;
  how: string;
}

export interface RepoAnalysis {
  id: string;
  owner: string;
  name: string;
  full_name: string;
  url: string;
  default_branch: string;
  description: string;
  source_type: string;
  analyzed_at: string;
  total_lines: number;
  max_depth: number;
  excluded_count: number;
  languages: { name: string; lines: number; pct: number }[];
  dependencies: { name: string; version: string; kind: string; source: string }[];
  edges: { from: string; to: string; label: string }[];
  entry_points: string[];
  core_modules: string[];
  folders: { name: string; file_count: number; lines: number; roles: string[]; files: string[] }[];
  endpoints: { method: string; path: string; line: number; file: string }[];
  env_vars: string[];
  files_meta: FileMeta[];
  intro: {
    tech_stack?: { name: string; kind: string }[];
    overview: string;
    purpose: string;
    problems_solved: string[];
    key_features: string[];
    architecture_pattern: string;
    architecture_explanation: string;
    folder_explanations: { name: string; file_count: number; lines: number; summary: string }[];
    important_modules: { path: string; role: string; lines: number; symbols: string[] }[];
    setup_steps: { source: string; command: string }[];
    use_cases: string[];
  };
  execution_flow: { step: number; title: string; file: string; detail: string }[];
  learning_path: { stage: string; file: string; why: string }[];
  suggestions: string[];
  quality_score: number;
  issues: CodeIssue[];
  resume_audit: ResumeAudit;
  missing_features: MissingFeature[];
  interview_questions: { topic: string; question: string; tip: string }[];
  insights?: Insights;
  changes?: Changes | null;
  git_metadata?: Record<string, unknown>;
}

export interface ChatMessage {
  id: string;
  role: 'user' | 'assistant';
  text: string;
  provenance: string;
  citations: { file: string; line: number }[];
  snippets: { file: string; line: number; code: string }[];
  created_at: string;
}

export interface CompareResult {
  repo_a: { id: string; full_name: string; composite_score: number; categories: { key: string; name: string; score: number }[] };
  repo_b: { id: string; full_name: string; composite_score: number; categories: { key: string; name: string; score: number }[] };
  winner: string;
  verdict: string;
  metrics_table: { dimension: string; repo_a: string; repo_b: string }[];
  feature_gap_matrix: { capability: string; repo_a_has: boolean; repo_b_has: boolean; gap_note: string }[];
  recommendations_for_repo_a: string[];
}

export interface Evidence { file: string; line: number; note?: string }
export interface Action {
  id: string; priority: 'P0' | 'P1' | 'P2' | 'P3'; title: string; why: string; how: string;
  category: string; effort: 'S' | 'M' | 'L'; gain: number; quick_win: boolean;
  evidence: Evidence[]; snippet: { filename: string; language: string; code: string } | null;
}
export interface Hotspot {
  path: string; risk: number; lines: number; complexity: number; max_complexity: number;
  issues: number; fan_in: number; churn: number; reasons: string[];
}
export interface Insights {
  health: { score: number; grade: string; label: string; categories: { key: string; name: string; score: number; weight: number; summary: string }[] };
  headlines: { tone: 'good' | 'warn' | 'bad'; title: string; detail: string; file?: string; line?: number; tab?: string }[];
  strengths: string[];
  action_plan: Action[];
  projection: { current: number; after_top3: number; after_quick_wins: number; after_all: number };
  hotspots: Hotspot[];
  architecture: {
    cycles: { members: string[]; path: string[] }[]; orphans: string[];
    heavy_importers: { path: string; fan_out: number }[]; central_modules: { path: string; fan_in: number }[];
    edge_count: number; source_files: number;
  };
  testing: { test_files: number; source_files: number; referenced_ratio: number; has_tests: boolean; untested: { path: string; lines: number; max_complexity: number }[] };
  docs: { has_readme: boolean; sections: Record<string, boolean>; has_license: boolean; docstring_pct: number | null; public_defs: number };
  dependencies: { total: number; runtime: number; dev: number; unpinned: { name: string }[]; loose: { name: string; version: string }[]; dev_in_runtime: { name: string }[] };
  complexity: {
    function_count: number; avg: number; approximate: boolean;
    buckets: { simple: number; moderate: number; complex: number; very_complex: number };
    top_functions: { name: string; file: string; line: number; length: number; complexity: number }[];
    big_files: { path: string; lines: number }[];
  };
  devops: { docker: boolean; ci: boolean; env_example: boolean; gitignore: boolean; health_endpoint: boolean; logging: boolean; undocumented_env: string[] };
  git: { authors?: { name: string; commits: number }[]; commit_count?: number; has_git?: boolean; first_commit_date?: string; last_commit_date?: string };
}
export interface Changes {
  previous_at: string; health_delta: number | null; quality_delta: number; resolved: number; introduced: number; issue_delta: number;
}
export interface HistoryPoint {
  analyzed_at: string; health: number | null; quality: number; portfolio: number; issue_count: number; high_count: number; total_lines: number; files_count: number;
}
export interface FeatureGuide {
  feature: string; related_files: { path: string; line: number; role: string }[];
  steps: { phase: string; target_file: string; action: string }[];
}
