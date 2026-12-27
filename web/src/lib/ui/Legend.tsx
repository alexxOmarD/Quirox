import { cx, type Tono } from './cx'

const puntos: Record<Tono, string> = {
  neutral: 'bg-text-2',
  accent: 'bg-accent',
  ok: 'bg-ok',
  warn: 'bg-warn',
  bad: 'bg-bad',
}

type Props = { items: { label: string; tone: Tono }[]; className?: string }

export function Legend({ items, className }: Props) {
  return (
    <ul className={cx('flex flex-wrap gap-x-4 gap-y-1 text-xs text-text-2', className)}>
      {items.map(({ label, tone }) => (
        <li key={label} className="flex items-center gap-2">
          <span aria-hidden className={cx('size-2 rounded-full', puntos[tone])} />
          {label}
        </li>
      ))}
    </ul>
  )
}
