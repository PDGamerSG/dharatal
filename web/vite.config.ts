import { resolve } from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

// The review API runs on port 8000 (`dharatal serve`); the dev server proxies to it.
// DHARATAL_API points the dev server at another API, such as the hosted one, to work on pages with real data.
const API = process.env.DHARATAL_API ?? "http://127.0.0.1:8000"
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": resolve(import.meta.dirname, "./src"),
    },
  },
  server: {
    proxy: {
      "/api": { target: API, changeOrigin: true },
    },
  },
})
