import { useState } from 'react'
import { Button, Chip } from '../../lib/ui'
import {
  CAMPOS_FISCAL, CAMPOS_POLIZA, extraer, mensajeDe, resolver,
  type Campo, type Extraido, type Propuesta,
} from './datos'

type Props = {
  documentoId: string
  tipo: 'constancia_fiscal' | 'poliza'
  /** La aceptación ya escribió el perfil o la póliza: quien muestra el paciente los vuelve a pedir. */
  alAceptar: () => Promise<void>
}

const base =
  'w-full rounded-lg border border-text-2 bg-surface-2 px-3 py-2 text-text focus-visible:outline-2 focus-visible:outline-accent'

/** Campos propuestos junto al documento. Solo los campos con dato dicen «propuesto por IA» (E9). */
export function Extraccion({ documentoId, tipo, alAceptar }: Props) {
  const campos = tipo === 'constancia_fiscal' ? CAMPOS_FISCAL : CAMPOS_POLIZA
  const titulo = tipo === 'constancia_fiscal' ? 'Datos de la constancia' : 'Datos de la póliza'
  const [propuesta, setPropuesta] = useState<Extraido | null>(null)
  const [valores, setValores] = useState<Propuesta>({})
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const pedir = async () => {
    setOcupado(true)
    setError(null)
    try {
      const nueva = await extraer(documentoId)
      setPropuesta(nueva)
      setValores(nueva.propuesta)
    } catch (falla) {
      setError(mensajeDe(falla))
    } finally {
      setOcupado(false)
    }
  }

  const aceptar = async () => {
    if (!propuesta) return
    setOcupado(true)
    setError(null)
    try {
      await resolver(propuesta.solicitud_ia_id, 'aceptar', valores)
      setPropuesta(null)
      await alAceptar()
    } catch (falla) {
      setError(mensajeDe(falla))
    } finally {
      setOcupado(false)
    }
  }

  const descartar = async () => {
    if (!propuesta) return
    setOcupado(true)
    setError(null)
    try {
      await resolver(propuesta.solicitud_ia_id, 'descartar', {})
      setPropuesta(null)
    } catch (falla) {
      setError(mensajeDe(falla))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <div className="grid gap-3 border-t border-line pt-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="text-lg font-semibold">{titulo}</h3>
        {!propuesta && (
          <Button variant="secondary" className="whitespace-nowrap" onClick={pedir} disabled={ocupado}>
            {ocupado ? 'Extrayendo…' : 'Extraer con IA'}
          </Button>
        )}
      </div>
      {error && (
        <p role="alert" className="rounded-lg border border-bad px-3 py-2 text-sm text-bad">
          {error}
        </p>
      )}
      {propuesta && (
        <div className="grid gap-4">
          <p className="text-sm text-text-2">Revisa cada dato antes de guardar. Nada se guarda sin tu confirmación.</p>
          {campos.map(({ campo, etiqueta }) => {
            const valor = (valores[campo as Campo] ?? '') as string
            return (
              <label key={campo} className="grid gap-1 text-sm">
                <span className="flex flex-wrap items-center gap-2 font-semibold">
                  {etiqueta}
                  {valor ? <Chip>propuesto por IA</Chip> : <Chip tone="warn">sin dato · captúralo</Chip>}
                </span>
                <input
                  className={base}
                  value={valor}
                  placeholder="Captúralo a mano"
                  onChange={(e) => setValores({ ...valores, [campo]: e.target.value || null })}
                />
              </label>
            )
          })}
          <div className="flex flex-wrap gap-3">
            <Button className="whitespace-nowrap" onClick={aceptar} disabled={ocupado}>Aceptar y guardar</Button>
            <Button variant="ghost" className="whitespace-nowrap" onClick={descartar} disabled={ocupado}>Descartar</Button>
          </div>
        </div>
      )}
    </div>
  )
}
