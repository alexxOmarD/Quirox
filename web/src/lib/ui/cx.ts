/** Une clases sin valores vacíos. */
export function cx(...partes: (string | false | null | undefined)[]): string {
  return partes.filter(Boolean).join(' ')
}

export type Tono = 'neutral' | 'ok' | 'warn' | 'bad' | 'accent'
export type Tamano = 'sm' | 'md'
