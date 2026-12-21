import type { ComponentType } from 'react'

// Cada función es web/src/features/<nombre>/index.tsx con `export default` y `order`.
// Agregar una función es crear su carpeta; este archivo lo cambia solo el design lock.
type FeatureModule = { default: ComponentType; order?: number }

const features = Object.entries(
  import.meta.glob<FeatureModule>('./features/*/index.tsx', { eager: true }),
)
  .map(([path, module]) => ({ path, ...module }))
  .sort((a, b) => (a.order ?? 100) - (b.order ?? 100))

export default function App() {
  return (
    <main className="mx-auto min-h-[100dvh] max-w-7xl px-4 py-12 font-sans">
      {features.length === 0 && <h1 className="text-2xl font-semibold">Quirox</h1>}
      {features.map(({ path, default: Feature }) => (
        <Feature key={path} />
      ))}
    </main>
  )
}
