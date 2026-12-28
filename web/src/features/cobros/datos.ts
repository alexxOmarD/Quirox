// Acceso al libro de cargos y pagos (QRX-022). Todo el dinero viaja en centavos enteros.

export type Pagador = 'paciente' | 'aseguradora'
export type Forma = 'efectivo' | 'tarjeta' | 'transferencia' | 'cheque'

export type Paciente = { id: string; nombre: string; telefono: string | null }

export type Linea = {
  id: string
  concepto: string
  cantidad: number
  precio_centavos: number
  responsable: Pagador
  revierte_id: string | null
  vigente: boolean
  saldo_centavos: number
  motivo: string | null
  registrada_por: string
  creada_en: string
}

export type Cargo = {
  id: string
  origen_tipo: 'consulta' | 'cirugia'
  origen_titulo: string
  origen_fecha: string
  lineas: Linea[]
  total_centavos: number
  saldo_centavos: number
}

export type Pago = {
  id: string
  pagador: Pagador
  forma: Forma
  monto_centavos: number
  referencia: string | null
  recibido_en: string
  recibido_por_nombre: string
  revierte_id: string | null
  motivo: string | null
  vigente: boolean
  sin_aplicar_centavos: number
}

export type Origen = {
  tipo: 'consulta' | 'cirugia'
  id: string
  titulo: string
  fecha: string
  cobrado: boolean
}

export type Cuenta = {
  paciente: { id: string; nombre: string }
  saldo_centavos: number
  por_responsable: { responsable: Pagador; saldo_centavos: number }[]
  a_favor: { pagador: Pagador; saldo_centavos: number }[]
  cargos: Cargo[]
  pagos: Pago[]
  origenes: Origen[]
}

export type Destino = { linea_id: string; monto_centavos: number }

export type LineaNueva = {
  concepto: string
  cantidad: number
  precio_centavos: number
  responsable: Pagador
}

export type PagoNuevo = {
  paciente_id: string
  pagador: Pagador
  forma: Forma
  monto_centavos: number
  referencia: string | null
  aplicaciones: Destino[]
}

export const PAGADORES: [Pagador, string][] = [['paciente', 'Paciente'], ['aseguradora', 'Aseguradora']]
export const FORMAS: [Forma, string][] = [
  ['efectivo', 'Efectivo'],
  ['tarjeta', 'Tarjeta'],
  ['transferencia', 'Transferencia'],
  ['cheque', 'Cheque'],
]

// --- Peticiones ---------------------------------------------------------------------------------

/** `estado` 0: no hubo respuesta, así que no se sabe si el servidor alcanzó a registrar. */
export class ErrorApi extends Error {
  estado: number
  codigo: string

  constructor(estado: number, codigo = '') {
    super(codigo || String(estado))
    this.estado = estado
    this.codigo = codigo
  }

  get dudoso() {
    return this.estado === 0 || (this.estado >= 500 && this.codigo !== 'ocupado')
  }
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

function enviar<T>(ruta: string, cuerpo: unknown, llave?: string): Promise<T> {
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (llave) headers['Idempotency-Key'] = llave
  return pedir<T>(ruta, { method: 'POST', body: JSON.stringify(cuerpo), headers })
}

export function buscar(q: string, senal?: AbortSignal): Promise<{ items: Paciente[]; total: number }> {
  const parametros = new URLSearchParams({ limite: '25' })
  if (q.trim()) parametros.set('q', q.trim())
  return pedir(`/pacientes?${parametros}`, { signal: senal })
}

export const yo = (senal?: AbortSignal) => pedir<{ rol: string }>('/auth/yo', { signal: senal })
export const cuenta = (pacienteId: string, senal?: AbortSignal) =>
  pedir<Cuenta>(`/pacientes/${pacienteId}/estado-cuenta`, { signal: senal })
export const pagar = (pago: PagoNuevo, llave: string) => enviar('/pagos', pago, llave)
export const cobrar = (pacienteId: string, origen: Origen, lineas: LineaNueva[], llave: string) =>
  enviar('/cargos', { paciente_id: pacienteId, origen_tipo: origen.tipo, origen_id: origen.id, lineas }, llave)
export const aplicar = (pagoId: string, aplicaciones: Destino[], llave: string) =>
  enviar(`/pagos/${pagoId}/aplicaciones`, { aplicaciones }, llave)
export const revertirPago = (id: string, motivo: string, llave: string) =>
  enviar(`/pagos/${id}/revertir`, { motivo }, llave)
export const revertirLinea = (id: string, motivo: string) => enviar(`/lineas/${id}/revertir`, { motivo })

const MENSAJES: Record<string, string> = {
  pago_duplicado: 'Ese pago ya está registrado con la misma referencia. No se cobró otra vez.',
  corte_cerrado: 'Este intento no se registró: la caja de hoy ya se cerró. Revisa la cuenta y, si no aparece, regístralo mañana.',
  llave_reutilizada: 'El primer intento sí se había registrado. Cancela y revisa la cuenta antes de registrar otro.',
  falta_referencia: 'Escribe la referencia del pago.',
  linea_con_pagos: 'Ese concepto ya tiene pagos. Revierte primero el pago.',
  linea_no_vigente: 'Ese concepto ya fue revertido.',
  pago_no_vigente: 'Ese pago ya fue revertido.',
  ya_revertido: 'Ya estaba revertido.',
  pagador_no_coincide: 'Ese concepto lo paga alguien más.',
  aplicacion_excede_saldo: 'Es más de lo que falta por pagar en ese concepto.',
  aplicacion_excede_pago: 'Es más de lo que queda de ese pago.',
  ocupado: 'Otra persona está registrando en esta cuenta. Inténtalo de nuevo.',
}

export function mensaje(falla: unknown): string {
  if (!(falla instanceof ErrorApi)) return 'Algo falló. Inténtalo de nuevo.'
  if (falla.dudoso) return 'No hubo respuesta. Vuelve a intentarlo sin cambiar los datos: no se registra dos veces.'
  if (falla.estado === 403) return 'Tu rol no permite hacer esto.'
  if (falla.estado === 401) return 'Tu sesión terminó. Vuelve a entrar.'
  return MENSAJES[falla.codigo] ?? 'Revisa los datos e inténtalo de nuevo.'
}

// --- Dinero y fechas ----------------------------------------------------------------------------

export function dinero(centavos: number): string {
  const valor = Math.abs(centavos)
  const pesos = Math.trunc(valor / 100).toLocaleString('es-MX')
  return `${centavos < 0 ? '-' : ''}$${pesos}.${String(valor % 100).padStart(2, '0')}`
}

/** Pesos escritos a mano → centavos, dígito por dígito. `null` si no es una cantidad clara. */
export function centavos(texto: string): number | null {
  const limpio = texto.trim().replace(/^\$\s*/, '')
  const partes = /^(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?$/.exec(limpio)
  if (!partes) return null
  const total = Number(partes[1].replaceAll(',', '') + (partes[2] ?? '').padEnd(2, '0'))
  return Number.isSafeInteger(total) && total <= 100_000_000_000 ? total : null
}

const fecha = new Intl.DateTimeFormat('es-MX', {
  timeZone: 'America/Mexico_City', day: 'numeric', month: 'short', year: 'numeric',
})
export const dia = (iso: string) => fecha.format(new Date(iso))

/** Reparte lo que queda de un pago entre lo pendiente de quien pagó, de lo más antiguo a lo nuevo. */
export function repartir(pago: Pago, cargos: Cargo[]): Destino[] {
  let libre = pago.sin_aplicar_centavos
  const destinos: Destino[] = []
  for (const linea of [...cargos].reverse().flatMap((c) => c.lineas)) {
    const monto = Math.min(libre, linea.saldo_centavos)
    if (linea.responsable !== pago.pagador || monto <= 0) continue
    destinos.push({ linea_id: linea.id, monto_centavos: monto })
    libre -= monto
  }
  return destinos.slice(0, 100)
}
