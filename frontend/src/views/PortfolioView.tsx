import { HelpCircle, Lightbulb, Quote } from 'lucide-react';
import type { RepoAnalysis } from '../types';
import { Badge, Bar, Card, CodeBlock, ScoreRing, Title } from '../components/ui';

export default function PortfolioView({ repo }: { repo: RepoAnalysis }) {
  const a = repo.resume_audit;
  return (
    <div className="space-y-5 rm-fade">
      <div className="grid lg:grid-cols-3 gap-5">
        <Card className="flex flex-col items-center text-center gap-2">
          <Title>Portfolio readiness</Title>
          <ScoreRing score={a.overall_score} size={140} label={a.tier} />
          <p className="text-xs text-ink-soft">{a.practical_usability}</p>
        </Card>
        <Card className="lg:col-span-2 space-y-3">
          <Title>Scored dimensions</Title>
          {a.dimensions.map((d) => (
            <div key={d.name}>
              <div className="flex justify-between text-xs mb-1"><b className="text-ink">{d.name}</b><b>{d.score}</b></div>
              <Bar value={d.score} /><div className="text-[11px] text-ink-mute mt-1">{d.verdict}</div>
            </div>
          ))}
        </Card>
      </div>

      <div className="grid lg:grid-cols-2 gap-5">
        <Card>
          <Title icon={<Quote className="w-4 h-4" />}>Resume bullets grounded in your code</Title>
          <div className="space-y-2.5">
            {a.resume_bullets.map((b, i) => <CodeBlock key={i} filename={`bullet ${i + 1}`} code={`• ${b}`} />)}
          </div>
        </Card>
        <Card>
          <Title icon={<Lightbulb className="w-4 h-4" />}>Quick wins</Title>
          <ul className="space-y-2">{a.quick_wins.map((w) => <li key={w} className="text-xs text-ink-soft flex gap-2"><span className="text-sun-600">★</span>{w}</li>)}</ul>
        </Card>
      </div>

      <Card>
        <Title icon={<HelpCircle className="w-4 h-4" />}>Interview questions this repo invites</Title>
        <div className="grid md:grid-cols-2 gap-3">
          {repo.interview_questions.map((q, i) => (
            <div key={i} className="rounded-xl bg-ivory-50 border border-ivory-300 p-3 space-y-1.5">
              <Badge tone="sun">{q.topic}</Badge>
              <div className="text-sm font-semibold text-ink">{q.question}</div>
              <div className="text-xs text-ink-soft"><b className="text-brand-700">Tip: </b>{q.tip}</div>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
