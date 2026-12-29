import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// In development the app runs on :5173 and the API on :8000. Forwarding /api makes them look like one
// address to the browser, exactly as in production (where FastAPI serves both), so the session cookie
// and relative URLs behave the same way. Set VITE_BACKEND if the backend is elsewhere.
const backend = process.env.VITE_BACKEND ?? 'http://127.0.0.1:8000'

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: { '/api': { target: backend } },
  },
})
