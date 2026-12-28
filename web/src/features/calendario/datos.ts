// Acceso a /api/citas, a /api/cirugias y a la bandeja de solicitudes que alimenta la agenda.

export type EstadoCita = 'por_confirmar' | 'confirmada' | 'atendida' | 'cancelada'

export type Cita = {
  id: string
  medico_id: string
  sede_id: string
  paciente_id: string
  solicitud_id: string | null
  inicio: string
  fin: string
  tipo: string
  estado: EstadoCita
  paciente_nombre: string
}

export type Opcion = { id: string; nombre: string }
export type Opciones = { medicos: Opcion[]; sedes: Opcion[] }

export type Solicitud = {
  id: string
  folio: string
  nombre: string
  telefono: string
  motivo: string
  aseguradora: string | null
  estado: 'nueva' | 'convertida' | 'descartada'
}

export type Duplicado = { id: string; nombre: string; telefono: string | null }

export type Cirugia = {
  id: string
  fecha: string
  procedimiento: string
  hospital: string | null
  origen: 'programada' | 'urgencia'
  paciente_nombre: string
}

export class ErrorApi extends Error {
  estado: number
  duplicados: Duplicado[]

  constructor(estado: number, duplicados: Duplicado[] = []) {
    super(`${estado}`)
    this.estado = estado
    this.duplicados = duplicados
  }
}

async function pedir<T>(ruta: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers)
  if (typeof init?.body === 'string') headers.set('Content-Type', 'application/json')
  const respuesta = await fetch(ruta, { ...init, headers, credentials: 'same-origin' })
  if (!respuesta.ok) {
    const cuerpo = (await respuesta.json().catch(() => ({}))) as { duplicados?: Duplicado[] }
    throw new ErrorApi(respuesta.status, cuerpo.duplicados ?? [])
  }
  return (await respuesta.json()) as T
}

export const opciones = (senal?: AbortSignal) => pedir<Opciones>('/api/citas/opciones', { signal: senal })

export function citasDe(desde: Date, hasta: Date, medico: string, sede: string, senal?: AbortSignal) {
  const p = new URLSearchParams({ desde: desde.toISOString(), hasta: hasta.toISOString() })
  if (medico) p.set('medico_id', medico)
  if (sede) p.set('sede_id', sede)
  return pedir<Cita[]>(`/api/citas?${p}`, { signal: senal })
}

export function cirugiasDe(desde: Date, hasta: Date, medico: string, senal?: AbortSignal) {
  const p = new URLSearchParams({ desde: desde.toISOString(), hasta: hasta.toISOString(), medico_id: medico })
  return pedir<Cirugia[]>(`/api/cirugias?${p}`, { signal: senal })
}

export const nuevas = async (senal?: AbortSignal) =>
  (await pedir<Solicitud[]>('/api/solicitudes', { signal: senal })).filter((s) => s.estado === 'nueva')

export type NuevaCita = {
  medico_id: string
  sede_id: string
  inicio: Date
  fin: Date
  solicitud_id: string
  confirmar_duplicado?: boolean
}

export const convertir = (c: NuevaCita) =>
  pedir<Cita>('/api/citas', {
    method: 'POST',
    body: JSON.stringify({ ...c, inicio: c.inicio.toISOString(), fin: c.fin.toISOString(), tipo: 'consulta' }),
  })

export const reprogramar = (id: string, inicio: Date, fin: Date) =>
  pedir<Cita>(`/api/citas/${id}`, {
    method: 'PATCH',
    body: JSON.stringify({ inicio: inicio.toISOString(), fin: fin.toISOString() }),
  })

export const confirmar = (id: string) => pedir<Cita>(`/api/citas/${id}/confirmar`, { method: 'POST' })
export const cancelar = (id: string) => pedir<Cita>(`/api/citas/${id}/cancelar`, { method: 'POST' })

export const DIAS = 5
export const HORAS = [8, 9, 10, 11, 12, 13, 14, 15, 16, 17]
export const MINUTOS_CITA = 60

/** Lunes de la semana de `fecha`, a las 00:00 locales. */
export function lunesDe(fecha: Date): Date {
  const lunes = new Date(fecha.getFullYear(), fecha.getMonth(), fecha.getDate())
  lunes.setDate(lunes.getDate() - ((lunes.getDay() + 6) % 7))
  return lunes
}

export function sumarDias(fecha: Date, dias: number): Date {
  const nueva = new Date(fecha)
  nueva.setDate(nueva.getDate() + dias)
  return nueva
}

export function conHora(dia: Date, hora: number): Date {
  return new Date(dia.getFullYear(), dia.getMonth(), dia.getDate(), hora, 0, 0, 0)
}

/** ¿El hueco [inicio, fin) choca con alguna cita activa? `excepto` es la cita que se está moviendo. */
export function ocupado(citas: Cita[], inicio: Date, fin: Date, excepto?: string): boolean {
  return citas.some(
    (c) =>
      c.id !== excepto &&
      c.estado !== 'cancelada' &&
      new Date(c.inicio) < fin &&
      new Date(c.fin) > inicio,
  )
}

export function mensajeDe(falla: unknown): string {
  const estado = falla instanceof ErrorApi ? falla.estado : 0
  if (estado === 409) return 'Ese horario ya está ocupado para ese médico, o la cita ya no admite ese cambio.'
  if (estado === 403) return 'Tu rol no permite esta acción.'
  if (estado === 404) return 'No se encontró: pudo cambiar mientras lo veías. Se actualizó la agenda.'
  return 'No se pudo completar. Intenta de nuevo.'
}
