// Acceso a /api/pacientes. Aparte de `api()` porque aquí hace falta leer el cuerpo del 409.

export type Paciente = {
  id: string
  nombre: string
  nacimiento: string | null
  telefono: string | null
  alergias: string[]
  antecedentes: string | null
}

export type Pagina = { items: Paciente[]; total: number }

export type Duplicado = { id: string; nombre: string; telefono: string | null }

export type Campos = {
  nombre: string
  telefono: string
  nacimiento: string
  alergias: string
  antecedentes: string
}

export const POR_PAGINA = 25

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
  const respuesta = await fetch(`/api/pacientes${ruta}`, { ...init, headers, credentials: 'same-origin' })
  if (!respuesta.ok) {
    const cuerpo = (await respuesta.json().catch(() => ({}))) as { duplicados?: Duplicado[] }
    throw new ErrorApi(respuesta.status, cuerpo.duplicados ?? [])
  }
  return (await respuesta.json()) as T
}

export function buscar(q: string, desplazar: number, senal?: AbortSignal): Promise<Pagina> {
  const parametros = new URLSearchParams({ limite: String(POR_PAGINA), desplazar: String(desplazar) })
  if (q.trim()) parametros.set('q', q.trim())
  return pedir<Pagina>(`?${parametros}`, { signal: senal })
}

// Lo que el formulario manda: vacío es «sin dato», y las alergias van separadas por comas.
function cuerpo(c: Campos, confirmar: boolean) {
  return {
    nombre: c.nombre.trim(),
    telefono: c.telefono.trim() || null,
    nacimiento: c.nacimiento || null,
    alergias: c.alergias
      .split(',')
      .map((a) => a.trim())
      .filter(Boolean),
    antecedentes: c.antecedentes.trim() || null,
    confirmar_duplicado: confirmar,
  }
}

export function crear(c: Campos, confirmar: boolean): Promise<Paciente> {
  return pedir<Paciente>('', { method: 'POST', body: JSON.stringify(cuerpo(c, confirmar)) })
}

export function editar(id: string, c: Campos, confirmar: boolean): Promise<Paciente> {
  return pedir<Paciente>(`/${id}`, { method: 'PATCH', body: JSON.stringify(cuerpo(c, confirmar)) })
}

export function camposDe(p?: Paciente): Campos {
  return {
    nombre: p?.nombre ?? '',
    telefono: p?.telefono ?? '',
    nacimiento: p?.nacimiento ?? '',
    alergias: p?.alergias.join(', ') ?? '',
    antecedentes: p?.antecedentes ?? '',
  }
}
