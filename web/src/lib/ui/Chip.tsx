import type { ReactNode } from 'react'
import { cx, type Tamano, type Tono } from './cx'

const tonos: Record<Tono, string> = {
  neutral: 'bg-surface-2 text-text',
  accent: 'bg-accent text-accent-ink',
  ok: 'bg-ok text-ok-ink',
  warn: 'bg-warn text-warn-ink',
  bad: 'bg-bad text-bad-ink',
}

const tamanos: Record<Tamano, string> = {
  sm: 'h-6 px-2 text-xs',
  md: 'h-8 px-3 text-base',
}

type Props = { tone?: Tono; size?: Tamano; children: ReactNode; className?: string }

export function Chip({ tone = 'neutral', size = 'sm', children, className }: Props) {
  return (
    <span
      className={cx(
        'inline-flex items-center gap-1 rounded-full font-semibold whitespace-nowrap',
        tonos[tone],
        tamanos[size],
        className,
      )}
    >
      {children}
    </span>
  )
}
