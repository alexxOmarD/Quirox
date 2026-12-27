import { CalendarBlank, FileText, Square, UserCircle, type Icon } from '@phosphor-icons/react'
import { useEffect, useState, type ComponentType } from 'react'
import { AppShell, type Vista } from './lib/ui'
import { Calendario, FichaPaciente, NotaConsulta } from './lib/ui/locked'

// Cada función es web/src/features/<nombre>/index.tsx con `export default`, `order`, `title` e `icon`.
// Agregar una función es crear su carpeta; este archivo lo cambia solo el design lock.
// `publica(hash)` es opcional: una función cuya liga la abre quien aún no tiene cuenta se muestra sin la barra.
type FeatureModule = {
  default: ComponentType
  order?: number
  title?: string
  icon?: Icon
  publica?: (hash: string) => boolean
}

// El id de una vista es el nombre de su carpeta: `features/pacientes/index.tsx` → `#/pacientes`.
const idDeCarpeta = (ruta: string) => /\/features\/([^/]+)\//.exec(ruta.replace(/^\./, ''))?.[1] ?? ruta

const features = Object.entries(
  import.meta.glob<FeatureModule>('./features/*/index.tsx', { eager: true }),
)
  .map(([path, module]) => ({ ...module, id: idDeCarpeta(path) }))
  .sort((a, b) => (a.order ?? 100) - (b.order ?? 100))

// Mientras no haya funciones, la aplicación muestra las tres pantallas del design lock.
const bloqueadas: (Vista & { Pantalla: ComponentType })[] = [
  { id: 'agenda', label: 'Agenda', icon: CalendarBlank, Pantalla: Calendario },
  { id: 'nota', label: 'Nota', icon: FileText, Pantalla: NotaConsulta },
  { id: 'paciente', label: 'Paciente', icon: UserCircle, Pantalla: FichaPaciente },
]

const vistas: (Vista & { Pantalla: ComponentType; publica?: (hash: string) => boolean })[] = features.length
  ? features.map((f) => ({
      id: f.id,
      label: f.title ?? f.id,
      icon: f.icon ?? Square,
      Pantalla: f.default,
      publica: f.publica,
    }))
  : bloqueadas.map((v) => ({ ...v, publica: undefined as undefined | ((hash: string) => boolean) }))

// Solo el primer segmento nombra la vista: `#/invitacion/<token>` sigue siendo la vista `invitacion`.
function vistaDeLaLiga(): string {
  const desdeLiga = window.location.hash.replace(/^#\//, '').split(/[/?]/)[0]
  return vistas.some((v) => v.id === desdeLiga) ? desdeLiga : vistas[0].id
}

export default function App() {
  const [actual, setActual] = useState(vistaDeLaLiga)
  const [hash, setHash] = useState(() => window.location.hash)
  // Atrás, adelante y la marca cambian solo el hash: la pantalla lo sigue.
  useEffect(() => {
    const alCambiar = () => {
      setActual(vistaDeLaLiga())
      setHash(window.location.hash)
    }
    window.addEventListener('hashchange', alCambiar)
    return () => window.removeEventListener('hashchange', alCambiar)
  }, [])
  const vista = vistas.find((v) => v.id === actual) ?? vistas[0]
  const Pantalla = vista.Pantalla

  // Quien acepta una invitación no tiene cuenta: ve su pantalla sola, sin la barra de la app.
  if (vista.publica?.(hash)) {
    return (
      <main className="mx-auto min-h-dvh max-w-5xl px-4 py-8 md:px-8">
        <Pantalla />
      </main>
    )
  }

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
