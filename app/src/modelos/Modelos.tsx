import { useState, type ReactNode } from "react"
import {
  Bot,
  BrainCircuit,
  ChartScatter,
  Check,
  CircleGauge,
  ClipboardCheck,
  Database,
  FileText,
  Flag,
  FlaskConical,
  Gauge,
  Grid3x3,
  Layers,
  Lightbulb,
  ListChecks,
  PhoneCall,
  Radar as RadarIcono,
  Ruler,
  Scale,
  Shapes,
  Stethoscope,
  Table2,
  Target,
  Timer,
  TriangleAlert,
  Trophy,
  Users,
  type TipoIcono,
} from "@/lib/iconos"
import {
  CartesianGrid,
  PolarAngleAxis,
  PolarGrid,
  Radar,
  RadarChart,
  ReferenceLine,
  Scatter,
  ScatterChart,
  XAxis,
  YAxis,
} from "recharts"
import { ChartTooltip } from "@/components/ui/chart"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { useDatos } from "@/lib/api"
import { decimal, entero } from "@/lib/formato"
import { cn } from "@/lib/utils"
import { Ayuda, Barras, Calor, Cifra, Conmutador, ESCALA, filaAyuda, Leyenda, Marco, Medidor, Rosquilla, Tarjeta } from "@/analisis/graficos"
import { COLOR_GRUPO } from "@/analisis/metricas"

type Comun = { titulo: string; modelo: string; conclusiones: string[] }

type Datos = {
  volumen: Comun & {
    muestra: { test: number; variables: number }
    metricas: { mae: number; rmse: number; wape: number; r2: number }
    validacion: { modelo: string; rmse: number }[]
    puntos: { real: number; predicho: number; distrito: string }[]
    importancia: { variable: string; aumento_rmse: number }[]
  }
  gravedad: Comun & {
    metricas: { pr_auc_cv: number; tasa_base: number; graves_detectados: number; graves_test: number; avisos: number; test: number }
    validacion: { modelo: string; pr_auc: number }[]
    factores: { factor: string; con: number; sin: number; odds: number; ic: [number, number] }[]
  }
  segmentacion: Comun & {
    metricas: { silueta: number; distritos: number; correlacion_densidad_tiempo: number }
    grupos: {
      grupo: string
      distritos: number
      activaciones: number
      renta: number
      densidad: number
      mayores: number
      por_1000: number
      tiempo: number
    }[]
    puntos: { distrito: string; grupo: number; densidad: number; tiempo: number }[]
  }
  rag: Comun & {
    metricas: { partes: number; pasajes: number; documentos: number; correctas: number; preguntas: number; segundos: number }
    evaluacion: { prueba: string; antes: string; ahora: string }[]
  }
  triaje: Comun & {
    metricas: { tipos: number; con_medico: number; relatos: number; claros: number; ambiguos: number; no_emergencia: number }
    catalogo: { categoria: string; alta: number; media: number; baja: number }[]
  }
}

const EJE = "fill-muted-foreground text-xs"

/** Qué modelo es y qué se concluye de él. */
const Conclusiones = ({ caso, icono: Icono }: { caso: Comun; icono: TipoIcono }) => (
  <Tarjeta className="col-span-3" icono={Lightbulb} titulo="Conclusiones" cuerpo="overflow-y-auto">
    <p className="flex items-start gap-2 rounded-xl bg-foreground/[0.05] px-2.5 py-2 text-xs leading-5 font-semibold shadow-[inset_0_1px_0_rgb(255_255_255/80%)]">
      <Icono className="mt-0.5 size-3.5 shrink-0 text-muted-foreground" />
      {caso.modelo}
    </p>
    <ul className="space-y-2.5 text-[13px] leading-[1.5]">
      {caso.conclusiones.map((frase) => (
        <li key={frase} className="flex gap-2">
          <Check className="mt-[3px] size-3.5 shrink-0 text-chart-1" />
          {frase}
        </li>
      ))}
    </ul>
  </Tarjeta>
)

/** Cuatro cifras arriba y, debajo, doce columnas que ocupan el resto de la pantalla. */
const Pagina = ({ cifras, filas, children }: { cifras: ReactNode; filas?: string; children: ReactNode }) => (
  <div className="grid h-full grid-rows-[auto_minmax(0,1fr)] gap-3">
    <div className="grid grid-cols-4 gap-3">{cifras}</div>
    <div className={cn("grid min-h-0 grid-cols-12 gap-3", filas)}>{children}</div>
  </div>
)

const Columna = ({ className, children }: { className?: string; children: ReactNode }) => (
  <div className={cn("col-span-4 grid min-h-0 grid-rows-[minmax(0,1fr)_minmax(0,1fr)] gap-3", className)}>{children}</div>
)

const conDatos = <K extends keyof Datos>(clave: K, Vista: (props: { caso: Datos[K] }) => ReactNode) => {
  const Seccion = () => {
    const { datos, error } = useDatos<Datos>("/api/resultados")
    if (!datos) return error ? <p className="text-sm text-muted-foreground">{error}</p> : <Skeleton className="h-full w-full rounded-2xl" />
    return <Vista caso={datos[clave]} />
  }
  return Seccion
}

export const Volumen = conDatos("volumen", ({ caso }) => {
  const [vista, setVista] = useState<"puntos" | "distritos">("puntos")
  const tope = Math.ceil(Math.max(...caso.puntos.flatMap((p) => [p.real, p.predicho])) / 100) * 100
  // Error medio de cada distrito en el conjunto de prueba.
  const errores = Object.entries(
    caso.puntos.reduce<Record<string, number[]>>((grupos, punto) => {
      ;(grupos[punto.distrito] ??= []).push(Math.abs(punto.real - punto.predicho))
      return grupos
    }, {}),
  )
    .map(([distrito, lista]) => ({ etiqueta: distrito, valor: lista.reduce((a, b) => a + b, 0) / lista.length }))
    .sort((a, b) => b.valor - a.valor)
  return (
    <Pagina
      cifras={
        <>
          <Cifra icono={Ruler} nombre="Error medio (MAE)" valor={decimal(caso.metricas.mae, 2)} detalle="Intervenciones" />
          <Cifra icono={Scale} nombre="Error sobre el volumen real" valor={`${decimal(caso.metricas.wape, 2)} %`} detalle="WAPE" />
          <Cifra icono={Target} nombre="R²" valor={decimal(caso.metricas.r2, 3)} detalle="Conjunto de prueba" />
          <Cifra icono={FlaskConical} nombre="Registros de prueba" valor={entero(caso.muestra.test)} detalle={`${caso.muestra.variables} variables`} />
        </>
      }
    >
      <Tarjeta
        className="col-span-5"
        icono={ChartScatter}
        titulo={vista === "puntos" ? "Intervenciones reales y predichas" : "Error medio por distrito"}
        accion={
          <Conmutador
            valor={vista}
            alCambiar={setVista}
            opciones={[
              { id: "puntos", nombre: "Dispersión" },
              { id: "distritos", nombre: "Distritos" },
            ]}
          />
        }
      >
        {vista === "distritos" ? (
          <Barras apilada nombre="Error medio" cifras={1} datos={errores} />
        ) : (
          <Marco proporcion={1} ancho={600}>
            <ScatterChart margin={{ left: 4, right: 12, top: 8, bottom: 18 }}>
              <CartesianGrid strokeOpacity={0.6} />
              <XAxis
                type="number"
                dataKey="real"
                domain={[0, tope]}
                tickLine={false}
                axisLine={false}
                tickMargin={6}
                label={{ value: "Reales", position: "insideBottom", offset: -12, className: EJE }}
              />
              <YAxis
                type="number"
                dataKey="predicho"
                domain={[0, tope]}
                tickLine={false}
                axisLine={false}
                width={44}
                label={{ value: "Predichas", angle: -90, position: "insideLeft", className: EJE }}
              />
              <ReferenceLine
                segment={[{ x: 0, y: 0 }, { x: tope, y: tope }]}
                stroke="var(--muted-foreground)"
                strokeOpacity={0.6}
                strokeDasharray="5 4"
              />
              <ChartTooltip
                cursor={false}
                content={({ active, payload }) => {
                  const punto = payload?.[0]?.payload as Datos["volumen"]["puntos"][number] | undefined
                  if (!active || !punto) return null
                  return (
                    <Ayuda titulo={punto.distrito}>
                      {filaAyuda("Reales", entero(punto.real))}
                      {filaAyuda("Predichas", decimal(punto.predicho))}
                    </Ayuda>
                  )
                }}
              />
              <Scatter data={caso.puntos} fill="var(--chart-1)" fillOpacity={0.45} isAnimationActive={false} />
            </ScatterChart>
          </Marco>
        )}
      </Tarjeta>
      <Columna>
        <Tarjeta icono={Trophy} titulo="Error en validación cruzada (RMSE)">
          <Barras
            nombre="RMSE"
            cifras={2}
            datos={caso.validacion.map((fila, indice) => ({
              etiqueta: fila.modelo,
              valor: fila.rmse,
              tenue: indice < caso.validacion.length - 1,
            }))}
          />
        </Tarjeta>
        <Tarjeta icono={Layers} titulo="Subida del error al desordenar cada variable">
          <Barras
            nombre="Aumento del RMSE"
            cifras={1}
            datos={caso.importancia.map((fila) => ({ etiqueta: fila.variable, valor: fila.aumento_rmse }))}
          />
        </Tarjeta>
      </Columna>
      <Conclusiones caso={caso} icono={BrainCircuit} />
    </Pagina>
  )
})

const SERIES_FACTOR = [
  { clave: "con", nombre: "Con el factor", color: "var(--chart-1)" },
  { clave: "sin", nombre: "Sin el factor", color: "var(--chart-2)" },
] as const

type Factor = Datos["gravedad"]["factores"][number]

/** Odds ratio de cada factor con su intervalo, en escala logarítmica: a la derecha de 1, más riesgo. */
const Bosque = ({ factores }: { factores: Factor[] }) => {
  const marcas = [0.0625, 0.25, 1, 4, 16, 64]
  const [desde, hasta] = [
    Math.log(Math.min(...factores.map((f) => f.ic[0]), 1) * 0.8),
    Math.log(Math.max(...factores.map((f) => f.ic[1]), 1) * 1.25),
  ]
  const lugar = (valor: number) => `${(100 * (Math.log(valor) - desde)) / (hasta - desde)}%`
  const visibles = marcas.filter((marca) => Math.log(marca) > desde && Math.log(marca) < hasta)
  return (
    <div className="flex min-h-0 flex-1 flex-col text-xs" style={{ maxHeight: `calc(${factores.length} * clamp(44px, 6.4vh, 72px) + 20px)` }}>
      <div className="relative flex min-h-0 flex-1 flex-col">
        <div className="pointer-events-none absolute inset-y-0 right-12 left-32">
          {visibles.map((marca) => (
            <span
              key={marca}
              className={cn("absolute inset-y-0 border-l", marca === 1 ? "border-foreground/50 border-dashed" : "border-foreground/[0.07]")}
              style={{ left: lugar(marca) }}
            />
          ))}
        </div>
        {factores.map((factor) => (
          <Tooltip key={factor.factor}>
            <TooltipTrigger asChild>
              <div className="flex min-h-0 flex-1 items-center rounded-md transition-colors hover:bg-foreground/[0.04]">
                <span className="w-32 shrink-0 truncate pr-3 text-right text-muted-foreground">{factor.factor}</span>
                <span className="relative h-4 flex-1">
                  <span
                    className="absolute top-1/2 h-[3px] -translate-y-1/2 rounded-full bg-chart-1/45"
                    style={{ left: lugar(factor.ic[0]), right: `calc(100% - ${lugar(factor.ic[1])})` }}
                  />
                  <span
                    className="absolute top-1/2 size-2.5 -translate-x-1/2 -translate-y-1/2 rounded-full bg-chart-1 ring-2 ring-white"
                    style={{ left: lugar(factor.odds) }}
                  />
                </span>
                <span className="w-12 shrink-0 text-right font-semibold tabular-nums">{decimal(factor.odds, 2)}</span>
              </div>
            </TooltipTrigger>
            <TooltipContent>
              {factor.factor}: odds ratio ajustada {decimal(factor.odds, 2)}, intervalo de {decimal(factor.ic[0], 2)} a{" "}
              {decimal(factor.ic[1], 2)}
            </TooltipContent>
          </Tooltip>
        ))}
      </div>
      <div className="relative mr-12 ml-32 h-5 text-[11px] text-muted-foreground tabular-nums">
        {visibles.map((marca) => (
          <span key={marca} className="absolute top-1 -translate-x-1/2" style={{ left: lugar(marca) }}>
            {marca < 1 ? decimal(marca, marca < 0.2 ? 3 : 2) : marca}
          </span>
        ))}
      </div>
    </div>
  )
}

/** Tasa de graves con y sin cada factor: dos barras por fila sobre la misma escala. */
const Tasas = ({ factores }: { factores: Factor[] }) => {
  const maximo = Math.max(...factores.flatMap((factor) => [factor.con, factor.sin]), 0) || 1
  return (
    <ul className="flex min-h-0 flex-1 flex-col text-xs" style={{ maxHeight: `calc(${factores.length} * clamp(52px, 7vh, 80px))` }}>
      {factores.map((factor) => (
        <li
          key={factor.factor}
          className="grid min-h-0 flex-1 grid-cols-[8rem_minmax(0,1fr)] items-center gap-3 border-b border-foreground/[0.06] last:border-0"
        >
          <span className="truncate text-right text-muted-foreground" title={factor.factor}>
            {factor.factor}
          </span>
          <span className="grid gap-1">
            {SERIES_FACTOR.map((serie) => (
              <span key={serie.clave} className="flex items-center gap-2.5">
                <span className="h-1.5 flex-1 rounded-full bg-foreground/[0.06]">
                  <span
                    className="block h-full rounded-full"
                    style={{ width: `${Math.max(1.5, (100 * factor[serie.clave]) / maximo)}%`, background: serie.color, opacity: 0.92 }}
                  />
                </span>
                <span className="w-11 shrink-0 text-right font-semibold tabular-nums">{decimal(factor[serie.clave])} %</span>
              </span>
            ))}
          </span>
        </li>
      ))}
    </ul>
  )
}

export const Gravedad = conDatos("gravedad", ({ caso }) => (
  <Pagina
    cifras={
      <>
        <Cifra icono={Gauge} nombre="PR-AUC en validación cruzada" valor={decimal(caso.metricas.pr_auc_cv, 3)} detalle="EBM" />
        <Cifra icono={TriangleAlert} nombre="Tasa base de graves" valor={`${decimal(100 * caso.metricas.tasa_base)} %`} detalle="De los accidentes" />
        <Cifra
          icono={Target}
          nombre="Graves detectados"
          valor={`${caso.metricas.graves_detectados} de ${caso.metricas.graves_test}`}
          detalle="Conjunto de prueba"
        />
        <Cifra icono={Flag} nombre="Accidentes con aviso" valor={`${caso.metricas.avisos} de ${caso.metricas.test}`} detalle="Conjunto de prueba" />
      </>
    }
  >
    <Columna className="col-span-5">
      <Tarjeta icono={TriangleAlert} titulo="Accidentes graves con y sin cada factor" accion={<Leyenda series={SERIES_FACTOR} />}>
        <Tasas factores={caso.factores} />
      </Tarjeta>
      <Tarjeta icono={Trophy} titulo="PR-AUC por modelo en validación cruzada">
        <Barras
          nombre="PR-AUC"
          cifras={3}
          datos={caso.validacion.map((fila, indice) => ({ etiqueta: fila.modelo, valor: fila.pr_auc, tenue: indice > 0 }))}
        />
      </Tarjeta>
    </Columna>
    <Columna>
      <Tarjeta icono={Scale} titulo="Odds ratio ajustada de cada factor">
        <Bosque factores={caso.factores} />
      </Tarjeta>
      <Tarjeta icono={CircleGauge} titulo="En el conjunto de prueba" cuerpo="justify-center gap-4">
        <Medidor valor={caso.metricas.graves_detectados} total={caso.metricas.graves_test} nombre="Accidentes graves que el modelo avisa" />
        <Medidor valor={caso.metricas.avisos} total={caso.metricas.test} nombre="Accidentes que hay que revisar para lograrlo" />
      </Tarjeta>
    </Columna>
    <Conclusiones caso={caso} icono={BrainCircuit} />
  </Pagina>
))

const EJES_PERFIL = [
  ["por_1000", "Por 1.000 hab.", (v: number) => decimal(v)],
  ["densidad", "Densidad", (v: number) => `${entero(v)} hab./km²`],
  ["mayores", "Mayores de 65", (v: number) => `${decimal(v)} %`],
  ["renta", "Renta", (v: number) => `${entero(v)} €`],
  ["tiempo", "Respuesta", (v: number) => `${decimal(v)} min`],
] as const

export const Segmentacion = conDatos("segmentacion", ({ caso }) => {
  // Grupo elegido en la leyenda, la tabla o el anillo: se resalta en todos los gráficos.
  const [elegido, setElegido] = useState<number | null>(null)
  const alternar = (indice: number) => setElegido((antes) => (antes === indice ? null : indice))
  const fuera = (indice: number) => elegido !== null && elegido !== indice
  // Cada variable va de 0 a 100 sobre el grupo que más tiene: así caben en un mismo radar.
  const perfil = EJES_PERFIL.map(([clave, nombre]) => {
    const maximo = Math.max(...caso.grupos.map((grupo) => grupo[clave]))
    return {
      clave,
      nombre,
      ...Object.fromEntries(caso.grupos.map((grupo, indice) => [`g${indice}`, Math.round((100 * grupo[clave]) / maximo)])),
    }
  })
  const series = caso.grupos.map((grupo, indice) => ({ nombre: grupo.grupo, color: COLOR_GRUPO[indice] }))
  const total = caso.grupos.reduce((suma, grupo) => suma + grupo.activaciones, 0)
  return (
    <Pagina
      filas="grid-rows-[minmax(0,1fr)_auto]"
      cifras={
        <>
          <Cifra icono={Users} nombre="Grupos de distritos" valor={String(caso.grupos.length)} detalle={`${caso.metricas.distritos} distritos`} />
          <Cifra icono={Gauge} nombre="Silueta" valor={decimal(caso.metricas.silueta, 3)} detalle="Separación entre grupos" />
          <Cifra
            icono={Timer}
            nombre="Densidad y respuesta"
            valor={decimal(caso.metricas.correlacion_densidad_tiempo, 2)}
            detalle="Correlación"
          />
          <Cifra
            icono={Target}
            nombre="Activaciones del grupo denso"
            valor={`${Math.round((100 * caso.grupos[0].activaciones) / total)} %`}
            detalle={`${caso.grupos[0].distritos} distritos`}
          />
        </>
      }
    >
      <Tarjeta className="col-span-4" icono={RadarIcono} titulo="Perfil de cada grupo (máximo = 100)">
        <Marco proporcion={1.45} ancho={440}>
          <RadarChart data={perfil} outerRadius="68%">
            <PolarGrid strokeOpacity={0.7} />
            <PolarAngleAxis dataKey="nombre" tick={{ fontSize: 11 }} />
            <ChartTooltip
              cursor={false}
              content={({ active, payload }) => {
                const eje = EJES_PERFIL.find(([clave]) => clave === (payload?.[0]?.payload as { clave?: string } | undefined)?.clave)
                if (!active || !eje) return null
                return (
                  <Ayuda titulo={eje[1]}>
                    {caso.grupos.map((grupo, indice) => (
                      <span key={grupo.grupo}>{filaAyuda(grupo.grupo, eje[2](grupo[eje[0]]), COLOR_GRUPO[indice])}</span>
                    ))}
                  </Ayuda>
                )
              }}
            />
            {caso.grupos.map((grupo, indice) => (
              <Radar
                key={grupo.grupo}
                dataKey={`g${indice}`}
                stroke={COLOR_GRUPO[indice]}
                strokeWidth={2}
                strokeOpacity={fuera(indice) ? 0.2 : 1}
                fill={COLOR_GRUPO[indice]}
                fillOpacity={fuera(indice) ? 0.02 : elegido === indice ? 0.3 : 0.12}
                isAnimationActive={false}
              />
            ))}
          </RadarChart>
        </Marco>
        <Leyenda series={series} elegida={elegido} alPulsar={alternar} />
      </Tarjeta>
      <Tarjeta className="col-span-5" icono={ChartScatter} titulo="Densidad y tiempo de respuesta por distrito">
        <Marco proporcion={1.6}>
          <ScatterChart margin={{ left: 0, right: 12, top: 8, bottom: 18 }}>
            <CartesianGrid strokeOpacity={0.6} />
            <XAxis
              type="number"
              dataKey="densidad"
              tickLine={false}
              axisLine={false}
              tickMargin={6}
              label={{ value: "Miles de habitantes por km²", position: "insideBottom", offset: -12, className: EJE }}
            />
            <YAxis
              type="number"
              dataKey="tiempo"
              domain={[6, 11]}
              tickLine={false}
              axisLine={false}
              width={40}
              label={{ value: "Minutos", angle: -90, position: "insideLeft", className: EJE }}
            />
            <ChartTooltip
              cursor={false}
              content={({ active, payload }) => {
                const punto = payload?.[0]?.payload as Datos["segmentacion"]["puntos"][number] | undefined
                if (!active || !punto) return null
                return (
                  <Ayuda titulo={punto.distrito}>
                    {filaAyuda(caso.grupos[punto.grupo].grupo, "", COLOR_GRUPO[punto.grupo])}
                    {filaAyuda("Habitantes por km²", entero(punto.densidad * 1000))}
                    {filaAyuda("Tiempo de respuesta", `${decimal(punto.tiempo)} min`)}
                  </Ayuda>
                )
              }}
            />
            {caso.grupos.map((grupo, indice) => (
              <Scatter
                key={grupo.grupo}
                name={grupo.grupo}
                data={caso.puntos.filter((punto) => punto.grupo === indice)}
                fill={COLOR_GRUPO[indice]}
                fillOpacity={fuera(indice) ? 0.12 : 0.8}
                stroke="var(--card)"
                strokeWidth={2}
                isAnimationActive={false}
              />
            ))}
          </ScatterChart>
        </Marco>
        <Leyenda series={series} elegida={elegido} alPulsar={alternar} />
      </Tarjeta>
      <div className="col-span-3 row-span-2 grid min-h-0 grid-cols-subgrid">
        <Conclusiones caso={caso} icono={BrainCircuit} />
      </div>
      <Tarjeta className="col-span-9" icono={Table2} titulo="Perfil medio de cada grupo">
        <Table className="text-[13px] [&_td]:px-1.5 [&_th]:px-1.5">
          <TableHeader>
            <TableRow className="hover:bg-transparent">
              <TableHead className="h-8">Grupo</TableHead>
              <TableHead className="h-8 w-[28%]">Activaciones</TableHead>
              {["Distritos", "Por 1.000 hab.", "Respuesta", "Renta", "+65 años"].map((columna) => (
                <TableHead key={columna} className="h-8 text-right">
                  {columna}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {caso.grupos.map((grupo, indice) => (
              <TableRow
                key={grupo.grupo}
                data-state={elegido === indice ? "selected" : undefined}
                onClick={() => alternar(indice)}
                className={cn("cursor-pointer transition-opacity", fuera(indice) && "opacity-45")}
              >
                <TableCell className="py-1.5 font-semibold">
                  <span className="inline-flex items-center gap-2">
                    <span className="size-2.5 rounded-[3px]" style={{ background: COLOR_GRUPO[indice] }} />
                    {grupo.grupo}
                  </span>
                </TableCell>
                <TableCell className="py-1.5">
                  {/* Parte de las activaciones de la ciudad que caen en el grupo. */}
                  <span className="flex items-center gap-2.5">
                    <span className="h-1.5 min-w-8 flex-1 rounded-full bg-foreground/[0.06]">
                      <span
                        className="block h-full rounded-full"
                        style={{ width: `${(100 * grupo.activaciones) / total}%`, background: COLOR_GRUPO[indice], opacity: 0.92 }}
                      />
                    </span>
                    <span className="shrink-0 text-right whitespace-nowrap tabular-nums">
                      {entero(grupo.activaciones)} · <span className="font-semibold">{Math.round((100 * grupo.activaciones) / total)} %</span>
                    </span>
                  </span>
                </TableCell>
                {[
                  String(grupo.distritos),
                  decimal(grupo.por_1000),
                  `${decimal(grupo.tiempo)} min`,
                  `${entero(grupo.renta)} €`,
                  `${decimal(grupo.mayores)} %`,
                ].map((celda, columna) => (
                  <TableCell key={columna} className="py-1.5 text-right tabular-nums">
                    {celda}
                  </TableCell>
                ))}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Tarjeta>
    </Pagina>
  )
})

/** «11 de 16» → 0,69; lo que no es una proporción, nada. */
const proporcion = (texto: string) => {
  const partes = /^(\d+) de (\d+)$/.exec(texto)
  return partes ? Number(partes[1]) / Number(partes[2]) : null
}

const Medida = ({ texto, color }: { texto: string; color: string }) => {
  const parte = proporcion(texto)
  return (
    <div className="flex items-center gap-3">
      {/* Solo las proporciones llevan barra: un tiempo o un dato que no existía no son «cero de algo». */}
      {parte === null ? (
        <span className="flex-1" />
      ) : (
        <span className="h-[7px] flex-1 rounded-full bg-foreground/[0.06]">
          <span className="block h-full rounded-full" style={{ width: `${Math.max(parte > 0 ? 2 : 0, 100 * parte)}%`, background: color }} />
        </span>
      )}
      <span className="w-16 shrink-0 text-right font-semibold whitespace-nowrap tabular-nums">{texto}</span>
    </div>
  )
}

const SERIES_ANTES = [
  { nombre: "Antes", color: "var(--chart-suave)" },
  { nombre: "Ahora", color: "var(--chart-1)" },
]

const Consulta = ({ caso }: { caso: Datos["rag"] }) => (
  <Pagina
    cifras={
      <>
        <Cifra
          icono={ClipboardCheck}
          nombre="Preguntas bien respondidas"
          valor={`${caso.metricas.correctas} de ${caso.metricas.preguntas}`}
          detalle="Evaluación del agente"
        />
        <Cifra icono={Timer} nombre="Tiempo por pregunta" valor={`${caso.metricas.segundos} s`} detalle="Mediana" />
        <Cifra icono={Database} nombre="Partes indexados" valor={entero(caso.metricas.partes)} detalle="Accidentes de tráfico" />
        <Cifra icono={FileText} nombre="Pasajes" valor={entero(caso.metricas.pasajes)} detalle={`${caso.metricas.documentos} procedimientos`} />
      </>
    }
  >
    <Tarjeta
      className="col-span-9"
      icono={ListChecks}
      titulo="Antes y después de añadir recuentos, cálculos y juez"
      accion={<Leyenda series={SERIES_ANTES} />}
    >
      <ul className="flex h-full min-h-0 flex-1 flex-col text-[13px]" style={{ maxHeight: `calc(${caso.evaluacion.length} * clamp(60px, 8.4vh, 96px))` }}>
        {caso.evaluacion.map((fila) => (
          <li key={fila.prueba} className="grid min-h-0 flex-1 grid-cols-[minmax(0,5fr)_minmax(0,6fr)] items-center gap-6 border-b border-foreground/[0.06] last:border-0">
            <span className="leading-5">{fila.prueba}</span>
            <span className="grid gap-1.5">
              <Medida texto={fila.antes} color="var(--chart-suave)" />
              <Medida texto={fila.ahora} color="var(--chart-1)" />
            </span>
          </li>
        ))}
      </ul>
    </Tarjeta>
    <Conclusiones caso={caso} icono={Bot} />
  </Pagina>
)

const PRIORIDADES = [
  { clave: "alta", nombre: "Alta", color: ESCALA[0] },
  { clave: "media", nombre: "Media", color: ESCALA[1] },
  { clave: "baja", nombre: "Baja", color: ESCALA[2] },
] as const

const Triaje = ({ caso }: { caso: Datos["triaje"] }) => (
  <Pagina
    cifras={
      <>
        <Cifra icono={ListChecks} nombre="Tipos en el catálogo" valor={String(caso.metricas.tipos)} detalle="Emergencias" />
        <Cifra icono={Stethoscope} nombre="Requieren médico" valor={String(caso.metricas.con_medico)} detalle="Tipos" />
        <Cifra icono={PhoneCall} nombre="Relatos de evaluación" valor={String(caso.metricas.relatos)} detalle="Llamadas de prueba" />
        <Cifra icono={TriangleAlert} nombre="Relatos ambiguos" valor={String(caso.metricas.ambiguos)} detalle="Piden preguntar" />
      </>
    }
  >
    <Columna className="col-span-5">
      <Tarjeta icono={Grid3x3} titulo="Tipos del catálogo por categoría y prioridad">
        <Calor
          filas={caso.catalogo.map((fila) => fila.categoria)}
          columnas={PRIORIDADES.map((prioridad) => prioridad.nombre)}
          valores={caso.catalogo.map((fila) => PRIORIDADES.map((prioridad) => fila[prioridad.clave]))}
          tope={34}
          rotulo={(f, c) => String(caso.catalogo[f][PRIORIDADES[c].clave] || "")}
          ayuda={(f, c) => ({
            titulo: `${caso.catalogo[f].categoria} · prioridad ${PRIORIDADES[c].nombre.toLowerCase()}`,
            filas: [["Tipos", String(caso.catalogo[f][PRIORIDADES[c].clave])]],
          })}
        />
      </Tarjeta>
      <Tarjeta icono={Shapes} titulo="Tipos por categoría">
        <Barras
          nombre="Tipos"
          datos={caso.catalogo
            .map((fila) => ({ etiqueta: fila.categoria, valor: fila.alta + fila.media + fila.baja }))
            .sort((a, b) => b.valor - a.valor)}
        />
      </Tarjeta>
    </Columna>
    <Columna>
      <Tarjeta icono={Flag} titulo="Tipos por prioridad">
        <Rosquilla
          nombre="Tipos"
          datos={PRIORIDADES.map((prioridad) => ({
            etiqueta: prioridad.nombre,
            valor: caso.catalogo.reduce((suma, fila) => suma + fila[prioridad.clave], 0),
            color: prioridad.color,
          }))}
        />
      </Tarjeta>
      <Tarjeta icono={PhoneCall} titulo="Relatos de evaluación">
        <Rosquilla
          nombre="Relatos"
          datos={[
            { etiqueta: "Claros", valor: caso.metricas.claros },
            { etiqueta: "Ambiguos", valor: caso.metricas.ambiguos },
            { etiqueta: "No son emergencia", valor: caso.metricas.no_emergencia },
          ]}
        />
      </Tarjeta>
    </Columna>
    <Conclusiones caso={caso} icono={Bot} />
  </Pagina>
)

export const EvaluacionConsulta = conDatos("rag", Consulta)
export const CatalogoTriaje = conDatos("triaje", Triaje)
