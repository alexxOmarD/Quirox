import { UsersThree } from '@phosphor-icons/react'
import { useEffect, useState, type FormEvent } from 'react'
import { Button, Chip, PageHeader, PageLayout, SectionHeader, Surface } from '../../lib/ui'
import {
  ROLES,
  aceptar,
  cambiarRol,
  desactivar,
  invitar,
  listar,
  mensajeDe,
  tokenDeLaLiga,
  type Rol,
  type Usuario,
} from './datos'

// App.tsx pide estas exportaciones junto al componente (web/DESIGN.md §Shell).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Equipo'
export const icon = UsersThree
export const order = 80
/** La liga `#/invitacion/<token>` la abre quien aún no tiene cuenta: se muestra sin la barra de la app. */
export const publica = (hash: string) => tokenDeLaLiga(hash) !== null
/* eslint-enable react-refresh/only-export-components */

const entrada =
  'h-12 w-full rounded-lg border border-text-2 bg-surface-2 px-4 text-text placeholder:text-text-2 focus-visible:outline-2 focus-visible:outline-accent'

function AceptarInvitacion({ token }: { token: string }) {
  const [nombre, setNombre] = useState('')
  const [contrasena, setContrasena] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [lista, setLista] = useState(false)

  async function enviar(evento: FormEvent) {
    evento.preventDefault()
    setOcupado(true)
    setError(null)
    try {
      await aceptar(token, nombre, contrasena)
      setContrasena('')
      setLista(true)
    } catch (falla) {
      setError(mensajeDe(falla, 'aceptar'))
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
      <PageHeader title="Te invitaron a Quirox" subtitle="Crea tu cuenta para entrar al consultorio" />
      <PageLayout
        recipe="flow"
        main={
          <Surface>
            {lista ? (
              <div className="grid gap-4">
                <SectionHeader title="Tu cuenta está lista" action={<Chip tone="ok">Creada</Chip>} />
                <p className="text-text-2">Ya puedes iniciar sesión con tu correo y la contraseña que acabas de elegir.</p>
                <div>
                  <Button onClick={() => { window.location.hash = '#/' }}>Ir a la app</Button>
                </div>
              </div>
            ) : (
              <form onSubmit={(e) => void enviar(e)} className="grid gap-5">
                <SectionHeader title="Tus datos" />
                <label className="grid gap-1">
                  <span className="font-semibold">Tu nombre</span>
                  <input className={entrada} value={nombre} required maxLength={120} autoComplete="name"
                    onChange={(e) => setNombre(e.target.value)} />
                </label>
                <label className="grid gap-1">
                  <span className="font-semibold">Elige una contraseña</span>
                  <input className={entrada} type="password" value={contrasena} required maxLength={1024}
                    autoComplete="new-password" onChange={(e) => setContrasena(e.target.value)} />
                </label>
                {error && <p role="alert" className="text-bad">{error}</p>}
                <div>
                  <Button type="submit" disabled={ocupado || !nombre.trim() || !contrasena}>
                    {ocupado ? 'Creando…' : 'Crear mi cuenta'}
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

type Carga = { clave: number; usuarios: Usuario[] } | { clave: number; error: string }

function Equipo() {
  const [version, setVersion] = useState(0)
  const [carga, setCarga] = useState<Carga | null>(null)
  const [aviso, setAviso] = useState<string | null>(null)
  const [correo, setCorreo] = useState('')
  const [rol, setRol] = useState<Rol>('asistente')
  const [ocupado, setOcupado] = useState(false)
  const [liga, setLiga] = useState<string | null>(null)
  const [copiada, setCopiada] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    const control = new AbortController()
    listar(control.signal)
      .then((usuarios) => setCarga({ clave: version, usuarios }))
      .catch((falla: unknown) => {
        if (!control.signal.aborted) setCarga({ clave: version, error: mensajeDe(falla, 'usuarios') })
      })
    return () => control.abort()
  }, [version])

  const cargando = carga === null || carga.clave !== version

  async function accion(hacer: () => Promise<void>) {
    setAviso(null)
    try {
      await hacer()
      setVersion((v) => v + 1)
    } catch (falla) {
      setAviso(mensajeDe(falla, 'usuarios'))
    }
  }

  async function enviarInvitacion(evento: FormEvent) {
    evento.preventDefault()
    setOcupado(true)
    setError(null)
    setCopiada(false)
    try {
      setLiga((await invitar(correo, rol)).liga)
      setCorreo('')
    } catch (falla) {
      setError(mensajeDe(falla, 'invitar'))
    } finally {
      setOcupado(false)
    }
  }

  async function copiar() {
    if (!liga) return
    try {
      await navigator.clipboard.writeText(liga)
      setCopiada(true)
    } catch {
      setCopiada(false)
    }
  }

  return (
    <>
      <PageHeader title="Equipo" subtitle="Quién entra al consultorio y con qué rol" />
      <PageLayout
        recipe="list"
        main={
          <Surface>
            <SectionHeader title="Personas con acceso" />
            {aviso && <p role="alert" className="mt-3 text-bad">{aviso}</p>}
            {cargando ? (
              <p className="mt-4 text-text-2">Cargando…</p>
            ) : 'error' in carga ? (
              <div className="mt-4 grid gap-3">
                <p role="alert" className="text-bad">{carga.error}</p>
                <div><Button variant="secondary" size="sm" onClick={() => setVersion((v) => v + 1)}>Reintentar</Button></div>
              </div>
            ) : (
              <ul className="mt-2 divide-y divide-line">
                {carga.usuarios.map((u) => (
                  <li key={u.id} className="grid gap-3 py-4 md:grid-cols-[minmax(0,1fr)_auto] md:items-center">
                    <div className="min-w-0">
                      <p className="font-semibold break-words">{u.nombre}</p>
                      <p className="text-text-2 break-all">{u.correo}</p>
                    </div>
                    <div className="grid gap-2 md:flex md:items-center">
                      <div><Chip tone={u.activo ? 'neutral' : 'warn'}>{u.activo ? ROLES[u.rol] : 'Desactivado'}</Chip></div>
                      {u.activo && (
                        <div className="grid grid-cols-2 gap-2 md:flex">
                          <Button variant="secondary" size="sm"
                            onClick={() => void accion(() => cambiarRol(u.id, u.rol === 'medico' ? 'asistente' : 'medico'))}>
                            Hacer {u.rol === 'medico' ? 'asistente' : 'médico'}
                          </Button>
                          <Button variant="ghost" size="sm"
                            onClick={() => {
                              if (window.confirm(`¿Desactivar a ${u.nombre}? Se cierran sus sesiones y sus registros se conservan.`)) {
                                void accion(() => desactivar(u.id))
                              }
                            }}>
                            Desactivar
                          </Button>
                        </div>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </Surface>
        }
        aside={
          <Surface>
            <form onSubmit={(e) => void enviarInvitacion(e)} className="grid gap-4">
              <SectionHeader title="Invitar a alguien" />
              <label className="grid gap-1">
                <span className="font-semibold">Correo</span>
                <input className={entrada} type="email" value={correo} required maxLength={254} autoComplete="off"
                  onChange={(e) => setCorreo(e.target.value)} />
              </label>
              <label className="grid gap-1">
                <span className="font-semibold">Rol</span>
                <select className={entrada} value={rol} onChange={(e) => setRol(e.target.value as Rol)}>
                  <option value="asistente">{ROLES.asistente}</option>
                  <option value="medico">{ROLES.medico}</option>
                </select>
              </label>
              {error && <p role="alert" className="text-bad">{error}</p>}
              <div>
                <Button type="submit" disabled={ocupado || !correo.trim()}>
                  {ocupado ? 'Creando…' : 'Crear invitación'}
                </Button>
              </div>
              {liga && (
                <div className="grid gap-2 border-t border-line pt-4">
                  <p className="font-semibold">Comparte esta liga</p>
                  <p className="text-text-2">Sirve una sola vez y vence pronto. No se vuelve a mostrar.</p>
                  <p className="text-sm break-all">{liga}</p>
                  <div className="flex items-center gap-3">
                    <Button variant="secondary" size="sm" onClick={() => void copiar()}>Copiar liga</Button>
                    {copiada && <Chip tone="ok">Copiada</Chip>}
                  </div>
                </div>
              )}
            </form>
          </Surface>
        }
      />
    </>
  )
}

export default function Invitacion() {
  const token = tokenDeLaLiga(window.location.hash)
  return token ? <AceptarInvitacion token={token} /> : <Equipo />
}
