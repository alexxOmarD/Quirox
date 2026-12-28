import { MagnifyingGlass, UserCircle } from '@phosphor-icons/react'
import { useEffect, useState, useSyncExternalStore } from 'react'
import { Button, PageHeader, PageLayout, Surface } from '../../lib/ui'
import { buscar, ErrorApi, type Paciente } from '../cobros/datos'
import { Historia } from './Historia'

// App.tsx pide estas exportaciones junto al componente (web/DESIGN.md §Shell).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Ficha del paciente'
export const icon = UserCircle
export const order = 25
/* eslint-enable react-refresh/only-export-components */

type Resultado = { clave: string; pacientes: Paciente[]; total: number } | { clave: string; error: string }

// `#/ficha/<id>` abre a un paciente: así funcionan «atrás» y recargar, y otra pantalla puede enlazarlo.
const suscribir = (avisar: () => void) => {
  window.addEventListener('hashchange', avisar)
  return () => window.removeEventListener('hashchange', avisar)
}
const idDeLaLiga = () => /^#\/ficha\/([^/?]+)/.exec(window.location.hash)?.[1] ?? null
const abrir = (id?: string) => { window.location.hash = id ? `#/ficha/${id}` : '#/ficha' }

export default function PaginaFicha() {
  const id = useSyncExternalStore(suscribir, idDeLaLiga)
  // `key`: al cambiar de paciente no queda en pantalla nada del anterior.
  return id ? <Historia key={id} id={id} alCambiar={() => abrir()} /> : <Buscador />
}

function Buscador() {
  const [texto, setTexto] = useState('')
  const [consulta, setConsulta] = useState('')
  const [intento, setIntento] = useState(0)
  const [resultado, setResultado] = useState<Resultado | null>(null)
  const clave = `${consulta}|${intento}`

  useEffect(() => {
    const espera = setTimeout(() => setConsulta(texto), 250)
    return () => clearTimeout(espera)
  }, [texto])

  useEffect(() => {
    const control = new AbortController()
    buscar(consulta, control.signal)
      .then(({ items, total }) => setResultado({ clave, pacientes: items, total }))
      .catch((falla: unknown) => {
        if (control.signal.aborted) return
        const sinPermiso = falla instanceof ErrorApi && falla.estado === 403
        setResultado({ clave, error: sinPermiso ? 'Tu rol no permite ver pacientes.' : 'No se pudieron cargar los pacientes. Revisa tu conexión.' })
      })
    return () => control.abort()
  }, [consulta, clave])

  return (
    <>
      <PageHeader title="Ficha del paciente" subtitle="Elige al paciente para ver su historia" />
      <PageLayout
        recipe="list"
        main={
          <div className="grid gap-4">
            <label className="relative block">
              <span className="sr-only">Buscar por nombre o teléfono</span>
              <MagnifyingGlass size={24} className="pointer-events-none absolute top-1/2 left-4 -translate-y-1/2 text-text-2" />
              <input
                type="search" value={texto} onChange={(e) => setTexto(e.target.value)}
                placeholder="Nombre o teléfono" maxLength={80}
                className="h-14 w-full rounded-full border border-text-2 bg-surface pr-6 pl-14 text-xl text-text placeholder:text-text-2 focus-visible:outline-2 focus-visible:outline-accent"
              />
            </label>
            <Lista
              resultado={resultado?.clave === clave ? resultado : null} buscando={consulta.trim() !== ''}
              alReintentar={() => setIntento((n) => n + 1)}
            />
          </div>
        }
      />
    </>
  )
}

type PropsLista = { resultado: Resultado | null; buscando: boolean; alReintentar: () => void }

function Lista({ resultado, buscando, alReintentar }: PropsLista) {
  if (!resultado) return <Surface aria-busy="true"><p className="text-text-2">Cargando pacientes…</p></Surface>
  if ('error' in resultado) {
    return (
      <Surface role="alert">
        <p className="mb-4 font-semibold">{resultado.error}</p>
        <Button variant="secondary" onClick={alReintentar}>Reintentar</Button>
      </Surface>
    )
  }
  const { pacientes, total } = resultado
  if (pacientes.length === 0) {
    return <Surface><p className="font-semibold">{buscando ? 'Ningún paciente coincide con la búsqueda.' : 'Aún no hay pacientes.'}</p></Surface>
  }
  return (
    <Surface>
      <ul className="divide-y divide-line">
        {pacientes.map((p) => (
          <li key={p.id}>
            <button
              type="button" onClick={() => abrir(p.id)}
              className="grid min-h-12 w-full cursor-pointer gap-1 py-4 text-left hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-accent"
            >
              <span className="text-xl font-semibold">{p.nombre}</span>
              {p.telefono && <span className="text-text-2">{p.telefono}</span>}
            </button>
          </li>
        ))}
      </ul>
      {total > pacientes.length && <p className="pt-4 text-text-2">Hay más pacientes. Escribe el nombre para encontrarlo.</p>}
    </Surface>
  )
}
