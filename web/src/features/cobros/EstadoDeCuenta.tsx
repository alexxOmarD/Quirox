import { useCallback, useEffect, useState } from 'react'
import { conectarTiempoReal } from '../../lib/realtime'
import { Button, Chip, DataBadge, PageHeader, PageLayout, SectionHeader, Stat, Surface } from '../../lib/ui'
import {
  aplicar, cuenta as pedirCuenta, dia, dinero, ErrorApi, FORMAS, repartir, revertirLinea, revertirPago, yo,
  type Cargo, type Cuenta, type Pago,
} from './datos'
import { useEnvio } from './envio'
import { FormularioCargo, FormularioPago } from './Formularios'
import { Revertir } from './piezas'

type Carga = { cuenta: Cuenta } | { error: string }
type Avisos = { alTerminar: () => void; alDudar: () => void }

export function EstadoDeCuenta({ paciente, alVolver }: { paciente: { id: string; nombre: string }; alVolver: () => void }) {
  const [carga, setCarga] = useState<Carga | null>(null)
  const [version, setVersion] = useState(0)
  const [panel, setPanel] = useState<'pago' | 'cargo' | null>(null)
  const [aviso, setAviso] = useState('')
  const [corrige, setCorrige] = useState(false)
  const [atrasada, setAtrasada] = useState(false)
  const recargar = useCallback(() => setVersion((v) => v + 1), [])

  useEffect(() => {
    const control = new AbortController()
    pedirCuenta(paciente.id, control.signal)
      .then((cuenta) => {
        setCarga({ cuenta })
        setAtrasada(false)
      })
      .catch((falla: unknown) => {
        if (control.signal.aborted) return
        const sinPermiso = falla instanceof ErrorApi && falla.estado === 403
        const error = sinPermiso ? 'Tu rol no permite ver cobros.' : 'No se pudo cargar la cuenta. Revisa tu conexión.'
        setAtrasada(true)
        // Con una cuenta ya en pantalla, un fallo de red no la borra ni cierra el formulario abierto.
        setCarga((previa) => (previa && 'cuenta' in previa && !sinPermiso ? previa : { error }))
      })
    return () => control.abort()
  }, [paciente.id, version])

  useEffect(() => {
    const control = new AbortController()
    yo(control.signal).then((u) => setCorrige(u.rol === 'asistente')).catch(() => {})
    return () => control.abort()
  }, [])

  useEffect(
    () =>
      conectarTiempoReal({
        onEvento: (evento) => {
          if (evento.tipo === 'pago.registrado' && evento.paciente_id === paciente.id) recargar()
        },
      }),
    [paciente.id, recargar],
  )

  const terminar = (texto: string) => () => {
    setPanel(null)
    setAviso(texto)
    recargar()
  }
  const abrir = (cual: 'pago' | 'cargo') => {
    setAviso('')
    setPanel(cual)
  }

  const encabezado = (
    <PageHeader
      title={paciente.nombre}
      subtitle="Estado de cuenta"
      actions={<Button variant="secondary" onClick={alVolver}>Cambiar paciente</Button>}
    />
  )
  if (!carga || 'error' in carga) {
    return (
      <>
        {encabezado}
        <Surface role={carga ? 'alert' : undefined} aria-busy={!carga}>
          <p className={carga ? 'mb-4 font-semibold' : 'text-text-2'}>{carga ? carga.error : 'Cargando la cuenta…'}</p>
          {carga && <Button variant="secondary" onClick={recargar}>Reintentar</Button>}
        </Surface>
      </>
    )
  }

  const { cuenta } = carga
  const formulario = { cuenta, alDudar: recargar, alCancelar: () => { setPanel(null); recargar() } }
  return (
    <>
      {encabezado}
      <PageLayout
        recipe="detail"
        main={
          <div className="grid gap-6">
            <Resumen cuenta={cuenta} ocupado={panel !== null} alAbrir={abrir} />
            {atrasada && (
              <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-surface p-4">
                <p className="font-semibold"><Chip tone="warn">Sin actualizar</Chip> No se pudo actualizar la cuenta. Puede faltar un movimiento reciente.</p>
                <Button size="sm" variant="secondary" onClick={recargar}>Reintentar</Button>
              </div>
            )}
            {aviso && <p role="status" className="rounded-lg bg-surface p-4 font-semibold"><Chip tone="ok">Listo</Chip> {aviso}</p>}
            {panel === 'pago' && <FormularioPago {...formulario} alTerminar={terminar('Pago registrado.')} />}
            {panel === 'cargo' && <FormularioCargo {...formulario} alTerminar={terminar('Cargo guardado.')} />}
            <Cargos cargos={cuenta.cargos} corrige={corrige} alTerminar={terminar('Concepto revertido.')} alDudar={recargar} />
          </div>
        }
        aside={<Pagos cuenta={cuenta} corrige={corrige} terminar={terminar} alDudar={recargar} />}
      />
    </>
  )
}

function Resumen({ cuenta, ocupado, alAbrir }: { cuenta: Cuenta; ocupado: boolean; alAbrir: (cual: 'pago' | 'cargo') => void }) {
  // En celular, un saldo de millones no cabe al tamaño de protagonista.
  const saldo = dinero(cuenta.saldo_centavos)
  const seguro = cuenta.por_responsable.find((s) => s.responsable === 'aseguradora')?.saldo_centavos ?? 0
  const favor = cuenta.a_favor.filter((f) => f.saldo_centavos > 0)
  const sinOrigen = cuenta.origenes.length === 0
  return (
    <Surface raised>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Stat value={saldo} label="por cobrar" className={`min-w-0 flex-wrap gap-y-0 ${saldo.length > 10 ? '[&>b]:text-3xl md:[&>b]:text-hero' : '[&>b]:text-hero'}`} />
        {cuenta.cargos.length > 0 && <DataBadge estado={cuenta.saldo_centavos > 0 ? 'saldo_pendiente' : 'pagado'} />}
      </div>
      {seguro > 0 && (
        <p className="mt-2 text-text-2">
          {dinero(cuenta.saldo_centavos - seguro)} del paciente y {dinero(seguro)} de la aseguradora
        </p>
      )}
      {favor.map((f) => (
        <p key={f.pagador} className="mt-2 text-text-2">
          <b className="text-text">{dinero(f.saldo_centavos)}</b> a favor {f.pagador === 'paciente' ? 'del paciente' : 'de la aseguradora'}
        </p>
      ))}
      {!ocupado && (
        <div className="mt-6 flex flex-wrap gap-3">
          <Button onClick={() => alAbrir('pago')}>Registrar pago</Button>
          <Button variant="secondary" disabled={sinOrigen} onClick={() => alAbrir('cargo')}>Nuevo cargo</Button>
        </div>
      )}
      {sinOrigen && <p className="mt-3 text-text-2">Para hacer un cargo, el paciente necesita una consulta o una cirugía registrada.</p>}
    </Surface>
  )
}

function Cargos({ cargos, corrige, ...avisos }: { cargos: Cargo[]; corrige: boolean } & Avisos) {
  if (cargos.length === 0) {
    return (
      <Surface>
        <p className="font-semibold">Aún no hay cargos.</p>
        <p className="mt-1 text-text-2">Un pago hecho antes del primer cargo queda como anticipo y se descuenta solo.</p>
      </Surface>
    )
  }
  return cargos.map((cargo) => (
    <Surface key={cargo.id}>
      <SectionHeader
        title={cargo.origen_titulo}
        size="sm"
        action={<DataBadge estado={cargo.saldo_centavos > 0 ? 'saldo_pendiente' : 'pagado'} />}
      />
      <p className="text-text-2">
        {dia(cargo.origen_fecha)} · Total {dinero(cargo.total_centavos)} · Faltan {dinero(cargo.saldo_centavos)}
      </p>
      <ul className="mt-2 divide-y divide-line">
        {cargo.lineas.filter((x) => !x.revierte_id).map((x, i) => {
          const reverso = cargo.lineas.find((r) => r.revierte_id === x.id)
          return (
            <li key={x.id} className="flex flex-wrap items-start justify-between gap-3 py-4">
              <span className="w-6 pt-1 font-display text-xs text-accent">{String(i + 1).padStart(2, '0')}</span>
              <div className="min-w-0 grow basis-[calc(100%-3rem)] md:basis-0">
                <p className={reverso ? 'text-text-2 line-through' : 'font-semibold'}>{x.concepto}</p>
                <p className="text-text-2">
                  {x.cantidad > 1 && `${x.cantidad} × ${dinero(x.precio_centavos)} · `}
                  {x.responsable === 'paciente' ? 'Lo paga el paciente' : 'Lo paga la aseguradora'} · {x.registrada_por}, {dia(x.creada_en)}
                </p>
                {reverso && <p>Revertido por {reverso.registrada_por}: {reverso.motivo}</p>}
              </div>
              <div className="ml-9 md:ml-0 md:text-right">
                <p className={reverso ? 'text-text-2 line-through' : 'font-semibold'}>{dinero(x.cantidad * x.precio_centavos)}</p>
                {!reverso && <p className="text-text-2">{x.saldo_centavos > 0 ? `Faltan ${dinero(x.saldo_centavos)}` : 'Pagado'}</p>}
              </div>
              {corrige && x.vigente && x.saldo_centavos === x.cantidad * x.precio_centavos && (
                <Revertir que={x.concepto} accion={(motivo) => revertirLinea(x.id, motivo)} {...avisos} />
              )}
            </li>
          )
        })}
      </ul>
    </Surface>
  ))
}

type PropsPagos = { cuenta: Cuenta; corrige: boolean; terminar: (texto: string) => () => void; alDudar: () => void }

function Pagos({ cuenta, corrige, terminar, alDudar }: PropsPagos) {
  const pagos = cuenta.pagos.filter((p) => !p.revierte_id)
  return (
    <Surface>
      <SectionHeader title="Pagos" size="sm" />
      {pagos.length === 0 && <p className="text-text-2">Aún no hay pagos.</p>}
      <ul className="divide-y divide-line">
        {pagos.map((p) => {
          const reverso = cuenta.pagos.find((r) => r.revierte_id === p.id)
          return (
            <li key={p.id} className="grid gap-1 py-4">
              <div className="flex items-center justify-between gap-3">
                <b className={reverso ? 'text-text-2 line-through' : 'text-xl'}>{dinero(p.monto_centavos)}</b>
                {reverso ? <Chip>Revertido</Chip> : p.sin_aplicar_centavos > 0 && <Chip>{dinero(p.sin_aplicar_centavos)} a favor</Chip>}
              </div>
              <p className="break-words text-text-2">
                {FORMAS.find(([valor]) => valor === p.forma)?.[1]}
                {p.pagador === 'aseguradora' && ' de la aseguradora'}
                {p.referencia && ` · ${p.referencia}`}
              </p>
              <p className="text-text-2">{p.recibido_por_nombre}, {dia(p.recibido_en)}</p>
              {reverso && <p>Revertido por {reverso.recibido_por_nombre}: {reverso.motivo}</p>}
              {p.vigente && (
                <div className="flex flex-wrap gap-2">
                  <Aplicar pago={p} cargos={cuenta.cargos} alTerminar={terminar('Saldo a favor aplicado.')} alDudar={alDudar} />
                  {corrige && (
                    <Revertir
                      que={`pago de ${dinero(p.monto_centavos)}`}
                      accion={(motivo, llave) => revertirPago(p.id, motivo, llave)}
                      alTerminar={terminar('Pago revertido.')} alDudar={alDudar}
                    />
                  )}
                </div>
              )}
            </li>
          )
        })}
      </ul>
    </Surface>
  )
}

function Aplicar({ pago, cargos, ...avisos }: { pago: Pago; cargos: Cargo[] } & Avisos) {
  const destinos = repartir(pago, cargos)
  const { enviar, enviando, error } = useEnvio(avisos.alTerminar, avisos.alDudar)
  if (destinos.length === 0) return null
  return (
    <>
      <Button size="sm" variant="secondary" disabled={enviando} onClick={() => void enviar((llave) => aplicar(pago.id, destinos, llave))}>
        Aplicar a lo pendiente
      </Button>
      {error && <p role="alert" className="font-semibold"><Chip tone="bad">Error</Chip> {error}</p>}
    </>
  )
}
