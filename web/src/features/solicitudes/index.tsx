import { Tray } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { conectarTiempoReal, type EstadoTiempoReal } from '../../lib/realtime'
import { Button, Chip, PageHeader, PageLayout, SectionHeader, Surface } from '../../lib/ui'
import { ETIQUETA, cuando, listar, mensajeDe, type Solicitud } from './datos'

// App.tsx pide estas exportaciones junto al componente (web/DESIGN.md §Shell).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Solicitudes'
export const icon = Tray
export const order = 10
/* eslint-enable react-refresh/only-export-components */

type Carga = { clave: number; solicitudes: Solicitud[] } | { clave: number; error: string }

const ESTADO: Record<EstadoTiempoReal, string> = {
  conectando: 'Conectando…',
  'en-vivo': 'En vivo',
  sondeo: 'Actualizando cada pocos segundos',
  'sin-sesion': 'Sin sesión',
}

export default function Solicitudes() {
  const [version, setVersion] = useState(0)
  const [carga, setCarga] = useState<Carga | null>(null)
  const [vivo, setVivo] = useState<EstadoTiempoReal>('conectando')

  useEffect(() => {
    const control = new AbortController()
    listar(control.signal)
      .then((solicitudes) => setCarga({ clave: version, solicitudes }))
      .catch((falla: unknown) => {
        if (!control.signal.aborted) setCarga({ clave: version, error: mensajeDe(falla) })
      })
    return () => control.abort()
  }, [version])

  // El evento trae solo el id y el folio: la tarjeta se pide de nuevo con la sesión de quien la ve.
  useEffect(
    () =>
      conectarTiempoReal({
        onEvento: (evento) => {
          if (evento.tipo === 'solicitud.creada') setVersion((v) => v + 1)
        },
        onEstado: setVivo,
      }),
    [],
  )

  const cargando = carga === null || carga.clave !== version
  const nuevas = carga !== null && 'solicitudes' in carga ? carga.solicitudes.filter((x) => x.estado === 'nueva').length : 0

  return (
    <>
      <PageHeader title="Solicitudes" subtitle="Lo que piden los pacientes desde la web del doctor" />
      <PageLayout
        recipe="list"
        main={
          <Surface>
            <SectionHeader
              title="Bandeja"
              action={nuevas > 0 ? <Chip tone="accent">{nuevas === 1 ? '1 nueva' : `${nuevas} nuevas`}</Chip> : undefined}
            />
            <p className="mt-1 text-sm text-text-2">{ESTADO[vivo]}</p>
            {cargando && carga === null ? (
              <p className="mt-4 text-text-2">Cargando…</p>
            ) : carga !== null && 'error' in carga ? (
              <div className="mt-4 grid gap-3">
                <p role="alert" className="text-bad">{carga.error}</p>
                <div><Button variant="secondary" size="sm" onClick={() => setVersion((v) => v + 1)}>Reintentar</Button></div>
              </div>
            ) : carga !== null && carga.solicitudes.length === 0 ? (
              <p className="mt-4 text-text-2">Todavía no hay solicitudes. Cuando un paciente envíe el formulario, aparecerá aquí al instante.</p>
            ) : (
              <ul className="mt-2 divide-y divide-line">
                {carga?.solicitudes.map((s) => (
                  <li key={s.id} className="grid gap-2 py-4">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-display text-lg">{s.folio}</span>
                      <Chip tone={s.estado === 'nueva' ? 'accent' : 'neutral'}>{ETIQUETA[s.estado]}</Chip>
                      {s.aseguradora && <Chip>{s.aseguradora}</Chip>}
                      <span className="ml-auto text-sm text-text-2">{cuando(s.creada_en)}</span>
                    </div>
                    <p className="font-semibold break-words">{s.nombre}</p>
                    <p className="break-words">{s.motivo}</p>
                    <p className="text-text-2">{s.telefono}</p>
                  </li>
                ))}
              </ul>
            )}
          </Surface>
        }
      />
    </>
  )
}
