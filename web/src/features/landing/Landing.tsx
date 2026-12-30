
// Página pública de Quirox. Solo usa lo que dice IDEA.md y el diseño bloqueado (web/DESIGN.md).
// Sin red externa, sin cookies, sin analítica. Datos de ejemplo ficticios.
// Página pública en #/landing, sin la barra de la app (index.tsx `publica`).

const FUENTE_TIEMPO =
  'https://www.cio.com/article/4000136/doctoralia-optimiza-la-gestion-sanitaria-con-noa-su-asistente-impulsado-por-ia.html'

// Capturas del diseño bloqueado: 1280×800. Cada recorte es [x, y, ancho, alto] en esa escala.
type Region = readonly [number, number, number, number]

/** Muestra solo la región indicada de una captura, a escala legible: el texto no se reduce por debajo de su tamaño real. */
function Recorte({ src, alt, region, className = '', borde = true, ancho = 1280 }: { src: string; alt: string; region: Region; className?: string; borde?: boolean; ancho?: number }) {
  const [x, y, w, h] = region
  return (
    <div className={`overflow-hidden rounded-lg ${borde ? 'border border-line' : ''} ${className}`} style={{ aspectRatio: `${w} / ${h}`, maxWidth: w }}>
      <img
        src={src}
        alt={alt}
        className="block max-w-none"
        style={{ height: 'auto', width: `${(ancho / w) * 100}%`, marginLeft: `${(-x / w) * 100}%`, marginTop: `${(-y / w) * 100}%` }}
      />
    </div>
  )
}

type Paso = { numero: string; titulo: string; texto: string; src?: string; alt?: string; region?: Region; regionMovil?: Region; srcMovil?: string }

const PASOS: Paso[] = [
  {
    numero: '01',
    titulo: 'Agenda',
    texto: 'La asistente arrastra una solicitud a un hueco libre. La cita queda por confirmar y el calendario no deja empalmes.',
    src: '/design-lock/screens/agenda-1280.png',
    alt: 'Columna Por atender con dos solicitudes de pacientes ficticios',
    region: [32, 205, 840, 330],
    srcMovil: '/design-lock/screens/agenda-390.png',
    regionMovil: [8, 173, 374, 300],
  },
  {
    numero: '02',
    titulo: 'Nota',
    texto: 'El doctor dicta en el celular. La nota se llena sola por secciones: signos vitales, observaciones, diagnóstico y plan.',
    src: '/design-lock/screens/nota-1280.png',
    alt: 'Signos vitales de una nota con datos ficticios, llenados por dictado',
    region: [296, 270, 688, 388],
    srcMovil: '/design-lock/screens/nota-390.png',
    regionMovil: [8, 180, 374, 410],
  },
  {
    numero: '03',
    titulo: 'Ficha',
    texto: 'Es la ficha de arriba: la historia del paciente, sin importar quién la capturó, junto al saldo por cobrar y lo que falta para el pago directo del seguro.',
  },
]

const FICHA = '/design-lock/screens/paciente-1280.png'
const FICHA_ALT = 'Ficha de paciente ficticio con la historia: solicitud SOL-000123, consulta y cirugía, con su estado y el saldo por cobrar'

export default function Landing() {
  return (
    <div className="min-h-dvh bg-bg text-text">
      <header className="mx-auto flex max-w-7xl items-center gap-2 px-4 py-5 md:px-8">
        <span aria-hidden="true" className="size-3 rounded-full bg-accent" />
        <span className="font-display text-lg font-semibold">Quirox</span>
      </header>
      <section className="pb-12 pt-2 md:pb-16">
        <div className="mx-auto grid max-w-7xl grid-cols-1 gap-6 px-4 md:grid-cols-[3fr_2fr] md:items-end md:gap-12 md:px-8">
          <h1 className="font-display text-hero leading-tight">Consultorio y quirófano, unidos en un solo lugar.</h1>
          <div>
            <p className="max-w-prose text-text-2 md:text-xl">
              Cada paciente en una sola ficha, en tiempo real: cita, consulta, receta, cirugía, seguro, factura y pago.
            </p>
            <div className="mt-6 flex flex-wrap items-center gap-4">
              {/* Primer destino real de la app (App.tsx: calendario). Requiere sesión; sin registro ni demo inventados. */}
              <a
                href="#/calendario"
                className="transition-quirox inline-flex h-12 items-center justify-center rounded-full bg-accent px-6 font-semibold text-accent-ink hover:brightness-110"
              >
                Ver la agenda
              </a>
              <a href="#como-funciona" className="font-semibold text-text-2 underline">
                Cómo funciona
              </a>
            </div>
          </div>
        </div>
        <figure className="mt-8 md:mt-6">
          {/* Ficha SOL-000123 (DESIGN.md: hero). Se recorta debajo del nombre y del chip del encabezado de la captura: el nombre va
              aquí como texto de ejemplo, pequeño, para que no compita con el titular. Escritorio: historia, cobro y pago directo a
              escala 1:1, sin cortar tarjetas. Celular: la columna de cobro y pago directo (saldo y estado del seguro). */}
          <div className="mx-auto mb-3 flex max-w-7xl flex-wrap items-center gap-3 px-4 md:px-8">
            <p className="font-semibold">Ejemplo: Paciente Ficticia · Póliza AXA</p>
            <span className="rounded-full border border-line px-3 py-1 text-sm text-text-2">Datos de ejemplo, no son reales</span>
          </div>
          <Recorte src={FICHA} alt={FICHA_ALT} region={[0, 195, 1280, 405]} className="hidden md:block" borde={false} />
          <div className="mx-auto flex max-w-7xl flex-col gap-4 px-4 md:hidden">
            <Recorte src="/design-lock/screens/paciente-390.png" alt={FICHA_ALT} region={[8, 153, 374, 515]} ancho={390} borde={false} />
            <Recorte src={FICHA} alt={FICHA_ALT} region={[880, 195, 380, 405]} borde={false} />
          </div>
        </figure>
      </section>

      <section id="como-funciona" className="mx-auto max-w-7xl px-4 py-12 md:px-8 md:py-16">
        <h2 className="font-display text-2xl">Tres pantallas, un solo paciente</h2>
        <ol className="mt-8 grid grid-cols-1 gap-10 md:gap-14">
          {PASOS.map((paso) => (
            <li key={paso.numero} className="grid grid-cols-1 gap-6 border-t border-line pt-6 md:grid-cols-[1fr_2fr] md:items-start md:gap-12">
              <div>
                <p className="font-display text-xl">
                  <span className="mr-2 text-accent">{paso.numero}</span>
                  {paso.titulo}
                </p>
                <p className="mt-2 text-text-2">{paso.texto}</p>
              </div>
              {paso.src && paso.alt && paso.region && (
                <>
                  <Recorte src={paso.src} alt={paso.alt} region={paso.region} className={paso.regionMovil ? 'hidden md:block' : ''} borde={false} />
                  {paso.regionMovil && <Recorte src={paso.srcMovil ?? paso.src} alt={paso.alt} region={paso.regionMovil} ancho={paso.srcMovil ? 390 : 1280} className="md:hidden" borde={false} />}
                </>
              )}
            </li>
          ))}
        </ol>
      </section>

      <section className="mx-auto max-w-7xl px-4 py-12 md:px-8 md:py-16">
        <div className="grid grid-cols-1 gap-6 border-t border-line pt-8 md:grid-cols-[1fr_2fr] md:items-center md:gap-12">
          <p className="font-display text-hero">Hasta 75 %</p>
          <div>
            <p className="text-xl">del tiempo de un profesional puede ir en tareas administrativas.</p>
            <p className="mt-3 text-sm text-text-2">
              Fuente: CIO, sobre Doctoralia (cifra publicada, no medida en Quirox).{' '}
              <a href={FUENTE_TIEMPO} className="underline">Leer la fuente</a>
            </p>
          </div>
        </div>
      </section>

      <section className="mx-auto max-w-7xl px-4 py-12 md:px-8 md:py-16">
        <h2 className="font-display text-2xl">Para quién es</h2>
        <ul className="mt-6 grid grid-cols-1 gap-6 md:grid-cols-2">
          <li className="border-t border-line pt-4">
            <p className="font-semibold">El cirujano con práctica privada</p>
            <p className="mt-1 text-text-2">Captura la consulta y la receta desde el celular, y avisa de una urgencia sin llamar a nadie.</p>
          </li>
          <li className="border-t border-line pt-4">
            <p className="font-semibold">Su asistente</p>
            <p className="mt-1 text-text-2">Convierte solicitudes en citas, ve qué falta cobrar o tramitar, y cuadra la caja.</p>
          </li>
        </ul>
      </section>

      <footer className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 border-t border-line px-4 py-8 text-sm text-text-2 md:px-8">
        <p>Quirox. Las pantallas muestran datos ficticios de ejemplo; no hay datos reales de pacientes.</p>
        <p>Sin cookies ni analítica.</p>
      </footer>
    </div>
  )
}
