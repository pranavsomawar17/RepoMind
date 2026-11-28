import { RefreshCw, Trash2 } from 'lucide-react';
import type { RepoSummary } from '../types';
import { Badge, Card, Empty, ScoreRing, btnGhost, timeAgo } from '../components/ui';

interface Props { repos: RepoSummary[]; activeId?: string; onOpen: (id: string) => void; onDelete: (id: string) => void; onRescan: (r: RepoSummary) => void }

export default function HistoryView({ repos, activeId, onOpen, onDelete, onRescan }: Props) {
  if (repos.length === 0) return <Card><Empty>No analyses yet — import a repository to get started.</Empty></Card>;
  return (
    <div className="grid md:grid-cols-2 xl:grid-cols-3 gap-4 rm-fade">
      {repos.map((r) => (
        <Card key={r.id} className={r.id === activeId ? 'ring-2 ring-sun-400' : ''}>
          <div className="flex items-center gap-3">
            <ScoreRing score={r.health_score ?? r.quality_score} size={64} />
            <div className="min-w-0">
              <div className="font-mono text-sm font-bold truncate" title={r.full_name}>{r.full_name}</div>
              <div className="text-[11px] text-ink-mute">{timeAgo(r.analyzed_at)} · {r.chat_turns} chat turns</div>
            </div>
          </div>
          <div className="flex flex-wrap gap-1.5 my-3">
            <Badge tone="good">{r.primary_language}</Badge><Badge>{r.files_indexed} files</Badge><Badge>{r.total_lines.toLocaleString()} LOC</Badge>
            {r.health_score == null && <Badge tone="warn">re-scan for insights</Badge>}
          </div>
          <div className="flex gap-2">
            <button onClick={() => onOpen(r.id)} className="flex-1 px-3 py-1.5 rounded-lg bg-brand-600 hover:bg-brand-700 text-white text-xs font-semibold">Open</button>
            <button onClick={() => onRescan(r)} className={btnGhost} aria-label={`Re-scan ${r.full_name}`}><RefreshCw className="w-3 h-3" /> Re-scan</button>
            <button onClick={() => onDelete(r.id)} className={btnGhost} aria-label={`Delete ${r.full_name}`}><Trash2 className="w-3 h-3" /></button>
          </div>
        </Card>
      ))}
    </div>
  );
}
