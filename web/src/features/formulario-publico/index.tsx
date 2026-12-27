import { ChatCircleText } from '@phosphor-icons/react'
import { useState, type FormEvent } from 'react'
import { Button, Chip, PageHeader, PageLayout, SectionHeader, Surface } from '../../lib/ui'
import { consultorioDeLaLiga, enviar, mensajeDe, type Campos, type Creada } from './datos'

// App.tsx pide estas exportaciones junto al componente (web/DESIGN.md §Shell).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Formulario'
export const icon = ChatCircleText
export const order = 95
/** La liga `#/formulario-publico/<consultorio>` la abre un paciente sin cuenta: se ve sin la barra. */
export const publica = (hash: string) => consultorioDeLaLiga(hash) !== null
/* eslint-enable react-refresh/only-export-components */

const entrada =
  'h-12 w-full rounded-lg border border-text-2 bg-surface-2 px-4 text-text placeholder:text-text-2 focus-visible:outline-2 focus-visible:outline-accent'

const vacio: Campos = { nombre: '', telefono: '', motivo: '', aseguradora: '', atencion: false, iaTerceros: false, web: '' }

export default function FormularioPublico() {
  const consultorio = consultorioDeLaLiga(window.location.hash)
  const [campos, setCampos] = useState<Campos>(vacio)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [creada, setCreada] = useState<Creada | null>(null)

  const poner = <K extends keyof Campos>(clave: K, valor: Campos[K]) => setCampos((c) => ({ ...c, [clave]: valor }))

  async function mandar(evento: FormEvent) {
    evento.preventDefault()
    if (!consultorio) return
    setOcupado(true)
    setError(null)
    try {
      const respuesta = await enviar(consultorio, campos)
      setCreada(respuesta)
      setCampos(vacio)
      // El celular abre WhatsApp con el mensaje y el folio; si el navegador lo bloquea queda el botón.
      window.open(respuesta.liga_whatsapp, '_blank', 'noopener')
    } catch (falla) {
      setError(mensajeDe(falla))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <>
      <p className="mb-6 flex items-center gap-2 font-display text-xl">
        <span className="size-2.5 rounded-full bg-accent" aria-hidden="true" />
        Quirox
      </p>
      <PageHeader title="Pide tu cita" subtitle="Cuéntanos qué necesitas y el consultorio te contacta" />
      <PageLayout
        recipe="flow"
        main={
          <Surface>
            {!consultorio ? (
              <p className="text-text-2">Abre la liga que te dio tu consultorio para pedir tu cita.</p>
            ) : creada ? (
              <div className="grid gap-4">
                <SectionHeader title="Recibimos tu solicitud" action={<Chip tone="ok">{creada.folio}</Chip>} />
                <p className="text-text-2">
                  Guarda tu folio. Para avanzar más rápido, mándanos el mensaje por WhatsApp: ya lleva tus datos.
                </p>
                <div className="flex flex-wrap gap-3">
                  <a
                    href={creada.liga_whatsapp}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="transition-quirox inline-flex h-12 items-center justify-center rounded-full bg-accent px-6 font-semibold text-accent-ink hover:brightness-110"
                  >
                    Abrir WhatsApp
                  </a>
                  <Button variant="ghost" onClick={() => setCreada(null)}>Enviar otra solicitud</Button>
                </div>
              </div>
            ) : (
              <form onSubmit={(e) => void mandar(e)} className="grid gap-5">
                <SectionHeader title="Tus datos" />
                <label className="grid gap-1">
                  <span className="font-semibold">Nombre completo</span>
                  <input className={entrada} value={campos.nombre} required maxLength={200} autoComplete="name"
                    onChange={(e) => poner('nombre', e.target.value)} />
                </label>
                <label className="grid gap-1">
                  <span className="font-semibold">Teléfono</span>
                  <input className={entrada} type="tel" value={campos.telefono} required maxLength={40} autoComplete="tel"
                    onChange={(e) => poner('telefono', e.target.value)} />
                </label>
                <label className="grid gap-1">
                  <span className="font-semibold">Motivo de la consulta</span>
                  <textarea className={`${entrada} h-auto py-3`} rows={4} value={campos.motivo} required maxLength={2000}
                    onChange={(e) => poner('motivo', e.target.value)} />
                </label>
                <label className="grid gap-1">
                  <span className="font-semibold">Aseguradora <span className="font-normal text-text-2">(si tienes)</span></span>
                  <input className={entrada} value={campos.aseguradora} maxLength={120}
                    onChange={(e) => poner('aseguradora', e.target.value)} />
                </label>
                {/* Señuelo anti-bots: fuera de la vista y del teclado; una persona no lo llena. */}
                <div aria-hidden="true" className="absolute -left-[9999px] h-0 w-0 overflow-hidden">
                  <label>
                    No llenes este campo
                    <input tabIndex={-1} autoComplete="off" value={campos.web} onChange={(e) => poner('web', e.target.value)} />
                  </label>
                </div>
                <label className="flex items-start gap-3">
                  <input type="checkbox" className="mt-1 size-5 accent-accent" checked={campos.atencion} required
                    onChange={(e) => poner('atencion', e.target.checked)} />
                  <span>Acepto el aviso de privacidad de este consultorio para que usen mis datos y me atiendan.</span>
                </label>
                <label className="flex items-start gap-3">
                  <input type="checkbox" className="mt-1 size-5 accent-accent" checked={campos.iaTerceros}
                    onChange={(e) => poner('iaTerceros', e.target.checked)} />
                  <span className="text-text-2">
                    Opcional: permito que se usen herramientas de inteligencia artificial de terceros con mis datos.
                  </span>
                </label>
                {error && <p role="alert" className="text-bad">{error}</p>}
                <div>
                  <Button type="submit" disabled={ocupado || !campos.atencion || !campos.nombre.trim() || !campos.telefono.trim() || !campos.motivo.trim()}>
                    {ocupado ? 'Enviando…' : 'Enviar solicitud'}
                  </Button>
                </div>
              </form>
            )}
          </Surface>
        }
      />
    </>
  )
}
