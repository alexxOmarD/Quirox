import { Microphone, Pill } from '@phosphor-icons/react'
import { Button, Chip, PageHeader, PageLayout, SectionHeader, Stat, Surface } from '..'

// Datos de muestra del caso ficticio: la nota se llena sola a partir del dictado.
const signos = [
  { etiqueta: 'Presión', valor: '120/80', unidad: 'mmHg' },
  { etiqueta: 'Pulso', valor: '78', unidad: 'lpm' },
  { etiqueta: 'Peso', valor: '72', unidad: 'kg' },
  { etiqueta: 'Talla', valor: '1.68', unidad: 'm' },
]

export function NotaConsulta() {
  return (
    <>
      <PageHeader title="Nota de consulta" subtitle="Paciente Ficticia · 23 dic" />
      <PageLayout
        recipe="flow"
        main={
          <div className="flex flex-col gap-4">
            <Button className="h-14 w-full">
              <Microphone size={24} weight="fill" aria-hidden /> Dictar nota
            </Button>
            <Surface size="sm">
              <SectionHeader title="Signos vitales" size="sm" action={<Chip tone="ok">Llenado por dictado</Chip>} />
              <dl className="grid grid-cols-2 gap-x-6 gap-y-4">
                {signos.map((s) => (
                  <div key={s.etiqueta}>
                    <dt className="text-xs text-text-2">{s.etiqueta}</dt>
                    <dd className="font-display text-2xl">
                      {s.valor} <span className="font-sans text-xs text-text-2">{s.unidad}</span>
                    </dd>
                  </div>
                ))}
              </dl>
              <Stat className="mt-4 border-t border-line pt-4" size="sm" value="25.5" label="IMC, calculado" />
            </Surface>
            <Surface size="sm">
              <SectionHeader title="Observaciones" size="sm" />
              <p>Dolor en hipocondrio derecho de tres semanas, con náusea posprandial.</p>
            </Surface>
            <Surface size="sm">
              <SectionHeader title="Diagnóstico" size="sm" />
              <p>Colecistitis crónica litiásica.</p>
            </Surface>
            <Surface size="sm">
              <SectionHeader title="Plan" size="sm" />
              <p>Colecistectomía laparoscópica. Pedir estudios prequirúrgicos.</p>
            </Surface>
            <div className="flex gap-3">
              <Button variant="secondary" className="flex-1">
                <Pill size={20} aria-hidden /> Receta frecuente
              </Button>
              <Button className="flex-1">Firmar nota</Button>
            </div>
          </div>
        }
      />
    </>
  )
}
