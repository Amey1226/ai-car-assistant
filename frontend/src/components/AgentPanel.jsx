const Section = ({ title, children, delay = 0 }) => (
  <div
    className="lift animate-fade-up rounded-xl border border-edge bg-panel/80 p-3"
    style={{ animationDelay: `${delay}s` }}
  >
    <div className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-500">
      {title}
    </div>
    {children}
  </div>
)

const Pill = ({ children, tone = 'default' }) => {
  const tones = {
    default: 'bg-edge text-slate-300',
    accent: 'bg-accent/15 text-accent ring-1 ring-accent/20',
    good: 'bg-emerald-500/20 text-emerald-300 ring-1 ring-emerald-400/20',
    warn: 'bg-amber-500/20 text-amber-300 ring-1 ring-amber-400/20',
    bad: 'bg-rose-500/20 text-rose-300 ring-1 ring-rose-400/20',
  }
  return (
    <span className={`inline-block rounded-full px-2 py-0.5 text-xs transition-colors ${tones[tone]}`}>
      {children}
    </span>
  )
}

export default function AgentPanel({ explain }) {
  if (!explain) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-3 p-6 text-center animate-fade-up">
        <span className="flex h-14 w-14 items-center justify-center rounded-2xl bg-accent/10 text-3xl ring-1 ring-accent/20">
          🧠
        </span>
        <p className="text-sm font-medium text-slate-400">Agent insights appear here</p>
        <p className="max-w-[240px] text-xs leading-relaxed text-slate-600">
          Send a message to see how the agents think — intent, memories, retrieval,
          reasoning, safety checks, and tool calls.
        </p>
      </div>
    )
  }

  const verdictTone =
    explain.safety?.verdict === 'allow' ? 'good'
    : explain.safety?.verdict === 'confirm' ? 'warn'
    : explain.safety?.verdict === 'block' ? 'bad' : 'default'

  return (
    <div className="flex h-full flex-col gap-3 overflow-y-auto p-4">
      <h2 className="font-display text-sm font-semibold uppercase tracking-widest text-slate-400">
        Explainability
      </h2>

      <Section title="Understanding" delay={0.05}>
        <div className="flex flex-wrap gap-1.5">
          <Pill tone="accent">intent: {explain.intent}</Pill>
          <Pill>via {explain.intent_method}</Pill>
          <Pill>mood: {explain.sentiment}</Pill>
          <Pill tone="accent">→ {explain.selected_agent}</Pill>
        </div>
      </Section>

      <Section title={`Retrieved memories (${explain.memories?.length || 0})`} delay={0.1}>
        {explain.memories?.length ? (
          <ul className="space-y-1 text-xs text-slate-300">
            {explain.memories.map((m, i) => (
              <li key={i}>
                <Pill>{m.kind}</Pill> {m.text}{' '}
                <span className="text-slate-500">({m.relevance})</span>
              </li>
            ))}
          </ul>
        ) : <p className="text-xs text-slate-500">none relevant</p>}
      </Section>

      <Section title={`Retrieved documents (${explain.documents?.length || 0})`} delay={0.15}>
        {explain.documents?.length ? (
          <ul className="space-y-2 text-xs text-slate-300">
            {explain.documents.map((d, i) => (
              <li key={i} className="rounded-lg bg-surface/70 p-2 transition-colors hover:bg-surface">
                <div className="mb-1 flex flex-wrap gap-1.5">
                  <Pill tone="accent">{d.source}</Pill>
                  <Pill>RRF {d.rrf_score}</Pill>
                  {Object.entries(d.found_by || {}).map(([r, rank]) => (
                    <Pill key={r}>{r} #{rank}</Pill>
                  ))}
                </div>
                <p className="text-slate-400">{d.preview}…</p>
              </li>
            ))}
          </ul>
        ) : <p className="text-xs text-slate-500">no retrieval this turn</p>}
        {explain.rewritten_query && explain.rewritten_query !== null && (
          <p className="mt-1.5 text-xs text-slate-500">query: “{explain.rewritten_query}”</p>
        )}
      </Section>

      <Section title="Reasoning" delay={0.2}>
        <p className="text-xs leading-relaxed text-slate-300">{explain.reasoning || '—'}</p>
        {explain.plan?.length > 0 && (
          <ul className="mt-2 space-y-1 font-mono text-[11px] text-accent">
            {explain.plan.map((p, i) => (
              <li key={i} className="rounded bg-surface/60 px-2 py-1">
                {p.tool}({JSON.stringify(p.args)})
              </li>
            ))}
          </ul>
        )}
      </Section>

      {explain.safety && (
        <Section title="Safety review" delay={0.25}>
          <Pill tone={verdictTone}>{explain.safety.verdict}</Pill>
          <p className="mt-1 text-xs leading-relaxed text-slate-400">{explain.safety.reason}</p>
        </Section>
      )}

      <Section title={`Tool calls (${explain.tool_results?.length || 0})`} delay={0.3}>
        {explain.tool_results?.length ? (
          <ul className="space-y-1.5 text-xs">
            {explain.tool_results.map((t, i) => (
              <li key={i} className="rounded-lg bg-surface/70 p-2 transition-colors hover:bg-surface">
                <Pill tone={t.result?.success ? 'good' : 'bad'}>{t.tool}</Pill>
                <span className="ml-1.5 text-slate-400">{t.result?.message}</span>
              </li>
            ))}
          </ul>
        ) : <p className="text-xs text-slate-500">no tools executed</p>}
      </Section>

      {explain.learned?.length > 0 && (
        <Section title="Learned this turn" delay={0.35}>
          <div className="flex flex-wrap gap-1.5">
            {explain.learned.map((l, i) => <Pill key={i} tone="good">{l}</Pill>)}
          </div>
        </Section>
      )}

      <Section title="Agent trace" delay={0.4}>
        <ol className="space-y-1 text-[11px] text-slate-400">
          {explain.trace?.map((t, i) => (
            <li key={i} className="flex items-baseline gap-1.5">
              <span className="h-1 w-1 shrink-0 translate-y-[-2px] rounded-full bg-accent/60" />
              <span><span className="text-accent">{t.agent}</span> · {t.action}</span>
            </li>
          ))}
        </ol>
      </Section>
    </div>
  )
}
