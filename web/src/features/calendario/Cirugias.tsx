import { Button, Chip, SectionHeader, Surface } from '../../lib/ui'
import type { Cirugia } from './datos'

const cuando = new Intl.DateTimeFormat('es-MX', { weekday: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit' })

type Props = { cirugias: Cirugia[]; fallo: boolean; alReintentar: () => void }

/** Las de toda la semana: la cuadrícula no dibuja noches ni fines de semana, y ahí caen las urgencias. */
export function Cirugias({ cirugias, fallo, alReintentar }: Props) {
  if (!fallo && cirugias.length === 0) return null
  return (
    <Surface size="sm">
      <SectionHeader title="Cirugías de la semana" size="sm" action={fallo ? undefined : <Chip>{cirugias.length}</Chip>} />
      {fallo ? (
        <div className="flex flex-wrap items-center gap-3">
          <p role="alert" className="text-bad">No se pudieron cargar las cirugías: puede haber alguna que no ves aquí.</p>
          <Button variant="secondary" size="sm" onClick={alReintentar}>Reintentar</Button>
        </div>
      ) : (
        <ul className="divide-y divide-line">
          {cirugias.map((c) => (
            <li key={c.id} className="grid gap-x-4 gap-y-1 py-3 md:grid-cols-[11rem_minmax(0,1fr)_auto] md:items-center">
              <span className="text-text-2">{cuando.format(new Date(c.fecha))}</span>
              <span className="min-w-0 break-words">
                <span className="block font-semibold">{c.procedimiento}</span>
                <span className="block">{[c.paciente_nombre, c.hospital].filter(Boolean).join(', ')}</span>
              </span>
              {c.origen === 'urgencia' && <Chip tone="bad" className="justify-self-start">Urgencia</Chip>}
            </li>
          ))}
        </ul>
      )}
    </Surface>
  )
}
