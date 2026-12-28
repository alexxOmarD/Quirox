// Tiempo real (QRX-010): WebSocket y, mientras esté caído, sondeo de GET /api/eventos cada 2 s.
// Contrato en docs/contracts/eventos.md. Los eventos traen solo ids: la pantalla vuelve a pedir el recurso.

export type EventoTiempoReal = { evento_id: string; tipo: string; [dato: string]: unknown }
export type EstadoTiempoReal = 'conectando' | 'en-vivo' | 'sondeo' | 'sin-sesion'

type Opciones = {
  onEvento: (evento: EventoTiempoReal) => void
  onEstado?: (estado: EstadoTiempoReal) => void
}

const SONDEO_MS = 2000
const ESPERA_INICIAL_MS = 1000
const ESPERA_MAXIMA_MS = 30000
const VISTOS_MAXIMOS = 500

/** Abre la conexión y la mantiene sola. Devuelve la función que la cierra. */
export function conectarTiempoReal({ onEvento, onEstado }: Opciones): () => void {
  let ws: WebSocket | null = null
  let temporizadorSondeo: ReturnType<typeof setInterval> | undefined
  let temporizadorReconexion: ReturnType<typeof setTimeout> | undefined
  let espera = ESPERA_INICIAL_MS
  let cursor: string | null = null
  let cerrado = false
  const vistos = new Set<string>()

  let pausada = false

  const estado = (nuevo: EstadoTiempoReal) => onEstado?.(nuevo)

  // El servidor repite lo reciente a propósito (traslape) y un evento puede llegar por las dos vías.
  const entregar = (evento: EventoTiempoReal) => {
    if (vistos.has(evento.evento_id)) return
    vistos.add(evento.evento_id)
    if (vistos.size > VISTOS_MAXIMOS) vistos.delete(vistos.values().next().value as string)
    onEvento(evento)
  }

  const consultar = async () => {
    const consulta = cursor ? `?desde=${encodeURIComponent(cursor)}` : ''
    try {
      const respuesta = await fetch(`/api/eventos${consulta}`, { credentials: 'same-origin' })
      if (respuesta.status === 401) {
        if (!cerrado) pausada = true // dos consultas a la vez pueden traer dos 401
        detener()
        estado('sin-sesion')
        return
      }
      if (!respuesta.ok) return
      const cuerpo = (await respuesta.json()) as { eventos: EventoTiempoReal[]; cursor: string }
      cuerpo.eventos.forEach(entregar)
      cursor = cuerpo.cursor
    } catch {
      // Sin red: se reintenta en el siguiente ciclo.
    }
  }

  const empezarSondeo = () => {
    if (temporizadorSondeo !== undefined) return
    estado('sondeo')
    void consultar()
    // Una pestaña oculta no sondea: el sondeo cuenta como actividad y mantendría viva la sesión.
    temporizadorSondeo = setInterval(() => {
      if (!document.hidden) void consultar()
    }, SONDEO_MS)
  }

  const pararSondeo = () => {
    clearInterval(temporizadorSondeo)
    temporizadorSondeo = undefined
  }

  const abrir = () => {
    if (cerrado) return
    // Si ya se está sondeando, no se vuelve a «conectando»: el estado sigue siendo el real.
    estado(temporizadorSondeo === undefined ? 'conectando' : 'sondeo')
    const protocolo = window.location.protocol === 'https:' ? 'wss' : 'ws'
    const socket = new WebSocket(`${protocolo}://${window.location.host}/api/ws`)
    ws = socket
    socket.onmessage = (mensaje: MessageEvent<string>) => {
      let dato: EventoTiempoReal | { tipo: 'conectado' }
      try {
        dato = JSON.parse(mensaje.data) as typeof dato
      } catch {
        return // un cuadro mal formado se ignora
      }
      if (dato.tipo === 'conectado') {
        espera = ESPERA_INICIAL_MS
        pararSondeo()
        estado('en-vivo')
        // Lo que pasó mientras estaba caído llega por una última consulta.
        void consultar()
        return
      }
      if (typeof (dato as EventoTiempoReal).evento_id === 'string') entregar(dato as EventoTiempoReal)
    }
    socket.onclose = () => {
      if (cerrado || ws !== socket) return
      empezarSondeo()
      temporizadorReconexion = setTimeout(abrir, espera)
      espera = Math.min(espera * 2, ESPERA_MAXIMA_MS)
    }
  }

  const detener = () => {
    cerrado = true
    clearTimeout(temporizadorReconexion)
    pararSondeo()
    ws?.close()
  }

  // Al volver a la pestaña se recupera lo que pasó mientras estaba oculta.
  const alVolver = () => {
    if (!document.hidden && !cerrado) void consultar()
  }
  document.addEventListener('visibilitychange', alVolver)

  // La sesión terminó y la misma persona volvió a entrar: sigue desde el último cursor.
  const alRecuperar = () => {
    if (!pausada) return
    pausada = cerrado = false
    void consultar()
    abrir()
  }
  window.addEventListener('quirox:sesion-recuperada', alRecuperar)

  void consultar() // trae el cursor inicial: la hora de la base, sin historia
  abrir()
  return () => {
    document.removeEventListener('visibilitychange', alVolver)
    window.removeEventListener('quirox:sesion-recuperada', alRecuperar)
    detener()
  }
}
