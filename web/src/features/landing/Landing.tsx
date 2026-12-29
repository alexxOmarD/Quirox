
// Página pública de Quirox. Solo usa lo que dice IDEA.md y el diseño bloqueado (web/DESIGN.md).
// Sin red externa, sin cookies, sin analítica. Datos de ejemplo ficticios.
// El montaje en App.tsx no es de esta tarea (ver PR): este archivo no tiene `index.tsx`.

const FUENTE_TIEMPO =
  'https://www.cio.com/article/4000136/doctoralia-optimiza-la-gestion-sanitaria-con-noa-su-asistente-impulsado-por-ia.html'

const PASOS = [
  {
    numero: '01',
    titulo: 'Agenda',
    texto: 'La asistente arrastra una solicitud a un hueco libre. La cita queda por confirmar y el calendario no deja empalmes.',
    imagen: '/design-lock/screens/agenda-1280.png',
    alt: 'Agenda semanal con citas de pacientes ficticios y la columna Por atender con dos solicitudes',
  },
  {
    numero: '02',
    titulo: 'Nota',
    texto: 'El doctor dicta en el celular. La nota se llena sola por secciones: signos vitales, observaciones, diagnóstico y plan.',
    imagen: '/design-lock/screens/nota-1280.png',
    alt: 'Nota de consulta con signos vitales y el botón Dictar nota, con datos ficticios',
  },
  {
    numero: '03',
    titulo: 'Ficha',
    texto: 'Todo queda en la ficha del paciente: su historia y el saldo por cobrar, sin importar quién lo capturó.',
    imagen: '/design-lock/screens/paciente-1280.png',
    alt: 'Ficha de paciente ficticio con su historia y el saldo por cobrar',
  },
] as const

export default function Landing() {
  return (
    <div className="min-h-dvh bg-bg text-text">
      <header className="mx-auto flex max-w-7xl items-center justify-between px-4 py-5 md:px-8">
        <p className="font-display text-xl">Quirox</p>
        <a href="#como-funciona" className="rounded-full px-4 py-2 text-sm font-semibold text-text-2 hover:bg-surface-2 hover:text-text">
          Cómo funciona
        </a>
      </header>

      <section className="mx-auto grid max-w-7xl grid-cols-1 gap-8 px-4 pb-12 pt-6 md:grid-cols-[5fr_7fr] md:items-center md:gap-12 md:px-8 md:pb-16 md:pt-8">
        <div>
          <h1 className="font-display text-hero leading-tight">Consultorio y quirófano, unidos en un solo lugar.</h1>
          <p className="mt-4 max-w-prose text-text-2 md:text-xl">
            Cada paciente en una sola ficha, en tiempo real: cita, consulta, receta, cirugía, seguro, factura y pago.
          </p>
          <div className="mt-8 flex flex-wrap items-center gap-4">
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
        <figure>
          <div className="aspect-[4/3] overflow-hidden rounded-lg border border-line bg-surface shadow-1">
            {/* Ficha SOL-000123 (DESIGN.md: hero de la landing). Recorte del bloque Historia, a escala legible. */}
            <img
              src="/design-lock/screens/paciente-1280.png"
              alt="Ficha de paciente ficticio con la historia: solicitud SOL-000123, consulta y cirugía, con su saldo por cobrar y el pago directo AXA"
              width={1280}
              height={800}
              style={{ width: '170%', maxWidth: 'none' }}
              className="block"
            />
          </div>
          <figcaption className="mt-2 text-sm text-text-2">Datos ficticios de ejemplo.</figcaption>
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
              <img src={paso.imagen} alt={paso.alt} width={1280} height={800} loading="lazy" className="w-full rounded-lg border border-line bg-surface-2 object-contain" />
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
