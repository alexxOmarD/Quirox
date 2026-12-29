import { type FormEvent, useEffect, useState } from 'react'
import { Button, Chip, SectionHeader, Surface } from '../../lib/ui'
import {
  crearNota,
  fechaDeNota,
  MENCIONES_MAX,
  notasDe,
  type Nota,
  type Persona,
  type RecursoTipo,
  TEXTO_MAX,
} from './datos'

type Props = {
  recursoTipo: RecursoTipo
  recursoId: string
  /** Quién puede recibir una mención: las personas del consultorio, que pone la pantalla anfitriona. */
  personas: Persona[]
  /** Etiqueta de la sección; el registro al que se liga lo dice la pantalla que la monta. */
  titulo?: string
}

type Carga = { notas: Nota[] } | { error: true }

/** Hilo de notas internas de un registro: la más antigua arriba, la caja para escribir abajo. */
export default function HiloNotas({ recursoTipo, recursoId, personas, titulo = 'Notas internas' }: Props) {
  const [version, setVersion] = useState(0)
  const [carga, setCarga] = useState<Carga | null>(null)
  const [texto, setTexto] = useState('')
  const [menciones, setMenciones] = useState<string[]>([])
  const [enviando, setEnviando] = useState(false)
  const [fallo, setFallo] = useState<string | null>(null)

  useEffect(() => {
    const control = new AbortController()
    notasDe(recursoTipo, recursoId, control.signal)
      .then((notas) => setCarga({ notas }))
      .catch(() => {
        if (!control.signal.aborted) setCarga({ error: true })
      })
    return () => control.abort()
  }, [recursoTipo, recursoId, version])

  const nombres = new Map(personas.map((p) => [p.id, p.nombre]))
  const nombreDe = (id: string) => nombres.get(id) ?? 'Persona del consultorio'

  function alternar(id: string) {
    setMenciones((actual) =>
      actual.includes(id)
        ? actual.filter((x) => x !== id)
        : actual.length < MENCIONES_MAX
          ? [...actual, id]
          : actual,
    )
  }

  async function publicar(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    const limpio = texto.trim()
    if (!limpio || enviando) return
    setEnviando(true)
    setFallo(null)
    try {
      await crearNota(recursoTipo, recursoId, limpio, menciones)
      setTexto('')
      setMenciones([])
    } catch {
      setFallo('No se pudo publicar la nota. Tu texto sigue aquí; inténtalo de nuevo.')
    } finally {
      setEnviando(false)
      setVersion((v) => v + 1)
    }
  }

  return (
    <Surface>
      <SectionHeader title={titulo} size="sm" action={carga && 'notas' in carga ? <Chip>{carga.notas.length}</Chip> : undefined} />

      {carga === null ? (
        <p className="text-text-2">Cargando notas…</p>
      ) : 'error' in carga ? (
        <div className="grid justify-items-start gap-3">
          <p role="alert" className="text-bad">No se pudieron cargar las notas.</p>
          <Button variant="secondary" size="sm" onClick={() => setVersion((v) => v + 1)}>Reintentar</Button>
        </div>
      ) : carga.notas.length === 0 ? (
        <p className="text-text-2">Todavía no hay notas en este registro.</p>
      ) : (
        <ol aria-label="Hilo de notas" className="grid gap-4">
          {carga.notas.map((nota, indice) => (
            <li key={nota.id} className="grid min-w-0 grid-cols-[auto_1fr] gap-x-3 gap-y-1 border-t border-line pt-3 first:border-t-0 first:pt-0">
              <span aria-hidden className="row-span-3 font-semibold tabular-nums text-accent">
                {String(indice + 1).padStart(2, '0')}
              </span>
              <p className="flex flex-wrap gap-x-3 text-sm text-text-2">
                <span className="font-semibold text-text">{nombreDe(nota.autor_id)}</span>
                <time dateTime={nota.creada_en}>{fechaDeNota(nota.creada_en)}</time>
              </p>
              <p className="whitespace-pre-wrap break-words">{nota.texto}</p>
              {nota.menciones.length > 0 && (
                <p className="flex flex-wrap gap-2 text-sm text-text-2">
                  <span>Mencionó a</span>
                  {nota.menciones.map((id) => (
                    <Chip key={id}>{nombreDe(id)}</Chip>
                  ))}
                </p>
              )}
            </li>
          ))}
        </ol>
      )}

      <form onSubmit={publicar} className="mt-6 grid min-w-0 gap-3 border-t border-line pt-4" aria-label="Escribir una nota">
        <label className="grid min-w-0 gap-1 text-sm text-text-2">
          Nota interna (solo el consultorio la ve)
          <textarea
            value={texto}
            onChange={(e) => setTexto(e.target.value)}
            maxLength={TEXTO_MAX}
            rows={3}
            className="w-full min-w-0 rounded-lg border border-line bg-surface p-3 text-text focus:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          />
        </label>

        {personas.length > 0 && (
          <fieldset className="grid gap-2">
            <legend className="text-sm text-text-2">Mencionar a (crea un pendiente para esa persona)</legend>
            <div className="flex flex-wrap gap-2">
              {personas.map((p) => {
                const activa = menciones.includes(p.id)
                return (
                  <button
                    key={p.id}
                    type="button"
                    aria-pressed={activa}
                    onClick={() => alternar(p.id)}
                    className={`rounded-full border px-3 py-1 text-sm focus:outline-none focus-visible:ring-2 focus-visible:ring-accent ${activa ? 'border-text bg-surface-2 font-semibold text-text' : 'border-line bg-surface text-text'}`}
                  >
                    {p.nombre}
                  </button>
                )
              })}
            </div>
          </fieldset>
        )}

        {fallo && <p role="alert" className="text-bad">{fallo}</p>}
        <div>
          <Button type="submit" disabled={enviando || texto.trim() === ''}>
            {enviando ? 'Publicando…' : 'Publicar nota'}
          </Button>
        </div>
      </form>
    </Surface>
  )
}
