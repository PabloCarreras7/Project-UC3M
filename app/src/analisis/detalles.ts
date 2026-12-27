import type { Cuenta, Distrito } from "@/lib/api"
import { decimal, entero } from "@/lib/formato"
import type { FilaDetalle } from "@/analisis/graficos"

/** Quita las filas sin dato: una ayuda no enseña huecos. */
export const filas = (...todas: (FilaDetalle | false | null | undefined)[]): FilaDetalle[] =>
  todas.filter((fila): fila is FilaDetalle => Boolean(fila))

export const minutos = (valor: number | null | undefined, nombre = "Respuesta mediana"): FilaDetalle | null =>
  valor == null ? null : [nombre, `${decimal(valor)} min`]

export const porciento = (nombre: string, valor: number | null | undefined): FilaDetalle | null =>
  valor == null ? null : [nombre, `${decimal(valor)} %`]

/** Lo que explica un grupo de activaciones. */
export const detalleCuenta = (fila: Cuenta) =>
  filas(
    minutos(fila.tiempo),
    porciento("Dentro del objetivo", fila.dentro),
    porciento("Prioridad alta", fila.alta),
    fila.edad != null && ["Edad mediana", `${entero(fila.edad)} años`],
  )

export const detalleDistrito = (d: Distrito) =>
  filas(
    ["Activaciones", entero(d.activaciones)],
    ["Por 1.000 habitantes", decimal(d.por_1000)],
    minutos(d.tiempo),
    porciento("Prioridad alta", d.alta),
    d.principal !== null && ["Lo más frecuente", d.principal],
    ["Población", entero(d.poblacion)],
    ["Densidad", `${entero(d.densidad)} hab./km²`],
    ["Renta por hogar", `${entero(d.renta)} €`],
    porciento("Mayores de 65", d.mayores),
    porciento("Paro", d.paro),
  )

/** Accidentes de una vía o de un tipo de colisión. */
export const detalleAccidentes = ({ accidentes, grave, moto, mojado }: { accidentes: number; grave: number; moto: number; mojado: number }) =>
  filas(
    ["Graves o mortales", entero(grave)],
    ["Con moto", `${entero(moto)} (${Math.round((100 * moto) / accidentes)} %)`],
    ["Con firme mojado", `${entero(mojado)} (${Math.round((100 * mojado) / accidentes)} %)`],
  )
