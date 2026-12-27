import { CheckCircle, ListChecks } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { conectarTiempoReal } from '../../lib/realtime'
import { Button, Chip, PageHeader, PageLayout, SectionHeader, Surface } from '../../lib/ui'
import { abiertos, agrupar, marcarHecho, type Pendiente } from './datos'

// App.tsx pide estas exportaciones junto al componente (web/DESIGN.md §Shell).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Pendientes'
export const icon = ListChecks
export const order = 15
/* eslint-enable react-refresh/only-export-components */

type Carga = { pendientes: Pendiente[] } | { error: true }

export default function Pendientes() {
  const [version, setVersion] = useState(0)
  const [carga, setCarga] = useState<Carga | null>(null)
  const [marcando, setMarcando] = useState<string | null>(null)
  const [fallo, setFallo] = useState(false)

  useEffect(() => {
    const control = new AbortController()
    abiertos(control.signal)
      .then((pendientes) => setCarga({ pendientes }))
      .catch(() => {
        if (!control.signal.aborted) setCarga({ error: true })
      })
    return () => control.abort()
  }, [version])

  useEffect(
    () =>
      conectarTiempoReal({
        onEvento: (evento) => {
          if (evento.tipo === 'pendiente.creado') setVersion((v) => v + 1)
        },
      }),
    [],
  )

  async function hecho(id: string) {
    setMarcando(id)
    setFallo(false)
    try {
      await marcarHecho(id)
    } catch {
      setFallo(true)
    } finally {
      setMarcando(null)
      setVersion((v) => v + 1)
    }
  }

  const total = carga && 'pendientes' in carga ? carga.pendientes.length : 0

  return (
    <>
      <PageHeader title="Pendientes" subtitle="Lo que falta por hacer de cada paciente" />
      <PageLayout
        recipe="list"
        main={
          <Surface>
            <SectionHeader title="Por hacer" action={total > 0 ? <Chip>{total}</Chip> : undefined} />
            {fallo && <p role="alert" className="mb-4 text-bad">No se pudo marcar como hecho. Inténtalo de nuevo.</p>}
            {carga === null ? (
              <p className="text-text-2">Cargando…</p>
            ) : 'error' in carga ? (
              <div className="grid justify-items-start gap-3">
                <p role="alert" className="text-bad">No se pudieron cargar los pendientes.</p>
                <Button variant="secondary" size="sm" onClick={() => setVersion((v) => v + 1)}>Reintentar</Button>
              </div>
            ) : total === 0 ? (
              <p className="text-text-2">Nada pendiente. Cuando se registre una cirugía, aquí aparecerá lo que sigue.</p>
            ) : (
              <div className="grid gap-6">
                {agrupar(carga.pendientes).map((g) => (
                  <section key={g.clave} aria-label={g.titulo}>
                    <h3 className="text-xl break-words">{g.titulo}</h3>
                    {g.detalle && <p className="break-words text-text-2">{g.detalle}</p>}
                    <ul className="mt-2 divide-y divide-line">
                      {g.pendientes.map((p) => (
                        <li key={p.id} className="flex items-center justify-between gap-3 py-2">
                          <span className="min-w-0 break-words">{p.texto}</span>
                          <Button variant="secondary" size="sm" className="shrink-0" disabled={marcando !== null}
                            aria-label={`Marcar como hecho: ${p.texto}`} onClick={() => void hecho(p.id)}>
                            <CheckCircle size={20} aria-hidden />
                            Hecho
                          </Button>
                        </li>
                      ))}
                    </ul>
                  </section>
                ))}
              </div>
            )}
          </Surface>
        }
      />
    </>
  )
}
