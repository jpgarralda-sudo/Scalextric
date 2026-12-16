export const OFFLINE = 'No se puede conectar con el servidor.'

// Error shape of the API: { detail: { code, message } } (docs/api-contract.md)
export async function errorMessage(response: Response): Promise<string> {
  const body = await response.json().catch(() => null)
  if (body?.detail?.message) return body.detail.message
  // 502-504: the Vite proxy is up but the backend is not
  return response.status >= 502 ? OFFLINE : `Error del servidor (${response.status}).`
}
