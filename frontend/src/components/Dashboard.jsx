import { useEffect, useState } from 'react'

const Tile = ({ label, value, icon, accent, delay = 0 }) => (
  <div
    className="lift animate-fade-up rounded-xl border border-edge bg-panel/80 p-3"
    style={{ animationDelay: `${delay}s` }}
  >
    <div className="flex items-center gap-1.5 text-[11px] uppercase tracking-wider text-slate-500">
      {icon && <span className="text-xs">{icon}</span>}
      {label}
    </div>
    <div className={`mt-1 truncate font-display text-lg font-semibold transition-colors duration-300 ${accent ? 'text-accent' : 'text-slate-100'}`}>
      {value}
    </div>
  </div>
)

// Semicircular instrument gauge with an ignition sweep on mount.
// Arc geometry: radius 40, semicircle length = PI * 40.
const ARC_LEN = Math.PI * 40

const ArcGauge = ({ label, percent, delay = 0 }) => {
  const [swept, setSwept] = useState(false)
  useEffect(() => {
    const t = setTimeout(() => setSwept(true), 200 + delay * 1000)
    return () => clearTimeout(t)
  }, [delay])

  const shown = swept ? percent : 0
  const low = percent <= 20
  return (
    <div
      className="lift animate-fade-up flex flex-col items-center rounded-xl border border-edge bg-panel/80 px-2 pb-2 pt-3"
      style={{ animationDelay: `${delay}s` }}
    >
      <svg viewBox="0 0 100 58" className="w-full max-w-[130px]">
        {/* track */}
        <path
          d="M 10 52 A 40 40 0 0 1 90 52"
          fill="none"
          stroke="#242a36"
          strokeWidth="7"
          strokeLinecap="round"
        />
        {/* value arc — ignition sweep via CSS transition */}
        <path
          className="gauge-arc"
          d="M 10 52 A 40 40 0 0 1 90 52"
          fill="none"
          stroke={low ? '#f45b5b' : '#f5a524'}
          strokeWidth="7"
          strokeLinecap="round"
          strokeDasharray={ARC_LEN}
          strokeDashoffset={ARC_LEN * (1 - shown / 100)}
          style={low ? undefined : { filter: 'drop-shadow(0 0 4px rgba(245,165,36,0.45))' }}
        />
        {/* tick marks at 0 / 50 / 100 */}
        <line x1="10" y1="55" x2="10" y2="58" stroke="#39424f" strokeWidth="1.5" />
        <line x1="50" y1="9" x2="50" y2="12" stroke="#39424f" strokeWidth="1.5" />
        <line x1="90" y1="55" x2="90" y2="58" stroke="#39424f" strokeWidth="1.5" />
        <text
          x="50"
          y="48"
          textAnchor="middle"
          fill={low ? '#f45b5b' : '#e2e8f0'}
          style={{ font: '600 17px "Chakra Petch", sans-serif' }}
        >
          {percent}
        </text>
      </svg>
      <div className="mt-0.5 text-[11px] uppercase tracking-wider text-slate-500">{label} %</div>
    </div>
  )
}

const SkeletonDashboard = () => (
  <div className="flex h-full flex-col gap-3 p-4">
    <div className="shimmer h-4 w-40 rounded" />
    <div className="grid grid-cols-2 gap-3">
      {Array.from({ length: 6 }).map((_, i) => (
        <div key={i} className="shimmer h-16 rounded-xl" />
      ))}
    </div>
    <div className="grid grid-cols-2 gap-3">
      <div className="shimmer h-24 rounded-xl" />
      <div className="shimmer h-24 rounded-xl" />
    </div>
    <p className="mt-2 text-center text-xs text-slate-600">Connecting to vehicle…</p>
  </div>
)

export default function Dashboard({ state, onSimulate }) {
  if (!state || !state.windows) {
    return <SkeletonDashboard />
  }
  const env = state.environment || {}
  const music = state.music || {}
  const openWindows = Object.entries(state.windows).filter(([, v]) => v > 0)

  return (
    <div className="flex h-full flex-col gap-3 overflow-y-auto p-4">
      <h2 className="font-display text-sm font-semibold uppercase tracking-widest text-slate-400">
        Vehicle Dashboard
      </h2>

      {/* Instrument cluster */}
      <div className="grid grid-cols-2 gap-3">
        <ArcGauge label="Fuel" percent={state.fuel_percent} delay={0.05} />
        <ArcGauge label="Battery" percent={state.battery_percent} delay={0.15} />
      </div>

      <div className="grid grid-cols-2 gap-3">
        <Tile icon="❄" label="AC" value={state.ac_on ? `ON · ${state.cabin_temperature}°C` : 'OFF'} accent={state.ac_on} delay={0.2} />
        <Tile icon="🌀" label="Fan" value={`${state.fan_speed}/5`} delay={0.25} />
        <Tile
          icon="🪟"
          label="Windows"
          value={openWindows.length ? `${openWindows.length} open` : 'All closed'}
          accent={openWindows.length > 0}
          delay={0.3}
        />
        <Tile icon="☀" label="Sunroof" value={state.sunroof} accent={state.sunroof !== 'closed'} delay={0.35} />
        <Tile icon="🔒" label="Doors" value={state.doors_locked ? 'Locked' : 'Unlocked'} delay={0.4} />
        <Tile icon="⚡" label="Speed" value={`${state.speed_kmh} km/h`} delay={0.45} />
      </div>

      <Tile
        icon="🎵"
        label="Music"
        value={music.status === 'playing' ? `▶ ${music.track}` : music.status}
        accent={music.status === 'playing'}
        delay={0.5}
      />

      <div className="lift animate-fade-up rounded-xl border border-edge bg-panel/80 p-3" style={{ animationDelay: '0.55s' }}>
        <div className="text-[11px] uppercase tracking-wider text-slate-500">
          Environment (simulator)
        </div>
        <div className="mt-1 font-display text-lg font-semibold">
          {env.weather === 'rain' ? '🌧' : env.weather === 'snow' ? '🌨' : '☀'} {env.weather} · {env.outside_temp_c}°C
        </div>
        <div className="mt-2 flex flex-wrap gap-2">
          {['clear', 'rain', 'snow'].map((w) => (
            <button
              key={w}
              onClick={() => onSimulate({ environment: { ...env, weather: w } })}
              className={`rounded-lg px-2.5 py-1 text-xs transition-all ${
                env.weather === w
                  ? 'bg-accent font-medium text-surface shadow-glow-sm'
                  : 'bg-edge text-slate-300 hover:scale-105 hover:bg-edge-lit'
              }`}
            >
              {w}
            </button>
          ))}
          <button
            onClick={() => onSimulate({ environment: { ...env, outside_temp_c: env.outside_temp_c >= 30 ? 5 : 35 } })}
            className="rounded-lg bg-edge px-2.5 py-1 text-xs text-slate-300 transition-all hover:scale-105 hover:bg-edge-lit"
          >
            toggle hot/cold
          </button>
        </div>
        <p className="mt-2 text-[11px] leading-relaxed text-slate-500">
          Change the weather, then ask to open the windows — the Safety Agent will react.
        </p>

        <div className="mt-3">
          <div className="mb-2 text-[11px] uppercase tracking-wider text-slate-500">Speed</div>
          <div className="flex flex-wrap gap-2">
            {[0, 60, 130].map((s) => (
              <button
                key={s}
                onClick={() => onSimulate({ speed_kmh: s })}
                className={`rounded-lg px-2.5 py-1 text-xs transition-all ${
                  state.speed_kmh === s
                    ? 'bg-accent font-medium text-surface shadow-glow-sm'
                    : 'bg-edge text-slate-300 hover:scale-105 hover:bg-edge-lit'
                }`}
              >
                {s} km/h
              </button>
            ))}
          </div>
          <p className="mt-2 text-[11px] leading-relaxed text-slate-500">
            Set to 130 km/h, then ask to open the sunroof — Safety Agent will block it.
          </p>
        </div>
      </div>
    </div>
  )
}
