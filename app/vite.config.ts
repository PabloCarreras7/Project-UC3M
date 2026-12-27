import path from "node:path"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": path.resolve(__dirname, "./src") } },
  // El mapa y los gráficos se cargan al abrir su pestaña: sin esto, Vite recargaría la página.
  optimizeDeps: { include: ["recharts", "maplibre-gl"] },
  server: { port: 5180, strictPort: true, proxy: { "/api": "http://127.0.0.1:8001" } },
})
