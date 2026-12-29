// Facturas CFDI (QRX-029): subir el XML y cotejarlo contra el cargo. Dinero en centavos enteros.
// La validación contra el SAT no se hace aquí (fuera de alcance): solo se compara lo que dice el XML.

export { buscar, cuenta, dia, dinero, type Cargo, type Paciente } from '../cobros/datos'

export type Diferencia =
  | { campo: 'total'; cfdi: number; cargo: number }
  | { campo: 'rfc_receptor'; cfdi: string; perfil: string }

export type FacturaResumen = {
  id: string
  uuid_fiscal: string
  total_centavos: number
  cargo_id: string | null
  creada_en: string
}

export type FacturaDetalle = FacturaResumen & {
  paciente_id: string
  forma_pago: string
  rfc_receptor: string
  pdf_archivo_id: string | null
  cargo_total_centavos: number | null
  diferencias: Diferencia[]
  uso_cfdi: string | null
}

/** Error de la API con el `detail` del servidor (texto fijo, sin datos del XML). */
export class ErrorFactura extends Error {
  estado: number

  constructor(estado: number, detalle = '') {
    super(detalle || String(estado))
    this.estado = estado
  }
}

async function respuestaOk(respuesta: Response): Promise<unknown> {
  if (!respuesta.ok) {
    const cuerpo = (await respuesta.json().catch(() => ({}))) as { detail?: string }
    throw new ErrorFactura(respuesta.status, cuerpo.detail ?? '')
  }
  return respuesta.json()
}

async function pedir<T>(ruta: string): Promise<T> {
  let respuesta: Response
  try {
    respuesta = await fetch(`/api${ruta}`, { credentials: 'same-origin' })
  } catch {
    throw new ErrorFactura(0)
  }
  return (await respuestaOk(respuesta)) as T
}

export const facturasDe = (pacienteId: string) =>
  pedir<FacturaResumen[]>(`/facturas?${new URLSearchParams({ paciente_id: pacienteId })}`)

export const leerFactura = (id: string) => pedir<FacturaDetalle>(`/facturas/${id}`)

export async function subirFactura(cuerpo: FormData): Promise<FacturaDetalle> {
  let respuesta: Response
  try {
    respuesta = await fetch('/api/facturas', { method: 'POST', body: cuerpo, credentials: 'same-origin' })
  } catch {
    throw new ErrorFactura(0)
  }
  return (await respuestaOk(respuesta)) as FacturaDetalle
}

export function mensajeFactura(falla: unknown): string {
  if (!(falla instanceof ErrorFactura)) return 'No se pudo completar. Revisa tu conexión e inténtalo de nuevo.'
  if (falla.estado === 409) return 'Esta factura ya está registrada.'
  if (falla.estado === 413) return 'El archivo es muy grande.'
  if (falla.estado === 403) return 'Tu rol no permite subir facturas.'
  if (falla.estado === 404) return 'No se encontró el paciente o el cargo.'
  if (falla.estado === 422 && falla.message) return `${falla.message.charAt(0).toUpperCase()}${falla.message.slice(1)}.`
  return 'No se pudo subir la factura. Revisa el XML e inténtalo de nuevo.'
}
