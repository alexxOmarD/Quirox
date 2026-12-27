// Acceso a /api/usuarios y /api/invitaciones. Aparte de `api()` porque aquí hace falta el código HTTP.

export type Rol = 'medico' | 'asistente'

export type Usuario = {
  id: string
  nombre: string
  correo: string
  rol: Rol
  activo: boolean
}

export const ROLES: Record<Rol, string> = { medico: 'Médico', asistente: 'Asistente' }

export class ErrorApi extends Error {
  estado: number
  espera: number | null

  constructor(estado: number, espera: number | null = null) {
    super(`${estado}`)
    this.estado = estado
    this.espera = espera
  }
}

async function pedir<T>(ruta: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers)
  if (typeof init?.body === 'string') headers.set('Content-Type', 'application/json')
  const respuesta = await fetch(ruta, { ...init, headers, credentials: 'same-origin' })
  if (!respuesta.ok) {
    const espera = Number(respuesta.headers.get('Retry-After'))
    throw new ErrorApi(respuesta.status, espera > 0 ? espera : null)
  }
  return (respuesta.status === 204 ? undefined : await respuesta.json()) as T
}

export const listar = (senal?: AbortSignal) => pedir<Usuario[]>('/api/usuarios', { signal: senal })

export const desactivar = (id: string) => pedir<void>(`/api/usuarios/${id}/desactivar`, { method: 'POST' })

export const cambiarRol = (id: string, rol: Rol) =>
  pedir<void>(`/api/usuarios/${id}/rol`, { method: 'POST', body: JSON.stringify({ rol }) })

/** La liga se devuelve una sola vez: quien invita debe copiarla en ese momento. */
export const invitar = (correo: string, rol: Rol) =>
  pedir<{ liga: string }>('/api/invitaciones', { method: 'POST', body: JSON.stringify({ correo: correo.trim(), rol }) })

export const aceptar = (token: string, nombre: string, contrasena: string) =>
  pedir<{ estado: string }>('/api/invitaciones/aceptar', {
    method: 'POST',
    body: JSON.stringify({ token, nombre: nombre.trim(), contrasena }),
  })

/** Token de `#/invitacion/<token>`, o null si la liga no es de invitación. */
export function tokenDeLaLiga(hash: string): string | null {
  const coincide = /^#\/invitacion\/([^/?#]+)/.exec(hash)
  if (!coincide) return null
  try {
    return decodeURIComponent(coincide[1])
  } catch {
    return null // una liga con `%` mal escrito no debe romper la app: se trata como si no fuera de invitación
  }
}

export function mensajeDe(falla: unknown, contexto: 'invitar' | 'aceptar' | 'usuarios'): string {
  const estado = falla instanceof ErrorApi ? falla.estado : 0
  if (estado === 429) {
    const espera = falla instanceof ErrorApi && falla.espera ? ` (unos ${Math.ceil(falla.espera / 60)} min)` : ''
    return `Demasiados intentos${espera}. Espera antes de volver a probar.`
  }
  if (estado === 403) return 'Tu rol no permite esta acción.'
  if (estado === 409) return 'El consultorio necesita al menos un médico activo, y nadie cambia su propio acceso.'
  if (estado === 422) return contexto === 'aceptar' ? 'La contraseña es demasiado corta o algún dato no es válido.' : 'Revisa los datos.'
  if (estado === 400 || estado === 404 || estado === 410) {
    return contexto === 'aceptar' ? 'La invitación no es válida: venció, ya se usó o la liga está incompleta. Pide otra.' : 'No encontrado.'
  }
  return 'No se pudo completar. Intenta de nuevo en un momento.'
}
