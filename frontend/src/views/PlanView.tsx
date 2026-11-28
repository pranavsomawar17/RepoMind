import { useEffect, useMemo, useState } from 'react';
import { ChevronDown, ChevronRight, Download, MessageSquare, RefreshCw, Rocket, Zap } from 'lucide-react';
import { api } from '../api/client';
import type { Action, FeatureGuide } from '../types';
import { Badge, Card, CodeBlock, FileLink, Inline, Title, btnGhost, btnPrimary, cx, inputCls, prioTone } from '../components/ui';
import type { RepoCtx } from './shared';

const EFFORT = { S: 'Small · under 1h', M: 'Medium · half a day', L: 'Large · a day or more' } as const;
const FILTERS = ['All', 'Quick wins', 'Security', 'Maintainability', 'Testing', 'Architecture', 'Documentation', 'DevOps'];

function ActionCard({ a, done, toggle, open, setOpen, ctx }: { a: Action; done: boolean; toggle: () => void; open: boolean; setOpen: () => void; ctx: RepoCtx }) {
  return (
    <div className={cx('rounded-2xl border bg-white shadow-card transition', done ? 'border-brand-200 opacity-60' : 'border-ivory-300')}>
      <div className="flex items-start gap-3 p-4">
        <input type="checkbox" checked={done} onChange={toggle} aria-label={`Mark "${a.title}" done`} className="mt-1 w-4 h-4 accent-brand-600 cursor-pointer" />
        <button onClick={setOpen} className="flex-1 text-left min-w-0">
          <div className="flex flex-wrap items-center gap-1.5 mb-1">
            <Badge tone={prioTone(a.priority)}>{a.priority}</Badge>
            <Badge>{a.category}</Badge>
            {a.quick_win && <Badge tone="sun"><Zap className="w-3 h-3 mr-0.5" />Quick win</Badge>}
            <span className="text-[11px] text-ink-mute">{EFFORT[a.effort]}</span>
          </div>
          <div className={cx('text-sm font-bold text-ink', done && 'line-through')}><Inline text={a.title} /></div>
          <div className="text-xs text-ink-soft mt-0.5"><Inline text={a.why} /></div>
        </button>
        <div className="text-right shrink-0">
          <div className="text-lg font-extrabold text-brand-600 leading-none">+{a.gain}</div>
          <div className="text-[10px] text-ink-mute">health</div>
        </div>
        <button onClick={setOpen} aria-label={open ? 'Collapse' : 'Expand'} className="text-ink-mute mt-1">{open ? <ChevronDown className="w-4 h-4" /> : <ChevronRight className="w-4 h-4" />}</button>
      </div>
      {open && (
        <div className="px-4 pb-4 pl-11 space-y-3 rm-fade">
          <div className="rounded-xl bg-brand-50 border border-brand-100 p-3 text-xs text-brand-900"><b>How: </b><Inline text={a.how} /></div>
          {a.evidence.length > 0 && (
            <div>
              <div className="text-[11px] font-bold uppercase tracking-wide text-ink-mute mb-1">Evidence</div>
              <ul className="space-y-1">{a.evidence.map((e, i) => <li key={i}><FileLink file={e.file} line={e.line} note={e.note} onOpen={ctx.openFile} /></li>)}</ul>
            </div>
          )}
          {a.snippet && <CodeBlock filename={a.snippet.filename} code={a.snippet.code} />}
          <button className={btnGhost} onClick={() => ctx.askAI(`Help me do this: ${a.title}. Walk me through the exact changes in my code.`)}>
            <MessageSquare className="w-3 h-3" /> Ask AI how to do this
          </button>
        </div>
      )}
    </div>
  );
}

function FeaturePlanner({ ctx }: { ctx: RepoCtx }) {
  const [idea, setIdea] = useState('');
  const [busy, setBusy] = useState(false);
  const [guide, setGuide] = useState<FeatureGuide | null>(null);
  const run = async () => {
    if (!idea.trim()) return;
    setBusy(true);
    try { setGuide(await api.featureGuide(ctx.repo.id, idea)); } catch { setGuide(null); } finally { setBusy(false); }
  };
  return (
    <Card>
      <Title icon={<Rocket className="w-4 h-4" />}>Feature planner</Title>
      <p className="text-xs text-ink-soft mb-3">Describe something you want to build — RepoMind points to the files most likely to change.</p>
      <div className="flex gap-2">
        <input value={idea} onChange={(e) => setIdea(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && run()} className={inputCls} placeholder="e.g. add user login with email and password" />
        <button onClick={run} disabled={busy || !idea.trim()} className={btnPrimary}>{busy ? '…' : 'Plan'}</button>
      </div>
      {guide && (
        <div className="mt-4 grid md:grid-cols-2 gap-4 rm-fade">
          <div>
            <div className="text-[11px] font-bold uppercase tracking-wide text-ink-mute mb-1.5">Most related files</div>
            <ul className="space-y-1">{guide.related_files.map((f) => <li key={f.path}><FileLink file={f.path} line={f.line} note={f.role} onOpen={ctx.openFile} /></li>)}</ul>
          </div>
          <ol className="space-y-2">
            {guide.steps.map((s, i) => (
              <li key={i} className="text-xs"><b className="text-brand-700">{s.phase}</b> — {s.action} <FileLink file={s.target_file} onOpen={ctx.openFile} /></li>
            ))}
          </ol>
        </div>
      )}
    </Card>
  );
}

export default function PlanView(ctx: RepoCtx & { onRescan: () => void }) {
  const { repo, ins, onRescan } = ctx;
  const storeKey = `repomind:done:${repo.id}`;
  const [done, setDone] = useState<Record<string, boolean>>(() => {
    try { return JSON.parse(localStorage.getItem(storeKey) || '{}'); } catch { return {}; }
  });
  const [filter, setFilter] = useState('All');
  const [openId, setOpenId] = useState<string | null>(ins.action_plan[0]?.id ?? null);

  useEffect(() => { try { localStorage.setItem(storeKey, JSON.stringify(done)); } catch { /* storage full/blocked */ } }, [done, storeKey]);

  const shown = useMemo(() => ins.action_plan.filter((a) =>
    filter === 'All' ? true : filter === 'Quick wins' ? a.quick_win : a.category.toLowerCase() === filter.toLowerCase()), [ins, filter]);
  const remaining = ins.action_plan.filter((a) => !done[a.id]);
  const pending = remaining.reduce((s, a) => s + a.gain, 0);
  const doneCount = ins.action_plan.length - remaining.length;

  return (
    <div className="space-y-5 rm-fade">
      <Card className="flex flex-col md:flex-row md:items-center gap-4 bg-brand-900 border-brand-900 text-ivory-100">
        <div className="flex-1">
          <h1 className="text-lg font-extrabold">Your improvement plan</h1>
          <p className="text-sm text-ivory-300 mt-0.5">
            {ins.action_plan.length} actions, ranked by priority then score impact. Finishing everything could take health from <b className="text-sun-300">{ins.projection.current}</b> to <b className="text-sun-300">≈{ins.projection.after_all}</b>.
          </p>
          <div className="mt-3 h-2 rounded-full bg-brand-800 overflow-hidden"><div className="h-full bg-sun-400 transition-all" style={{ width: `${(doneCount / Math.max(1, ins.action_plan.length)) * 100}%` }} /></div>
          <div className="text-[11px] text-ivory-300 mt-1">{doneCount}/{ins.action_plan.length} done · ≈{pending.toFixed(1)} health points still available</div>
        </div>
        <div className="flex gap-2">
          <a href={api.reportUrl(repo.id)} download className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-sun-400 hover:bg-sun-300 text-ink text-sm font-semibold"><Download className="w-4 h-4" /> Export report</a>
          <button onClick={onRescan} className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-brand-700 hover:bg-brand-600 text-white text-sm font-semibold"><RefreshCw className="w-4 h-4" /> Re-scan</button>
        </div>
      </Card>

      <div className="flex flex-wrap gap-1.5" role="tablist" aria-label="Filter actions">
        {FILTERS.map((f) => (
          <button key={f} onClick={() => setFilter(f)} role="tab" aria-selected={filter === f}
            className={cx('px-3 py-1.5 rounded-full text-xs font-semibold border transition', filter === f ? 'bg-brand-600 text-white border-brand-600' : 'bg-white border-ivory-300 text-ink-soft hover:bg-ivory-200')}>
            {f}
          </button>
        ))}
      </div>

      <div className="space-y-3">
        {shown.map((a) => (
          <ActionCard key={a.id} a={a} ctx={ctx} done={!!done[a.id]} toggle={() => setDone((d) => ({ ...d, [a.id]: !d[a.id] }))}
            open={openId === a.id} setOpen={() => setOpenId(openId === a.id ? null : a.id)} />
        ))}
        {shown.length === 0 && <Card className="text-center text-sm text-ink-mute">Nothing in this category — nice.</Card>}
      </div>

      <FeaturePlanner ctx={ctx} />
    </div>
  );
}
