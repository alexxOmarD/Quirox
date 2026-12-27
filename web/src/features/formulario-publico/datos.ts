// Acceso a POST /api/solicitudes (público: sin sesión ni cookie).

export type Campos = {
  nombre: string
  telefono: string
  motivo: string
  aseguradora: string
  atencion: boolean
  iaTerceros: boolean
  web: string
}

export type Creada = { folio: string; liga_whatsapp: string }

export class ErrorApi extends Error {
  estado: number
  espera: number | null

  constructor(estado: number, espera: number | null = null) {
    super(`${estado}`)
    this.estado = estado
    this.espera = espera
  }
}

export async function enviar(consultorio: string, c: Campos): Promise<Creada> {
  const respuesta = await fetch('/api/solicitudes', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      consultorio,
      nombre: c.nombre.trim(),
      telefono: c.telefono.trim(),
      motivo: c.motivo.trim(),
      aseguradora: c.aseguradora.trim() || null,
      consentimiento: { atencion: c.atencion, ia_terceros: c.iaTerceros },
      web: c.web,
    }),
  })
  if (!respuesta.ok) {
    const espera = Number(respuesta.headers.get('Retry-After'))
    throw new ErrorApi(respuesta.status, espera > 0 ? espera : null)
  }
  return (await respuesta.json()) as Creada
}

/** El consultorio de `#/formulario-publico/<consultorio>`, o null si falta o está mal escrito. */
export function consultorioDeLaLiga(hash: string): string | null {
  const coincide = /^#\/formulario-publico\/([^/?#]+)/.exec(hash)
  if (!coincide) return null
  try {
    return decodeURIComponent(coincide[1])
  } catch {
    return null
  }
}

export function mensajeDe(falla: unknown): string {
  const estado = falla instanceof ErrorApi ? falla.estado : 0
  if (estado === 429) {
    const minutos = falla instanceof ErrorApi && falla.espera ? Math.ceil(falla.espera / 60) : null
    return `Enviaste varias solicitudes seguidas. Intenta de nuevo${minutos ? ` en unos ${minutos} min` : ' en un momento'}.`
  }
  if (estado === 404) return 'No encontramos este consultorio. Revisa la liga que te dieron.'
  if (estado === 503) return 'Este consultorio aún no puede recibir solicitudes por aquí. Llámanos o escríbenos por WhatsApp.'
  if (estado === 422) return 'Revisa los datos y acepta el aviso de privacidad para continuar.'
  return 'No se pudo enviar. Intenta de nuevo en un momento.'
}
