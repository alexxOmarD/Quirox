// Acceso a GET /api/ligas/{token} y POST /api/ligas/{token}/documentos (públicos: sin sesión).

export type Vista = {
  aviso: { version: number; texto: string }
  finalidades: string[]
  tipos_permitidos: string[]
}

export const TIPOS: { valor: string; nombre: string }[] = [
  { valor: 'poliza', nombre: 'Póliza de seguro' },
  { valor: 'constancia_fiscal', nombre: 'Constancia de situación fiscal' },
  { valor: 'identificacion', nombre: 'Identificación' },
  { valor: 'estudio', nombre: 'Estudio o resultado' },
  { valor: 'otro', nombre: 'Otro documento' },
]

export const MAXIMO_MB = 10

export class ErrorApi extends Error {
  estado: number

  constructor(estado: number) {
    super(`${estado}`)
    this.estado = estado
  }
}

/** El token de `#/liga-paciente/<token>`, o null si falta. */
export function tokenDeLaLiga(hash: string): string | null {
  const coincide = /^#\/liga-paciente\/([^/?#]+)/.exec(hash)
  if (!coincide) return null
  try {
    return decodeURIComponent(coincide[1])
  } catch {
    return null
  }
}

export async function verLiga(token: string, senal?: AbortSignal): Promise<Vista> {
  const respuesta = await fetch(`/api/ligas/${encodeURIComponent(token)}`, { signal: senal })
  if (!respuesta.ok) throw new ErrorApi(respuesta.status)
  return (await respuesta.json()) as Vista
}

export type Envio = { archivo: File; tipo: string; aviso: number; atencion: boolean; iaTerceros: boolean }

export async function subir(token: string, e: Envio): Promise<void> {
  const cuerpo = new FormData()
  cuerpo.append('archivo', e.archivo)
  cuerpo.append('tipo', e.tipo)
  cuerpo.append('aviso_version', String(e.aviso))
  cuerpo.append('finalidades', JSON.stringify([...(e.atencion ? ['atencion'] : []), ...(e.iaTerceros ? ['ia_terceros'] : [])]))
  const respuesta = await fetch(`/api/ligas/${encodeURIComponent(token)}/documentos`, { method: 'POST', body: cuerpo })
  if (!respuesta.ok) throw new ErrorApi(respuesta.status)
}

export function mensajeDe(falla: unknown): string {
  const estado = falla instanceof ErrorApi ? falla.estado : 0
  if (estado === 410) return 'Esta liga venció o ya no sirve. Pídele una nueva a tu consultorio.'
  if (estado === 413) return `El archivo es muy grande. El máximo es de ${MAXIMO_MB} MB.`
  if (estado === 415) return 'Solo se aceptan archivos PDF, JPG, PNG o WebP.'
  if (estado === 429) return 'Ya subiste muchos archivos. Espera un poco o avisa a tu consultorio.'
  if (estado === 422) return 'Revisa que el archivo no esté vacío y que hayas aceptado el aviso de privacidad.'
  return 'No se pudo subir el archivo. Intenta de nuevo.'
}
