import { CaretLeft } from '@phosphor-icons/react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { Button, Chip, PageHeader, PageLayout, SectionHeader, Stat, Surface } from '../../lib/ui'
import { cuidarEscrito } from '../../lib/sesion'
import { Dictado } from '../dictado/Dictado'
import { Recetas } from '../recetas/Recetas'
import {
  abrir, camposDe, cuando, descartar, ErrorApi, firmar, guardar, mensajeDe, SECCIONES, SIGNOS,
  type Campos, type Nota,
} from './datos'

type Props = {
  nota: Nota
  alFirmar: (nota: Nota) => void
  alSalir: () => void
  /** La nota cambió en el servidor (se aplicó un dictado): se vuelve a mostrar completa. */
  alActualizar: (nota: Nota) => void
}
type Paso = 'escribir' | 'firmar' | 'descartar'

const base =
  'w-full border border-text-2 bg-surface-2 text-text placeholder:text-text-2 focus-visible:outline-2 focus-visible:outline-accent'
const ESPERA_MS = 1200

/** Borrador: se guarda solo al dejar de escribir y al salir de la pantalla. */
export function Editor({ nota, alFirmar, alSalir, alActualizar }: Props) {
  const [campos, setCampos] = useState<Campos>(() => camposDe(nota))
  const [guardada, setGuardada] = useState(() => ({ nota, campos }))
  const [error, setError] = useState<{ texto: string; sinGuardar: boolean } | null>(null)
  const [paso, setPaso] = useState<Paso>('escribir')
  const [ocupado, setOcupado] = useState(false)

  // Un guardado a la vez y en orden: cada uno parte de la versión que dejó el anterior.
  const ultimos = useRef(campos)
  const servidor = useRef(guardada)
  const cola = useRef<Promise<unknown>>(Promise.resolve())
  const cerrada = useRef(false)
  // Lo enviado sin recibir respuesta: pudo llegar, así que se repite igual antes de mandar lo nuevo.
  const sinRespuesta = useRef<Campos | null>(null)
  const aviso = useRef<HTMLDivElement>(null)

  const guardarYa = useCallback((): Promise<Nota> => {
    const turno = cola.current.then(async () => {
      while (!cerrada.current && (sinRespuesta.current ?? ultimos.current) !== servidor.current.campos) {
        const enviados: Campos = sinRespuesta.current ?? ultimos.current
        try {
          const nueva = await guardar(nota.id, servidor.current.nota.version, enviados)
          servidor.current = { nota: nueva, campos: enviados }
          sinRespuesta.current = null
        } catch (falla) {
          sinRespuesta.current = falla instanceof ErrorApi ? null : enviados
          throw falla
        }
        setGuardada(servidor.current)
        setError(null)
      }
      return servidor.current.nota
    })
    cola.current = turno.catch(() => undefined)
    return turno
  }, [nota.id])

  const guardarSolo = useCallback(() => {
    guardarYa().catch((falla: unknown) => setError({ texto: mensajeDe(falla), sinGuardar: true }))
  }, [guardarYa])

  useEffect(() => {
    ultimos.current = campos
    if (campos === servidor.current.campos) return
    const espera = setTimeout(guardarSolo, ESPERA_MS)
    return () => clearTimeout(espera)
  }, [campos, guardarSolo])

  useEffect(() => {
    const alOcultar = () => {
      if (document.visibilityState === 'hidden') guardarSolo()
    }
    // Al volver la señal se reintenta lo que se quedó sin guardar.
    const dejar = cuidarEscrito({
      pendiente: () => !cerrada.current && (sinRespuesta.current ?? ultimos.current) !== servidor.current.campos,
      guardar: () =>
        guardarYa().catch((falla: unknown) => {
          setError({ texto: mensajeDe(falla), sinGuardar: true })
          throw falla
        }),
      // También cuando el servidor no contestó a tiempo y por eso no hubo error.
      noSeGuardo: () => setError((antes) => antes ?? { texto: 'No se pudo guardar. Inténtalo de nuevo en un momento.', sinGuardar: true }),
      soltar: () => {
        cerrada.current = true
      },
    })
    window.addEventListener('online', guardarSolo)
    document.addEventListener('visibilitychange', alOcultar)
    return () => {
      window.removeEventListener('online', guardarSolo)
      document.removeEventListener('visibilitychange', alOcultar)
      // Se cuida hasta que termina: cerrar sesión enseguida no debe cortar este guardado.
      guardarYa().catch(() => undefined).finally(dejar)
    }
  }, [guardarSolo, guardarYa])

  async function terminar(accion: 'firmar' | 'descartar') {
    setOcupado(true)
    setError(null)
    try {
      if (accion === 'firmar') {
        const lista = await guardarYa()
        const firmada = await firmar(nota.id, lista.version)
        cerrada.current = true
        alFirmar(firmada)
      } else {
        await cola.current
        await descartar(nota.id)
        cerrada.current = true
        alSalir()
      }
    } catch (falla) {
      const incompleta = falla instanceof ErrorApi && falla.faltan.length > 0
      setError({ texto: mensajeDe(falla), sinGuardar: !incompleta })
      setPaso('escribir')
      setOcupado(false)
    }
  }

  /** Vuelve a la lista solo cuando ya está guardado; si no se pudo, se queda y lo dice. */
  async function salir() {
    try {
      await guardarYa()
      alSalir()
    } catch (falla) {
      setError({ texto: mensajeDe(falla), sinGuardar: true })
      requestAnimationFrame(() => aviso.current?.scrollIntoView({ block: 'center' }))
    }
  }

  function salirSinGuardar() {
    cerrada.current = true
    alSalir()
  }

  const [recetaAbierta, setRecetaAbierta] = useState(false)
  const cambiar = (campo: keyof Campos, valor: string) => setCampos((c) => ({ ...c, [campo]: valor }))
  const alDia = campos === guardada.campos
  const medidasAlDia = campos.peso_kg === guardada.campos.peso_kg && campos.talla_cm === guardada.campos.talla_cm

  return (
    <>
      <PageHeader
        title="Nota de consulta"
        subtitle={`${nota.paciente_nombre}, ${cuando(nota.creada_en)}`}
        actions={
          <Button variant="ghost" disabled={ocupado} onClick={() => void salir()}>
            <CaretLeft size={20} aria-hidden /> Notas
          </Button>
        }
      />
      <PageLayout
        recipe="flow"
        main={
          <div className="grid gap-4">
            <div className={recetaAbierta ? 'hidden' : 'grid gap-4'}>
            {paso === 'escribir' && (
              <Dictado
                consultaId={nota.id}
                guardarAntes={guardarYa}
                alAplicar={async () => alActualizar(await abrir(nota.id))}
              />
            )}
            <Surface size="sm">
              <SectionHeader
                title="Signos vitales"
                size="sm"
                action={
                  <span role="status">
                    {error?.sinGuardar ? <Chip tone="bad">Sin guardar</Chip> : alDia ? <Chip tone="ok">Guardada</Chip> : <Chip>Guardando…</Chip>}
                  </span>
                }
              />
              <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
                {SIGNOS.map(({ campo, etiqueta, unidad }) => (
                  <label key={campo} className="grid min-w-0 content-end gap-1">
                    <span className="text-xs text-text-2">{etiqueta} ({unidad})</span>
                    <input
                      className={`${base} h-12 rounded-lg px-4`}
                      inputMode="decimal"
                      autoComplete="off"
                      maxLength={6}
                      value={campos[campo]}
                      disabled={ocupado}
                      onChange={(e) => cambiar(campo, e.target.value)}
                    />
                  </label>
                ))}
              </div>
              <Stat className="mt-4 border-t border-line pt-4" size="sm" value={(medidasAlDia && guardada.nota.imc) || '—'} label="IMC, calculado" />
            </Surface>
            <Surface size="sm">
              <div className="grid gap-4">
                {SECCIONES.map(({ campo, etiqueta, ayuda }) => (
                  <label key={campo} className="grid gap-1">
                    <span className="font-display text-xl">{etiqueta}</span>
                    <textarea
                      className={`${base} rounded-lg px-4 py-3`}
                      rows={3}
                      maxLength={4000}
                      placeholder={ayuda}
                      value={campos[campo]}
                      disabled={ocupado}
                      onChange={(e) => cambiar(campo, e.target.value)}
                    />
                  </label>
                ))}
              </div>
            </Surface>
            </div>
            {error && !recetaAbierta && (
              <div ref={aviso} className="grid justify-items-start gap-2">
                <p role="alert" className="text-bad">{error.texto}</p>
                {error.sinGuardar && (
                  <Button variant="ghost" size="sm" disabled={ocupado} onClick={salirSinGuardar}>Salir sin guardar</Button>
                )}
              </div>
            )}
            {paso === 'escribir' && <Recetas consultaId={nota.id} alAbrir={setRecetaAbierta} />}
            {paso === 'escribir' ? (
              <div className={recetaAbierta ? 'hidden' : 'flex flex-wrap gap-3'}>
                <Button variant="secondary" onClick={() => setPaso('firmar')}>Firmar nota</Button>
                <Button variant="ghost" onClick={() => setPaso('descartar')}>Descartar</Button>
              </div>
            ) : (
              <Surface size="sm" role="group" aria-label="Confirmar">
                <p className="mb-4 font-semibold">
                  {paso === 'firmar'
                    ? 'Una nota firmada ya no se puede cambiar: solo se le agregan adendas.'
                    : 'El borrador dejará de aparecer en las notas del paciente.'}
                </p>
                <div className="flex flex-wrap gap-3">
                  <Button disabled={ocupado} onClick={() => void terminar(paso)}>
                    {ocupado ? 'Un momento…' : paso === 'firmar' ? 'Sí, firmar' : 'Sí, descartar'}
                  </Button>
                  <Button variant="ghost" disabled={ocupado} onClick={() => setPaso('escribir')}>Seguir escribiendo</Button>
                </div>
              </Surface>
            )}
          </div>
        }
      />
    </>
  )
}
