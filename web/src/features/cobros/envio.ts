import { useRef, useState } from 'react'
import { ErrorApi, mensaje } from './datos'

/**
 * Un envío que puede repetirse sin duplicar: la llave nace con el formulario y solo cambia al
 * terminar bien. Si la respuesta se pierde, reintentar manda la misma llave.
 */
export function useEnvio(alTerminar: () => void, alDudar: () => void) {
  const llave = useRef<string>(crypto.randomUUID())
  const [enviando, setEnviando] = useState(false)
  const [error, setError] = useState('')

  async function enviar(accion: (llave: string) => Promise<unknown>) {
    if (enviando) return
    setEnviando(true)
    setError('')
    try {
      await accion(llave.current)
      llave.current = crypto.randomUUID()
      alTerminar()
    } catch (falla) {
      setError(mensaje(falla))
      // Pudo haberse registrado: la cuenta se vuelve a pedir para que se vea lo real.
      if (falla instanceof ErrorApi && (falla.dudoso || falla.estado === 409)) alDudar()
    } finally {
      setEnviando(false)
    }
  }

  return { enviar, enviando, error, setError }
}
