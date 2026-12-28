import { useState } from 'react'
import { Button } from '../../lib/ui'
import {
  centavos, cobrar, dia, dinero, FORMAS, pagar, PAGADORES,
  type Cuenta, type Forma, type LineaNueva, type Pagador,
} from './datos'
import { useEnvio } from './envio'
import { Campo, entrada, Panel } from './piezas'

type Props = { cuenta: Cuenta; alTerminar: () => void; alDudar: () => void; alCancelar: () => void }

const MONTO_POCO_CLARO = 'Escribe el monto en pesos, por ejemplo 1500 o 1,500.50.'

export function FormularioPago({ cuenta, alTerminar, alDudar, alCancelar }: Props) {
  const [monto, setMonto] = useState('')
  const [pagador, setPagador] = useState<Pagador>('paciente')
  const [forma, setForma] = useState<Forma>('efectivo')
  const [referencia, setReferencia] = useState('')
  const [lineaId, setLineaId] = useState('')
  const { enviar, enviando, error, setError } = useEnvio(alTerminar, alDudar)

  const pendientes = cuenta.cargos.flatMap((cargo) =>
    cargo.lineas
      .filter((x) => x.saldo_centavos > 0 && x.responsable === pagador)
      .map((x) => ({ ...x, origen: `${cargo.origen_titulo}, ${dia(cargo.origen_fecha)}` })),
  )

  function guardar() {
    const cantidad = centavos(monto)
    if (!cantidad) return setError(MONTO_POCO_CLARO)
    const linea = pendientes.find((x) => x.id === lineaId)
    // Lo que sobre del concepto elegido queda como saldo a favor.
    const aplicaciones = linea
      ? [{ linea_id: linea.id, monto_centavos: Math.min(cantidad, linea.saldo_centavos) }]
      : []
    void enviar((llave) =>
      pagar(
        {
          paciente_id: cuenta.paciente.id, pagador, forma, monto_centavos: cantidad,
          referencia: referencia.trim() || null, aplicaciones,
        },
        llave,
      ),
    )
  }

  return (
    <Panel titulo="Registrar pago" boton="Registrar pago" enviando={enviando} error={error} alEnviar={guardar} alCancelar={alCancelar}>
      <Campo etiqueta="Monto en pesos">
        <input
          className={entrada} value={monto} onChange={(e) => setMonto(e.target.value)}
          inputMode="decimal" placeholder="0.00" maxLength={20} required autoFocus
        />
      </Campo>
      <div className="grid gap-4 md:grid-cols-2">
        <Campo etiqueta="Quién paga">
          <select
            className={entrada} value={pagador}
            onChange={(e) => { setPagador(e.target.value as Pagador); setLineaId('') }}
          >
            {PAGADORES.map(([valor, texto]) => <option key={valor} value={valor}>{texto}</option>)}
          </select>
        </Campo>
        <Campo etiqueta="Forma de pago">
          <select className={entrada} value={forma} onChange={(e) => setForma(e.target.value as Forma)}>
            {FORMAS.map(([valor, texto]) => <option key={valor} value={valor}>{texto}</option>)}
          </select>
        </Campo>
      </div>
      <Campo etiqueta={forma === 'efectivo' ? 'Referencia (opcional)' : 'Referencia'}>
        <input
          className={entrada} value={referencia} onChange={(e) => setReferencia(e.target.value)}
          maxLength={100} required={forma !== 'efectivo'}
        />
      </Campo>
      <Campo etiqueta="Se aplica a">
        <select className={entrada} value={lineaId} onChange={(e) => setLineaId(e.target.value)}>
          <option value="">Lo más antiguo primero</option>
          {pendientes.map((x) => (
            <option key={x.id} value={x.id}>{x.concepto} · faltan {dinero(x.saldo_centavos)} · {x.origen}</option>
          ))}
        </select>
      </Campo>
    </Panel>
  )
}

type Renglon = { id: number; concepto: string; cantidad: string; precio: string; responsable: Pagador }

const renglon = (id: number): Renglon => ({ id, concepto: '', cantidad: '1', precio: '', responsable: 'paciente' })

function leer(r: Renglon): LineaNueva | null {
  const precio = centavos(r.precio)
  if (precio === null || !/^\d{1,4}$/.test(r.cantidad) || Number(r.cantidad) < 1) return null
  return {
    concepto: r.concepto.trim(), cantidad: Number(r.cantidad), precio_centavos: precio, responsable: r.responsable,
  }
}

export function FormularioCargo({ cuenta, alTerminar, alDudar, alCancelar }: Props) {
  const [origenId, setOrigenId] = useState(cuenta.origenes.find((o) => !o.cobrado)?.id ?? '')
  const [renglones, setRenglones] = useState([renglon(0)])
  const { enviar, enviando, error, setError } = useEnvio(alTerminar, alDudar)
  const lineas = renglones.map(leer)
  const total = lineas.reduce((suma, x) => suma + (x ? x.cantidad * x.precio_centavos : 0), 0)

  const cambiar = (id: number, cambio: Partial<Renglon>) =>
    setRenglones((todos) => todos.map((r) => (r.id === id ? { ...r, ...cambio } : r)))

  function guardar() {
    const origen = cuenta.origenes.find((o) => o.id === origenId)
    if (!origen) return setError('Elige la consulta o cirugía que se cobra.')
    const listas = lineas.filter((x) => x !== null)
    if (listas.length !== lineas.length) return setError(MONTO_POCO_CLARO)
    void enviar((llave) => cobrar(cuenta.paciente.id, origen, listas, llave))
  }

  return (
    <Panel titulo="Nuevo cargo" boton="Guardar cargo" enviando={enviando} error={error} alEnviar={guardar} alCancelar={alCancelar}>
      <Campo etiqueta="Consulta o cirugía">
        <select className={entrada} value={origenId} onChange={(e) => setOrigenId(e.target.value)} required>
          <option value="">Elige una</option>
          {cuenta.origenes.map((o) => (
            <option key={o.id} value={o.id}>{o.titulo} · {dia(o.fecha)}{o.cobrado ? ' · ya tiene cargo' : ''}</option>
          ))}
        </select>
      </Campo>
      <ol className="divide-y divide-line">
        {renglones.map((r, i) => (
          <li key={r.id} className="grid gap-4 py-4 md:grid-cols-6">
            <div className="md:col-span-6">
              <Campo etiqueta={renglones.length > 1 ? `Concepto ${i + 1}` : 'Concepto'}>
                <input
                  className={entrada} value={r.concepto} required pattern=".*\S.*" maxLength={200}
                  onChange={(e) => cambiar(r.id, { concepto: e.target.value })}
                />
              </Campo>
            </div>
            <div className="md:col-span-1">
              <Campo etiqueta="Cantidad">
                <input
                  className={entrada} value={r.cantidad} inputMode="numeric" required maxLength={4}
                  onChange={(e) => cambiar(r.id, { cantidad: e.target.value })}
                />
              </Campo>
            </div>
            <div className="md:col-span-2">
              <Campo etiqueta="Precio en pesos">
                <input
                  className={entrada} value={r.precio} inputMode="decimal" placeholder="0.00" required maxLength={20}
                  onChange={(e) => cambiar(r.id, { precio: e.target.value })}
                />
              </Campo>
            </div>
            <div className="md:col-span-3">
              <Campo etiqueta="Lo paga">
                <select
                  className={entrada} value={r.responsable}
                  onChange={(e) => cambiar(r.id, { responsable: e.target.value as Pagador })}
                >
                  {PAGADORES.map(([valor, texto]) => <option key={valor} value={valor}>{texto}</option>)}
                </select>
              </Campo>
            </div>
            {renglones.length > 1 && (
              <div className="md:col-span-6">
                <Button
                  variant="ghost" size="sm" aria-label={`Quitar concepto ${i + 1}`}
                  onClick={() => setRenglones((todos) => todos.filter((x) => x.id !== r.id))}
                >
                  Quitar
                </Button>
              </div>
            )}
          </li>
        ))}
      </ol>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Button
          variant="secondary" size="sm" disabled={renglones.length >= 100}
          onClick={() => setRenglones((todos) => [...todos, renglon(Math.max(...todos.map((x) => x.id)) + 1)])}
        >
          Agregar concepto
        </Button>
        <p>Total <b className="text-xl">{dinero(total)}</b></p>
      </div>
    </Panel>
  )
}
