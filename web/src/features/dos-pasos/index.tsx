import { ShieldCheck } from '@phosphor-icons/react'
import { useState, type FormEvent } from 'react'
import { comprobar } from '../../lib/sesion'
import { Button, Chip, PageHeader, PageLayout, SectionHeader, Surface } from '../../lib/ui'
import { activar, iniciar, mensajeDe, type Activacion } from './datos'

// App.tsx pide estas tres exportaciones junto al componente (web/DESIGN.md §Shell).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Seguridad'
export const icon = ShieldCheck
export const order = 90
/* eslint-enable react-refresh/only-export-components */

type Fase =
  | { tipo: 'inicio' }
  | { tipo: 'escanear'; activacion: Activacion }
  | { tipo: 'listo'; respaldo: string[] }

const entrada =
  'h-12 w-full rounded-lg border border-text-2 bg-surface-2 px-4 text-text placeholder:text-text-2 focus-visible:outline-2 focus-visible:outline-accent'

/** El QR va como cuadros SVG: el CSP de la app bloquea las imágenes `data:`. */
function Qr({ matriz }: { matriz: boolean[][] }) {
  const margen = 4
  const lado = matriz.length + margen * 2
  return (
    <svg
      viewBox={`0 0 ${lado} ${lado}`}
      role="img"
      aria-label="Código QR para tu app de autenticación"
      className="mx-auto w-full max-w-80 rounded-lg"
      shapeRendering="crispEdges"
    >
      <rect width={lado} height={lado} className="fill-text" />
      {matriz.flatMap((fila, y) =>
        fila.map((oscuro, x) =>
          oscuro ? <rect key={`${x}-${y}`} x={x + margen} y={y + margen} width="1" height="1" className="fill-bg" /> : null,
        ),
      )}
    </svg>
  )
}

/** `obligatorio`: el médico no puede usar la app hasta activarla. */
export default function DosPasos({ obligatorio = false }: { obligatorio?: boolean }) {
  const [fase, setFase] = useState<Fase>({ tipo: 'inicio' })
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [contrasena, setContrasena] = useState('')
  const [codigo, setCodigo] = useState('')

  async function empezar() {
    setOcupado(true)
    setError(null)
    try {
      setFase({ tipo: 'escanear', activacion: await iniciar() })
    } catch (falla) {
      setError(mensajeDe(falla, false))
    } finally {
      setOcupado(false)
    }
  }

  async function confirmar(evento: FormEvent) {
    evento.preventDefault()
    setOcupado(true)
    setError(null)
    try {
      const respaldo = await activar(contrasena, codigo.trim())
      setContrasena('')
      setCodigo('')
      setFase({ tipo: 'listo', respaldo })
    } catch (falla) {
      setError(mensajeDe(falla, true))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <>
      <PageHeader
        title="Verificación en dos pasos"
        subtitle={obligatorio
          ? 'Actívala para empezar a usar Quirox: protege los expedientes si alguien consigue tu contraseña'
          : 'Protege tu cuenta con un código de tu teléfono además de la contraseña'}
      />
      <PageLayout
        recipe="flow"
        main={
          <Surface>
            {fase.tipo === 'inicio' && (
              <div className="grid gap-4">
                <SectionHeader title="Actívala en tres pasos" />
                <ol className="grid gap-2 text-text-2">
                  <li>1. Instala una app de autenticación en tu teléfono.</li>
                  <li>2. Escanea el código QR que te mostramos.</li>
                  <li>3. Escribe el código de 6 dígitos y tu contraseña para confirmar.</li>
                </ol>
                {error && <p role="alert" className="text-bad">{error}</p>}
                <div>
                  <Button onClick={() => void empezar()} disabled={ocupado}>
                    {ocupado ? 'Preparando…' : 'Activar verificación en dos pasos'}
                  </Button>
                </div>
              </div>
            )}

            {fase.tipo === 'escanear' && (
              <form onSubmit={(e) => void confirmar(e)} className="grid gap-5">
                <SectionHeader title="Escanea el código" />
                <Qr matriz={fase.activacion.matriz} />
                <div className="grid gap-1 text-center">
                  <p className="text-text-2">¿No puedes escanear? Escribe esta clave en tu app:</p>
                  <p className="font-display text-xl tracking-widest break-all">{fase.activacion.clave}</p>
                </div>
                <label className="grid gap-1">
                  <span className="font-semibold">Código de 6 dígitos</span>
                  <input className={entrada} value={codigo} required inputMode="numeric" autoComplete="one-time-code"
                    maxLength={6} pattern="[0-9]{6}" onChange={(e) => setCodigo(e.target.value)} />
                </label>
                <label className="grid gap-1">
                  <span className="font-semibold">Tu contraseña</span>
                  <input className={entrada} type="password" value={contrasena} required autoComplete="current-password"
                    maxLength={1024} onChange={(e) => setContrasena(e.target.value)} />
                </label>
                {error && <p role="alert" className="text-bad">{error}</p>}
                <div className="flex flex-wrap gap-3">
                  <Button type="submit" disabled={ocupado || codigo.length !== 6 || !contrasena}>
                    {ocupado ? 'Confirmando…' : 'Confirmar y activar'}
                  </Button>
                  <Button variant="ghost" disabled={ocupado} onClick={() => { setFase({ tipo: 'inicio' }); setError(null) }}>
                    Cancelar
                  </Button>
                </div>
              </form>
            )}

            {fase.tipo === 'listo' && (
              <div className="grid gap-4">
                <SectionHeader title="Guarda tus códigos de respaldo" action={<Chip tone="ok">Activada</Chip>} />
                <p className="text-text-2">
                  Cada código sirve una sola vez si pierdes tu teléfono. No se vuelven a mostrar: guárdalos en un lugar seguro.
                  Al activar la verificación se cerraron tus otras sesiones.
                </p>
                <ol className="grid grid-cols-2 gap-x-6 gap-y-2 font-display text-xl">
                  {fase.respaldo.map((c) => (
                    <li key={c}>{c}</li>
                  ))}
                </ol>
                <div className="flex flex-wrap gap-3">
                  {obligatorio && <Button onClick={() => void comprobar()}>Ya los guardé, continuar</Button>}
                  <Button variant="secondary" onClick={() => void navigator.clipboard?.writeText(fase.respaldo.join('\n'))}>
                    Copiar códigos
                  </Button>
                </div>
              </div>
            )}
          </Surface>
        }
      />
    </>
  )
}
