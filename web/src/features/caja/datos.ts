// Acceso a la caja del día (QRX-023). El esperado siempre lo calcula el servidor.
import { ErrorApi, type Forma } from '../cobros/datos'

export type FilaForma = {
  forma: Forma
  esperado_centavos: number
  contado_centavos: number | null
  diferencia_centavos: number | null
}

export type Movimiento = {
  id: string
  forma: Forma
  monto_centavos: number
  referencia: string | null
  recibido_en: string
  recibido_por_nombre: string
  paciente_nombre: string
  revierte_id: string | null
  motivo: string | null
}

export type Corte = {
  fecha: string
  hoy: string
  version: string
  fondo_centavos: number
  abierta_en: string | null
  abierta_por_nombre: string | null
  formas: FilaForma[]
  movimientos: Movimiento[]
  cerrado_en: string | null
  cerrado_por_nombre: string | null
  nota: string | null
}

async function pedir<T>(ruta: string, init: RequestInit = {}): Promise<T> {
  let respuesta: Response
  try {
    respuesta = await fetch(`/api${ruta}`, { ...init, credentials: 'same-origin' })
  } catch (falla) {
    if (init.signal?.aborted) throw falla
    throw new ErrorApi(0)
  }
  if (!respuesta.ok) {
    const cuerpo = (await respuesta.json().catch(() => ({}))) as { codigo?: string }
    throw new ErrorApi(respuesta.status, cuerpo.codigo)
  }
  try {
    return (await respuesta.json()) as T
  } catch {
    throw new ErrorApi(0)
  }
}

const enviar = (ruta: string, cuerpo: unknown) =>
  pedir<Corte>(ruta, {
    method: 'POST', body: JSON.stringify(cuerpo), headers: { 'Content-Type': 'application/json' },
  })

export const yo = (senal?: AbortSignal) => pedir<{ rol: string }>('/auth/yo', { signal: senal })
export const leer = (fecha: string, senal?: AbortSignal) =>
  pedir<Corte>(`/caja/corte${fecha ? `?fecha=${fecha}` : ''}`, { signal: senal })
export const abrir = (fecha: string, fondo: number) => enviar('/caja/apertura', { fecha, fondo_centavos: fondo })
export const cerrar = (corte: Corte, contado: { forma: Forma; contado_centavos: number }[], nota: string) =>
  enviar('/caja/corte', { fecha: corte.fecha, version: corte.version, contado, nota: nota.trim() || null })

const MENSAJES: Record<string, string> = {
  corte_cerrado: 'Ese corte ya estaba cerrado. Esto es lo que quedó registrado.',
  corte_cambio: 'Entró un movimiento mientras contabas. Revisa las diferencias antes de cerrar.',
  caja_ya_abierta: 'La caja de hoy ya tenía fondo. Este es el que quedó registrado.',
  cambio_el_dia: 'Ya es otro día y el fondo no se guardó. Revisa la fecha y vuelve a abrir la caja.',
  falta_nota: 'Explica la diferencia en la nota.',
  contado_incompleto: 'Escribe lo contado en cada forma de pago. Si no hay nada, escribe 0.',
  ocupado: 'Otra persona está registrando en la caja. Inténtalo de nuevo.',
}

export function mensaje(falla: unknown): string {
  if (!(falla instanceof ErrorApi)) return 'Algo falló. Inténtalo de nuevo.'
  if (falla.dudoso) return 'No hubo respuesta. Vuelve a intentarlo: si ya se había registrado, no se repite.'
  if (falla.estado === 403) return 'Tu rol no permite hacer esto.'
  if (falla.estado === 401) return 'Tu sesión terminó. Vuelve a entrar.'
  return MENSAJES[falla.codigo] ?? 'Revisa los datos e inténtalo de nuevo.'
}

const larga = new Intl.DateTimeFormat('es-MX', {
  timeZone: 'America/Mexico_City', weekday: 'long', day: 'numeric', month: 'long', year: 'numeric',
})
/** Una fecha sin hora se lee a mediodía: a medianoche UTC en México sería el día anterior. */
export const diaLargo = (fecha: string) => larga.format(new Date(`${fecha}T18:00:00Z`))

const reloj = new Intl.DateTimeFormat('es-MX', {
  timeZone: 'America/Mexico_City', hour: 'numeric', minute: '2-digit',
})
export const hora = (iso: string) => reloj.format(new Date(iso))
