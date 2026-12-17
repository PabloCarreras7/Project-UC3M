export type Stats = { columns: string[]; rows: string[][] }

/** Caja en fracciones de la página: izquierda, arriba, derecha, abajo. */
export type Rect = [number, number, number, number]

export type Visor = {
  doc: string
  paginas: number
  literal: boolean
  texto: string
  marcas: { pagina: number; rects: Rect[] }[]
}

export type Cita = {
  fuente: string
  anio: number | null
  audiencia: string
  pagina: number
  url: string
  visor?: Visor | null
}

export type Paso = Cita & { paso: string }

export type GraficoDatos = {
  titulo: string
  tipo: "barras" | "lineas" | "sectores"
  unidad: string
  eje: string
  series: string[]
  filas: { grupo: string; valores: number[] }[]
}

export type MapaDatos = {
  titulo: string
  criterio: string
  partes: string[]
  sin_situar: number
}

export type Parte = {
  numero: string
  lon: number
  lat: number
  lugar: string
  aproximado: boolean
  fecha: string
  hora: string
  carretera: string | null
  tipo_via: string | null
  ubicacion: string | null
  tipo_accidente: string | null
  tipo_colision: string | null
  estado_firme: string | null
  circulacion: string | null
  vehiculos_implicados: number | null
  motos_implicadas: number | null
  pesados_implicados: number | null
  heridos_leves: number | null
  heridos_graves: number | null
  victimas_mortales: number | null
  descripcion: string | null
  grave: boolean
  foto: string
}
