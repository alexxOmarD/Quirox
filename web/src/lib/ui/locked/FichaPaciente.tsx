import { CheckCircle, Circle } from '@phosphor-icons/react'
import { Chip, DataBadge, PageHeader, PageLayout, SectionHeader, Stat, Surface } from '..'
import type { Estado } from '..'

// Datos de muestra del caso ficticio (cirugía cubierta por AXA).
const historia: { cuando: string; que: string; detalle: string; estado: Estado }[] = [
  { cuando: '21 dic', que: 'Solicitud SOL-000123', detalle: 'Llegó por la web del doctor', estado: 'revisado' },
  { cuando: '23 dic', que: 'Consulta', detalle: 'Colecistitis crónica litiásica', estado: 'firmada' },
  { cuando: '29 dic', que: 'Cirugía', detalle: 'Colecistectomía laparoscópica', estado: 'por_confirmar' },
]

const pendientes = [
  { texto: 'Póliza AXA', hecho: true },
  { texto: 'Constancia de situación fiscal', hecho: true },
  { texto: 'Informe médico', hecho: false },
  { texto: 'Honorarios registrados', hecho: false },
]

export function FichaPaciente() {
  return (
    <>
      <PageHeader
        title="Paciente Ficticia"
        subtitle="Póliza AXA · Consultorio centro"
        actions={<Chip tone="warn">Saldo pendiente</Chip>}
      />
      <PageLayout
        recipe="detail"
        main={
          <Surface>
            <SectionHeader title="Historia" />
            <ol className="divide-y divide-line">
              {historia.map((h, i) => (
                <li key={h.que} className="grid grid-cols-[2rem_minmax(0,1fr)_auto] items-center gap-3 py-4 md:grid-cols-[2rem_4rem_minmax(0,1fr)_auto]">
                  <span className="font-display text-xs text-accent">{String(i + 1).padStart(2, '0')}</span>
                  <span className="hidden text-text-2 md:block">{h.cuando}</span>
                  <div className="min-w-0">
                    <p className="text-sm text-text-2 md:hidden">{h.cuando}</p>
                    <p className="font-display text-xl">{h.que}</p>
                    <p className="break-words text-text-2 md:truncate">{h.detalle}</p>
                  </div>
                  <span className="shrink-0"><DataBadge estado={h.estado} /></span>
                </li>
              ))}
            </ol>
          </Surface>
        }
        aside={
          <div className="flex flex-col gap-4">
            <Surface>
              <SectionHeader title="Cobro" size="sm" />
              <Stat value="$18,400" label="por cobrar a AXA" size="sm" />
              <p className="mt-2 text-xs text-text-2">Deducible $3,000 · paga la paciente</p>
            </Surface>
            <Surface>
              <SectionHeader title="Pago directo AXA" size="sm" />
              <ul className="flex flex-col gap-3">
                {pendientes.map((p) => (
                  <li key={p.texto} className="flex items-center gap-3">
                    {p.hecho ? (
                      <CheckCircle size={24} weight="fill" className="text-ok" aria-label="Listo" />
                    ) : (
                      <Circle size={24} className="text-text-2" aria-label="Falta" />
                    )}
                    <span className={p.hecho ? 'text-text-2' : 'font-semibold'}>{p.texto}</span>
                  </li>
                ))}
              </ul>
            </Surface>
          </div>
        }
      />
    </>
  )
}
