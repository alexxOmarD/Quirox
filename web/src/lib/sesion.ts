// Quién está dentro (QRX-043). La sesión vive en una cookie que el código no puede leer: aquí solo se
// guarda, en memoria, lo que respondió el servidor. Nada de esto va al almacenamiento del navegador.
import { useSyncExternalStore } from 'react'

export type Usuario = { id: string; nombre: string; rol: 'medico' | 'asistente' }

export type Sesion =
  | { tipo: 'comprobando' }
  | { tipo: 'sin-red' }
  | { tipo: 'fuera' }
  /** El médico que aún no tiene segundo paso solo puede activarlo (spec 001, T1). */
  | { tipo: 'activar'; usuario: Usuario }
  | { tipo: 'dentro'; usuario: Usuario }
  /** Terminó a media captura: la pantalla sigue montada debajo para no perder lo escrito. */
  | { tipo: 'vencida'; usuario: Usuario }

/** Avisa a lo que se detuvo al terminar la sesión (tiempo real) que ya puede seguir. */
export const SESION_RECUPERADA = 'quirox:sesion-recuperada'

export class ErrorEntrada extends Error {
  estado: number
  espera: number

  constructor(estado: number, espera = 0) {
    super(`${estado}`)
    this.estado = estado
    this.espera = espera
  }
}

let actual: Sesion = { tipo: 'comprobando' }
let turno = 0
const oyentes = new Set<() => void>()
const canal = 'BroadcastChannel' in window ? new BroadcastChannel('quirox-sesion') : null
const pedir = window.fetch.bind(window)

function poner(nueva: Sesion) {
  const antes = 'usuario' in actual ? actual.usuario.id : null
  const seFue = antes !== null && (nueva.tipo === 'fuera' || ('usuario' in nueva && nueva.usuario.id !== antes))
  const volvio = actual.tipo === 'vencida' && nueva.tipo === 'dentro'
  actual = nueva
  // Quien entre después empieza en su agenda, no en el paciente que la persona anterior tenía abierto.
  if (seFue) window.location.hash = '#/'
  oyentes.forEach((avisar) => avisar())
  if (!volvio) return
  window.dispatchEvent(new Event(SESION_RECUPERADA))
  // Lo que reintenta guardar cuando vuelve la señal (la nota de consulta) también quedó pendiente aquí.
  window.dispatchEvent(new Event('online'))
}

const suscribir = (avisar: () => void) => {
  oyentes.add(avisar)
  return () => oyentes.delete(avisar)
}
export const useSesion = () => useSyncExternalStore(suscribir, () => actual)

/** `/yo` responde aunque falte el segundo paso; cualquier otra ruta del médico lo dice con un 403. */
async function faltaSegundoPaso(usuario: Usuario): Promise<boolean> {
  if (usuario.rol !== 'medico') return false
  const respuesta = await pedir('/api/pendientes', { credentials: 'same-origin' })
  if (respuesta.status !== 403) return false
  const { detail } = (await respuesta.json().catch(() => ({}))) as { detail?: unknown }
  return typeof detail === 'string' && detail.includes('dos pasos')
}

/** Pregunta al servidor quién está dentro. La última pregunta manda sobre las anteriores. */
export async function comprobar(): Promise<void> {
  const mio = ++turno
  let nueva: Sesion
  try {
    const respuesta = await pedir('/api/auth/yo', { credentials: 'same-origin' })
    if (respuesta.status === 401) {
      nueva = 'usuario' in actual && actual.tipo !== 'activar' ? { tipo: 'vencida', usuario: actual.usuario } : { tipo: 'fuera' }
    } else if (respuesta.ok) {
      const usuario = (await respuesta.json()) as Usuario
      nueva = { tipo: (await faltaSegundoPaso(usuario)) ? 'activar' : 'dentro', usuario }
    } else throw new ErrorEntrada(respuesta.status)
  } catch {
    // Sin respuesta no se saca a nadie: solo importa si todavía no se sabía quién era.
    if (mio === turno && !('usuario' in actual) && actual.tipo !== 'fuera') poner({ tipo: 'sin-red' })
    return
  }
  if (mio === turno) poner(nueva)
}

export function reintentar() {
  poner({ tipo: 'comprobando' })
  void comprobar()
}

type Credenciales = { correo: string; contrasena: string } | { boleto: string; codigo: string }

/** Devuelve el boleto si falta el segundo paso; si no, ya está dentro. */
export async function entrar(credenciales: Credenciales): Promise<string | null> {
  let respuesta: Response
  try {
    respuesta = await pedir('/api/auth/login', {
      method: 'POST',
      credentials: 'same-origin',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(credenciales),
    })
  } catch {
    throw new ErrorEntrada(0)
  }
  if (!respuesta.ok) throw new ErrorEntrada(respuesta.status, Number(respuesta.headers.get('Retry-After')) || 0)
  const { boleto } = (await respuesta.json()) as { boleto: string | null }
  if (boleto) return boleto
  await comprobar()
  if (!('usuario' in actual) || actual.tipo === 'vencida') throw new ErrorEntrada(0)
  canal?.postMessage('entro')
  return null
}

/** `false`: no se pudo avisar al servidor, así que la sesión sigue abierta. */
export async function salir(): Promise<boolean> {
  try {
    const respuesta = await pedir('/api/auth/logout', { method: 'POST', credentials: 'same-origin' })
    if (!respuesta.ok && respuesta.status !== 401) return false
  } catch {
    return false
  }
  turno++
  poner({ tipo: 'fuera' })
  canal?.postMessage('salio')
  return true
}

if (canal) {
  canal.onmessage = ({ data }: MessageEvent<string>) => {
    if (data === 'salio') {
      turno++
      poner({ tipo: 'fuera' })
    } else if (actual.tipo !== 'activar') void comprobar() // ahí pueden estar los códigos de respaldo sin guardar
  }
}

/** Se cumple cuando la sesión vencida se resuelve; `true` si volvió a entrar la misma persona. */
function alResolver(): Promise<boolean> {
  if (actual.tipo !== 'vencida') return Promise.resolve(actual.tipo === 'dentro')
  const { id } = actual.usuario
  return new Promise((listo) => {
    const dejar = suscribir(() => {
      if (actual.tipo === 'vencida') return
      dejar()
      listo(actual.tipo === 'dentro' && actual.usuario.id === id)
    })
  })
}

let confirmando: Promise<void> | null = null
const confirmar = () => (confirmando ??= comprobar().finally(() => (confirmando = null)))

/** Activando el segundo paso no se usa `comprobar`: podría quitar de la vista los códigos de respaldo. */
async function confirmarActivacion() {
  const yo = await pedir('/api/auth/yo', { credentials: 'same-origin' }).catch(() => null)
  if (yo?.status === 401 && actual.tipo === 'activar') poner({ tipo: 'fuera' })
}

// Cada pantalla llama a `fetch` por su cuenta: este es el único punto por donde pasan todas. Un 401
// puede ser otra cosa (un código equivocado) o llegar tarde, así que primero se confirma con `/yo`.
// Una lectura espera a que la persona vuelva a entrar y se repite; una escritura nunca se repite sola.
window.fetch = async (entrada, opciones) => {
  const respuesta = await pedir(entrada, opciones)
  if (respuesta.status !== 401 || !('usuario' in actual)) return respuesta
  if (actual.tipo === 'activar') {
    await confirmarActivacion()
    return respuesta
  }
  if (actual.tipo === 'dentro') await confirmar()
  const lectura = typeof entrada === 'string' && (opciones?.method ?? 'GET') === 'GET' && !entrada.startsWith('/api/eventos')
  return lectura && (await alResolver()) ? pedir(entrada, opciones) : respuesta
}
