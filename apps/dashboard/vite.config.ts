import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Tableau de bord mairie — port 5173. /api est redirigé vers l'API FastAPI (port 8000).
export default defineConfig({
  plugins: [react()],
  // MapLibre (v5+) charge son worker par URL relative : ne pas le pré-empaqueter.
  optimizeDeps: { exclude: ['maplibre-gl'] },
  server: {
    port: 5173,
    strictPort: true,
    proxy: { '/api': 'http://localhost:8000' },
    allowedHosts: ['.ngrok-free.app', '.ngrok-free.dev', '.ngrok.app', '.ngrok.io', '.trycloudflare.com'],
  },
  preview: {
    proxy: { '/api': 'http://localhost:8000' },
    allowedHosts: ['.ngrok-free.app', '.ngrok-free.dev', '.ngrok.app', '.ngrok.io', '.trycloudflare.com'],
  },
})
