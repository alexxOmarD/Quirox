import { Bell } from '@phosphor-icons/react'
import { Button, Chip, PageHeader, PageLayout, SectionHeader, Surface } from '../../lib/ui'
import { esAndroid, esIphone, useAvisos, useInstalar, type Avisos as Estado } from './datos'

// App.tsx pide estas exportaciones junto al componente (web/DESIGN.md §Shell).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Avisos'
export const icon = Bell
export const order = 85
/* eslint-enable react-refresh/only-export-components */

const EXPLICACION: Record<Exclude<Estado, 'comprobando' | 'error'>, string> = {
  'falta-instalar':
    'En iPhone y iPad los avisos llegan solo a la app instalada. Instálala, ábrela desde tu pantalla de inicio y entra a Más, Avisos.',
  'sin-soporte': 'Este navegador no puede recibir avisos. Lo nuevo sigue apareciendo en Pendientes cuando abres Quirox.',
  'sin-servidor': 'Los avisos al teléfono todavía no están encendidos en Quirox. Lo nuevo sigue apareciendo en Pendientes.',
  bloqueados: 'Bloqueaste los avisos de Quirox. Permítelos en los ajustes de tu teléfono o navegador y regresa aquí. Mientras tanto, lo nuevo aparece en Pendientes.',
  apagados: 'Te avisamos de cirugías nuevas y de los pendientes que te asignen, aunque Quirox esté cerrado.',
  activos: 'Este aparato te avisa de cirugías nuevas y de los pendientes que te asignen.',
}

export default function Avisos() {
  const { instalada, instalar } = useInstalar()
  const { estado, fallo, ocupado, activar, apagar, revisar } = useAvisos()
  const pasoInstalar = !instalada && (esIphone || esAndroid || instalar !== null)
  return (
    <>
      <PageHeader title="Avisos" subtitle="Entérate en tu teléfono sin tener Quirox abierto" />
      <PageLayout
        recipe="flow"
        main={
          <div className="grid gap-6">
            {pasoInstalar && (
              <Surface>
                <SectionHeader title="Instala Quirox en este aparato" />
                {esIphone ? (
                  <ol className="grid list-decimal gap-2 pl-6">
                    <li>En Safari, toca el botón Compartir.</li>
                    <li>Elige «Agregar a inicio».</li>
                    <li>Abre Quirox desde el icono nuevo.</li>
                  </ol>
                ) : instalar === null ? (
                  <ol className="grid list-decimal gap-2 pl-6">
                    <li>Abre el menú de tu navegador.</li>
                    <li>Elige «Instalar app» o «Agregar a pantalla principal».</li>
                    <li>Abre Quirox desde el icono nuevo.</li>
                  </ol>
                ) : (
                  <>
                    <p className="mb-4 text-text-2">Se abre desde su propio icono, directo en tu agenda.</p>
                    <Button onClick={() => void instalar()}>Instalar</Button>
                  </>
                )}
              </Surface>
            )}
            <Surface aria-busy={estado === 'comprobando'}>
              <SectionHeader
                title="Avisos en este aparato"
                action={estado === 'activos' ? <Chip tone="ok">Activos</Chip> : undefined}
              />
              {estado === 'comprobando' && <p className="text-text-2">Revisando este aparato…</p>}
              {estado === 'error' && (
                <div role="alert">
                  <p className="mb-4">No se pudo revisar si los avisos están activos. Revisa tu conexión.</p>
                  <Button variant="secondary" onClick={() => void revisar()}>Reintentar</Button>
                </div>
              )}
              {estado !== 'comprobando' && estado !== 'error' && <p>{EXPLICACION[estado]}</p>}
              {(estado === 'apagados' || estado === 'activos') && (
                <p className="mt-2 text-text-2">
                  El aviso nunca dice el nombre del paciente ni su diagnóstico, porque se ve con el teléfono bloqueado.
                </p>
              )}
              {fallo && <p role="alert" className="mt-4 font-semibold text-bad">{fallo}</p>}
              {estado === 'apagados' && (
                <Button className="mt-6" variant={pasoInstalar ? 'secondary' : 'primary'} disabled={ocupado} onClick={() => void activar()}>
                  {ocupado ? 'Activando…' : 'Activar avisos'}
                </Button>
              )}
              {estado === 'activos' && (
                <Button className="mt-6" variant="secondary" disabled={ocupado} onClick={() => void apagar()}>
                  {ocupado ? 'Apagando…' : 'Apagar en este aparato'}
                </Button>
              )}
            </Surface>
          </div>
        }
      />
    </>
  )
}
