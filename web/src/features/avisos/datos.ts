// Instalar la app y recibir avisos en este aparato (QRX-027).
import { useCallback, useEffect, useState } from 'react'

type EventoInstalar = Event & { prompt(): Promise<{ outcome: 'accepted' | 'dismissed' }> }

export type Avisos =
  | 'comprobando'
  /** El iPhone solo permite avisos a la app instalada en la pantalla de inicio. */
  | 'falta-instalar'
  | 'sin-soporte'
  | 'sin-servidor'
  | 'error'
  | 'bloqueados'
  | 'apagados'
  | 'activos'

export const esIphone =
  /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.userAgent.includes('Mac') && navigator.maxTouchPoints > 1)
const estaInstalada = () =>
  window.matchMedia('(display-mode: standalone)').matches || (navigator as { standalone?: boolean }).standalone === true

// El navegador ofrece instalar una sola vez, casi siempre antes de que se abra esta pantalla.
let oferta: EventoInstalar | null = null
const oyentes = new Set<() => void>()
function ponerOferta(nueva: EventoInstalar | null) {
  oferta = nueva
  oyentes.forEach((f) => f())
}
window.addEventListener('beforeinstallprompt', (e) => {
  e.preventDefault()
  ponerOferta(e as EventoInstalar)
})
window.addEventListener('appinstalled', () => ponerOferta(null))

export function useInstalar() {
  const [, repintar] = useState(0)
  useEffect(() => {
    const f = () => repintar((n) => n + 1)
    oyentes.add(f)
    return () => void oyentes.delete(f)
  }, [])
  const instalar = async () => {
    await oferta?.prompt()
    ponerOferta(null) // el navegador no deja usarla dos veces
  }
  return { instalada: estaInstalada(), instalar: oferta ? instalar : null }
}

const enviar = (ruta: string, cuerpo: object) =>
  fetch(`/api/push/${ruta}`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(cuerpo),
  })

async function llaveDelServidor(): Promise<string | null> {
  const respuesta = await fetch('/api/push', { credentials: 'same-origin' })
  if (!respuesta.ok) throw new Error(String(respuesta.status))
  return ((await respuesta.json()) as { llave_publica: string | null }).llave_publica
}

const aBytes = (b64: string) => Uint8Array.from(atob(b64.replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0))
function mismaLlave(s: PushSubscription, llave: string) {
  const usada = s.options.applicationServerKey
  return usada !== null && String(new Uint8Array(usada)) === String(aBytes(llave))
}

/** Suscribe este navegador y lo liga a quien tiene la sesión. */
async function ligar(registro: ServiceWorkerRegistration, llave: string): Promise<boolean> {
  const pedir = () => registro.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: aBytes(llave) })
  const guardar = (s: PushSubscription) => {
    const { endpoint, keys } = s.toJSON()
    return enviar('suscripcion', { endpoint, p256dh: keys?.p256dh, auth: keys?.auth })
  }
  let actual = await registro.pushManager.getSubscription()
  if (actual && !mismaLlave(actual, llave)) {
    await actual.unsubscribe()
    actual = null
  }
  actual ??= await pedir()
  const respuesta = await guardar(actual)
  if (respuesta.status !== 409) return respuesta.ok
  // Este aparato avisaba a otro consultorio: con una dirección nueva, la anterior deja de servir.
  await actual.unsubscribe()
  return (await guardar(await pedir())).ok
}

/** Quien entra en este aparato es quien recibe sus avisos: se vuelve a ligar al abrir y al entrar. */
async function volverALigar() {
  if (!('serviceWorker' in navigator) || !('Notification' in window) || Notification.permission !== 'granted') return
  try {
    const registro = await navigator.serviceWorker.getRegistration()
    if (!registro?.pushManager || !(await registro.pushManager.getSubscription())) return
    const llave = await llaveDelServidor()
    if (llave) await ligar(registro, llave)
  } catch {
    // Sin red o sin sesión: se intenta otra vez al abrir o al entrar.
  }
}
void volverALigar()
if ('BroadcastChannel' in window) {
  // Lo anuncia lib/sesion.ts; también llega a esta misma pestaña.
  new BroadcastChannel('quirox-sesion').onmessage = ({ data }: MessageEvent<string>) => {
    if (data === 'entro') void volverALigar()
  }
}

/** En la primera visita el service worker tarda en registrarse; en desarrollo no existe. */
const trabajador = () =>
  Promise.race([navigator.serviceWorker.ready, new Promise<null>((listo) => setTimeout(() => listo(null), 8000))])

async function comprobar(): Promise<Avisos> {
  if (esIphone && !estaInstalada()) return 'falta-instalar'
  if (!('serviceWorker' in navigator) || !('PushManager' in window) || !('Notification' in window)) return 'sin-soporte'
  const registro = await trabajador()
  if (!registro) return 'sin-soporte'
  if ((await llaveDelServidor()) === null) return 'sin-servidor'
  if (Notification.permission === 'denied') return 'bloqueados'
  const suscrito = await registro.pushManager.getSubscription()
  return suscrito && Notification.permission === 'granted' ? 'activos' : 'apagados'
}

export function useAvisos() {
  const [estado, setEstado] = useState<Avisos>('comprobando')
  const [fallo, setFallo] = useState<string | null>(null)
  const [ocupado, setOcupado] = useState(false)

  const revisar = useCallback(() => comprobar().then(setEstado, () => setEstado('error')), [])
  useEffect(() => {
    void revisar()
    // Al volver de los ajustes del teléfono el permiso pudo cambiar.
    const alVolver = () => {
      if (!document.hidden) void revisar()
    }
    document.addEventListener('visibilitychange', alVolver)
    return () => document.removeEventListener('visibilitychange', alVolver)
  }, [revisar])

  async function hacer(accion: () => Promise<boolean>, mensaje: string) {
    setOcupado(true)
    setFallo(null)
    const listo = await accion().catch(() => false)
    if (!listo) setFallo(mensaje)
    await revisar()
    setOcupado(false)
  }

  const activar = () =>
    hacer(async () => {
      // Primero el permiso, sin esperar nada antes: Safari lo exige dentro del toque.
      if ((await Notification.requestPermission()) !== 'granted') return true
      const [registro, llave] = await Promise.all([navigator.serviceWorker.ready, llaveDelServidor()])
      if (llave && (await ligar(registro, llave))) return true
      // Si el servidor no la guardó, no se puede decir «Activos».
      await (await registro.pushManager.getSubscription())?.unsubscribe()
      return false
    }, 'No se pudieron activar los avisos. Revisa tu conexión e inténtalo de nuevo.')

  const apagar = () =>
    hacer(async () => {
      const registro = await navigator.serviceWorker.getRegistration()
      const actual = await registro?.pushManager.getSubscription()
      if (!actual) return true
      // Con darse de baja en el navegador ya no llega nada; que el servidor la olvide es limpieza.
      if (!(await actual.unsubscribe())) return false
      await enviar('baja', { endpoint: actual.endpoint }).catch(() => undefined)
      return true
    }, 'No se pudieron apagar los avisos. Inténtalo de nuevo.')

  return { estado, fallo, ocupado, activar, apagar, revisar }
}
