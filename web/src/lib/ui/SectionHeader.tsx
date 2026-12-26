import type { ReactNode } from 'react'
import { cx, type Tamano } from './cx'

const titulo: Record<Tamano, string> = { sm: 'text-xl', md: 'text-2xl' }

type Props = { title: string; action?: ReactNode; size?: Tamano }

export function SectionHeader({ title, action, size = 'md' }: Props) {
  return (
    <div className="mb-4 flex items-center justify-between gap-4">
      <h2 className={cx(titulo[size])}>{title}</h2>
      {action}
    </div>
  )
}
