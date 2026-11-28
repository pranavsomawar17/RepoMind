import React, { useState } from 'react';
import { Check, Copy } from 'lucide-react';

export const cx = (...c: (string | false | null | undefined)[]) => c.filter(Boolean).join(' ');

export const scoreColor = (s: number) => (s >= 72 ? '#009B4D' : s >= 50 ? '#E6B800' : '#C8442F');
export const scoreTone = (s: number) => (s >= 72 ? 'good' : s >= 50 ? 'warn' : 'bad');

export const btnPrimary =
  'inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-brand-600 hover:bg-brand-700 text-white text-sm font-semibold transition disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-sun-400';
export const btnGhost =
  'inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-ivory-300 bg-white hover:bg-ivory-200 text-ink text-xs font-medium transition disabled:opacity-50';
export const btnSun =
  'inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-sun-400 hover:bg-sun-300 text-ink text-sm font-semibold transition disabled:opacity-50';
export const inputCls =
  'w-full px-3.5 py-2.5 rounded-xl bg-white border border-ivory-300 text-sm text-ink placeholder:text-ink-mute focus:outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20';

export function Card({ children, className = '', ...rest }: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div className={cx('rounded-2xl border shadow-card p-5', !/\bbg-/.test(className) && 'bg-white', !/\bborder-/.test(className) && 'border-ivory-300', className)} {...rest}>
      {children}
    </div>
  );
}

export function Title({ icon, children, aside }: { icon?: React.ReactNode; children: React.ReactNode; aside?: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between gap-3 mb-3">
      <h2 className="text-sm font-bold text-brand-800 flex items-center gap-2">
        {icon && <span className="text-brand-600">{icon}</span>}
        {children}
      </h2>
      {aside}
    </div>
  );
}

type Tone = 'good' | 'warn' | 'bad' | 'neutral' | 'sun';
const toneCls: Record<Tone, string> = {
  good: 'bg-brand-50 text-brand-700 border-brand-200',
  warn: 'bg-sun-100 text-sun-700 border-sun-300',
  bad: 'bg-danger-50 text-danger-600 border-danger-100',
  neutral: 'bg-ivory-200 text-ink-soft border-ivory-300',
  sun: 'bg-sun-400 text-ink border-sun-500',
};
export function Badge({ tone = 'neutral', children, className = '' }: { tone?: Tone; children: React.ReactNode; className?: string }) {
  return <span className={cx('inline-flex items-center px-2 py-0.5 rounded-full border text-[11px] font-semibold whitespace-nowrap', toneCls[tone], className)}>{children}</span>;
}

export const sevTone = (s: string): Tone => (s === 'high' ? 'bad' : s === 'medium' ? 'warn' : 'neutral');
export const prioTone = (p: string): Tone => (p === 'P0' ? 'bad' : p === 'P1' ? 'sun' : p === 'P2' ? 'warn' : 'neutral');

export function Empty({ children }: { children: React.ReactNode }) {
  return <div className="text-sm text-ink-mute py-6 text-center">{children}</div>;
}

/** Circular score gauge. */
export function ScoreRing({ score, size = 132, label, sub }: { score: number; size?: number; label?: string; sub?: string }) {
  const r = size / 2 - 10;
  const c = 2 * Math.PI * r;
  const col = scoreColor(score);
  return (
    <div className="relative shrink-0" style={{ width: size, height: size }}>
      <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} role="img" aria-label={`Score ${score} out of 100`}>
        <circle cx={size / 2} cy={size / 2} r={r} fill="none" stroke="#F3EBD6" strokeWidth="10" />
        <circle
          cx={size / 2} cy={size / 2} r={r} fill="none" stroke={col} strokeWidth="10" strokeLinecap="round"
          strokeDasharray={`${(score / 100) * c} ${c}`} transform={`rotate(-90 ${size / 2} ${size / 2})`}
          style={{ transition: 'stroke-dasharray .8s ease' }}
        />
      </svg>
      <div className="absolute inset-0 flex flex-col items-center justify-center">
        <div className="font-extrabold text-ink leading-none" style={{ fontSize: size * 0.3 }}>{score}</div>
        {label && <div className="text-[11px] font-bold mt-1" style={{ color: col }}>{label}</div>}
        {sub && <div className="text-[10px] text-ink-mute">{sub}</div>}
      </div>
    </div>
  );
}

/** Radar chart for category scores (optionally compares a second series). */
export function Radar({ items, compare, size = 260 }: { items: { name: string; score: number }[]; compare?: { name: string; score: number }[]; size?: number }) {
  const n = items.length;
  const cx0 = size / 2, cy0 = size / 2, R = size / 2 - 42;
  const pt = (i: number, v: number) => {
    const a = (Math.PI * 2 * i) / n - Math.PI / 2;
    return [cx0 + Math.cos(a) * R * (v / 100), cy0 + Math.sin(a) * R * (v / 100)] as const;
  };
  const poly = (arr: { score: number }[]) => arr.map((d, i) => pt(i, d.score).join(',')).join(' ');
  return (
    <svg viewBox={`0 0 ${size} ${size}`} className="w-full max-w-[300px] mx-auto" role="img" aria-label="Category scores radar chart">
      {[25, 50, 75, 100].map((g) => (
        <polygon key={g} points={items.map((_, i) => pt(i, g).join(',')).join(' ')} fill={g === 100 ? '#FDFBF5' : 'none'} stroke="#E8DDBF" strokeWidth="1" />
      ))}
      {items.map((_, i) => <line key={i} x1={cx0} y1={cy0} x2={pt(i, 100)[0]} y2={pt(i, 100)[1]} stroke="#F3EBD6" />)}
      {compare && <polygon points={poly(compare)} fill="#FFCC0033" stroke="#E6B800" strokeWidth="2" />}
      <polygon points={poly(items)} fill="#009B4D33" stroke="#009B4D" strokeWidth="2.5" strokeLinejoin="round" />
      {items.map((d, i) => {
        const [x, y] = pt(i, 100);
        const lx = cx0 + (x - cx0) * 1.2, ly = cy0 + (y - cy0) * 1.2;
        return (
          <g key={d.name}>
            <circle cx={pt(i, d.score)[0]} cy={pt(i, d.score)[1]} r="3.5" fill="#009B4D" />
            <text x={lx} y={ly} textAnchor="middle" dominantBaseline="middle" fontSize="10.5" fontWeight="600" fill="#3E5546">{d.name}</text>
            <text x={lx} y={ly + 12} textAnchor="middle" dominantBaseline="middle" fontSize="10" fill={scoreColor(d.score)} fontWeight="700">{d.score}</text>
          </g>
        );
      })}
    </svg>
  );
}

export function Bar({ value, max = 100, color }: { value: number; max?: number; color?: string }) {
  const pct = Math.max(0, Math.min(100, (value / max) * 100));
  return (
    <div className="w-full h-2 rounded-full bg-ivory-200 overflow-hidden">
      <div className="h-full rounded-full transition-all duration-700" style={{ width: `${pct}%`, background: color ?? scoreColor(value) }} />
    </div>
  );
}

const LANG_COLORS = ['#009B4D', '#FFCC00', '#0B3A21', '#58C48B', '#E6B800', '#6A7F70', '#93D8B5', '#B38F00'];
export function StackedBar({ items }: { items: { name: string; pct: number }[] }) {
  return (
    <div>
      <div className="flex h-3 rounded-full overflow-hidden bg-ivory-200">
        {items.slice(0, 8).map((l, i) => <div key={l.name} title={`${l.name} ${l.pct}%`} style={{ width: `${l.pct}%`, background: LANG_COLORS[i % LANG_COLORS.length] }} />)}
      </div>
      <div className="flex flex-wrap gap-x-4 gap-y-1 mt-2.5">
        {items.slice(0, 6).map((l, i) => (
          <span key={l.name} className="flex items-center gap-1.5 text-xs text-ink-soft">
            <i className="w-2.5 h-2.5 rounded-full" style={{ background: LANG_COLORS[i % LANG_COLORS.length] }} />{l.name} <b className="text-ink">{l.pct}%</b>
          </span>
        ))}
      </div>
    </div>
  );
}

export function Sparkline({ points, height = 56 }: { points: number[]; height?: number }) {
  if (points.length < 2) return <div className="text-xs text-ink-mute">Re-scan after making changes to start a trend line.</div>;
  const w = 240, min = Math.min(...points, 0), max = Math.max(...points, 100);
  const xy = points.map((p, i) => [(i / (points.length - 1)) * (w - 8) + 4, height - 6 - ((p - min) / (max - min || 1)) * (height - 12)] as const);
  const last = xy[xy.length - 1];
  return (
    <svg viewBox={`0 0 ${w} ${height}`} className="w-full" style={{ height }} role="img" aria-label="Health score trend">
      <polyline points={xy.map((p) => p.join(',')).join(' ')} fill="none" stroke="#009B4D" strokeWidth="2.5" strokeLinejoin="round" strokeLinecap="round" />
      <circle cx={last[0]} cy={last[1]} r="4.5" fill="#FFCC00" stroke="#009B4D" strokeWidth="2" />
    </svg>
  );
}

export function CodeBlock({ code, filename, className = '' }: { code: string; filename?: string; className?: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch { /* clipboard unavailable (non-HTTPS) */ }
  };
  return (
    <div className={cx('rounded-xl overflow-hidden border border-brand-900/20 bg-brand-950', className)}>
      <div className="flex items-center justify-between px-3 py-1.5 bg-brand-900 text-[11px]">
        <span className="font-mono text-ivory-300 truncate">{filename ?? 'snippet'}</span>
        <button onClick={copy} className="flex items-center gap-1 text-sun-300 hover:text-sun-200 font-semibold">
          {copied ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}{copied ? 'Copied' : 'Copy'}
        </button>
      </div>
      <pre className="p-3 text-[11.5px] leading-relaxed font-mono text-ivory-100 overflow-x-auto max-h-72">{code}</pre>
    </div>
  );
}

/** Inline `code` and **bold** only — safe for titles/labels (React escapes everything else). */
export function Inline({ text }: { text: string }) {
  return (
    <>
      {text.split(/(\*\*(?:[^*]|\*(?!\*))+\*\*|`[^`]+`)/g).map((p, i) =>
        p.startsWith('**') ? <strong key={i} className="font-semibold text-ink"><Inline text={p.slice(2, -2).replace(/`/g, '\u0060')} /></strong>
        : p.startsWith('`') ? <code key={i} className="px-1 py-0.5 rounded bg-ivory-200 font-mono text-[0.92em] text-brand-800">{p.slice(1, -1)}</code>
        : <React.Fragment key={i}>{p}</React.Fragment>)}
    </>
  );
}

/** Tiny markdown: inline formatting plus "- " bullets and numbered lines. */
export function Md({ text, className = '' }: { text: string; className?: string }) {
  return (
    <div className={cx('space-y-1.5', className)}>
      {text.split('\n').map((line, i) => {
        if (!line.trim()) return <div key={i} className="h-1" />;
        const b = line.match(/^\s*[-*]\s+(.*)$/);
        const n = line.match(/^\s*(\d+)\.\s+(.*)$/);
        if (b) return <div key={i} className="flex gap-2"><span className="text-brand-500">•</span><span><Inline text={b[1]} /></span></div>;
        if (n) return <div key={i} className="flex gap-2"><span className="text-brand-600 font-semibold">{n[1]}.</span><span><Inline text={n[2]} /></span></div>;
        return <div key={i}><Inline text={line} /></div>;
      })}
    </div>
  );
}

export function FileLink({ file, line, onOpen, note }: { file: string; line?: number; onOpen: (f: string, l?: number) => void; note?: string }) {
  return (
    <button onClick={() => onOpen(file, line)} className="group text-left font-mono text-[11.5px] text-brand-700 hover:text-brand-900 hover:underline decoration-sun-400 decoration-2 underline-offset-2 break-all" title="Open in Explorer">
      {file}{line ? `:${line}` : ''}{note && <span className="font-sans text-ink-mute no-underline"> — {note}</span>}
    </button>
  );
}

export const timeAgo = (iso: string) => {
  const s = (Date.now() - new Date(iso).getTime()) / 1000;
  if (s < 60) return 'just now';
  if (s < 3600) return `${Math.floor(s / 60)}m ago`;
  if (s < 86400) return `${Math.floor(s / 3600)}h ago`;
  return `${Math.floor(s / 86400)}d ago`;
};
