import { FileText } from '@phosphor-icons/react'
import { useEffect, useState } from 'react'
import { conectarTiempoReal } from '../../lib/realtime'
import { Extraccion } from '../extraccion/Extraccion'
import { Button, Chip, PageHeader, PageLayout, SectionHeader, Surface } from '../../lib/ui'
import {
  TIPOS,
  confirmar,
  generarLiga,
  ligaDelPaciente,
  mensajeDe,
  nombreDeTipo,
  pacientes,
  porRevisar,
  rechazar,
  revocarLiga,
  urlDeDescarga,
  type Documento,
  type Liga,
  type PacienteCorto,
} from './datos'

// App.tsx pide estas exportaciones junto al componente (web/DESIGN.md §Shell).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Documentos'
export const icon = FileText
export const order = 20
/* eslint-enable react-refresh/only-export-components */

const campo =
  'h-11 w-full rounded-lg border border-text-2 bg-surface-2 px-3 text-text placeholder:text-text-2 focus-visible:outline-2 focus-visible:outline-accent'
const fecha = new Intl.DateTimeFormat('es-MX', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })

const acortada = (url: string) => (url.length > 44 ? `${url.slice(0, 30)}…${url.slice(-8)}` : url)

type Carga = { version: number; docs: Documento[] } | { version: number; error: true }

export default function Documentos() {
  const [version, setVersion] = useState(0)
  const [carga, setCarga] = useState<Carga | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const [lista, setLista] = useState<PacienteCorto[]>([])
  const [paciente, setPaciente] = useState('')
  const [liga, setLiga] = useState<Liga | null>(null)
  const [copiada, setCopiada] = useState(false)
  const [revisando, setRevisando] = useState<{ id: string; modo: 'confirmar' | 'rechazar' } | null>(null)
  const [tipo, setTipo] = useState(TIPOS[0].valor)
  const [motivo, setMotivo] = useState('')

  useEffect(() => {
    const control = new AbortController()
    porRevisar(control.signal)
      .then((docs) => setCarga({ version, docs }))
      .catch(() => {
        if (!control.signal.aborted) setCarga({ version, error: true })
      })
    return () => control.abort()
  }, [version])

  useEffect(() => {
    const control = new AbortController()
    pacientes(control.signal).then(setLista).catch(() => undefined)
    return () => control.abort()
  }, [])

  useEffect(
    () => conectarTiempoReal({ onEvento: (e) => e.tipo === 'documento.recibido' && setVersion((v) => v + 1) }),
    [],
  )

  const listo = carga !== null && carga.version === version
  const docs = carga && 'docs' in carga ? carga.docs : []
  const fallo = listo && carga !== null && 'error' in carga

  async function intentar(accion: () => Promise<unknown>) {
    setAviso(null)
    try {
      await accion()
    } catch (falla) {
      setAviso(mensajeDe(falla))
    } finally {
      setRevisando(null)
      setMotivo('')
      setVersion((v) => v + 1)
    }
  }

  async function ver(id: string) {
    setAviso(null)
    try {
      window.location.assign(await urlDeDescarga(id))
    } catch (falla) {
      setAviso(mensajeDe(falla))
    }
  }

  async function crearLiga() {
    setAviso(null)
    setCopiada(false)
    try {
      setLiga(await generarLiga(paciente))
    } catch (falla) {
      setAviso(mensajeDe(falla))
    }
  }

  async function anular() {
    if (!liga) return
    try {
      await revocarLiga(liga.id)
      setLiga(null)
      setAviso('La liga quedó revocada: ya no sirve para subir archivos.')
    } catch (falla) {
      setAviso(mensajeDe(falla))
    }
  }

  async function copiar() {
    if (!liga) return
    await navigator.clipboard.writeText(ligaDelPaciente(liga.token))
    setCopiada(true)
  }

  return (
    <>
      <PageHeader title="Documentos" subtitle="Lo que mandan los pacientes llega aquí para revisarlo" />
      {aviso && <p role="alert" className="mb-3 text-bad">{aviso}</p>}
      <PageLayout
        recipe="detail"
        main={
          <Surface>
            <SectionHeader title="Por revisar" action={<Chip tone="warn">{docs.length}</Chip>} />
            {fallo ? (
              <div className="grid gap-3">
                <p role="alert" className="text-bad">No se pudieron cargar los documentos.</p>
                <div><Button variant="secondary" size="sm" onClick={() => setVersion((v) => v + 1)}>Reintentar</Button></div>
              </div>
            ) : !listo ? (
              <p className="text-text-2" aria-busy="true">Cargando…</p>
            ) : docs.length === 0 ? (
              <p className="text-text-2">No hay documentos por revisar. Genera una liga para que un paciente suba los suyos.</p>
            ) : (
              <ul className="divide-y divide-line">
                {docs.map((d) => (
                  <li key={d.id} className="grid gap-3 py-4">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="min-w-0">
                        <p className="font-semibold break-words">{d.paciente_nombre}</p>
                        <p className="text-sm text-text-2">
                          {nombreDeTipo(d.tipo)} · {fecha.format(new Date(d.creado_en))}
                        </p>
                      </div>
                      <Chip tone="neutral">{d.canal === 'liga' ? 'Por liga' : 'Del consultorio'}</Chip>
                    </div>
                    {revisando?.id === d.id && revisando.modo === 'confirmar' ? (
                      <div className="flex flex-wrap items-end gap-3">
                        <label className="grid gap-1 text-sm text-text-2">
                          Tipo de documento
                          <select className={campo} value={tipo} onChange={(e) => setTipo(e.target.value)}>
                            {TIPOS.map((t) => <option key={t.valor} value={t.valor}>{t.nombre}</option>)}
                          </select>
                        </label>
                        <Button size="sm" variant="secondary" onClick={() => void intentar(() => confirmar(d.id, tipo))}>Confirmar</Button>
                        <Button size="sm" variant="ghost" onClick={() => setRevisando(null)}>Cancelar</Button>
                      </div>
                    ) : revisando?.id === d.id ? (
                      <div className="flex flex-wrap items-end gap-3">
                        <label className="grid min-w-0 flex-1 gap-1 text-sm text-text-2">
                          Motivo del rechazo
                          <input className={campo} value={motivo} maxLength={300} onChange={(e) => setMotivo(e.target.value)} />
                        </label>
                        <Button size="sm" variant="secondary" disabled={!motivo.trim()} onClick={() => void intentar(() => rechazar(d.id, motivo.trim()))}>Rechazar</Button>
                        <Button size="sm" variant="ghost" onClick={() => setRevisando(null)}>Cancelar</Button>
                      </div>
                    ) : (
                      <div className="flex flex-wrap gap-2">
                        <Button size="sm" variant="ghost" onClick={() => void ver(d.id)}>Ver archivo</Button>
                        <Button size="sm" variant="secondary" onClick={() => { setTipo(d.tipo); setRevisando({ id: d.id, modo: 'confirmar' }) }}>Confirmar</Button>
                        <Button size="sm" variant="ghost" onClick={() => setRevisando({ id: d.id, modo: 'rechazar' })}>Rechazar</Button>
                      </div>
                    )}
                    {(d.tipo === 'constancia_fiscal' || d.tipo === 'poliza') && (
                      <Extraccion documentoId={d.id} tipo={d.tipo} alAceptar={async () => setVersion((v) => v + 1)} />
                    )}
                  </li>
                ))}
              </ul>
            )}
          </Surface>
        }
        aside={
          <Surface>
            <SectionHeader title="Liga para un paciente" size="sm" />
            <p className="mb-3 text-sm text-text-2">
              El paciente sube fotos o PDF sin crear cuenta. La liga sirve para un solo paciente y vence en 72 horas.
            </p>
            <label className="grid gap-1 text-sm text-text-2">
              Paciente
              <select className={campo} value={paciente} onChange={(e) => { setPaciente(e.target.value); setLiga(null) }}>
                <option value="">Elige un paciente</option>
                {lista.map((p) => <option key={p.id} value={p.id}>{p.nombre}</option>)}
              </select>
            </label>
            <div className="mt-3">
              <Button size="sm" disabled={!paciente} onClick={() => void crearLiga()}>Generar liga</Button>
            </div>
            {liga && (
              <div className="mt-4 grid gap-2">
                <p className="truncate text-sm" aria-label="Liga generada" title="Se copia completa">{acortada(ligaDelPaciente(liga.token))}</p>
                <p className="text-xs text-text-2">Se muestra una sola vez. Mándala por WhatsApp al paciente.</p>
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" variant="secondary" onClick={() => void copiar()}>{copiada ? 'Copiada' : 'Copiar liga'}</Button>
                  <Button size="sm" variant="ghost" onClick={() => void anular()}>Revocar liga</Button>
                </div>
              </div>
            )}
          </Surface>
        }
      />
    </>
  )
}
