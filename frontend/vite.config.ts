import { defineConfig } from 'vite'

export default defineConfig({
  server: { proxy: { '/api': process.env.CAMPUS_API_ORIGIN || 'http://127.0.0.1:8000' } },
})
