import { CaretLeft, CaretRight, Plus } from '@phosphor-icons/react'
import { Button, Chip, DataBadge, Legend, PageHeader, PageLayout, SectionHeader, Surface, cx } from '..'
import type { Estado } from '..'

// Datos de muestra del caso ficticio (no vienen de la API): solo fijan el diseño.
type Cita = { dia: number; hora: number; duracion: number; paciente: string; motivo: string; estado: Estado }

const dias = ['Lun 21', 'Mar 22', 'Mié 23', 'Jue 24', 'Vie 25']
const horas = [8, 9, 10, 11, 12, 13, 14, 15, 16, 17]
const citas: Cita[] = [
  { dia: 0, hora: 9, duracion: 1, paciente: 'Paciente Ficticia', motivo: 'Consulta', estado: 'por_confirmar' },
  { dia: 1, hora: 10, duracion: 2, paciente: 'Paciente Ficticio', motivo: 'Cirugía', estado: 'confirmada' },
  { dia: 2, hora: 8, duracion: 1, paciente: 'Paciente Uno', motivo: 'Revisión', estado: 'confirmada' },
  { dia: 2, hora: 12, duracion: 1, paciente: 'Paciente Dos', motivo: 'Consulta', estado: 'por_confirmar' },
  { dia: 3, hora: 9, duracion: 1, paciente: 'Paciente Tres', motivo: 'Consulta', estado: 'confirmada' },
  { dia: 4, hora: 15, duracion: 1, paciente: 'Paciente Cuatro', motivo: 'Curación', estado: 'cancelada' },
]

const bloque: Record<Estado, string> = {
  por_confirmar: 'bg-warn text-warn-ink',
  confirmada: 'bg-surface-2 text-text',
  cancelada: 'bg-surface-2 text-text-2',
  por_revisar: 'bg-warn text-warn-ink',
  revisado: 'bg-ok text-ok-ink',
  saldo_pendiente: 'bg-warn text-warn-ink',
  pagado: 'bg-ok text-ok-ink',
  firmada: 'bg-ok text-ok-ink',
  borrador: 'bg-surface-2 text-text',
}

export function Calendario() {
  return (
    <>
      <PageHeader
        title="Agenda"
        subtitle="Semana del 21 al 25 de diciembre"
        actions={
          <>
            <Button variant="ghost" size="sm" aria-label="Semana anterior">
              <CaretLeft size={20} aria-hidden />
            </Button>
            <Button variant="ghost" size="sm" aria-label="Semana siguiente">
              <CaretRight size={20} aria-hidden />
            </Button>
            <Button size="sm">
              <Plus size={16} weight="bold" aria-hidden /> Nueva cita
            </Button>
          </>
        }
      />
      <PageLayout
        recipe="calendar"
        main={
          <Surface className="overflow-x-auto" size="sm">
            <div
              className="grid min-w-[44rem] gap-px"
              style={{ gridTemplateColumns: '3.5rem repeat(5, minmax(0, 1fr))' }}
            >
              <div />
              {dias.map((d) => (
                <div key={d} className="pb-2 text-center text-xs font-semibold text-text-2">
                  {d}
                </div>
              ))}
              {horas.map((h) => (
                <Fila key={h} hora={h} />
              ))}
            </div>
          </Surface>
        }
        aside={
          <Surface>
            <SectionHeader title="Por atender" size="sm" action={<Chip tone="warn">2</Chip>} />
            <ul className="divide-y divide-line">
              <Solicitud n="01" folio="SOL-000123" quien="Paciente Ficticia" motivo="Dolor en hipocondrio · AXA" />
              <Solicitud n="02" folio="SOL-000124" quien="Paciente Cinco" motivo="Revisión posoperatoria" />
            </ul>
            <p className="mt-4 text-xs text-text-2">Arrastra una solicitud a un hueco libre para crear la cita.</p>
            <Legend
              className="mt-4"
              items={[
                { label: 'Por confirmar', tone: 'warn' },
                { label: 'Confirmada', tone: 'ok' },
                { label: 'Cancelada', tone: 'neutral' },
              ]}
            />
          </Surface>
        }
      />
    </>
  )
}

function Fila({ hora }: { hora: number }) {
  return (
    <>
      <div className="h-14 pr-2 text-right text-xs text-text-2">{`${hora}:00`}</div>
      {dias.map((_, dia) => {
        const cita = citas.find((c) => c.dia === dia && c.hora === hora)
        return (
          <div key={dia} className="relative h-14 border-t border-line">
            {cita && (
              <div
                className={cx('absolute inset-x-1 top-1 z-[1] overflow-hidden rounded-sm px-2 py-1 text-xs', bloque[cita.estado])}
                style={{ height: `calc(${cita.duracion} * 3.5rem - 0.5rem)` }}
              >
                <b className="flex items-center gap-1 truncate">
                  {cita.estado === 'confirmada' && <span aria-label="Confirmada" className="size-2 shrink-0 rounded-full bg-ok" />}
                  {cita.paciente}
                </b>
                <span className="block truncate">{cita.motivo}</span>
              </div>
            )}
          </div>
        )
      })}
    </>
  )
}

function Solicitud({ n, folio, quien, motivo }: { n: string; folio: string; quien: string; motivo: string }) {
  return (
    <li className="flex items-start gap-3 py-3">
      <span className="font-display text-xs text-accent">{n}</span>
      <div className="min-w-0 flex-1">
        <p className="font-semibold">{quien}</p>
        <p className="truncate text-xs text-text-2">{motivo}</p>
      </div>
      <div className="flex flex-col items-end gap-1">
        <span className="text-xs text-text-2">{folio}</span>
        <DataBadge estado="por_revisar" />
      </div>
    </li>
  )
}
