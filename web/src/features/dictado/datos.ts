// Acceso a /api/consultas/{id}/dictado y /api/dictados (QRX-016, spec 002 D1 a D10).
export const MAXIMO_SEGUNDOS = 120 // {audio permitido} de la spec 002, sin verificar
export const MAXIMO_MB = 10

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
  { campo: 'signos_vitales', etiqueta: 'Signos vitales' },
  { campo: 'observaciones', etiqueta: 'Observaciones' },
  { campo: 'exploracion', etiqueta: 'Exploración' },
  { campo: 'diagnosticos', etiqueta: 'Diagnósticos' },
  { campo: 'plan', etiqueta: 'Plan' },
] as const
export type Seccion = (typeof SECCIONES)[number]['campo']

export type Propuesta = {
  signos_vitales: Record<string, string | number | null>
  observaciones: string | null
  exploracion: string | null
  diagnosticos: string[]
  plan: string | null
}
export type Dictado = {
  solicitud_id: string
  audio_id: string
  transcripcion: string
  propuesta: Propuesta
  descartado: { campo: string; motivo: string }[]
}
export type Decision = { accion: 'aceptar' | 'editar' | 'descartar'; valor?: unknown }

/** Cualquier respuesta que no es una propuesta: la pantalla la convierte en captura manual. */
export class FalloDictado extends Error {
  estado: number
  audioId: string | null

  constructor(estado: number, audioId: string | null = null) {
    super(`${estado}`)
    this.estado = estado
    this.audioId = audioId
  }
}

async function leer(respuesta: Response): Promise<Dictado> {
  if (!respuesta.ok) {
    const cuerpo = (await respuesta.json().catch(() => ({}))) as { audio_id?: string }
    throw new FalloDictado(respuesta.status, cuerpo.audio_id ?? null)
  }
  return (await respuesta.json()) as Dictado
}

export async function subirAudio(consultaId: string, audio: Blob): Promise<Dictado> {
  const cuerpo = new FormData()
  cuerpo.append('audio', audio, 'dictado')
  return leer(await fetch(`/api/consultas/${consultaId}/dictado`, { method: 'POST', body: cuerpo, credentials: 'same-origin' }))
}

export async function reintentar(audioId: string): Promise<Dictado> {
  return leer(await fetch(`/api/dictados/audios/${audioId}/reintentar`, { method: 'POST', credentials: 'same-origin' }))
}

export async function resolver(
  solicitudId: string,
  version: number,
  decisiones: Partial<Record<Seccion, Decision>>,
): Promise<void> {
  const respuesta = await fetch(`/api/dictados/${solicitudId}/resolver`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ version, ...decisiones }),
    credentials: 'same-origin',
  })
  if (!respuesta.ok) throw new FalloDictado(respuesta.status)
}

export function mensajeDe(falla: unknown): string {
  if (!(falla instanceof FalloDictado)) return 'Sin conexión. Captura la nota a mano o inténtalo de nuevo.'
  switch (falla.estado) {
    case 503:
      return 'No se pudo transcribir el dictado. Tu audio quedó guardado: puedes reintentar o capturar a mano.'
    case 502:
      return 'El dictado no se pudo convertir en nota. Captura a mano.'
    case 403:
      return 'El dictado no está disponible para este paciente. Captura a mano.'
    case 429:
      return 'Llegaste al límite de dictados por hora. Captura a mano.'
    case 413:
    case 415:
      return `El audio no es válido: máximo ${MAXIMO_MB} MB y formato WebM o MP4.`
    case 409:
      return 'La nota cambió o la propuesta ya se cerró. Vuelve a dictar.'
    case 422:
      return 'Revisa el texto que editaste: no es válido y no se aplicó nada.'
    case 401:
      return 'Tu sesión terminó. Vuelve a entrar.'
    default:
      return 'No se pudo completar. Captura a mano o inténtalo de nuevo.'
  }
}
