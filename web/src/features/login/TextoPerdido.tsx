import { olvidarTextoPerdido, useTextoPerdido } from '../../lib/sesion'
import { Button } from '../../lib/ui'

/** Lo puede leer otra persona: no dice de quién era ni de qué paciente. */
export function TextoPerdido() {
  if (!useTextoPerdido()) return null
  return (
    <div role="alert" className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-lg bg-surface p-4">
      <p className="font-semibold">Quedó texto sin guardar de la sesión anterior y ya no se puede recuperar.</p>
      <Button size="sm" variant="secondary" onClick={olvidarTextoPerdido}>Entendido</Button>
    </div>
  )
}
