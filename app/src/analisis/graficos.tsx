import { INSIGNIAS } from "@/lib/mapa"
import { useEffect, useId, useRef, useState, type ComponentProps, type ReactNode } from "react"
import type { TipoIcono } from "@/lib/iconos"
import {
  Area,
  AreaChart,
  CartesianGrid,
  Cell,
  Label,
  Pie,
  PieChart,
  ReferenceArea,
  ReferenceLine,
  XAxis,
  YAxis,
} from "recharts"
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { ChartContainer, ChartTooltip } from "@/components/ui/chart"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs"
import { decimal, entero } from "@/lib/formato"
import { cn } from "@/lib/utils"

export type Dato = { etiqueta: string; valor: number; tenue?: boolean; color?: string; ayuda?: string; detalle?: FilaDetalle[] }
/** Fila de una ayuda emergente: nombre y cifra. */
export type FilaDetalle = [string, string]

const COLOR = "var(--chart-1)"
/** Orden fijo, comprobado para daltonismo entre series vecinas. */
export const PALETA = [1, 2, 3, 4, 5, 6].map((numero) => `var(--chart-${numero})`)
/** Escala ordenada: un solo tono, más oscuro cuanto más. */
export const ESCALA = ["#0f4a96", "#338ced", "#9dc8f7"]

const cifra = (valor: number, cifras: number, unidad?: string) =>
  `${cifras ? decimal(valor, cifras) : entero(valor)}${unidad ? ` ${unidad}` : ""}`

/** Fila de la ayuda emergente: nombre a la izquierda, cifra a la derecha. */
export const filaAyuda = (nombre: ReactNode, valor: ReactNode, color?: string) => (
  <span className="flex w-full items-center gap-2">
    {color && <span className="size-2.5 shrink-0 rounded-[2px]" style={{ background: color }} />}
    <span className="whitespace-nowrap text-muted-foreground">{nombre}</span>
    <span className="ml-auto pl-3 text-right font-semibold whitespace-nowrap text-foreground tabular-nums">{valor}</span>
  </span>
)

const CAJA = "rounded-xl border border-white bg-popover/95 px-2.5 py-2 text-xs text-foreground shadow-[0_0_0_1px_rgb(16_22_35/6%),0_12px_28px_-10px_rgb(16_22_35/28%)]"

/** Título y filas de una ayuda emergente. */
export const Ficha = ({ titulo, sub, filas }: { titulo: string; sub?: string; filas: FilaDetalle[] }) => (
  <span className="grid w-full min-w-40 gap-1">
    <span className="font-semibold">{titulo}</span>
    {sub && <span className="-mt-1 text-muted-foreground">{sub}</span>}
    {filas.map(([nombre, valor]) => (
      <span key={nombre}>{filaAyuda(nombre, valor)}</span>
    ))}
  </span>
)

/** Ayuda emergente de un elemento que no es un gráfico: filas de una lista, leyendas, columnas de una tabla. */
export const ConFicha = ({
  titulo,
  sub,
  filas,
  lado = "left",
  children,
}: {
  titulo: string
  sub?: string
  filas?: FilaDetalle[]
  lado?: "left" | "right" | "top" | "bottom"
  children: ReactNode
}) =>
  filas?.length ? (
    <Tooltip>
      <TooltipTrigger asChild>{children}</TooltipTrigger>
      <TooltipContent side={lado} sideOffset={8} className={cn(CAJA, "pointer-events-none max-w-72 [&_svg]:hidden!")}>
        <Ficha titulo={titulo} sub={sub} filas={filas} />
      </TooltipContent>
    </Tooltip>
  ) : (
    children
  )

/** Caja de la ayuda emergente para los gráficos que la dibujan a mano. */
export const Ayuda = ({ titulo, children }: { titulo: string; children?: ReactNode }) => (
  <div className={cn("grid min-w-36 gap-1", CAJA)}>
    <p className="font-semibold whitespace-nowrap">{titulo}</p>
    {children}
  </div>
)

export const Leyenda = ({
  series,
  elegida,
  alPulsar,
}: {
  series: readonly { nombre: string; color: string }[]
  /** Índice de la serie resaltada; las demás se atenúan. */
  elegida?: number | null
  alPulsar?: (indice: number) => void
}) => (
  <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
    {series.map((serie, indice) => (
      <span
        key={serie.nombre}
        role={alPulsar ? "button" : undefined}
        tabIndex={alPulsar ? 0 : undefined}
        onClick={() => alPulsar?.(indice)}
        onKeyDown={(evento) => evento.key === "Enter" && alPulsar?.(indice)}
        className={cn(
          "inline-flex items-center gap-1.5 transition-opacity",
          alPulsar && "cursor-pointer hover:text-foreground",
          elegida != null && elegida !== indice && "opacity-40",
        )}
      >
        <span className="size-2.5 rounded-[2px]" style={{ background: serie.color }} />
        {serie.nombre}
      </span>
    ))}
  </div>
)

/** Leyenda de lo que el mapa sitúa siempre: bases y hospitales. */
export const LeyendaSitios = () =>
  [INSIGNIAS.base, INSIGNIAS.hospital].map(({ nombre, color, piezas }) => (
    <span key={nombre} className="inline-flex items-center gap-1.5">
      <svg viewBox="2 2 16 16" className="size-3.5" aria-hidden>
        <rect x="2" y="2" width="16" height="16" rx="4.5" fill={color} />
        {piezas.map(({ d, relleno = "none", trazo, grosor }) => (
          <path key={d} d={d} fill={relleno} stroke={trazo} strokeWidth={grosor} strokeLinecap="round" />
        ))}
      </svg>
      {nombre}
    </span>
  ))

/** Selector de vista dentro de una tarjeta. */
export const Conmutador = <T extends string>({
  valor,
  opciones,
  alCambiar,
}: {
  valor: T
  opciones: { id: T; nombre: string; icono?: TipoIcono }[]
  alCambiar: (valor: T) => void
}) => (
  <Tabs value={valor} onValueChange={(nuevo) => alCambiar(nuevo as T)}>
    <TabsList className="h-7! bg-foreground/[0.06]">
      {opciones.map(({ id, nombre, icono: Icono }) => (
        <TabsTrigger
          key={id}
          value={id}
          title={Icono ? nombre : undefined}
          aria-label={nombre}
          className="gap-1 px-2 text-xs data-active:bg-white"
        >
          {/* Con icono, el nombre va en la ayuda del botón y en el título de la tarjeta. */}
          {Icono ? <Icono className="size-3.5" /> : nombre}
        </TabsTrigger>
      ))}
    </TabsList>
  </Tabs>
)

/** Tarjeta que ocupa toda su celda: el contenido se reparte el alto que queda bajo el título. */
export const Tarjeta = ({
  icono: Icono,
  titulo,
  accion,
  className,
  cuerpo,
  children,
}: {
  icono: TipoIcono
  titulo: string
  accion?: ReactNode
  className?: string
  /** Clases del contenido. */
  cuerpo?: string
  children: ReactNode
}) => (
  <Card size="sm" className={cn("h-full min-h-0 gap-2.5 py-3.5", className)}>
    <CardHeader className="items-center">
      <CardTitle className="flex min-w-0 items-center gap-2">
        <Icono className="size-4 shrink-0 text-muted-foreground" />
        <span className="truncate">{titulo}</span>
      </CardTitle>
      {accion && <CardAction className="self-center">{accion}</CardAction>}
    </CardHeader>
    <CardContent className={cn("min-h-0 flex-1", cuerpo)}>{children}</CardContent>
  </Card>
)

/**
 * Hueco de un gráfico de Recharts. Guarda su proporción y se centra en la tarjeta:
 * crece con el ancho de la columna, pero no se estira para llenar el alto que sobre.
 */
export const Marco = ({
  proporcion = 2,
  ancho,
  className,
  children,
}: {
  /** Ancho entre alto. */
  proporcion?: number
  /** Ancho máximo, en píxeles. */
  ancho?: number
  className?: string
  children: ComponentProps<typeof ChartContainer>["children"]
}) => (
  <div className="flex min-h-0 w-full flex-1 items-center justify-center">
    <ChartContainer
      config={{}}
      className={cn("h-auto max-h-full min-h-0 w-full text-[11px]", className)}
      style={{ aspectRatio: proporcion, maxWidth: ancho }}
    >
      {children}
    </ChartContainer>
  </div>
)

const QUIETO = typeof window !== "undefined" && window.matchMedia("(prefers-reduced-motion: reduce)").matches

/** Cifra que cuenta hasta su nuevo valor cuando cambia. */
export const Numero = ({ valor, formato }: { valor: number; formato: (valor: number) => string }) => {
  const [visto, setVisto] = useState(valor)
  const ultimo = useRef(valor)
  useEffect(() => {
    const desde = ultimo.current
    if (desde === valor) return
    if (QUIETO) {
      ultimo.current = valor
      return setVisto(valor)
    }
    const inicio = performance.now()
    let cuadro = 0
    const paso = (ahora: number) => {
      const avance = Math.min(1, (ahora - inicio) / 480)
      ultimo.current = desde + (valor - desde) * (1 - (1 - avance) ** 3)
      setVisto(ultimo.current)
      if (avance < 1) cuadro = requestAnimationFrame(paso)
    }
    cuadro = requestAnimationFrame(paso)
    return () => cancelAnimationFrame(cuadro)
  }, [valor])
  return <>{formato(visto)}</>
}

/** Cifra principal con su icono. Si se puede pulsar, se levanta al pasar y se marca cuando está activa. */
export const Cifra = ({
  icono: Icono,
  nombre,
  valor,
  detalle,
  activa,
  alPulsar,
}: {
  icono: TipoIcono
  nombre: string
  valor: ReactNode
  detalle?: string
  activa?: boolean
  alPulsar?: () => void
}) => (
  <Card
    size="sm"
    role={alPulsar ? "button" : undefined}
    tabIndex={alPulsar ? 0 : undefined}
    aria-pressed={alPulsar ? Boolean(activa) : undefined}
    onClick={alPulsar}
    onKeyDown={(evento) => {
      if (alPulsar && (evento.key === "Enter" || evento.key === " ")) {
        evento.preventDefault()
        alPulsar()
      }
    }}
    className={cn(
      "py-3",
      alPulsar && "vidrio-vivo cursor-pointer outline-none",
    )}
  >
    <CardContent className="flex-row items-center justify-between gap-3">
      <div className="min-w-0">
        <p className="truncate text-xs font-medium text-muted-foreground">{nombre}</p>
        <p className="text-[22px] leading-7 font-semibold tracking-[-0.035em]">{valor}</p>
        {detalle && <p className="truncate text-xs text-muted-foreground">{detalle}</p>}
      </div>
      <span
        className={cn(
          "flex size-8 shrink-0 items-center justify-center rounded-[10px] transition-colors",
          activa
            ? "bg-seleccion text-foreground"
            : cn("bg-foreground/[0.05] text-muted-foreground", alPulsar && "group-hover/card:text-foreground"),
        )}
      >
        <Icono className="size-4" />
      </span>
    </CardContent>
  </Card>
)

type Comun = {
  datos: Dato[]
  /** Qué mide, para la ayuda emergente. */
  nombre: string
  cifras?: number
  unidad?: string
  alPulsar?: (indice: number) => void
}

/** Serie sobre un eje ordenado (meses, horas): área con degradado o, sin relleno, línea. Ocupa el alto de su celda. */
export const Tendencia = ({
  datos,
  nombre,
  cifras = 0,
  unidad,
  alPulsar,
  relleno = true,
  banda,
  marca,
  proporcion,
}: Comun & {
  /** Ancho entre alto del gráfico. */
  proporcion?: number
  relleno?: boolean
  /** Tramo resaltado: primera y última etiqueta. */
  banda?: [string, string] | null
  /** Etiqueta señalada con una línea. */
  marca?: string | null
}) => {
  const degradado = useId().replace(/:/g, "")
  return (
    <Marco proporcion={proporcion} className={alPulsar ? "cursor-pointer" : undefined}>
      <AreaChart
        data={datos}
        margin={{ left: 0, right: 8, top: 6, bottom: 0 }}
        onClick={(estado) => {
          if (estado.activeTooltipIndex != null) alPulsar?.(Number(estado.activeTooltipIndex))
        }}
      >
        <defs>
          <linearGradient id={degradado} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={COLOR} stopOpacity={0.34} />
            <stop offset="100%" stopColor={COLOR} stopOpacity={0.02} />
          </linearGradient>
        </defs>
        <CartesianGrid vertical={false} strokeOpacity={0.6} />
        <XAxis
          dataKey="etiqueta"
          tickLine={false}
          axisLine={false}
          tickMargin={6}
          minTickGap={6}
          interval={datos.length > 12 ? 2 : "preserveStartEnd"}
        />
        <YAxis
          tickLine={false}
          axisLine={false}
          width={34}
          tickCount={4}
          domain={relleno ? [0, "auto"] : ["auto", "auto"]}
          tickFormatter={(valor: number) => (cifras && !relleno ? decimal(valor, cifras) : entero(valor))}
        />
        {banda && <ReferenceArea x1={banda[0]} x2={banda[1]} fill={COLOR} fillOpacity={0.1} />}
        {marca && <ReferenceLine x={marca} stroke="var(--foreground)" strokeDasharray="3 3" />}
        <ChartTooltip
          cursor={{ stroke: "var(--foreground)", strokeOpacity: 0.25 }}
          content={({ active, payload }) => {
            const dato = payload?.[0]?.payload as Dato | undefined
            if (!active || !dato) return null
            return (
              <div className={CAJA}>
                <Ficha titulo={dato.ayuda ?? dato.etiqueta} filas={[[nombre, cifra(dato.valor, cifras, unidad)], ...(dato.detalle ?? [])]} />
              </div>
            )
          }}
        />
        <Area
          dataKey="valor"
          type="monotone"
          stroke={COLOR}
          strokeWidth={2}
          fill={relleno ? `url(#${degradado})` : "none"}
          dot={datos.length <= 12 ? { r: 2.5, fill: COLOR, stroke: "var(--card)", strokeWidth: 2, fillOpacity: 1 } : false}
          activeDot={{ r: 4, stroke: "var(--card)", strokeWidth: 2 }}
          connectNulls
          isAnimationActive={false}
        />
      </AreaChart>
    </Marco>
  )
}

/**
 * Barras horizontales sobre un carril, con la cifra al final. Se reparten el alto de la celda sin separarse de más.
 * En tarjetas estrechas van apiladas: nombre y cifra arriba, barra debajo a todo el ancho.
 */
export const Barras = ({
  datos,
  nombre,
  cifras = 0,
  unidad,
  alPulsar,
  alSobre,
  resaltada,
  apilada,
}: Comun & {
  /** Avisa de la fila bajo el cursor, para enlazarla con otro gráfico. */
  alSobre?: (indice: number | null) => void
  /** Fila señalada desde otro gráfico. */
  resaltada?: number | null
  apilada?: boolean
}) => {
  const maximo = Math.max(...datos.map((dato) => dato.valor), 0) || 1
  const textos = datos.map((dato) => cifra(dato.valor, cifras, unidad))
  const letras = Math.min(26, Math.max(...datos.map((dato) => dato.etiqueta.length), 4))
  const digitos = Math.max(...textos.map((texto) => texto.length), 1)
  const vivo = Boolean(alPulsar ?? alSobre)
  return (
    <ul
      aria-label={nombre}
      className="-mx-1.5 flex h-full min-h-0 flex-1 flex-col"
      // Cada fila tiene un alto máximo que crece algo con la pantalla: la lista no se estira hasta llenar la tarjeta.
      style={{ maxHeight: `calc(${datos.length} * ${apilada ? "clamp(36px, 4.8vh, 48px)" : "clamp(30px, 4.2vh, 44px)"})` }}
      onMouseLeave={() => alSobre?.(null)}
    >
      {datos.map((dato, indice) => {
        const carril = (
          <span className={cn("block rounded-full bg-foreground/[0.06]", apilada ? "h-1 w-full" : "h-1.5 flex-1")}>
            <span
              className="block h-full rounded-full transition-[width,opacity] duration-500 ease-out"
              style={{
                width: `${Math.max(1.5, (100 * dato.valor) / maximo)}%`,
                background: dato.color ?? COLOR,
                opacity: dato.tenue ? 0.25 : 0.92,
              }}
            />
          </span>
        )
        return (
          <li key={dato.etiqueta} className="flex min-h-0 flex-1 basis-0">
            <ConFicha titulo={dato.ayuda ?? dato.etiqueta} filas={dato.detalle}>
              <button
                type="button"
                title={dato.detalle ? undefined : dato.etiqueta}
                onClick={() => alPulsar?.(indice)}
                onMouseEnter={() => alSobre?.(indice)}
                className={cn(
                  "flex w-full min-w-0 rounded-md px-1.5 text-left text-xs transition-colors outline-none",
                  apilada ? "flex-col justify-center gap-0.5" : "items-center gap-2.5",
                  vivo && "hover:bg-foreground/[0.05] focus-visible:bg-foreground/[0.05]",
                  alPulsar ? "cursor-pointer" : "cursor-default",
                  resaltada === indice && "bg-foreground/[0.06]",
                )}
              >
                {apilada ? (
                  <>
                    <span className="flex w-full items-baseline gap-2 leading-4">
                      <span className={cn("truncate", dato.tenue ? "text-muted-foreground/60" : "text-muted-foreground")}>{dato.etiqueta}</span>
                      <span className={cn("ml-auto shrink-0 font-semibold tabular-nums", dato.tenue && "opacity-50")}>{textos[indice]}</span>
                    </span>
                    {carril}
                  </>
                ) : (
                  <>
                    <span className="max-w-[46%] shrink-0 truncate text-right text-muted-foreground" style={{ width: `${letras * 0.6}em` }}>
                      {dato.etiqueta}
                    </span>
                    {carril}
                    <span className="shrink-0 text-right font-semibold tabular-nums" style={{ width: `${digitos + 0.5}ch` }}>
                      {textos[indice]}
                    </span>
                  </>
                )}
              </button>
            </ConFicha>
          </li>
        )
      })}
    </ul>
  )
}

/** Reparto de un total: anillo con el total en el centro y el porcentaje de cada parte al lado. */
export const Rosquilla = ({
  datos,
  nombre,
  alPulsar,
  centro,
}: Pick<Comun, "datos" | "nombre" | "alPulsar"> & { centro?: string }) => {
  const total = datos.reduce((suma, dato) => suma + dato.valor, 0)
  const color = (dato: Dato, indice: number) => dato.color ?? PALETA[indice % PALETA.length]
  return (
    <div className="flex h-full min-h-0 flex-1 items-center justify-center gap-5">
      <ChartContainer config={{}} className={cn("aspect-square h-full max-h-[clamp(8.5rem,19vh,12.5rem)] min-h-0 shrink-0", alPulsar && "cursor-pointer")}>
        <PieChart>
          <ChartTooltip
            content={({ active, payload }) => {
              const dato = payload?.[0]?.payload as Dato | undefined
              if (!active || !dato) return null
              return (
                <div className={CAJA}>
                  <Ficha titulo={dato.etiqueta} filas={[[nombre, entero(dato.valor)], ...(dato.detalle ?? [])]} />
                </div>
              )
            }}
          />
          <Pie
            data={datos}
            dataKey="valor"
            nameKey="etiqueta"
            innerRadius="70%"
            outerRadius="100%"
            paddingAngle={datos.length > 1 ? 1.5 : 0}
            cornerRadius={4}
            stroke="none"
            startAngle={90}
            endAngle={-270}
            isAnimationActive={false}
            onClick={(_, indice) => alPulsar?.(indice)}
          >
            {datos.map((dato, indice) => (
              <Cell key={dato.etiqueta} fill={color(dato, indice)} fillOpacity={dato.tenue ? 0.2 : 0.92} />
            ))}
            <Label
              position="center"
              value={centro ?? entero(total)}
              className="fill-foreground text-[15px] font-semibold tracking-tight"
            />
          </Pie>
        </PieChart>
      </ChartContainer>
      <ul className="max-w-52 min-w-0 flex-1 text-xs">
        {datos.map((dato, indice) => (
          <ConFicha
            key={dato.etiqueta}
            titulo={dato.etiqueta}
            filas={dato.detalle && [[nombre, entero(dato.valor)], ...dato.detalle]}
            lado="right"
          >
            <li
              role={alPulsar ? "button" : undefined}
              tabIndex={alPulsar ? 0 : undefined}
              onClick={() => alPulsar?.(indice)}
              onKeyDown={(evento) => evento.key === "Enter" && alPulsar?.(indice)}
              className={cn(
                "-mx-1.5 flex items-center gap-2 rounded-md px-1.5 py-0.5 transition-[opacity,background-color]",
                alPulsar && "cursor-pointer hover:bg-foreground/[0.05]",
                dato.tenue && "opacity-40",
              )}
            >
              <span className="size-2.5 shrink-0 rounded-[3px]" style={{ background: color(dato, indice) }} />
              <span className="truncate text-muted-foreground">{dato.etiqueta}</span>
              <span className="ml-auto shrink-0 font-semibold whitespace-nowrap tabular-nums">
                {total ? decimal((100 * dato.valor) / total) : "0,0"} %
              </span>
            </li>
          </ConFicha>
        ))}
      </ul>
    </div>
  )
}

/** Parte de un total como anillo: «5 de 8». */
export const Medidor = ({ valor, total, nombre }: { valor: number; total: number; nombre: string }) => (
  <div className="flex min-h-0 flex-1 items-center gap-3">
    <ChartContainer config={{}} className="aspect-square h-full max-h-16 min-h-0 shrink-0">
      <PieChart>
        <Pie
          data={[{ valor }, { valor: total - valor }]}
          dataKey="valor"
          innerRadius="68%"
          outerRadius="100%"
          startAngle={90}
          endAngle={-270}
          stroke="none"
          cornerRadius={3}
          paddingAngle={2}
          isAnimationActive={false}
        >
          <Cell fill={COLOR} fillOpacity={0.92} />
          <Cell fill="var(--foreground)" fillOpacity={0.07} />
          <Label
            position="center"
            value={`${Math.round((100 * valor) / total)} %`}
            className="fill-foreground text-xs font-semibold"
          />
        </Pie>
      </PieChart>
    </ChartContainer>
    <div className="min-w-0">
      <p className="text-base leading-5 font-semibold tracking-tight tabular-nums">
        {entero(valor)} de {entero(total)}
      </p>
      <p className="text-xs text-muted-foreground">{nombre}</p>
    </div>
  </div>
)

/** Un solo tono, de claro a oscuro. */
const TONOS = [
  [234, 243, 254],
  [198, 224, 253],
  [150, 197, 247],
  [96, 164, 240],
  [37, 125, 224],
  [15, 74, 150],
]
const tono = (parte: number) => {
  const lugar = Math.min(0.9999, Math.max(0, parte)) * (TONOS.length - 1)
  const [a, b] = [TONOS[Math.floor(lugar)], TONOS[Math.floor(lugar) + 1]]
  return `rgb(${a.map((canal, i) => Math.round(canal + (b[i] - canal) * (lugar % 1))).join(" ")})`
}

/** Extremos de la escala de un mapa de calor, para la cabecera de su tarjeta. */
export const EscalaCalor = ({ desde, hasta }: { desde: string; hasta: string }) => (
  <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground tabular-nums">
    {desde}
    <span className="h-2 w-16 rounded-full" style={{ background: `linear-gradient(90deg, ${tono(0)}, ${tono(0.5)}, ${tono(1)})` }} />
    {hasta}
  </span>
)

type Sobre = { fila: number; columna: number; x: number; y: number; bajo: number }

/** Mapa de calor: una celda por cruce de fila y columna, más oscura cuanto mayor es su valor. */
export const Calor = ({
  filas,
  columnas,
  valores,
  marcas,
  cada = 1,
  activa,
  ayuda,
  alPulsar,
  rotulo,
  tope = 40,
}: {
  /** Alto máximo de una fila, en píxeles. */
  tope?: number
  filas: string[]
  columnas: string[]
  /** Valor que da el color, por fila y columna. */
  valores: number[][]
  /** Color de la serie de cada fila, si las filas son categorías con color en otro gráfico. */
  marcas?: string[]
  /** Rotula una de cada tantas columnas. */
  cada?: number
  /** Si hay una selección, qué celdas quedan dentro. */
  activa?: (fila: number, columna: number) => boolean
  ayuda: (fila: number, columna: number) => { titulo: string; filas: [string, string][] }
  alPulsar?: (fila: number, columna: number) => void
  /** Texto dentro de la celda, cuando son pocas. */
  rotulo?: (fila: number, columna: number) => string
}) => {
  const [sobre, setSobre] = useState<Sobre | null>(null)
  const marco = useRef<HTMLDivElement>(null)
  const maximo = Math.max(...valores.flat(), 0) || 1
  const detalle = sobre && ayuda(sobre.fila, sobre.columna)
  const altoAyuda = 44 + 20 * (detalle?.filas.length ?? 0)
  const anchoMarco = marco.current?.clientWidth ?? 400
  // Las celdas no pasan de cuadradas: su alto sigue al ancho, entre 16 px y el tope.
  const [alto, setAlto] = useState(Math.min(tope, 20))
  useEffect(() => {
    const caja = marco.current
    if (!caja) return
    const medir = () => {
      const celda = caja.querySelector("button")
      if (celda) setAlto(Math.round(Math.min(tope, Math.max(16, celda.offsetWidth))))
    }
    medir()
    const observador = new ResizeObserver(medir)
    observador.observe(caja)
    return () => observador.disconnect()
  }, [tope, columnas.length])
  return (
    <div ref={marco} className="relative flex h-full min-h-0 flex-1 flex-col justify-center" onMouseLeave={() => setSobre(null)}>
      <div
        className="grid min-h-0 gap-[2px]"
        style={{
          gridTemplateColumns: `auto repeat(${columnas.length}, minmax(0, 1fr))`,
          gridTemplateRows: `repeat(${filas.length}, minmax(0, ${alto}px)) auto`,
          // Con poco alto las filas encogen; con mucho, no pasan de su tope.
          maxHeight: "100%",
        }}
      >
        {filas.map((fila, f) => [
          <span key={fila} className="flex items-center justify-end gap-1.5 pr-2 text-xs whitespace-nowrap text-muted-foreground">
            {marcas && <span className="size-2 rounded-[2px]" style={{ background: marcas[f] }} />}
            {fila}
          </span>,
          ...columnas.map((columna, c) => {
            const parte = valores[f][c] / maximo
            const dentro = activa ? activa(f, c) : true
            return (
              <button
                key={`${fila}-${columna}`}
                type="button"
                tabIndex={-1}
                aria-label={`${fila}, ${columna}`}
                onMouseEnter={(evento) => {
                  const celda = evento.currentTarget
                  setSobre({
                    fila: f,
                    columna: c,
                    x: celda.offsetLeft + celda.offsetWidth / 2,
                    y: celda.offsetTop,
                    bajo: celda.offsetTop + celda.offsetHeight,
                  })
                }}
                onClick={() => alPulsar?.(f, c)}
                className={cn(
                  "min-h-0 min-w-0 rounded-[4px] text-xs font-semibold tabular-nums transition-[opacity,box-shadow] duration-150",
                  alPulsar ? "cursor-pointer" : "cursor-default",
                  !dentro && "opacity-25",
                  sobre?.fila === f && sobre.columna === c && "shadow-[0_0_0_2px_var(--foreground)]",
                )}
                style={{
                  background: valores[f][c] > 0 ? tono(parte) : "rgb(16 22 35 / 5%)",
                  color: parte > 0.55 ? "#fff" : "var(--foreground)",
                }}
              >
                {rotulo?.(f, c)}
              </button>
            )
          }),
        ])}
        <span />
        {columnas.map((columna, c) => (
          <span key={columna} className="pt-1 text-center text-[11px] leading-4 text-muted-foreground tabular-nums">
            {c % cada === 0 ? columna : ""}
          </span>
        ))}
      </div>
      {sobre && detalle && (
        <div
          // Encima de la celda; en las primeras filas no cabe y va debajo.
          className={cn("pointer-events-none absolute z-20 -translate-x-1/2", sobre.y < altoAyuda ? "pt-2" : "-translate-y-full pb-2")}
          style={{ left: Math.min(Math.max(sobre.x, 90), anchoMarco - 90), top: sobre.y < altoAyuda ? sobre.bajo : sobre.y }}
        >
          <Ayuda titulo={detalle.titulo}>
            {detalle.filas.map(([nombre, valor]) => (
              <span key={nombre}>{filaAyuda(nombre, valor)}</span>
            ))}
          </Ayuda>
        </div>
      )}
    </div>
  )
}

// El color sigue al nombre: un filtro que cambia el orden no repinta las partes que quedan.
const asignados = new Map<string, Map<string, string>>()
export const colorFijo = (dimension: string, nombre: string) => {
  const colores = asignados.get(dimension) ?? new Map<string, string>()
  asignados.set(dimension, colores)
  if (!colores.has(nombre)) colores.set(nombre, PALETA[colores.size % PALETA.length])
  return colores.get(nombre)!
}
