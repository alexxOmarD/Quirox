import { useState, type FormEvent } from 'react'
import { Button, Chip, SectionHeader, Stat, Surface } from '../../lib/ui'
import { Recetas } from '../recetas/Recetas'
import { abrir, agregarAdenda, cuando, SECCIONES, SIGNOS, type Nota } from './datos'

type Props = { nota: Nota; esMedico: boolean; alCambiar: (nota: Nota) => void }

/** Nota firmada, o borrador que se mira sin ser su autor. */
export function Lectura({ nota, esMedico, alCambiar }: Props) {
  const signos = SIGNOS.filter(({ campo }) => nota.signos_vitales[campo] != null)
  return (
    <div className="grid gap-4">
      <Surface size="sm">
        <SectionHeader
          title="Signos vitales"
          size="sm"
          action={nota.estado === 'firmada' ? <Chip tone="ok">Firmada</Chip> : <Chip>Borrador</Chip>}
        />
        {signos.length === 0 ? (
          <p className="text-text-2">Sin registrar.</p>
        ) : (
          <dl className="grid grid-cols-2 gap-x-6 gap-y-4 md:grid-cols-4">
            {signos.map(({ campo, etiqueta, unidad }) => (
              <div key={campo}>
                <dt className="text-xs text-text-2">{etiqueta}</dt>
                <dd className="font-display text-2xl">
                  {Number(nota.signos_vitales[campo])} <span className="font-sans text-xs text-text-2">{unidad}</span>
                </dd>
              </div>
            ))}
          </dl>
        )}
        {nota.imc != null && <Stat className="mt-4 border-t border-line pt-4" size="sm" value={nota.imc} label="IMC, calculado" />}
      </Surface>
      <Surface size="sm">
        <div className="grid gap-6">
          {SECCIONES.map(({ campo, etiqueta }) => {
            const valor = nota[campo]
            const texto = Array.isArray(valor) ? valor.join('\n') : valor
            return (
              <section key={campo}>
                <h3 className="text-xl">{etiqueta}</h3>
                <p className={texto ? 'break-words whitespace-pre-line' : 'text-text-2'}>{texto || 'Sin registrar.'}</p>
              </section>
            )
          })}
        </div>
        {nota.firmada_en && (
          <p className="mt-6 border-t border-line pt-4 text-text-2">
            Firmada por {nota.medico_nombre} el {cuando(nota.firmada_en)}
          </p>
        )}
      </Surface>
      {nota.estado === 'firmada' && (nota.adendas.length > 0 || esMedico) && (
        <Surface size="sm">
          <SectionHeader title="Adendas" size="sm" />
          <ul className="divide-y divide-line">
            {nota.adendas.map((a) => (
              <li key={a.id} className="py-4 first:pt-0">
                <p className="break-words whitespace-pre-line">{a.texto}</p>
                <p className="text-text-2">{a.autor_nombre}, {cuando(a.creada_en)}</p>
              </li>
            ))}
          </ul>
          {esMedico && <NuevaAdenda nota={nota} alCambiar={alCambiar} />}
        </Surface>
      )}
      {esMedico && <Recetas consultaId={nota.id} />}
    </div>
  )
}

function NuevaAdenda({ nota, alCambiar }: { nota: Nota; alCambiar: (nota: Nota) => void }) {
  const [texto, setTexto] = useState('')
  const [enviando, setEnviando] = useState(false)
  const [fallo, setFallo] = useState(false)

  async function enviar(evento: FormEvent) {
    evento.preventDefault()
    setEnviando(true)
    setFallo(false)
    try {
      await agregarAdenda(nota.id, texto.trim())
      setTexto('')
      alCambiar(await abrir(nota.id))
    } catch {
      setFallo(true)
    } finally {
      setEnviando(false)
    }
  }

  return (
    <form onSubmit={(e) => void enviar(e)} className="grid justify-items-start gap-3">
      <label className="grid w-full gap-1">
        <span className="font-semibold">Agregar una adenda</span>
        <textarea
          rows={3}
          maxLength={4000}
          value={texto}
          onChange={(e) => setTexto(e.target.value)}
          placeholder="Queda con tu nombre y la fecha, y no se puede borrar"
          className="w-full rounded-lg border border-text-2 bg-surface-2 px-4 py-3 text-text placeholder:text-text-2 focus-visible:outline-2 focus-visible:outline-accent"
        />
      </label>
      {fallo && <p role="alert" className="text-bad">No se confirmó la adenda. Vuelve a abrir la nota antes de repetirla.</p>}
      <Button type="submit" disabled={enviando || !texto.trim()}>{enviando ? 'Agregando…' : 'Agregar adenda'}</Button>
    </form>
  )
}
