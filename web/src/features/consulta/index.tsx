import { CaretLeft, NotePencil } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { Button, Chip, PageHeader, PageLayout, SectionHeader, Surface } from '../../lib/ui'
import { abrir, cuando, recientes, yo, type Nota, type Resumen, type Yo } from './datos'
import { Editor } from './Editor'
import { Lectura } from './Lectura'
import { NuevaNota } from './NuevaNota'

// App.tsx pide estas exportaciones junto al componente (web/DESIGN.md §Shell).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Consulta'
export const icon = NotePencil
export const order = 25
/* eslint-enable react-refresh/only-export-components */

type Carga = { notas: Resumen[]; quien: Yo } | { error: true }

export default function Consulta() {
  const [version, setVersion] = useState(0)
  const [carga, setCarga] = useState<Carga | null>(null)
  const [nota, setNota] = useState<Nota | null>(null)
  const [eligiendo, setEligiendo] = useState(false)
  const [falloAbrir, setFalloAbrir] = useState(false)

  useEffect(() => {
    const control = new AbortController()
    Promise.all([recientes(control.signal), yo(control.signal)])
      .then(([notas, quien]) => setCarga({ notas, quien }))
      .catch(() => {
        if (!control.signal.aborted) setCarga({ error: true })
      })
    return () => control.abort()
  }, [version])

  const quien = carga && 'quien' in carga ? carga.quien : null
  const esMedico = quien?.rol === 'medico'

  function volver() {
    setNota(null)
    setEligiendo(false)
    setVersion((v) => v + 1)
  }

  function mostrar(nueva: Nota) {
    setNota(nueva)
    window.scrollTo({ top: 0 })
  }

  async function elegir(id: string) {
    setFalloAbrir(false)
    try {
      mostrar(await abrir(id))
    } catch {
      setFalloAbrir(true)
    }
  }

  if (nota) {
    const editable = nota.estado === 'borrador' && nota.medico_id === quien?.id
    return (
      <>
        <PageHeader
          title="Nota de consulta"
          subtitle={`${nota.paciente_nombre}, ${cuando(nota.creada_en)}`}
          actions={
            <Button variant="ghost" onClick={volver}>
              <CaretLeft size={20} aria-hidden /> Notas
            </Button>
          }
        />
        <PageLayout
          recipe="flow"
          main={
            editable ? (
              <Editor key={nota.id} nota={nota} alFirmar={mostrar} alSalir={volver} />
            ) : (
              <Lectura nota={nota} esMedico={esMedico} alCambiar={setNota} />
            )
          }
        />
      </>
    )
  }

  return (
    <>
      <PageHeader title="Consulta" subtitle="Notas clínicas del consultorio" />
      <PageLayout
        recipe="flow"
        main={
          <div className="grid gap-6">
            {eligiendo && <NuevaNota alCrear={mostrar} alCancelar={() => setEligiendo(false)} />}
            {!eligiendo && esMedico && (
              <Button className="w-full text-xl" onClick={() => setEligiendo(true)}>
                <NotePencil size={24} weight="bold" aria-hidden /> Nueva nota
              </Button>
            )}
            {falloAbrir && <p role="alert" className="text-bad">No se pudo abrir la nota. Inténtalo de nuevo.</p>}
            {!eligiendo && <Lista carga={carga} alElegir={(id) => void elegir(id)} alReintentar={() => setVersion((v) => v + 1)} />}
          </div>
        }
      />
    </>
  )
}

type PropsLista = { carga: Carga | null; alElegir: (id: string) => void; alReintentar: () => void }

function Lista({ carga, alElegir, alReintentar }: PropsLista) {
  return (
    <Surface>
      <SectionHeader title="Recientes" />
      {carga === null ? (
        <p className="text-text-2">Cargando…</p>
      ) : 'error' in carga ? (
        <div className="grid justify-items-start gap-3">
          <p role="alert" className="text-bad">No se pudieron cargar las notas.</p>
          <Button variant="secondary" size="sm" onClick={alReintentar}>Reintentar</Button>
        </div>
      ) : carga.notas.length === 0 ? (
        <p className="text-text-2">Aún no hay notas.</p>
      ) : (
        <ul className="divide-y divide-line">
          {carga.notas.map((n) => (
            <li key={n.id}>
              <button
                type="button"
                onClick={() => alElegir(n.id)}
                className="transition-quirox flex w-full cursor-pointer items-start justify-between gap-3 rounded-sm py-4 text-left hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-accent"
              >
                <span className="min-w-0">
                  <span className="block text-xl font-semibold break-words">{n.paciente_nombre}</span>
                  <span className="block break-words">{n.diagnosticos.join(', ') || 'Sin diagnóstico'}</span>
                  <span className="block text-text-2">{n.medico_nombre}, {cuando(n.creada_en)}</span>
                </span>
                {n.estado === 'borrador' ? <Chip tone="warn">Borrador</Chip> : <Chip tone="ok">Firmada</Chip>}
              </button>
            </li>
          ))}
        </ul>
      )}
    </Surface>
  )
}
