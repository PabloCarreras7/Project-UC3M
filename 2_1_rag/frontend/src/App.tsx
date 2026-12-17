import { lazy, Suspense, useEffect, useRef, useState } from "react"
import { AppWindow, ChartColumn, MapPin, Table2, Wrench } from "lucide-react"
import { Artefacto, BOTON, Creando } from "@/components/artefactos/artefacto"
import { Fragmento } from "@/components/artefactos/fragmento"
import { AIChatInput } from "@/components/ui/ai-chat-input"
import type { Cita, GraficoDatos, MapaDatos, Paso, Stats } from "@/types"

// Pesan bastante: se cargan con el primer gráfico o el primer mapa.
const Grafico = lazy(() => import("@/components/artefactos/grafico"))
const Mapa = lazy(() => import("@/components/artefactos/mapa"))

const TOOL_HOLD_MS = 3000

type Incident = {
  incident: string
  location: string
  date: string
  happened: string
}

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

type Step = {
  id: string
  kind: "thinking" | "tool" | "artefacto"
  text: string
  active: boolean
}

const TOOL_LABELS: Record<string, string> = {
  buscar_descripciones: "Buscando partes de accidentes",
  contar_partes: "Contando partes",
  listar_partes: "Listando partes",
  buscar_procedimientos: "Consultando procedimientos médicos",
  calcular: "Calculando",
  juez: "Comprobando la respuesta con las fuentes",
}

type Message = {
  role: "user" | "assistant"
  text: string
  steps: Step[]
  incidents: Incident[]
  actuacion: Paso[]
  stats: Stats | null
  calculos: Calculo[]
  grafico: GraficoDatos | null
  mapa: MapaDatos | null
  juicio: Juicio | null
  note: string
  pending: boolean
}

type TrailNode = {
  key: string
  kind: "thinking" | "tool" | "artefacto"
  text: string
  active: boolean
}

const emptyAssistant = (): Message => ({
  role: "assistant",
  text: "",
  steps: [],
  incidents: [],
  actuacion: [],
  stats: null,
  calculos: [],
  grafico: null,
  mapa: null,
  juicio: null,
  note: "",
  pending: true,
})

const splitThought = (text: string) => {
  const parts = text
    .split(/\n+|(?<=[.!?])\s+/)
    .map((part) => part.trim())
    .filter(Boolean)
  return parts.length > 0 ? parts : []
}

const trailNodes = (steps: Step[]): TrailNode[] => {
  const nodes: TrailNode[] = []
  for (const step of steps) {
    if (step.kind !== "thinking") {
      nodes.push({
        key: step.id,
        kind: step.kind,
        text: step.text,
        active: step.active,
      })
      continue
    }
    const sentences = splitThought(step.text)
    sentences.forEach((sentence, index) => {
      nodes.push({
        key: `${step.id}-${index}`,
        kind: "thinking",
        text: sentence,
        active: step.active && index === sentences.length - 1,
      })
    })
  }
  return nodes
}

const ProcessTrail = ({ steps }: { steps: Step[] }) => {
  const nodes = trailNodes(steps)
  if (nodes.length === 0) return null
  return (
    <div className="mb-3">
      {nodes.map((node, index) => (
        <div key={node.key} className="flex gap-3">
          <div className="flex w-4 shrink-0 flex-col items-center self-stretch">
            <span
              className={`mt-[7px] h-2 w-2 shrink-0 rounded-full ${
                node.active ? "animate-pulse bg-zinc-700" : "bg-zinc-400"
              }`}
            />
            {index < nodes.length - 1 && (
              <span
                className="my-1 w-px flex-1"
                style={{
                  backgroundImage:
                    "linear-gradient(to bottom, #d4d4d8 0 3px, transparent 3px 8px)",
                  backgroundSize: "1px 8px",
                }}
              />
            )}
          </div>
          <div
            className={`min-w-0 flex-1 text-sm leading-6 text-zinc-500 ${
              index < nodes.length - 1 ? "pb-3" : ""
            }`}
          >
            {node.kind !== "thinking" ? (
              <span className="inline-flex items-center gap-2 text-zinc-600">
                {node.kind === "tool" ? (
                  <Wrench size={14} className={node.active ? "animate-pulse" : ""} />
                ) : (
                  <AppWindow size={14} className={node.active ? "animate-pulse" : ""} />
                )}
                {node.text}
              </span>
            ) : (
              <span className="whitespace-pre-wrap">{node.text}</span>
            )}
          </div>
        </div>
      ))}
    </div>
  )
}

const numero = (value: number) => value.toLocaleString("es-ES", { maximumFractionDigits: 4 })

const StatsTable = ({ stats }: { stats: Stats }) => (
  <div className="overflow-x-auto">
    <table className="w-full border-collapse text-left text-sm">
      <thead className="bg-zinc-50 text-xs uppercase tracking-wide text-zinc-500">
        <tr>
          {stats.columns.map((column, index) => (
            <th key={index} className={`px-4 py-3 font-medium ${index > 0 ? "text-right" : ""}`}>
              {column}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {stats.rows.map((row, rowIndex) => (
          <tr key={rowIndex} className="border-t border-zinc-100">
            {row.map((cell, index) => (
              <td
                key={index}
                className={
                  index > 0
                    ? "px-4 py-2.5 text-right tabular-nums text-zinc-700"
                    : "px-4 py-2.5 font-medium text-zinc-900"
                }
              >
                {cell}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  </div>
)

const Calculos = ({ calculos }: { calculos: Calculo[] }) => (
  <div className="mt-3 rounded-2xl border border-zinc-200 bg-white px-4 py-4 shadow-sm">
    <p className="mb-3 text-xs font-medium uppercase tracking-wide text-zinc-500">Cálculos</p>
    <ul className="space-y-3 text-sm leading-6 text-zinc-800">
      {calculos.map((calculo) => (
        <li key={calculo.id}>
          <div className="flex items-baseline justify-between gap-4">
            <span>{calculo.concepto}</span>
            <span className="whitespace-nowrap font-medium tabular-nums">{calculo.texto}</span>
          </div>
          <p className="text-xs leading-5 text-zinc-500">
            <code>{calculo.expresion}</code>
            {Object.entries(calculo.variables).map(
              ([name, value]) => ` · ${name} = ${numero(value)}`,
            )}
          </p>
          {calculo.sin_origen.length > 0 && (
            <p className="text-xs leading-5 text-amber-700">
              Dato supuesto, no consta en la pregunta ni en las fuentes: {calculo.sin_origen.join(", ")}
            </p>
          )}
          {calculo.cita && <Fragmento cita={calculo.cita} />}
        </li>
      ))}
    </ul>
  </div>
)

/** Gráfico con los datos de la consulta y, en la otra pestaña, la tabla completa. */
const ArtefactoGrafico = ({ datos, stats }: { datos: GraficoDatos; stats: Stats }) => {
  const [vista, setVista] = useState<"grafico" | "tabla">("grafico")
  const otra = vista === "grafico" ? "tabla" : "grafico"
  const Icono = otra === "tabla" ? Table2 : ChartColumn
  return (
    <Artefacto
      icono={ChartColumn}
      titulo={datos.titulo}
      detalle={`Gráfico · ${datos.series.join(", ")} por ${datos.eje}`}
      acciones={
        <button
          type="button"
          className={BOTON}
          onClick={() => setVista(otra)}
          aria-label={otra === "tabla" ? "Ver la tabla" : "Ver el gráfico"}
        >
          <Icono size={15} />
        </button>
      }
      contenido={(ampliado) =>
        vista === "tabla" ? (
          <div className={ampliado ? "h-full overflow-y-auto" : ""}>
            <StatsTable stats={stats} />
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

const ArtefactoMapa = ({ datos }: { datos: MapaDatos }) => (
  <Artefacto
    icono={MapPin}
    titulo={datos.titulo}
    detalle={`Mapa · ${datos.partes.length.toLocaleString("es-ES", { useGrouping: true })} accidente${datos.partes.length === 1 ? "" : "s"} · ${datos.criterio}`}
    contenido={(ampliado) => (
      <Suspense fallback={<Creando alto="h-[480px]" />}>
        <Mapa datos={datos} ampliado={ampliado} />
      </Suspense>
    )}
  />
)

const JUICIO = {
  aprobada: { text: "Comprobada con las fuentes", dot: "bg-emerald-500" },
  con_problemas: { text: "La revisión ha encontrado problemas", dot: "bg-amber-500" },
  sin_revisar: { text: "Sin revisar", dot: "bg-zinc-400" },
}

const Revision = ({ juicio }: { juicio: Juicio }) => {
  const { text, dot } = JUICIO[juicio.estado]
  return (
    <details className="mt-3 text-xs leading-5 text-zinc-500" open={juicio.estado !== "aprobada"}>
      <summary className="cursor-pointer select-none">
        <span className={`mr-2 inline-block h-2 w-2 rounded-full ${dot}`} />
        {text}
        {juicio.correcciones > 0 ? " · corregida tras la revisión" : ""}
      </summary>
      <p className="mt-1 pl-4">{juicio.resumen}</p>
      {juicio.problemas.length > 0 && (
        <ul className="mt-1 list-disc space-y-1 pl-8">
          {juicio.problemas.map((problema, index) => (
            <li key={index}>
              {problema.gravedad === "grave" ? "Grave: " : "Leve: "}
              {problema.explicacion}
            </li>
          ))}
        </ul>
      )}
    </details>
  )
}

const Demo = () => {
  const [messages, setMessages] = useState<Message[]>([])
  const [threadId, setThreadId] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const ultimaPregunta = useRef<HTMLDivElement>(null)
  const toolQueue = useRef<string[]>([])
  const stepCounter = useRef(0)

  const patchAssistant = (patch: (message: Message) => Message) => {
    setMessages((current) => {
      const next = [...current]
      const last = next[next.length - 1]
      if (!last || last.role !== "assistant") return current
      next[next.length - 1] = patch(last)
      return next
    })
  }

  // Una respuesta con mapa ocupa más que la pantalla: la pregunta nueva quedaría fuera de la vista.
  useEffect(() => {
    if (messages.length) ultimaPregunta.current?.scrollIntoView({ behavior: "smooth" })
  }, [messages.length])

  const ask = async (pregunta: string) => {
    setMessages((current) => [
      ...current,
      {
        role: "user",
        text: pregunta,
        steps: [],
        incidents: [],
        actuacion: [],
        stats: null,
        calculos: [],
        grafico: null,
        mapa: null,
        juicio: null,
        note: "",
        pending: false,
      },
      emptyAssistant(),
    ])
    setLoading(true)
    try {
      const response = await fetch("/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pregunta, thread_id: threadId }),
      })
      if (!response.ok || !response.body) {
        throw new Error(`El agente respondió ${response.status}`)
      }
      const reader = response.body.getReader()
      const decoder = new TextDecoder()
      let buffer = ""
      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const chunks = buffer.split("\n\n")
        buffer = chunks.pop() ?? ""
        for (const chunk of chunks) {
          const line = chunk.split("\n").find((item) => item.startsWith("data: "))
          if (!line) continue
          const event = JSON.parse(line.slice(6)) as {
            type: string
            thread_id?: string
            text?: string
            status?: string
            name?: string
            id?: string
            note?: string
            incidents?: Incident[]
            actuacion?: Paso[]
            stats?: Stats | null
            calculos?: Calculo[]
            titulo?: string
            grafico?: GraficoDatos | null
            mapa?: MapaDatos | null
            juicio?: Juicio
          }
          if (event.type === "thread" && event.thread_id) {
            setThreadId(event.thread_id)
          } else if (event.type === "thinking" && event.text) {
            patchAssistant((message) => {
              const steps = [...message.steps]
              const last = steps[steps.length - 1]
              if (last?.kind === "thinking" && last.active) {
                steps[steps.length - 1] = { ...last, text: last.text + event.text }
              } else {
                steps.push({
                  id: crypto.randomUUID(),
                  kind: "thinking",
                  text: event.text ?? "",
                  active: true,
                })
              }
              return { ...message, steps }
            })
          } else if (
            (event.type === "tool" || event.type === "artefacto") &&
            event.status === "start"
          ) {
            const kind = event.type
            // El agente puede lanzar las dos herramientas a la vez: cada paso se
            // cierra por el id de su llamada, no por orden de llegada.
            const id = event.id ?? `tool-${stepCounter.current++}`
            if (!event.id) toolQueue.current.push(id)
            const text =
              kind === "artefacto"
                ? `Creando artefacto: ${event.titulo ?? ""}`
                : (TOOL_LABELS[event.name ?? ""] ?? "Consultando la herramienta")
            patchAssistant((message) => ({
              ...message,
              steps: [
                ...message.steps.map((step) =>
                  step.kind === "thinking" ? { ...step, active: false } : step,
                ),
                { id, kind, text, active: true },
              ],
            }))
          } else if (event.type === "tool" || event.type === "artefacto") {
            const id = event.id ?? toolQueue.current.shift()
            if (id) {
              window.setTimeout(() => {
                setMessages((current) =>
                  current.map((message) => ({
                    ...message,
                    steps: message.steps.map((step) =>
                      step.id === id ? { ...step, active: false } : step,
                    ),
                  })),
                )
              }, TOOL_HOLD_MS)
            }
          } else if (event.type === "answer") {
            patchAssistant((message) => ({
              ...message,
              steps: message.steps.map((step) =>
                step.kind === "thinking" ? { ...step, active: false } : step,
              ),
              note: event.note ?? "",
              incidents: event.incidents ?? [],
              actuacion: event.actuacion ?? [],
              stats: event.stats ?? null,
              calculos: event.calculos ?? [],
              grafico: event.grafico ?? null,
              mapa: event.mapa ?? null,
              juicio: event.juicio ?? null,
              pending: false,
            }))
          } else if (event.type === "error") {
            patchAssistant((message) => ({
              ...message,
              steps: message.steps.map((step) => ({ ...step, active: false })),
              note: event.text ?? "El agente ha fallado.",
              pending: false,
            }))
          }
        }
      }
      patchAssistant((message) => ({ ...message, pending: false }))
    } catch (error) {
      const text =
        error instanceof Error
          ? error.message
          : "No se pudo contactar con el agente"
      patchAssistant((message) => ({
        ...message,
        note: text,
        pending: false,
      }))
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex flex-col bg-[#f7f7f8]">
      <main className="flex-1 overflow-y-auto px-4 pt-10 pb-4">
        <div className="mx-auto flex w-full max-w-3xl flex-col gap-6">
          {messages.map((message, index) =>
            message.role === "user" ? (
              <div
                key={index}
                ref={index === messages.length - 2 ? ultimaPregunta : undefined}
                className="flex scroll-mt-6 items-center justify-end gap-2"
              >
                <div className="max-w-[60%] rounded-2xl bg-[#ececec] px-3 py-1.5 text-[13px] leading-5 text-[#0d0d0d]">
                  {message.text}
                </div>
                <img
                  src="/user.svg"
                  alt=""
                  className="h-6 w-6 shrink-0 rounded-full"
                />
              </div>
            ) : (
              <div key={index} className="flex items-start gap-2">
                <img
                  src="/avatar.svg"
                  alt=""
                  className="mt-0.5 h-6 w-6 shrink-0 rounded-full"
                />
                <div className="min-w-0 flex-1">
                  <ProcessTrail steps={message.steps} />
                  {message.pending && message.steps.length === 0 && (
                    <span className="inline-flex h-6 items-center gap-1">
                      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-zinc-400 [animation-delay:0ms]" />
                      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-zinc-400 [animation-delay:150ms]" />
                      <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-zinc-400 [animation-delay:300ms]" />
                    </span>
                  )}
                  {message.note && (
                    <p className="mb-3 text-[15px] leading-6 text-[#0d0d0d]">
                      {message.note}
                    </p>
                  )}
                  {message.stats && message.grafico && (
                    <ArtefactoGrafico datos={message.grafico} stats={message.stats} />
                  )}
                  {message.stats && !message.grafico && (
                    <div className="mb-3 overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-sm">
                      <StatsTable stats={message.stats} />
                    </div>
                  )}
                  {message.mapa && <ArtefactoMapa datos={message.mapa} />}
                  {message.incidents.length > 0 && (
                    <div className="overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-sm">
                      <table className="w-full border-collapse text-left text-sm">
                        <thead className="bg-zinc-50 text-xs uppercase tracking-wide text-zinc-500">
                          <tr>
                            <th className="px-4 py-3 font-medium">Incidente</th>
                            <th className="px-4 py-3 font-medium">Ubicación</th>
                            <th className="px-4 py-3 font-medium">Fecha</th>
                            <th className="px-4 py-3 font-medium">Descripción</th>
                          </tr>
                        </thead>
                        <tbody>
                          {message.incidents.map((row) => (
                            <tr
                              key={row.incident}
                              className="border-t border-zinc-100 align-top"
                            >
                              <td className="whitespace-nowrap px-4 py-3 font-medium text-zinc-900">
                                {row.incident}
                              </td>
                              <td className="whitespace-nowrap px-4 py-3 text-zinc-700">
                                {row.location}
                              </td>
                              <td className="whitespace-nowrap px-4 py-3 text-zinc-700">
                                {row.date}
                              </td>
                              <td className="px-4 py-3 leading-6 text-zinc-800">
                                {row.happened}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                  {message.actuacion.length > 0 && (
                    <div className="mt-3 rounded-2xl border border-zinc-200 bg-white px-4 py-4 shadow-sm">
                      <p className="mb-3 text-xs font-medium uppercase tracking-wide text-zinc-500">
                        Cómo actuar según los procedimientos
                      </p>
                      <ol className="list-decimal space-y-5 pl-5 text-sm leading-6 text-zinc-800 marker:text-zinc-400">
                        {message.actuacion.map((paso, position) => (
                          <li key={position}>
                            {paso.paso}
                            <Fragmento cita={paso} />
                          </li>
                        ))}
                      </ol>
                      <p className="mt-4 text-xs leading-5 text-zinc-500">
                        Pasos tomados de los documentos citados de la Comunidad de Madrid. No
                        sustituyen la valoración de un profesional: ante una emergencia, llama al 112.
                      </p>
                    </div>
                  )}
                  {message.calculos.length > 0 && <Calculos calculos={message.calculos} />}
                  {message.juicio && <Revision juicio={message.juicio} />}
                </div>
              </div>
            ),
          )}
        </div>
      </main>
      <div className="px-4 pb-8">
        {messages.length === 0 && (
          <div className="mx-auto mb-3 flex max-w-2xl flex-col items-center gap-3">
            <img
              src="/salud-ai.png"
              alt="SaludMadridAI"
              className="h-16 w-auto"
            />
            <p className="text-center text-sm text-zinc-500">
              ¿Qué quieres saber sobre los accidentes o sobre cómo actuar?
            </p>
          </div>
        )}
        <AIChatInput onSend={ask} disabled={loading} />
      </div>
    </div>
  )
}

export { Demo }
