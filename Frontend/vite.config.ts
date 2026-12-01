import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    // Same-origin API in dev: session and CSRF cookies work without CORS.
    proxy: { '/api': { target: 'http://127.0.0.1:8000' } },
  },
})
