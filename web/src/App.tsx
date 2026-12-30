import { CalendarBlank, FileText, SignOut, Square, UserCircle, type Icon } from '@phosphor-icons/react'
import { useEffect, useRef, useState, type ComponentType } from 'react'
import { ConSesion } from './features/login/ConSesion'
import { TextoPerdido } from './features/login/TextoPerdido'
import { salir, useSesion, type Salida } from './lib/sesion'
import { AppShell, Button, type Lugar, type Vista } from './lib/ui'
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

// Las de todos los días van a la vista; toda función que no esté aquí cae sola en «Más».
// En el celular solo caben cuatro: las del médico, para registrar una urgencia con un toque.
const EN_LA_BARRA: Record<string, Lugar> = {
  calendario: 'siempre',
  solicitudes: 'escritorio',
  pendientes: 'escritorio',
  pacientes: 'siempre',
  consulta: 'siempre',
  cirugias: 'siempre',
}
// Páginas del paciente: se abren con su liga y no salen en el menú del consultorio.
const DEL_PACIENTE = ['formulario-publico', 'liga-paciente']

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
      lugar: EN_LA_BARRA[f.id],
      Pantalla: f.default,
      publica: f.publica,
    }))
  : bloqueadas.map((v) => ({ ...v, lugar: 'siempre' as const, publica: undefined as undefined | ((hash: string) => boolean) }))

// No es una vista: cierra la sesión. Sin `lugar`, queda al final de «Más».
const SALIR: Vista = { id: 'salir', label: 'Cerrar sesión', icon: SignOut }
const menu: Vista[] = [...vistas.filter((v) => !DEL_PACIENTE.includes(v.id)), SALIR]

// Solo el primer segmento nombra la vista: `#/invitacion/<token>` sigue siendo la vista `invitacion`.
function vistaDeLaLiga(): string {
  const desdeLiga = window.location.hash.replace(/^#\//, '').split(/[/?]/)[0]
  return vistas.some((v) => v.id === desdeLiga) ? desdeLiga : vistas[0].id
}

export default function App() {
  const [actual, setActual] = useState(vistaDeLaLiga)
  const [hash, setHash] = useState(() => window.location.hash)
  const sesion = useSesion()
  const quien = 'usuario' in sesion ? sesion.usuario.id : null
  // Con su dueño: quien entre después no debe ver el aviso de la persona anterior.
  const [cierre, setCierre] = useState<{ de: string | null; salida: Salida | 'cerrando' } | null>(null)
  const salida = cierre && cierre.de === quien ? cierre.salida : null
  const avisoSalida = useRef<HTMLDivElement & HTMLParagraphElement>(null)
  // El menú se toca desde cualquier parte de la pantalla: el aviso se lleva a la vista.
  // Con llaves: desde Chrome 150 `scrollIntoView` devuelve una promesa y React la tomaría como limpieza.
  useEffect(() => {
    avisoSalida.current?.scrollIntoView({ block: 'center' })
    avisoSalida.current?.focus({ preventScroll: true })
  }, [salida])
  // Al quitar un aviso desaparece el botón que tenía el foco: sigue en la pantalla, no al principio de la página.
  const contenido = useRef<HTMLDivElement>(null)
  const alContenido = () => contenido.current?.focus({ preventScroll: true })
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

  async function cerrar(aunqueSePierda = false) {
    if (salida === 'cerrando') return
    setCierre({ de: quien, salida: 'cerrando' })
    setCierre({ de: quien, salida: await salir(aunqueSePierda) })
  }

  // Quien acepta una invitación no tiene cuenta: ve su pantalla sola, sin la barra de la app.
  if (vista.publica?.(hash)) {
    return (
      // La página de inicio es la única pública que ocupa todo el ancho y trae su propia cabecera.
      <main className={vista.id === 'landing' ? 'min-h-dvh' : 'mx-auto min-h-dvh max-w-5xl px-4 py-8 md:px-8'}>
        <Pantalla />
      </main>
    )
  }

  return (
    <ConSesion>
      <AppShell
        views={menu}
        current={actual}
        onSelect={(id) => {
          if (id === SALIR.id) return void cerrar()
          if (salida !== 'cerrando') setCierre(null)
          window.location.hash = `#/${id}`
        }}
      >
        <TextoPerdido alQuitar={alContenido} />
        {/* Siempre montado: un lector de pantalla anuncia el texto que llega, no el que ya venía. */}
        <div role="status">
          {salida === 'cerrando' && (
            <p ref={avisoSalida} tabIndex={-1} className="mb-6 rounded-lg bg-surface p-4">Guardando y cerrando sesión…</p>
          )}
        </div>
        {(salida === 'sin-guardar' || salida === 'otra-pestana') && (
          <div ref={avisoSalida} tabIndex={-1} role="alert" className="mb-6 grid gap-4 rounded-lg bg-surface p-4">
            <div>
              <p className="font-semibold">
                {salida === 'sin-guardar' ? 'No se pudo guardar lo que escribiste.' : 'Hay algo sin guardar en otra pestaña.'}
              </p>
              <p className="text-text-2">
                {salida === 'sin-guardar' ? 'Si cierras sesión ahora, se pierde.' : 'Ve a ella para guardarlo. Si cierras sesión ahora, se pierde.'}
              </p>
            </div>
            <div className="flex flex-wrap gap-3">
              <Button
                size="sm" variant="secondary"
                onClick={() => {
                  setCierre(null)
                  alContenido()
                }}
              >
                Seguir aquí
              </Button>
              <Button size="sm" variant="ghost" onClick={() => void cerrar(true)}>Cerrar sesión sin guardar</Button>
            </div>
          </div>
        )}
        {salida === 'sin-red' && (
          <div ref={avisoSalida} tabIndex={-1} role="alert" className="mb-6 flex flex-wrap items-center justify-between gap-3 rounded-lg bg-surface p-4">
            <p className="font-semibold">No se pudo cerrar la sesión: sigue abierta en este aparato. Revisa tu conexión.</p>
            <Button size="sm" variant="secondary" onClick={() => void cerrar()}>Reintentar</Button>
          </div>
        )}
        <div ref={contenido} tabIndex={-1} className="outline-none"><Pantalla /></div>
      </AppShell>
    </ConSesion>
  )
}
