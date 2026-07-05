import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'
import { fileURLToPath } from 'url'

const backendProxy = {
  '/api': { target: 'http://127.0.0.1:8082', changeOrigin: true },
  '/ontology': { target: 'http://127.0.0.1:8082', changeOrigin: true },
  '/agents': { target: 'http://127.0.0.1:8084', changeOrigin: true },
  '/orchestrator': { target: 'http://127.0.0.1:8083', changeOrigin: true },
  '/workflow': { target: 'http://127.0.0.1:8083', changeOrigin: true },
}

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
    port: 5173,
    host: '0.0.0.0',
    proxy: backendProxy,
  },
  optimizeDeps: {
    include: ['dagre'],
  },
  // build 模式用 `vite preview` 提供静态产物，并复用同一套代理，
  // 让 /ontology /api /orchestrator /agents 仍能转发到 4 个后端
  preview: {
    port: 5173,
    strictPort: true,
    proxy: backendProxy,
  },
})
