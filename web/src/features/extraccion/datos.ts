// Acceso a /api/documentos/{id}/extraer y /api/extracciones/{id}/resolver (QRX-020, spec 002 E1–E11).
// Lo que llega es una propuesta: nada se guarda hasta que la asistente la acepta (E5).

export const CAMPOS_FISCAL = [
  { campo: 'rfc', etiqueta: 'RFC' },
  { campo: 'razon_social', etiqueta: 'Razón social' },
  { campo: 'regimen', etiqueta: 'Régimen fiscal' },
  { campo: 'cp', etiqueta: 'Código postal' },
] as const

export const CAMPOS_POLIZA = [
  { campo: 'aseguradora', etiqueta: 'Aseguradora' },
  { campo: 'numero_poliza', etiqueta: 'Número de póliza' },
] as const

export type Campo = (typeof CAMPOS_FISCAL)[number]['campo'] | (typeof CAMPOS_POLIZA)[number]['campo']
export type Propuesta = Partial<Record<Campo, string | null>>
export type Extraido = { solicitud_ia_id: string; propuesta: Propuesta }

/** Cualquier respuesta que no es una propuesta: la pantalla deja la captura manual. */
export class FalloExtraccion extends Error {
  estado: number

  constructor(estado: number) {
    super(`${estado}`)
    this.estado = estado
  }
}

export async function extraer(documentoId: string): Promise<Extraido> {
  const respuesta = await fetch(`/api/documentos/${documentoId}/extraer`, {
    method: 'POST',
    credentials: 'same-origin',
  })
  if (!respuesta.ok) throw new FalloExtraccion(respuesta.status)
  return (await respuesta.json()) as Extraido
}

export async function resolver(
  solicitudId: string,
  accion: 'aceptar' | 'descartar',
  campos: Propuesta,
): Promise<void> {
  const respuesta = await fetch(`/api/extracciones/${solicitudId}/resolver`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ accion, campos }),
    credentials: 'same-origin',
  })
  if (!respuesta.ok) throw new FalloExtraccion(respuesta.status)
}

export function mensajeDe(falla: unknown): string {
  if (!(falla instanceof FalloExtraccion)) return 'Sin conexión. Captura los datos a mano.'
  switch (falla.estado) {
    case 403:
      return 'Tu rol no puede extraer o aceptar este documento.'
    case 409:
      return 'El documento no está listo o la propuesta ya se resolvió. Recarga y vuelve a intentar.'
    case 422:
      return 'Faltan datos o no son válidos. Revisa los campos: no se guardó nada.'
    default:
      return 'No se pudo completar. Captura los datos a mano.'
  }
}
