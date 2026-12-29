// Acceso a /api/notas-internas (QRX-031). El texto se muestra como texto: nunca como HTML.
import { api } from '../../lib/api'
import type { NotaInternaCrear, NotaInternaLeer } from '../../lib/types'

export type RecursoTipo = NonNullable<NotaInternaCrear['recurso_tipo']>
export type Nota = NotaInternaLeer
export type Persona = { id: string; nombre: string }

/** Lo que la API acepta de una nota; el límite de 4000 caracteres lo repite el servidor. */
export const TEXTO_MAX = 4000
export const MENCIONES_MAX = 10

export function notasDe(recursoTipo: RecursoTipo, recursoId: string, senal?: AbortSignal) {
  const params = new URLSearchParams({ recurso_tipo: recursoTipo, recurso_id: recursoId })
  return api<Nota[]>(`/notas-internas?${params}`, { signal: senal })
}

export function crearNota(
  recursoTipo: RecursoTipo,
  recursoId: string,
  texto: string,
  menciones: string[],
) {
  return api<Nota>('/notas-internas', {
    method: 'POST',
    body: JSON.stringify({
      texto,
      menciones,
      recurso_tipo: recursoTipo,
      recurso_id: recursoId,
    } satisfies NotaInternaCrear),
  })
}

const FECHA = new Intl.DateTimeFormat('es-MX', {
  dateStyle: 'medium',
  timeStyle: 'short',
  timeZone: 'America/Mexico_City', // zona del consultorio, igual que caja
})

export const fechaDeNota = (iso: string) => FECHA.format(new Date(iso))
