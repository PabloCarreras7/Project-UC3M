import * as maplibregl from "maplibre-gl"
import type { StyleSpecification } from "maplibre-gl"
import "maplibre-gl/dist/maplibre-gl.css"
import urlTrabajador from "maplibre-gl/dist/maplibre-gl-worker.mjs?url"
import { pedir } from "@/lib/api"
import type { Parte } from "@/lib/tipos"

// Vite mueve la biblioteca de sitio y su trabajador deja de encontrarse por ruta relativa.
maplibregl.setWorkerUrl(urlTrabajador)

const ESTILO = "https://tiles.openfreemap.org/styles/positron"
export const MADRID: [number, number] = [-3.695, 40.435]
export const COLOR_ACCIDENTE = "#257de0"
export const COLOR_GRAVE = "#dc3c3d"
export const COLOR_BASE = "#101623"
export const COLOR_HOSPITAL = "#d81f2e"

export const TEXTOS_MAPA = {
  "CooperativeGesturesHandler.WindowsHelpText": "Usa Ctrl y la rueda para acercar el mapa",
  "CooperativeGesturesHandler.MacHelpText": "Usa ⌘ y la rueda para acercar el mapa",
  "CooperativeGesturesHandler.MobileHelpText": "Usa dos dedos para mover el mapa",
  "NavigationControl.ZoomIn": "Acercar",
  "NavigationControl.ZoomOut": "Alejar",
}

type Pieza = { d: string; relleno?: string; trazo?: string; grosor?: number }

/** Insignias de los sitios del mapa, en una caja de 20 × 20. Las comparten el mapa y la leyenda. */
export const INSIGNIAS: Record<"hospital" | "base", { nombre: string; color: string; piezas: Pieza[] }> = {
  hospital: {
    nombre: "Hospital",
    color: COLOR_HOSPITAL,
    piezas: [{ d: "M7 6v8M13 6v8M7 10h6", trazo: "#ffffff", grosor: 2.2 }],
  },
  // Una ambulancia: carrocería, cruz, ventanilla y ruedas.
  base: {
    nombre: "Base del SAMUR",
    color: COLOR_BASE,
    piezas: [
      { d: "M4.6 6.2h6.6a.7.7 0 0 1 .7.7v1.2h1.9a.9.9 0 0 1 .75.4l1.5 2.3a.9.9 0 0 1 .15.5v1.4a.7.7 0 0 1-.7.7H4.6a.7.7 0 0 1-.7-.7V6.9a.7.7 0 0 1 .7-.7z", relleno: "#ffffff" },
      { d: "M7.9 7.7v3.6M6.1 9.5h3.6", trazo: COLOR_BASE, grosor: 1.3 },
      { d: "M12.7 9.2h.9l1.1 1.8h-2z", relleno: COLOR_BASE },
      { d: "M5.4 13.4a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0-3 0zM11.7 13.4a1.5 1.5 0 1 0 3 0a1.5 1.5 0 1 0-3 0z", relleno: "#ffffff", trazo: COLOR_BASE, grosor: 0.9 },
    ],
  },
}

/** Dibuja una insignia como imagen del mapa, con filo blanco para que resalte sobre cualquier distrito. */
export const dibujarInsignia = (cual: keyof typeof INSIGNIAS, escala = 4) => {
  const lado = 20 * escala
  const lienzo = document.createElement("canvas")
  lienzo.width = lienzo.height = lado
  const c = lienzo.getContext("2d")!
  c.scale(escala, escala)
  c.beginPath()
  c.roundRect(0.5, 0.5, 19, 19, 6)
  c.fillStyle = "#ffffff"
  c.fill()
  c.beginPath()
  c.roundRect(2, 2, 16, 16, 4.5)
  c.fillStyle = INSIGNIAS[cual].color
  c.fill()
  c.lineCap = "round"
  for (const { d, relleno, trazo, grosor = 1 } of INSIGNIAS[cual].piezas) {
    const camino = new Path2D(d)
    if (relleno) {
      c.fillStyle = relleno
      c.fill(camino)
    }
    if (trazo) {
      c.lineWidth = grosor
      c.strokeStyle = trazo
      c.stroke(camino)
    }
  }
  return c.getImageData(0, 0, lado, lado)
}

/** Deja el mapa en blanco: fondo, parques y edificios sin color, con el agua y las vías en gris. */
const enBlanco = (estilo: StyleSpecification): StyleSpecification => ({
  ...estilo,
  layers: estilo.layers.map((capa) => {
    if (capa.type === "background") return { ...capa, paint: { "background-color": "#ffffff" } }
    if (capa.type === "fill" && !/water/.test(capa.id)) {
      return { ...capa, paint: { "fill-color": "#fafafa", "fill-opacity": 0.6 } }
    }
    return capa
  }),
})

// El estilo y los partes se piden una vez y sirven para todos los mapas de la aplicación.
let estilo: Promise<StyleSpecification> | null = null
let partes: Promise<Parte[]> | null = null

export const estiloBlanco = () => {
  estilo ??= pedir<StyleSpecification>(ESTILO)
    .then(enBlanco)
    .catch((error: unknown) => {
      estilo = null
      throw error
    })
  return estilo
}

export const partesSituados = () => {
  partes ??= pedir<Parte[]>("/api/partes").catch((error: unknown) => {
    partes = null
    throw error
  })
  return partes
}

export { maplibregl }
