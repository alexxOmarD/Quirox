// Acceso a /api/pendientes.
import type { PendienteLeer } from '../../lib/types'

export type Pendiente = PendienteLeer & { paciente_nombre: string | null; procedimiento: string | null }
export type Grupo = { clave: string; titulo: string; detalle: string | null; pendientes: Pendiente[] }

async function pedir<T>(ruta: string, init?: RequestInit): Promise<T> {
  const respuesta = await fetch(`/api/pendientes${ruta}`, { ...init, credentials: 'same-origin' })
  if (!respuesta.ok) throw new Error(`${respuesta.status}`)
  return (await respuesta.json()) as T
}

export const abiertos = (senal?: AbortSignal) => pedir<Pendiente[]>('', { signal: senal })
export const marcarHecho = (id: string) => pedir<PendienteLeer>(`/${id}/hecho`, { method: 'POST' })

/** Juntos los de una misma cirugía, en el orden en que los manda el servidor. */
export function agrupar(pendientes: Pendiente[]): Grupo[] {
  const grupos = new Map<string, Grupo>()
  for (const p of pendientes) {
    const clave = p.caso_id ?? p.paciente_id ?? 'generales'
    const grupo = grupos.get(clave) ?? {
      clave, titulo: p.paciente_nombre ?? 'Del consultorio', detalle: p.procedimiento, pendientes: [],
    }
    grupo.pendientes.push(p)
    grupos.set(clave, grupo)
  }
  return [...grupos.values()]
}
