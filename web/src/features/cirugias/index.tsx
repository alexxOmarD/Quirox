import { FirstAidKit, Plus } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { conectarTiempoReal } from '../../lib/realtime'
import { Button, Chip, PageHeader, PageLayout, SectionHeader, Surface } from '../../lib/ui'
import { cercanas, cuando, type Cirugia } from './datos'
import { Formulario } from './Formulario'

// App.tsx pide estas exportaciones junto al componente (web/DESIGN.md §Shell).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Cirugías'
export const icon = FirstAidKit
export const order = 30
/* eslint-enable react-refresh/only-export-components */

type Carga = { cirugias: Cirugia[] } | { error: true }

export default function Cirugias() {
  const [version, setVersion] = useState(0)
  const [carga, setCarga] = useState<Carga | null>(null)
  const [registrando, setRegistrando] = useState(false)
  const [guardada, setGuardada] = useState<Cirugia | null>(null)

  useEffect(() => {
    const control = new AbortController()
    cercanas(control.signal)
      .then((cirugias) => setCarga({ cirugias }))
      .catch(() => {
        if (!control.signal.aborted) setCarga({ error: true })
      })
    return () => control.abort()
  }, [version])

  useEffect(
    () =>
      conectarTiempoReal({
        onEvento: (evento) => {
          if (evento.tipo === 'cirugia.registrada') setVersion((v) => v + 1)
        },
      }),
    [],
  )

  return (
    <>
      <PageHeader title="Cirugías" subtitle="Lo que se registra aquí llega al instante a todo el consultorio" />
      <PageLayout
        recipe="flow"
        main={
          <div className="grid gap-6">
            {registrando ? (
              <Formulario
                alCancelar={() => setRegistrando(false)}
                alGuardar={(cirugia) => {
                  setRegistrando(false)
                  setGuardada(cirugia)
                  setVersion((v) => v + 1)
                }}
              />
            ) : (
              <Button className="w-full text-xl" onClick={() => { setGuardada(null); setRegistrando(true) }}>
                <Plus size={24} weight="bold" aria-hidden />
                Registrar cirugía o urgencia
              </Button>
            )}
            {guardada && (
              <p role="status" className="rounded-lg bg-surface p-4">
                <Chip tone="ok">Registrada</Chip>{' '}
                {guardada.procedimiento} de {guardada.paciente_nombre}. Los pendientes de la asistente ya están creados.
              </p>
            )}
            {!registrando && <Lista carga={carga} alReintentar={() => setVersion((v) => v + 1)} />}
          </div>
        }
      />
    </>
  )
}

function Lista({ carga, alReintentar }: { carga: Carga | null; alReintentar: () => void }) {
  return (
    <Surface>
      <SectionHeader title="Recientes y próximas" />
      {carga === null ? (
        <p className="text-text-2">Cargando…</p>
      ) : 'error' in carga ? (
        <div className="grid justify-items-start gap-3">
          <p role="alert" className="text-bad">No se pudieron cargar las cirugías.</p>
          <Button variant="secondary" size="sm" onClick={alReintentar}>Reintentar</Button>
        </div>
      ) : carga.cirugias.length === 0 ? (
        <p className="text-text-2">No hay cirugías en estas semanas.</p>
      ) : (
        <ul className="divide-y divide-line">
          {carga.cirugias.map((c) => (
            <li key={c.id} className="grid gap-1 py-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-text-2">{cuando(c.fecha)}</span>
                {c.origen === 'urgencia' && <Chip tone="bad">Urgencia</Chip>}
              </div>
              <p className="text-xl font-semibold break-words">{c.procedimiento}</p>
              <p className="break-words">{[c.paciente_nombre, c.hospital].filter(Boolean).join(' · ')}</p>
              {c.equipo.length > 0 && <p className="break-words text-text-2">{c.equipo.join(', ')}</p>}
            </li>
          ))}
        </ul>
      )}
    </Surface>
  )
}
