import { useEffect, useRef, useState } from 'react';
import { Send, Sparkles, Trash2 } from 'lucide-react';
import type { ChatMessage } from '../types';
import { Badge, Card, CodeBlock, FileLink, Md, btnGhost, cx, inputCls } from '../components/ui';

interface Props {
  messages: ChatMessage[]; busy: boolean; suggestions: string[]; scopeOptions: string[];
  scope: string; setScope: (s: string) => void; liveAI: boolean;
  onSend: (q: string) => void; onClear: () => void; openFile: (f: string, l?: number) => void;
}

export default function ChatView({ messages, busy, suggestions, scopeOptions, scope, setScope, liveAI, onSend, onClear, openFile }: Props) {
  const [draft, setDraft] = useState('');
  const endRef = useRef<HTMLDivElement | null>(null);
  useEffect(() => { endRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' }); }, [messages.length, busy]);

  const send = (q: string) => { const t = q.trim(); if (!t || busy) return; setDraft(''); onSend(t); };

  return (
    <Card className="!p-0 flex flex-col h-[76vh] rm-fade overflow-hidden">
      <div className="flex flex-wrap items-center gap-2 px-4 py-3 border-b border-ivory-300 bg-ivory-50">
        <Sparkles className="w-4 h-4 text-brand-600" />
        <span className="text-sm font-bold text-brand-800">Ask your codebase</span>
        <Badge tone={liveAI ? 'sun' : 'neutral'}>{liveAI ? 'Live Gemini + RAG' : 'Local grounded engine'}</Badge>
        <select value={scope} onChange={(e) => setScope(e.target.value)} aria-label="Limit answers to a file" className="ml-auto max-w-[220px] text-xs rounded-lg border border-ivory-300 bg-white px-2 py-1.5">
          <option value="">Whole repository</option>
          {scopeOptions.map((p) => <option key={p} value={p}>{p}</option>)}
        </select>
        <button onClick={onClear} className={btnGhost} aria-label="Clear conversation"><Trash2 className="w-3 h-3" /> Clear</button>
      </div>

      <div className="flex-1 overflow-y-auto p-4 space-y-4 bg-ivory-100/50">
        {messages.length <= 1 && (
          <div className="flex flex-wrap gap-2">
            {suggestions.map((s) => (
              <button key={s} onClick={() => send(s)} className="text-xs text-left px-3 py-2 rounded-xl bg-white border border-ivory-300 hover:border-brand-400 hover:bg-brand-50 text-ink-soft transition">{s}</button>
            ))}
          </div>
        )}
        {messages.map((m) => (
          <div key={m.id} className={cx('flex', m.role === 'user' ? 'justify-end' : 'justify-start')}>
            <div className={cx('max-w-[88%] rounded-2xl px-4 py-3 text-sm leading-relaxed', m.role === 'user' ? 'bg-brand-600 text-white rounded-br-md' : 'bg-white border border-ivory-300 rounded-bl-md shadow-card text-ink-soft')}>
              {m.role === 'user' ? m.text : <Md text={m.text} />}
              {m.role === 'assistant' && m.citations.length > 0 && (
                <div className="mt-3 pt-2 border-t border-ivory-200 flex flex-wrap gap-x-3 gap-y-1 items-center">
                  <span className="text-[10px] font-bold uppercase text-ink-mute">Sources</span>
                  {m.citations.slice(0, 6).map((c, i) => <FileLink key={i} file={c.file} line={c.line} onOpen={openFile} />)}
                </div>
              )}
              {m.role === 'assistant' && m.snippets.slice(0, 2).map((s, i) => <CodeBlock key={i} className="mt-2" filename={`${s.file}:${s.line}`} code={s.code} />)}
              {m.role === 'assistant' && m.provenance && <div className="mt-2 text-[10px] text-ink-mute">{m.provenance}</div>}
            </div>
          </div>
        ))}
        {busy && <div className="text-xs text-ink-mute animate-pulse px-2" role="status">Reading the code…</div>}
        <div ref={endRef} />
      </div>

      <div className="p-3 border-t border-ivory-300 bg-white flex gap-2">
        <input value={draft} onChange={(e) => setDraft(e.target.value)} onKeyDown={(e) => e.key === 'Enter' && send(draft)} disabled={busy}
          placeholder="Ask anything: what should I fix first? how does login work?" className={inputCls} aria-label="Your question" />
        <button onClick={() => send(draft)} disabled={busy || !draft.trim()} aria-label="Send" className="px-4 rounded-xl bg-brand-600 hover:bg-brand-700 text-white disabled:opacity-50"><Send className="w-4 h-4" /></button>
      </div>
    </Card>
  );
}
