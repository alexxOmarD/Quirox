import type { ReactNode } from 'react'
import { cx } from './cx'

/** Una receta por tipo de pantalla (web/DESIGN.md). */
export type Receta = 'calendar' | 'detail' | 'flow' | 'list'

const recetas: Record<Receta, string> = {
  // El calendario ocupa el ancho; el panel lateral va a la derecha en escritorio.
  calendar: 'lg:grid-cols-[minmax(0,1fr)_22rem]',
  // Ficha: contenido principal y resumen fijo al lado.
  detail: 'lg:grid-cols-[minmax(0,1fr)_22rem]',
  // Flujo o formulario: una columna angosta, centrada.
  flow: 'mx-auto max-w-2xl',
  list: '',
}

type Props = { recipe: Receta; main: ReactNode; aside?: ReactNode }

export function PageLayout({ recipe, main, aside }: Props) {
  return (
    <div className={cx('grid gap-6', recetas[recipe])}>
      <div className="min-w-0">{main}</div>
      {aside && <aside className="min-w-0">{aside}</aside>}
    </div>
  )
}
