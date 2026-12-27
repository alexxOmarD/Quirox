import { UploadSimple } from '@phosphor-icons/react'
import { useEffect, useState, type FormEvent } from 'react'
import { Button, Chip, PageHeader, PageLayout, SectionHeader, Surface } from '../../lib/ui'
import { ErrorApi, MAXIMO_MB, TIPOS, mensajeDe, subir, tokenDeLaLiga, verLiga, type Vista } from './datos'

// App.tsx pide estas exportaciones junto al componente (web/DESIGN.md §Shell).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Liga'
export const icon = UploadSimple
export const order = 96
/** La liga `#/liga-paciente/<token>` la abre un paciente sin cuenta: se ve sin la barra. */
export const publica = (hash: string) => tokenDeLaLiga(hash) !== null
/* eslint-enable react-refresh/only-export-components */

const campo =
  'h-12 w-full rounded-lg border border-text-2 bg-surface-2 px-4 text-text focus-visible:outline-2 focus-visible:outline-accent'

type Estado = { cargando: true } | { vencida: true } | { fallo: true } | { vista: Vista }

export default function LigaPaciente() {
  const token = tokenDeLaLiga(window.location.hash)
  const [estado, setEstado] = useState<Estado>({ cargando: true })
  const [archivo, setArchivo] = useState<File | null>(null)
  const [tipo, setTipo] = useState(TIPOS[0].valor)
  const [atencion, setAtencion] = useState(false)
  const [iaTerceros, setIaTerceros] = useState(false)
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [enviados, setEnviados] = useState(0)

  useEffect(() => {
    if (!token) return
    const control = new AbortController()
    verLiga(token, control.signal)
      .then((vista) => setEstado({ vista }))
      .catch((falla) => {
        if (control.signal.aborted) return
        setEstado(falla instanceof ErrorApi && falla.estado === 410 ? { vencida: true } : { fallo: true })
      })
    return () => control.abort()
  }, [token])

  async function mandar(evento: FormEvent) {
    evento.preventDefault()
    if (!token || !archivo || !('vista' in estado)) return
    setOcupado(true)
    setError(null)
    try {
      await subir(token, { archivo, tipo, aviso: estado.vista.aviso.version, atencion, iaTerceros })
      setEnviados((n) => n + 1)
      setArchivo(null)
      ;(document.getElementById('archivo') as HTMLInputElement | null)?.form?.reset()
    } catch (falla) {
      setError(mensajeDe(falla))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <>
      <p className="mb-6 flex items-center gap-2 font-display text-xl">
        <span className="size-2.5 rounded-full bg-accent" aria-hidden="true" />
        Quirox
      </p>
      <PageHeader title="Sube tus documentos" subtitle="Tu consultorio los recibe y los revisa" />
      <PageLayout
        recipe="flow"
        main={
          <Surface>
            {!token || 'vencida' in estado ? (
              <p role="alert" className="text-text-2">
                Esta liga venció o no es válida. Pídele una nueva a tu consultorio.
              </p>
            ) : 'fallo' in estado ? (
              <p role="alert" className="text-bad">No se pudo abrir la liga. Intenta de nuevo en un momento.</p>
            ) : 'cargando' in estado ? (
              <p className="text-text-2" aria-busy="true">Abriendo tu liga…</p>
            ) : (
              <form onSubmit={(e) => void mandar(e)} className="grid gap-5">
                <SectionHeader title="Aviso de privacidad" />
                <div className="max-h-48 overflow-y-auto rounded-lg bg-surface-2 p-4 text-sm whitespace-pre-line break-words">
                  {estado.vista.aviso.texto}
                </div>
                <label className="flex items-start gap-3">
                  <input type="checkbox" className="mt-1 size-5 accent-accent" checked={atencion} required
                    onChange={(e) => setAtencion(e.target.checked)} />
                  <span>Acepto el aviso de privacidad de este consultorio para que usen mis documentos y me atiendan.</span>
                </label>
                {estado.vista.finalidades.includes('ia_terceros') && (
                  <label className="flex items-start gap-3">
                    <input type="checkbox" className="mt-1 size-5 accent-accent" checked={iaTerceros}
                      onChange={(e) => setIaTerceros(e.target.checked)} />
                    <span className="text-text-2">
                      Opcional: permito que se usen herramientas de inteligencia artificial de terceros con mis datos.
                    </span>
                  </label>
                )}
                <SectionHeader title="Tu archivo" />
                <label className="grid gap-1">
                  <span className="font-semibold">Qué documento es</span>
                  <select className={campo} value={tipo} onChange={(e) => setTipo(e.target.value)}>
                    {TIPOS.map((t) => <option key={t.valor} value={t.valor}>{t.nombre}</option>)}
                  </select>
                </label>
                <label className="grid gap-1">
                  <span className="font-semibold">Foto o PDF <span className="font-normal text-text-2">(hasta {MAXIMO_MB} MB)</span></span>
                  <input id="archivo" className={`${campo} py-2.5`} type="file" required accept="application/pdf,image/jpeg,image/png,image/webp"
                    onChange={(e) => setArchivo(e.target.files?.[0] ?? null)} />
                </label>
                {error && <p role="alert" className="text-bad">{error}</p>}
                {enviados > 0 && !error && (
                  <p role="status" className="flex items-center gap-2">
                    <Chip tone="ok">Recibido</Chip>
                    Tu consultorio lo revisará. Puedes subir otro documento.
                  </p>
                )}
                <div>
                  <Button type="submit" disabled={ocupado || !atencion || !archivo}>
                    {ocupado ? 'Subiendo…' : 'Subir archivo'}
                  </Button>
                </div>
              </form>
            )}
          </Surface>
        }
      />
    </>
  )
}
