import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// Django serves the API and the admin on port 8000. Proxying keeps the app and
// the API on one origin, so session cookies and CSRF work without CORS.
const backend = 'http://127.0.0.1:8000'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      '/api': { target: backend, changeOrigin: true },
      '/admin': { target: backend, changeOrigin: true },
    },
  },
})
