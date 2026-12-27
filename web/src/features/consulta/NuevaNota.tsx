import { useEffect, useState } from 'react'
import { Button, SectionHeader, Surface } from '../../lib/ui'
import { buscarPacientes, crear, type Nota, type Paciente } from './datos'

type Hallados = { q: string; lista: Paciente[] | null }

/** Elegir al paciente crea el borrador y abre la nota. */
export function NuevaNota({ alCrear, alCancelar }: { alCrear: (nota: Nota) => void; alCancelar: () => void }) {
  const [texto, setTexto] = useState('')
  const [hallados, setHallados] = useState<Hallados | null>(null)
  const [creando, setCreando] = useState(false)
  const [fallo, setFallo] = useState(false)
  const q = texto.trim()

  useEffect(() => {
    if (q.length < 2) return
    const control = new AbortController()
    const espera = setTimeout(() => {
      buscarPacientes(q, control.signal)
        .then((lista) => setHallados({ q, lista }))
        .catch(() => {
          if (!control.signal.aborted) setHallados({ q, lista: null })
        })
    }, 250)
    return () => {
      clearTimeout(espera)
      control.abort()
    }
  }, [q])

  async function elegir(paciente: Paciente) {
    setCreando(true)
    setFallo(false)
    try {
      alCrear(await crear(paciente.id))
    } catch {
      setFallo(true)
      setCreando(false)
    }
  }

  const vigente = q.length >= 2 && hallados?.q === q ? hallados : null
  return (
    <Surface>
      <SectionHeader title="¿A quién atiendes?" />
      <label className="grid gap-1">
        <span className="font-semibold">Paciente</span>
        <input
          type="search"
          value={texto}
          autoFocus
          autoComplete="off"
          placeholder="Nombre o teléfono"
          onChange={(e) => setTexto(e.target.value)}
          className="h-12 w-full rounded-lg border border-text-2 bg-surface-2 px-4 text-text placeholder:text-text-2 focus-visible:outline-2 focus-visible:outline-accent"
        />
      </label>
      <div aria-live="polite" className="my-3">
        {fallo && <p className="py-2 text-bad">No se pudo abrir la nota. Inténtalo de nuevo.</p>}
        {vigente?.lista === null && <p className="py-2 text-bad">No se pudo buscar. Inténtalo de nuevo.</p>}
        {vigente?.lista?.length === 0 && (
          <p className="py-2 text-text-2">
            Nadie con ese dato. Da de alta la ficha en <a href="#/pacientes" className="font-semibold text-text underline">Pacientes</a>.
          </p>
        )}
        <ul className="divide-y divide-line">
          {vigente?.lista?.map((p) => (
            <li key={p.id}>
              <button
                type="button"
                disabled={creando}
                onClick={() => void elegir(p)}
                className="transition-quirox flex min-h-12 w-full cursor-pointer items-center justify-between gap-3 rounded-sm px-4 py-2 text-left hover:bg-surface-2"
              >
                <span className="min-w-0 font-semibold break-words">{p.nombre}</span>
                <span className="shrink-0 text-text-2">{p.telefono}</span>
              </button>
            </li>
          ))}
        </ul>
      </div>
      <Button variant="ghost" disabled={creando} onClick={alCancelar}>Cancelar</Button>
    </Surface>
  )
}
