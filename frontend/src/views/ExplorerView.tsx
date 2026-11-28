import { useEffect, useMemo, useRef, useState } from 'react';
import { ChevronDown, ChevronRight, FileCode2, MessageSquare, Search } from 'lucide-react';
import { api } from '../api/client';
import type { CodeIssue as Issue, FileMeta } from '../types';
import { Badge, Card, Empty, FileLink, cx, inputCls, scoreColor, sevTone } from '../components/ui';

interface Props {
  repoId: string; files: FileMeta[]; issues: Issue[];
  selected: string | null; content: string; targetLine: number | null; loading: boolean;
  onSelect: (path: string, line?: number) => void; askAI: (q: string) => void;
}

interface TreeNode { name: string; path: string; children: Record<string, TreeNode>; file?: FileMeta }

function buildTree(files: FileMeta[]): TreeNode {
  const root: TreeNode = { name: '', path: '', children: {} };
  for (const f of files) {
    let node = root;
    f.path.split('/').forEach((part, i, arr) => {
      const p = arr.slice(0, i + 1).join('/');
      node.children[part] ??= { name: part, path: p, children: {} };
      node = node.children[part];
      if (i === arr.length - 1) node.file = f;
    });
  }
  return root;
}

function Row({ node, depth, open, toggle, selected, onSelect, force }: { node: TreeNode; depth: number; open: Record<string, boolean>; toggle: (p: string) => void; selected: string | null; onSelect: (p: string) => void; force: boolean }) {
  const kids = Object.values(node.children).sort((a, b) => Number(!!a.file) - Number(!!b.file) || a.name.localeCompare(b.name));
  if (node.file) {
    const f = node.file;
    return (
      <button onClick={() => onSelect(f.path)} style={{ paddingLeft: 8 + depth * 14 }}
        className={cx('w-full flex items-center gap-1.5 py-1 pr-2 text-left text-xs rounded-md', selected === f.path ? 'bg-sun-200 text-ink font-semibold' : 'hover:bg-ivory-200 text-ink-soft')}>
        <FileCode2 className="w-3.5 h-3.5 shrink-0 text-brand-500" />
        <span className="truncate flex-1">{node.name}</span>
        {(f.risk ?? 0) >= 50 && <i className="w-2 h-2 rounded-full shrink-0" style={{ background: scoreColor(100 - (f.risk ?? 0)) }} title={`risk ${f.risk}`} />}
        {!!f.issue_count && <span className="text-[10px] font-bold px-1.5 rounded-full bg-danger-50 text-danger-600">{f.issue_count}</span>}
      </button>
    );
  }
  const isOpen = force || (open[node.path] ?? (depth < 1 || !!selected?.startsWith(node.path + '/')));
  return (
    <div>
      <button onClick={() => toggle(node.path)} style={{ paddingLeft: 4 + depth * 14 }} className="w-full flex items-center gap-1 py-1 text-left text-xs font-semibold text-brand-800 hover:bg-ivory-200 rounded-md">
        {isOpen ? <ChevronDown className="w-3.5 h-3.5" /> : <ChevronRight className="w-3.5 h-3.5" />}{node.name}
      </button>
      {isOpen && kids.map((k) => <Row key={k.path} node={k} depth={depth + 1} open={open} toggle={toggle} selected={selected} onSelect={onSelect} force={force} />)}
    </div>
  );
}

export default function ExplorerView({ repoId, files, issues, selected, content, targetLine, loading, onSelect, askAI }: Props) {
  const [q, setQ] = useState('');
  const [open, setOpen] = useState<Record<string, boolean>>({});
  const [explain, setExplain] = useState<{ summary: string; imports_internal: string[]; imported_by: string[] } | null>(null);
  const lineRef = useRef<HTMLDivElement | null>(null);
  const paneRef = useRef<HTMLDivElement | null>(null);

  const shownFiles = useMemo(() => (q ? files.filter((f) => f.path.toLowerCase().includes(q.toLowerCase())) : files), [files, q]);
  const tree = useMemo(() => buildTree(shownFiles), [shownFiles]);
  const meta = files.find((f) => f.path === selected);
  const fileIssues = useMemo(() => issues.filter((i) => i.file === selected), [issues, selected]);
  const issueLines = useMemo(() => new Map(fileIssues.map((i) => [i.line, i])), [fileIssues]);
  const lines = useMemo(() => content.split('\n'), [content]);

  useEffect(() => {
    setExplain(null);
    if (selected) api.explainFile(repoId, selected).then(setExplain).catch(() => setExplain(null));
  }, [repoId, selected]);
  useEffect(() => {
    // Scroll only the code pane (scrollIntoView would also scroll the whole page and hide the file header).
    const pane = paneRef.current, el = lineRef.current;
    if (pane && el) pane.scrollTop = Math.max(0, el.offsetTop - pane.clientHeight / 2);
    else if (pane) pane.scrollTop = 0;
  }, [targetLine, content]);

  const m = meta?.metrics;
  return (
    <div className="grid lg:grid-cols-[300px_minmax(0,1fr)] gap-4 rm-fade">
      <Card className="!p-3 lg:max-h-[78vh] flex flex-col">
        <div className="relative mb-2">
          <Search className="w-3.5 h-3.5 text-ink-mute absolute left-2.5 top-1/2 -translate-y-1/2" />
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filter files…" className={`${inputCls} !py-1.5 pl-8 text-xs`} aria-label="Filter files" />
        </div>
        <div className="overflow-y-auto flex-1 -mx-1 px-1">
          {Object.values(tree.children).sort((a, b) => Number(!!a.file) - Number(!!b.file) || a.name.localeCompare(b.name)).map((n) => (
            <Row key={n.path} node={n} depth={0} open={open} toggle={(p) => setOpen((o) => ({ ...o, [p]: !(o[p] ?? false) }))} selected={selected} onSelect={onSelect} force={!!q} />
          ))}
          {shownFiles.length === 0 && <Empty>No files match.</Empty>}
        </div>
      </Card>

      <div className="space-y-3 min-w-0">
        {!selected ? <Card><Empty>Pick a file — or click any finding, hotspot or graph node to jump straight to the code.</Empty></Card> : (
          <>
            <Card className="!p-4 space-y-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-sm font-bold text-brand-800 break-all">{selected}</span>
                {meta && <><Badge tone="good">{meta.lang}</Badge><Badge>{meta.role}</Badge><Badge>{meta.lines_count} lines</Badge></>}
                <button onClick={() => askAI(`Explain ${selected} and suggest improvements.`)} className="ml-auto text-xs font-semibold px-3 py-1.5 rounded-lg bg-sun-400 hover:bg-sun-300 flex items-center gap-1"><MessageSquare className="w-3.5 h-3.5" /> Ask AI</button>
              </div>
              {m && m.function_count > 0 && (
                <div className="flex flex-wrap gap-x-5 gap-y-1 text-[11.5px] text-ink-soft">
                  <span>Functions <b className="text-ink">{m.function_count}</b></span>
                  <span>Max complexity <b className={m.max_complexity > 15 ? 'text-danger-600' : 'text-ink'}>{m.max_complexity}</b></span>
                  <span>Longest fn <b className="text-ink">{m.max_fn_length}</b> lines</span>
                  <span>Comments <b className="text-ink">{Math.round(m.comment_ratio * 100)}%</b></span>
                  <span>Imported by <b className="text-ink">{meta?.fan_in ?? 0}</b></span>
                  {(meta?.risk ?? 0) > 0 && <span>Risk <b style={{ color: scoreColor(100 - (meta?.risk ?? 0)) }}>{meta?.risk}</b></span>}
                </div>
              )}
              {explain && <p className="text-xs text-ink-soft leading-relaxed">{explain.summary}</p>}
              {explain && (explain.imports_internal.length > 0 || explain.imported_by.length > 0) && (
                <div className="grid sm:grid-cols-2 gap-3 text-xs">
                  <div><div className="font-bold text-ink-mute uppercase text-[10px] mb-1">Imports</div>{explain.imports_internal.slice(0, 6).map((p) => <div key={p}><FileLink file={p} onOpen={onSelect} /></div>)}</div>
                  <div><div className="font-bold text-ink-mute uppercase text-[10px] mb-1">Imported by</div>{explain.imported_by.slice(0, 6).map((p) => <div key={p}><FileLink file={p} onOpen={onSelect} /></div>)}</div>
                </div>
              )}
              {fileIssues.length > 0 && (
                <div className="flex flex-wrap gap-1.5">
                  {fileIssues.slice(0, 8).map((i) => <button key={i.id} onClick={() => onSelect(i.file, i.line)}><Badge tone={sevTone(i.severity)} className="max-w-[240px] truncate">L{i.line} {i.title.replace(/`/g, '')}</Badge></button>)}
                </div>
              )}
            </Card>

            <div className="rounded-2xl border border-brand-900/20 bg-brand-950 overflow-hidden">
              {loading ? <div className="p-6 text-sm text-ivory-300 animate-pulse">Loading…</div> : (
                <div ref={paneRef} className="relative overflow-auto max-h-[62vh] py-2 font-mono text-[12px] leading-[1.55]">
                  {lines.map((ln, i) => {
                    const n = i + 1, issue = issueLines.get(n), target = n === targetLine;
                    return (
                      <div key={n} ref={target ? lineRef : undefined} title={issue?.title}
                        className={cx('flex', target && 'rm-flash', issue && 'bg-danger-500/20 border-l-2 border-danger-500')}>
                        <span className="w-12 shrink-0 text-right pr-3 select-none text-brand-300/60">{n}</span>
                        <span className="whitespace-pre text-ivory-100 pr-4">{ln || ' '}</span>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
