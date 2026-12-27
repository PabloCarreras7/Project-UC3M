import { useEffect, useRef, useState } from "react"
import {
  Calendar,
  ChevronLeft,
  ChevronRight,
  Download,
  FileSpreadsheet,
  Folder,
  FolderOpen,
  Hash,
  ToggleLeft,
  Type,
  type TipoIcono,
} from "@/lib/iconos"
import {
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbList,
  BreadcrumbPage,
  BreadcrumbSeparator,
} from "@/components/ui/breadcrumb"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardFooter, CardHeader } from "@/components/ui/card"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import { Skeleton } from "@/components/ui/skeleton"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { useDatos } from "@/lib/api"
import { ConFicha } from "@/analisis/graficos"
import { filas } from "@/analisis/detalles"
import { corto, decimal, entero } from "@/lib/formato"
import { cn } from "@/lib/utils"

type Archivo = { id: string; descripcion: string; archivo: string; carpeta: string; bytes: number; filas: number; columnas: number }
type Celda = string | number | boolean | null
type Perfil = {
  vacios: number
  distintos: number
  min: number | null
  max: number | null
  media: number | null
  frecuente: string | null
}
type Pagina = { columnas: string[]; filas: Celda[][]; total: number; perfil: Perfil[] }

const numero = (valor: number) => (Number.isInteger(valor) ? String(valor) : decimal(valor, 2))

/** Resumen de una columna, para la ayuda de su cabecera. */
const resumir = ({ vacios, distintos, min, max, media, frecuente }: Perfil) =>
  filas(
    ["Sin dato", vacios ? `${decimal(vacios)} %` : "Ninguno"],
    ["Valores distintos", entero(distintos)],
    min !== null && ["Mínimo", numero(min)],
    max !== null && ["Máximo", numero(max)],
    media !== null && ["Media", decimal(media, 2)],
    frecuente !== null && ["Más frecuente", corto(frecuente, 28)],
  )

const ALTO_FILA = 33
const ALTO_CABECERA = 36

const peso = (bytes: number) => (bytes >= 1e6 ? `${decimal(bytes / 1e6)} MB` : `${entero(Math.max(1, Math.round(bytes / 1e3)))} kB`)

/** Icono del tipo de una columna, por lo que hay en la página. */
const tipo = (valores: Celda[]): TipoIcono => {
  const llenos = valores.filter((valor) => valor !== null)
  if (llenos.length && llenos.every((valor) => typeof valor === "number")) return Hash
  if (llenos.length && llenos.every((valor) => typeof valor === "boolean")) return ToggleLeft
  if (llenos.length && llenos.every((valor) => typeof valor === "string" && /^\d{4}-\d{2}-\d{2}/.test(valor))) return Calendar
  return Type
}

const Datos = () => {
  const [id, setId] = useState("activaciones_limpio")
  const [inicio, setInicio] = useState(0)
  const [abierta, setAbierta] = useState(true)
  // Caben las filas que caben: la tabla no tiene barra vertical.
  const [tam, setTam] = useState(0)
  const hueco = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!hueco.current) return
    const medir = () => {
      const alto = hueco.current?.clientHeight ?? 0
      if (alto > 0) setTam(Math.min(100, Math.max(3, Math.floor((alto - ALTO_CABECERA - 2) / ALTO_FILA))))
    }
    const observador = new ResizeObserver(medir)
    observador.observe(hueco.current)
    medir()
    return () => observador.disconnect()
  }, [])

  const lista = useDatos<Archivo[]>("/api/datasets")
  const tabla = useDatos<Pagina>(tam ? `/api/datasets/${id}?pagina=${Math.floor(inicio / tam)}&tam=${tam}` : null)
  const elegido = lista.datos?.find((archivo) => archivo.id === id)
  const carpeta = lista.datos?.[0]?.carpeta ?? "data_clean"
  const total = tabla.datos?.total ?? 0
  const primera = tam ? Math.floor(inicio / tam) * tam : 0
  const Carpeta = abierta ? FolderOpen : Folder

  return (
    <div className="grid h-full grid-cols-12 gap-3">
      {/* La carpeta: una pestaña con su nombre y, dentro, los archivos tal como están guardados. */}
      <Collapsible open={abierta} onOpenChange={setAbierta} className="col-span-3 flex min-h-0 flex-col">
        <CollapsibleTrigger asChild>
          <button
            type="button"
            className={cn(
              "vidrio relative z-10 flex h-10 w-fit max-w-full cursor-pointer items-center gap-2 px-3.5 text-[13px] font-semibold outline-none",
              abierta ? "-mb-px rounded-t-xl pb-px [clip-path:inset(-24px_-24px_0_-24px)]" : "rounded-xl",
            )}
          >
            <Carpeta className="size-4 text-chart-4" />
            {carpeta}
            <span className="font-medium text-muted-foreground tabular-nums">{lista.datos?.length ?? ""}</span>
          </button>
        </CollapsibleTrigger>
        <CollapsibleContent asChild>
          <Card size="sm" className="min-h-0 flex-1 rounded-tl-none py-2">
            <CardContent className="min-h-0 flex-1 gap-0 overflow-y-auto px-2">
              {!lista.datos && <Skeleton className="h-full w-full rounded-xl" />}
              {(lista.datos ?? []).map((archivo) => {
                const activo = archivo.id === id
                return (
                  <button
                    key={archivo.id}
                    type="button"
                    aria-current={activo}
                    onClick={() => {
                      setId(archivo.id)
                      setInicio(0)
                    }}
                    className={cn(
                      "flex max-h-14 min-h-11 flex-1 cursor-pointer items-center gap-2.5 rounded-xl px-2 text-left transition-colors outline-none",
                      activo
                        ? "bg-seleccion"
                        : "hover:bg-foreground/[0.05] focus-visible:bg-foreground/[0.05]",
                    )}
                  >
                    <FileSpreadsheet className={cn("size-[18px] shrink-0", activo ? "text-chart-6" : "text-muted-foreground")} />
                    <span className="flex min-w-0 flex-1 flex-col">
                      <span className="truncate text-[13px] leading-5 font-semibold">{archivo.archivo}</span>
                      <span className="truncate text-[11px] leading-4 text-muted-foreground tabular-nums">
                        {entero(archivo.filas)} filas · {archivo.columnas} columnas
                      </span>
                    </span>
                    <span className="shrink-0 text-[11px] text-muted-foreground tabular-nums">{peso(archivo.bytes)}</span>
                  </button>
                )
              })}
            </CardContent>
          </Card>
        </CollapsibleContent>
      </Collapsible>

      <Card size="sm" className="col-span-9 h-full min-h-0 gap-3">
        <CardHeader className="grid-cols-[1fr_auto] items-center">
          <div className="min-w-0">
            <Breadcrumb>
              <BreadcrumbList className="flex-nowrap gap-1.5 text-[13px] sm:gap-1.5">
                <BreadcrumbItem>
                  <Folder className="size-4 text-chart-4" />
                  {carpeta}
                </BreadcrumbItem>
                <BreadcrumbSeparator />
                <BreadcrumbItem className="min-w-0">
                  <BreadcrumbPage className="truncate font-semibold">{elegido?.archivo ?? `${id}.csv`}</BreadcrumbPage>
                </BreadcrumbItem>
              </BreadcrumbList>
            </Breadcrumb>
            <p className="mt-0.5 truncate text-xs text-muted-foreground">{elegido?.descripcion}</p>
          </div>
          <div className="flex items-center gap-3 text-xs text-muted-foreground tabular-nums">
            {elegido && (
              <span>
                {entero(elegido.filas)} filas · {elegido.columnas} columnas · {peso(elegido.bytes)}
              </span>
            )}
            <Button asChild variant="ghost" size="icon-sm" className="vidrio-fino size-8 rounded-lg text-foreground">
              <a href={`/api/datasets/${id}/csv`} download aria-label={`Descargar ${id}.csv`}>
                <Download />
              </a>
            </Button>
          </div>
        </CardHeader>
        <CardContent className="min-h-0 flex-1">
          <div ref={hueco} className="min-h-0 flex-1 overflow-hidden rounded-xl bg-white/60 ring-1 ring-foreground/[0.07]">
            {tabla.datos && (
              <Table>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    {tabla.datos.columnas.map((columna, indice) => {
                      const Icono = tipo(tabla.datos!.filas.map((fila) => fila[indice]))
                      return (
                        <TableHead key={columna} className={cn("h-9 bg-foreground/[0.03] text-xs font-semibold", Icono === Hash && "text-right")}>
                          <ConFicha titulo={columna} filas={tabla.datos!.perfil[indice] && resumir(tabla.datos!.perfil[indice])} lado="bottom">
                            <span className="inline-flex cursor-default items-center gap-1.5">
                              <Icono className="size-3 text-muted-foreground" />
                              {columna}
                            </span>
                          </ConFicha>
                        </TableHead>
                      )
                    })}
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {tabla.datos.filas.map((fila, indice) => (
                    <TableRow key={indice} className="border-foreground/[0.06]">
                      {fila.map((celda, columna) => (
                        <TableCell
                          key={columna}
                          title={typeof celda === "string" && celda.length > 36 ? celda : undefined}
                          className={cn("h-[33px] max-w-64 truncate py-0 text-[13px]", typeof celda === "number" && "text-right tabular-nums")}
                        >
                          {celda === null ? <span className="text-muted-foreground/60">–</span> : String(celda)}
                        </TableCell>
                      ))}
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
          </div>
        </CardContent>
        <CardFooter className="justify-end gap-2 text-xs text-muted-foreground">
          <span className="tabular-nums">
            {total > 0 && `${entero(primera + 1)}–${entero(Math.min(total, primera + tam))} de ${entero(total)}`}
          </span>
          <Button
            variant="ghost"
            size="icon-sm"
            className="vidrio-fino size-8 rounded-lg text-foreground"
            disabled={primera === 0}
            onClick={() => setInicio(Math.max(0, primera - tam))}
            aria-label="Página anterior"
          >
            <ChevronLeft />
          </Button>
          <Button
            variant="ghost"
            size="icon-sm"
            className="vidrio-fino size-8 rounded-lg text-foreground"
            disabled={primera + tam >= total}
            onClick={() => setInicio(primera + tam)}
            aria-label="Página siguiente"
          >
            <ChevronRight />
          </Button>
        </CardFooter>
      </Card>
    </div>
  )
}

export default Datos
