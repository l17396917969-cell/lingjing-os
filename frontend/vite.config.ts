import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { fileURLToPath } from 'url'

export default defineConfig({
  plugins: [
    tailwindcss(),
    react(),
  ],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    proxy: {
      '/api': {
        target: 'http://127.0.0.1:8082',
        changeOrigin: true,
      },
      '/ontology': {
        target: 'http://127.0.0.1:8082',
        changeOrigin: true,
      },
      '/agents': {
        target: 'http://127.0.0.1:8084',
        changeOrigin: true,
      },
      '/orchestrator': {
        target: 'http://127.0.0.1:8083',
        changeOrigin: true,
      },
    },
  },
})
