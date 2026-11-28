import React, { useCallback, useEffect, useState } from 'react';
import { Award, Bug, FolderTree, GitCompare, History, LayoutDashboard, ListChecks, MessageSquareCode, Network, RefreshCw, Upload, X } from 'lucide-react';
import { api } from './api/client';
import type { ChatMessage, RepoAnalysis, RepoSummary } from './types';
import { Card, btnPrimary, cx } from './components/ui';
import ArchitectureView from './views/ArchitectureView';
import ChatView from './views/ChatView';
import CompareView from './views/CompareView';
import ExplorerView from './views/ExplorerView';
import HistoryView from './views/HistoryView';
import ImportView from './views/ImportView';
import IssuesView from './views/IssuesView';
import OverviewView from './views/OverviewView';
import PlanView from './views/PlanView';
import PortfolioView from './views/PortfolioView';
import type { RepoCtx, Tab } from './views/shared';

const NAV: { id: Tab; label: string; icon: React.ReactNode; needsRepo: boolean }[] = [
  { id: 'import', label: 'Import', icon: <Upload className="w-4 h-4" />, needsRepo: false },
  { id: 'overview', label: 'Overview', icon: <LayoutDashboard className="w-4 h-4" />, needsRepo: true },
  { id: 'plan', label: 'Action Plan', icon: <ListChecks className="w-4 h-4" />, needsRepo: true },
  { id: 'issues', label: 'Findings', icon: <Bug className="w-4 h-4" />, needsRepo: true },
  { id: 'architecture', label: 'Architecture', icon: <Network className="w-4 h-4" />, needsRepo: true },
  { id: 'explorer', label: 'Explorer', icon: <FolderTree className="w-4 h-4" />, needsRepo: true },
  { id: 'chat', label: 'Ask AI', icon: <MessageSquareCode className="w-4 h-4" />, needsRepo: true },
  { id: 'portfolio', label: 'Portfolio', icon: <Award className="w-4 h-4" />, needsRepo: true },
  { id: 'compare', label: 'Compare', icon: <GitCompare className="w-4 h-4" />, needsRepo: false },
  { id: 'history', label: 'History', icon: <History className="w-4 h-4" />, needsRepo: false },
];

export default function App() {
  const [tab, setTab] = useState<Tab>('import');
  const [repos, setRepos] = useState<RepoSummary[]>([]);
  const [repo, setRepo] = useState<RepoAnalysis | null>(null);
  const [source, setSource] = useState('');
  const [token, setToken] = useState('');
  const [gemini, setGemini] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [file, setFile] = useState<string | null>(null);
  const [content, setContent] = useState('');
  const [line, setLine] = useState<number | null>(null);
  const [fileLoading, setFileLoading] = useState(false);

  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [scope, setScope] = useState('');
  const [chatBusy, setChatBusy] = useState(false);

  const refreshRepos = useCallback(async () => {
    try { setRepos((await api.listRepos()).repositories); } catch { /* backend may still be starting */ }
  }, []);
  useEffect(() => { refreshRepos(); }, [refreshRepos]);

  const loadFile = useCallback(async (repoId: string, path: string, ln?: number) => {
    setFile(path); setLine(ln ?? null); setFileLoading(true);
    try { setContent((await api.getFileContent(repoId, path)).content); }
    catch (e) { setContent(`// Could not load file: ${e instanceof Error ? e.message : 'unknown error'}`); }
    finally { setFileLoading(false); }
  }, []);

  const activate = useCallback(async (analysis: RepoAnalysis, next: Tab) => {
    setRepo(analysis);
    setScope('');
    try { setMessages((await api.getChat(analysis.id)).messages); } catch { setMessages([]); }
    const first = analysis.entry_points[0] || analysis.files_meta[0]?.path;
    if (first) await loadFile(analysis.id, first);
    setTab(next);
  }, [loadFile]);

  const run = async (fn: () => Promise<void>) => {
    setError(null); setLoading(true);
    try { await fn(); } catch (e) { setError(e instanceof Error ? e.message : 'Something went wrong'); } finally { setLoading(false); }
  };

  const analyze = (src: string) => run(async () => {
    const analysis = await api.importRepo(src.trim(), token.trim());
    await refreshRepos();
    await activate(analysis, 'overview');
  });
  const submit = (e: React.FormEvent) => { e.preventDefault(); if (source.trim()) analyze(source); };
  const openRepo = (id: string, next: Tab = 'overview') => run(async () => activate(await api.getRepo(id), next));
  const rescan = (r?: { url: string }) => { const target = r?.url ?? repo?.url; if (target) analyze(target); };

  const openFile = useCallback((path: string, ln?: number) => {
    if (!repo) return;
    setTab('explorer');
    loadFile(repo.id, path, ln);
  }, [repo, loadFile]);

  const sendChat = useCallback(async (q: string) => {
    if (!repo) return;
    setChatBusy(true);
    try {
      const res = await api.sendChat(repo.id, q, scope || 'all', gemini.trim());
      setMessages((prev) => [...prev, res.user_message, res.assistant_message]);
    } catch (e) { setError(e instanceof Error ? e.message : 'Chat error'); }
    finally { setChatBusy(false); }
  }, [repo, scope, gemini]);

  const askAI = useCallback((q: string) => { setTab('chat'); sendChat(q); }, [sendChat]);

  const clearChat = async () => {
    if (!repo) return;
    await api.clearChat(repo.id);
    setMessages((await api.getChat(repo.id)).messages);
  };

  const deleteRepo = async (id: string) => {
    if (!window.confirm('Delete this analysis and its chat history?')) return;
    await api.deleteRepo(id);
    if (repo?.id === id) { setRepo(null); setTab('history'); }
    refreshRepos();
  };

  const ctx: RepoCtx | null = repo?.insights ? { repo, ins: repo.insights, openFile, goTab: setTab, askAI } : null;
  const needsRescan = !!repo && !repo.insights && ['overview', 'plan', 'architecture'].includes(tab);

  return (
    <div className="min-h-screen flex flex-col">
      <header className="bg-brand-900 text-ivory-100 sticky top-0 z-30 shadow-md">
        <div className="max-w-7xl mx-auto px-4 sm:px-6 py-3 flex flex-wrap items-center gap-x-4 gap-y-2">
          <button onClick={() => setTab('import')} className="flex items-center gap-2.5" aria-label="RepoMind home">
            <span className="w-8 h-8 rounded-lg bg-brand-500 flex items-center justify-center">
              <svg viewBox="0 0 32 32" className="w-5 h-5"><path d="M7 23V9l9 10 9-10v14" stroke="#FFCC00" strokeWidth="3.2" fill="none" strokeLinecap="round" strokeLinejoin="round" /></svg>
            </span>
            <span className="font-extrabold tracking-tight text-lg">Repo<span className="text-sun-400">Mind</span></span>
          </button>
          {repo && (
            <div className="flex items-center gap-2 text-xs min-w-0">
              <span className="font-mono px-2.5 py-1 rounded-full bg-brand-800 text-ivory-200 truncate max-w-[240px]">{repo.full_name}</span>
              <button onClick={() => rescan()} disabled={loading} title="Re-scan this repository" className="p-1.5 rounded-full bg-brand-800 hover:bg-brand-700 text-sun-300 disabled:opacity-50"><RefreshCw className={cx('w-3.5 h-3.5', loading && 'animate-spin')} /></button>
            </div>
          )}
          <nav className="flex gap-1 overflow-x-auto w-full lg:w-auto lg:ml-auto -mx-1 px-1" aria-label="Sections">
            {NAV.filter((n) => !n.needsRepo || repo).map((n) => (
              <button key={n.id} onClick={() => setTab(n.id)} aria-current={tab === n.id ? 'page' : undefined}
                className={cx('flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-[13px] font-semibold whitespace-nowrap transition',
                  tab === n.id ? 'bg-sun-400 text-ink' : 'text-ivory-200 hover:bg-brand-800')}>
                {n.icon}{n.label}
              </button>
            ))}
          </nav>
        </div>
      </header>

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-6">
        {error && (
          <div role="alert" className="mb-4 rounded-xl bg-danger-50 border border-danger-100 text-danger-600 text-sm px-4 py-2.5 flex items-start gap-3">
            <span className="flex-1">{error}</span>
            <button onClick={() => setError(null)} aria-label="Dismiss error"><X className="w-4 h-4" /></button>
          </div>
        )}

        {needsRescan && (
          <Card className="text-center space-y-3 py-10">
            <h2 className="font-bold text-brand-800">This analysis was created before the insights engine</h2>
            <p className="text-sm text-ink-soft">Re-scan to unlock the health score, hotspots and action plan. Your chat history is kept.</p>
            <button onClick={() => rescan()} disabled={loading} className={btnPrimary}>{loading ? 'Scanning…' : 'Re-scan now'}</button>
          </Card>
        )}

        {tab === 'import' && <ImportView source={source} setSource={setSource} token={token} setToken={setToken} gemini={gemini} setGemini={setGemini} loading={loading} onSubmit={submit} recent={repos} onOpen={openRepo} />}
        {tab === 'overview' && ctx && <OverviewView {...ctx} onRescan={() => rescan()} />}
        {tab === 'plan' && ctx && <PlanView {...ctx} onRescan={() => rescan()} />}
        {tab === 'architecture' && ctx && <ArchitectureView {...ctx} />}
        {tab === 'issues' && repo && <IssuesView issues={repo.issues} openFile={openFile} askAI={askAI} goTab={setTab} />}
        {tab === 'explorer' && repo && (
          <ExplorerView repoId={repo.id} files={repo.files_meta} issues={repo.issues} selected={file} content={content} targetLine={line}
            loading={fileLoading} onSelect={(p, l) => loadFile(repo.id, p, l)} askAI={askAI} />
        )}
        {tab === 'chat' && repo && (
          <ChatView messages={messages} busy={chatBusy} suggestions={repo.suggestions} scopeOptions={repo.files_meta.map((f) => f.path)}
            scope={scope} setScope={setScope} liveAI={!!gemini.trim()} onSend={sendChat} onClear={clearChat} openFile={openFile} />
        )}
        {tab === 'portfolio' && repo && <PortfolioView repo={repo} />}
        {tab === 'compare' && <CompareView repos={repos} initialA={repo?.id} run={api.compareRepos} />}
        {tab === 'history' && <HistoryView repos={repos} activeId={repo?.id} onOpen={openRepo} onDelete={deleteRepo} onRescan={(r) => rescan(r)} />}
      </main>

      <footer className="text-center text-[11px] text-ink-mute py-4">RepoMind · static analysis is heuristic — verify before acting on any finding.</footer>
    </div>
  );
}
