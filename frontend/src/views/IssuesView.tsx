import { useMemo, useState } from 'react';
import { ExternalLink, MessageSquare, Search } from 'lucide-react';
import type { CodeIssue as Issue } from '../types';
import { Badge, Card, CodeBlock, Empty, Inline, cx, inputCls, sevTone } from '../components/ui';
import type { Tab } from './shared';

interface Props {
  issues: Issue[];
  openFile: (f: string, l?: number) => void;
  askAI: (q: string) => void;
  goTab: (t: Tab) => void;
}

export default function IssuesView({ issues, openFile, askAI }: Props) {
  const [sev, setSev] = useState('all');
  const [cat, setCat] = useState('all');
  const [q, setQ] = useState('');
  const [fix, setFix] = useState<Record<string, boolean>>({});

  const cats = useMemo(() => Array.from(new Set(issues.map((i) => i.category))).sort(), [issues]);
  const counts = useMemo(() => ({
    high: issues.filter((i) => i.severity === 'high').length,
    medium: issues.filter((i) => i.severity === 'medium').length,
    low: issues.filter((i) => i.severity === 'low').length,
  }), [issues]);
  const shown = issues.filter((i) =>
    (sev === 'all' || i.severity === sev) && (cat === 'all' || i.category === cat) &&
    (!q || `${i.title} ${i.file} ${i.snippet}`.toLowerCase().includes(q.toLowerCase())));

  const chip = (active: boolean) => cx('px-3 py-1.5 rounded-full text-xs font-semibold border transition', active ? 'bg-brand-600 text-white border-brand-600' : 'bg-white border-ivory-300 text-ink-soft hover:bg-ivory-200');

  return (
    <div className="space-y-4 rm-fade">
      <div className="grid grid-cols-3 gap-3">
        {([['high', 'High', 'text-danger-600'], ['medium', 'Medium', 'text-sun-700'], ['low', 'Low', 'text-ink-soft']] as const).map(([k, l, c]) => (
          <button key={k} onClick={() => setSev(sev === k ? 'all' : k)} className={cx('rounded-2xl bg-white border p-4 text-left shadow-card transition', sev === k ? 'border-brand-500 ring-2 ring-brand-500/20' : 'border-ivory-300')}>
            <div className="text-[11px] text-ink-mute font-medium">{l} severity</div>
            <div className={cx('text-3xl font-extrabold', c)}>{counts[k]}</div>
          </button>
        ))}
      </div>

      <Card className="flex flex-wrap items-center gap-2">
        <div className="relative flex-1 min-w-[200px]">
          <Search className="w-4 h-4 text-ink-mute absolute left-3 top-1/2 -translate-y-1/2" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search findings, files, code…" className={`${inputCls} pl-9`} aria-label="Search findings" />
        </div>
        <button className={chip(cat === 'all')} onClick={() => setCat('all')}>All categories</button>
        {cats.map((c) => <button key={c} className={chip(cat === c)} onClick={() => setCat(c)}>{c}</button>)}
      </Card>

      {shown.length === 0 ? <Card><Empty>{issues.length ? 'No findings match these filters.' : 'No findings — clean scan.'}</Empty></Card> : (
        <div className="space-y-3">
          {shown.slice(0, 150).map((i) => (
            <Card key={i.id} className="space-y-2.5 !p-4">
              <div className="flex flex-wrap items-center gap-1.5">
                <Badge tone={sevTone(i.severity)}>{i.severity}</Badge><Badge>{i.category}</Badge>
                <span className="text-sm font-bold text-ink"><Inline text={i.title} /></span>
              </div>
              <button onClick={() => openFile(i.file, i.line)} className="font-mono text-[11.5px] text-brand-700 hover:underline decoration-sun-400 decoration-2">{i.file}:{i.line}</button>
              <pre className="rounded-lg bg-ivory-100 border border-ivory-300 px-3 py-2 text-[11.5px] font-mono overflow-x-auto text-ink-soft">{i.snippet}</pre>
              <div className="text-xs text-ink-soft"><b className="text-brand-700">Fix: </b>{i.advice}</div>
              {i.example && (fix[i.id] ? <CodeBlock code={i.example} filename="suggested fix" /> : (
                <button onClick={() => setFix({ ...fix, [i.id]: true })} className="text-xs font-semibold text-brand-700 hover:underline">Show corrected example</button>
              ))}
              <div className="flex gap-2 pt-0.5">
                <button onClick={() => openFile(i.file, i.line)} className="text-[11px] font-medium px-2.5 py-1 rounded-lg border border-ivory-300 hover:bg-ivory-200 flex items-center gap-1"><ExternalLink className="w-3 h-3" /> Open</button>
                <button onClick={() => askAI(`Explain the issue "${i.title}" at ${i.file}:${i.line} and show how to fix it.`)} className="text-[11px] font-medium px-2.5 py-1 rounded-lg border border-ivory-300 hover:bg-ivory-200 flex items-center gap-1"><MessageSquare className="w-3 h-3" /> Ask AI</button>
              </div>
            </Card>
          ))}
          {shown.length > 150 && <div className="text-center text-xs text-ink-mute">Showing 150 of {shown.length}. Narrow the filters to see the rest.</div>}
        </div>
      )}
    </div>
  );
}
