// Acceso a /api/documentos y /api/ligas (lado del consultorio).

export type Documento = {
  id: string
  paciente_id: string
  paciente_nombre: string
  tipo: string
  estado: 'por revisar' | 'confirmado' | 'rechazado'
  canal: 'liga' | 'consultorio'
  motivo_rechazo: string | null
  creado_en: string
}

export type PacienteCorto = { id: string; nombre: string }
export type Liga = { id: string; token: string; expira_en: string }

export const TIPOS: { valor: string; nombre: string }[] = [
  { valor: 'poliza', nombre: 'Póliza' },
  { valor: 'constancia_fiscal', nombre: 'Constancia fiscal' },
  { valor: 'identificacion', nombre: 'Identificación' },
  { valor: 'estudio', nombre: 'Estudio' },
  { valor: 'consentimiento', nombre: 'Consentimiento' },
  { valor: 'otro', nombre: 'Otro' },
]
export const nombreDeTipo = (tipo: string) => TIPOS.find((t) => t.valor === tipo)?.nombre ?? tipo

export class ErrorApi extends Error {
  estado: number

  constructor(estado: number) {
    super(`${estado}`)
    this.estado = estado
  }
}

async function pedir<T>(ruta: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers)
  if (typeof init?.body === 'string') headers.set('Content-Type', 'application/json')
  const respuesta = await fetch(ruta, { ...init, headers, credentials: 'same-origin' })
  if (!respuesta.ok) throw new ErrorApi(respuesta.status)
  return (await respuesta.json()) as T
}

export const porRevisar = (senal?: AbortSignal) =>
  pedir<Documento[]>('/api/documentos?estado=' + encodeURIComponent('por revisar'), { signal: senal })

export const pacientes = async (senal?: AbortSignal) =>
  (await pedir<{ items: PacienteCorto[] }>('/api/pacientes?limite=100', { signal: senal })).items

export const generarLiga = (pacienteId: string) =>
  pedir<Liga>('/api/ligas', { method: 'POST', body: JSON.stringify({ paciente_id: pacienteId }) })

export const revocarLiga = (id: string) => pedir<unknown>(`/api/ligas/${id}/revocar`, { method: 'POST' })

export const confirmar = (id: string, tipo: string) =>
  pedir<unknown>(`/api/documentos/${id}/confirmar`, { method: 'POST', body: JSON.stringify({ tipo }) })

export const rechazar = (id: string, motivo: string) =>
  pedir<unknown>(`/api/documentos/${id}/rechazar`, { method: 'POST', body: JSON.stringify({ motivo }) })

export const urlDeDescarga = async (id: string) => (await pedir<{ url: string }>(`/api/documentos/${id}/url`)).url

/** La liga que se le manda al paciente: abre `#/liga-paciente/<token>` sin cuenta. */
export const ligaDelPaciente = (token: string) => `${window.location.origin}/#/liga-paciente/${token}`

export function mensajeDe(falla: unknown): string {
  const estado = falla instanceof ErrorApi ? falla.estado : 0
  if (estado === 409) return 'Ese documento ya no admite el cambio, o su archivo aún no está disponible.'
  if (estado === 403) return 'Tu rol no permite esta acción.'
  if (estado === 404) return 'No se encontró: pudo cambiar mientras lo veías.'
  if (estado === 422) return 'Revisa los datos e intenta de nuevo.'
  return 'No se pudo completar. Intenta de nuevo.'
}
