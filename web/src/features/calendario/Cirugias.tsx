import { CaretDown, FirstAidKit, Siren } from '@phosphor-icons/react'
import { useRef, type Ref } from 'react'
import { Button, Chip, SectionHeader, Surface, cx } from '../../lib/ui'
import type { Cirugia } from './datos'

const cuando = new Intl.DateTimeFormat('es-MX', { weekday: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })

/** `null` mientras no se sabe: una semana sin cirugías no se debe confundir con una que aún carga. */
export type EstadoCirugias = Cirugia[] | 'fallo' | null

/** Cambia la forma y no solo el color: la urgencia va rellena y con sirena, la programada en contorno. */
export function Marca({ urgencia, className }: { urgencia: boolean; className?: string }) {
  const Icono = urgencia ? Siren : FirstAidKit
  return (
    <span
      aria-hidden
      className={cx(
        'grid size-6 shrink-0 place-items-center rounded-full',
        urgencia ? 'bg-bad text-bad-ink' : 'border border-text-2 bg-surface text-text',
        className,
      )}
    >
      <Icono size={16} weight="fill" />
    </span>
  )
}

type PropsAviso = { estado: EstadoCirugias; alReintentar: () => void; alVer: () => void }

/**
 * Una línea junto a los filtros. Mide lo mismo cargando, vacía, con cirugías o si falla: así la
 * cuadrícula no se mueve. El foco se queda aquí cuando «Reintentar» desaparece.
 */
export function AvisoCirugias({ estado, alReintentar, alVer }: PropsAviso) {
  const lugar = useRef<HTMLDivElement>(null)
  return (
    <div
      ref={lugar}
      role="group"
      aria-label="Cirugías"
      tabIndex={-1}
      className="flex min-h-11 min-w-0 grow basis-80 items-center gap-3 rounded-lg text-sm text-text-2"
    >
      <Contenido
        estado={estado}
        alVer={alVer}
        alReintentar={() => {
          lugar.current?.focus({ preventScroll: true })
          alReintentar()
        }}
      />
    </div>
  )
}

function Contenido({ estado, alReintentar, alVer }: PropsAviso) {
  if (estado === null) return <p>Cargando cirugías…</p>
  if (estado === 'fallo') {
    return (
      <>
        <p role="alert" className="font-semibold text-bad">No cargaron las cirugías: puede faltar alguna.</p>
        <Button variant="secondary" size="sm" className="shrink-0" onClick={alReintentar}>Reintentar</Button>
      </>
    )
  }
  if (estado.length === 0) return <p>Sin cirugías esta semana</p>
  const urgencias = estado.filter((c) => c.origen === 'urgencia').length
  return (
    <Button variant="secondary" size="sm" onClick={alVer}>
      Ver {estado.length} {estado.length === 1 ? 'cirugía' : 'cirugías'}
      {urgencias > 0 && <Chip tone="bad">{urgencias} {urgencias === 1 ? 'urgencia' : 'urgencias'}</Chip>}
      <CaretDown size={16} aria-hidden />
    </Button>
  )
}

/** Las de toda la semana: la cuadrícula no dibuja noches ni fines de semana, y ahí caen las urgencias. */
export function Cirugias({ cirugias, ref }: { cirugias: Cirugia[]; ref: Ref<HTMLElement> }) {
  if (cirugias.length === 0) return null
  return (
    <section ref={ref} tabIndex={-1} aria-label="Cirugías de la semana" className="scroll-mt-24 rounded-lg">
      <Surface>
        <SectionHeader title="Cirugías de la semana" size="sm" action={<Chip>{cirugias.length}</Chip>} />
        <p className="mb-2 text-sm text-text-2">De lunes a domingo, a cualquier hora.</p>
        <ul className="divide-y divide-line">
          {cirugias.map((c) => (
            <li key={c.id} className="grid gap-1 py-3">
              <span className="flex flex-wrap items-center justify-between gap-2 text-sm text-text-2">
                {cuando.format(new Date(c.fecha))}
                {c.origen === 'urgencia' && <Chip tone="bad">Urgencia</Chip>}
              </span>
              <span className="font-semibold break-words">{c.procedimiento}</span>
              <span className="text-sm break-words">{[c.paciente_nombre, c.hospital].filter(Boolean).join(', ')}</span>
            </li>
          ))}
        </ul>
      </Surface>
    </section>
  )
}
