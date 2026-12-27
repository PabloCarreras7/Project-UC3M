import { lazy, Suspense, useEffect, useRef, useState } from "react"
import { AppWindow, ChartColumn, ChevronDown, MapPin, Table2, Wrench } from "@/lib/iconos"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import { AIChatInput } from "@/components/ui/ai-chat-input"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { Artefacto, Creando } from "@/consulta/artefacto"
import { Fragmento } from "@/consulta/fragmento"
import { entero } from "@/lib/formato"
import type { Cita, GraficoDatos, MapaDatos, Paso, Stats } from "@/lib/tipos"

// Pesan bastante: se cargan con el primer gráfico o el primer mapa.
const Grafico = lazy(() => import("@/consulta/grafico"))
const Mapa = lazy(() => import("@/consulta/mapa"))

const ESPERA_HERRAMIENTA = 3000

type Incidente = { incident: string; location: string; date: string; happened: string }

type Calculo = {
  id: string
  concepto: string
  expresion: string
  variables: Record<string, number>
  texto: string
  sin_origen: string[]
  cita: Cita | null
}

type Juicio = {
  estado: "aprobada" | "con_problemas" | "sin_revisar"
  resumen: string
  problemas: { gravedad: "grave" | "leve"; explicacion: string }[]
  correcciones: number
}

type Etapa = { id: string; tipo: "thinking" | "tool" | "artefacto"; texto: string; activa: boolean }

type Mensaje = {
  autor: "usuario" | "agente"
  texto: string
  etapas: Etapa[]
  incidentes: Incidente[]
  actuacion: Paso[]
  stats: Stats | null
  calculos: Calculo[]
  grafico: GraficoDatos | null
  mapa: MapaDatos | null
  juicio: Juicio | null
  pendiente: boolean
}

type Evento = {
  type: string
  thread_id?: string
  text?: string
  status?: string
  name?: string
  id?: string
  titulo?: string
  note?: string
  incidents?: Incidente[]
  actuacion?: Paso[]
  stats?: Stats | null
  calculos?: Calculo[]
  grafico?: GraficoDatos | null
  mapa?: MapaDatos | null
  juicio?: Juicio
}

const HERRAMIENTAS: Record<string, string> = {
  buscar_descripciones: "Buscando partes de accidentes",
  contar_partes: "Contando partes",
  listar_partes: "Listando partes",
  buscar_procedimientos: "Consultando procedimientos médicos",
  calcular: "Calculando",
  juez: "Comprobando la respuesta con las fuentes",
}

const mensaje = (autor: Mensaje["autor"], texto = ""): Mensaje => ({
  autor,
  texto,
  etapas: [],
  incidentes: [],
  actuacion: [],
  stats: null,
  calculos: [],
  grafico: null,
  mapa: null,
  juicio: null,
  pendiente: autor === "agente",
})

/** Lo que el agente va pensando y haciendo, una frase por línea. */
const Proceso = ({ etapas }: { etapas: Etapa[] }) => {
  const lineas = etapas.flatMap((etapa) => {
    if (etapa.tipo !== "thinking") return [{ ...etapa, clave: etapa.id }]
    const frases = etapa.texto
      .split(/\n+|(?<=[.!?])\s+/)
      .map((frase) => frase.trim())
      .filter(Boolean)
    return frases.map((frase, indice) => ({
      ...etapa,
      clave: `${etapa.id}-${indice}`,
      texto: frase,
      activa: etapa.activa && indice === frases.length - 1,
    }))
  })
  if (lineas.length === 0) return null
  return (
    <div className="mb-3">
      {lineas.map((linea, indice) => {
        const ultima = indice === lineas.length - 1
        return (
          <div key={linea.clave} className="flex gap-3">
            <div className="flex w-4 shrink-0 flex-col items-center self-stretch">
              <span className={`mt-[7px] size-2 shrink-0 rounded-full ${linea.activa ? "animate-pulse bg-zinc-700" : "bg-zinc-400"}`} />
              {!ultima && (
                <span
                  className="my-1 w-px flex-1"
                  style={{ backgroundImage: "linear-gradient(to bottom, #d4d4d8 0 3px, transparent 3px 8px)", backgroundSize: "1px 8px" }}
                />
              )}
            </div>
            <div className={`min-w-0 flex-1 text-sm leading-6 text-zinc-500 ${ultima ? "" : "pb-3"}`}>
              {linea.tipo === "thinking" ? (
                <span className="whitespace-pre-wrap">{linea.texto}</span>
              ) : (
                <span className="inline-flex items-center gap-2 text-zinc-600">
                  {linea.tipo === "tool" ? (
                    <Wrench size={14} className={linea.activa ? "animate-pulse" : ""} />
                  ) : (
                    <AppWindow size={14} className={linea.activa ? "animate-pulse" : ""} />
                  )}
                  {linea.texto}
                </span>
              )}
            </div>
          </div>
        )
      })}
    </div>
  )
}

const TablaStats = ({ stats }: { stats: Stats }) => (
  <Table>
    <TableHeader>
      <TableRow>
        {stats.columns.map((columna, indice) => (
          <TableHead key={indice} className={indice > 0 ? "text-right" : "pl-4"}>
            {columna}
          </TableHead>
        ))}
      </TableRow>
    </TableHeader>
    <TableBody>
      {stats.rows.map((fila, numero) => (
        <TableRow key={numero}>
          {fila.map((celda, indice) => (
            <TableCell key={indice} className={indice > 0 ? "text-right tabular-nums" : "pl-4 font-medium"}>
              {celda}
            </TableCell>
          ))}
        </TableRow>
      ))}
    </TableBody>
  </Table>
)

/** Gráfico con los datos de la consulta y, con el botón, la tabla completa. */
const ArtefactoGrafico = ({ datos, stats }: { datos: GraficoDatos; stats: Stats }) => {
  const [vista, setVista] = useState<"grafico" | "tabla">("grafico")
  const otra = vista === "grafico" ? "tabla" : "grafico"
  const Icono = otra === "tabla" ? Table2 : ChartColumn
  return (
    <Artefacto
      icono={ChartColumn}
      titulo={datos.titulo}
      detalle={`${datos.series.join(", ")} por ${datos.eje}`}
      acciones={
        <Button
          variant="ghost"
          size="icon-sm"
          onClick={() => setVista(otra)}
          aria-label={otra === "tabla" ? "Ver la tabla" : "Ver el gráfico"}
        >
          <Icono />
        </Button>
      }
      contenido={(ampliado) =>
        vista === "tabla" ? (
          <div className={ampliado ? "h-full overflow-y-auto" : ""}>
            <TablaStats stats={stats} />
          </div>
        ) : (
          <Suspense fallback={<Creando alto="h-[280px]" />}>
            <Grafico datos={datos} ampliado={ampliado} />
          </Suspense>
        )
      }
    />
  )
}

const Seccion = ({ titulo, children }: { titulo: string; children: React.ReactNode }) => (
  <Card>
    <CardHeader>
      <CardTitle>{titulo}</CardTitle>
    </CardHeader>
    <CardContent>{children}</CardContent>
  </Card>
)

const numero = (valor: number) => valor.toLocaleString("es-ES", { maximumFractionDigits: 4 })

const ESTADO_JUICIO = {
  aprobada: ["Comprobada con las fuentes", "#008a17"],
  con_problemas: ["La revisión ha encontrado problemas", "#f2a600"],
  sin_revisar: ["Sin revisar", "#a1a1aa"],
} as const

const Revision = ({ juicio }: { juicio: Juicio }) => {
  const [texto, color] = ESTADO_JUICIO[juicio.estado]
  return (
    <Collapsible defaultOpen={juicio.estado !== "aprobada"} className="text-xs leading-5 text-muted-foreground">
      <CollapsibleTrigger asChild>
        <Button variant="ghost" size="xs" className="group -ml-2 font-normal text-muted-foreground">
          <span className="size-2 rounded-full" style={{ background: color }} />
          {texto}
          {juicio.correcciones > 0 ? " · corregida tras la revisión" : ""}
          <ChevronDown className="transition-transform group-data-[state=open]:rotate-180" />
        </Button>
      </CollapsibleTrigger>
      <CollapsibleContent className="pt-1 pl-4">
        <p>{juicio.resumen}</p>
        {juicio.problemas.length > 0 && (
          <ul className="mt-1 list-disc space-y-1 pl-4">
            {juicio.problemas.map((problema, indice) => (
              <li key={indice}>
                {problema.gravedad === "grave" ? "Grave: " : "Leve: "}
                {problema.explicacion}
              </li>
            ))}
          </ul>
        )}
      </CollapsibleContent>
    </Collapsible>
  )
}

const Respuesta = ({ m }: { m: Mensaje }) => (
  <div className="min-w-0 flex-1 space-y-3">
    <Proceso etapas={m.etapas} />
    {m.pendiente && m.etapas.length === 0 && (
      <span className="inline-flex h-6 items-center gap-1" role="status" aria-label="Pensando">
        {[0, 150, 300].map((retraso) => (
          <span key={retraso} className="size-1.5 animate-bounce rounded-full bg-zinc-400" style={{ animationDelay: `${retraso}ms` }} />
        ))}
      </span>
    )}
    {m.texto && <p className="text-[15px] leading-6 whitespace-pre-wrap text-[#0d0d0d]">{m.texto}</p>}
    {m.stats && m.grafico && <ArtefactoGrafico datos={m.grafico} stats={m.stats} />}
    {m.stats && !m.grafico && (
      <Card className="py-0">
        <TablaStats stats={m.stats} />
      </Card>
    )}
    {m.mapa && (
      <Artefacto
        icono={MapPin}
        titulo={m.mapa.titulo}
        detalle={`${entero(m.mapa.partes.length)} accidente${m.mapa.partes.length === 1 ? "" : "s"} · ${m.mapa.criterio}`}
        contenido={(ampliado) => (
          <Suspense fallback={<Creando alto="h-[480px]" />}>
            <Mapa datos={m.mapa!} ampliado={ampliado} />
          </Suspense>
        )}
      />
    )}
    {m.incidentes.length > 0 && (
      <Card className="py-0">
        <Table>
          <TableHeader>
            <TableRow>
              {["Parte", "Ubicación", "Fecha", "Descripción"].map((columna, indice) => (
                <TableHead key={columna} className={indice === 0 ? "pl-4" : undefined}>
                  {columna}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {m.incidentes.map((fila) => (
              <TableRow key={fila.incident} className="align-top">
                <TableCell className="pl-4 font-medium">{fila.incident}</TableCell>
                <TableCell>{fila.location}</TableCell>
                <TableCell>{fila.date}</TableCell>
                <TableCell className="leading-6 whitespace-normal">{fila.happened}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Card>
    )}
    {m.actuacion.length > 0 && (
      <Seccion titulo="Cómo actuar según los procedimientos">
        <ol className="list-decimal space-y-5 pl-5 text-sm leading-6 marker:text-muted-foreground">
          {m.actuacion.map((paso, indice) => (
            <li key={indice}>
              {paso.paso}
              <Fragmento cita={paso} />
            </li>
          ))}
        </ol>
        <p className="mt-4 text-xs leading-5 text-muted-foreground">
          Pasos tomados de los documentos citados de la Comunidad de Madrid. No sustituyen la valoración de un
          profesional: ante una emergencia, llama al 112.
        </p>
      </Seccion>
    )}
    {m.calculos.length > 0 && (
      <Seccion titulo="Cálculos">
        <ul className="space-y-3 text-sm leading-6">
          {m.calculos.map((calculo) => (
            <li key={calculo.id}>
              <div className="flex items-baseline justify-between gap-4">
                <span>{calculo.concepto}</span>
                <span className="font-medium whitespace-nowrap tabular-nums">{calculo.texto}</span>
              </div>
              <p className="text-xs leading-5 text-muted-foreground">
                <code>{calculo.expresion}</code>
                {Object.entries(calculo.variables).map(([nombre, valor]) => ` · ${nombre} = ${numero(valor)}`)}
              </p>
              {calculo.sin_origen.length > 0 && (
                <p className="text-xs leading-5 text-muted-foreground">
                  Dato supuesto, no consta en la pregunta ni en las fuentes: {calculo.sin_origen.join(", ")}
                </p>
              )}
              {calculo.cita && <Fragmento cita={calculo.cita} />}
            </li>
          ))}
        </ul>
      </Seccion>
    )}
    {m.juicio && <Revision juicio={m.juicio} />}
  </div>
)

const Consulta = () => {
  const [mensajes, setMensajes] = useState<Mensaje[]>([])
  const [hilo, setHilo] = useState<string | null>(null)
  const [cargando, setCargando] = useState(false)
  const ultimaPregunta = useRef<HTMLDivElement>(null)
  const sinId = useRef<string[]>([])

  const cambiar = (cambio: (m: Mensaje) => Mensaje) =>
    setMensajes((actuales) => {
      const ultimo = actuales[actuales.length - 1]
      return ultimo?.autor === "agente" ? [...actuales.slice(0, -1), cambio(ultimo)] : actuales
    })

  // Una respuesta con mapa ocupa más que la pantalla: la pregunta nueva quedaría fuera de la vista.
  useEffect(() => {
    if (mensajes.length) ultimaPregunta.current?.scrollIntoView({ behavior: "smooth" })
  }, [mensajes.length])

  const recibir = (evento: Evento) => {
    if (evento.type === "thread" && evento.thread_id) {
      setHilo(evento.thread_id)
    } else if (evento.type === "thinking" && evento.text) {
      cambiar((m) => {
        const etapas = [...m.etapas]
        const ultima = etapas[etapas.length - 1]
        if (ultima?.tipo === "thinking" && ultima.activa) {
          etapas[etapas.length - 1] = { ...ultima, texto: ultima.texto + evento.text }
        } else {
          etapas.push({ id: crypto.randomUUID(), tipo: "thinking", texto: evento.text ?? "", activa: true })
        }
        return { ...m, etapas }
      })
    } else if ((evento.type === "tool" || evento.type === "artefacto") && evento.status === "start") {
      // El agente puede lanzar dos herramientas a la vez: cada paso se cierra por el id de su llamada.
      const id = evento.id ?? crypto.randomUUID()
      if (!evento.id) sinId.current.push(id)
      const texto =
        evento.type === "artefacto"
          ? `Creando ${evento.titulo ?? "artefacto"}`
          : (HERRAMIENTAS[evento.name ?? ""] ?? "Consultando la herramienta")
      cambiar((m) => ({
        ...m,
        etapas: [
          ...m.etapas.map((etapa) => (etapa.tipo === "thinking" ? { ...etapa, activa: false } : etapa)),
          { id, tipo: evento.type as Etapa["tipo"], texto, activa: true },
        ],
      }))
    } else if (evento.type === "tool" || evento.type === "artefacto") {
      const id = evento.id ?? sinId.current.shift()
      window.setTimeout(
        () =>
          setMensajes((actuales) =>
            actuales.map((m) => ({
              ...m,
              etapas: m.etapas.map((etapa) => (etapa.id === id ? { ...etapa, activa: false } : etapa)),
            })),
          ),
        ESPERA_HERRAMIENTA,
      )
    } else if (evento.type === "answer") {
      cambiar((m) => ({
        ...m,
        etapas: m.etapas.map((etapa) => (etapa.tipo === "thinking" ? { ...etapa, activa: false } : etapa)),
        texto: evento.note ?? "",
        incidentes: evento.incidents ?? [],
        actuacion: evento.actuacion ?? [],
        stats: evento.stats ?? null,
        calculos: evento.calculos ?? [],
        grafico: evento.grafico ?? null,
        mapa: evento.mapa ?? null,
        juicio: evento.juicio ?? null,
        pendiente: false,
      }))
    } else if (evento.type === "error") {
      cambiar((m) => ({
        ...m,
        etapas: m.etapas.map((etapa) => ({ ...etapa, activa: false })),
        texto: evento.text ?? "El agente ha fallado.",
        pendiente: false,
      }))
    }
  }

  const preguntar = async (pregunta: string) => {
    setMensajes((actuales) => [...actuales, mensaje("usuario", pregunta), mensaje("agente")])
    setCargando(true)
    try {
      const respuesta = await fetch("/api/consulta/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pregunta, thread_id: hilo }),
      })
      if (!respuesta.ok || !respuesta.body) {
        const detalle = await respuesta
          .json()
          .then((error: { detail?: unknown }) => (typeof error.detail === "string" ? error.detail : ""))
          .catch(() => "")
        throw new Error(detalle || `El agente respondió ${respuesta.status}`)
      }
      const lector = respuesta.body.getReader()
      const decodificador = new TextDecoder()
      let resto = ""
      while (true) {
        const { done, value } = await lector.read()
        if (done) break
        resto += decodificador.decode(value, { stream: true })
        const trozos = resto.split("\n\n")
        resto = trozos.pop() ?? ""
        for (const trozo of trozos) {
          const linea = trozo.split("\n").find((item) => item.startsWith("data: "))
          if (linea) recibir(JSON.parse(linea.slice(6)) as Evento)
        }
      }
      cambiar((m) => ({ ...m, pendiente: false }))
    } catch (error) {
      const texto = error instanceof Error ? error.message : "No se pudo contactar con el agente"
      cambiar((m) => ({ ...m, texto, pendiente: false }))
    } finally {
      setCargando(false)
    }
  }

  const vacio = mensajes.length === 0
  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="min-h-0 flex-1 overflow-y-auto px-4 pt-6 pb-4">
        <div className="mx-auto flex w-full max-w-5xl flex-col gap-6">
          {mensajes.map((m, indice) =>
            m.autor === "usuario" ? (
              <div
                key={indice}
                ref={indice === mensajes.length - 2 ? ultimaPregunta : undefined}
                className="flex scroll-mt-6 items-center justify-end gap-2"
              >
                <div className="max-w-[60%] rounded-2xl bg-white px-3 shadow-[0_0_0_1px_rgb(24_40_70/7%)] py-1.5 text-[13px] leading-5 whitespace-pre-wrap text-[#0d0d0d]">
                  {m.texto}
                </div>
                <img src="/user.svg" alt="" className="size-6 shrink-0 rounded-full" />
              </div>
            ) : (
              <div key={indice} className="flex items-start gap-2">
                <img src="/avatar.svg" alt="" className="mt-0.5 size-6 shrink-0 rounded-full" />
                <Respuesta m={m} />
              </div>
            ),
          )}
        </div>
      </div>
      <div className="px-4 pb-6">
        {vacio && (
          <div className="mx-auto mb-3 flex max-w-2xl flex-col items-center gap-3">
            <img src="/logo.png" alt="SaludMadridAI" className="h-16 w-auto" />
            <p className="text-center text-sm text-zinc-500">¿Qué quieres saber sobre los accidentes o sobre cómo actuar?</p>
          </div>
        )}
        <AIChatInput onSend={(pregunta) => void preguntar(pregunta)} disabled={cargando} />
      </div>
    </div>
  )
}

export default Consulta
