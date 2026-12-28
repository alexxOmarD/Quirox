import { CashRegister } from '@phosphor-icons/react'
import { useCallback, useEffect, useRef, useState } from 'react'
import { conectarTiempoReal } from '../../lib/realtime'
import { Button, Chip, PageHeader, PageLayout, SectionHeader, Stat, Surface } from '../../lib/ui'
import { dia, dinero, ErrorApi, FORMAS } from '../cobros/datos'
import { Apertura, Cierre } from './Cierre'
import { diaLargo, hora, leer, yo, type Corte } from './datos'

// App.tsx pide estas exportaciones junto al componente (web/DESIGN.md §Shell).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Caja'
export const icon = CashRegister
export const order = 55
/* eslint-enable react-refresh/only-export-components */

type Carga = { pedida: string; corte: Corte } | { pedida: string; error: string }

export default function Caja() {
  // Vacía es «hoy», y cuál es hoy lo dice el servidor.
  const [fecha, setFecha] = useState('')
  const [carga, setCarga] = useState<Carga | null>(null)
  const [hoy, setHoy] = useState('')
  const [version, setVersion] = useState(0)
  const [atrasada, setAtrasada] = useState(false)
  const [aviso, setAviso] = useState('')
  const [opera, setOpera] = useState(false)
  // Al pasar la medianoche «hoy» es otra caja: se dice, y se ofrece volver a la que se estaba usando.
  const hoyVisto = useRef('')
  const [anterior, setAnterior] = useState('')
  // Se confirma un corte concreto: si entra un movimiento o cambia el día, hay que volver a confirmar.
  const [confirmada, setConfirmada] = useState('')
  const recargar = useCallback(() => setVersion((v) => v + 1), [])

  useEffect(() => {
    const control = new AbortController()
    // El rol va junto con el corte: si falla, Reintentar vuelve a pedir los dos.
    Promise.all([leer(fecha, control.signal), yo(control.signal)])
      .then(([corte, usuario]) => {
        setOpera(usuario.rol === 'asistente')
        setCarga({ pedida: fecha, corte })
        setHoy(corte.hoy)
        if (!fecha && hoyVisto.current && hoyVisto.current !== corte.hoy) {
          setAnterior(hoyVisto.current)
          setAviso('')
        } else if (!fecha && (corte.abierta_en || corte.cerrado_en)) {
          setAnterior('')
        }
        hoyVisto.current = corte.hoy
        setAtrasada(false)
      })
      .catch((falla: unknown) => {
        if (control.signal.aborted) return
        const sinPermiso = falla instanceof ErrorApi && falla.estado === 403
        const futura = falla instanceof ErrorApi && falla.codigo === 'fecha_futura'
        const error = sinPermiso
          ? 'Tu rol no permite ver la caja.'
          : futura ? 'Ese día todavía no llega. Elige hoy o un día anterior.' : 'No se pudo cargar la caja. Revisa tu conexión.'
        setAtrasada(true)
        // Lo que ya se estaba contando no se borra por una falla de red.
        setCarga((previa) =>
          previa && 'corte' in previa && previa.pedida === fecha && !sinPermiso ? previa : { pedida: fecha, error },
        )
      })
    return () => control.abort()
  }, [fecha, version])

  useEffect(
    () =>
      conectarTiempoReal({
        onEvento: (evento) => {
          if (evento.tipo === 'pago.registrado') recargar()
        },
      }),
    [recargar],
  )

  const actual = carga?.pedida === fecha ? carga : null
  const corte = actual && 'corte' in actual ? actual.corte : null
  const porAbrir = opera && corte !== null && corte.fecha === corte.hoy && !corte.abierta_en && !corte.cerrado_en
  const estaVersion = corte ? `${corte.fecha}/${corte.version}` : ''
  const confirmando = corte !== null && confirmada === estaVersion
  function verDia(dia: string) {
    setConfirmada('')
    setAviso('')
    setAnterior('')
    setFecha(dia === hoy ? '' : dia)
  }
  const avisos = {
    alDudar: recargar,
    alTerminar: (texto: string) => {
      setAviso(texto)
      recargar()
    },
  }

  return (
    <>
      <PageHeader
        title="Caja"
        subtitle="Lo que debería haber contra lo que contaste"
        actions={
          <label className="flex items-center gap-3">
            <span className="font-semibold">Día</span>
            <input
              type="date" value={fecha || hoy} max={hoy || undefined}
              onChange={(e) => verDia(e.target.value)}
              className="h-12 rounded-lg border border-text-2 bg-surface px-4 text-text focus-visible:outline-2 focus-visible:outline-accent"
            />
          </label>
        }
      />
      {!actual || 'error' in actual ? (
        <Surface role={actual ? 'alert' : undefined} aria-busy={!actual}>
          <p className={actual ? 'mb-4 font-semibold' : 'text-text-2'}>{actual ? actual.error : 'Cargando la caja…'}</p>
          {actual && <Button variant="secondary" onClick={recargar}>Reintentar</Button>}
        </Surface>
      ) : (
        <PageLayout
          recipe="detail"
          main={
            <div className="grid gap-6">
              <Resumen corte={actual.corte} />
              {atrasada && (
                <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-surface p-4">
                  <p className="font-semibold"><Chip tone="warn">Sin actualizar</Chip> No se pudo actualizar la caja. Puede faltar un movimiento reciente.</p>
                  <Button size="sm" variant="secondary" onClick={recargar}>Reintentar</Button>
                </div>
              )}
              {anterior && (
                <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-surface p-4">
                  <p className="font-semibold">
                    <Chip tone="warn">Cambió el día</Chip> Esta es la caja del {diaLargo(actual.corte.fecha)}{opera && ' y se borró lo que habías escrito'}. Si registrabas algo en la del {diaLargo(anterior)}, revisa si quedó guardado.
                  </p>
                  <Button size="sm" variant="secondary" onClick={() => verDia(anterior)}>Ver el día anterior</Button>
                </div>
              )}
              {aviso && <p role="status" className="rounded-lg bg-surface p-4 font-semibold"><Chip tone="ok">Listo</Chip> {aviso}</p>}
              {porAbrir && (
                // Oculta y no desmontada: si vuelve a contar, el fondo escrito sigue ahí.
                <div hidden={confirmando} key={`fondo-${actual.corte.fecha}`}>
                  <Apertura fecha={actual.corte.fecha} {...avisos} />
                </div>
              )}
              <Cierre key={actual.corte.fecha} corte={actual.corte} opera={opera} porAbrir={porAbrir} confirmando={confirmando} alPedir={(pide) => setConfirmada(pide ? estaVersion : '')} {...avisos} />
            </div>
          }
          aside={<Movimientos corte={actual.corte} />}
        />
      )}
    </>
  )
}

function Resumen({ corte }: { corte: Corte }) {
  const cobrado = dinero(corte.movimientos.reduce((suma, m) => suma + m.monto_centavos, 0))
  const descuadradas = corte.formas.filter((f) => f.diferencia_centavos).length
  return (
    <Surface raised>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Stat
          value={cobrado} label="cobrado"
          className={`min-w-0 flex-wrap gap-y-0 ${cobrado.length > 10 ? '[&>b]:text-3xl md:[&>b]:text-hero' : '[&>b]:text-hero'}`}
        />
        {!corte.cerrado_en ? (
          <Chip tone="warn">Sin cerrar</Chip>
        ) : descuadradas === 0 ? (
          <Chip tone="ok">Cuadra</Chip>
        ) : (
          <Chip tone="bad">Con diferencias</Chip>
        )}
      </div>
      <p className="mt-2 text-text-2">Corte del {diaLargo(corte.fecha)}</p>
      <p className="text-text-2">
        {corte.abierta_en
          ? `Fondo ${dinero(corte.fondo_centavos)}, abrió ${corte.abierta_por_nombre} a las ${hora(corte.abierta_en)}`
          : 'Sin fondo registrado'}
      </p>
      {corte.cerrado_en && <p className="text-text-2">Cerró {corte.cerrado_por_nombre} el {dia(corte.cerrado_en)} a las {hora(corte.cerrado_en)}</p>}
    </Surface>
  )
}

function Movimientos({ corte }: { corte: Corte }) {
  return (
    <Surface>
      <SectionHeader title="Movimientos" size="sm" />
      {corte.movimientos.length === 0 && <p className="text-text-2">No hay pagos este día.</p>}
      <ul className="divide-y divide-line">
        {[...corte.movimientos].reverse().map((m) => (
          <li key={m.id} className="grid gap-1 py-4">
            <div className="flex items-center justify-between gap-3">
              <b className="text-xl">{dinero(m.monto_centavos)}</b>
              {m.revierte_id && <Chip>Reverso</Chip>}
            </div>
            <p className="break-words">{m.paciente_nombre}</p>
            <p className="break-words text-text-2">
              {FORMAS.find(([valor]) => valor === m.forma)?.[1]}{m.referencia && ` · ${m.referencia}`}
            </p>
            <p className="text-text-2">{m.recibido_por_nombre}, {hora(m.recibido_en)}</p>
            {m.motivo && <p className="break-words">{m.motivo}</p>}
          </li>
        ))}
      </ul>
    </Surface>
  )
}
