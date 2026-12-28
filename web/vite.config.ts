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
    VitePWA({
      registerType: 'autoUpdate',
      manifest: {
        id: '/',
        name: 'Quirox',
        short_name: 'Quirox',
        description: 'Agenda, expedientes y cirugías de tu consultorio.',
        lang: 'es-MX',
        start_url: '/#/calendario',
        scope: '/',
        display: 'standalone',
        // --color-bg de src/index.css.
        background_color: '#eaf1f7',
        theme_color: '#eaf1f7',
        icons: [
          { src: '/icons/icono-192.png', sizes: '192x192', type: 'image/png' },
          { src: '/icons/icono-512.png', sizes: '512x512', type: 'image/png' },
          { src: '/icons/icono-recortable-512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
        ],
      },
      workbox: {
        // Las rutas de /api las responde el servidor, nunca el index.html de la app.
        navigateFallbackDenylist: [/^\/api\//],
        // Los avisos al teléfono (src/sw.ts). Si ese archivo cambia, sube el número para que los
        // aparatos lo pidan de nuevo.
        importScripts: ['avisos-sw.js?v=1'],
      },
    }),
  ],
  build: {
    rolldownOptions: {
      input: { index: 'index.html', 'avisos-sw': 'src/sw.ts' },
      // El service worker lo carga por su nombre; lo demás lleva huella.
      output: { entryFileNames: (e) => (e.name === 'avisos-sw' ? 'avisos-sw.js' : 'assets/[name]-[hash].js') },
    },
  },
  // El único .env vive en la raíz del repo.
  envDir: '..',
  server: { proxy: { '/api': { target: api, ws: true } } },
})
