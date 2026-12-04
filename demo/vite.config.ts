import { defineConfig } from 'vite'

export default defineConfig({
  // GitHub Pages 部署在子路径 /campus-errand/ 下，资源与路由需带此前缀
  base: '/campus-errand/',
  server: {
    host: '0.0.0.0',
    allowedHosts: true,
    proxy: { '/api': process.env.CAMPUS_API_ORIGIN || 'http://127.0.0.1:8000' },
  },
  preview: {
    host: '0.0.0.0',
    allowedHosts: true,
  },
})
