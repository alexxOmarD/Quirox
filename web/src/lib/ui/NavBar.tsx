import type { Icon } from '@phosphor-icons/react'
import { cx } from './cx'
import { MasVistas } from './MasVistas'

/** Dónde se ve sin abrir «Más»: en toda barra o solo en la de escritorio. Sin dato, va en «Más». */
export type Lugar = 'siempre' | 'escritorio'
export type Vista = { id: string; label: string; icon: Icon; lugar?: Lugar }

type Props = { views: Vista[]; current: string; onSelect: (id: string) => void }

/** Marca y vistas. Desde 1024 px: píldora segmentada arriba. Más angosto: barra inferior. */
export function NavBar({ views, current, onSelect }: Props) {
  const abajo = views.filter((v) => v.lugar === 'siempre')
  return (
    <>
      <header className="sticky top-0 z-10 hidden items-center justify-between gap-6 border-b border-line bg-bg px-8 py-3 lg:flex">
        <a href="#/" className="flex items-center gap-2 font-display text-xl">
          <span aria-hidden className="size-3.5 rounded-full bg-accent" />
          Quirox
        </a>
        <nav aria-label="Vistas" className="flex gap-1 rounded-full bg-surface p-1">
          {views
            .filter((v) => v.lugar)
            .map(({ id, label, icon: Icono }) => (
              <button
                key={id}
                type="button"
                aria-current={id === current ? 'page' : undefined}
                onClick={() => onSelect(id)}
                className={cx(
                  'transition-quirox flex h-11 cursor-pointer items-center gap-2 rounded-full px-4 font-semibold xl:px-5',
                  id === current ? 'bg-accent text-accent-ink' : 'text-text-2 hover:text-text',
                )}
              >
                <Icono size={20} weight={id === current ? 'fill' : 'regular'} className="hidden xl:block" aria-hidden />
                {label}
              </button>
            ))}
          <MasVistas views={views.filter((v) => !v.lugar)} current={current} onSelect={onSelect} abre="abajo" />
        </nav>
      </header>
      <nav
        aria-label="Vistas"
        className="fixed inset-x-0 bottom-0 z-10 grid auto-cols-fr grid-flow-col border-t border-line bg-bg pb-[env(safe-area-inset-bottom)] lg:hidden"
      >
        {abajo.map(({ id, label, icon: Icono }) => (
          <button
            key={id}
            type="button"
            aria-current={id === current ? 'page' : undefined}
            onClick={() => onSelect(id)}
            className={cx(
              'transition-quirox flex h-16 cursor-pointer flex-col items-center justify-center gap-1 text-xs font-semibold',
              id === current ? 'text-accent' : 'text-text-2',
            )}
          >
            <Icono size={24} weight={id === current ? 'fill' : 'regular'} aria-hidden />
            {label}
          </button>
        ))}
        <MasVistas views={views.filter((v) => v.lugar !== 'siempre')} current={current} onSelect={onSelect} abre="arriba" />
      </nav>
    </>
  )
}
