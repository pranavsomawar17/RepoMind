import { useEffect, useState } from 'react';
import { ArrowDown, ArrowUp, BookOpen, CheckCircle2, Lightbulb, RefreshCw, TrendingUp, Workflow } from 'lucide-react';
import { api } from '../api/client';
import type { HistoryPoint } from '../types';
import { Badge, Card, CodeBlock, FileLink, Inline, Radar, ScoreRing, Sparkline, StackedBar, Title, btnGhost, cx, timeAgo } from '../components/ui';
import type { RepoCtx } from './shared';

const toneBar = { good: 'border-l-brand-500', warn: 'border-l-sun-400', bad: 'border-l-danger-500' };

export default function OverviewView({ repo, ins, openFile, goTab, onRescan }: RepoCtx & { onRescan: () => void }) {
  const [history, setHistory] = useState<HistoryPoint[]>([]);
  useEffect(() => { api.getHistory(repo.id).then((r) => setHistory(r.history)).catch(() => setHistory([])); }, [repo.id, repo.analyzed_at]);

  const h = ins.health, proj = ins.projection, ch = repo.changes;
  const kpis = [
    { l: 'Files', v: repo.files_meta.length }, { l: 'Lines of code', v: repo.total_lines.toLocaleString() },
    { l: 'Functions', v: ins.complexity.function_count }, { l: 'Endpoints', v: repo.endpoints.length },
    { l: 'Dependencies', v: ins.dependencies.total }, { l: 'Findings', v: repo.issues.length },
  ];

  return (
    <div className="space-y-5 rm-fade">
      {ch && (
        <div className="rounded-2xl bg-sun-100 border border-sun-300 px-4 py-3 flex flex-wrap items-center gap-x-5 gap-y-1 text-sm">
          <span className="font-bold text-ink flex items-center gap-1.5"><RefreshCw className="w-4 h-4" /> Since last scan ({timeAgo(ch.previous_at)})</span>
          {ch.health_delta !== null && (
            <span className={cx('font-semibold flex items-center gap-1', ch.health_delta >= 0 ? 'text-brand-700' : 'text-danger-600')}>
              {ch.health_delta >= 0 ? <ArrowUp className="w-4 h-4" /> : <ArrowDown className="w-4 h-4" />}Health {ch.health_delta >= 0 ? '+' : ''}{ch.health_delta}
            </span>
          )}
          <span className="text-brand-700 font-semibold">{ch.resolved} resolved</span>
          <span className={ch.introduced ? 'text-danger-600 font-semibold' : 'text-ink-mute'}>{ch.introduced} new</span>
        </div>
      )}

      <div className="grid lg:grid-cols-12 gap-5">
        <Card className="lg:col-span-4 flex flex-col items-center text-center gap-3">
          <Title>Repository health</Title>
          <ScoreRing score={h.score} size={150} label={`Grade ${h.grade}`} sub={h.label} />
          <div className="w-full rounded-xl bg-ivory-100 border border-ivory-300 p-3 text-left text-xs space-y-1.5">
            <div className="flex items-center gap-1.5 font-bold text-brand-800"><TrendingUp className="w-3.5 h-3.5" /> Potential</div>
            <div className="flex justify-between"><span className="text-ink-soft">Top 3 actions</span><b>{proj.current} → {proj.after_top3}</b></div>
            <div className="flex justify-between"><span className="text-ink-soft">All quick wins</span><b>{proj.current} → {proj.after_quick_wins}</b></div>
            <div className="flex justify-between"><span className="text-ink-soft">Full plan</span><b>{proj.current} → {proj.after_all}</b></div>
          </div>
          <button onClick={() => goTab('plan')} className="text-xs font-semibold text-brand-700 hover:underline">See the action plan →</button>
        </Card>

        <Card className="lg:col-span-4">
          <Title>Where you stand</Title>
          <Radar items={h.categories.map((c) => ({ name: c.name, score: c.score }))} />
        </Card>

        <Card className="lg:col-span-4 space-y-2.5">
          <Title icon={<Lightbulb className="w-4 h-4" />}>Key findings</Title>
          {ins.headlines.map((x, i) => (
            <button key={i} onClick={() => (x.file ? openFile(x.file, x.line) : x.tab && goTab(x.tab as never))}
              className={cx('w-full text-left border-l-4 rounded-r-xl bg-ivory-50 hover:bg-ivory-100 px-3 py-2 transition', toneBar[x.tone])}>
              <div className="text-xs font-bold text-ink"><Inline text={x.title} /></div>
              <div className="text-[11.5px] text-ink-soft mt-0.5"><Inline text={x.detail} /></div>
            </button>
          ))}
        </Card>
      </div>

      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        {kpis.map((k) => (
          <div key={k.l} className="rounded-2xl bg-white border border-ivory-300 p-4 shadow-card">
            <div className="text-[11px] text-ink-mute font-medium">{k.l}</div>
            <div className="text-2xl font-extrabold text-brand-800 mt-0.5">{k.v}</div>
          </div>
        ))}
      </div>

      <div className="grid lg:grid-cols-3 gap-5">
        <Card className="lg:col-span-2 space-y-4">
          <Title icon={<BookOpen className="w-4 h-4" />}>About this project</Title>
          <p className="text-sm text-ink leading-relaxed">{repo.intro.purpose}</p>
          <p className="text-xs text-ink-soft">{repo.intro.architecture_explanation}</p>
          {repo.intro.tech_stack && repo.intro.tech_stack.length > 0 && (
            <div className="flex flex-wrap gap-1.5">
              {repo.intro.tech_stack.map((t) => <Badge key={t.name} tone={t.kind === 'Language' ? 'sun' : 'good'}>{t.name}</Badge>)}
            </div>
          )}
          <StackedBar items={repo.languages} />
          {repo.intro.setup_steps[0] && <CodeBlock filename={`How to run · ${repo.intro.setup_steps[0].source}`} code={repo.intro.setup_steps[0].command} />}
          {ins.strengths.length > 0 && (
            <div>
              <h3 className="text-xs font-bold uppercase tracking-wide text-brand-700 mb-1.5">Already doing well</h3>
              <ul className="grid sm:grid-cols-2 gap-x-4 gap-y-1">
                {ins.strengths.map((s) => <li key={s} className="text-xs text-ink-soft flex gap-1.5"><CheckCircle2 className="w-3.5 h-3.5 text-brand-500 shrink-0 mt-0.5" />{s}</li>)}
              </ul>
            </div>
          )}
        </Card>

        <div className="space-y-5">
          <Card>
            <Title icon={<TrendingUp className="w-4 h-4" />} aside={<button onClick={onRescan} className={btnGhost}><RefreshCw className="w-3 h-3" /> Re-scan</button>}>Health trend</Title>
            <Sparkline points={history.map((p) => p.health ?? p.quality)} />
            <div className="text-[11px] text-ink-mute mt-1">{history.length} scan(s) recorded</div>
          </Card>
          <Card>
            <Title icon={<Workflow className="w-4 h-4" />}>Execution flow</Title>
            <ol className="space-y-2">
              {repo.execution_flow.map((s) => (
                <li key={s.step} className="text-xs flex gap-2.5">
                  <span className="w-5 h-5 shrink-0 rounded-full bg-sun-400 text-ink font-bold flex items-center justify-center text-[11px]">{s.step}</span>
                  <div><div className="font-semibold text-ink">{s.title}</div><FileLink file={s.file} onOpen={openFile} /></div>
                </li>
              ))}
            </ol>
          </Card>
        </div>
      </div>
    </div>
  );
}
