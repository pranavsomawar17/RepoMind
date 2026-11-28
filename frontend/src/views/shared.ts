import type { Insights, RepoAnalysis } from '../types';

export type Tab = 'import' | 'overview' | 'plan' | 'issues' | 'architecture' | 'explorer' | 'chat' | 'portfolio' | 'compare' | 'history';

/** Props every repo-scoped view receives. */
export interface RepoCtx {
  repo: RepoAnalysis;
  ins: Insights;
  openFile: (file: string, line?: number) => void;
  goTab: (tab: Tab) => void;
  askAI: (question: string) => void;
}
