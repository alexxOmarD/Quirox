import { House } from '@phosphor-icons/react'
import Landing from './Landing'

// App.tsx carga esta carpeta como pestaña (title, icon, order) y `export default`.
// Montarla en la raíz pública requiere App.tsx tras mergear QRX-045 (followup).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Inicio'
export const icon = House
export const order = 0
export default Landing
/* eslint-enable react-refresh/only-export-components */
