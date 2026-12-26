import type { ReactNode } from 'react'
import { NavBar, type Vista } from './NavBar'

type Props = { views: Vista[]; current: string; onSelect: (id: string) => void; children: ReactNode }

/** Marco de toda la aplicación: App.tsx pone aquí cada vista y ninguna arma su propia navegación. */
export function AppShell({ views, current, onSelect, children }: Props) {
  return (
    <div className="min-h-[100dvh] bg-bg text-text">
      <NavBar views={views} current={current} onSelect={onSelect} />
      <main className="mx-auto max-w-[1280px] px-4 pb-24 pt-6 md:px-8 md:pb-12 md:pt-8">{children}</main>
    </div>
  )
}
