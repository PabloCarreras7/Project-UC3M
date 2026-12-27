import type { Distrito } from "@/lib/api"
import { decimal, entero } from "@/lib/formato"

export type Metrica =
  | "por_1000"
  | "tiempo"
  | "alta"
  | "grupo"
  | "renta"
  | "mayores"
  | "vulnerabilidad"

type Definicion = {
  id: Metrica
  nombre: string
  valor: (distrito: Distrito) => number | null
  texto: (valor: number) => string
}

export const METRICAS: Definicion[] = [
  { id: "por_1000", nombre: "Activaciones por 1.000 habitantes", valor: (d) => d.por_1000, texto: (v) => decimal(v) },
  { id: "tiempo", nombre: "Tiempo de respuesta (mediana)", valor: (d) => d.tiempo, texto: (v) => `${decimal(v)} min` },
  { id: "alta", nombre: "Activaciones de prioridad alta", valor: (d) => d.alta, texto: (v) => `${decimal(v)} %` },
  { id: "grupo", nombre: "Grupo socio-sanitario", valor: (d) => d.por_1000, texto: (v) => decimal(v) },
  { id: "renta", nombre: "Renta media por hogar", valor: (d) => d.renta, texto: (v) => `${entero(v)} €` },
  { id: "mayores", nombre: "Mayores de 65 años", valor: (d) => d.mayores, texto: (v) => `${decimal(v)} %` },
  { id: "vulnerabilidad", nombre: "Índice de vulnerabilidad", valor: (d) => d.vulnerabilidad, texto: (v) => decimal(v, 2) },
]

export const metrica = (id: Metrica) => METRICAS.find((item) => item.id === id)!

/** Un solo tono, de claro a oscuro: más oscuro es más. */
export const RAMPA = ["#cce3fd", "#9dc8f7", "#6aabf1", "#257de0", "#0f4a96"]
export const COLOR_GRUPO = ["#257de0", "#f47230", "#00b894"]
export const SIN_DATO = "#f4f4f5"

/** Color de cada distrito: su grupo o, en las demás métricas, su quinto dentro de los 21. */
export const pintar = (distritos: Distrito[], id: Metrica | "accidentes"): Map<number, string> => {
  if (id === "accidentes") return new Map()
  if (id === "grupo") return new Map(distritos.map((d) => [d.id, COLOR_GRUPO[d.grupo]]))
  const { valor } = metrica(id)
  const ordenados = distritos
    .map((d) => valor(d))
    .filter((v): v is number => v !== null)
    .sort((a, b) => a - b)
  return new Map(
    distritos.map((d) => {
      const v = valor(d)
      if (v === null || ordenados.length === 0) return [d.id, SIN_DATO]
      const puesto = ordenados.lastIndexOf(v) / Math.max(1, ordenados.length - 1)
      return [d.id, RAMPA[Math.min(RAMPA.length - 1, Math.floor(puesto * RAMPA.length))]]
    }),
  )
}
