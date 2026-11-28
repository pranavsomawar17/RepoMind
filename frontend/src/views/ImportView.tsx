import React, { useEffect, useState } from 'react';
import { ArrowRight, FolderGit2, GitCompare, ListChecks, ShieldCheck, Sparkles } from 'lucide-react';
import type { RepoSummary } from '../types';
import { btnSun, inputCls, ScoreRing, timeAgo } from '../components/ui';

interface Props {
  source: string; setSource: (v: string) => void;
  token: string; setToken: (v: string) => void;
  gemini: string; setGemini: (v: string) => void;
  loading: boolean; onSubmit: (e: React.FormEvent) => void;
  recent: RepoSummary[]; onOpen: (id: string) => void;
}

const STEPS = ['Fetching repository…', 'Parsing syntax trees…', 'Measuring complexity…', 'Mapping dependencies…', 'Scoring health & building your plan…'];

const FEATURES = [
  { icon: <ListChecks className="w-5 h-5" />, t: 'Prioritized action plan', d: 'Ranked fixes with effort, score impact and copy-paste starter files.' },
  { icon: <ShieldCheck className="w-5 h-5" />, t: 'Hotspots & security', d: 'Complex, risky and vulnerable code — pinned to exact lines.' },
  { icon: <GitCompare className="w-5 h-5" />, t: 'Track progress', d: 'Re-scan after fixing and see health climb, finding by finding.' },
];

export default function ImportView({ source, setSource, token, setToken, gemini, setGemini, loading, onSubmit, recent, onOpen }: Props) {
  const [step, setStep] = useState(0);
  useEffect(() => {
    if (!loading) { setStep(0); return; }
    const t = setInterval(() => setStep((s) => Math.min(s + 1, STEPS.length - 1)), 1400);
    return () => clearInterval(t);
  }, [loading]);

  return (
    <div className="space-y-8 rm-fade">
      <section className="rounded-3xl bg-brand-900 text-ivory-100 p-8 sm:p-12 relative overflow-hidden">
        <div className="pointer-events-none absolute -right-16 -top-16 w-72 h-72 rounded-full bg-brand-700/40" aria-hidden />
        <div className="hidden sm:block pointer-events-none absolute right-24 bottom-[-60px] w-40 h-40 rounded-full bg-sun-400/90" aria-hidden />
        <div className="relative max-w-2xl space-y-5">
          <span className="inline-flex items-center gap-1.5 text-xs font-semibold px-2.5 py-1 rounded-full bg-brand-800 text-sun-300"><Sparkles className="w-3.5 h-3.5" /> Repository intelligence</span>
          <h1 className="text-3xl sm:text-4xl font-extrabold leading-tight">Know exactly what to fix next in any codebase.</h1>
          <p className="text-ivory-300 text-sm sm:text-base">Paste a GitHub URL or local path. RepoMind scores health, finds risky hotspots, and hands you a prioritized plan with evidence.</p>
          <form onSubmit={onSubmit} className="space-y-2.5">
            <div className="flex flex-col sm:flex-row gap-2">
              <input value={source} onChange={(e) => setSource(e.target.value)} aria-label="Repository URL or local path"
                placeholder="https://github.com/owner/repo  or  /path/to/project" className={`${inputCls} font-mono text-ink`} />
              <button type="submit" disabled={loading || !source.trim()} className={`${btnSun} justify-center py-3`}>
                {loading ? 'Analyzing…' : <>Analyze <ArrowRight className="w-4 h-4" /></>}
              </button>
            </div>
            {loading && <div className="text-sm text-sun-200 animate-pulse" role="status">{STEPS[step]}</div>}
            <details className="text-xs text-ivory-300">
              <summary className="cursor-pointer hover:text-white select-none">Optional: private repos &amp; live AI chat</summary>
              <div className="grid sm:grid-cols-2 gap-2 mt-2">
                <input type="password" value={token} onChange={(e) => setToken(e.target.value)} placeholder="GitHub token (private repos)" className={`${inputCls} font-mono text-xs text-ink`} />
                <input type="password" value={gemini} onChange={(e) => setGemini(e.target.value)} placeholder="Gemini API key (live chat)" className={`${inputCls} font-mono text-xs text-ink`} />
              </div>
            </details>
          </form>
        </div>
      </section>

      <section className="grid sm:grid-cols-3 gap-4">
        {FEATURES.map((f) => (
          <div key={f.t} className="rounded-2xl bg-white border border-ivory-300 p-5 shadow-card">
            <div className="w-10 h-10 rounded-xl bg-sun-100 text-brand-700 flex items-center justify-center mb-3">{f.icon}</div>
            <div className="font-bold text-sm text-ink">{f.t}</div>
            <p className="text-xs text-ink-soft mt-1">{f.d}</p>
          </div>
        ))}
      </section>

      {recent.length > 0 && (
        <section>
          <h2 className="text-sm font-bold text-brand-800 mb-3 flex items-center gap-2"><FolderGit2 className="w-4 h-4" /> Recent analyses</h2>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {recent.slice(0, 6).map((r) => (
              <button key={r.id} onClick={() => onOpen(r.id)} className="text-left rounded-2xl bg-white border border-ivory-300 hover:border-brand-400 p-4 flex items-center gap-3 shadow-card transition">
                <ScoreRing score={r.health_score ?? r.portfolio_score} size={56} />
                <div className="min-w-0">
                  <div className="font-mono text-sm font-bold truncate">{r.full_name}</div>
                  <div className="text-xs text-ink-mute">{r.primary_language} · {r.files_indexed} files · {timeAgo(r.analyzed_at)}</div>
                </div>
              </button>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
