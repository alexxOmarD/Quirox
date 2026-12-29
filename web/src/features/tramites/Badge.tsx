import { Chip } from '../../lib/ui/Chip'
import type { Tamano, Tono } from '../../lib/ui/cx'

/** Estados de un trámite de aseguradora (spec 003). Vive aquí: DataBadge es de QRX-008. */
const estados = {
  borrador: { texto: 'Borrador', tono: 'neutral' },
  documentos_pendientes: { texto: 'Documentos pendientes', tono: 'warn' },
  enviado: { texto: 'Enviado', tono: 'neutral' },
  en_revision: { texto: 'En revisión', tono: 'neutral' },
  autorizado: { texto: 'Autorizado', tono: 'ok' },
  rechazado: { texto: 'Rechazado', tono: 'bad' },
  pagado: { texto: 'Pagado por aseguradora', tono: 'ok' },
  cerrado: { texto: 'Cerrado', tono: 'neutral' },
} satisfies Record<string, { texto: string; tono: Tono }>

export type EstadoTramite = keyof typeof estados

export function DataBadgeTramite({ estado, size = 'sm' }: { estado: EstadoTramite; size?: Tamano }) {
  const { texto, tono } = estados[estado]
  return (
    <Chip tone={tono} size={size}>
      {texto}
    </Chip>
  )
}
