import { useCallback, useEffect, useState } from 'react'
import { api } from './api'
import AgentPanel from './components/AgentPanel'
import Chat from './components/Chat'
import Dashboard from './components/Dashboard'
import MapPanel from './components/MapPanel'

const SESSION_ID = `session_${Date.now()}`

const MOBILE_TABS = [
  { id: 'dashboard', label: 'Dashboard', icon: '🚘' },
  { id: 'chat', label: 'Chat', icon: '💬' },
  { id: 'agents', label: 'Insights', icon: '🧠' },
]

export default function App() {
  const [messages, setMessages] = useState([])
  const [vehicleState, setVehicleState] = useState(null)
  const [explain, setExplain] = useState(null)
  const [busy, setBusy] = useState(false)
  const [online, setOnline] = useState(true)
  const [mapData, setMapData] = useState(null)
  const [showMap, setShowMap] = useState(false)
  const [userLocation, setUserLocation] = useState(null)   // { lat, lng }
  const [locationStatus, setLocationStatus] = useState('pending') // pending | granted | denied
  const [mobileTab, setMobileTab] = useState('chat')
  const [isDesktop, setIsDesktop] = useState(
    () => window.matchMedia('(min-width: 1024px)').matches
  )

  // Track viewport so each panel is mounted exactly once (Leaflet dislikes duplicates)
  useEffect(() => {
    const mq = window.matchMedia('(min-width: 1024px)')
    const onChange = (e) => setIsDesktop(e.matches)
    mq.addEventListener('change', onChange)
    return () => mq.removeEventListener('change', onChange)
  }, [])

  // Request high-accuracy GPS once on mount; keep watching for updates
  useEffect(() => {
    if (!navigator.geolocation) { setLocationStatus('denied'); return }

    const onSuccess = (pos) => {
      const loc = { lat: pos.coords.latitude, lng: pos.coords.longitude }
      setUserLocation(loc)
      setLocationStatus('granted')
    }
    const onError = () => setLocationStatus('denied')
    const opts = { enableHighAccuracy: true, timeout: 15000, maximumAge: 0 }

    // One-shot first reading so there's no delay on first message
    navigator.geolocation.getCurrentPosition(onSuccess, onError, opts)
    // Then keep watching so location stays fresh
    const watchId = navigator.geolocation.watchPosition(onSuccess, onError, opts)
    return () => navigator.geolocation.clearWatch(watchId)
  }, [])

  const refreshVehicle = useCallback(async () => {
    try {
      const data = await api.vehicleStatus()
      setVehicleState(data.vehicle_state)
      setOnline(true)
    } catch {
      setOnline(false)
    }
  }, [])

  useEffect(() => {
    refreshVehicle()
    const timer = setInterval(refreshVehicle, 3000)
    return () => clearInterval(timer)
  }, [refreshVehicle])

  const sendMessage = async (text) => {
    setMessages((m) => [...m, { role: 'user', content: text }])
    setBusy(true)
    try {
      const data = await api.chat(text, SESSION_ID, userLocation)
      setMessages((m) => [...m, { role: 'assistant', content: data.response }])
      setExplain(data.explain)
      setVehicleState(data.vehicle_state)

      // Show map if any tool result contains places
      const placesResult = (data.explain?.tool_results ?? [])
        .find((r) => Array.isArray(r.result?.places) && r.result.places.length > 0)
      if (placesResult) {
        setMapData({
          places: placesResult.result.places,
          center: placesResult.result.center,
        })
        setShowMap(true)
      }
    } catch (err) {
      setMessages((m) => [
        ...m,
        { role: 'assistant', content: `⚠ Backend error: ${err.message}` },
      ])
    } finally {
      setBusy(false)
    }
  }

  const simulate = async (updates) => {
    try {
      const data = await api.vehicleAction(updates)
      setVehicleState(data.vehicle_state)
    } catch { /* surfaced by the offline banner */ }
  }

  const handleNavigate = (placeName) => {
    setShowMap(false)
    sendMessage(`navigate to ${placeName}`)
  }

  const rightPanel = showMap && mapData ? (
    <MapPanel
      places={mapData.places}
      center={mapData.center}
      onNavigate={handleNavigate}
      onClose={() => setShowMap(false)}
    />
  ) : (
    <AgentPanel explain={explain} />
  )

  return (
    <div className="flex h-screen flex-col">
      <div className="cockpit-bg" aria-hidden="true" />

      <header className="glass z-10 flex shrink-0 items-center justify-between gap-3 border-b border-edge px-4 py-3 sm:px-5 animate-fade-in">
        <div className="flex min-w-0 items-center gap-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-accent/15 text-xl shadow-glow-sm ring-1 ring-accent/30">
            🚗
          </span>
          <div className="min-w-0">
            <h1 className="truncate font-display text-base font-bold uppercase tracking-wide text-slate-100 sm:text-lg">
              AI Car Assistant
            </h1>
            <p className="hidden truncate text-[11px] text-slate-500 md:block">
              LangGraph · Ollama SLM · Hybrid RAG · Long-term memory
            </p>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-2">
          {/* Location status pill */}
          <span className={`hidden items-center gap-1.5 rounded-full px-2.5 py-1 text-xs transition-colors sm:flex ${
            locationStatus === 'granted'
              ? 'bg-accent/15 text-accent ring-1 ring-accent/25'
              : locationStatus === 'denied'
              ? 'bg-slate-700/40 text-slate-500'
              : 'bg-slate-700/40 text-slate-500 animate-pulse'
          }`}>
            {locationStatus === 'granted' ? '📍 Location on'
              : locationStatus === 'denied' ? '📍 Location off'
              : '📍 Locating…'}
          </span>

          {/* Map toggle — only when places data exists */}
          {mapData && (
            <button
              onClick={() => { setShowMap((v) => !v); setMobileTab('agents') }}
              className={`animate-pop-in rounded-full px-2.5 py-1 text-xs transition-all ${
                showMap
                  ? 'bg-accent/20 text-accent ring-1 ring-accent/30'
                  : 'bg-slate-700/40 text-slate-400 hover:bg-slate-700/60 hover:text-slate-200'
              }`}
            >
              🗺 {showMap ? 'Viewing map' : 'Show map'}
            </button>
          )}

          <span className={`flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs transition-colors ${
            online
              ? 'bg-emerald-500/15 text-emerald-300 ring-1 ring-emerald-400/25'
              : 'bg-rose-500/15 text-rose-300 ring-1 ring-rose-400/25'
          }`}>
            <span className={`h-1.5 w-1.5 rounded-full ${online ? 'bg-emerald-400 animate-pulse' : 'bg-rose-400'}`} />
            <span className="hidden sm:inline">{online ? 'backend online' : 'backend offline'}</span>
            <span className="sm:hidden">{online ? 'online' : 'offline'}</span>
          </span>
        </div>
      </header>

      {isDesktop ? (
        /* Desktop: three columns */
        <main className="grid min-h-0 flex-1 grid-cols-[minmax(260px,320px)_1fr_minmax(320px,380px)]">
          <aside className="glass min-h-0 border-r border-edge animate-slide-in-left">
            <Dashboard state={vehicleState} onSimulate={simulate} />
          </aside>
          <section className="min-h-0">
            <Chat messages={messages} onSend={sendMessage} busy={busy} />
          </section>
          <aside className="glass min-h-0 border-l border-edge animate-slide-in-right">
            {rightPanel}
          </aside>
        </main>
      ) : (
        /* Mobile / tablet: tabbed panels */
        <main className="min-h-0 flex-1 animate-fade-in" key={mobileTab}>
          {mobileTab === 'dashboard' && <Dashboard state={vehicleState} onSimulate={simulate} />}
          {mobileTab === 'chat' && <Chat messages={messages} onSend={sendMessage} busy={busy} />}
          {mobileTab === 'agents' && rightPanel}
        </main>
      )}

      {/* Mobile tab bar */}
      {!isDesktop && (
      <nav className="glass z-10 flex shrink-0 border-t border-edge">
        {MOBILE_TABS.map((tab) => (
          <button
            key={tab.id}
            onClick={() => setMobileTab(tab.id)}
            className={`relative flex flex-1 flex-col items-center gap-0.5 py-2 text-[11px] transition-colors ${
              mobileTab === tab.id ? 'text-accent' : 'text-slate-500 hover:text-slate-300'
            }`}
          >
            {mobileTab === tab.id && (
              <span className="absolute inset-x-6 top-0 h-0.5 rounded-full bg-accent" />
            )}
            <span className="text-lg">{tab.icon}</span>
            {tab.label}
            {tab.id === 'chat' && busy && (
              <span className="absolute right-1/4 top-1.5 h-2 w-2 animate-ping rounded-full bg-accent" />
            )}
          </button>
        ))}
      </nav>
      )}
    </div>
  )
}
