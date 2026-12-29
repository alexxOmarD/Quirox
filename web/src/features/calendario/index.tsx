import { CalendarBlank, CaretLeft, CaretRight } from '@phosphor-icons/react'
import { useEffect, useMemo, useRef, useState, type DragEvent } from 'react'
import { conectarTiempoReal } from '../../lib/realtime'
import { Button, Chip, Legend, PageHeader, PageLayout, SectionHeader, Surface, cx } from '../../lib/ui'
import { AvisoCirugias, Cirugias, Marca, type EstadoCirugias } from './Cirugias'
import {
  DIAS,
  HORAS,
  MINUTOS_CITA,
  ErrorApi,
  cancelar,
  cirugiasDe,
  citasDe,
  confirmar,
  conHora,
  convertir,
  lunesDe,
  mensajeDe,
  nuevas,
  ocupado,
  opciones,
  reprogramar,
  sumarDias,
  type Cita,
  type Opciones,
  type Solicitud,
} from './datos'

// App.tsx pide estas exportaciones junto al componente (web/DESIGN.md §Shell).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Agenda'
export const icon = CalendarBlank
export const order = 0
/* eslint-enable react-refresh/only-export-components */

const ALTO = 3.5 // rem por hora, igual que la pantalla bloqueada
const bloque: Record<Cita['estado'], string> = {
  por_confirmar: 'bg-warn text-warn-ink',
  confirmada: 'bg-surface-2 text-text',
  atendida: 'bg-ok text-ok-ink',
  cancelada: 'bg-surface-2 text-text-2 line-through',
}
const nombreDia = new Intl.DateTimeFormat('es-MX', { weekday: 'short', day: 'numeric' })
const rangoSemana = new Intl.DateTimeFormat('es-MX', { day: 'numeric', month: 'long' })

type Quirofano = { vista: string; estado: EstadoCirugias }
type Datos = { clave: string; citas: Cita[]; solicitudes: Solicitud[] } | { clave: string; error: true }

export default function Agenda() {
  const [lunes, setLunes] = useState(() => lunesDe(new Date()))
  const [medico, setMedico] = useState('')
  const [sede, setSede] = useState('')
  const [opc, setOpc] = useState<Opciones | null>(null)
  const [version, setVersion] = useState(0)
  const [datos, setDatos] = useState<Datos | null>(null)
  const [quirofano, setQuirofano] = useState<Quirofano | null>(null)
  const [elegida, setElegida] = useState<string | null>(null)
  const listaCirugias = useRef<HTMLElement>(null)
  const [arrastrando, setArrastrando] = useState<string | null>(null)
  const [seleccion, setSeleccion] = useState<Cita | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)

  useEffect(() => {
    const control = new AbortController()
    opciones(control.signal)
      .then((o) => {
        setOpc(o)
        setMedico((actual) => actual || o.medicos[0]?.id || '')
        setSede((actual) => actual || o.sedes[0]?.id || '')
      })
      .catch(() => undefined)
    return () => control.abort()
  }, [])

  const clave = `${lunes.toISOString()}|${medico}|${sede}|${version}`
  useEffect(() => {
    if (!medico || !sede) return
    const control = new AbortController()
    Promise.all([citasDe(lunes, sumarDias(lunes, 7), medico, sede, control.signal), nuevas(control.signal)])
      .then(([citas, solicitudes]) => setDatos({ clave, citas, solicitudes }))
      .catch(() => {
        if (!control.signal.aborted) setDatos({ clave, error: true })
      })
    return () => control.abort()
  }, [clave, lunes, medico, sede])

  // Aparte de las citas: no dependen de la sede, y si fallan la agenda sigue en pie.
  const vista = `${lunes.toISOString()}|${medico}`
  useEffect(() => {
    if (!medico) return
    const control = new AbortController()
    cirugiasDe(lunes, sumarDias(lunes, 7), medico, control.signal)
      .then((cirugias) => setQuirofano({ vista, estado: cirugias }))
      .catch(() => {
        if (!control.signal.aborted) setQuirofano({ vista, estado: 'fallo' })
      })
    return () => control.abort()
  }, [vista, lunes, medico, version])

  useEffect(
    () =>
      conectarTiempoReal({
        onEvento: (e) => {
          if (['cita.creada', 'cita.actualizada', 'solicitud.creada', 'cirugia.registrada'].includes(e.tipo)) setVersion((v) => v + 1)
        },
      }),
    [],
  )

  const listo = datos !== null && datos.clave === clave && !('error' in datos)
  const citas = useMemo(() => (datos && 'citas' in datos ? datos.citas : []), [datos])
  const estadoCirugias = quirofano?.vista === vista ? quirofano.estado : null
  const cirugias = Array.isArray(estadoCirugias) ? estadoCirugias : []
  const solicitudes = datos && 'solicitudes' in datos ? datos.solicitudes : []
  const fallo = datos !== null && datos.clave === clave && 'error' in datos
  const dias = Array.from({ length: DIAS }, (_, i) => sumarDias(lunes, i))
  const medicoDe = (id: string) => opc?.medicos.find((m) => m.id === id)?.nombre ?? ''

  async function intentar(accion: () => Promise<unknown>, duplicado?: () => Promise<unknown>) {
    setAviso(null)
    try {
      await accion()
    } catch (falla) {
      if (falla instanceof ErrorApi && falla.duplicados.length > 0 && duplicado) {
        const quien = falla.duplicados.map((d) => d.nombre).join(', ')
        if (window.confirm(`Ya hay un paciente con ese teléfono (${quien}). ¿Crear otro de todos modos?`)) {
          await intentar(duplicado)
        }
        return
      }
      setAviso(mensajeDe(falla))
    } finally {
      setVersion((v) => v + 1)
      setElegida(null)
      setArrastrando(null)
    }
  }

  function soltar(dia: Date, hora: number, evento?: DragEvent) {
    const inicio = conHora(dia, hora)
    const fin = new Date(inicio.getTime() + MINUTOS_CITA * 60_000)
    const solicitud = elegida ?? evento?.dataTransfer.getData('solicitud') ?? ''
    const cita = evento?.dataTransfer.getData('cita') ?? ''
    if (cita) {
      const original = citas.find((c) => c.id === cita)
      const duracion = original ? new Date(original.fin).getTime() - new Date(original.inicio).getTime() : MINUTOS_CITA * 60_000
      const finCita = new Date(inicio.getTime() + duracion)
      if (ocupado(citas, inicio, finCita, cita)) return setAviso('Ese horario ya está ocupado para ese médico.')
      void intentar(() => reprogramar(cita, inicio, finCita))
    } else if (solicitud) {
      if (ocupado(citas, inicio, fin)) return setAviso('Ese horario ya está ocupado para ese médico.')
      const base = { medico_id: medico, sede_id: sede, inicio, fin, solicitud_id: solicitud }
      void intentar(
        () => convertir(base),
        () => convertir({ ...base, confirmar_duplicado: true }),
      )
    }
  }

  const alSoltar = (dia: Date, hora: number) => ({
    onDragOver: (e: DragEvent) => e.preventDefault(),
    onDrop: (e: DragEvent) => {
      e.preventDefault()
      soltar(dia, hora, e)
    },
  })

  return (
    <>
      <PageHeader
        title="Agenda"
        subtitle={`Semana del ${rangoSemana.format(lunes)} al ${rangoSemana.format(sumarDias(lunes, DIAS - 1))}`}
        actions={
          <>
            <Button variant="ghost" size="sm" aria-label="Semana anterior" onClick={() => setLunes((l) => sumarDias(l, -7))}>
              <CaretLeft size={20} aria-hidden />
            </Button>
            <Button variant="secondary" size="sm" onClick={() => setLunes(lunesDe(new Date()))}>Hoy</Button>
            <Button variant="ghost" size="sm" aria-label="Semana siguiente" onClick={() => setLunes((l) => sumarDias(l, 7))}>
              <CaretRight size={20} aria-hidden />
            </Button>
          </>
        }
      />
      <div className="mb-4 flex flex-wrap gap-3">
        <label className="flex w-full items-center gap-2 text-sm text-text-2 sm:w-auto">
          Médico
          <select className="h-11 min-w-0 grow rounded-lg border border-text-2 bg-surface-2 px-3 text-text" value={medico} onChange={(e) => setMedico(e.target.value)}>
            {opc?.medicos.map((m) => <option key={m.id} value={m.id}>{m.nombre}</option>)}
          </select>
        </label>
        <label className="flex w-full items-center gap-2 text-sm text-text-2 sm:w-auto">
          Sede
          <select className="h-11 min-w-0 grow rounded-lg border border-text-2 bg-surface-2 px-3 text-text" value={sede} onChange={(e) => setSede(e.target.value)}>
            {opc?.sedes.map((s) => <option key={s.id} value={s.id}>{s.nombre}</option>)}
          </select>
        </label>
        <AvisoCirugias
          estado={estadoCirugias}
          alReintentar={() => {
            setQuirofano(null) // vuelve a «Cargando»: si falla otra vez, el aviso se anuncia de nuevo
            setVersion((v) => v + 1)
          }}
          alVer={() => {
            listaCirugias.current?.focus({ preventScroll: true })
            listaCirugias.current?.scrollIntoView({ block: 'start' })
          }}
        />
      </div>
      {aviso && <p role="alert" className="mb-3 text-bad">{aviso}</p>}
      <PageLayout
        recipe="calendar"
        main={
          <Surface className="overflow-x-auto" size="sm">
            {fallo ? (
              <div className="grid gap-3 p-4">
                <p role="alert" className="text-bad">No se pudo cargar la agenda.</p>
                <div><Button variant="secondary" size="sm" onClick={() => setVersion((v) => v + 1)}>Reintentar</Button></div>
              </div>
            ) : opc && opc.sedes.length === 0 ? (
              <p className="p-4 text-text-2">Este consultorio aún no tiene sedes: sin una sede no se pueden agendar citas.</p>
            ) : (
              <div
                className={cx('grid min-w-[44rem] gap-px', !listo && 'opacity-60')}
                style={{ gridTemplateColumns: '3.5rem repeat(5, minmax(0, 1fr))' }}
                aria-busy={!listo}
              >
                <div />
                {dias.map((d) => (
                  <div key={d.toISOString()} className="pb-2 text-center text-xs font-semibold text-text-2">{nombreDia.format(d)}</div>
                ))}
                {HORAS.map((hora) => (
                  <Fila key={hora} hora={hora}>
                    {dias.map((dia) => {
                      const inicioCelda = conHora(dia, hora)
                      const finCelda = new Date(inicioCelda.getTime() + 3_600_000)
                      const aqui = citas.filter((c) => new Date(c.inicio) >= inicioCelda && new Date(c.inicio) < finCelda)
                      const libre = !ocupado(citas, inicioCelda, new Date(inicioCelda.getTime() + MINUTOS_CITA * 60_000))
                      return (
                        <div
                          key={dia.toISOString()}
                          className={cx('relative h-14 border-t border-line', elegida && libre && 'cursor-pointer hover:bg-surface-2')}
                          onClick={() => elegida && soltar(dia, hora)}
                          {...alSoltar(dia, hora)}
                        >
                          <span className="pointer-events-none absolute right-2 bottom-1 z-[2] flex gap-1">
                            {cirugias
                              .filter((c) => new Date(c.fecha) >= inicioCelda && new Date(c.fecha) < finCelda)
                              .map((c) => {
                                const nombre = `${c.origen === 'urgencia' ? 'Urgencia' : 'Cirugía'}: ${c.procedimiento}`
                                return (
                                  <span key={c.id} role="img" aria-label={nombre} title={nombre}>
                                    <Marca urgencia={c.origen === 'urgencia'} />
                                  </span>
                                )
                              })}
                          </span>
                          {aqui.map((c) => {
                            const minutos = (new Date(c.inicio).getMinutes() / 60) * ALTO
                            const duracion = (new Date(c.fin).getTime() - new Date(c.inicio).getTime()) / 3_600_000
                            return (
                              <button
                                key={c.id}
                                type="button"
                                draggable={c.estado === 'por_confirmar' || c.estado === 'confirmada'}
                                onDragStart={(e) => { e.dataTransfer.setData('cita', c.id); setArrastrando(c.id) }}
                                onDragEnd={() => setArrastrando(null)}
                                onClick={(e) => { e.stopPropagation(); setSeleccion(c) }}
                                className={cx(
                                  'absolute inset-x-1 z-[1] overflow-hidden rounded-sm px-2 py-1 text-left text-xs',
                                  bloque[c.estado],
                                  arrastrando === c.id && 'opacity-50',
                                  seleccion?.id === c.id && 'outline-2 outline-accent',
                                )}
                                style={{ top: `calc(${minutos}rem + 0.25rem)`, height: `calc(${duracion} * ${ALTO}rem - 0.5rem)` }}
                              >
                                <b className="flex items-center gap-1 truncate">
                                  {c.estado === 'confirmada' && <span aria-label="Confirmada" className="size-2 shrink-0 rounded-full bg-ok" />}
                                  {c.paciente_nombre}
                                </b>
                                <span className="block truncate">{c.tipo}</span>
                              </button>
                            )
                          })}
                        </div>
                      )
                    })}
                  </Fila>
                ))}
              </div>
            )}
          </Surface>
        }
        aside={
          <div className="grid gap-6">
            <Surface>
              {seleccion ? (
                <>
                  <SectionHeader title="Cita" size="sm" action={<Chip tone={seleccion.estado === 'confirmada' ? 'ok' : 'warn'}>{seleccion.estado.replace('_', ' ')}</Chip>} />
                  <p className="mt-2 font-semibold break-words">{seleccion.paciente_nombre}</p>
                  <p className="text-sm text-text-2">{medicoDe(seleccion.medico_id)}</p>
                  <div className="mt-4 flex flex-wrap gap-2">
                    {seleccion.estado === 'por_confirmar' && (
                      <Button size="sm" onClick={() => void intentar(() => confirmar(seleccion.id)).then(() => setSeleccion(null))}>Confirmar</Button>
                    )}
                    {(seleccion.estado === 'por_confirmar' || seleccion.estado === 'confirmada') && (
                      <Button size="sm" variant="secondary" onClick={() => void intentar(() => cancelar(seleccion.id)).then(() => setSeleccion(null))}>Cancelar cita</Button>
                    )}
                    <Button size="sm" variant="ghost" onClick={() => setSeleccion(null)}>Cerrar</Button>
                  </div>
                  <p className="mt-3 text-xs text-text-2">Para reprogramar, arrastra la cita a otro hueco.</p>
                </>
              ) : (
                <>
                  <SectionHeader title="Por atender" size="sm" action={<Chip tone="warn">{solicitudes.length}</Chip>} />
                  {solicitudes.length === 0 ? (
                    <p className="mt-3 text-sm text-text-2">No hay solicitudes nuevas.</p>
                  ) : (
                    <ul className="divide-y divide-line">
                      {solicitudes.map((s) => (
                        <li key={s.id}>
                          <button
                            type="button"
                            draggable
                            onDragStart={(e) => e.dataTransfer.setData('solicitud', s.id)}
                            onClick={() => setElegida((actual) => (actual === s.id ? null : s.id))}
                            aria-pressed={elegida === s.id}
                            className={cx('w-full cursor-grab py-3 text-left', elegida === s.id && 'rounded-lg bg-surface-2 px-3')}
                          >
                            <span className="font-display">{s.folio}</span>
                            <span className="block font-semibold break-words">{s.nombre}</span>
                            <span className="block text-sm text-text-2 break-words">
                              {s.motivo}{s.aseguradora ? ` · ${s.aseguradora}` : ''}
                            </span>
                          </button>
                        </li>
                      ))}
                    </ul>
                  )}
                  <p className="mt-4 text-xs text-text-2">
                    Arrastra una solicitud a un hueco libre, o tócala y luego toca el hueco, para crear la cita.
                  </p>
                </>
              )}
              <Legend
                className="mt-4"
                items={[
                  { label: 'Por confirmar', tone: 'warn' },
                  { label: 'Confirmada', tone: 'ok' },
                  { label: 'Cancelada', tone: 'neutral' },
                ]}
              />
              <ul className="mt-3 flex flex-wrap gap-x-4 gap-y-1 text-xs text-text-2">
                <li className="flex items-center gap-2"><Marca urgencia={false} />Cirugía programada</li>
                <li className="flex items-center gap-2"><Marca urgencia />Urgencia</li>
              </ul>
            </Surface>
            <Cirugias ref={listaCirugias} cirugias={cirugias} />
          </div>
        }
      />
    </>
  )
}

function Fila({ hora, children }: { hora: number; children: React.ReactNode }) {
  return (
    <>
      <div className="h-14 pr-2 text-right text-xs text-text-2">{`${hora}:00`}</div>
      {children}
    </>
  )
}
