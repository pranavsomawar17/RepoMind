import { useMemo } from 'react';
import { AlertTriangle, CheckCircle2, Flame, GitBranch, Network, Package, TestTube2, XCircle } from 'lucide-react';
import { Badge, Bar, Card, Empty, FileLink, Inline, Title, cx, scoreColor } from '../components/ui';
import type { RepoCtx } from './shared';

interface Node { id: string; x: number; y: number; vx: number; vy: number; deg: number; risk: number; lines: number }

/** Small deterministic force layout so the graph is stable between renders. */
function layout(ids: string[], edges: [string, string][], meta: Record<string, { risk: number; lines: number }>, W: number, H: number): Node[] {
  const deg: Record<string, number> = {};
  edges.forEach(([a, b]) => { deg[a] = (deg[a] || 0) + 1; deg[b] = (deg[b] || 0) + 1; });
  const nodes: Node[] = ids.map((id, i) => {
    const ang = (i / ids.length) * Math.PI * 2;
    return { id, x: W / 2 + Math.cos(ang) * W * 0.32, y: H / 2 + Math.sin(ang) * H * 0.32, vx: 0, vy: 0, deg: deg[id] || 0, risk: meta[id]?.risk ?? 0, lines: meta[id]?.lines ?? 0 };
  });
  const idx = new Map(nodes.map((n, i) => [n.id, i]));
  for (let it = 0; it < 220; it++) {
    const cool = 1 - it / 220;
    for (let i = 0; i < nodes.length; i++) for (let j = i + 1; j < nodes.length; j++) {
      const a = nodes[i], b = nodes[j];
      let dx = a.x - b.x, dy = a.y - b.y;
      const d2 = Math.max(dx * dx + dy * dy, 60);
      const f = (9000 / d2) * cool;
      const d = Math.sqrt(d2);
      dx /= d; dy /= d;
      a.vx += dx * f; a.vy += dy * f; b.vx -= dx * f; b.vy -= dy * f;
    }
    edges.forEach(([s, t]) => {
      const a = nodes[idx.get(s)!], b = nodes[idx.get(t)!];
      const dx = b.x - a.x, dy = b.y - a.y, d = Math.sqrt(dx * dx + dy * dy) || 1;
      const f = (d - 95) * 0.02 * cool;
      a.vx += (dx / d) * f; a.vy += (dy / d) * f; b.vx -= (dx / d) * f; b.vy -= (dy / d) * f;
    });
    nodes.forEach((n) => {
      n.vx += (W / 2 - n.x) * 0.0016; n.vy += (H / 2 - n.y) * 0.0016;
      n.x += n.vx; n.y += n.vy;
      n.vx *= 0.6; n.vy *= 0.6;
    });
  }
  // Fit the simulated cloud to the canvas so the graph always uses the full width/height.
  const xs = nodes.map((n) => n.x), ys = nodes.map((n) => n.y);
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  nodes.forEach((n) => {
    n.x = 40 + ((n.x - x0) / (x1 - x0 || 1)) * (W - 80);
    n.y = 28 + ((n.y - y0) / (y1 - y0 || 1)) * (H - 56);
  });
  return nodes;
}

function DepGraph({ ctx }: { ctx: RepoCtx }) {
  const { repo, ins, openFile } = ctx;
  const W = 760, H = 420;
  const cycleEdges = useMemo(() => {
    const s = new Set<string>();
    ins.architecture.cycles.forEach((c) => c.path.slice(0, -1).forEach((p, i) => s.add(`${p}>${c.path[i + 1]}`)));
    return s;
  }, [ins]);
  const { nodes, edges } = useMemo(() => {
    const deg: Record<string, number> = {};
    repo.edges.forEach((e) => { deg[e.from] = (deg[e.from] || 0) + 1; deg[e.to] = (deg[e.to] || 0) + 1; });
    const ids = Object.keys(deg).sort((a, b) => deg[b] - deg[a]).slice(0, 45);
    const keep = new Set(ids);
    const es: [string, string][] = repo.edges.filter((e) => keep.has(e.from) && keep.has(e.to)).map((e) => [e.from, e.to]);
    const meta = Object.fromEntries(repo.files_meta.map((f) => [f.path, { risk: f.risk ?? 0, lines: f.lines_count }]));
    return { nodes: layout(ids, es, meta, W, H), edges: es };
  }, [repo]);
  if (nodes.length === 0) return <Empty>No internal imports detected between files.</Empty>;
  const byId = new Map(nodes.map((n) => [n.id, n]));
  return (
    <div className="overflow-x-auto">
      <svg viewBox={`0 0 ${W} ${H}`} className="w-full min-w-[560px] rounded-xl bg-ivory-50 border border-ivory-300" role="img" aria-label="Internal dependency graph">
        <defs><marker id="arr" viewBox="0 0 8 8" refX="8" refY="4" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#93D8B5" /></marker>
          <marker id="arrr" viewBox="0 0 8 8" refX="8" refY="4" markerWidth="6" markerHeight="6" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#C8442F" /></marker></defs>
        {edges.map(([s, t], i) => {
          const a = byId.get(s)!, b = byId.get(t)!, bad = cycleEdges.has(`${s}>${t}`);
          return <line key={i} x1={a.x} y1={a.y} x2={b.x} y2={b.y} stroke={bad ? '#C8442F' : '#93D8B5'} strokeWidth={bad ? 2 : 1.2} markerEnd={`url(#${bad ? 'arrr' : 'arr'})`} opacity={0.85} />;
        })}
        {nodes.map((n) => {
          const r = 5 + Math.min(10, Math.sqrt(n.lines) / 3);
          return (
            <g key={n.id} onClick={() => openFile(n.id)} className="cursor-pointer">
              <title>{`${n.id}\nrisk ${n.risk} · ${n.lines} lines · ${n.deg} links`}</title>
              <circle cx={n.x} cy={n.y} r={r} fill={scoreColor(100 - n.risk)} stroke="#fff" strokeWidth="2" />
              {(n.deg >= 5 || n.risk >= 50) && <text x={n.x} y={n.y - r - 4} textAnchor="middle" fontSize="9" fontWeight="600" fill="#3E5546" paintOrder="stroke" stroke="#FDFBF5" strokeWidth="3">{n.id.split('/').pop()}</text>}
            </g>
          );
        })}
      </svg>
      <div className="flex flex-wrap gap-4 mt-2 text-[11px] text-ink-soft">
        <span><i className="inline-block w-2.5 h-2.5 rounded-full align-middle mr-1" style={{ background: '#009B4D' }} />low risk</span>
        <span><i className="inline-block w-2.5 h-2.5 rounded-full align-middle mr-1" style={{ background: '#E6B800' }} />medium</span>
        <span><i className="inline-block w-2.5 h-2.5 rounded-full align-middle mr-1" style={{ background: '#C8442F' }} />high risk</span>
        <span>Node size = lines · red arrows = circular imports · showing top {nodes.length} connected files</span>
      </div>
    </div>
  );
}

const Check = ({ ok, label, hint }: { ok: boolean; label: string; hint?: string }) => (
  <li className="flex items-start gap-2 text-xs">
    {ok ? <CheckCircle2 className="w-4 h-4 text-brand-500 shrink-0" /> : <XCircle className="w-4 h-4 text-danger-500 shrink-0" />}
    <span><b className="text-ink">{label}</b>{hint && <span className="text-ink-mute"> — {hint}</span>}</span>
  </li>
);

export default function ArchitectureView(ctx: RepoCtx) {
  const { ins, openFile } = ctx;
  const { complexity: cx0, architecture: arch, testing, dependencies: deps, devops, docs } = ins;
  const total = Math.max(1, cx0.function_count);
  const buckets = [
    { k: 'simple', l: '1–5', c: '#009B4D' }, { k: 'moderate', l: '6–10', c: '#58C48B' },
    { k: 'complex', l: '11–20', c: '#FFCC00' }, { k: 'very_complex', l: '21+', c: '#C8442F' },
  ] as const;

  return (
    <div className="space-y-5 rm-fade">
      <Card>
        <Title icon={<Flame className="w-4 h-4" />}>Hotspots — where bugs are most likely to live</Title>
        <p className="text-xs text-ink-soft mb-3">Risk combines complexity, size, findings, how many files depend on it{ins.hotspots.some((h) => h.churn) ? ' and recent change frequency' : ''}. Scores are relative to this repo.</p>
        {ins.hotspots.length === 0 ? <Empty>No code files to rank.</Empty> : (
          <div className="space-y-3">
            {ins.hotspots.slice(0, 8).map((h) => (
              <div key={h.path} className="grid grid-cols-[1fr_90px] sm:grid-cols-[minmax(0,1.2fr)_minmax(0,1.6fr)_90px] gap-3 items-center">
                <FileLink file={h.path} onOpen={openFile} />
                <div className="hidden sm:block text-[11.5px] text-ink-soft"><Inline text={h.reasons.slice(0, 3).join(' · ')} /></div>
                <div className="flex items-center gap-2"><Bar value={h.risk} color={scoreColor(100 - h.risk)} /><b className="text-xs w-6 text-right">{h.risk}</b></div>
              </div>
            ))}
          </div>
        )}
      </Card>

      <div className="grid lg:grid-cols-2 gap-5">
        <Card>
          <Title icon={<AlertTriangle className="w-4 h-4" />}>Complexity {cx0.approximate && <Badge className="ml-1">approx. for non-Python</Badge>}</Title>
          <div className="flex h-4 rounded-full overflow-hidden bg-ivory-200 mb-2">
            {buckets.map((b) => <div key={b.k} style={{ width: `${(cx0.buckets[b.k] / total) * 100}%`, background: b.c }} title={`${b.l}: ${cx0.buckets[b.k]}`} />)}
          </div>
          <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-ink-soft mb-3">
            {buckets.map((b) => <span key={b.k}><i className="inline-block w-2.5 h-2.5 rounded-full align-middle mr-1" style={{ background: b.c }} />complexity {b.l}: <b className="text-ink">{cx0.buckets[b.k]}</b></span>)}
          </div>
          <table className="w-full text-xs">
            <thead><tr className="text-left text-ink-mute"><th className="pb-1 font-medium">Function</th><th className="font-medium text-right">Complexity</th><th className="font-medium text-right">Lines</th></tr></thead>
            <tbody>
              {cx0.top_functions.slice(0, 6).map((f) => (
                <tr key={f.file + f.name + f.line} className="border-t border-ivory-200">
                  <td className="py-1.5 pr-2"><button onClick={() => openFile(f.file, f.line)} className="text-left"><code className="font-mono font-semibold text-brand-800">{f.name}</code><div className="font-mono text-[10.5px] text-ink-mute truncate max-w-[260px]">{f.file}</div></button></td>
                  <td className="text-right"><Badge tone={f.complexity > 20 ? 'bad' : f.complexity > 10 ? 'warn' : 'good'}>{f.complexity}</Badge></td>
                  <td className="text-right text-ink-soft">{f.length}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>

        <Card>
          <Title icon={<TestTube2 className="w-4 h-4" />}>Test coverage signals</Title>
          {!testing.has_tests ? <Empty>No test files found. See the Action Plan for a starter.</Empty> : (
            <>
              <div className="flex items-center gap-3 mb-3"><Bar value={testing.referenced_ratio * 100} /><b className="text-sm">{Math.round(testing.referenced_ratio * 100)}%</b></div>
              <p className="text-xs text-ink-soft mb-2">{testing.test_files} test file(s). Modules never named in a test (may be covered indirectly):</p>
              <ul className="space-y-1.5">
                {testing.untested.slice(0, 6).map((u) => (
                  <li key={u.path} className="flex justify-between gap-2"><FileLink file={u.path} onOpen={openFile} /><span className="text-[11px] text-ink-mute whitespace-nowrap">{u.lines} lines · cx {u.max_complexity}</span></li>
                ))}
                {testing.untested.length === 0 && <li className="text-xs text-brand-700 font-semibold">Every non-trivial module is referenced by a test.</li>}
              </ul>
            </>
          )}
        </Card>
      </div>

      <Card>
        <Title icon={<Network className="w-4 h-4" />} aside={<span className="text-[11px] text-ink-mute">{arch.edge_count} internal imports</span>}>Dependency map</Title>
        <DepGraph ctx={ctx} />
      </Card>

      <div className="grid lg:grid-cols-3 gap-5">
        <Card>
          <Title icon={<GitBranch className="w-4 h-4" />}>Structure health</Title>
          {arch.cycles.length === 0 ? <div className="text-xs text-brand-700 font-semibold flex gap-1.5"><CheckCircle2 className="w-4 h-4" /> No circular imports</div> : arch.cycles.map((c, i) => (
            <div key={i} className="text-[11.5px] rounded-lg bg-danger-50 border border-danger-100 p-2 mb-2 font-mono break-words text-danger-600">{c.path.join(' → ')}</div>
          ))}
          {arch.central_modules.length > 0 && <div className="mt-3"><div className="text-[11px] font-bold uppercase text-ink-mute mb-1">Most depended-on</div>{arch.central_modules.slice(0, 4).map((m) => <div key={m.path} className="flex justify-between"><FileLink file={m.path} onOpen={openFile} /><span className="text-[11px] text-ink-mute">{m.fan_in}×</span></div>)}</div>}
          {arch.orphans.length > 0 && <div className="mt-3"><div className="text-[11px] font-bold uppercase text-ink-mute mb-1">Possibly unused</div>{arch.orphans.slice(0, 5).map((o) => <div key={o}><FileLink file={o} onOpen={openFile} /></div>)}</div>}
        </Card>

        <Card>
          <Title icon={<Package className="w-4 h-4" />}>Dependencies</Title>
          <div className="text-xs text-ink-soft mb-2">{deps.runtime} runtime · {deps.dev} dev</div>
          <ul className="space-y-2">
            <Check ok={deps.unpinned.length === 0} label="No unpinned packages" hint={deps.unpinned.length ? deps.unpinned.map((d) => d.name).slice(0, 4).join(', ') : undefined} />
            <Check ok={deps.loose.length < 3} label="Version ranges bounded" hint={deps.loose.length ? `${deps.loose.length} open-ended (>=)` : undefined} />
            <Check ok={deps.dev_in_runtime.length === 0} label="Dev tools kept out of runtime" hint={deps.dev_in_runtime.map((d) => d.name).join(', ') || undefined} />
          </ul>
        </Card>

        <Card>
          <Title>Engineering practices</Title>
          <ul className="space-y-2">
            <Check ok={devops.ci} label="CI workflow" /><Check ok={devops.docker} label="Dockerfile / compose" />
            <Check ok={devops.env_example} label=".env.example" hint={devops.undocumented_env.length ? `missing ${devops.undocumented_env.length} var(s)` : undefined} />
            <Check ok={devops.gitignore} label=".gitignore" /><Check ok={devops.logging} label="Structured logging" />
            <Check ok={devops.health_endpoint} label="Health endpoint" />
            <Check ok={docs.has_license} label="License" />
            {docs.docstring_pct !== null && <Check ok={docs.docstring_pct >= 50} label={`Docstrings ${docs.docstring_pct}%`} />}
          </ul>
        </Card>
      </div>
      <div className={cx('hidden')} />
    </div>
  );
}
