import { Check, Circle } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { Button, Surface } from '../../lib/ui'
import { DataBadgeTramite, type EstadoTramite } from '../../lib/ui/DataBadge'
import {
  ESTADO_TEXTO, ETIQUETA_FALTA, ErrorApi, SIGUIENTE, checklist as pedirChecklist, fechaCorta, leer,
  transicionar, urlDelInforme, type Checklist, type Detalle as DetalleTramite, type Resumen,
} from './datos'

type Marca = 'informe_medico' | 'solicitud_pago_directo'
const ITEMS: { clave: Marca | 'estudios_con_interpretacion'; texto: string; marcable: boolean }[] = [
  { clave: 'informe_medico', texto: 'Informe médico', marcable: true },
  { clave: 'solicitud_pago_directo', texto: 'Solicitud de pago directo', marcable: true },
  { clave: 'estudios_con_interpretacion', texto: 'Estudios con interpretación', marcable: false },
]

/** Trámite: resumen, paso siguiente e historial a la izquierda; checklist (héroe) a la derecha.
 *  En celular el checklist va primero. Cada dato aparece una sola vez. */
export function Detalle({ resumen }: { resumen: Resumen }) {
  const [tramite, setTramite] = useState<DetalleTramite | null>(null)
  const [lista, setLista] = useState<Checklist | null>(null)
  const [marcas, setMarcas] = useState<Record<Marca, boolean>>({ informe_medico: false, solicitud_pago_directo: false })
  const [folio, setFolio] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [ocupado, setOcupado] = useState(false)

  async function cargar() {
    const [t, c] = await Promise.all([leer(resumen.id), pedirChecklist(resumen.id)])
    setTramite(t)
    setLista(c)
  }

  useEffect(() => {
    // La carga inicial se hace al abrir el trámite (un trámite distinto se monta con otra key).
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void cargar().catch(() => setError('No se pudo cargar el trámite. Revisa tu conexión.'))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resumen.id])

  const siguiente = tramite ? SIGUIENTE[tramite.estado] : undefined
  const editable = tramite?.estado === 'documentos_pendientes'

  async function avanzar() {
    if (!tramite || !siguiente) return
    setOcupado(true)
    setError(null)
    const cuerpo: Record<string, unknown> = { a: siguiente }
    if (siguiente === 'enviado') cuerpo.checklist = marcas
    if (siguiente === 'en_revision') cuerpo.folio = folio
    try {
      setTramite(await transicionar(tramite.id, cuerpo))
      setLista(await pedirChecklist(tramite.id))
    } catch (falla) {
      const faltan = falla instanceof ErrorApi ? falla.faltan : []
      if (falla instanceof ErrorApi && falla.estado === 409) {
        setError('El trámite cambió mientras lo veías. Se recargó.')
        void cargar()
      } else if (falla instanceof ErrorApi && falla.estado === 422) {
        setError(`No se puede avanzar: ${faltan.map((f) => ETIQUETA_FALTA[f] ?? f).join('; ')}.`)
      } else {
        setError('No se pudo avanzar. Intenta de nuevo.')
      }
    } finally {
      setOcupado(false)
    }
  }

  if (!tramite || !lista) return <p className="text-text-2">{error ?? 'Cargando trámite…'}</p>

  const faltan = new Set(lista.faltan)
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
      <aside className="order-first min-w-0 lg:order-none">
        <Surface raised>
          <h2 className="mb-1 text-xl">Checklist de pago directo</h2>
          <p className="mb-4 text-text-2">{faltan.size === 0 ? 'Completo' : `Faltan ${faltan.size}`}</p>
          <ul className="grid gap-3">
            {ITEMS.map(({ clave, texto, marcable }) => {
              const falta = faltan.has(clave)
              return (
                <li key={clave} className="flex items-start gap-3">
                  {marcable && editable ? (
                    <input
                      type="checkbox" className="mt-1 size-5 accent-accent" aria-label={texto}
                      checked={marcas[clave as Marca]}
                      onChange={(e) => setMarcas((m) => ({ ...m, [clave]: e.target.checked }))}
                    />
                  ) : falta ? (
                    <Circle size={22} className="mt-0.5 text-warn-ink" aria-hidden />
                  ) : (
                    <Check size={22} className="mt-0.5 text-ok" aria-hidden />
                  )}
                  <span>
                    <span className="block">{texto}</span>
                    <span className="text-text-2">{falta ? 'Falta' : 'Listo'}</span>
                  </span>
                </li>
              )
            })}
          </ul>
          <a href={urlDelInforme(tramite.id)} download className="mt-6 inline-block text-accent underline">
            Descargar informe médico (PDF, formato no verificado)
          </a>
        </Surface>
      </aside>

      <div className="grid min-w-0 gap-4">
        <Surface>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <p className="text-text-2">{tramite.aseguradora} · {tramite.modalidad.replace(/_/g, ' ')}</p>
              <p className="text-xl">{tramite.folio ? `Folio ${tramite.folio}` : 'Sin folio todavía'}</p>
            </div>
            <DataBadgeTramite estado={tramite.estado as EstadoTramite} size="md" />
          </div>
        </Surface>

        <Surface>
          <h2 className="mb-3 text-xl">Siguiente paso</h2>
          {siguiente === 'en_revision' && (
            <label className="mb-4 grid gap-1">
              <span>Folio que dio la aseguradora</span>
              <input value={folio} onChange={(e) => setFolio(e.target.value)} maxLength={60}
                className="h-12 rounded-md border border-text-2 bg-surface-2 px-3 text-text" />
            </label>
          )}
          {siguiente ? (
            <Button variant="primary" size="md" disabled={ocupado} onClick={() => void avanzar()}>
              Pasar a {ESTADO_TEXTO[siguiente].toLowerCase()}
            </Button>
          ) : (
            <p className="text-text-2">Este trámite no tiene un paso directo desde aquí.</p>
          )}
          {error && <p role="alert" className="mt-4 rounded-md bg-bad px-4 py-3 text-bad-ink">{error}</p>}
        </Surface>

        <Surface>
          <h2 className="mb-3 text-xl">Historial</h2>
          <ol className="grid gap-3">
            {tramite.historial.map((h, i) => (
              <li key={i} className="flex flex-wrap items-baseline justify-between gap-2">
                <span>{h.de ? `${ESTADO_TEXTO[h.de]} → ${ESTADO_TEXTO[h.a].toLowerCase()}` : `Creado en ${ESTADO_TEXTO[h.a].toLowerCase()}`}</span>
                <span className="text-text-2">{fechaCorta(h.en)}</span>
                {h.nota && <span className="w-full text-text-2">Nota: {h.nota}</span>}
              </li>
            ))}
          </ol>
        </Surface>
      </div>
    </div>
  )
}
