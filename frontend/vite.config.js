import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

export default defineConfig({
  plugins: [react()],
  server: {
    port: 6003,
    host: true,
    proxy: {
      '/api': 'http://localhost:8080',
    },
  },
  build: {
    outDir: '../dist',
  },
})
