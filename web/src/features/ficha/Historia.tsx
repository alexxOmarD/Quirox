import { useCallback, useEffect, useState } from 'react'
import { conectarTiempoReal } from '../../lib/realtime'
import { Button, Chip, DataBadge, PageHeader, PageLayout, SectionHeader, Stat, Surface } from '../../lib/ui'
import { dinero, ErrorApi } from '../cobros/datos'
import { DescargaHistorial } from '../historial/DescargaHistorial'
import { autoria, cuando, insigniaDe, leToca, nacio, pedirFicha, type Evento, type Ficha } from './datos'

type Carga = { ficha: Ficha; leida: number } | { error: string }
// Un cambio suele avisar varias veces (la cirugía y sus pendientes): se pide una sola vez.
const JUNTAR_MS = 250

const mensajes: Record<number, string> = {
  403: 'Tu rol no permite ver esta ficha.',
  404: 'No encontramos a este paciente.',
  422: 'No encontramos a este paciente.',
}

export function Historia({ id, alCambiar }: { id: string; alCambiar: () => void }) {
  const [carga, setCarga] = useState<Carga | null>(null)
  const [atrasada, setAtrasada] = useState(false)
  const [version, setVersion] = useState(0)
  const recargar = useCallback(() => setVersion((v) => v + 1), [])

  useEffect(() => {
    const control = new AbortController()
    pedirFicha(id, control.signal)
      .then((ficha) => {
        setCarga({ ficha, leida: Date.now() })
        setAtrasada(false)
      })
      .catch((falla: unknown) => {
        if (control.signal.aborted) return
        const motivo = falla instanceof ErrorApi ? mensajes[falla.estado] : undefined
        setAtrasada(true)
        // Un fallo de red no borra la ficha que ya se está leyendo; perder el permiso, sí.
        setCarga((previa) => (previa && 'ficha' in previa && !motivo ? previa : { error: motivo ?? 'No se pudo cargar la ficha. Revisa tu conexión.' }))
      })
    return () => control.abort()
  }, [id, version])

  useEffect(() => {
    let espera: ReturnType<typeof setTimeout> | undefined
    const pronto = () => {
      clearTimeout(espera)
      espera = setTimeout(recargar, JUNTAR_MS)
    }
    const alVolver = () => {
      if (document.visibilityState === 'visible') pronto()
    }
    const desconectar = conectarTiempoReal({ onEvento: (e) => { if (leToca(e, id)) pronto() } })
    // Firmar una nota o emitir una receta todavía no avisa: al volver a la pestaña se pone al día.
    document.addEventListener('visibilitychange', alVolver)
    return () => {
      clearTimeout(espera)
      desconectar()
      document.removeEventListener('visibilitychange', alVolver)
    }
  }, [id, recargar])

  const otro = <Button variant="secondary" onClick={alCambiar}>Cambiar paciente</Button>
  if (!carga || 'error' in carga) {
    return (
      <>
        <PageHeader title="Ficha del paciente" actions={otro} />
        <Surface role={carga ? 'alert' : undefined} aria-busy={!carga}>
          <p className={carga ? 'mb-4 font-semibold' : 'text-text-2'}>{carga ? carga.error : 'Cargando la ficha…'}</p>
          {carga && <Button variant="secondary" onClick={recargar}>Reintentar</Button>}
        </Surface>
      </>
    )
  }

  const { ficha, leida } = carga
  const { paciente, eventos } = ficha
  // Solo una cita o una cirugía pueden estar por venir: con el reloj del aparato atrasado, un pago
  // recién hecho parecería futuro.
  const porVenir = (e: Evento) => (e.tipo === 'cita' || e.tipo === 'cirugia') && Date.parse(e.fecha) > leida
  const pasados = eventos.filter((e) => !porVenir(e))
  const proximos = eventos.filter(porVenir)
  return (
    <>
      <PageHeader title={paciente.nombre} subtitle={paciente.telefono ?? 'Sin teléfono'} actions={otro} />
      <PageLayout
        recipe="detail"
        main={
          <div className="grid gap-6">
            {atrasada && (
              <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-lg bg-surface p-4">
                <p className="font-semibold"><Chip tone="warn">Sin actualizar</Chip> No se pudo actualizar la ficha. Puede faltar algo reciente.</p>
                <Button size="sm" variant="secondary" onClick={recargar}>Reintentar</Button>
              </div>
            )}
            <Alergias lista={paciente.alergias} />
            <DescargaHistorial pacienteId={id} nombre={paciente.nombre} />
            <Linea titulo="Historia" eventos={pasados} desde={1} />
            {proximos.length > 0 && <Linea titulo="Lo que sigue" eventos={proximos} desde={pasados.length + 1} />}
          </div>
        }
        aside={<Resumen ficha={ficha} />}
      />
    </>
  )
}

/** Antes que la historia: en el celular el resumen queda hasta abajo y una alergia no puede esperar. */
function Alergias({ lista }: { lista: string[] }) {
  return (
    <Surface className="flex flex-wrap items-center gap-2">
      <h2 className="mr-2 text-xl">Alergias</h2>
      {lista.map((a) => <Chip key={a} tone="warn" size="md" className="h-auto min-h-8 max-w-full py-1 break-words whitespace-normal">{a}</Chip>)}
      {/* Vacío no es «no tiene»: solo que nadie las ha capturado. */}
      {lista.length === 0 && <p className="text-text-2">Sin alergias registradas</p>}
    </Surface>
  )
}

function Linea({ titulo, eventos, desde }: { titulo: string; eventos: Evento[]; desde: number }) {
  return (
    <Surface>
      <SectionHeader title={titulo} />
      {eventos.length === 0 && <p className="text-text-2">Aún no hay nada en la historia de este paciente.</p>}
      <ol start={desde} className="divide-y divide-line">
        {eventos.map((e, i) => <Renglon key={`${e.tipo}-${e.id}`} evento={e} numero={desde + i} />)}
      </ol>
    </Surface>
  )
}

function Renglon({ evento: e, numero }: { evento: Evento; numero: number }) {
  const insignia = insigniaDe(e)
  const { dia, hora } = cuando(e)
  return (
    <li className="grid grid-cols-[2rem_minmax(0,1fr)] gap-x-3 gap-y-2 py-4 md:grid-cols-[2rem_6rem_minmax(0,1fr)_auto]">
      <span className="pt-1 font-display text-xs text-accent">{String(numero).padStart(2, '0')}</span>
      <time dateTime={e.fecha} className="text-text-2">
        {dia}{hora && <span className="md:block"><span className="md:hidden">, </span>{hora}</span>}
      </time>
      <div className="col-start-2 min-w-0 md:col-start-3">
        <p className="font-display text-xl break-words">{e.titulo}</p>
        {e.detalle && <p className="break-words text-text-2">{e.detalle}</p>}
        <p className="text-sm break-words text-text-2">{autoria(e)}</p>
      </div>
      {(insignia || e.monto_centavos !== null) && (
        <div className="col-start-2 flex flex-wrap items-center gap-3 md:col-start-4 md:flex-col md:items-end md:gap-1">
          {e.monto_centavos !== null && <b className="font-display text-xl">{dinero(e.monto_centavos)}</b>}
          {insignia && ('estado' in insignia ? <DataBadge estado={insignia.estado} /> : <Chip tone={insignia.tono}>{insignia.texto}</Chip>)}
        </div>
      )}
    </li>
  )
}

function Resumen({ ficha: { paciente, saldo, eventos } }: { ficha: Ficha }) {
  const seguro = saldo.aseguradora_centavos
  const cobrado = eventos.some((e) => e.tipo === 'cargo')
  return (
    <div className="flex flex-col gap-4">
      <Surface>
        <SectionHeader title="Cobro" size="sm" action={cobrado && <DataBadge estado={saldo.total_centavos > 0 ? 'saldo_pendiente' : 'pagado'} />} />
        <Stat value={dinero(saldo.total_centavos)} label="por cobrar" size="sm" className="flex-wrap gap-y-0" />
        {seguro > 0 && (
          <p className="mt-2 text-text-2">
            {dinero(saldo.total_centavos - seguro)} del paciente y {dinero(seguro)} de la aseguradora
          </p>
        )}
        {saldo.a_favor_centavos > 0 && (
          <p className="mt-2 text-text-2"><b className="text-text">{dinero(saldo.a_favor_centavos)}</b> a favor, sin aplicar</p>
        )}
      </Surface>
      <Surface>
        <SectionHeader title="Datos" size="sm" />
        <dl className="grid gap-3">
          <Dato nombre="Nacimiento" valor={paciente.nacimiento && nacio(paciente.nacimiento)} />
          <Dato nombre="Seguro" valor={paciente.aseguradoras.join(', ')} />
          <Dato nombre="Antecedentes" valor={paciente.antecedentes} />
        </dl>
      </Surface>
    </div>
  )
}

function Dato({ nombre, valor }: { nombre: string; valor: string | null }) {
  return (
    <div>
      <dt className="text-sm text-text-2">{nombre}</dt>
      <dd className="break-words whitespace-pre-line">{valor || 'Sin registrar'}</dd>
    </div>
  )
}
