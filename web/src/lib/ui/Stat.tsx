import type { Tamano } from './cx'
import { cx } from './cx'

const cifra: Record<Tamano, string> = { sm: 'text-2xl', md: 'text-4xl' }

type Props = { value: string; label: string; size?: Tamano; className?: string }

export function Stat({ value, label, size = 'md', className }: Props) {
  return (
    <div className={cx('flex items-baseline gap-3', className)}>
      <b className={cx('font-display text-text', cifra[size])}>{value}</b>
      <span className="text-text-2">{label}</span>
    </div>
  )
}
