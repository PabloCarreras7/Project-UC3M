import { useEffect, useState } from "react"

export type Filtros = {
  distrito: number | null
  mes: number | null
  categoria: string | null
  franja: string | null
}

/** Las franjas del modelo de volumen: [desde, hasta) en horas. */
export const HORAS_FRANJA: Record<string, [number, number]> = {
  madrugada: [0, 6],
  manana: [6, 12],
  tarde: [12, 18],
  noche: [18, 24],
}

export type Opciones = {
  distritos: { id: number; nombre: string }[]
  meses: { id: number; nombre: string }[]
  categorias: string[]
  franjas: { id: string; nombre: string }[]
  grupos: string[]
}

export type Distrito = {
  id: number
  nombre: string
  activaciones: number
  por_1000: number
  tiempo: number | null
  alta: number | null
  renta: number
  mayores: number
  vulnerabilidad: number
  poblacion: number
  grupo: number
  /** Categoría de emergencia más frecuente. */
  principal: string | null
  densidad: number
  extranjeros: number | null
  paro: number | null
  centros_salud: number | null
}

/** Activaciones de un valor (una categoría, un hospital…) con las cifras que las explican. */
export type Cuenta = {
  nombre: string
  activaciones: number
  tiempo?: number | null
  /** Porcentaje de prioridad alta. */
  alta?: number | null
  /** Edad mediana del paciente. */
  edad?: number | null
  /** Porcentaje atendido dentro del tiempo objetivo de su tipo. */
  dentro?: number | null
}

/** Accidentes de un valor: cuántos son graves, con moto y con el firme mojado o húmedo. */
type CuentaAccidentes = { nombre: string; accidentes: number; grave: number; moto: number; mojado: number }

export type Cifras = {
  kpis: {
    activaciones: number
    por_dia: number
    tiempo: number | null
    tiempo_p90: number | null
    alta: number | null
    traslados: number
    accidentes: number
    accidentes_graves: number
    accidentes_moto: number
    heridos: number
    fallecidos: number
  }
  meses: {
    id: number
    nombre: string
    por_dia: number
    activaciones: number
    tiempo: number | null
    alta: number | null
    festivos: number
  }[]
  horas: { hora: number; activaciones: number; tiempo: number | null; alta: number | null }[]
  prioridades: Cuenta[]
  categorias: Cuenta[]
  tipos: (Cuenta & { categoria: string | null; prioridad: string | null; objetivo: number | null })[]
  hospitales: (Cuenta & { camas: number | null })[]
  unidades: (Cuenta & { vehiculos: number })[]
  distritos: Distrito[]
  /** Activaciones de cada mes (fila) en cada hora (columna). */
  mes_hora: number[][]
  /** Mediana del tiempo de respuesta en cada una de esas celdas. */
  mes_hora_tiempo: (number | null)[][]
  categoria_hora: { nombre: string; horas: number[]; tiempos: (number | null)[] }[]
  accidentes: {
    /** Accidentes de cada día de la semana (fila, desde el lunes) en cada hora (columna). */
    dia_hora: number[][]
    dia_hora_graves: number[][]
    meses: { id: number; nombre: string; accidentes: number; graves: number; mojado: number }[]
    carreteras: CuentaAccidentes[]
    horas: { hora: number; sin_graves: number; graves: number }[]
    colision: CuentaAccidentes[]
  }
}

export const pedir = async <T,>(ruta: string, cuerpo?: unknown): Promise<T> => {
  const respuesta = await fetch(
    ruta,
    cuerpo === undefined
      ? undefined
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(cuerpo),
        },
  )
  if (!respuesta.ok) {
    const detalle = await respuesta
      .json()
      .then((error: { detail?: unknown }) => (typeof error.detail === "string" ? error.detail : ""))
      .catch(() => "")
    throw new Error(detalle || `El servidor respondió ${respuesta.status}`)
  }
  return respuesta.json() as Promise<T>
}

/** Pide una ruta y conserva el dato anterior mientras llega el nuevo, para que nada parpadee. */
export const useDatos = <T,>(ruta: string | null) => {
  const [estado, setEstado] = useState<{ datos: T | null; error: string | null }>({
    datos: null,
    error: null,
  })
  useEffect(() => {
    if (ruta === null) return
    let vigente = true
    pedir<T>(ruta)
      .then((datos) => vigente && setEstado({ datos, error: null }))
      .catch(
        (error: unknown) =>
          vigente &&
          setEstado((actual) => ({
            datos: actual.datos,
            error: error instanceof Error ? error.message : "No se ha podido cargar",
          })),
      )
    return () => {
      vigente = false
    }
  }, [ruta])
  return estado
}

/** Lo que comparten las secciones de análisis: las cifras con los filtros puestos y cómo cambiarlos. */
export type Analisis = {
  d: Cifras
  opciones: Opciones
  filtros: Filtros
  alternar: <K extends keyof Filtros>(clave: K, valor: Filtros[K]) => void
  /** Pone varios filtros a la vez; si ya estaban todos así, los quita. */
  fijar: (cambios: Partial<Filtros>) => void
}

export const franjaDe = (hora: number) =>
  Object.keys(HORAS_FRANJA).find((clave) => hora >= HORAS_FRANJA[clave][0] && hora < HORAS_FRANJA[clave][1])!

/** Primera y última hora de la franja, como etiquetas del eje. */
export const bandaDe = (franja: string | null): [string, string] | null =>
  franja ? [String(HORAS_FRANJA[franja][0]), String(HORAS_FRANJA[franja][1] - 1)] : null

export const HORAS = Array.from({ length: 24 }, (_, hora) => String(hora))
export const DIAS_MES = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31] // 2024 es bisiesto
export const tramo = (hora: number) => `${hora}:00–${hora}:59`
