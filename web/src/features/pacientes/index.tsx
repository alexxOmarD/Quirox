import { MagnifyingGlass, UsersThree } from '@phosphor-icons/react'
import { useCallback, useEffect, useState } from 'react'
import { Button, Chip, PageHeader, PageLayout, Surface } from '../../lib/ui'
import { buscar, ErrorApi, POR_PAGINA, type Pagina, type Paciente } from './datos'
import { Formulario } from './Formulario'

// App.tsx pide estas tres exportaciones junto al componente (web/DESIGN.md §Shell).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Pacientes'
export const icon = UsersThree
export const order = 20
/* eslint-enable react-refresh/only-export-components */

type Carga =
  | { tipo: 'cargando' }
  | { tipo: 'error'; sinPermiso: boolean }
  | { tipo: 'listo'; pagina: Pagina }

type Edicion = { paciente?: Paciente } | null

export default function Pacientes() {
  const [texto, setTexto] = useState('')
  const [consulta, setConsulta] = useState('')
  const [desplazar, setDesplazar] = useState(0)
  const [resultado, setResultado] = useState<{ clave: string; carga: Carga } | null>(null)
  const [edicion, setEdicion] = useState<Edicion>(null)
  const [version, setVersion] = useState(0)

  // La búsqueda espera a que se deje de escribir y vuelve a la primera página.
  useEffect(() => {
    const espera = setTimeout(() => {
      setConsulta(texto)
      setDesplazar(0)
    }, 250)
    return () => clearTimeout(espera)
  }, [texto])

  // Mientras el resultado guardado no sea de esta búsqueda, se muestra «cargando».
  const clave = `${consulta}|${desplazar}|${version}`
  const carga: Carga = resultado?.clave === clave ? resultado.carga : { tipo: 'cargando' }

  useEffect(() => {
    const control = new AbortController()
    buscar(consulta, desplazar, control.signal)
      .then((pagina) => setResultado({ clave, carga: { tipo: 'listo', pagina } }))
      .catch((falla: unknown) => {
        if (control.signal.aborted) return
        const sinPermiso = falla instanceof ErrorApi && falla.estado === 403
        setResultado({ clave, carga: { tipo: 'error', sinPermiso } })
      })
    return () => control.abort()
  }, [clave, consulta, desplazar])

  const guardado = useCallback(() => {
    setEdicion(null)
    setVersion((v) => v + 1)
  }, [])

  if (edicion) {
    return (
      <>
        <PageHeader title="Pacientes" subtitle="Alta y edición de fichas" />
        <PageLayout
          recipe="flow"
          main={<Formulario paciente={edicion.paciente} alGuardar={guardado} alCancelar={() => setEdicion(null)} />}
        />
      </>
    )
  }

  return (
    <>
      <PageHeader
        title="Pacientes"
        subtitle="Busca por nombre o teléfono"
        actions={<Button onClick={() => setEdicion({})}>Nuevo paciente</Button>}
      />
      <PageLayout
        recipe="list"
        main={
          <div className="grid gap-4">
            <label className="relative block">
              <span className="sr-only">Buscar por nombre o teléfono</span>
              <MagnifyingGlass size={24} className="pointer-events-none absolute top-1/2 left-4 -translate-y-1/2 text-text-2" />
              <input
                type="search"
                value={texto}
                onChange={(e) => setTexto(e.target.value)}
                placeholder="Nombre o teléfono"
                maxLength={80}
                className="h-14 w-full rounded-full border border-text-2 bg-surface pr-6 pl-14 text-xl text-text placeholder:text-text-2 focus-visible:outline-2 focus-visible:outline-accent"
              />
            </label>
            <Resultado carga={carga} desplazar={desplazar} alElegir={(paciente) => setEdicion({ paciente })} alPaginar={setDesplazar} hayBusqueda={consulta.trim() !== ''} />
          </div>
        }
      />
    </>
  )
}

type PropsResultado = {
  carga: Carga
  desplazar: number
  hayBusqueda: boolean
  alElegir: (paciente: Paciente) => void
  alPaginar: (desplazar: number) => void
}

function Resultado({ carga, desplazar, hayBusqueda, alElegir, alPaginar }: PropsResultado) {
  if (carga.tipo === 'cargando') {
    return <Surface aria-busy="true"><p className="text-text-2">Cargando pacientes…</p></Surface>
  }
  if (carga.tipo === 'error') {
    return (
      <Surface role="alert">
        <p className="font-semibold">{carga.sinPermiso ? 'Tu rol no permite ver pacientes.' : 'No se pudieron cargar los pacientes.'}</p>
        {!carga.sinPermiso && <p className="mt-1 text-text-2">Revisa tu conexión y vuelve a intentarlo.</p>}
      </Surface>
    )
  }
  const { items, total } = carga.pagina
  if (items.length === 0) {
    return (
      <Surface>
        <p className="font-semibold">{hayBusqueda ? 'Ningún paciente coincide con la búsqueda.' : 'Aún no hay pacientes.'}</p>
        <p className="mt-1 text-text-2">{hayBusqueda ? 'Prueba con otro nombre o teléfono.' : 'Crea la primera ficha con «Nuevo paciente».'}</p>
      </Surface>
    )
  }
  return (
    <Surface>
      <ol className="divide-y divide-line">
        {items.map((p, i) => (
          <li key={p.id}>
            <button
              type="button"
              onClick={() => alElegir(p)}
              className="grid w-full cursor-pointer grid-cols-[2rem_minmax(0,1fr)] items-start gap-3 py-4 text-left hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-accent md:grid-cols-[2rem_minmax(0,1fr)_auto]"
            >
              <span className="font-display text-xs text-accent">{String(desplazar + i + 1).padStart(2, '0')}</span>
              <span className="min-w-0">
                <span className="block font-display text-xl break-words">{p.nombre}</span>
                <span className="block text-text-2">{p.telefono ?? 'Sin teléfono'}</span>
                {p.antecedentes && <span className="block text-text-2 md:truncate">{p.antecedentes}</span>}
              </span>
              <span className="col-start-2 flex flex-wrap gap-1 md:col-start-3 md:justify-end">
                {p.alergias.map((a) => (
                  <Chip key={a} tone="warn">{a}</Chip>
                ))}
              </span>
            </button>
          </li>
        ))}
      </ol>
      <div className="mt-4 flex items-center justify-between gap-3">
        <p className="text-text-2">
          {desplazar + 1}–{desplazar + items.length} de {total}
        </p>
        <div className="flex gap-2">
          <Button variant="secondary" size="sm" disabled={desplazar === 0} onClick={() => alPaginar(Math.max(0, desplazar - POR_PAGINA))}>
            Anterior
          </Button>
          <Button variant="secondary" size="sm" disabled={desplazar + POR_PAGINA >= total} onClick={() => alPaginar(desplazar + POR_PAGINA)}>
            Siguiente
          </Button>
        </div>
      </div>
    </Surface>
  )
}
