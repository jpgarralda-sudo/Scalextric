import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  devtools: {
    // Remove this `apply` property to enable devtools for build as well
    apply: 'serve',
  },
  plugins: [react()],
  // The backend runs on 8001 (8000 is reserved by Windows on some machines)
  server: { proxy: { '/api': 'http://127.0.0.1:8001' } },
})
