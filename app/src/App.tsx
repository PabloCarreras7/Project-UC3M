import { useEffect, useState, type ComponentType } from "react"
import {
  Activity,
  Bot,
  CarFront,
  Database,
  LayoutDashboard,
  MessagesSquare,
  PhoneCall,
  Shapes,
  Siren,
  TrendingUp,
  TriangleAlert,
  type TipoIcono,
} from "@/lib/iconos"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import {
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarGroupContent,
  SidebarGroupLabel,
  SidebarHeader,
  SidebarInset,
  SidebarMenu,
  SidebarMenuButton,
  SidebarMenuItem,
  SidebarProvider,
  SidebarRail,
  SidebarTrigger,
} from "@/components/ui/sidebar"
import { Skeleton } from "@/components/ui/skeleton"
import { TooltipProvider } from "@/components/ui/tooltip"
import Accidentes from "@/analisis/Accidentes"
import Emergencias from "@/analisis/Emergencias"
import Filtros, { type Campo } from "@/analisis/Filtros"
import Resumen from "@/analisis/Resumen"
import Consulta from "@/consulta/Consulta"
import Datos from "@/datos/Datos"
import { useDatos, type Analisis, type Cifras, type Filtros as Valores, type Opciones } from "@/lib/api"
import { CatalogoTriaje, EvaluacionConsulta, Gravedad, Segmentacion, Volumen } from "@/modelos/Modelos"
import Triaje from "@/triaje/Triaje"

type Seccion = {
  id: string
  nombre: string
  icono: TipoIcono
  /** Las secciones de análisis reciben las cifras filtradas; las demás se bastan solas. */
  analisis?: ComponentType<Analisis>
  vista?: ComponentType
  filtros?: Campo[]
}

const TODOS: Campo[] = ["distrito", "mes", "franja", "categoria"]

const GRUPOS: { nombre: string; secciones: Seccion[] }[] = [
  {
    nombre: "Análisis",
    secciones: [
      { id: "resumen", nombre: "Resumen", icono: LayoutDashboard, analisis: Resumen, filtros: TODOS },
      { id: "emergencias", nombre: "Emergencias", icono: Siren, analisis: Emergencias, filtros: TODOS },
      { id: "accidentes", nombre: "Accidentes", icono: CarFront, analisis: Accidentes, filtros: ["mes", "franja"] },
    ],
  },
  {
    nombre: "Modelos",
    secciones: [
      { id: "volumen", nombre: "Volumen", icono: TrendingUp, vista: Volumen },
      { id: "gravedad", nombre: "Gravedad", icono: TriangleAlert, vista: Gravedad },
      { id: "segmentacion", nombre: "Segmentación", icono: Shapes, vista: Segmentacion },
      { id: "agente-consulta", nombre: "Agente de consulta", icono: Bot, vista: EvaluacionConsulta },
      { id: "agente-triaje", nombre: "Agente de triaje", icono: Activity, vista: CatalogoTriaje },
    ],
  },
  {
    nombre: "Asistentes",
    secciones: [
      { id: "consulta", nombre: "Consulta", icono: MessagesSquare, vista: Consulta },
      { id: "triaje", nombre: "Triaje", icono: PhoneCall, vista: Triaje },
    ],
  },
  { nombre: "Datos", secciones: [{ id: "datos", nombre: "Datos limpios", icono: Database, vista: Datos }] },
]

const SECCIONES = GRUPOS.flatMap((grupo) => grupo.secciones)
const SIN_FILTROS: Valores = { distrito: null, mes: null, categoria: null, franja: null }

const consulta = (filtros: Valores) => {
  const parametros = new URLSearchParams()
  for (const [clave, valor] of Object.entries(filtros)) {
    if (valor !== null) parametros.set(clave, String(valor))
  }
  return `/api/panel?${parametros}`
}

const inicial = () => SECCIONES.find((seccion) => seccion.id === window.location.hash.slice(1))?.id ?? "resumen"

const App = () => {
  const [abierta, setAbierta] = useState(inicial)
  // Cada sección se monta la primera vez que se abre y luego se conserva: ni el mapa ni la conversación se pierden.
  const [visitadas, setVisitadas] = useState(() => new Set([abierta]))
  const [filtros, setFiltros] = useState<Valores>(SIN_FILTROS)
  const opciones = useDatos<Opciones>("/api/opciones")
  const cifras = useDatos<Cifras>(consulta(filtros))
  const actual = SECCIONES.find((seccion) => seccion.id === abierta)!

  const abrir = (id: string) => {
    setAbierta(id)
    setVisitadas((antes) => new Set(antes).add(id))
    window.history.replaceState(null, "", `#${id}`)
    window.scrollTo({ top: 0 })
  }

  useEffect(() => {
    const alCambiar = () => abrir(inicial())
    window.addEventListener("hashchange", alCambiar)
    return () => window.removeEventListener("hashchange", alCambiar)
  }, [])

  const alternar: Analisis["alternar"] = (clave, valor) =>
    setFiltros((antes) => ({ ...antes, [clave]: antes[clave] === valor ? null : valor }))
  const fijar: Analisis["fijar"] = (cambios) =>
    setFiltros((antes) => {
      const claves = Object.keys(cambios) as (keyof Valores)[]
      const puestos = claves.every((clave) => antes[clave] === cambios[clave])
      return { ...antes, ...(puestos ? Object.fromEntries(claves.map((clave) => [clave, null])) : cambios) }
    })
  const error = cifras.error ?? opciones.error

  return (
    <TooltipProvider>
      <SidebarProvider className="h-svh" style={{ "--sidebar-width": "13.5rem" } as React.CSSProperties}>
        <Sidebar collapsible="icon" variant="floating">
          {/* Al plegar, los iconos no se mueven: la barra se cierra sobre los textos, que se desvanecen. */}
          <SidebarHeader className="h-12 justify-center px-3.5">
            <img src="/avatar.svg" alt="SaludMadridAI" className="size-5 rounded-full" />
          </SidebarHeader>
          <SidebarContent className="overflow-x-hidden">
            {GRUPOS.map((grupo) => (
              <SidebarGroup key={grupo.nombre} className="py-1">
                {/* Plegada, el nombre del grupo deja en su hueco una línea que separa. */}
                <SidebarGroupLabel className="relative text-[11px] font-semibold tracking-wider text-muted-foreground/80 uppercase after:absolute after:left-2 after:h-px after:w-4 after:bg-foreground/15 after:opacity-0 after:transition-opacity after:duration-100 group-data-[collapsible=icon]:after:opacity-100 group-data-[collapsible=icon]:after:delay-150 group-data-[collapsible=icon]:after:duration-200">
                  <span className="transition-opacity duration-200 group-data-[collapsible=icon]:opacity-0 group-data-[collapsible=icon]:duration-120">{grupo.nombre}</span>
                </SidebarGroupLabel>
                <SidebarGroupContent>
                  <SidebarMenu>
                    {grupo.secciones.map((seccion) => (
                      <SidebarMenuItem key={seccion.id}>
                        <SidebarMenuButton
                          isActive={seccion.id === abierta}
                          tooltip={seccion.nombre}
                          onClick={() => abrir(seccion.id)}
                          className="rounded-lg font-medium text-foreground/70 transition-colors duration-150 data-active:bg-seleccion data-active:font-semibold data-active:text-foreground data-active:hover:bg-seleccion"
                        >
                          <seccion.icono />
                          <span className="transition-opacity duration-200 group-data-[collapsible=icon]:opacity-0 group-data-[collapsible=icon]:duration-120">{seccion.nombre}</span>
                        </SidebarMenuButton>
                      </SidebarMenuItem>
                    ))}
                  </SidebarMenu>
                </SidebarGroupContent>
              </SidebarGroup>
            ))}
          </SidebarContent>
          <SidebarFooter className="w-(--sidebar-width) shrink-0 flex-row items-center justify-between gap-3 px-4 pt-3 pb-4 transition-opacity duration-200 group-data-[collapsible=icon]:opacity-0 group-data-[collapsible=icon]:duration-120">
            <img src="/bluetab.svg" alt="Bluetab" className="h-4 w-auto" />
            <img src="/logo.png" alt="SaludMadridAI" className="h-7 w-auto" />
            <img src="/uc3m.svg" alt="Universidad Carlos III de Madrid" className="size-8" />
          </SidebarFooter>
          <SidebarRail />
        </Sidebar>

        <SidebarInset className="h-svh min-w-0 overflow-hidden bg-transparent">
          {/* La cabecera y las tarjetas comparten márgenes: el botón y los filtros acaban donde acaban las tarjetas. */}
          <header className="flex h-14 shrink-0 items-center gap-2.5 px-3">
            <SidebarTrigger className="vidrio-fino size-8 rounded-lg" />
            <h1 className="flex items-center gap-2 pl-1 text-[15px] font-semibold tracking-tight">
              <actual.icono className="size-4 text-muted-foreground" />
              {actual.nombre}
            </h1>
            {actual.filtros && opciones.datos && (
              <div className="ml-auto">
                <Filtros opciones={opciones.datos} valores={filtros} campos={actual.filtros} alCambiar={setFiltros} />
              </div>
            )}
          </header>

          {/* El margen de arriba deja sitio al canto y a la elevación de las tarjetas, que si no se cortan. */}
          <div className="-mt-2 min-h-0 flex-1 overflow-auto px-3 pt-2 pb-3">
            {SECCIONES.filter((seccion) => visitadas.has(seccion.id)).map((seccion) => (
              <section key={seccion.id} hidden={seccion.id !== abierta} className="h-full min-h-[38rem] min-w-[64rem]">
                {seccion.vista ? (
                  <seccion.vista />
                ) : cifras.datos && opciones.datos ? (
                  seccion.analisis && (
                    <seccion.analisis d={cifras.datos} opciones={opciones.datos} filtros={filtros} alternar={alternar} fijar={fijar} />
                  )
                ) : error ? (
                  <Alert variant="destructive">
                    <AlertTitle>No se han podido cargar los datos</AlertTitle>
                    <AlertDescription>Comprueba que el servidor está en marcha en el puerto 8001. {error}</AlertDescription>
                  </Alert>
                ) : (
                  <div className="grid h-full grid-rows-[auto_minmax(0,1fr)] gap-3">
                    <div className="grid grid-cols-4 gap-3">
                      {[0, 1, 2, 3].map((indice) => (
                        <Skeleton key={indice} className="h-[86px] rounded-2xl" />
                      ))}
                    </div>
                    <Skeleton className="rounded-2xl" />
                  </div>
                )}
              </section>
            ))}
          </div>
        </SidebarInset>
      </SidebarProvider>
    </TooltipProvider>
  )
}

export default App
