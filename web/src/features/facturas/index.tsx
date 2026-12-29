import { Receipt } from '@phosphor-icons/react'
import { useEffect, useState, type FormEvent } from 'react'
import { Button, Chip, PageHeader, PageLayout, SectionHeader, Surface } from '../../lib/ui'
import { Cotejo } from './Cotejo'
import {
  buscar,
  cuenta,
  dia,
  dinero,
  facturasDe,
  leerFactura,
  mensajeFactura,
  subirFactura,
  type Cargo,
  type FacturaDetalle,
  type FacturaResumen,
  type Paciente,
} from './datos'

// App.tsx pide estas exportaciones junto al componente (web/DESIGN.md §Shell).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Facturas'
export const icon = Receipt
export const order = 57
/* eslint-enable react-refresh/only-export-components */

const campo =
  'h-12 w-full rounded-lg border border-text-2 bg-surface-2 px-4 text-text placeholder:text-text-2 focus-visible:outline-2 focus-visible:outline-accent'

export default function Facturas() {
  const [texto, setTexto] = useState('')
  const [pacientes, setPacientes] = useState<Paciente[]>([])
  const [paciente, setPaciente] = useState<Paciente | null>(null)
  const [cargos, setCargos] = useState<Cargo[]>([])
  const [facturas, setFacturas] = useState<FacturaResumen[]>([])
  const [elegida, setElegida] = useState<FacturaDetalle | null>(null)
  const [cargoId, setCargoId] = useState('')
  const [xml, setXml] = useState<File | null>(null)
  const [pdf, setPdf] = useState<File | null>(null)
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState('')
  const [aviso, setAviso] = useState('')
  const [version, setVersion] = useState(0)
  // Arranca en «Buscando…»: el efecto de abajo lanza la búsqueda inicial al montar.
  const [buscando, setBuscando] = useState(true)

  // Buscar pacientes mientras no hay uno elegido. El estado «buscando» y el error
  // se fijan en los manejadores (al escribir, al volver a buscar), no aquí dentro.
  useEffect(() => {
    if (paciente) return
    const control = new AbortController()
    const espera = setTimeout(() => {
      buscar(texto, control.signal)
        .then(({ items }) => setPacientes(items))
        .catch(() => {
          if (!control.signal.aborted) setError('No se pudieron buscar pacientes. Revisa tu conexión.')
        })
        .finally(() => {
          if (!control.signal.aborted) setBuscando(false)
        })
    }, 250)
    return () => {
      clearTimeout(espera)
      control.abort()
    }
  }, [texto, paciente])

  // Al elegir paciente: sus cargos para cotejar y sus facturas ya registradas.
  useEffect(() => {
    if (!paciente) return
    const control = new AbortController()
    Promise.all([cuenta(paciente.id, control.signal), facturasDe(paciente.id)])
      .then(([estado, lista]) => {
        setCargos(estado.cargos)
        setFacturas(lista)
      })
      .catch(() => {
        if (!control.signal.aborted) setError('No se pudo cargar la cuenta del paciente.')
      })
    return () => control.abort()
  }, [paciente, version])

  async function subir(evento: FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (!paciente || !xml || enviando) return
    const cuerpo = new FormData()
    cuerpo.append('paciente_id', paciente.id)
    if (cargoId) cuerpo.append('cargo_id', cargoId)
    cuerpo.append('xml', xml)
    if (pdf) cuerpo.append('pdf', pdf)
    setEnviando(true)
    setError('')
    setAviso('')
    try {
      const nueva = await subirFactura(cuerpo)
      setElegida(nueva)
      setAviso('Factura registrada.')
      setXml(null)
      setPdf(null)
      setCargoId('')
      evento.currentTarget.reset()
      setVersion((v) => v + 1)
    } catch (falla) {
      setError(mensajeFactura(falla))
    } finally {
      setEnviando(false)
    }
  }

  async function abrir(id: string) {
    setError('')
    setAviso('')
    try {
      setElegida(await leerFactura(id))
    } catch (falla) {
      setError(mensajeFactura(falla))
    }
  }

  function cambiarPaciente(nuevo: Paciente | null) {
    setPaciente(nuevo)
    setElegida(null)
    setCargos([])
    setFacturas([])
    setAviso('')
    setError('')
    setBuscando(nuevo === null)
    setTexto('')
  }

  function escribirBusqueda(valor: string) {
    setTexto(valor)
    setBuscando(true)
    setError('')
  }

  return (
    <>
      <PageHeader
        title="Facturas"
        subtitle="Sube el XML del CFDI y compáralo con el cargo del paciente"
      />
      <PageLayout
        recipe="detail"
        main={
          <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
            {elegida && <Cotejo factura={elegida} />}
            {!paciente ? (
              <Surface>
                <SectionHeader title="¿De qué paciente es la factura?" size="sm" />
                <input
                  type="search"
                  value={texto}
                  onChange={(e) => escribirBusqueda(e.target.value)}
                  placeholder="Nombre o teléfono"
                  maxLength={80}
                  className={`${campo} mt-4`}
                />
                {error && (
                  <div role="alert" className="mt-4">
                    <Chip tone="bad" size="md">{error}</Chip>
                  </div>
                )}
                {buscando && <p className="mt-4 text-text-2">Buscando…</p>}
                {!buscando && !error && pacientes.length === 0 && (
                  <p className="mt-4 text-text-2">Sin resultados. Prueba con otro nombre o teléfono.</p>
                )}
                <ul className="mt-4 grid gap-2">
                  {pacientes.map((p) => (
                    <li key={p.id}>
                      <Button variant="secondary" className="w-full justify-start" onClick={() => cambiarPaciente(p)}>
                        {p.nombre}
                      </Button>
                    </li>
                  ))}
                </ul>
              </Surface>
            ) : (
              <Surface>
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="text-text">
                    Paciente: <b className="font-display">{paciente.nombre}</b>
                  </p>
                  <Button variant="ghost" size="sm" onClick={() => cambiarPaciente(null)}>
                    Cambiar paciente
                  </Button>
                </div>
                <form onSubmit={subir} className="mt-6 grid gap-4">
                  <label className="grid gap-2 text-text">
                    Cargo que cubre esta factura
                    <select className={campo} value={cargoId} onChange={(e) => setCargoId(e.target.value)}>
                      <option value="">Sin cotejar (solo guardar)</option>
                      {cargos.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.origen_titulo} · {dinero(c.total_centavos)}
                        </option>
                      ))}
                    </select>
                  </label>
                  <label className="grid gap-2 text-text">
                    XML del CFDI (obligatorio)
                    <input type="file" accept=".xml,application/xml,text/xml" onChange={(e) => setXml(e.target.files?.[0] ?? null)} className="text-text-2" />
                  </label>
                  <label className="grid gap-2 text-text">
                    PDF de la factura (opcional)
                    <input type="file" accept="application/pdf,.pdf" onChange={(e) => setPdf(e.target.files?.[0] ?? null)} className="text-text-2" />
                  </label>
                  {error && (
                    <div role="alert">
                      <Chip tone="bad" size="md">{error}</Chip>
                    </div>
                  )}
                  {aviso && (
                    <div role="status">
                      <Chip tone="ok" size="md">{aviso}</Chip>
                    </div>
                  )}
                  <div>
                    <Button type="submit" disabled={!xml || enviando}>
                      {enviando ? 'Subiendo…' : 'Subir factura'}
                    </Button>
                  </div>
                </form>
              </Surface>
            )}
          </div>
        }
        aside={
          paciente && (
            <Surface>
              <SectionHeader title="Facturas registradas" size="sm" />
              {facturas.length === 0 && <p className="mt-4 text-text-2">Aún no hay facturas de este paciente.</p>}
              <ul className="mt-4 grid gap-2">
                {facturas.map((f, indice) => (
                  <li key={f.id}>
                    <button
                      type="button"
                      onClick={() => abrir(f.id)}
                      className="grid w-full grid-cols-[auto_1fr] items-center gap-x-3 gap-y-1 rounded-lg py-3 text-left hover:bg-surface-2 focus-visible:outline-2 focus-visible:outline-accent"
                    >
                      <span className="row-span-2 font-display text-2xl text-accent">{String(indice + 1).padStart(2, '0')}</span>
                      <span className="text-text">{dinero(f.total_centavos)}</span>
                      <span className="text-sm text-text-2">{dia(f.creada_en)}</span>
                    </button>
                  </li>
                ))}
              </ul>
            </Surface>
          )
        }
      />
    </>
  )
}
