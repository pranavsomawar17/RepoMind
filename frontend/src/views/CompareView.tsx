import { useState } from 'react';
import { CheckCircle2, Trophy, XCircle } from 'lucide-react';
import type { CompareResult, RepoSummary } from '../types';
import { Card, Empty, Radar, Title, btnPrimary, cx } from '../components/ui';

interface Props { repos: RepoSummary[]; initialA?: string; run: (a: string, b: string) => Promise<CompareResult> }

export default function CompareView({ repos, initialA, run }: Props) {
  const [a, setA] = useState(initialA ?? '');
  const [b, setB] = useState('');
  const [res, setRes] = useState<CompareResult | null>(null);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState('');

  const go = async () => {
    setBusy(true); setErr('');
    try { setRes(await run(a, b)); } catch (e) { setErr(e instanceof Error ? e.message : 'Comparison failed'); } finally { setBusy(false); }
  };
  const sel = 'w-full rounded-xl border border-ivory-300 bg-white px-3 py-2.5 text-sm focus:outline-none focus:border-brand-500';

  if (repos.length < 2) return <Card><Empty>Analyze at least two repositories to compare them side by side.</Empty></Card>;
  return (
    <div className="space-y-5 rm-fade">
      <Card className="grid md:grid-cols-[1fr_1fr_auto] gap-3 items-end">
        <label className="text-xs font-semibold text-ink-soft">Your repo (A)
          <select value={a} onChange={(e) => setA(e.target.value)} className={`${sel} mt-1`}><option value="">Select…</option>{repos.map((r) => <option key={r.id} value={r.id}>{r.full_name}</option>)}</select></label>
        <label className="text-xs font-semibold text-ink-soft">Benchmark (B)
          <select value={b} onChange={(e) => setB(e.target.value)} className={`${sel} mt-1`}><option value="">Select…</option>{repos.filter((r) => r.id !== a).map((r) => <option key={r.id} value={r.id}>{r.full_name}</option>)}</select></label>
        <button onClick={go} disabled={!a || !b || busy} className={btnPrimary}>{busy ? 'Comparing…' : 'Compare'}</button>
      </Card>
      {err && <div role="alert" className="rounded-xl bg-danger-50 border border-danger-100 text-danger-600 text-sm px-4 py-2">{err}</div>}

      {res && (
        <>
          <Card className="bg-brand-900 border-brand-900 text-ivory-100 flex items-center gap-4">
            <Trophy className="w-8 h-8 text-sun-400 shrink-0" />
            <div><div className="font-extrabold">{res.winner} leads ({res.repo_a.composite_score} vs {res.repo_b.composite_score})</div><p className="text-sm text-ivory-300">{res.verdict}</p></div>
          </Card>

          <div className="grid lg:grid-cols-2 gap-5">
            {res.repo_a.categories.length > 0 && (
              <Card>
                <Title>Category overlap</Title>
                <Radar items={res.repo_a.categories} compare={res.repo_b.categories} />
                <div className="flex justify-center gap-5 text-[11px] mt-2">
                  <span><i className="inline-block w-3 h-3 rounded bg-brand-500 align-middle mr-1" />{res.repo_a.full_name}</span>
                  <span><i className="inline-block w-3 h-3 rounded bg-sun-400 align-middle mr-1" />{res.repo_b.full_name}</span>
                </div>
              </Card>
            )}
            <Card>
              <Title>Metrics</Title>
              <table className="w-full text-xs">
                <thead><tr className="text-left text-ink-mute"><th className="pb-1 font-medium">Dimension</th><th className="font-medium">A</th><th className="font-medium">B</th></tr></thead>
                <tbody>{res.metrics_table.map((r) => <tr key={r.dimension} className="border-t border-ivory-200"><td className="py-1.5 text-ink-soft">{r.dimension}</td><td className="font-semibold">{r.repo_a}</td><td className="font-semibold">{r.repo_b}</td></tr>)}</tbody>
              </table>
            </Card>
          </div>

          <div className="grid lg:grid-cols-2 gap-5">
            <Card>
              <Title>Capability gaps</Title>
              <ul className="space-y-2">
                {res.feature_gap_matrix.map((g) => (
                  <li key={g.capability} className="text-xs flex items-start gap-2">
                    <span className="flex gap-1 shrink-0 mt-0.5">{[g.repo_a_has, g.repo_b_has].map((v, i) => v ? <CheckCircle2 key={i} className="w-4 h-4 text-brand-500" /> : <XCircle key={i} className="w-4 h-4 text-ink-mute/50" />)}</span>
                    <span><b className="text-ink">{g.capability}</b><span className="text-ink-mute"> — {g.gap_note}</span></span>
                  </li>
                ))}
              </ul>
            </Card>
            <Card>
              <Title>What to adopt from B</Title>
              <ul className="space-y-2">{res.recommendations_for_repo_a.map((r) => <li key={r} className={cx('text-xs text-ink-soft flex gap-2')}><span className="text-sun-600">★</span>{r}</li>)}</ul>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
