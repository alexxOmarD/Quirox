import { useEffect, useRef, useState, type FormEvent } from 'react'
import { entrar, ErrorEntrada, salir, useHayEscrito } from '../../lib/sesion'
import { Button, SectionHeader, Surface } from '../../lib/ui'
import { TextoPerdido } from './TextoPerdido'

const entrada =
  'h-12 w-full rounded-lg border border-text-2 bg-surface-2 px-4 text-text placeholder:text-text-2 focus-visible:outline-2 focus-visible:outline-accent'
// El servidor tira el boleto a los 5 códigos equivocados: seguir intentando ya no serviría.
const INTENTOS = 5

function mensajeDe(falla: unknown, paso: 'contrasena' | 'codigo'): string {
  const { estado, espera } = falla instanceof ErrorEntrada ? falla : new ErrorEntrada(0)
  if (estado === 0) return 'No hay conexión. Revisa tu internet e inténtalo de nuevo.'
  if (estado === 429) {
    const minutos = Math.max(1, Math.ceil(espera / 60))
    return `Demasiados intentos. Espera ${minutos === 1 ? '1 minuto' : `${minutos} minutos`} antes de volver a probar.`
  }
  // No se dice cuál de los dos falló: revelaría qué correos tienen cuenta.
  if (paso === 'contrasena' && (estado === 401 || estado === 422)) return 'El correo o la contraseña no son correctos.'
  if (paso === 'codigo' && (estado === 401 || estado === 422)) return 'El código no es correcto o ya venció. Escribe el que ves ahora.'
  return 'No se pudo entrar. Inténtalo de nuevo en un momento.'
}

/** `vencida`: se muestra encima de la pantalla que se estaba usando. */
export function Entrada({ vencida = false }: { vencida?: boolean }) {
  const [boleto, setBoleto] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [falloSalir, setFalloSalir] = useState(false)
  const hayEscrito = useHayEscrito()
  const pagina = useRef<HTMLElement>(null)

  async function irse() {
    setFalloSalir(false)
    setFalloSalir((await salir(true)) !== 'listo')
  }

  return (
    <main ref={pagina} className="mx-auto grid min-h-dvh w-full max-w-md content-center gap-6 px-4 py-8">
      <p className="flex items-center gap-3 font-display text-3xl">
        <span aria-hidden className="size-5 rounded-full bg-accent" />
        Quirox
      </p>
      <TextoPerdido alQuitar={() => pagina.current?.querySelector('input')?.focus()} />
      <Surface>
        {boleto === null ? (
          <Contrasena
            vencida={vencida} error={error} alFallar={setError}
            alPedirCodigo={(b) => { setError(null); setBoleto(b) }}
          />
        ) : (
          <Codigo boleto={boleto} error={error} alFallar={setError} alVolver={(motivo) => { setBoleto(null); setError(motivo) }} />
        )}
      </Surface>
      {vencida && (
        <div className="grid justify-items-start gap-2">
          <Button variant="ghost" onClick={() => void irse()}>{hayEscrito ? 'Cerrar sesión sin guardar' : 'Cerrar sesión'}</Button>
          {falloSalir && <p role="alert" className="font-semibold text-bad">No se pudo cerrar la sesión. Revisa tu conexión.</p>}
        </div>
      )}
      {boleto === null && (
        <p className="text-text-2">¿Olvidaste tu contraseña? Pídele a quien administra Quirox en tu consultorio que la cambie.</p>
      )}
    </main>
  )
}

type PropsContrasena = {
  vencida: boolean
  error: string | null
  alFallar: (mensaje: string | null) => void
  alPedirCodigo: (boleto: string) => void
}

function Contrasena({ vencida, error, alFallar, alPedirCodigo }: PropsContrasena) {
  const [correo, setCorreo] = useState('')
  const [contrasena, setContrasena] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const primero = useRef<HTMLInputElement>(null)
  const hayEscrito = useHayEscrito()
  useEffect(() => primero.current?.focus(), [])

  async function enviar(evento: FormEvent) {
    evento.preventDefault()
    if (ocupado) return
    setOcupado(true)
    alFallar(null)
    try {
      const boleto = await entrar({ correo: correo.trim(), contrasena })
      setContrasena('')
      if (boleto) alPedirCodigo(boleto)
    } catch (falla) {
      alFallar(mensajeDe(falla, 'contrasena'))
    } finally {
      setOcupado(false)
    }
  }

  return (
    <form method="post" onSubmit={(e) => void enviar(e)} className="grid gap-5">
      <div>
        <SectionHeader title={vencida ? 'Tu sesión terminó' : 'Entra a tu consultorio'} />
        {vencida && <p className="text-text-2">Vuelve a entrar con tu cuenta para seguir donde estabas. Lo que escribías sigue ahí.</p>}
        {vencida && hayEscrito && <p id="sin-guardar" className="mt-2 font-semibold">Hay algo sin guardar. Si entra otra persona, se pierde.</p>}
      </div>
      <label className="grid gap-1">
        <span className="font-semibold">Correo</span>
        <input
          ref={primero} aria-describedby="texto-perdido sin-guardar" className={entrada} type="email" name="correo" autoComplete="username" autoCapitalize="none"
          spellCheck={false} required maxLength={254} value={correo} onChange={(e) => setCorreo(e.target.value)}
        />
      </label>
      <label className="grid gap-1">
        <span className="font-semibold">Contraseña</span>
        <input
          className={entrada} type="password" name="contrasena" autoComplete="current-password"
          required maxLength={1024} value={contrasena} onChange={(e) => setContrasena(e.target.value)}
        />
      </label>
      {error && <p role="alert" className="font-semibold text-bad">{error}</p>}
      <Button type="submit" disabled={ocupado}>{ocupado ? 'Entrando…' : 'Entrar'}</Button>
    </form>
  )
}

type PropsCodigo = {
  boleto: string
  error: string | null
  alFallar: (mensaje: string | null) => void
  alVolver: (motivo: string | null) => void
}

function Codigo({ boleto, error, alFallar, alVolver }: PropsCodigo) {
  const [codigo, setCodigo] = useState('')
  const [respaldo, setRespaldo] = useState(false)
  const [ocupado, setOcupado] = useState(false)
  const fallos = useRef(0)
  const campo = useRef<HTMLInputElement>(null)
  useEffect(() => campo.current?.focus(), [respaldo])

  async function enviar(evento: FormEvent) {
    evento.preventDefault()
    if (ocupado) return
    setOcupado(true)
    alFallar(null)
    try {
      await entrar({ boleto, codigo: codigo.trim() })
    } catch (falla) {
      if (falla instanceof ErrorEntrada && falla.estado === 401 && ++fallos.current >= INTENTOS) {
        alVolver('Fueron demasiados códigos equivocados. Escribe tu contraseña otra vez.')
        return
      }
      // El bloqueo dura más que este paso: al terminar habrá que empezar por la contraseña.
      if (falla instanceof ErrorEntrada && falla.estado === 429) return alVolver(mensajeDe(falla, 'codigo'))
      alFallar(mensajeDe(falla, 'codigo'))
      setCodigo('')
      campo.current?.focus()
    } finally {
      setOcupado(false)
    }
  }

  return (
    <form method="post" onSubmit={(e) => void enviar(e)} className="grid gap-5">
      <div>
        <SectionHeader title={respaldo ? 'Código de respaldo' : 'Código de verificación'} />
        <p className="text-text-2">
          {respaldo ? 'Escribe uno de los códigos que guardaste al activar la verificación. Cada uno sirve una vez.' : 'Escribe los 6 dígitos que muestra tu app de autenticación.'}
        </p>
      </div>
      <label className="grid gap-1">
        <span className="font-semibold">Código</span>
        {/* `key`: el teclado del celular no cambia de números a letras en el mismo campo. */}
        <input
          key={String(respaldo)} ref={campo} className={entrada} name="codigo" required value={codigo}
          autoComplete={respaldo ? 'off' : 'one-time-code'} inputMode={respaldo ? 'text' : 'numeric'}
          autoCapitalize="none" spellCheck={false} maxLength={respaldo ? 32 : 6}
          onChange={(e) => setCodigo(e.target.value)}
        />
      </label>
      {error && <p role="alert" className="font-semibold text-bad">{error}</p>}
      <Button type="submit" disabled={ocupado}>{ocupado ? 'Entrando…' : 'Entrar'}</Button>
      <div className="flex flex-wrap gap-2">
        <Button variant="ghost" size="sm" disabled={ocupado} onClick={() => { setCodigo(''); alFallar(null); setRespaldo(!respaldo) }}>
          {respaldo ? 'Usar la app' : 'Usar un código de respaldo'}
        </Button>
        <Button variant="ghost" size="sm" disabled={ocupado} onClick={() => alVolver(null)}>Volver</Button>
      </div>
    </form>
  )
}
