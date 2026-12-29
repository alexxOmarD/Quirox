import { FirstAidKit } from '@phosphor-icons/react'
import type { Ref } from 'react'
import { Button, Chip, SectionHeader, Surface } from '../../lib/ui'
import type { Cirugia } from './datos'

const cuando = new Intl.DateTimeFormat('es-MX', { weekday: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })

function resumen(cirugias: Cirugia[]) {
  const urgencias = cirugias.filter((c) => c.origen === 'urgencia').length
  const total = `${cirugias.length} ${cirugias.length === 1 ? 'cirugía' : 'cirugías'} esta semana`
  return urgencias === 0 ? total : `${total}, ${urgencias} ${urgencias === 1 ? 'urgencia' : 'urgencias'}`
}

type PropsAviso = { cirugias: Cirugia[]; fallo: boolean; alReintentar: () => void; alVer: () => void }

/** Una línea arriba de la cuadrícula: avisa que hay cirugías sin quitarle su lugar. */
export function AvisoCirugias({ cirugias, fallo, alReintentar, alVer }: PropsAviso) {
  if (fallo) {
    return (
      <div className="flex flex-wrap items-center gap-3">
        <p role="alert" className="text-bad">No se pudieron cargar las cirugías: puede haber alguna que no ves aquí.</p>
        <Button variant="secondary" size="sm" onClick={alReintentar}>Reintentar</Button>
      </div>
    )
  }
  if (cirugias.length === 0) return null
  return (
    <Button variant="secondary" size="sm" onClick={alVer}>
      <FirstAidKit size={20} weight="fill" className="shrink-0 text-bad" aria-hidden />
      {resumen(cirugias)}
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
