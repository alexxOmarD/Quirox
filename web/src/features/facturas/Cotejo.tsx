import { Chip, Stat, Surface } from '../../lib/ui'
import { dinero, type FacturaDetalle } from './datos'

/** Hero: la brecha entre la factura y el cargo es la cifra principal; los totales quedan secundarios. */
export function Cotejo({ factura }: { factura: FacturaDetalle }) {
  const cargo = factura.cargo_total_centavos
  const hayCargo = cargo !== null
  const diferenciaTotal = factura.diferencias.find((d) => d.campo === 'total')
  const diferenciaRfc = factura.diferencias.find((d) => d.campo === 'rfc_receptor')
  const conDiferencia = factura.diferencias.length > 0
  const brecha = diferenciaTotal && diferenciaTotal.campo === 'total' ? Math.abs(diferenciaTotal.cargo - diferenciaTotal.cfdi) : null

  return (
    <Surface size="md" raised className="py-8">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-display text-2xl text-text">Cotejo de la factura</h2>
        {!hayCargo && <Chip tone="neutral">Sin cargo para cotejar</Chip>}
        {hayCargo && conDiferencia && <Chip tone="warn">Con diferencia</Chip>}
        {hayCargo && !conDiferencia && <Chip tone="ok">Coincide</Chip>}
      </div>

      {brecha !== null && (
        <div className="mt-8">
          <p className="text-text-2">Diferencia</p>
          <p className="font-display text-5xl text-text">{dinero(brecha)}</p>
        </div>
      )}

      <div className={`mt-6 grid gap-6 sm:grid-cols-2 ${brecha === null ? '' : 'border-t border-line pt-6'}`}>
        <Stat className="flex-wrap" value={dinero(factura.total_centavos)} label="Total de la factura" size={brecha === null ? 'md' : 'sm'} />
        {cargo !== null && <Stat className="flex-wrap" value={dinero(cargo)} label="Total del cargo" size={brecha === null ? 'md' : 'sm'} />}
      </div>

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
          {factura.forma_pago && (
            <div className="flex flex-wrap gap-2">
              <dt>Forma de pago:</dt>
              <dd className="text-text">{factura.forma_pago}</dd>
            </div>
          )}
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
