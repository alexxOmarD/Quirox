import { Chip } from './Chip'
import type { Tamano, Tono } from './cx'

/** Estado de negocio de Quirox → tono. Un estado nuevo se agrega aquí, no en cada pantalla. */
const estados = {
  por_confirmar: { texto: 'Por confirmar', tono: 'warn' },
  confirmada: { texto: 'Confirmada', tono: 'ok' },
  cancelada: { texto: 'Cancelada', tono: 'bad' },
  por_revisar: { texto: 'Por revisar', tono: 'warn' },
  revisado: { texto: 'Revisado', tono: 'ok' },
  saldo_pendiente: { texto: 'Saldo pendiente', tono: 'warn' },
  pagado: { texto: 'Saldo $0', tono: 'ok' },
  firmada: { texto: 'Firmada', tono: 'ok' },
  borrador: { texto: 'Borrador', tono: 'neutral' },
} satisfies Record<string, { texto: string; tono: Tono }>

export type Estado = keyof typeof estados

export function DataBadge({ estado, size = 'sm' }: { estado: Estado; size?: Tamano }) {
  const { texto, tono } = estados[estado]
  return (
    <Chip tone={tono} size={size}>
      {texto}
    </Chip>
  )
}
