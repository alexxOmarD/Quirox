import { CurrencyDollar, MagnifyingGlass } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { PageHeader, PageLayout, Surface } from '../../lib/ui'
import { buscar, ErrorApi, type Paciente } from './datos'
import { EstadoDeCuenta } from './EstadoDeCuenta'

// App.tsx pide estas exportaciones junto al componente (web/DESIGN.md §Shell).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Cobros'
export const icon = CurrencyDollar
export const order = 50
/* eslint-enable react-refresh/only-export-components */

type Resultado = { consulta: string; pacientes: Paciente[]; total: number } | { consulta: string; error: string }

export default function Cobros() {
  const [texto, setTexto] = useState('')
  const [consulta, setConsulta] = useState('')
  const [resultado, setResultado] = useState<Resultado | null>(null)
  const [elegido, setElegido] = useState<Paciente | null>(null)

  useEffect(() => {
    const espera = setTimeout(() => setConsulta(texto), 250)
    return () => clearTimeout(espera)
  }, [texto])

  useEffect(() => {
    const control = new AbortController()
    buscar(consulta, control.signal)
      .then(({ items, total }) => setResultado({ consulta, pacientes: items, total }))
      .catch((falla: unknown) => {
        if (control.signal.aborted) return
        const sinPermiso = falla instanceof ErrorApi && falla.estado === 403
        setResultado({
          consulta,
          error: sinPermiso ? 'Tu rol no permite ver pacientes.' : 'No se pudieron cargar los pacientes. Revisa tu conexión.',
        })
      })
    return () => control.abort()
  }, [consulta])

  if (elegido) return <EstadoDeCuenta paciente={elegido} alVolver={() => setElegido(null)} />

  return (
    <>
      <PageHeader title="Cobros" subtitle="Elige al paciente para ver su cuenta" />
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
            <Lista resultado={resultado?.consulta === consulta ? resultado : null} alElegir={setElegido} />
          </div>
        }
      />
    </>
  )
}

function Lista({ resultado, alElegir }: { resultado: Resultado | null; alElegir: (p: Paciente) => void }) {
  if (!resultado) return <Surface aria-busy="true"><p className="text-text-2">Cargando pacientes…</p></Surface>
  if ('error' in resultado) return <Surface role="alert"><p className="font-semibold">{resultado.error}</p></Surface>
  if (resultado.pacientes.length === 0) {
    return (
      <Surface>
        <p className="font-semibold">{resultado.consulta.trim() ? 'Ningún paciente coincide con la búsqueda.' : 'Aún no hay pacientes.'}</p>
      </Surface>
    )
  }
  return (
    <Surface>
      <ul className="divide-y divide-line">
        {resultado.pacientes.map((p) => (
          <li key={p.id}>
            <button
              type="button" onClick={() => alElegir(p)}
              className="grid min-h-12 w-full cursor-pointer gap-1 py-4 text-left hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-accent"
            >
              <span className="text-xl font-semibold">{p.nombre}</span>
              {p.telefono && <span className="text-text-2">{p.telefono}</span>}
            </button>
          </li>
        ))}
      </ul>
      {resultado.total > resultado.pacientes.length && (
        <p className="pt-4 text-text-2">Hay más pacientes. Escribe el nombre para encontrarlo.</p>
      )}
    </Surface>
  )
}
