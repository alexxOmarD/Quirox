import { useEffect, useState, type FormEvent } from 'react'
import type { UsuarioLeer } from '../../lib/types'
import { Button, SectionHeader, Surface } from '../../lib/ui'
import {
  buscarPacientes, medicosPorElegir, mensajeDe, paraCampo, registrar,
  type Campos, type Cirugia, type Origen, type Paciente,
} from './datos'

type Props = { alGuardar: (cirugia: Cirugia) => void; alCancelar: () => void }

const entrada =
  'h-12 w-full rounded-lg border border-text-2 bg-surface-2 px-4 text-text placeholder:text-text-2 focus-visible:outline-2 focus-visible:outline-accent'
const ORIGENES: [Origen, string][] = [['programada', 'Programada'], ['urgencia', 'Urgencia']]

export function Formulario({ alGuardar, alCancelar }: Props) {
  const [campos, setCampos] = useState<Campos>(() => ({
    paciente: null, origen: 'programada', procedimiento: '', hospital: '',
    fecha: paraCampo(new Date()), equipo: '', aseguradora: '', medico: '',
  }))
  const [medicos, setMedicos] = useState<UsuarioLeer[]>([])
  const [guardando, setGuardando] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const cambiar = (cambio: Partial<Campos>) => setCampos((c) => ({ ...c, ...cambio }))

  useEffect(() => {
    const control = new AbortController()
    // Si falla, el servidor pide elegir médico cuando haga falta.
    medicosPorElegir(control.signal).then(setMedicos).catch(() => undefined)
    return () => control.abort()
  }, [])

  async function enviar(evento: FormEvent) {
    evento.preventDefault()
    setGuardando(true)
    setError(null)
    try {
      alGuardar(await registrar(campos))
    } catch (falla) {
      setError(mensajeDe(falla))
      setGuardando(false)
    }
  }

  const completo = campos.paciente && campos.procedimiento.trim() && campos.fecha && (medicos.length === 0 || campos.medico)

  return (
    <Surface>
      <SectionHeader title="Nueva cirugía" />
      <form onSubmit={(e) => void enviar(e)} className="grid gap-4">
        <fieldset className="grid grid-cols-2 gap-1 rounded-full bg-surface-2 p-1">
          <legend className="sr-only">Tipo de cirugía</legend>
          {ORIGENES.map(([valor, etiqueta]) => (
            <label key={valor}
              className="transition-quirox flex h-11 cursor-pointer items-center justify-center rounded-full font-semibold text-text-2 has-checked:bg-text has-checked:text-bg has-focus-visible:outline-2 has-focus-visible:outline-accent">
              <input type="radio" name="origen" className="sr-only" checked={campos.origen === valor}
                onChange={() => cambiar({ origen: valor })} />
              {etiqueta}
            </label>
          ))}
        </fieldset>
        <ElegirPaciente paciente={campos.paciente} alElegir={(paciente) => cambiar({ paciente })} />
        <label className="grid gap-1">
          <span className="font-semibold">Procedimiento</span>
          <input className={entrada} value={campos.procedimiento} required maxLength={200}
            onChange={(e) => cambiar({ procedimiento: e.target.value })} />
        </label>
        <div className="grid gap-4 md:grid-cols-2">
          <label className="grid min-w-0 gap-1">
            <span className="font-semibold">Fecha y hora</span>
            <input className={entrada} type="datetime-local" value={campos.fecha} required
              onChange={(e) => cambiar({ fecha: e.target.value })} />
          </label>
          <label className="grid min-w-0 gap-1">
            <span className="font-semibold">Hospital</span>
            <input className={entrada} value={campos.hospital} maxLength={120}
              onChange={(e) => cambiar({ hospital: e.target.value })} />
          </label>
        </div>
        <label className="grid gap-1">
          <span className="font-semibold">Aseguradora</span>
          <input className={entrada} value={campos.aseguradora} maxLength={80} placeholder="Vacío si paga el paciente"
            onChange={(e) => cambiar({ aseguradora: e.target.value })} />
        </label>
        <label className="grid gap-1">
          <span className="font-semibold">Equipo</span>
          <input className={entrada} value={campos.equipo} placeholder="Nombres separados por comas"
            onChange={(e) => cambiar({ equipo: e.target.value })} />
        </label>
        {medicos.length > 0 && (
          <label className="grid gap-1">
            <span className="font-semibold">Médico</span>
            <select className={entrada} value={campos.medico} required onChange={(e) => cambiar({ medico: e.target.value })}>
              <option value="">Elige quién opera</option>
              {medicos.map((m) => <option key={m.id} value={m.id}>{m.nombre}</option>)}
            </select>
          </label>
        )}
        {error && <p role="alert" className="text-bad">{error}</p>}
        <div className="flex flex-wrap gap-3">
          <Button type="submit" disabled={guardando || !completo}>{guardando ? 'Registrando…' : 'Registrar'}</Button>
          <Button variant="ghost" onClick={alCancelar} disabled={guardando}>Cancelar</Button>
        </div>
      </form>
    </Surface>
  )
}

function ElegirPaciente({ paciente, alElegir }: { paciente: Paciente | null; alElegir: (p: Paciente | null) => void }) {
  const [texto, setTexto] = useState('')
  const [hallados, setHallados] = useState<{ q: string; lista: Paciente[] } | { q: string; error: true } | null>(null)
  const q = texto.trim()

  useEffect(() => {
    if (q.length < 2) return
    const control = new AbortController()
    const espera = setTimeout(() => {
      buscarPacientes(q, control.signal)
        .then((lista) => setHallados({ q, lista }))
        .catch(() => {
          if (!control.signal.aborted) setHallados({ q, error: true })
        })
    }, 250)
    return () => {
      clearTimeout(espera)
      control.abort()
    }
  }, [q])

  if (paciente) {
    return (
      <div className="flex items-center justify-between gap-3 rounded-lg bg-surface-2 py-1 pr-1 pl-4">
        <p className="min-w-0"><span className="text-text-2">Paciente </span><span className="font-semibold break-words">{paciente.nombre}</span></p>
        <Button variant="ghost" size="sm" onClick={() => alElegir(null)}>Cambiar</Button>
      </div>
    )
  }
  const vigente = q.length >= 2 && hallados?.q === q ? hallados : null
  return (
    <div className="grid gap-1">
      <label className="grid gap-1">
        <span className="font-semibold">Paciente</span>
        <input className={entrada} type="search" value={texto} autoFocus autoComplete="off"
          placeholder="Nombre o teléfono" onChange={(e) => setTexto(e.target.value)} />
      </label>
      <div aria-live="polite">
        {vigente && 'error' in vigente && <p className="py-2 text-bad">No se pudo buscar. Inténtalo de nuevo.</p>}
        {vigente && 'lista' in vigente && vigente.lista.length === 0 && (
          <p className="py-2 text-text-2">Nadie con ese dato. Da de alta la ficha en <a href="#/pacientes" className="font-semibold text-text underline">Pacientes</a>.</p>
        )}
        {vigente && 'lista' in vigente && vigente.lista.length > 0 && (
          <ul className="divide-y divide-line">
            {vigente.lista.map((p) => (
              <li key={p.id}>
                <button type="button" onClick={() => alElegir(p)}
                  className="transition-quirox flex min-h-12 w-full cursor-pointer items-center justify-between gap-3 rounded-sm px-4 py-2 text-left hover:bg-surface-2">
                  <span className="min-w-0 font-semibold break-words">{p.nombre}</span>
                  <span className="shrink-0 text-text-2">{p.telefono}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
