import { House } from '@phosphor-icons/react'
import Landing from './Landing'

// App.tsx carga esta carpeta como pestaña (title, icon, order) y `export default`.
// `publica`: quien abre #/landing la ve sin la barra de la app (App.tsx).
/* eslint-disable react-refresh/only-export-components */
export const title = 'Inicio'
export const icon = House
export const order = 0
export const publica = (hash: string) => hash.startsWith('#/landing')
export default Landing
/* eslint-enable react-refresh/only-export-components */
