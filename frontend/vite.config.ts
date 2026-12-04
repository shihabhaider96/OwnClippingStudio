import { fileURLToPath, URL } from 'node:url'
import vue from '@vitejs/plugin-vue'
import { defineConfig } from 'vitest/config'

/** The local FastAPI backend (it only listens on 127.0.0.1); `OWNCLIPPING_PORT` moves it. */
const BACKEND_URL = `http://127.0.0.1:${process.env.OWNCLIPPING_PORT ?? '8000'}`

export default defineConfig({
  plugins: [vue()],
  resolve: {
    alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
  },
  server: {
    host: '127.0.0.1',
    port: 5173,
    // The start script opens this address, so Vite must not quietly move to another port.
    strictPort: true,
    // SSE streams go through the same proxy, so the frontend only ever talks to one origin.
    proxy: { '/api': { target: BACKEND_URL, changeOrigin: false } },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    include: ['src/**/*.test.ts'],
    setupFiles: ['src/test-setup.ts'],
  },
})
