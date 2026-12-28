import { useState, type FormEvent, type ReactNode } from 'react'
import { Button, Chip, SectionHeader, Surface } from '../../lib/ui'
import { useEnvio } from './envio'

export const entrada =
  'h-12 w-full rounded-lg border border-text-2 bg-surface-2 px-4 text-text placeholder:text-text-2 focus-visible:outline-2 focus-visible:outline-accent'

export function Campo({ etiqueta, children }: { etiqueta: string; children: ReactNode }) {
  return (
    <label className="grid gap-1">
      <span className="font-semibold">{etiqueta}</span>
      {children}
    </label>
  )
}

type PropsPanel = {
  titulo: string
  boton: string
  enviando: boolean
  error: string
  alEnviar: () => void
  alCancelar: () => void
  children: ReactNode
}

export function Panel({ titulo, boton, enviando, error, alEnviar, alCancelar, children }: PropsPanel) {
  function enviar(evento: FormEvent) {
    evento.preventDefault()
    alEnviar()
  }
  return (
    <Surface>
      <SectionHeader title={titulo} />
      <form onSubmit={enviar} className="grid gap-4">
        {children}
        {error && <p role="alert" className="rounded-lg bg-surface-2 p-4 font-semibold"><Chip tone="bad">Error</Chip> {error}</p>}
        <div className="flex flex-wrap gap-3">
          <Button type="submit" disabled={enviando}>{enviando ? 'Guardando…' : boton}</Button>
          <Button variant="ghost" onClick={alCancelar} disabled={enviando}>Cancelar</Button>
        </div>
      </form>
    </Surface>
  )
}

type PropsRevertir = {
  que: string
  accion: (motivo: string, llave: string) => Promise<unknown>
  alTerminar: () => void
  alDudar: () => void
}

/** Corregir no borra: pide el motivo y agrega el movimiento contrario. */
export function Revertir({ que, accion, alTerminar, alDudar }: PropsRevertir) {
  const [abierto, setAbierto] = useState(false)
  const [motivo, setMotivo] = useState('')
  const { enviar, enviando, error } = useEnvio(() => {
    setAbierto(false)
    setMotivo('')
    alTerminar()
  }, alDudar)

  if (!abierto) {
    return (
      <Button variant="ghost" size="sm" className="first:-ml-4 last:-mr-4" aria-label={`Revertir ${que}`} onClick={() => setAbierto(true)}>
        Revertir
      </Button>
    )
  }
  return (
    <form
      className="grid w-full gap-3 pt-2"
      onSubmit={(evento) => {
        evento.preventDefault()
        void enviar((llave) => accion(motivo.trim(), llave))
      }}
    >
      <Campo etiqueta={`Motivo para revertir ${que}`}>
        <input
          className={entrada} value={motivo} onChange={(e) => setMotivo(e.target.value)} required pattern=".*\S.*" maxLength={500} autoFocus
        />
      </Campo>
      {error && <p role="alert" className="font-semibold"><Chip tone="bad">Error</Chip> {error}</p>}
      <div className="flex flex-wrap gap-3">
        <Button type="submit" size="sm" variant="secondary" disabled={enviando}>
          {enviando ? 'Revirtiendo…' : 'Confirmar'}
        </Button>
        <Button size="sm" variant="ghost" disabled={enviando} onClick={() => setAbierto(false)}>Cancelar</Button>
      </div>
    </form>
  )
}
