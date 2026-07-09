import L from 'leaflet'
import 'leaflet/dist/leaflet.css'
import { useEffect, useState } from 'react'
import { MapContainer, Marker, Popup, TileLayer, useMap } from 'react-leaflet'

// Fix Leaflet's broken default icon paths in Vite bundler
delete L.Icon.Default.prototype._getIconUrl
L.Icon.Default.mergeOptions({
  iconUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon.png',
  iconRetinaUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-icon-2x.png',
  shadowUrl: 'https://unpkg.com/leaflet@1.9.4/dist/images/marker-shadow.png',
})

// Blue pulsing dot for current location
const YOU_ICON = L.divIcon({
  html: `<div style="
    width:14px;height:14px;
    background:#3b82f6;
    border:2px solid #fff;
    border-radius:50%;
    box-shadow:0 0 0 4px rgba(59,130,246,0.25);
  "></div>`,
  className: '',
  iconSize: [14, 14],
  iconAnchor: [7, 7],
})

// Numbered pin for each place
const placeIcon = (n) =>
  L.divIcon({
    html: `<div style="
      width:26px;height:26px;
      background:#f59e0b;
      color:#1c1c1c;
      font-size:12px;font-weight:bold;
      border:2px solid #fff;
      border-radius:50%;
      display:flex;align-items:center;justify-content:center;
      box-shadow:0 2px 6px rgba(0,0,0,0.5);
    ">${n}</div>`,
    className: '',
    iconSize: [26, 26],
    iconAnchor: [13, 13],
    popupAnchor: [0, -14],
  })

// Imperatively pan the map when center changes (needed after initial render)
function PanTo({ center }) {
  const map = useMap()
  useEffect(() => {
    map.setView([center.lat, center.lng], 14)
  }, [center, map])
  return null
}

export default function MapPanel({ places, center, onNavigate, onClose }) {
  const [ready, setReady] = useState(false)

  // Leaflet needs the container to be visible before it can size itself
  useEffect(() => { setReady(true) }, [])

  return (
    <div className="flex h-full flex-col animate-fade-in">
      {/* Header */}
      <div className="glass flex shrink-0 items-center justify-between border-b border-edge px-4 py-2.5">
        <span className="flex items-center gap-1.5 text-sm font-semibold text-slate-200">
          <span className="flex h-6 w-6 items-center justify-center rounded-lg bg-amber-500/20 text-xs ring-1 ring-amber-400/25">📍</span>
          {places.length} place{places.length !== 1 ? 's' : ''} nearby
        </span>
        <button
          onClick={onClose}
          className="rounded-full px-2 py-1 text-xs text-slate-500 transition-all hover:bg-white/5 hover:text-slate-300"
        >
          ✕ Back to agents
        </button>
      </div>

      {/* Map */}
      <div className="flex-1 min-h-0">
        {ready && (
          <MapContainer
            center={[center.lat, center.lng]}
            zoom={14}
            style={{ height: '100%', width: '100%' }}
            zoomControl={true}
          >
            {/* Dark tile layer — free, no API key */}
            <TileLayer
              url="https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png"
              attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> &copy; <a href="https://carto.com/attributions">CARTO</a>'
              subdomains="abcd"
              maxZoom={20}
            />

            <PanTo center={center} />

            {/* Current location dot */}
            <Marker position={[center.lat, center.lng]} icon={YOU_ICON}>
              <Popup>📍 Your location</Popup>
            </Marker>

            {/* Place pins */}
            {places.map((place, i) => (
              <Marker
                key={i}
                position={[place.lat, place.lng]}
                icon={placeIcon(i + 1)}
              >
                <Popup minWidth={180}>
                  <div style={{ fontFamily: 'sans-serif', fontSize: 13 }}>
                    <p style={{ fontWeight: 'bold', marginBottom: 4 }}>{place.name}</p>
                    {place.address && (
                      <p style={{ color: '#666', fontSize: 11, marginBottom: 4 }}>{place.address}</p>
                    )}
                    <div style={{ display: 'flex', gap: 8, fontSize: 11, marginBottom: 8 }}>
                      {place.rating != null && (
                        <span style={{ color: '#b45309' }}>★ {place.rating}</span>
                      )}
                      {place.open_now != null && (
                        <span style={{ color: place.open_now ? '#16a34a' : '#dc2626' }}>
                          {place.open_now ? 'Open' : 'Closed'}
                        </span>
                      )}
                      <span style={{ color: '#555' }}>{place.distance_km} km</span>
                    </div>
                    <button
                      onClick={() => onNavigate(place.name)}
                      style={{
                        width: '100%', padding: '5px 8px',
                        background: '#f5a524', color: '#0a0c10', fontWeight: 600,
                        border: 'none', borderRadius: 4,
                        cursor: 'pointer', fontSize: 12,
                      }}
                    >
                      Navigate here →
                    </button>
                  </div>
                </Popup>
              </Marker>
            ))}
          </MapContainer>
        )}
      </div>

      {/* Scrollable list */}
      <div className="shrink-0 overflow-y-auto border-t border-edge" style={{ maxHeight: 200 }}>
        {places.map((p, i) => (
          <button
            key={i}
            onClick={() => onNavigate(p.name)}
            style={{ animationDelay: `${i * 0.05}s` }}
            className="animate-fade-up flex w-full items-center justify-between border-b border-edge px-4 py-2.5 text-left transition-colors hover:bg-white/5"
          >
            <div className="flex items-center gap-2.5 min-w-0">
              <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-gradient-to-br from-amber-300 to-amber-500 text-xs font-bold text-slate-900 shadow">
                {i + 1}
              </span>
              <div className="min-w-0">
                <p className="truncate text-sm text-slate-200">{p.name}</p>
                {p.address && (
                  <p className="truncate text-xs text-slate-500">{p.address}</p>
                )}
              </div>
            </div>
            <div className="ml-2 flex shrink-0 items-center gap-2 text-xs">
              {p.rating != null && <span className="text-yellow-400">★{p.rating}</span>}
              <span className="text-slate-400">{p.distance_km} km</span>
            </div>
          </button>
        ))}
      </div>
    </div>
  )
}
