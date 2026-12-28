import { DownloadSimple, Pill, Plus, Trash } from '@phosphor-icons/react'
import { useEffect, useRef, useState } from 'react'
import { Button, Chip, SectionHeader, Surface } from '../../lib/ui'
import {
  CAMPOS, cancelar, completo, deLaConsulta, dia, emitir, frecuentes, guardarFrecuente, mensajeDe,
  ErrorApi, ErrorLocal, urlDelPdf, vacio, vistaPrevia, type Frecuente, type Medicamento, type Resumen, type Vista,
} from './datos'

type Props = { consultaId: string; alAbrir?: (abierta: boolean) => void }
type Paso = 'cerrada' | 'editando' | 'previa'

const base =
  'w-full border border-text-2 bg-surface-2 text-text placeholder:text-text-2 focus-visible:outline-2 focus-visible:outline-accent'

/** Receta de la nota: medicamentos (o una receta frecuente), vista previa y PDF para firma autógrafa. */
export function Recetas({ consultaId, alAbrir }: Props) {
  const raiz = useRef<HTMLDivElement>(null)
  const [intento, setIntento] = useState(false)
  const [sinConfirmar, setSinConfirmar] = useState(false)
  const [paso, setPaso] = useState<Paso>('cerrada')
  const [medicamentos, setMedicamentos] = useState<Medicamento[]>([vacio()])
  const [previa, setPrevia] = useState<Vista | null>(null)
  const [emitidas, setEmitidas] = useState<Resumen[]>([])
  const [plantillas, setPlantillas] = useState<Frecuente[]>([])
  const [nombre, setNombre] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const [cancelando, setCancelando] = useState<{ id: string; motivo: string } | null>(null)

  useEffect(() => {
    const control = new AbortController()
    void Promise.all([deLaConsulta(consultaId), frecuentes()])
      .then(([hechas, mias]) => {
        if (control.signal.aborted) return
        setEmitidas(hechas)
        setPlantillas(mias)
      })
      .catch(() => undefined) // sin receta previa o sin permiso: el botón sigue disponible
    return () => control.abort()
  }, [consultaId])

  useEffect(() => {
    alAbrir?.(paso !== 'cerrada')
    if (paso !== 'cerrada') raiz.current?.scrollIntoView({ block: 'start' })
  }, [paso, alAbrir])

  const todoCompleto = medicamentos.length > 0 && medicamentos.every(completo)
  const cambiar = (i: number, campo: keyof Medicamento, valor: string) =>
    setMedicamentos((ms) => ms.map((m, j) => (j === i ? { ...m, [campo]: valor } : m)))

  async function correr(accion: () => Promise<void>) {
    setOcupado(true)
    setError(null)
    setAviso(null)
    try {
      await accion()
    } catch (falla) {
      setError(falla instanceof ErrorLocal ? falla.message : mensajeDe(falla))
    } finally {
      setOcupado(false)
    }
  }

  function primerFaltante(): string | null {
    for (const [i, m] of medicamentos.entries()) {
      const falta = CAMPOS.find(({ campo }) => m[campo].trim() === '')
      if (falta) return `Falta: ${falta.etiqueta} en el medicamento ${i + 1}.`
    }
    return null
  }

  const verPrevia = () =>
    correr(async () => {
      const falta = primerFaltante()
      if (falta) {
        setIntento(true)
        throw new ErrorLocal(falta)
      }
      setPrevia(await vistaPrevia(consultaId, medicamentos))
      setPaso('previa')
    })

  const emitirYa = () =>
    correr(async () => {
      const conocidas = new Set(emitidas.map((r) => r.id))
      try {
        const receta = await emitir(consultaId, medicamentos)
        terminarEmision(receta)
      } catch (falla) {
        if (falla instanceof ErrorApi) throw falla
        // Se perdió la respuesta: puede que la receta sí se haya emitido. Antes de dejar repetir se
        // consulta la lista; si hay una nueva, esa es la emisión y no se crea otra.
        let actuales: Resumen[]
        try {
          actuales = await deLaConsulta(consultaId)
        } catch {
          setSinConfirmar(true)
          throw new ErrorLocal('No se pudo confirmar si la receta se emitió. Vuelve a abrir la nota y revisa las recetas antes de repetirla.')
        }
        const nueva = actuales.find((r) => !conocidas.has(r.id))
        if (!nueva) throw falla
        setEmitidas(actuales)
        terminarEmision(nueva, false)
      }
    })

  function terminarEmision(receta: Resumen, agregar = true) {
    if (agregar) setEmitidas((r) => [receta, ...r])
    setMedicamentos([vacio()])
    setPrevia(null)
    setPaso('cerrada')
    setAviso(`Receta ${receta.folio} emitida. Descárgala, imprímela y fírmala a mano.`)
  }

  const guardarPlantilla = () =>
    correr(async () => {
      const creada = await guardarFrecuente(nombre.trim(), medicamentos)
      setPlantillas((p) => [...p, creada].sort((a, b) => a.nombre.localeCompare(b.nombre)))
      setNombre('')
      setAviso(`Receta frecuente «${creada.nombre}» guardada.`)
    })

  const cancelarYa = () =>
    correr(async () => {
      if (!cancelando) return
      const receta = await cancelar(cancelando.id, cancelando.motivo.trim())
      setEmitidas((r) => r.map((x) => (x.id === receta.id ? receta : x)))
      setCancelando(null)
    })

  function precargar(id: string) {
    const elegida = plantillas.find((p) => p.id === id)
    if (elegida) setMedicamentos(elegida.medicamentos.map((m) => ({ ...vacio(), ...m })))
  }

  const lista = emitidas.length > 0 && (
    <ul className="grid divide-y divide-line">
      {emitidas.map((r) => (
        <li key={r.id} className="grid gap-2 py-3">
          <div className="flex flex-wrap items-center gap-3">
            <span className="font-semibold">{r.folio}</span>
            <span className="text-text-2">{dia(r.emitida_en)}</span>
            {r.estado === 'cancelada' ? <Chip tone="bad">Cancelada</Chip> : <Chip tone="ok">Emitida</Chip>}
            <a
              href={urlDelPdf(r.id)}
              download
              className="transition-quirox inline-flex h-11 items-center gap-2 rounded-full bg-surface-2 px-4 text-sm font-semibold hover:bg-line focus-visible:outline-2 focus-visible:outline-accent"
            >
              <DownloadSimple size={20} aria-hidden /> Descargar PDF
            </a>
            {r.estado === 'emitida' && cancelando?.id !== r.id && (
              <Button variant="ghost" size="sm" onClick={() => setCancelando({ id: r.id, motivo: '' })}>Cancelar receta</Button>
            )}
          </div>
          {cancelando?.id === r.id && (
            <div className="grid gap-2" role="group" aria-label="Cancelar receta">
              <label className="grid gap-1">
                <span className="text-sm">Motivo de la cancelación</span>
                <input
                  className={`${base} h-12 rounded-lg px-4`}
                  maxLength={500}
                  value={cancelando.motivo}
                  onChange={(e) => setCancelando({ id: r.id, motivo: e.target.value })}
                />
              </label>
              <div className="flex flex-wrap gap-3">
                <Button variant="secondary" size="sm" disabled={ocupado || !cancelando.motivo.trim()} onClick={() => void cancelarYa()}>
                  Cancelar esta receta
                </Button>
                <Button variant="ghost" size="sm" onClick={() => setCancelando(null)}>No cancelar</Button>
              </div>
            </div>
          )}
        </li>
      ))}
    </ul>
  )

  if (paso === 'cerrada') {
    return (
      <div className="grid gap-3">
        <div>
          <Button variant="secondary" onClick={() => setPaso('editando')}>
            <Pill size={20} aria-hidden /> Receta
          </Button>
        </div>
        {aviso && <p role="status" className="font-semibold">{aviso}</p>}
        {error && <p role="alert" className="text-bad">{error}</p>}
        {lista && (
          <Surface size="sm">
            <SectionHeader title="Recetas de esta nota" size="sm" />
            {lista}
          </Surface>
        )}
      </div>
    )
  }

  if (paso === 'previa' && previa) {
    return (
      <div ref={raiz}><Surface size="sm" role="group" aria-label="Vista previa de la receta">
        <SectionHeader title="Vista previa de la receta" size="sm" action={<Chip tone="warn">Aún no emitida</Chip>} />
        <div className="grid gap-4 border-t border-line pt-4">
          <div>
            <p className="font-display text-2xl">{previa.emisor.nombre}</p>
            <p>Cédula profesional: {previa.emisor.cedula}</p>
            <p>{previa.emisor.institucion}</p>
            <p className="text-text-2">{previa.emisor.domicilio}</p>
          </div>
          <p>Paciente: <span className="font-semibold">{previa.paciente.nombre}</span> · {previa.fecha}</p>
          <p className="text-text-2">El folio se asigna al emitir.</p>
          <ul className="grid divide-y divide-line">
            {previa.medicamentos.map((m, i) => (
              <li key={i} className="grid gap-1 py-3">
                <p className="text-xl font-semibold break-words">{m.generico}</p>
                <p className="break-words text-text-2">{m.presentacion}</p>
                <p className="break-words">{m.dosis} · vía {m.via} · {m.frecuencia} · {m.duracion}</p>
              </li>
            ))}
          </ul>
          <p className="text-text-2">Se imprime con espacio para la firma autógrafa.</p>
        </div>
        {error && <p role="alert" className="mt-4 text-bad">{error}</p>}
        <div className="mt-6 flex flex-wrap gap-3">
          <Button disabled={ocupado || sinConfirmar} onClick={() => void emitirYa()}>{ocupado ? 'Emitiendo…' : 'Emitir receta'}</Button>
          <Button variant="ghost" disabled={ocupado} onClick={() => setPaso('editando')}>Seguir editando</Button>
        </div>
      </Surface></div>
    )
  }

  return (
    <div ref={raiz}><Surface size="sm" role="group" aria-label="Receta">
      <SectionHeader title="Receta" size="sm" />
      <p className="mb-4 text-text-2">
        Esta receta no cubre medicamentos controlados de las fracciones I y II: esos requieren recetario especial y no se emiten aquí.
      </p>
      {plantillas.length > 0 && (
        <label className="mb-4 grid gap-1">
          <span className="text-sm">Receta frecuente</span>
          <select className={`${base} h-12 rounded-lg px-4`} defaultValue="" onChange={(e) => precargar(e.target.value)}>
            <option value="">Elegir una para precargar…</option>
            {plantillas.map((p) => <option key={p.id} value={p.id}>{p.nombre}</option>)}
          </select>
        </label>
      )}
      <div className="grid gap-6">
        {medicamentos.map((m, i) => (
          <fieldset key={i} className="grid gap-3">
            <legend className="font-display text-xl">Medicamento {i + 1}</legend>
            <div className="grid gap-3 md:grid-cols-2">
              {CAMPOS.map(({ campo, etiqueta }) => (
                <label key={campo} className="grid min-w-0 gap-1">
                  <span className="text-xs text-text-2">{etiqueta}</span>
                  <input
                    className={`${base} h-12 rounded-lg px-4 aria-invalid:border-2 aria-invalid:border-bad`}
                    maxLength={200}
                    autoComplete="off"
                    value={m[campo]}
                    aria-invalid={intento && m[campo].trim() === '' ? true : undefined}
                    onChange={(e) => cambiar(i, campo, e.target.value)}
                  />
                </label>
              ))}
            </div>
            {medicamentos.length > 1 && (
              <div>
                <Button variant="ghost" size="sm" onClick={() => setMedicamentos((ms) => ms.filter((_, j) => j !== i))}>
                  <Trash size={18} aria-hidden /> Quitar medicamento {i + 1}
                </Button>
              </div>
            )}
          </fieldset>
        ))}
      </div>
      <div className="mt-4">
        <Button variant="ghost" size="sm" disabled={medicamentos.length >= 30} onClick={() => setMedicamentos((ms) => [...ms, vacio()])}>
          <Plus size={18} aria-hidden /> Agregar medicamento
        </Button>
      </div>
      <div className="mt-4 grid gap-2 border-t border-line pt-4 md:grid-cols-[1fr_auto] md:items-end">
        <label className="grid gap-1">
          <span className="text-sm">Guardar estos medicamentos como receta frecuente</span>
          <input className={`${base} h-12 rounded-lg px-4`} maxLength={120} placeholder="Nombre, por ejemplo «Colecistectomía»" value={nombre} onChange={(e) => setNombre(e.target.value)} />
        </label>
        <Button variant="secondary" disabled={ocupado || !nombre.trim() || !todoCompleto} onClick={() => void guardarPlantilla()}>Guardar</Button>
      </div>
      {aviso && <p role="status" className="mt-4 font-semibold">{aviso}</p>}
      {error && <p role="alert" className="mt-4 text-bad">{error}</p>}
      <div className="mt-6 flex flex-wrap gap-3">
        <Button disabled={ocupado} onClick={() => void verPrevia()}>
          {ocupado ? 'Un momento…' : 'Ver vista previa'}
        </Button>
        <Button variant="ghost" disabled={ocupado} onClick={() => setPaso('cerrada')}>Cerrar receta</Button>
      </div>
      <p className="mt-2 text-sm text-text-2">Los seis datos de cada medicamento son obligatorios.</p>
    </Surface></div>
  )
}
