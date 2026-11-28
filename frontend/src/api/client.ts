import type { ChatMessage, CompareResult, FeatureGuide, HistoryPoint, RepoAnalysis, RepoSummary } from '../types';

const API_BASE = import.meta.env.VITE_API_URL || '';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const err = await res.json();
      detail = err.detail || detail;
    } catch {
      // ignore non-JSON body
    }
    throw new Error(detail);
  }
  return res.json() as Promise<T>;
}

export const api = {
  listRepos: () => request<{ repositories: RepoSummary[] }>('/api/repos'),

  importRepo: (source: string, githubToken?: string) =>
    request<RepoAnalysis>('/api/repos/import', {
      method: 'POST',
      body: JSON.stringify({ source, github_token: githubToken || undefined }),
    }),

  getRepo: (repoId: string) => request<RepoAnalysis>(`/api/repos/${encodeURIComponent(repoId)}`),

  deleteRepo: (repoId: string) =>
    request<{ status: string }>(`/api/repos/${encodeURIComponent(repoId)}`, { method: 'DELETE' }),

  getFileContent: (repoId: string, filePath: string) =>
    request<{ path: string; lang: string; role: string; lines_count: number; content: string }>(
      `/api/repos/${encodeURIComponent(repoId)}/files/content?path=${encodeURIComponent(filePath)}`
    ),

  explainFile: (repoId: string, filePath: string) =>
    request<{ file: string; summary: string; imports_internal: string[]; imported_by: string[]; issues: unknown[] }>(
      `/api/repos/${encodeURIComponent(repoId)}/explain-file`,
      { method: 'POST', body: JSON.stringify({ file_path: filePath }) }
    ),

  getHistory: (repoId: string) =>
    request<{ history: HistoryPoint[] }>(`/api/repos/${encodeURIComponent(repoId)}/history`),

  reportUrl: (repoId: string) => `${API_BASE}/api/repos/${encodeURIComponent(repoId)}/report`,

  featureGuide: (repoId: string, idea: string) =>
    request<FeatureGuide>(`/api/repos/${encodeURIComponent(repoId)}/feature-guide`, {
      method: 'POST',
      body: JSON.stringify({ feature_idea: idea }),
    }),

  getChat: (repoId: string) =>
    request<{ messages: ChatMessage[] }>(`/api/repos/${encodeURIComponent(repoId)}/chat`),

  sendChat: (repoId: string, question: string, fileScope?: string, geminiApiKey?: string) =>
    request<{ user_message: ChatMessage; assistant_message: ChatMessage }>(
      `/api/repos/${encodeURIComponent(repoId)}/chat`,
      {
        method: 'POST',
        body: JSON.stringify({
          question,
          file_scope: fileScope && fileScope !== 'all' ? fileScope : undefined,
          gemini_api_key: geminiApiKey || undefined,
        }),
      }
    ),

  clearChat: (repoId: string) =>
    request<{ status: string }>(`/api/repos/${encodeURIComponent(repoId)}/chat`, { method: 'DELETE' }),

  compareRepos: (repoAId: string, repoBId: string) =>
    request<CompareResult>('/api/compare', {
      method: 'POST',
      body: JSON.stringify({ repo_a_id: repoAId, repo_b_id: repoBId }),
    }),
};
