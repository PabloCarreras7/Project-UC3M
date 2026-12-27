const AGRUPAR = { useGrouping: "always" } as const

/** 146567 → «146.567» */
export const entero = (valor: number) =>
  valor.toLocaleString("es-ES", { ...AGRUPAR, maximumFractionDigits: 0 })

/** 7.2 → «7,2» */
export const decimal = (valor: number, cifras = 1) =>
  valor.toLocaleString("es-ES", {
    ...AGRUPAR,
    minimumFractionDigits: cifras,
    maximumFractionDigits: cifras,
  })

export const corto = (texto: string, largo = 26) =>
  texto.length > largo ? `${texto.slice(0, largo - 1).trimEnd()}…` : texto
