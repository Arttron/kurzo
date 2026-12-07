import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

const buildFile = process.env.KIT_BUILD_CONFIG
  ? resolve(process.env.KIT_BUILD_CONFIG)
  : resolve(import.meta.dirname, '../src/kit/build.json')
const kitBuild = JSON.parse(readFileSync(buildFile, 'utf8'))

// The production build is served by FastAPI from src/kit/static.
export default defineConfig({
  plugins: [react()],
  define: {
    __KIT_BUILD__: JSON.stringify(kitBuild),
  },
  build: {
    outDir: '../src/kit/static',
    emptyOutDir: true,
  },
  server: {
    proxy: { '/api': 'http://127.0.0.1:8710' },
  },
})
