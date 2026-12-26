import type { Icon } from '@phosphor-icons/react'
import { cx } from './cx'

export type Vista = { id: string; label: string; icon: Icon }

type Props = { views: Vista[]; current: string; onSelect: (id: string) => void }

/** Marca y vistas. Escritorio: píldora segmentada arriba. Celular: barra inferior. */
export function NavBar({ views, current, onSelect }: Props) {
  return (
    <>
      <header className="sticky top-0 z-10 hidden items-center justify-between gap-6 border-b border-line bg-bg px-8 py-3 md:flex">
        <a href="#/" className="flex items-center gap-2 font-display text-xl">
          <span aria-hidden className="size-3.5 rounded-full bg-accent" />
          Quirox
        </a>
        <nav aria-label="Vistas" className="flex gap-1 rounded-full bg-surface p-1">
          {views.map(({ id, label, icon: Icono }) => (
            <button
              key={id}
              type="button"
              aria-current={id === current ? 'page' : undefined}
              onClick={() => onSelect(id)}
              className={cx(
                'transition-quirox flex h-10 cursor-pointer items-center gap-2 rounded-full px-5 font-semibold',
                id === current ? 'bg-accent text-accent-ink' : 'text-text-2 hover:text-text',
              )}
            >
              <Icono size={20} weight={id === current ? 'fill' : 'regular'} aria-hidden />
              {label}
            </button>
          ))}
        </nav>
      </header>
      <nav
        aria-label="Vistas"
        className="fixed inset-x-0 bottom-0 z-10 grid border-t border-line bg-bg pb-[env(safe-area-inset-bottom)] md:hidden"
        style={{ gridTemplateColumns: `repeat(${views.length}, minmax(0, 1fr))` }}
      >
        {views.map(({ id, label, icon: Icono }) => (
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
      </nav>
    </>
  )
}
