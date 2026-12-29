// Quién está dentro (QRX-043). La sesión vive en una cookie que el código no puede leer: aquí solo se
// guarda, en memoria, lo que respondió el servidor. Nada de esto va al almacenamiento del navegador.
import { useSyncExternalStore } from 'react'

export type Usuario = { id: string; nombre: string; rol: 'medico' | 'asistente'; falta_segundo_paso: boolean }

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

const idDe = (s: Sesion) => ('usuario' in s ? s.usuario.id : null)

/** Lo que alguien escribe o dicta y todavía no llega al servidor. */
type Escrito = {
  pendiente: () => boolean
  guardar: () => Promise<unknown>
  /** Se intentó guardar para salir y no se pudo: la pantalla lo dice. */
  noSeGuardo?: () => void
  /** Ya no es de quien está dentro: no se vuelve a enviar. */
  soltar: () => void
}
const escritos = new Set<Escrito>()
let perdido = false
const hayEscrito = () => [...escritos].some((e) => e.pendiente())

/** Mientras esté registrado, salir lo guarda antes y otra persona no puede enviarlo. */
export function cuidarEscrito(escrito: Escrito): () => void {
  escritos.add(escrito)
  return () => void escritos.delete(escrito)
}

/** Cambió si hay algo pendiente: la pantalla de entrada lo muestra. */
export const avisarEscrito = () => oyentes.forEach((avisar) => avisar())

function poner(nueva: Sesion) {
  const antes = idDe(actual)
  const seFue = antes !== null && (nueva.tipo === 'fuera' || ('usuario' in nueva && nueva.usuario.id !== antes))
  const volvio = actual.tipo === 'vencida' && nueva.tipo === 'dentro' && !seFue
  if (seFue) {
    if (hayEscrito()) perdido = true
    // Antes de avisar a las pantallas: al desmontarse intentan guardar, y ya sería con otra sesión.
    escritos.forEach((e) => e.soltar())
  }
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
export const sesionVencida = () => actual.tipo === 'vencida'
export const useHayEscrito = () => useSyncExternalStore(suscribir, hayEscrito)
/** Quedó texto de la sesión anterior que ya no se pudo guardar. */
export const useTextoPerdido = () => useSyncExternalStore(suscribir, () => perdido)
export function olvidarTextoPerdido() {
  perdido = false
  oyentes.forEach((avisar) => avisar())
}

/** Pregunta al servidor quién está dentro. La última pregunta manda; `false`: no se pudo saber. */
export async function comprobar(): Promise<boolean> {
  const mio = ++turno
  let nueva: Sesion
  try {
    const respuesta = await pedir('/api/auth/yo', { credentials: 'same-origin' })
    if (respuesta.status === 401) {
      // Las demás pestañas deben enterarse antes de que otra persona entre en esta.
      if (actual.tipo !== 'vencida' && actual.tipo !== 'fuera') canal?.postMessage('vencio')
      nueva = 'usuario' in actual && actual.tipo !== 'activar' ? { tipo: 'vencida', usuario: actual.usuario } : { tipo: 'fuera' }
    } else if (respuesta.ok) {
      const usuario = (await respuesta.json()) as Usuario
      nueva = { tipo: usuario.falta_segundo_paso ? 'activar' : 'dentro', usuario }
    } else throw new ErrorEntrada(respuesta.status)
  } catch {
    // Sin respuesta no se saca a nadie: solo importa si todavía no se sabía quién era.
    if (mio === turno && !('usuario' in actual) && actual.tipo !== 'fuera') poner({ tipo: 'sin-red' })
    return false
  }
  if (mio === turno) poner(nueva)
  return true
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
  canal?.postMessage('entro') // aunque lo anterior fallara: la cookie ya cambió para todas las pestañas
  if (!('usuario' in actual) || actual.tipo === 'vencida') throw new ErrorEntrada(0)
  return null
}

const ESPERA_MS = 8000
const pausa = (ms: number) => new Promise<void>((listo) => setTimeout(listo, ms))

async function guardarAqui(): Promise<boolean> {
  const porGuardar = [...escritos].filter((e) => e.pendiente()).map((e) => e.guardar())
  await Promise.race([Promise.allSettled(porGuardar), pausa(ESPERA_MS)])
  escritos.forEach((e) => e.pendiente() && e.noSeGuardo?.())
  return !hayEscrito()
}

// Las demás pestañas comparten la sesión: solo contesta la que tiene algo sin guardar, primero «voy»
// y después cómo le fue. Nunca viaja el texto.
type Aviso = { pide: string } | { para: string; de: string; estado: 'voy' | 'listo' | 'falta' }
const entrePestanas = 'BroadcastChannel' in window ? new BroadcastChannel('quirox-sin-guardar') : null
const estaPestana = Math.random().toString(36).slice(2)

async function guardarEnOtras(): Promise<boolean> {
  if (!entrePestanas) return true
  const pide = Math.random().toString(36).slice(2)
  const respuestas = new Map<string, string>()
  const oir = ({ data }: MessageEvent<Aviso>) => {
    if ('para' in data && data.para === pide) respuestas.set(data.de, data.estado)
  }
  entrePestanas.addEventListener('message', oir)
  entrePestanas.postMessage({ pide })
  await pausa(300)
  for (let i = 0; i < ESPERA_MS / 100 && [...respuestas.values()].includes('voy'); i++) await pausa(100)
  entrePestanas.removeEventListener('message', oir)
  return [...respuestas.values()].every((estado) => estado === 'listo')
}

entrePestanas?.addEventListener('message', ({ data }: MessageEvent<Aviso>) => {
  if (!('pide' in data) || !hayEscrito()) return
  const contestar = (estado: 'voy' | 'listo' | 'falta') =>
    entrePestanas.postMessage({ para: data.pide, de: estaPestana, estado })
  contestar('voy')
  void guardarAqui().then((listo) => contestar(listo ? 'listo' : 'falta'))
})

/** `sin-red`, `sin-guardar` y `otra-pestana` (lo que falta está allá): la sesión sigue abierta. `vencida`: terminó con texto sin guardar, y
 * la pantalla de entrada deja elegir. */
export type Salida = 'listo' | 'sin-red' | 'sin-guardar' | 'otra-pestana' | 'vencida'

export async function salir(aunqueSePierda = false): Promise<Salida> {
  if (!aunqueSePierda) {
    const [, otras] = await Promise.all([guardarAqui(), guardarEnOtras()])
    if (!otras || hayEscrito()) {
      if (sesionVencida()) return 'vencida'
      return hayEscrito() ? 'sin-guardar' : 'otra-pestana'
    }
  }
  try {
    const respuesta = await pedir('/api/auth/logout', { method: 'POST', credentials: 'same-origin' })
    if (!respuesta.ok && respuesta.status !== 401) return 'sin-red'
  } catch {
    return 'sin-red'
  }
  turno++
  if (aunqueSePierda) escritos.forEach((e) => e.soltar()) // lo decidió: no hace falta avisarle
  poner({ tipo: 'fuera' })
  canal?.postMessage('salio')
  return 'listo'
}

if (canal) {
  canal.onmessage = ({ data }: MessageEvent<string>) => {
    if (data === 'salio') {
      turno++
      poner({ tipo: 'fuera' })
    } else if (data === 'vencio') {
      if (actual.tipo === 'dentro') void revisar()
    } else if (actual.tipo !== 'activar') {
      // Activando pueden estar a la vista los códigos de respaldo sin guardar. Fuera de eso, si no se
      // logra saber quién entró, se tapa: la cookie ya puede ser de otra persona.
      void revisar(true).then((seSupo) => {
        if (!seSupo && actual.tipo === 'dentro') poner({ tipo: 'vencida', usuario: actual.usuario })
      })
    }
  }
}

let revisando: Promise<boolean> | null = null
/** `otraVez`: no sirve la pregunta que ya iba en camino, porque pudo salir antes del cambio. */
function revisar(otraVez = false): Promise<boolean> {
  if (revisando && !otraVez) return revisando
  const esta = comprobar().finally(() => {
    if (revisando === esta) revisando = null
  })
  return (revisando = esta)
}

// En otra pestaña pudieron volver a entrar mientras esta no tenía señal.
const alRegresar = () => {
  if (!document.hidden && sesionVencida()) void revisar()
}
window.addEventListener('online', alRegresar)
document.addEventListener('visibilitychange', alRegresar)

/** Se cumple cuando la sesión vencida se resuelve; `true` si sigue o volvió la persona `id`. */
function alResolver(id: string | null): Promise<boolean> {
  if (actual.tipo !== 'vencida') return Promise.resolve(actual.tipo === 'dentro' && idDe(actual) === id)
  return new Promise((listo) => {
    const dejar = suscribir(() => {
      if (actual.tipo === 'vencida') return
      dejar()
      listo(actual.tipo === 'dentro' && actual.usuario.id === id)
    })
  })
}

/** Activando el segundo paso no se usa `comprobar`: podría quitar de la vista los códigos de respaldo. */
async function confirmarActivacion() {
  const yo = await pedir('/api/auth/yo', { credentials: 'same-origin' }).catch(() => null)
  if (yo?.status === 401 && actual.tipo === 'activar') poner({ tipo: 'fuera' })
}

// Cada pantalla llama a `fetch` por su cuenta: este es el único punto por donde pasan todas. Un 401
// puede ser otra cosa (un código equivocado) o llegar tarde, así que primero se confirma con `/yo`.
// Una lectura espera a que la persona vuelva a entrar y se repite; una escritura nunca se repite sola.
// Con la sesión vencida, o si cambió la persona, una escritura ni siquiera sale: iría con la cookie
// de quien acaba de entrar.
const PUBLICA = /^\/api\/(invitaciones\/aceptar|ligas\/|solicitudes$)/
window.fetch = async (entrada, opciones) => {
  const quien = idDe(actual)
  const escritura = typeof entrada === 'string' && (opciones?.method ?? 'GET') !== 'GET' && !PUBLICA.test(entrada)
  if (escritura && quien !== null) {
    while (revisando) await revisando
    if (sesionVencida() || idDe(actual) !== quien) return Response.json({ detail: 'inicia sesión' }, { status: 401 })
  }
  const respuesta = await pedir(entrada, opciones)
  if (respuesta.status !== 401 || !('usuario' in actual)) return respuesta
  if (actual.tipo === 'activar') {
    await confirmarActivacion()
    return respuesta
  }
  if (actual.tipo === 'dentro') await revisar()
  const lectura = typeof entrada === 'string' && (opciones?.method ?? 'GET') === 'GET' && !entrada.startsWith('/api/eventos')
  return lectura && (await alResolver(quien)) ? pedir(entrada, opciones) : respuesta
}
