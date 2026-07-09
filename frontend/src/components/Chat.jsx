import { useEffect, useRef, useState } from 'react'

const SUGGESTIONS = [
  "It's really hot in here",
  'Open the windows',
  'Play some jazz',
  'How do I reset a window?',
  "What's my tire pressure?",
  'Find petrol pumps nearby',
]

const SpeechRecognition =
  window.SpeechRecognition || window.webkitSpeechRecognition || null

const TypingDots = () => (
  <span className="flex items-center gap-1 py-1">
    {[0, 1, 2].map((i) => (
      <span
        key={i}
        className="h-1.5 w-1.5 animate-bounce-dot rounded-full bg-accent"
        style={{ animationDelay: `${i * 0.15}s` }}
      />
    ))}
  </span>
)

export default function Chat({ messages, onSend, busy }) {
  const [input, setInput]       = useState('')
  const [listening, setListening] = useState(false)
  const [micError, setMicError]   = useState('')
  const bottomRef  = useRef(null)
  const recognitionRef = useRef(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, busy])

  const submit = (text) => {
    const message = (text ?? input).trim()
    if (!message || busy) return
    setInput('')
    onSend(message)
  }

  const toggleMic = () => {
    if (!SpeechRecognition) {
      setMicError('Speech recognition not supported. Use Chrome or Edge.')
      return
    }

    // Stop if already listening
    if (listening) {
      recognitionRef.current?.stop()
      return
    }

    setMicError('')
    const rec = new SpeechRecognition()
    rec.lang = 'en-IN'          // Indian English — works well for car commands
    rec.interimResults = false  // only fire on final result
    rec.maxAlternatives = 1

    rec.onstart  = () => setListening(true)
    rec.onend    = () => setListening(false)
    rec.onerror  = (e) => {
      setListening(false)
      if (e.error === 'not-allowed') setMicError('Microphone permission denied.')
      else if (e.error !== 'no-speech') setMicError(`Mic error: ${e.error}`)
    }
    rec.onresult = (e) => {
      const transcript = e.results[0][0].transcript.trim()
      if (transcript) submit(transcript)
    }

    recognitionRef.current = rec
    rec.start()
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex-1 space-y-3 overflow-y-auto p-4">
        {messages.length === 0 && (
          <div className="mt-10 text-center animate-fade-up sm:mt-16">
            <div className="mx-auto mb-4 flex h-16 w-16 items-center justify-center rounded-2xl bg-accent/10 text-4xl shadow-glow ring-1 ring-accent/25">
              🚗
            </div>
            <p className="font-display text-xl font-semibold text-slate-200">
              Ask your car anything
            </p>
            <p className="mt-1 text-xs text-slate-500">Type or tap the mic to speak.</p>
            <div className="mx-auto mt-5 flex max-w-md flex-wrap justify-center gap-2">
              {SUGGESTIONS.map((s, i) => (
                <button
                  key={s}
                  onClick={() => submit(s)}
                  style={{ animationDelay: `${0.1 + i * 0.06}s` }}
                  className="animate-fade-up rounded-full border border-edge bg-panel/80 px-3.5 py-1.5 text-xs text-slate-300 transition-all hover:-translate-y-0.5 hover:border-accent hover:text-accent hover:shadow-glow-sm"
                >
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}

        {messages.map((m, i) => (
          <div
            key={i}
            className={`flex items-end gap-2 ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}
          >
            {m.role !== 'user' && (
              <span className="mb-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-accent/15 text-sm ring-1 ring-accent/25">
                🤖
              </span>
            )}
            <div
              className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-2.5 text-sm shadow-card sm:max-w-[75%] ${
                m.role === 'user'
                  ? 'animate-slide-in-right rounded-br-md bg-accent font-medium text-surface'
                  : 'animate-slide-in-left rounded-bl-md border border-edge bg-panel/90 text-slate-200'
              }`}
            >
              {m.content}
            </div>
          </div>
        ))}

        {busy && (
          <div className="flex items-end gap-2 animate-fade-in">
            <span className="mb-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-accent/15 text-sm ring-1 ring-accent/25">
              🤖
            </span>
            <div className="flex items-center gap-2.5 rounded-2xl rounded-bl-md border border-edge bg-panel/90 px-4 py-2.5 text-sm text-slate-400 shadow-card">
              <TypingDots />
              Agents working…
            </div>
          </div>
        )}
        <div ref={bottomRef} />
      </div>

      {/* Listening indicator */}
      {listening && (
        <div className="flex animate-fade-in items-center justify-center gap-2 border-t border-edge bg-rose-500/10 py-2 text-xs text-rose-400">
          <span className="h-2 w-2 animate-ping rounded-full bg-rose-500" />
          Listening… speak your command
        </div>
      )}

      {/* Mic error banner */}
      {micError && (
        <div className="animate-fade-in border-t border-edge bg-rose-500/10 px-4 py-1.5 text-xs text-rose-400">
          {micError}
        </div>
      )}

      <form
        onSubmit={(e) => { e.preventDefault(); submit() }}
        className="glass flex gap-2 border-t border-edge p-3"
      >
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          placeholder="Tell your car what to do…"
          className="min-w-0 flex-1 rounded-xl border border-edge bg-panel/80 px-4 py-2.5 text-sm outline-none transition-all placeholder:text-slate-600 focus:border-accent focus:shadow-glow-sm"
        />

        {/* Mic button */}
        <button
          type="button"
          onClick={toggleMic}
          disabled={busy}
          title={listening ? 'Stop listening' : 'Speak a command'}
          className={`shrink-0 rounded-xl px-3 py-2.5 text-lg transition-all disabled:opacity-40 ${
            listening
              ? 'animate-pulse-ring bg-rose-500 text-white'
              : 'border border-edge bg-panel/80 text-slate-400 hover:scale-105 hover:border-accent hover:text-slate-200'
          }`}
        >
          🎤
        </button>

        <button
          type="submit"
          disabled={busy}
          className="shrink-0 rounded-xl bg-accent px-4 py-2.5 text-sm font-semibold text-surface transition-all hover:scale-105 hover:shadow-glow disabled:opacity-40 disabled:hover:scale-100 disabled:hover:shadow-none sm:px-5"
        >
          Send
        </button>
      </form>
    </div>
  )
}
