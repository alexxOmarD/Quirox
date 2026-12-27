// Acceso a /api/cirugias y a lo que el formulario necesita para registrar una.
import type { CasoLeer, UsuarioLeer } from '../../lib/types'

export type Cirugia = CasoLeer & { paciente_nombre: string }
export type Paciente = { id: string; nombre: string; telefono: string | null }
export type Origen = 'programada' | 'urgencia'

export type Campos = {
  paciente: Paciente | null
  origen: Origen
  procedimiento: string
  hospital: string
  fecha: string
  equipo: string
  aseguradora: string
  medico: string
}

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

const DIA = 86_400_000

/** De hace una semana a mes y medio: lo que acaba de pasar y lo que viene. */
export function cercanas(senal?: AbortSignal): Promise<Cirugia[]> {
  const hoy = new Date().setHours(0, 0, 0, 0)
  const rango = new URLSearchParams({
    desde: new Date(hoy - 7 * DIA).toISOString(),
    hasta: new Date(hoy + 45 * DIA).toISOString(),
  })
  return pedir<Cirugia[]>(`/api/cirugias?${rango}`, { signal: senal })
}

export async function buscarPacientes(q: string, senal?: AbortSignal): Promise<Paciente[]> {
  const parametros = new URLSearchParams({ limite: '6', q: q.trim() })
  return (await pedir<{ items: Paciente[] }>(`/api/pacientes?${parametros}`, { signal: senal })).items
}

/** Entre quién elegir. Vacío si registra el propio médico o si solo hay uno. */
export async function medicosPorElegir(senal?: AbortSignal): Promise<UsuarioLeer[]> {
  const [yo, usuarios] = await Promise.all([
    pedir<{ rol: string }>('/api/auth/yo', { signal: senal }),
    pedir<UsuarioLeer[]>('/api/usuarios', { signal: senal }),
  ])
  const medicos = usuarios.filter((u) => u.rol === 'medico' && u.activo)
  return yo.rol === 'medico' || medicos.length < 2 ? [] : medicos
}

export function registrar(c: Campos): Promise<Cirugia> {
  return pedir<Cirugia>('/api/cirugias', {
    method: 'POST',
    body: JSON.stringify({
      paciente_id: c.paciente?.id,
      origen: c.origen,
      procedimiento: c.procedimiento.trim(),
      hospital: c.hospital.trim() || null,
      fecha: new Date(c.fecha).toISOString(),
      equipo: c.equipo
        .split(',')
        .map((e) => e.trim())
        .filter(Boolean),
      aseguradora: c.aseguradora.trim() || null,
      medico_id: c.medico || null,
    }),
  })
}

/** La hora local en el formato de `<input type="datetime-local">`. */
export function paraCampo(fecha: Date): string {
  return new Date(fecha.getTime() - fecha.getTimezoneOffset() * 60_000).toISOString().slice(0, 16)
}

const formato = new Intl.DateTimeFormat('es-MX', {
  weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit',
})
export const cuando = (iso: string) => formato.format(new Date(iso))

export function mensajeDe(falla: unknown): string {
  const estado = falla instanceof ErrorApi ? falla.estado : 0
  if (estado === 401) return 'Tu sesión terminó. Vuelve a entrar para registrar la cirugía.'
  if (estado === 403) return 'Tu rol no permite registrar esta cirugía.'
  if (estado === 404) return 'Ese paciente ya no está disponible. Búscalo de nuevo.'
  if (estado === 409) return 'Esa cirugía ya está registrada: mismo paciente, procedimiento y hora.'
  if (estado === 422) return 'Revisa los datos: falta alguno o la fecha no es válida.'
  return 'No se pudo registrar. Revisa tu conexión e inténtalo de nuevo.'
}
