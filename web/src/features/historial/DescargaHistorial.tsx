import { DownloadSimple } from '@phosphor-icons/react'
import { Surface } from '../../lib/ui'
import { urlDelHistorial } from './datos'

type Props = { pacienteId: string; nombre: string }

/** Botón de descarga del historial clínico: notas firmadas con sus adendas, recetas y cirugías. */
export function DescargaHistorial({ pacienteId, nombre }: Props) {
  return (
    <Surface>
      <div className="grid gap-4 sm:flex sm:items-center sm:justify-between">
        <div className="grid gap-1">
          <h2 className="font-display text-xl font-bold">Historial clínico</h2>
          <p className="text-text-2">Notas firmadas con sus adendas, recetas y cirugías, en orden de fecha. Cada hoja lleva el nombre del paciente y el folio.</p>
        </div>
        <a
          href={urlDelHistorial(pacienteId)}
          download
          aria-label={`Descargar historial clínico de ${nombre} en PDF`}
          className="transition-quirox inline-flex min-h-12 shrink-0 items-center justify-center gap-2 rounded-full bg-accent px-6 font-semibold text-accent-ink hover:opacity-90 focus-visible:outline-2 focus-visible:outline-accent"
        >
          <DownloadSimple size={20} aria-hidden /> Descargar historial
        </a>
      </div>
    </Surface>
  )
}
