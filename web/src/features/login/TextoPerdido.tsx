import { olvidarTextoPerdido, useTextoPerdido } from '../../lib/sesion'
import { Button } from '../../lib/ui'

/** Lo puede leer otra persona: no dice de quién era ni de qué paciente. `alQuitar` recibe el foco del botón. */
export function TextoPerdido({ alQuitar }: { alQuitar: () => void }) {
  if (!useTextoPerdido()) return null
  return (
    <div role="alert" className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-lg bg-surface p-4">
      <p id="texto-perdido" className="font-semibold">Quedó algo sin guardar de la sesión anterior y ya no se puede recuperar.</p>
      <Button
        size="sm" variant="secondary"
        onClick={() => {
          olvidarTextoPerdido()
          alQuitar()
        }}
      >
        Entendido
      </Button>
    </div>
  )
}
