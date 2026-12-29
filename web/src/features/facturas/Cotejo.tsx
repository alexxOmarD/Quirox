import { Chip, Stat, Surface } from '../../lib/ui'
import { dinero, type FacturaDetalle } from './datos'

/** Hero: la factura frente al cargo. Cada diferencia se dice con sus dos cifras. */
export function Cotejo({ factura }: { factura: FacturaDetalle }) {
  const hayCargo = factura.cargo_total_centavos !== null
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
        <Stat value={dinero(factura.total_centavos)} label="Total de la factura" size="sm" />
        {factura.cargo_total_centavos !== null && (
          <Stat value={dinero(factura.cargo_total_centavos)} label="Total del cargo" size="sm" />
        )}
      </div>

      {factura.diferencias.length > 0 && (
        <ul className="mt-6 grid gap-3 border-t border-line pt-6">
          {factura.diferencias.map((d) =>
            d.campo === 'total' ? (
              <li key="total" className="text-text">
                El total de la factura es {dinero(d.cfdi)} y el del cargo es {dinero(d.cargo)}.
              </li>
            ) : (
              <li key="rfc" className="text-text">
                El RFC de la factura ({d.cfdi}) no es el del perfil fiscal del paciente ({d.perfil}).
              </li>
            ),
          )}
        </ul>
      )}

      <dl className="mt-6 grid gap-2 border-t border-line pt-6 text-sm text-text-2">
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
      <p className="mt-6 text-sm text-text-2">
        Validación en el SAT: no verificada. Queda fuera de esta versión.
      </p>
    </Surface>
  )
}
