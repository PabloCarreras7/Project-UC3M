import { useState, type FormEvent } from "react"
import { Flag, MessageCircleQuestion, PhoneIncoming, RotateCcw, Send, Siren, Stethoscope, Timer, TriangleAlert } from "@/lib/iconos"
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert"
import { Button } from "@/components/ui/button"
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card"
import { Input } from "@/components/ui/input"
import { Label } from "@/components/ui/label"
import { Spinner } from "@/components/ui/spinner"
import { Textarea } from "@/components/ui/textarea"
import { pedir } from "@/lib/api"
import { decimal } from "@/lib/formato"

type Resultado = {
  tipo_id: number
  tipo: string
  prioridad: "alta" | "media" | "baja"
  requiere_medico: boolean
  tiempo_objetivo_min: number | null
  dudoso: boolean
  razon: string
  llamadas: number
  latencia_s: number
  modelo: string
}

type Paso = { sesion: string | null; preguntas?: string[]; resultado?: Resultado }
type Turno = { preguntas: string[]; respuesta: string }

const SIN_RESPUESTA = "Quien llama no sabe responder."
const COLOR_PRIORIDAD = { alta: "#dc3c3d", media: "#f2a600", baja: "#a1a1aa" }

const Triaje = () => {
  const [relato, setRelato] = useState("")
  const [enviado, setEnviado] = useState("")
  const [paso, setPaso] = useState<Paso | null>(null)
  const [turnos, setTurnos] = useState<Turno[]>([])
  const [respuesta, setRespuesta] = useState("")
  const [cargando, setCargando] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const llamar = async (ruta: string, cuerpo: unknown) => {
    setCargando(true)
    setError(null)
    try {
      setPaso(await pedir<Paso>(ruta, cuerpo))
    } catch (fallo) {
      setError(fallo instanceof Error ? fallo.message : "No se ha podido clasificar la llamada")
    } finally {
      setCargando(false)
    }
  }

  const clasificar = (evento: FormEvent) => {
    evento.preventDefault()
    const texto = relato.trim()
    if (texto.length < 3 || cargando) return
    setEnviado(texto)
    setTurnos([])
    setPaso(null)
    void llamar("/api/triaje", { relato: texto })
  }

  const contestar = (texto: string) => {
    if (!paso?.sesion || !paso.preguntas || cargando) return
    setTurnos((actuales) => [...actuales, { preguntas: paso.preguntas!, respuesta: texto }])
    setRespuesta("")
    void llamar(`/api/triaje/${paso.sesion}`, { respuesta: texto })
  }

  const nuevo = () => {
    setRelato("")
    setEnviado("")
    setPaso(null)
    setTurnos([])
    setError(null)
  }

  const resultado = paso?.resultado
  const preguntas = paso?.sesion ? paso.preguntas : undefined

  const dato = "rounded-xl bg-foreground/[0.05] px-3 py-2.5 shadow-[inset_0_1px_0_rgb(255_255_255/80%)]"
  const rotulo = "flex items-center gap-1.5 text-xs font-medium text-muted-foreground"

  return (
    <div className="mx-auto grid h-full max-w-5xl grid-cols-2 content-start items-start gap-3 pt-2">
      <div className="grid gap-3">
        <Card size="sm">
          <form onSubmit={clasificar} className="contents">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <PhoneIncoming className="size-4 text-muted-foreground" />
                Llamada
              </CardTitle>
            </CardHeader>
            <CardContent className="gap-2">
              <Label htmlFor="relato" className="text-xs text-muted-foreground">
                Relato de quien llama
              </Label>
              <Textarea
                id="relato"
                value={relato}
                onChange={(evento) => setRelato(evento.target.value)}
                className="min-h-28 resize-none bg-white/70"
                disabled={cargando || Boolean(preguntas)}
                placeholder="Mi padre se ha caído por las escaleras y no puede mover la pierna"
              />
            </CardContent>
            <CardFooter className="gap-2">
              <Button type="submit" disabled={relato.trim().length < 3 || cargando || Boolean(preguntas)}>
                {cargando && !preguntas && !turnos.length ? <Spinner /> : <Send />}
                Clasificar
              </Button>
              {(enviado || relato) && (
                <Button type="button" variant="ghost" onClick={nuevo} disabled={cargando}>
                  <RotateCcw />
                  Nueva llamada
                </Button>
              )}
            </CardFooter>
          </form>
        </Card>

        {error && (
          <Alert variant="destructive">
            <AlertTitle>No se ha podido clasificar</AlertTitle>
            <AlertDescription>{error}</AlertDescription>
          </Alert>
        )}

        {(turnos.length > 0 || preguntas) && (
          <Card size="sm">
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <MessageCircleQuestion className="size-4 text-muted-foreground" />
                Preguntas a quien llama
              </CardTitle>
            </CardHeader>
            <CardContent className="gap-4">
              {turnos.map((turno, indice) => (
                <div key={indice} className="space-y-1 text-[13px] leading-5">
                  {turno.preguntas.map((pregunta) => (
                    <p key={pregunta}>{pregunta}</p>
                  ))}
                  <p className="text-muted-foreground">{turno.respuesta}</p>
                </div>
              ))}
              {preguntas && (
                <form
                  className="space-y-3"
                  onSubmit={(evento) => {
                    evento.preventDefault()
                    if (respuesta.trim()) contestar(respuesta.trim())
                  }}
                >
                  <div className="space-y-1 text-[13px] leading-5">
                    {preguntas.map((pregunta) => (
                      <p key={pregunta}>{pregunta}</p>
                    ))}
                  </div>
                  <Input
                    value={respuesta}
                    onChange={(evento) => setRespuesta(evento.target.value)}
                    placeholder="Respuesta"
                    aria-label="Respuesta de quien llama"
                    className="bg-white/70"
                    disabled={cargando}
                    autoFocus
                  />
                  <div className="flex gap-2">
                    <Button type="submit" disabled={!respuesta.trim() || cargando}>
                      {cargando && <Spinner />}
                      Responder
                    </Button>
                    <Button type="button" variant="outline" disabled={cargando} onClick={() => contestar(SIN_RESPUESTA)}>
                      No sabe responder
                    </Button>
                  </div>
                </form>
              )}
            </CardContent>
          </Card>
        )}
      </div>

      {/* La ficha está siempre a la vista: vacía hasta que el agente clasifica. */}
      <Card size="sm" aria-live="polite" className={resultado ? undefined : "text-muted-foreground"}>
        <CardHeader>
          <CardDescription className="flex items-center gap-2 text-xs font-medium">
            <Siren className="size-4" />
            Tipo de emergencia
            {cargando && !preguntas && <Spinner className="ml-auto" />}
          </CardDescription>
          <CardTitle className="text-2xl! font-semibold tracking-[-0.03em]">{resultado?.tipo ?? "–"}</CardTitle>
        </CardHeader>
        <CardContent className="gap-4">
          <dl className="grid grid-cols-3 gap-2">
            <div className={dato}>
              <dt className={rotulo}>
                <Flag className="size-3.5" />
                Prioridad
              </dt>
              <dd className="mt-0.5 flex items-center gap-2 text-base font-semibold capitalize">
                {resultado && <span className="size-2.5 rounded-full" style={{ background: COLOR_PRIORIDAD[resultado.prioridad] }} />}
                {resultado?.prioridad ?? "–"}
              </dd>
            </div>
            <div className={dato}>
              <dt className={rotulo}>
                <Stethoscope className="size-3.5" />
                Médico
              </dt>
              <dd className="mt-0.5 text-base font-semibold">{resultado ? (resultado.requiere_medico ? "Sí" : "No") : "–"}</dd>
            </div>
            <div className={dato}>
              <dt className={rotulo}>
                <Timer className="size-3.5" />
                Tiempo objetivo
              </dt>
              <dd className="mt-0.5 text-base font-semibold">
                {resultado?.tiempo_objetivo_min == null ? "–" : `${resultado.tiempo_objetivo_min} min`}
              </dd>
            </div>
          </dl>
          {resultado && <p className="text-[13px] leading-[1.55] text-foreground">{resultado.razon}</p>}
          {resultado?.dudoso && (
            <Alert>
              <TriangleAlert />
              <AlertTitle>Clasificación dudosa</AlertTitle>
              <AlertDescription>El agente no está seguro. Conviene que la revise un operador.</AlertDescription>
            </Alert>
          )}
        </CardContent>
        {resultado && (
          <CardFooter className="text-xs text-muted-foreground">
            {resultado.modelo} · {resultado.llamadas} {resultado.llamadas === 1 ? "llamada" : "llamadas"} al modelo ·{" "}
            {decimal(resultado.latencia_s)} s
          </CardFooter>
        )}
      </Card>
    </div>
  )
}

export default Triaje
