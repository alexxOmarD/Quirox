import type { ButtonHTMLAttributes } from 'react'
import { cx, type Tamano } from './cx'

type Variante = 'primary' | 'secondary' | 'ghost'

const variantes: Record<Variante, string> = {
  primary:
    'bg-accent text-accent-ink hover:brightness-110 disabled:bg-surface-2 disabled:text-text-2 disabled:hover:brightness-100',
  secondary:
    'bg-surface-2 text-text hover:bg-line disabled:text-text-2 disabled:hover:bg-surface-2',
  ghost: 'bg-transparent text-text-2 hover:bg-surface-2 hover:text-text disabled:opacity-60',
}

const tamanos: Record<Tamano, string> = {
  sm: 'h-11 px-4 text-sm',
  md: 'h-12 px-6 text-base',
}

type Props = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variante; size?: Tamano }

export function Button({ variant = 'primary', size = 'md', className, type = 'button', ...resto }: Props) {
  return (
    <button
      type={type}
      className={cx(
        'transition-quirox inline-flex cursor-pointer items-center justify-center gap-2 rounded-full font-semibold disabled:cursor-not-allowed',
        variantes[variant],
        tamanos[size],
        className,
      )}
      {...resto}
    />
  )
}
