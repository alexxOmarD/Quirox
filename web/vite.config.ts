import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

// En desarrollo /api va a FastAPI; en producción FastAPI sirve web/dist (un solo proceso).
const api = `http://127.0.0.1:${process.env.UAK_PORT ?? 8000}`

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    // Manifiesto, iconos y caché se afinan en QRX-027.
    VitePWA({
      registerType: 'autoUpdate',
      manifest: { name: 'Quirox', lang: 'es-MX' },
      // Las rutas de /api las responde el servidor, nunca el index.html de la app.
      workbox: { navigateFallbackDenylist: [/^\/api\//] },
    }),
  ],
  // El único .env vive en la raíz del repo.
  envDir: '..',
  server: { proxy: { '/api': { target: api, ws: true } } },
})
