import type { HTMLAttributes } from 'react'
import { cx, type Tamano } from './cx'

const relleno: Record<Tamano, string> = { sm: 'p-4', md: 'p-6' }

type Props = HTMLAttributes<HTMLDivElement> & { size?: Tamano; raised?: boolean }

/** El único nivel de contenedor: una superficie. No se anida una dentro de otra. */
export function Surface({ size = 'md', raised = false, className, ...resto }: Props) {
  return (
    <div
      className={cx(
        'rounded-lg bg-surface',
        relleno[size],
        raised && 'shadow-1',
        className,
      )}
      {...resto}
    />
  )
}
