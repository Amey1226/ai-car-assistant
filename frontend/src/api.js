const BASE = 'http://localhost:8000'

async function request(path, options = {}) {
  const res = await fetch(`${BASE}${path}`, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`)
  return res.json()
}

export const api = {
  chat: (message, sessionId = 'default', location = null) => {
    const body = { message, session_id: sessionId }
    if (location) { body.lat = location.lat; body.lng = location.lng }
    return request('/chat', { method: 'POST', body: JSON.stringify(body) })
  },
  vehicleStatus: () => request('/vehicle/status'),
  vehicleAction: (updates) =>
    request('/vehicle/action', { method: 'POST', body: JSON.stringify({ updates }) }),
  agentsState: (sessionId = 'default') =>
    request(`/agents/state?session_id=${sessionId}`),
  memories: () => request('/memory/all'),
}
