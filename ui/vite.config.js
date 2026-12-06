import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The production build is served by FastAPI from src/kit/static.
export default defineConfig({
  plugins: [react()],
  build: {
    outDir: '../src/kit/static',
    emptyOutDir: true,
  },
  server: {
    proxy: { '/api': 'http://127.0.0.1:8710' },
  },
})
