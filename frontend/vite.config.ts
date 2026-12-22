import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// La web llama a /api y Vite lo reenvía a la API (uvicorn, puerto 8000): el navegador habla
// con un solo origen y no hace falta CORS. API_URL cambia la dirección de la API si hace falta.
const api = {
  '/api': {
    target: process.env.API_URL ?? 'http://127.0.0.1:8000',
    changeOrigin: true,
    rewrite: (ruta: string) => ruta.replace(/^\/api/, ''),
  },
}

export default defineConfig({
  plugins: [react()],
  server: { proxy: api },
  preview: { proxy: api },
})
