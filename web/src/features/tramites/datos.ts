// Acceso a /api/tramites (QRX-021, spec 003). Los montos y el reparto los calcula el servidor.
export type Estado =
  | 'borrador' | 'documentos_pendientes' | 'enviado' | 'en_revision'
  | 'autorizado' | 'rechazado' | 'pagado' | 'cerrado'

export type Resumen = { id: string; estado: Estado; modalidad: string; aseguradora: string; folio: string | null; version: number }
export type Detalle = Resumen & {
  paciente_id: string
  caso_id: string
  cargo_id: string | null
  autorizado_centavos: number | null
  aseguradora_paga_centavos: number | null
  paciente_paga_centavos: number | null
  historial: { de: Estado | null; a: Estado; en: string; nota: string | null }[]
}
export type Checklist = { modalidad: string; faltan: string[] }
export type Paciente = { id: string; nombre: string; telefono: string | null }

/** Siguiente paso que la asistente puede pedir desde la pantalla (el resto va por su propio flujo). */
export const SIGUIENTE: Partial<Record<Estado, Estado>> = {
  borrador: 'documentos_pendientes',
  documentos_pendientes: 'enviado',
  enviado: 'en_revision',
  autorizado: 'pagado',
}

export const ETIQUETA_FALTA: Record<string, string> = {
  'checklist:informe_medico': 'Informe médico sin marcar',
  'checklist:solicitud_pago_directo': 'Solicitud de pago directo sin marcar',
  'checklist:estudios_con_interpretacion': 'Estudios con interpretación: falta subir al expediente',
  informe_medico: 'Informe médico sin marcar',
  solicitud_pago_directo: 'Solicitud de pago directo sin marcar',
  estudios_con_interpretacion: 'Estudios con interpretación: falta subir al expediente',
  poliza: 'Falta la póliza del paciente con esta aseguradora',
  folio: 'Falta el folio de la aseguradora',
  saldo_aseguradora: 'La aseguradora todavía no ha pagado todo',
  reparto_no_aplicado: 'El reparto todavía no está aplicado al cargo',
  nota: 'Falta la nota',
  cargo: 'Falta el cargo ligado al trámite',
}

export class ErrorApi extends Error {
  estado: number
  faltan: string[]
  constructor(estado: number, faltan: string[] = []) {
    super(`${estado}`)
    this.estado = estado
    this.faltan = faltan
  }
}

async function pedir<T>(ruta: string, init: RequestInit = {}): Promise<T> {
  const respuesta = await fetch(`/api${ruta}`, { ...init, credentials: 'same-origin' })
  if (!respuesta.ok) {
    const cuerpo = (await respuesta.json().catch(() => ({}))) as { faltan?: string[] }
    throw new ErrorApi(respuesta.status, cuerpo.faltan ?? [])
  }
  return (await respuesta.json()) as T
}

export const pacientes = (q: string, senal?: AbortSignal) =>
  pedir<{ items: Paciente[] }>(`/pacientes?${new URLSearchParams({ limite: '25', ...(q.trim() ? { q: q.trim() } : {}) })}`, { signal: senal }).then((r) => r.items)
export const deUnPaciente = (pacienteId: string) =>
  pedir<Resumen[]>(`/tramites?${new URLSearchParams({ paciente_id: pacienteId })}`)
export const leer = (id: string) => pedir<Detalle>(`/tramites/${id}`)
export const checklist = (id: string) => pedir<Checklist>(`/tramites/${id}/checklist`)
export const transicionar = (id: string, cuerpo: object) =>
  pedir<Detalle>(`/tramites/${id}/transiciones`, {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(cuerpo),
  })
export const urlDelInforme = (id: string) => `/api/tramites/${id}/informe.pdf`

export const ESTADO_TEXTO: Record<Estado, string> = {
  borrador: 'Borrador',
  documentos_pendientes: 'Documentos pendientes',
  enviado: 'Enviado',
  en_revision: 'En revisión',
  autorizado: 'Autorizado',
  rechazado: 'Rechazado',
  pagado: 'Pagado por aseguradora',
  cerrado: 'Cerrado',
}

export const fechaCorta = (iso: string) =>
  new Date(iso).toLocaleDateString('es-MX', { day: 'numeric', month: 'short', year: 'numeric' })
