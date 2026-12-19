import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

import { cloudflare } from "@cloudflare/vite-plugin";

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), 'BOOK_')
  const target = env.BOOK_API_PROXY_TARGET || 'http://127.0.0.1:8000'
  return {
    plugins: [react(), tailwindcss(), cloudflare()],
    server: {
      host: '127.0.0.1',
      strictPort: true,
      proxy: { '/api/v1': { target }, '/health': { target } },
    },
    preview: { host: '127.0.0.1', strictPort: true },
  };
})
