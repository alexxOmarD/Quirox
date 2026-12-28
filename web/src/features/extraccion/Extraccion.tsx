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
  'w-full border border-text-2 bg-surface-2 px-3 py-2 text-text focus-visible:outline-2 focus-visible:outline-accent'

/** Campos propuestos junto al documento. Cada uno es «propuesto por IA» hasta que una persona lo resuelve (E9). */
export function Extraccion({ documentoId, tipo, alAceptar }: Props) {
  const campos = tipo === 'constancia_fiscal' ? CAMPOS_FISCAL : CAMPOS_POLIZA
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
        <h3 className="text-lg font-semibold">Datos del documento</h3>
        <Button className="whitespace-nowrap" onClick={pedir} disabled={ocupado}>Extraer con IA</Button>
      </div>
      {error && <p role="alert" className="mt-2 text-sm text-text">{error}</p>}
      {propuesta && (
        <div className="mt-4 flex flex-col gap-4">
          <Chip tone="accent" className="justify-self-start">Propuesta de IA · sin guardar</Chip>
          {campos.map(({ campo, etiqueta }) => (
            <label key={campo} className="flex flex-col gap-1 text-sm">
              <span className="flex items-center gap-2 font-semibold">
                {etiqueta} <Chip>propuesto por IA</Chip>
              </span>
              <input
                className={base}
                value={(valores[campo as Campo] ?? '') as string}
                placeholder="Vacío: captúralo a mano"
                onChange={(e) => setValores({ ...valores, [campo]: e.target.value || null })}
              />
            </label>
          ))}
          <div className="flex gap-3">
            <Button className="whitespace-nowrap" onClick={aceptar} disabled={ocupado}>Aceptar y guardar</Button>
            <Button className="whitespace-nowrap" onClick={descartar} disabled={ocupado}>Descartar</Button>
          </div>
        </div>
      )}
    </div>
  )
}
