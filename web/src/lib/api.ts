// La única puerta al backend: todas las rutas viven bajo /api.
export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers)
  if (typeof init?.body === 'string' && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  const response = await fetch(`/api${path}`, { ...init, headers })
  if (!response.ok) throw new Error(`${response.status} ${response.statusText}`)
  return (response.status === 204 ? undefined : await response.json()) as T
}
