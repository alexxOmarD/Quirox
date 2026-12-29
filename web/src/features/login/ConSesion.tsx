import { useEffect, useState, type ReactNode } from 'react'
import { comprobar, reintentar, salir, useSesion, type Salida } from '../../lib/sesion'
import { Button, Surface } from '../../lib/ui'
import DosPasos from '../dos-pasos'
import { Entrada } from './Entrada'

/** Lo que va dentro solo se monta con una sesión: sin ella ninguna pantalla pide ni enseña nada. */
export function ConSesion({ children }: { children: ReactNode }) {
  const sesion = useSesion()
  useEffect(() => void comprobar(), [])

  if (sesion.tipo === 'fuera') return <Entrada />
  if (sesion.tipo === 'comprobando' || sesion.tipo === 'sin-red') {
    const sinRed = sesion.tipo === 'sin-red'
    return (
      <main className="mx-auto grid min-h-dvh w-full max-w-md content-center px-4 py-8">
        <Surface role={sinRed ? 'alert' : undefined} aria-busy={!sinRed}>
          <p className={sinRed ? 'mb-4 font-semibold' : 'text-text-2'}>{sinRed ? 'No se pudo abrir Quirox. Revisa tu conexión.' : 'Abriendo Quirox…'}</p>
          {sinRed && <Button onClick={reintentar}>Reintentar</Button>}
        </Surface>
      </main>
    )
  }
  if (sesion.tipo === 'activar') {
    return (
      <main className="mx-auto grid min-h-dvh max-w-5xl content-start gap-6 px-4 py-8 md:px-8">
        <DosPasos obligatorio />
        <div className="mx-auto w-full max-w-2xl"><CerrarSesion /></div>
      </main>
    )
  }
  const vencida = sesion.tipo === 'vencida'
  return (
    <>
      {/* `key`: si entra otra persona, todo se monta de nuevo y no queda nada de la anterior. */}
      <div key={sesion.usuario.id} inert={vencida} className={vencida ? 'invisible' : undefined}>{children}</div>
      {vencida && (
        // Opaco: el expediente no se queda a la vista en un aparato que nadie está usando. Taparlo no
        // basta al imprimir o guardar como PDF, donde el texto de abajo se conserva; por eso `invisible`.
        <div role="dialog" aria-modal="true" aria-label="Tu sesión terminó" className="fixed inset-0 z-50 overflow-y-auto bg-bg">
          <Entrada vencida />
        </div>
      )}
    </>
  )
}

function CerrarSesion() {
  const [salida, setSalida] = useState<Salida | null>(null)
  const irse = async (aunqueSePierda = false) => {
    setSalida(null)
    setSalida(await salir(aunqueSePierda))
  }
  return (
    <>
      <Button variant="ghost" onClick={() => void irse()}>Cerrar sesión</Button>
      {(salida === 'sin-guardar' || salida === 'otra-pestana') && (
        <div role="alert" className="mt-2 grid justify-items-start gap-2">
          <p className="font-semibold">Hay algo sin guardar en otra pestaña. Ve a ella para guardarlo: si cierras sesión, se pierde.</p>
          <Button size="sm" variant="secondary" onClick={() => void irse(true)}>Cerrar sesión sin guardar</Button>
        </div>
      )}
      {salida === 'sin-red' && <p role="alert" className="mt-2 font-semibold text-bad">No se pudo cerrar la sesión. Revisa tu conexión.</p>}
    </>
  )
}
