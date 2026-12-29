import { Microphone, Stop } from '@phosphor-icons/react'
import { useEffect, useEffectEvent, useRef, useState } from 'react'
import { avisarEscrito, cuidarEscrito, sesionVencida, useSesion } from '../../lib/sesion'
import { Button, Chip, SectionHeader, Surface } from '../../lib/ui'
import {
  FalloDictado, MAXIMO_SEGUNDOS, SECCIONES, SIGNOS, mensajeDe, reintentar, resolver, subirAudio,
  type Decision, type Dictado as Propuesto, type Seccion,
} from './datos'

type Props = {
  consultaId: string
  /** Guarda lo escrito y da la versión de la nota: la propuesta se aplica sobre esa versión. */
  guardarAntes: () => Promise<{ version: number }>
  /** La nota ya cambió en el servidor: quien la muestra la vuelve a pedir. */
  alAplicar: () => Promise<void>
}

type Estado =
  | { paso: 'reposo' }
  | { paso: 'grabando'; segundos: number }
  | { paso: 'enviando' }
  | { paso: 'propuesta'; dictado: Propuesto }
  | { paso: 'fallo'; texto: string; audioId: string | null }

type Eleccion = { accion?: Decision['accion']; texto: string }

const TIPOS = ['audio/webm;codecs=opus', 'audio/webm', 'audio/mp4']
const puedeGrabar = () =>
  typeof MediaRecorder !== 'undefined' && typeof navigator.mediaDevices?.getUserMedia === 'function'

const base =
  'w-full border border-text-2 bg-surface-2 text-text focus-visible:outline-2 focus-visible:outline-accent'
const opcion =
  'transition-quirox inline-flex h-11 cursor-pointer items-center rounded-full bg-surface-2 px-4 text-sm font-semibold text-text hover:bg-line has-[:checked]:bg-line has-[:checked]:ring-2 has-[:checked]:ring-accent has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-accent'

const tiene = (seccion: Seccion, p: Propuesto['propuesta']) =>
  seccion === 'signos_vitales'
    ? Object.values(p.signos_vitales).some((v) => v !== null)
    : seccion === 'diagnosticos'
      ? p.diagnosticos.length > 0
      : p[seccion] !== null

const textoDe = (seccion: Seccion, p: Propuesto['propuesta']) =>
  seccion === 'diagnosticos' ? p.diagnosticos.join('\n') : ((p[seccion as 'plan'] as string | null) ?? '')

/** Botón de dictado de la nota: graba, muestra qué se entendió y deja que el médico decida. */
export function Dictado({ consultaId, guardarAntes, alAplicar }: Props) {
  const [estado, setEstado] = useState<Estado>({ paso: 'reposo' })
  const [elecciones, setElecciones] = useState<Partial<Record<Seccion, Eleccion>>>({})
  const [aplicando, setAplicando] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const grabadora = useRef<MediaRecorder | null>(null)
  const flujo = useRef<MediaStream | null>(null)
  const reloj = useRef<number | null>(null)
  const cancelado = useRef(false)
  const montado = useRef(true)
  // Lo grabado hasta que venció la sesión: se usa solo si vuelve a entrar la misma persona.
  const retenido = useRef<Blob | null>(null)
  const vencida = useSesion().tipo === 'vencida'
  const [cortado, setCortado] = useState(false)

  const retener = (audio: Blob) => {
    retenido.current = audio
    avisarEscrito()
  }
  useEffect(
    () =>
      cuidarEscrito({
        pendiente: () => retenido.current !== null,
        guardar: () => Promise.resolve(), // solo existe con la sesión vencida: ahí no se puede guardar
        soltar: () => {
          retenido.current = null
        },
      }),
    [],
  )

  const soltar = () => {
    if (reloj.current !== null) window.clearInterval(reloj.current)
    reloj.current = null
    flujo.current?.getTracks().forEach((t) => t.stop())
    flujo.current = null
  }
  // Al salir de la pantalla se corta el micrófono, aunque se esté grabando.
  useEffect(() => {
    montado.current = true
    return () => {
      montado.current = false
      cancelado.current = true
      if (grabadora.current?.state === 'recording') grabadora.current.stop()
      soltar()
    }
  }, [])

  function mostrar(dictado: Propuesto) {
    setElecciones({})
    setError(null)
    setEstado({ paso: 'propuesta', dictado })
  }

  function fallar(falla: unknown) {
    setEstado({
      paso: 'fallo',
      texto: mensajeDe(falla),
      audioId: falla instanceof FalloDictado && falla.estado === 503 ? falla.audioId : null,
    })
  }

  async function enviar(audio: Blob) {
    setEstado({ paso: 'enviando' })
    try {
      // Antes de dictar se guarda lo escrito: la propuesta no pisa nada.
      await guardarAntes()
      if (!montado.current) return
      mostrar(await subirAudio(consultaId, audio))
    } catch (falla) {
      if (sesionVencida()) retener(audio)
      else fallar(falla)
    }
  }

  // Nadie está dentro: el micrófono no se queda abierto debajo de la pantalla de entrada.
  const alCambiarSesion = useEffectEvent(() => {
    if (vencida) {
      if (grabadora.current?.state !== 'recording') return
      grabadora.current.stop()
      setCortado(true)
      return
    }
    const audio = retenido.current
    retenido.current = null
    if (audio) void enviar(audio)
  })
  useEffect(() => alCambiarSesion(), [vencida])

  async function empezar() {
    setError(null)
    setCortado(false)
    let micro: MediaStream
    try {
      micro = await navigator.mediaDevices.getUserMedia({ audio: true })
    } catch {
      setEstado({
        paso: 'fallo',
        texto: 'No se pudo usar el micrófono. Revisa el permiso del navegador o captura a mano.',
        audioId: null,
      })
      return
    }
    // El permiso pudo tardar: si ya salió o venció la sesión, no se graba.
    if (!montado.current || sesionVencida()) return micro.getTracks().forEach((t) => t.stop())
    flujo.current = micro
    cancelado.current = false
    const tipo = TIPOS.find((t) => MediaRecorder.isTypeSupported(t))
    const nueva = new MediaRecorder(micro, tipo ? { mimeType: tipo } : undefined)
    const trozos: Blob[] = []
    nueva.ondataavailable = (e) => {
      if (e.data.size > 0) trozos.push(e.data)
    }
    nueva.onstop = () => {
      soltar()
      if (cancelado.current) return
      const audio = new Blob(trozos, { type: nueva.mimeType })
      setEstado({ paso: 'enviando' })
      if (sesionVencida()) retener(audio)
      else void enviar(audio)
    }
    grabadora.current = nueva
    nueva.start()
    setEstado({ paso: 'grabando', segundos: 0 })
    reloj.current = window.setInterval(() => {
      setEstado((actual) => {
        if (actual.paso !== 'grabando') return actual
        if (actual.segundos + 1 >= MAXIMO_SEGUNDOS && nueva.state === 'recording') nueva.stop()
        return { paso: 'grabando', segundos: actual.segundos + 1 }
      })
    }, 1000)
  }

  function detener(guardar: boolean) {
    cancelado.current = !guardar
    if (grabadora.current?.state === 'recording') grabadora.current.stop()
    if (!guardar) setEstado({ paso: 'reposo' })
  }

  async function volverAIntentar(audioId: string) {
    setEstado({ paso: 'enviando' })
    try {
      mostrar(await reintentar(audioId))
    } catch (falla) {
      fallar(falla)
    }
  }

  async function aplicar(dictado: Propuesto, decisiones: Partial<Record<Seccion, Decision>>) {
    setAplicando(true)
    setError(null)
    try {
      const nota = await guardarAntes()
      await resolver(dictado.solicitud_id, nota.version, decisiones)
      await alAplicar()
    } catch (falla) {
      setError(mensajeDe(falla))
      setAplicando(false)
    }
  }

  if (estado.paso === 'reposo') {
    return (
      <div className="grid gap-2">
        <Button className="h-14 w-full" disabled={!puedeGrabar()} onClick={() => void empezar()}>
          <Microphone size={24} weight="fill" aria-hidden /> Dictar nota
        </Button>
        {!puedeGrabar() && <p className="text-text-2">Este navegador no puede grabar. Captura la nota a mano.</p>}
      </div>
    )
  }

  if (estado.paso === 'grabando') {
    const resto = MAXIMO_SEGUNDOS - estado.segundos
    return (
      <Surface size="sm" role="group" aria-label="Grabando el dictado">
        <p className="font-display text-2xl" role="status">
          Grabando… {Math.floor(estado.segundos / 60)}:{String(estado.segundos % 60).padStart(2, '0')}
        </p>
        <p className="mb-4 text-text-2">Habla con calma: cifras y diagnósticos completos. Quedan {resto} s.</p>
        <div className="flex flex-wrap gap-3">
          <Button className="h-14" onClick={() => detener(true)}>
            <Stop size={24} weight="fill" aria-hidden /> Terminar dictado
          </Button>
          <Button variant="ghost" onClick={() => detener(false)}>Cancelar</Button>
        </div>
      </Surface>
    )
  }

  // Aparece al volver a entrar, no antes: así un lector de pantalla lo anuncia.
  const avisoCorte = cortado && !vencida && (
    <p role="alert" className="mb-4 font-semibold">La grabación se detuvo porque tu sesión terminó. Revisa si faltó dictar algo.</p>
  )

  if (estado.paso === 'enviando') {
    return (
      <Surface size="sm">
        {avisoCorte}
        <p role="status" className="font-semibold">Transcribiendo el dictado…</p>
      </Surface>
    )
  }

  if (estado.paso === 'fallo') {
    return (
      <Surface size="sm">
        {avisoCorte}
        <p role="alert" className="mb-4 font-semibold text-bad">{estado.texto}</p>
        <div className="flex flex-wrap gap-3">
          {estado.audioId && (
            <Button variant="secondary" onClick={() => void volverAIntentar(estado.audioId!)}>Reintentar</Button>
          )}
          <Button variant="ghost" onClick={() => setEstado({ paso: 'reposo' })}>Capturar a mano</Button>
        </div>
      </Surface>
    )
  }

  const { dictado } = estado
  const propuesta = dictado.propuesta
  const conContenido = SECCIONES.filter((s) => tiene(s.campo, propuesta))
  const sinDictar = SECCIONES.filter((s) => !tiene(s.campo, propuesta))
  const decididas = conContenido.every((s) => elecciones[s.campo]?.accion)
  const etiqueta = (campo: string) =>
    SIGNOS.find((s) => s.campo === campo)?.etiqueta ?? SECCIONES.find((s) => s.campo === campo)?.etiqueta ?? campo

  function elegir(seccion: Seccion, accion: Decision['accion']) {
    setElecciones((e) => ({ ...e, [seccion]: { texto: e[seccion]?.texto ?? textoDe(seccion, propuesta), accion } }))
  }

  function decisiones(): Partial<Record<Seccion, Decision>> {
    const salida: Partial<Record<Seccion, Decision>> = {}
    for (const { campo } of conContenido) {
      const e = elecciones[campo]
      if (!e?.accion) continue
      if (e.accion === 'editar') {
        const valor = campo === 'diagnosticos' ? e.texto.split('\n').map((d) => d.trim()).filter(Boolean) : e.texto.trim() || null
        salida[campo] = { accion: 'editar', valor }
      } else {
        salida[campo] = { accion: e.accion }
      }
    }
    return salida
  }

  const descartarTodo = () => {
    const todo = Object.fromEntries(conContenido.map((s) => [s.campo, { accion: 'descartar' }])) as Partial<Record<Seccion, Decision>>
    void aplicar(dictado, todo)
  }

  return (
    <Surface size="sm" role="group" aria-label="Propuesta del dictado">
      <SectionHeader title="Propuesta del dictado" size="sm" action={<Chip tone="warn">Propuesto por IA</Chip>} />
      {avisoCorte}
      <p className="mb-2 text-sm text-text-2">Lo que se entendió. Compáralo con la propuesta antes de usarla:</p>
      <p className="mb-4 border-y border-line py-3 break-words whitespace-pre-wrap">{dictado.transcripcion}</p>
      <div className="grid gap-6">
        {conContenido.map(({ campo, etiqueta: nombre }) => {
          const e = elecciones[campo]
          return (
            <fieldset key={campo} className="grid min-w-0 gap-3">
              <legend className="font-display text-xl">{nombre}</legend>
              {campo === 'signos_vitales' ? (
                <dl className="grid grid-cols-2 gap-x-6 gap-y-3 md:grid-cols-4">
                  {SIGNOS.filter((s) => propuesta.signos_vitales[s.campo] != null).map((s) => (
                    <div key={s.campo}>
                      <dt className="text-xs text-text-2">{s.etiqueta}</dt>
                      <dd className="font-display text-2xl">
                        {String(propuesta.signos_vitales[s.campo])} <span className="font-sans text-xs text-text-2">{s.unidad}</span>
                      </dd>
                    </div>
                  ))}
                </dl>
              ) : e?.accion === 'editar' ? (
                <textarea
                  className={`${base} rounded-lg px-4 py-3`}
                  rows={3}
                  maxLength={4000}
                  aria-label={`Editar ${nombre}`}
                  value={e.texto}
                  onChange={(ev) => setElecciones((x) => ({ ...x, [campo]: { accion: 'editar', texto: ev.target.value } }))}
                />
              ) : (
                <p className="break-words whitespace-pre-wrap">{textoDe(campo, propuesta)}</p>
              )}
              <div className="flex flex-wrap gap-2">
                {([
                  ['aceptar', 'Usar'],
                  ...(campo === 'signos_vitales' ? [] : [['editar', 'Editar']]),
                  ['descartar', 'No usar'],
                ] as [Decision['accion'], string][]).map(([accion, rotulo]) => (
                  <label key={accion} className={opcion}>
                    <input
                      type="radio"
                      className="sr-only"
                      name={`dictado-${campo}`}
                      checked={e?.accion === accion}
                      disabled={aplicando}
                      onChange={() => elegir(campo, accion)}
                    />
                    {rotulo}
                  </label>
                ))}
              </div>
            </fieldset>
          )
        })}
      </div>
      {dictado.descartado.length > 0 && (
        <p className="mt-4 text-text-2">
          Quitado por no encontrarse en el dictado: {dictado.descartado.map((d) => etiqueta(d.campo)).join(', ')}.
        </p>
      )}
      {sinDictar.length > 0 && (
        <p className="mt-2 text-text-2">Sin dictar: {sinDictar.map((s) => s.etiqueta).join(', ')}. Quedan vacíos.</p>
      )}
      {conContenido.length === 0 && <p className="mt-2 text-text-2">No se entendió nada para la nota. Captura a mano.</p>}
      {error && <p role="alert" className="mt-4 text-bad">{error}</p>}
      <div className="mt-6 flex flex-wrap gap-3">
        <Button disabled={aplicando || !decididas || conContenido.length === 0} onClick={() => void aplicar(dictado, decisiones())}>
          {aplicando ? 'Aplicando…' : 'Aplicar a la nota'}
        </Button>
        <Button variant="ghost" disabled={aplicando} onClick={descartarTodo}>
          Descartar propuesta
        </Button>
      </div>
      {!decididas && conContenido.length > 0 && (
        <p className="mt-2 text-sm text-text-2">Elige qué hacer con cada sección para aplicarla.</p>
      )}
    </Surface>
  )
}
