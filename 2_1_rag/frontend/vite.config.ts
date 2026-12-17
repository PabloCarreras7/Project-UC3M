import path from "node:path"
import { defineConfig } from "vite"
import react from "@vitejs/plugin-react"
import tailwindcss from "@tailwindcss/vite"

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  // Se cargan a mitad de una conversación: si Vite las descubriera entonces, recargaría la página.
  optimizeDeps: { include: ["recharts", "maplibre-gl"] },
  server: {
    proxy: {
      "/chat": "http://127.0.0.1:8000",
      "/health": "http://127.0.0.1:8000",
      "/partes": "http://127.0.0.1:8000",
      "/documentos": "http://127.0.0.1:8000",
    },
  },
})
