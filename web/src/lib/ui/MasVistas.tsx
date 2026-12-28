import { DotsThree } from '@phosphor-icons/react'
import { useEffect, useId, useRef, useState } from 'react'
import { cx } from './cx'
import type { Vista } from './NavBar'

type Props = {
  views: Vista[]
  current: string
  onSelect: (id: string) => void
  /** Hacia dónde se abre: abajo en la barra de escritorio, arriba en la del celular. */
  abre: 'abajo' | 'arriba'
}

/** Botón «Más» con las vistas que no caben en la barra. Se cierra con Escape, al tocar fuera o al salir con Tab. */
export function MasVistas({ views, current, onSelect, abre }: Props) {
  const [abierto, setAbierto] = useState(false)
  const caja = useRef<HTMLDivElement>(null)
  const boton = useRef<HTMLButtonElement>(null)
  const panel = useId()
  const activa = views.some((v) => v.id === current)

  useEffect(() => {
    if (!abierto) return
    const alTocar = (e: PointerEvent) => {
      if (!caja.current?.contains(e.target as Node)) setAbierto(false)
    }
    const alTeclear = (e: KeyboardEvent) => {
      if (e.key !== 'Escape') return
      setAbierto(false)
      boton.current?.focus()
    }
    document.addEventListener('pointerdown', alTocar)
    document.addEventListener('keydown', alTeclear)
    return () => {
      document.removeEventListener('pointerdown', alTocar)
      document.removeEventListener('keydown', alTeclear)
    }
  }, [abierto])

  if (views.length === 0) return null
  const arriba = abre === 'arriba'
  return (
    <div
      ref={caja}
      className="relative"
      onBlur={(e) => {
        if (e.relatedTarget && !caja.current?.contains(e.relatedTarget)) setAbierto(false)
      }}
    >
      <button
        ref={boton}
        type="button"
        aria-expanded={abierto}
        aria-controls={panel}
        aria-current={activa ? 'true' : undefined}
        onClick={() => setAbierto((a) => !a)}
        className={cx(
          'transition-quirox flex cursor-pointer items-center justify-center font-semibold',
          arriba ? 'h-16 w-full flex-col gap-1 text-xs' : 'h-11 gap-2 rounded-full px-4 xl:px-5',
          arriba && (activa ? 'text-accent' : abierto ? 'text-text' : 'text-text-2'),
          !arriba && (activa ? 'bg-accent text-accent-ink' : abierto ? 'bg-surface-2 text-text' : 'text-text-2 hover:text-text'),
        )}
      >
        <DotsThree size={arriba ? 24 : 20} weight="bold" aria-hidden />
        Más
      </button>
      <ul
        id={panel}
        hidden={!abierto}
        className={cx(
          'absolute min-w-56 rounded-lg border border-line bg-surface p-2 shadow-1',
          arriba ? 'right-2 bottom-full mb-2' : 'top-full right-0 mt-2',
        )}
      >
        {views.map(({ id, label, icon: Icono }) => (
          <li key={id}>
            <button
              type="button"
              aria-current={id === current ? 'page' : undefined}
              onClick={() => {
                setAbierto(false)
                boton.current?.focus()
                onSelect(id)
              }}
              className={cx(
                'transition-quirox flex h-12 w-full cursor-pointer items-center gap-3 rounded-md px-4 text-left font-semibold hover:bg-surface-2',
                id === current ? 'text-accent' : 'text-text',
              )}
            >
              <Icono size={20} weight={id === current ? 'fill' : 'regular'} aria-hidden />
              {label}
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
