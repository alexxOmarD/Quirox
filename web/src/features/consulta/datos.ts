// Acceso a /api/consultas (nota clínica) y a lo que hace falta para empezar una.
import type { AdendaLeer, ConsultaLeer } from '../../lib/types'

export type Adenda = AdendaLeer & { autor_nombre: string }
export type Nota = Omit<ConsultaLeer, 'adendas'> & {
  paciente_nombre: string
  medico_nombre: string
  creada_en: string
  adendas: Adenda[]
}
export type Resumen = Pick<
  Nota,
  'id' | 'paciente_id' | 'paciente_nombre' | 'medico_id' | 'medico_nombre' | 'estado' | 'diagnosticos' | 'creada_en' | 'firmada_en'
>
export type Paciente = { id: string; nombre: string; telefono: string | null }
export type Yo = { id: string; rol: string }

export const SIGNOS = [
  { campo: 'ta_sistolica', etiqueta: 'Presión sistólica', unidad: 'mmHg' },
  { campo: 'ta_diastolica', etiqueta: 'Presión diastólica', unidad: 'mmHg' },
  { campo: 'fc', etiqueta: 'Pulso', unidad: 'lpm' },
  { campo: 'fr', etiqueta: 'Respiración', unidad: 'rpm' },
  { campo: 'temperatura', etiqueta: 'Temperatura', unidad: '°C' },
  { campo: 'spo2', etiqueta: 'Oxígeno', unidad: '%' },
  { campo: 'peso_kg', etiqueta: 'Peso', unidad: 'kg' },
  { campo: 'talla_cm', etiqueta: 'Talla', unidad: 'cm' },
] as const
export const SECCIONES = [
  { campo: 'observaciones', etiqueta: 'Observaciones', ayuda: 'Motivo y padecimiento actual' },
  { campo: 'exploracion', etiqueta: 'Exploración', ayuda: 'Hallazgos al explorar' },
  { campo: 'diagnosticos', etiqueta: 'Diagnósticos', ayuda: 'Uno por línea' },
  { campo: 'plan', etiqueta: 'Plan', ayuda: 'Tratamiento, estudios y seguimiento' },
] as const

export type Signo = (typeof SIGNOS)[number]['campo']
export type Seccion = (typeof SECCIONES)[number]['campo']
/** Todo como texto mientras se escribe; el servidor valida y calcula. */
export type Campos = Record<Signo | Seccion, string>

export class ErrorApi extends Error {
  estado: number
  faltan: string[]
  campo: string | null

  constructor(estado: number, faltan: string[] = [], campo: string | null = null) {
    super(`${estado}`)
    this.estado = estado
    this.faltan = faltan
    this.campo = campo
  }
}

type CuerpoError = { faltan?: string[]; detail?: string | { loc: (string | number)[] }[] }

async function pedir<T>(ruta: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers)
  if (typeof init?.body === 'string') headers.set('Content-Type', 'application/json')
  const respuesta = await fetch(ruta, { ...init, headers, credentials: 'same-origin' })
  if (!respuesta.ok) {
    const cuerpo = (await respuesta.json().catch(() => ({}))) as CuerpoError
    const loc = Array.isArray(cuerpo.detail) ? cuerpo.detail[0]?.loc : undefined
    const campo = loc?.filter((parte) => typeof parte === 'string').at(-1)
    throw new ErrorApi(respuesta.status, cuerpo.faltan ?? [], campo?.toString() ?? null)
  }
  return (await respuesta.json()) as T
}

const enviar = <T>(metodo: string, ruta: string, cuerpo?: object, sigueAlCerrar = false) =>
  pedir<T>(`/api/consultas${ruta}`, {
    method: metodo,
    keepalive: sigueAlCerrar,
    body: cuerpo && JSON.stringify(cuerpo),
  })

export const yo = (senal?: AbortSignal) => pedir<Yo>('/api/auth/yo', { signal: senal })
export const recientes = (senal?: AbortSignal) => pedir<Resumen[]>('/api/consultas', { signal: senal })
export const abrir = (id: string, senal?: AbortSignal) => pedir<Nota>(`/api/consultas/${id}`, { signal: senal })
export const crear = (pacienteId: string) => enviar<Nota>('POST', '', { paciente_id: pacienteId })
export const firmar = (id: string, version: number) => enviar<Nota>('POST', `/${id}/firmar`, { version })
export const descartar = (id: string) => enviar<Nota>('POST', `/${id}/descartar`)
export const agregarAdenda = (id: string, texto: string) => enviar<AdendaLeer>('POST', `/${id}/adendas`, { texto })

export async function buscarPacientes(q: string, senal?: AbortSignal): Promise<Paciente[]> {
  const parametros = new URLSearchParams({ limite: '6', q: q.trim() })
  return (await pedir<{ items: Paciente[] }>(`/api/pacientes?${parametros}`, { signal: senal })).items
}

export function guardar(id: string, version: number, c: Campos): Promise<Nota> {
  const cuerpo = {
    version,
    signos_vitales: Object.fromEntries(SIGNOS.map(({ campo }) => [campo, c[campo].trim().replace(',', '.') || null])),
    observaciones: c.observaciones.trim() || null,
    exploracion: c.exploracion.trim() || null,
    diagnosticos: c.diagnosticos.split('\n').map((d) => d.trim()).filter(Boolean),
    plan: c.plan.trim() || null,
  }
  // `keepalive` deja terminar el guardado si se cierra la app, pero el navegador lo limita a 64 KB.
  const cabe = new Blob([JSON.stringify(cuerpo)]).size < 60_000
  return enviar<Nota>('PATCH', `/${id}`, cuerpo, cabe)
}

export function camposDe(nota: Nota): Campos {
  const signos = Object.fromEntries(SIGNOS.map(({ campo }) => [campo, nota.signos_vitales[campo]?.toString() ?? '']))
  return {
    ...(signos as Record<Signo, string>),
    observaciones: nota.observaciones ?? '',
    exploracion: nota.exploracion ?? '',
    diagnosticos: nota.diagnosticos.join('\n'),
    plan: nota.plan ?? '',
  }
}

const formato = new Intl.DateTimeFormat('es-MX', {
  day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
})
export const cuando = (iso: string) => formato.format(new Date(iso))

const NOMBRES: Record<string, string> = {
  ...Object.fromEntries([...SIGNOS, ...SECCIONES].map((s) => [s.campo, s.etiqueta])),
  'observaciones o exploracion': 'Observaciones o Exploración',
}

export function mensajeDe(falla: unknown): string {
  if (!(falla instanceof ErrorApi)) return 'Sin conexión: lo último que escribiste aún no se guarda.'
  if (falla.faltan.length > 0) return `Para firmar falta: ${falla.faltan.map((f) => NOMBRES[f] ?? f).join(', ')}.`
  if (falla.estado === 401) return 'Tu sesión terminó. Copia lo que escribiste y vuelve a entrar.'
  if (falla.estado === 403) return 'Solo el médico que escribió la nota puede cambiarla o firmarla.'
  if (falla.estado === 409) return 'La nota cambió en otro dispositivo. Copia lo que escribiste y vuelve a abrirla.'
  if (falla.estado === 422) return `Revisa ${NOMBRES[falla.campo ?? ''] ?? 'los datos'}: el valor no es válido y la nota no se guardó.`
  return 'No se pudo guardar. Inténtalo de nuevo en un momento.'
}
