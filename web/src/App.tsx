import { CalendarBlank, FileText, Square, UserCircle, type Icon } from '@phosphor-icons/react'
import { useEffect, useState, type ComponentType } from 'react'
import { AppShell, type Vista } from './lib/ui'
import { Calendario, FichaPaciente, NotaConsulta } from './lib/ui/locked'

// Cada función es web/src/features/<nombre>/index.tsx con `export default`, `order`, `title` e `icon`.
// Agregar una función es crear su carpeta; este archivo lo cambia solo el design lock.
type FeatureModule = { default: ComponentType; order?: number; title?: string; icon?: Icon }

const features = Object.entries(
  import.meta.glob<FeatureModule>('./features/*/index.tsx', { eager: true }),
)
  .map(([path, module]) => ({ id: path, ...module }))
  .sort((a, b) => (a.order ?? 100) - (b.order ?? 100))

// Mientras no haya funciones, la aplicación muestra las tres pantallas del design lock.
const bloqueadas: (Vista & { Pantalla: ComponentType })[] = [
  { id: 'agenda', label: 'Agenda', icon: CalendarBlank, Pantalla: Calendario },
  { id: 'nota', label: 'Nota', icon: FileText, Pantalla: NotaConsulta },
  { id: 'paciente', label: 'Paciente', icon: UserCircle, Pantalla: FichaPaciente },
]

const vistas: (Vista & { Pantalla: ComponentType })[] = features.length
  ? features.map((f) => ({
      id: f.id,
      label: f.title ?? f.id,
      icon: f.icon ?? Square,
      Pantalla: f.default,
    }))
  : bloqueadas

function vistaDeLaLiga(): string {
  const desdeLiga = window.location.hash.replace('#/', '')
  return vistas.some((v) => v.id === desdeLiga) ? desdeLiga : vistas[0].id
}

export default function App() {
  const [actual, setActual] = useState(vistaDeLaLiga)
  // Atrás, adelante y la marca cambian solo el hash: la pantalla lo sigue.
  useEffect(() => {
    const alCambiar = () => setActual(vistaDeLaLiga())
    window.addEventListener('hashchange', alCambiar)
    return () => window.removeEventListener('hashchange', alCambiar)
  }, [])
  const Pantalla = (vistas.find((v) => v.id === actual) ?? vistas[0]).Pantalla

  return (
    <AppShell
      views={vistas}
      current={actual}
      onSelect={(id) => {
        window.location.hash = `#/${id}`
      }}
    >
      <Pantalla />
    </AppShell>
  )
}
