import { Chip, Stat, Surface } from '../../lib/ui'
import { dinero, type FacturaDetalle } from './datos'

/** Hero: la factura frente al cargo. La brecha en pesos se ve de un vistazo; el detalle queda plegado. */
export function Cotejo({ factura }: { factura: FacturaDetalle }) {
  const cargo = factura.cargo_total_centavos
  const hayCargo = cargo !== null
  const diferenciaTotal = factura.diferencias.find((d) => d.campo === 'total')
  const diferenciaRfc = factura.diferencias.find((d) => d.campo === 'rfc_receptor')
  const conDiferencia = factura.diferencias.length > 0

  return (
    <Surface size="md" raised>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-display text-2xl text-text">Cotejo de la factura</h2>
        {!hayCargo && <Chip tone="neutral">Sin cargo para cotejar</Chip>}
        {hayCargo && conDiferencia && <Chip tone="warn">Con diferencia</Chip>}
        {hayCargo && !conDiferencia && <Chip tone="ok">Coincide</Chip>}
      </div>

      <div className="mt-6 grid gap-6 sm:grid-cols-2">
        <Stat value={dinero(factura.total_centavos)} label="Total de la factura" size="md" />
        {cargo !== null && <Stat value={dinero(cargo)} label="Total del cargo" size="md" />}
      </div>

      {diferenciaTotal && diferenciaTotal.campo === 'total' && (
        <p className="mt-6 text-text">
          Diferencia de{' '}
          <b className="font-display">{dinero(Math.abs(diferenciaTotal.cargo - diferenciaTotal.cfdi))}</b>{' '}
          entre la factura y el cargo.
        </p>
      )}
      {diferenciaRfc && diferenciaRfc.campo === 'rfc_receptor' && (
        <p className="mt-6 text-text">
          El RFC de la factura ({diferenciaRfc.cfdi}) no es el del perfil fiscal del paciente ({diferenciaRfc.perfil}).
        </p>
      )}

      <details className="mt-6 border-t border-line pt-6 text-sm text-text-2">
        <summary className="cursor-pointer text-text">Datos del CFDI</summary>
        <dl className="mt-4 grid gap-2">
          <div className="flex flex-wrap gap-2">
            <dt>Folio fiscal:</dt>
            <dd className="break-all font-mono text-text">{factura.uuid_fiscal}</dd>
          </div>
          <div className="flex flex-wrap gap-2">
            <dt>RFC receptor:</dt>
            <dd className="text-text">{factura.rfc_receptor}</dd>
          </div>
          {factura.uso_cfdi && (
            <div className="flex flex-wrap gap-2">
              <dt>Uso del CFDI:</dt>
              <dd className="text-text">{factura.uso_cfdi}</dd>
            </div>
          )}
        </dl>
        <p className="mt-4">Validación en el SAT: no verificada. Queda fuera de esta versión.</p>
      </details>
    </Surface>
  )
}
