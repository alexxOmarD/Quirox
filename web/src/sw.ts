// Avisos al teléfono (QRX-027). El service worker de la app (vite-plugin-pwa) carga este archivo con
// `importScripts`, por eso no importa nada: debe quedar como un script suelto.
type AlTocar = Event & { notification: Notification; waitUntil(p: Promise<unknown>): void }
type AlLlegar = Event & { data: { json(): unknown } | null; waitUntil(p: Promise<unknown>): void }
type Ventana = { focus(): Promise<Ventana>; navigate(url: string): Promise<Ventana | null> }
type Trabajador = EventTarget & {
  registration: ServiceWorkerRegistration
  clients: {
    matchAll(o: { type: 'window'; includeUncontrolled: boolean }): Promise<Ventana[]>
    openWindow(url: string): Promise<Ventana | null>
  }
}

{
  const trabajador = globalThis as unknown as Trabajador

  trabajador.addEventListener('push', (evento) => {
    const llegada = evento as AlLlegar
    let aviso: { titulo?: string; cuerpo?: string; url?: string } = {}
    try {
      aviso = (llegada.data?.json() ?? {}) as typeof aviso
    } catch {
      // Un aviso ilegible también se enseña: si no, el navegador puede quitar el permiso.
    }
    llegada.waitUntil(
      trabajador.registration.showNotification(aviso.titulo ?? 'Quirox', {
        body: aviso.cuerpo ?? 'Hay algo nuevo en tu consultorio.',
        icon: '/icons/icono-192.png',
        lang: 'es-MX',
        data: { url: aviso.url },
      }),
    )
  })

  trabajador.addEventListener('notificationclick', (evento) => {
    const toque = evento as AlTocar
    toque.notification.close()
    const pedida = (toque.notification.data as { url?: string } | null)?.url
    // Solo pantallas de la app.
    const url = pedida?.startsWith('/#/') ? pedida : '/'
    toque.waitUntil(
      trabajador.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(async ([abierta]) => {
        if (!abierta) return trabajador.clients.openWindow(url)
        await abierta.focus().catch(() => undefined) // sin enfocarla, igual se le cambia la pantalla
        // Cambia solo el hash: la app no se recarga.
        return abierta.navigate(url).catch(() => trabajador.clients.openWindow(url))
      }),
    )
  })
}
