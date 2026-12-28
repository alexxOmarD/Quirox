import { ClipboardText, MagnifyingGlass } from '@phosphor-icons/react'
import { useRef, useState } from 'react'
import { PageHeader, PageLayout, Surface } from '../../lib/ui'
import { DataBadgeTramite, type EstadoTramite } from '../../lib/ui/DataBadge'
import { Detalle } from './Detalle'
import { deUnPaciente, pacientes, type Paciente, type Resumen } from './datos'

// App.tsx pide estas exportaciones junto al componente (web/DESIGN.md §Shell).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Trámites'
export const icon = ClipboardText
export const order = 55
/* eslint-enable react-refresh/only-export-components */

/** Trámites de aseguradora: elige paciente, luego su trámite (receta detail: lista y detalle). */
export default function Tramites() {
  const [texto, setTexto] = useState('')
  const [encontrados, setEncontrados] = useState<Paciente[]>([])
  const [paciente, setPaciente] = useState<Paciente | null>(null)
  const [tramites, setTramites] = useState<Resumen[]>([])
  const [elegido, setElegido] = useState<Resumen | null>(null)
  const [error, setError] = useState<string | null>(null)

  const espera = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)

  function buscarPacientes(q: string) {
    pacientes(q)
      .then(setEncontrados)
      .catch(() => setError('No se pudieron buscar pacientes.'))
  }

  function alEscribir(valor: string) {
    setTexto(valor)
    clearTimeout(espera.current)
    espera.current = setTimeout(() => buscarPacientes(valor), 250)
  }

  function elegirPaciente(p: Paciente) {
    setElegido(null)
    setPaciente(p)
    deUnPaciente(p.id)
      .then(setTramites)
      .catch(() => setError('No se pudieron cargar los trámites.'))
  }

  return (
    <>
      <PageHeader title="Trámites de aseguradora" subtitle="Estado, checklist e informe del pago directo" />
      {error && <p role="alert" className="mb-4 rounded-md bg-bad px-4 py-3 text-bad-ink">{error}</p>}
      <PageLayout
        recipe="list"
        main={elegido ? (
          <div className="grid gap-4">
            <button type="button" className="justify-self-start text-accent underline" onClick={() => setElegido(null)}>Volver a los trámites</button>
            <Detalle key={elegido.id} resumen={elegido} />
          </div>
        ) : (
          <div className="grid gap-4">
            <label className="relative block">
              <span className="sr-only">Buscar paciente por nombre</span>
              <MagnifyingGlass size={24} className="pointer-events-none absolute top-1/2 left-4 -translate-y-1/2 text-text-2" />
              <input
                type="search" value={texto} onChange={(e) => alEscribir(e.target.value)} maxLength={80}
                placeholder="Nombre del paciente"
                className="h-14 w-full rounded-full border border-text-2 bg-surface pr-6 pl-14 text-xl text-text placeholder:text-text-2 focus-visible:outline-2 focus-visible:outline-accent"
              />
            </label>
            {!paciente && (
              <ul className="grid gap-2">
                {encontrados.map((p) => (
                  <li key={p.id}>
                    <button type="button" onClick={() => elegirPaciente(p)}
                      className="w-full rounded-lg bg-surface p-4 text-left text-xl">{p.nombre}</button>
                  </li>
                ))}
              </ul>
            )}
            {paciente && (
              <Surface>
                <div className="mb-3 flex flex-wrap items-center justify-between gap-3">
                  <h2 className="text-xl">{paciente.nombre}</h2>
                  <button type="button" className="text-accent underline" onClick={() => { setPaciente(null); setElegido(null); setTramites([]) }}>Cambiar paciente</button>
                </div>
                {tramites.length === 0 && (
                  <p className="text-text-2">
                    Este paciente no tiene trámites todavía. Crear uno desde esta pantalla aún no está disponible.
                  </p>
                )}
                <ul className="grid gap-2">
                  {tramites.map((t) => (
                    <li key={t.id}>
                      <button type="button" onClick={() => setElegido(t)}
                        className="flex w-full items-center justify-between rounded-md bg-surface-2 p-4 text-left">
                        <span>{t.aseguradora} · {t.folio ?? 'sin folio'}</span>
                        <DataBadgeTramite estado={t.estado as EstadoTramite} size="md" />
                      </button>
                    </li>
                  ))}
                </ul>
              </Surface>
            )}
          </div>
        )}
      />
    </>
  )
}
