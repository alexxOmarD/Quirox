// Acceso a /api/recetas y /api/recetas-frecuentes (QRX-017, spec 002 X1 a X11).
export const CAMPOS = [
  { campo: 'generico', etiqueta: 'Medicamento (genérico)' },
  { campo: 'presentacion', etiqueta: 'Presentación' },
  { campo: 'dosis', etiqueta: 'Dosis' },
  { campo: 'via', etiqueta: 'Vía' },
  { campo: 'frecuencia', etiqueta: 'Frecuencia' },
  { campo: 'duracion', etiqueta: 'Duración' },
] as const
export type Campo = (typeof CAMPOS)[number]['campo']
export type Medicamento = Record<Campo, string>
export const vacio = (): Medicamento => ({ generico: '', presentacion: '', dosis: '', via: '', frecuencia: '', duracion: '' })
export const completo = (m: Medicamento) => CAMPOS.every(({ campo }) => m[campo].trim() !== '')

export type Emisor = { nombre: string; cedula: string; institucion: string; domicilio: string }
export type Vista = { folio: string | null; fecha: string; emisor: Emisor; paciente: { nombre: string }; medicamentos: Medicamento[] }
export type Resumen = { id: string; folio: string; consulta_id: string; estado: 'emitida' | 'cancelada'; emitida_en: string; paciente_nombre: string }
export type Frecuente = { id: string; nombre: string; medicamentos: Medicamento[] }

export class ErrorApi extends Error {
  estado: number
  faltan: string[]
  constructor(estado: number, faltan: string[] = []) {
    super(`${estado}`)
    this.estado = estado
    this.faltan = faltan
  }
}

/** Validación hecha en la pantalla: su mensaje ya está en español y se muestra tal cual. */
export class ErrorLocal extends Error {}

async function pedir<T>(ruta: string, metodo = 'GET', cuerpo?: object, llave?: string): Promise<T> {
  const respuesta = await fetch(ruta, {
    method: metodo,
    headers: cuerpo ? { 'Content-Type': 'application/json', ...(llave ? { 'Idempotency-Key': llave } : {}) } : undefined,
    body: cuerpo && JSON.stringify(cuerpo),
    credentials: 'same-origin',
  })
  if (!respuesta.ok) {
    const c = (await respuesta.json().catch(() => ({}))) as { faltan?: string[] }
    throw new ErrorApi(respuesta.status, c.faltan ?? [])
  }
  return respuesta.status === 204 ? (undefined as T) : ((await respuesta.json()) as T)
}

const limpiar = (ms: Medicamento[]) => ms.map((m) => Object.fromEntries(CAMPOS.map(({ campo }) => [campo, m[campo].trim()])))

export const vistaPrevia = (consultaId: string, ms: Medicamento[]) =>
  pedir<Vista>('/api/recetas/vista-previa', 'POST', { consulta_id: consultaId, medicamentos: limpiar(ms) })
/** `llave` identifica este intento: repetirlo tras perder la respuesta devuelve la misma receta. */
export const emitir = (consultaId: string, ms: Medicamento[], llave: string) =>
  pedir<Resumen>('/api/recetas', 'POST', { consulta_id: consultaId, medicamentos: limpiar(ms) }, llave)
export const deLaConsulta = (consultaId: string) => pedir<Resumen[]>(`/api/recetas?consulta_id=${consultaId}`)
export const cancelar = (id: string, motivo: string) => pedir<Resumen>(`/api/recetas/${id}/cancelar`, 'POST', { motivo })
export const frecuentes = () => pedir<Frecuente[]>('/api/recetas-frecuentes')
export const guardarFrecuente = (nombre: string, ms: Medicamento[]) =>
  pedir<Frecuente>('/api/recetas-frecuentes', 'POST', { nombre, medicamentos: limpiar(ms) })
export const urlDelPdf = (id: string) => `/api/recetas/${id}/pdf`

const NOMBRES: Record<string, string> = { nombre: 'nombre', cedula: 'cédula profesional', institucion: 'institución del título', domicilio: 'domicilio del consultorio' }

export function mensajeDe(falla: unknown): string {
  if (!(falla instanceof ErrorApi)) return 'Sin conexión. Inténtalo de nuevo.'
  if (falla.estado === 422 && falla.faltan.length > 0)
    return `Faltan datos de quien prescribe: ${falla.faltan.map((f) => NOMBRES[f] ?? f).join(', ')}. Pide que los completen para poder emitir.`
  if (falla.estado === 422) return 'Revisa los medicamentos: los seis datos son obligatorios.'
  if (falla.estado === 403) return 'Solo el médico que escribió la nota puede recetar o cancelar.'
  if (falla.estado === 409) return 'No se pudo: la nota fue descartada, la receta ya estaba cancelada o ese nombre ya existe.'
  if (falla.estado === 401) return 'Tu sesión terminó. Vuelve a entrar.'
  return 'No se pudo completar. Inténtalo de nuevo en un momento.'
}

const formato = new Intl.DateTimeFormat('es-MX', { day: 'numeric', month: 'short', year: 'numeric' })
export const dia = (iso: string) => formato.format(new Date(iso))
