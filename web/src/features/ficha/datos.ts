// Acceso a la ficha del paciente (QRX-026). La arma el servidor; aquí solo se le pone palabras.
import type { EventoTiempoReal } from '../../lib/realtime'
import type { Estado, Tono } from '../../lib/ui'
import { ErrorApi } from '../cobros/datos'

export type Tipo =
  | 'solicitud' | 'cita' | 'consulta' | 'adenda' | 'receta' | 'cirugia'
  | 'seguro' | 'documento' | 'factura' | 'cargo' | 'pago'

export type Evento = {
  id: string
  tipo: Tipo
  fecha: string
  titulo: string
  detalle: string | null
  estado: string | null
  monto_centavos: number | null
  capturado_por: string | null
  por_el_paciente: boolean
  revisado_por: string | null
}

export type Ficha = {
  paciente: {
    id: string
    nombre: string
    nacimiento: string | null
    telefono: string | null
    alergias: string[]
    antecedentes: string | null
    aseguradoras: string[]
  }
  saldo: { total_centavos: number; aseguradora_centavos: number; a_favor_centavos: number }
  eventos: Evento[]
}

export async function pedirFicha(id: string, senal: AbortSignal): Promise<Ficha> {
  const respuesta = await fetch(`/api/pacientes/${encodeURIComponent(id)}/ficha`, { credentials: 'same-origin', signal: senal })
  if (!respuesta.ok) throw new ErrorApi(respuesta.status)
  return (await respuesta.json()) as Ficha
}

/** Los eventos de cita viajan sin paciente: ante la duda se vuelve a pedir la ficha. */
export const leToca = (evento: EventoTiempoReal, paciente: string) =>
  evento.paciente_id === undefined ? evento.tipo.startsWith('cita.') : evento.paciente_id === paciente

/** Un estado que ya conoce el kit se muestra con su insignia; los demás, con texto y tono. */
type Insignia = { estado: Estado } | { texto: string; tono: Tono }

const CANCELADA: Insignia = { estado: 'cancelada' }
const BORRADOR: Insignia = { estado: 'borrador' }
const insignias: Partial<Record<Tipo, Record<string, Insignia>>> = {
  solicitud: {
    nueva: { estado: 'por_revisar' },
    convertida: { texto: 'Atendida', tono: 'ok' },
    descartada: { texto: 'Descartada', tono: 'neutral' },
  },
  cita: {
    por_confirmar: { estado: 'por_confirmar' },
    confirmada: { estado: 'confirmada' },
    atendida: { texto: 'Atendida', tono: 'ok' },
    cancelada: CANCELADA,
  },
  consulta: { borrador: BORRADOR, firmada: { estado: 'firmada' } },
  receta: { emitida: { texto: 'Emitida', tono: 'ok' }, cancelada: CANCELADA },
  cirugia: {
    programado: { texto: 'Programada', tono: 'neutral' },
    realizado: { texto: 'Realizada', tono: 'ok' },
    cancelado: CANCELADA,
  },
  seguro: {
    borrador: BORRADOR,
    documentos_pendientes: { texto: 'Faltan documentos', tono: 'warn' },
    enviado: { texto: 'Enviado', tono: 'neutral' },
    en_revision: { texto: 'En revisión', tono: 'neutral' },
    autorizado: { texto: 'Autorizado', tono: 'ok' },
    rechazado: { texto: 'Rechazado', tono: 'bad' },
    pagado: { texto: 'Pagado', tono: 'ok' },
    cerrado: { texto: 'Cerrado', tono: 'neutral' },
  },
  documento: {
    por_revisar: { estado: 'por_revisar' },
    confirmado: { estado: 'revisado' },
    rechazado: { texto: 'Rechazado', tono: 'bad' },
  },
  pago: { revertido: { texto: 'Revertido', tono: 'bad' }, reverso: { texto: 'Reverso', tono: 'neutral' } },
}

export const insigniaDe = (e: Evento) => (e.estado ? insignias[e.tipo]?.[e.estado] : undefined)

/** Quién lo capturó; si no quedó registro se dice, nunca se supone. */
export function autoria(e: Evento): string {
  const quien = e.por_el_paciente
    ? e.tipo === 'solicitud' ? 'Llegó por el formulario web' : 'Lo mandó el paciente'
    : e.capturado_por ? `Capturó ${e.capturado_por}` : 'Sin registro de quién lo capturó'
  return e.revisado_por ? `${quien} · Revisó ${e.revisado_por}` : quien
}

// La hora del consultorio, no la del aparato: igual que en Cobros.
const timeZone = 'America/Mexico_City'
const conAnio = new Intl.DateTimeFormat('es-MX', { timeZone, day: 'numeric', month: 'short', year: 'numeric' })
const sinAnio = new Intl.DateTimeFormat('es-MX', { timeZone, day: 'numeric', month: 'short' })
const anio = new Intl.DateTimeFormat('es-MX', { timeZone, year: 'numeric' })
const hora = new Intl.DateTimeFormat('es-MX', { timeZone, hour: 'numeric', minute: '2-digit' })

export function cuando(e: Evento): { dia: string; hora?: string } {
  const fecha = new Date(e.fecha)
  const dia = (anio.format(fecha) === anio.format(new Date()) ? sinAnio : conAnio).format(fecha)
  return e.tipo === 'cita' || e.tipo === 'cirugia' ? { dia, hora: hora.format(fecha) } : { dia }
}

/** `1990-05-02` es un día, no un instante: a mediodía UTC no se recorre. */
export const nacio = (dia: string) => conAnio.format(new Date(`${dia}T12:00:00Z`))
