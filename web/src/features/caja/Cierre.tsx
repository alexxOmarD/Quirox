import { useEffect, useRef, useState, type FormEvent } from 'react'
import { Button, Chip, SectionHeader, Surface } from '../../lib/ui'
import { centavos, dinero, ErrorApi, FORMAS, type Forma } from '../cobros/datos'
import { Campo, entrada } from '../cobros/piezas'
import { abrir, cerrar, diaLargo, mensaje, type Corte } from './datos'

const nombre = (forma: Forma) => FORMAS.find(([valor]) => valor === forma)?.[1] ?? forma

export function Diferencia({ centavos: valor }: { centavos: number }) {
  if (valor === 0) return <Chip tone="ok">Cuadra</Chip>
  return valor < 0 ? <Chip tone="bad">Falta {dinero(-valor)}</Chip> : <Chip tone="warn">Sobra {dinero(valor)}</Chip>
}

type Avisos = { alTerminar: (texto: string) => void; alDudar: () => void }

/** Un envío a la vez. Si pudo registrarse o alguien se adelantó, se vuelve a pedir el corte. */
function useCaja({ alTerminar, alDudar }: Avisos) {
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState('')
  async function enviar(accion: () => Promise<unknown>, listo: string) {
    if (enviando) return
    setEnviando(true)
    setError('')
    try {
      await accion()
      alTerminar(listo)
    } catch (falla) {
      setError(mensaje(falla))
      if (falla instanceof ErrorApi && (falla.dudoso || falla.estado === 409 || falla.codigo === 'falta_nota' || falla.codigo === 'cambio_el_dia')) alDudar()
    } finally {
      setEnviando(false)
    }
  }
  return { enviar, enviando, error, setError }
}

const Aviso = ({ texto }: { texto: string }) =>
  texto ? <p role="alert" className="rounded-lg bg-surface-2 p-4 font-semibold"><Chip tone="bad">Error</Chip> {texto}</p> : null

export function Apertura({ fecha, ...avisos }: { fecha: string } & Avisos) {
  const [fondo, setFondo] = useState('')
  const { enviar, enviando, error, setError } = useCaja(avisos)
  function guardar(evento: FormEvent) {
    evento.preventDefault()
    const monto = centavos(fondo)
    if (monto === null) return setError('Escribe el fondo en pesos, por ejemplo 2000. Si no hay, escribe 0.')
    void enviar(() => abrir(fecha, monto), 'Caja abierta.')
  }
  return (
    <Surface>
      <SectionHeader title={`Abrir la caja del ${diaLargo(fecha)}`} size="sm" />
      <form onSubmit={guardar} className="grid gap-4">
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-0 grow">
            <Campo etiqueta="Fondo en efectivo, en pesos">
              <input className={entrada} value={fondo} onChange={(e) => setFondo(e.target.value)} inputMode="decimal" placeholder="0.00" maxLength={20} required />
            </Campo>
          </div>
          <Button type="submit" disabled={enviando}>{enviando ? 'Guardando…' : 'Abrir caja'}</Button>
        </div>
        <Aviso texto={error} />
      </form>
    </Surface>
  )
}

// DESIGN.md §Color: lo deshabilitado lleva texto --text-2; sin borde deja de parecer editable.
const campoCaptura = `${entrada} disabled:cursor-not-allowed disabled:border-transparent disabled:text-text-2`

type PropsConfirmar = { aviso: string; enviando: boolean; alConfirmar: () => void; alVolver: () => void }

/** Cerrar no se deshace: el foco va al aviso y el botón espera, para que un doble Enter o clic no confirme. */
function Confirmar({ aviso, enviando, alConfirmar, alVolver }: PropsConfirmar) {
  const texto = useRef<HTMLParagraphElement>(null)
  const [listo, setListo] = useState(false)
  useEffect(() => {
    texto.current?.focus()
    const espera = setTimeout(() => setListo(true), 1000)
    return () => clearTimeout(espera)
  }, [])
  return (
    <div className="grid gap-3">
      <p ref={texto} tabIndex={-1} role="status" className="font-semibold outline-none">{aviso}</p>
      <div className="flex flex-wrap gap-3">
        <Button variant="secondary" disabled={enviando} onClick={alVolver}>Seguir contando</Button>
        <Button disabled={!listo || enviando} onClick={alConfirmar}>{enviando ? 'Cerrando…' : 'Sí, cerrar el corte'}</Button>
      </div>
    </div>
  )
}

type PropsCierre = { corte: Corte; opera: boolean; porAbrir: boolean } & Avisos

/** El corte del día: lo esperado contra lo contado. Cerrado, muestra el acta. */
export function Cierre({ corte, opera, porAbrir, ...avisos }: PropsCierre) {
  const [escrito, setEscrito] = useState<Partial<Record<Forma, string>>>({})
  const [nota, setNota] = useState('')
  // Se confirma un corte concreto: si entra un movimiento, hay que volver a confirmar.
  const [confirmada, setConfirmada] = useState('')
  const { enviar, enviando, error, setError } = useCaja(avisos)

  const cerrado = corte.cerrado_en !== null
  const captura = opera && !cerrado
  const filas = corte.formas.map((f) => {
    const contado = cerrado ? f.contado_centavos : centavos(escrito[f.forma] ?? '')
    return { ...f, contado, diferencia: contado === null ? null : contado - f.esperado_centavos }
  })
  const hayDiferencia = filas.some((f) => f.diferencia !== null && f.diferencia !== 0)
  const confirmando = captura && confirmada === corte.version

  function revisar(evento: FormEvent) {
    evento.preventDefault()
    setError('')
    const falta = filas.find((f) => f.contado === null)
    if (falta) return setError(`Escribe lo contado en ${nombre(falta.forma).toLowerCase()}, en pesos. Si no hay nada, escribe 0.`)
    if (hayDiferencia && !nota.trim()) return setError('Explica la diferencia en la nota.')
    setConfirmada(corte.version)
  }

  function confirmar() {
    const contado = filas.map((f) => ({ forma: f.forma, contado_centavos: f.contado as number }))
    void enviar(() => cerrar(corte, contado, hayDiferencia ? nota : ''), 'Corte cerrado.')
  }

  return (
    <Surface>
      <SectionHeader title={cerrado ? 'Corte cerrado' : 'Esperado y contado'} size="sm" />
      <form onSubmit={revisar} className="grid gap-4">
        <ol className="divide-y divide-line">
          {filas.map((f, i) => (
            <li key={f.forma} className="grid grid-cols-[2rem_minmax(0,1fr)] gap-x-3 gap-y-2 py-4 md:grid-cols-[2rem_minmax(0,1fr)_minmax(0,1fr)_minmax(0,1fr)] md:items-center">
              <span className="pt-1 font-display text-xs text-accent md:pt-0">{String(i + 1).padStart(2, '0')}</span>
              <div>
                <p className="font-semibold">{nombre(f.forma)}</p>
                <p className="text-text-2">Esperado {dinero(f.esperado_centavos)}</p>
              </div>
              <div className="col-start-2 md:col-start-auto">
                {captura ? (
                  <input
                    className={campoCaptura} aria-label={`Contado en ${nombre(f.forma).toLowerCase()}, en pesos`}
                    value={escrito[f.forma] ?? ''} placeholder="Contado" inputMode="decimal" maxLength={20}
                    disabled={confirmando || enviando}
                    onChange={(e) => setEscrito((previo) => ({ ...previo, [f.forma]: e.target.value }))}
                  />
                ) : (
                  cerrado && <p>Contado {dinero(f.contado ?? 0)}</p>
                )}
              </div>
              <div className="col-start-2 md:col-start-auto md:text-right">
                {f.diferencia !== null && <Diferencia centavos={f.diferencia} />}
              </div>
            </li>
          ))}
        </ol>
        {captura && hayDiferencia && (
          <Campo etiqueta="Nota sobre la diferencia">
            <input
              className={campoCaptura} value={nota} onChange={(e) => setNota(e.target.value)} maxLength={500}
              disabled={confirmando || enviando} placeholder="Qué pasó con el faltante o el sobrante"
            />
          </Campo>
        )}
        {cerrado && corte.nota && <p className="break-words"><b>Nota:</b> {corte.nota}</p>}
        {cerrado && error ? (
          <p role="status" className="font-semibold">Este corte lo cerró {corte.cerrado_por_nombre}. Estos son los montos registrados.</p>
        ) : (
          <Aviso texto={error} />
        )}
        {captura && !confirmando && <div><Button type="submit" variant={porAbrir ? 'secondary' : 'primary'} disabled={enviando}>Cerrar corte</Button></div>}
        {confirmando && (
          <Confirmar
            aviso={`Vas a cerrar el ${diaLargo(corte.fecha)}${hayDiferencia ? ' con diferencias' : ''}. No se puede deshacer${corte.fecha === corte.hoy ? ' y hoy ya no se podrán registrar ni revertir pagos' : ''}.`}
            enviando={enviando} alConfirmar={confirmar} alVolver={() => setConfirmada('')}
          />
        )}
      </form>
    </Surface>
  )
}
