// Acceso a /api/2fa. Aparte de `api()` porque aquí hace falta distinguir el código de estado.

export type Activacion = { clave: string; uri: string; matriz: boolean[][] }

export class ErrorApi extends Error {
  estado: number

  constructor(estado: number) {
    super(`${estado}`)
    this.estado = estado
  }
}

async function enviar<T>(ruta: string, cuerpo?: object): Promise<T> {
  const respuesta = await fetch(`/api/2fa${ruta}`, {
    method: 'POST',
    credentials: 'same-origin',
    headers: cuerpo ? { 'Content-Type': 'application/json' } : undefined,
    body: cuerpo ? JSON.stringify(cuerpo) : undefined,
  })
  if (!respuesta.ok) throw new ErrorApi(respuesta.status)
  return (await respuesta.json()) as T
}

export function iniciar(): Promise<Activacion> {
  return enviar<Activacion>('/iniciar')
}

export async function activar(contrasena: string, codigo: string): Promise<string[]> {
  const { respaldo } = await enviar<{ respaldo: string[] }>('/activar', { contrasena, codigo })
  return respaldo
}

export function mensajeDe(falla: unknown, alActivar: boolean): string {
  const estado = falla instanceof ErrorApi ? falla.estado : 0
  if (estado === 409) return 'La verificación en dos pasos ya está activa en tu cuenta.'
  if (estado === 503) return 'La verificación en dos pasos no está disponible por ahora. Avisa a quien administra Quirox.'
  if (estado === 429) return 'Demasiados intentos. Espera unos minutos antes de volver a probar.'
  if (alActivar && estado === 403) return 'La contraseña no es correcta.'
  if (alActivar && estado === 401) return 'El código no es correcto. Escribe el que muestra tu app ahora.'
  if (estado === 401) return 'Tu sesión terminó. Inicia sesión de nuevo.'
  return 'No se pudo completar. Inténtalo de nuevo.'
}
