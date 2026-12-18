import { Bar, BarChart, CartesianGrid, Cell, Label, LabelList, Line, LineChart, Pie, PieChart, XAxis, YAxis } from "recharts"
import {
  ChartContainer,
  ChartLegend,
  ChartLegendContent,
  ChartTooltip,
  ChartTooltipContent,
  type ChartConfig,
} from "@/components/ui/chart"
import type { GraficoDatos } from "@/types"

const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]

/** «2024-03» → «mar»; «SAN BLAS» → «San Blas»; las siglas y los nombres normales no cambian. */
const rotulo = (grupo: string) => {
  const mes = /^\d{4}-(\d{2})$/.exec(grupo)
  if (mes) return MESES[Number(mes[1]) - 1] ?? grupo
  if (!/^[A-ZÁÉÍÓÚÑ ]{4,}$/.test(grupo)) return grupo
  return grupo
    .toLowerCase()
    .replace(/(^| )(\p{L})/gu, (_, espacio: string, letra: string) => espacio + letra.toUpperCase())
    .replace(/ (De|Del|La|Las|Los|Y) /g, (palabra) => palabra.toLowerCase())
}

const Grafico = ({ datos, ampliado }: { datos: GraficoDatos; ampliado: boolean }) => {
  const { tipo, series, unidad } = datos
  const cifra = (valor: unknown) =>
    `${Number(valor).toLocaleString("es-ES", { maximumFractionDigits: 2, useGrouping: true })}${unidad ? ` ${unidad}` : ""}`
  const sectores = tipo === "sectores"
  const filas = datos.filas.map((fila, index) => ({
    grupo: rotulo(fila.grupo),
    clave: `s${index}`,
    // Recharts da prioridad al color de la fila: en barras y líneas manda el de la serie.
    ...(sectores && { fill: `var(--chart-${index + 1})` }),
    ...Object.fromEntries(fila.valores.map((valor, serie) => [`s${serie}`, valor])),
  }))
  // Los colores siguen a la serie o, en un reparto, al sector.
  const config: ChartConfig = Object.fromEntries(
    (sectores ? filas.map((fila) => fila.grupo) : series).map((nombre, index) => [
      `s${index}`,
      { label: nombre, color: `var(--chart-${index + 1})` },
    ]),
  )
  const varias = series.length > 1
  const descripcion = `${datos.titulo}. ${datos.filas
    .map((fila) => `${fila.grupo}: ${fila.valores.map(cifra).join(", ")}`)
    .join("; ")}`

  const fila = (valor: unknown, nombre: unknown, color: string) => (
    <span className="flex w-full items-center gap-2">
      <span className="h-2.5 w-2.5 shrink-0 rounded-[2px]" style={{ background: color }} />
      <span className="text-muted-foreground">{String(nombre)}</span>
      <span className="ml-auto pl-3 font-medium tabular-nums text-foreground">{cifra(valor)}</span>
    </span>
  )
  const ayuda = (
    <ChartTooltip
      cursor={tipo === "lineas" ? { stroke: "#c2c2c2" } : { fill: "#f4f4f5" }}
      content={
        <ChartTooltipContent
          hideLabel={sectores}
          formatter={(valor, nombre, item) => {
            const clave = String(sectores ? (item.payload as { clave: string }).clave : nombre)
            return fila(valor, config[clave]?.label ?? nombre, `var(--color-${clave})`)
          }}
        />
      }
    />
  )
  const clase = ampliado ? "aspect-auto h-full w-full" : "aspect-auto w-full"

  if (sectores) {
    const total = datos.filas.reduce((suma, item) => suma + item.valores[0], 0)
    return (
      <div className={ampliado ? "h-full p-6" : "p-4"}>
        <ChartContainer config={config} role="img" aria-label={descripcion} className={clase} style={ampliado ? undefined : { height: 280 }}>
          <PieChart>
            {ayuda}
            <Pie
              data={filas}
              dataKey="s0"
              nameKey="clave"
              innerRadius="55%"
              outerRadius="82%"
              stroke="#ffffff"
              strokeWidth={2}
              isAnimationActive={false}
            >
              {filas.map((item) => (
                <Cell key={item.clave} fill={item.fill} />
              ))}
              <Label position="center" value={cifra(total)} className="fill-foreground text-2xl font-semibold" />
            </Pie>
            <ChartLegend content={<ChartLegendContent nameKey="clave" />} />
          </PieChart>
        </ChartContainer>
      </div>
    )
  }

  if (tipo === "lineas") {
    return (
      <div className={ampliado ? "h-full p-6" : "p-4"}>
        <ChartContainer config={config} role="img" aria-label={descripcion} className={clase} style={ampliado ? undefined : { height: 280 }}>
          <LineChart data={filas} margin={{ left: 4, right: 20, top: 12 }}>
            <CartesianGrid vertical={false} stroke="#e7e7e7" />
            <XAxis dataKey="grupo" tickLine={false} axisLine={{ stroke: "#c2c2c2" }} tickMargin={8} />
            <YAxis tickLine={false} axisLine={false} width={48} tickFormatter={cifra} />
            {ayuda}
            {series.map((nombre, index) => (
              <Line
                key={nombre}
                dataKey={`s${index}`}
                type="linear"
                stroke={`var(--color-s${index})`}
                strokeWidth={2}
                dot={{ r: 4, fill: `var(--color-s${index})`, stroke: "#ffffff", strokeWidth: 2 }}
                activeDot={{ r: 6 }}
                isAnimationActive={false}
              />
            ))}
            {varias && <ChartLegend content={<ChartLegendContent />} />}
          </LineChart>
        </ChartContainer>
      </div>
    )
  }

  // Barras horizontales: los nombres de distrito o de colisión no caben debajo de una columna.
  const alto = Math.max(160, filas.length * (varias ? 18 * series.length + 12 : 30) + (varias ? 60 : 24))
  const ancho = Math.min(190, Math.max(...filas.map((item) => item.grupo.length)) * 7 + 12)
  return (
    <div className={ampliado ? "h-full overflow-y-auto p-6" : "p-4"}>
      <ChartContainer
        config={config}
        role="img"
        aria-label={descripcion}
        className="aspect-auto w-full"
        style={{ height: ampliado ? `max(100%, ${alto}px)` : alto }}
      >
        <BarChart data={filas} layout="vertical" margin={{ left: 0, right: 56 }} barGap={2}>
          <XAxis type="number" hide domain={[0, "dataMax"]} />
          <YAxis
            type="category"
            dataKey="grupo"
            width={ancho}
            interval={0}
            tickLine={false}
            axisLine={{ stroke: "#c2c2c2" }}
          />
          {ayuda}
          {series.map((nombre, index) => (
            <Bar
              key={nombre}
              dataKey={`s${index}`}
              fill={`var(--color-s${index})`}
              radius={[0, 4, 4, 0]}
              maxBarSize={22}
              isAnimationActive={false}
            >
              <LabelList
                dataKey={`s${index}`}
                position="right"
                className="fill-foreground text-xs tabular-nums"
                formatter={cifra}
              />
            </Bar>
          ))}
          {varias && <ChartLegend content={<ChartLegendContent />} />}
        </BarChart>
      </ChartContainer>
    </div>
  )
}

export default Grafico
