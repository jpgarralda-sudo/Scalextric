export const OFFLINE = 'No se puede conectar con el servidor.'

// Error shape of the API: { detail: { code, message } } (docs/api-contract.md)
export async function errorMessage(response: Response): Promise<string> {
  const body = await response.json().catch(() => null)
  if (body?.detail?.message) return body.detail.message
  // 502-504: the Vite proxy is up but the backend is not
  return response.status >= 502 ? OFFLINE : `Error del servidor (${response.status}).`
}

let onUnauthorized = () => {}

// session.ts registers what to do when the server says the session is gone
export function setUnauthorizedHandler(handler: () => void) {
  onUnauthorized = handler
}

// fetch for data routes: a 401 means the session ended, so the screen goes back to login
export async function apiFetch(url: string, init?: RequestInit): Promise<Response> {
  const response = await fetch(url, init)
  if (response.status === 401) onUnauthorized()
  return response
}
