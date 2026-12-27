// Acceso a GET /api/solicitudes (la bandeja de la asistente).

export type Solicitud = {
  id: string
  folio: string
  nombre: string
  telefono: string
  motivo: string
  aseguradora: string | null
  estado: 'nueva' | 'convertida' | 'descartada'
  creada_en: string
}

export class ErrorApi extends Error {
  estado: number

  constructor(estado: number) {
    super(`${estado}`)
    this.estado = estado
  }
}

export async function listar(senal?: AbortSignal): Promise<Solicitud[]> {
  const respuesta = await fetch('/api/solicitudes', { credentials: 'same-origin', signal: senal })
  if (!respuesta.ok) throw new ErrorApi(respuesta.status)
  return (await respuesta.json()) as Solicitud[]
}

export const ETIQUETA: Record<Solicitud['estado'], string> = {
  nueva: 'Nueva',
  convertida: 'Con cita',
  descartada: 'Descartada',
}

const fecha = new Intl.DateTimeFormat('es-MX', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })
export const cuando = (iso: string) => fecha.format(new Date(iso))

export function mensajeDe(falla: unknown): string {
  if (falla instanceof ErrorApi && (falla.estado === 401 || falla.estado === 403)) {
    return 'Tu sesión o tu rol no permite ver las solicitudes.'
  }
  return 'No se pudieron cargar las solicitudes. Intenta de nuevo.'
}
