import { useState, type FormEvent } from 'react'
import { Button, Chip, SectionHeader, Surface } from '../../lib/ui'
import { camposDe, crear, editar, ErrorApi, type Campos, type Duplicado, type Paciente } from './datos'

type Props = { paciente?: Paciente; alGuardar: () => void; alCancelar: () => void }

const entrada =
  'h-12 w-full rounded-lg border border-text-2 bg-surface-2 px-4 text-text placeholder:text-text-2 focus-visible:outline-2 focus-visible:outline-accent'

export function Formulario({ paciente, alGuardar, alCancelar }: Props) {
  const [campos, setCampos] = useState<Campos>(camposDe(paciente))
  const [guardando, setGuardando] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [duplicados, setDuplicados] = useState<Duplicado[]>([])

  const cambiar = (campo: keyof Campos, valor: string) => {
    setCampos({ ...campos, [campo]: valor })
    setDuplicados([])
  }

  async function guardar(confirmar: boolean) {
    setGuardando(true)
    setError(null)
    try {
      await (paciente ? editar(paciente.id, campos, confirmar) : crear(campos, confirmar))
      alGuardar()
    } catch (falla) {
      if (falla instanceof ErrorApi && falla.estado === 409) setDuplicados(falla.duplicados)
      else if (falla instanceof ErrorApi && falla.estado === 403) setError('Tu rol no permite guardar pacientes.')
      else setError('No se pudo guardar. Revisa los datos e inténtalo de nuevo.')
    } finally {
      setGuardando(false)
    }
  }

  function enviar(evento: FormEvent) {
    evento.preventDefault()
    void guardar(false)
  }

  return (
    <Surface>
      <SectionHeader title={paciente ? 'Editar paciente' : 'Nuevo paciente'} />
      <form onSubmit={enviar} className="grid gap-4">
        <label className="grid gap-1">
          <span className="font-semibold">Nombre</span>
          <input className={entrada} value={campos.nombre} required maxLength={200}
            onChange={(e) => cambiar('nombre', e.target.value)} />
        </label>
        <div className="grid gap-4 md:grid-cols-2">
          <label className="grid gap-1">
            <span className="font-semibold">Teléfono</span>
            <input className={entrada} value={campos.telefono} maxLength={20} inputMode="tel"
              onChange={(e) => cambiar('telefono', e.target.value)} />
          </label>
          <label className="grid gap-1">
            <span className="font-semibold">Nacimiento</span>
            <input className={entrada} type="date" value={campos.nacimiento}
              onChange={(e) => cambiar('nacimiento', e.target.value)} />
          </label>
        </div>
        <label className="grid gap-1">
          <span className="font-semibold">Alergias</span>
          <input className={entrada} value={campos.alergias} placeholder="Separadas por comas"
            onChange={(e) => cambiar('alergias', e.target.value)} />
        </label>
        <label className="grid gap-1">
          <span className="font-semibold">Antecedentes</span>
          <textarea rows={4} className="w-full rounded-lg border border-text-2 bg-surface-2 px-4 py-3 text-text focus-visible:outline-2 focus-visible:outline-accent" value={campos.antecedentes}
            onChange={(e) => cambiar('antecedentes', e.target.value)} />
        </label>

        {duplicados.length > 0 && (
          <div role="alert" className="grid gap-3 rounded-lg bg-surface-2 p-4">
            <p className="font-semibold">
              <Chip tone="warn">Posible duplicado</Chip> Ya hay una ficha con ese teléfono:
            </p>
            <ul className="grid gap-1 text-text-2">
              {duplicados.map((d) => (
                <li key={d.id}>{d.nombre} · {d.telefono}</li>
              ))}
            </ul>
            <div>
              <Button variant="secondary" size="sm" disabled={guardando} onClick={() => void guardar(true)}>
                Es otra persona, guardar igual
              </Button>
            </div>
          </div>
        )}
        {error && <p role="alert" className="text-bad">{error}</p>}

        <div className="flex flex-wrap gap-3">
          <Button type="submit" disabled={guardando || !campos.nombre.trim()}>
            {guardando ? 'Guardando…' : 'Guardar paciente'}
          </Button>
          <Button variant="ghost" onClick={alCancelar} disabled={guardando}>Cancelar</Button>
        </div>
      </form>
    </Surface>
  )
}
