import { useEffect, useRef, useState } from "react"
import { ChevronLeft, ChevronRight, ExternalLink, FileText } from "lucide-react"
import { BOTON, Ventana } from "@/components/artefactos/artefacto"
import type { Cita, Rect, Visor } from "@/types"

const A4 = 297 / 210

const imagenPagina = (doc: string, pagina: number, ancho: number) =>
  `/documentos/${doc}/paginas/${pagina}?ancho=${ancho}`

const Resaltado = ({ rects }: { rects: Rect[] }) =>
  rects.map(([x0, y0, x1, y1], index) => (
    <span
      key={index}
      className="pointer-events-none absolute rounded-[2px] bg-yellow-300/70 mix-blend-multiply"
      style={{
        left: `${x0 * 100}%`,
        top: `${y0 * 100}%`,
        width: `${(x1 - x0) * 100}%`,
        height: `${(y1 - y0) * 100}%`,
      }}
    />
  ))

const referencia = (cita: Cita) =>
  `${cita.fuente}${cita.anio ? ` (${cita.anio})` : ""} · pág. ${cita.visor?.marcas[0]?.pagina ?? cita.pagina} · para ${cita.audiencia}`

const Enlace = ({ cita }: { cita: Cita }) => (
  <a
    href={cita.url}
    target="_blank"
    rel="noreferrer"
    className="mt-0.5 block text-xs leading-5 text-zinc-500 underline decoration-zinc-300 underline-offset-2 hover:text-zinc-800"
  >
    {referencia(cita)}
  </a>
)

const VisorPdf = ({ cita, visor, cerrar }: { cita: Cita; visor: Visor; cerrar: () => void }) => {
  const primera = visor.marcas[0].pagina
  const [pagina, setPagina] = useState(primera)
  const [fallo, setFallo] = useState(false)
  const marco = useRef<HTMLDivElement>(null)
  const rects = visor.marcas.filter((marca) => marca.pagina === pagina).flatMap((marca) => marca.rects)

  useEffect(() => setFallo(false), [pagina])

  // Al cargar la página, deja la cita a un tercio de la altura visible.
  const centrar = (alto: number) => {
    const caja = marco.current
    if (caja) caja.scrollTop = rects.length ? rects[0][1] * alto - caja.clientHeight / 3 : 0
  }

  return (
    <Ventana
      abierta
      alCambiar={(abierta) => !abierta && cerrar()}
      icono={FileText}
      titulo={cita.fuente}
      detalle={`Página ${pagina} de ${visor.paginas}${cita.anio ? ` · ${cita.anio}` : ""} · para ${cita.audiencia}`}
      acciones={
        <>
          {pagina !== primera && (
            <button
              type="button"
              className="rounded-lg px-2 py-1 text-xs text-zinc-600 hover:bg-zinc-100"
              onClick={() => setPagina(primera)}
            >
              Volver a la cita
            </button>
          )}
          <button
            type="button"
            className={BOTON}
            disabled={pagina <= 1}
            onClick={() => setPagina(pagina - 1)}
            aria-label="Página anterior"
          >
            <ChevronLeft size={16} />
          </button>
          <button
            type="button"
            className={BOTON}
            disabled={pagina >= visor.paginas}
            onClick={() => setPagina(pagina + 1)}
            aria-label="Página siguiente"
          >
            <ChevronRight size={16} />
          </button>
          <a
            className={BOTON}
            href={`${cita.url.split("#")[0]}#page=${pagina}`}
            target="_blank"
            rel="noreferrer"
            aria-label="Abrir el PDF original"
          >
            <ExternalLink size={15} />
          </a>
        </>
      }
    >
      <div ref={marco} className="h-full overflow-y-auto bg-zinc-100 p-4">
        {fallo ? (
          <p className="pt-10 text-center text-sm text-zinc-500">No se ha podido cargar la página.</p>
        ) : (
          <div className="relative mx-auto max-w-3xl bg-white shadow-md">
            <img
              key={pagina}
              src={imagenPagina(visor.doc, pagina, 1600)}
              alt={`Página ${pagina} de ${cita.fuente}`}
              className="block min-h-[60vh] w-full"
              onLoad={(event) => centrar(event.currentTarget.clientHeight)}
              onError={() => setFallo(true)}
            />
            <Resaltado rects={rects} />
          </div>
        )}
      </div>
    </Ventana>
  )
}

/** Recorte de la página con la cita resaltada; al pulsarlo se abre la página entera. */
const Fragmento = ({ cita }: { cita: Cita }) => {
  const [abierta, setAbierta] = useState(false)
  const [proporcion, setProporcion] = useState(A4)
  const [fallo, setFallo] = useState(false)
  const visor = cita.visor
  const marca = visor?.marcas[0]
  if (!visor || !marca || marca.rects.length === 0 || fallo) return <Enlace cita={cita} />

  const arriba = Math.min(...marca.rects.map((rect) => rect[1]))
  const abajo = Math.max(...marca.rects.map((rect) => rect[3]))
  const alto = Math.min(0.24, Math.max(0.09, abajo - arriba + 0.05))
  const inicio = Math.min(1 - alto, Math.max(0, arriba - 0.025))

  return (
    <>
      <button
        type="button"
        onClick={() => setAbierta(true)}
        className="group mt-2 block w-full overflow-hidden rounded-xl border border-zinc-200 bg-white text-left transition-shadow hover:shadow-md focus-visible:outline-2 focus-visible:outline-zinc-400"
      >
        <span
          className="relative block w-full overflow-hidden"
          style={{ aspectRatio: `${1 / (proporcion * alto)}` }}
        >
          <span
            className="absolute inset-x-0 block"
            style={{ top: `${(-inicio / alto) * 100}%`, height: `${100 / alto}%` }}
          >
            <img
              src={imagenPagina(visor.doc, marca.pagina, 1200)}
              alt={`Fragmento citado: ${visor.texto}`}
              loading="lazy"
              className="block h-full w-full"
              onLoad={({ currentTarget: img }) => setProporcion(img.naturalHeight / img.naturalWidth)}
              onError={() => setFallo(true)}
            />
            <Resaltado rects={marca.rects} />
          </span>
        </span>
        <span className="flex items-center gap-2 border-t border-zinc-200 bg-zinc-50/70 px-3 py-1.5 text-xs leading-5 text-zinc-500 group-hover:text-zinc-800">
          <FileText size={13} className="shrink-0" />
          <span className="min-w-0 flex-1 truncate">{referencia(cita)}</span>
          {!visor.literal && <span className="shrink-0 text-amber-700">lugar aproximado</span>}
        </span>
      </button>
      {abierta && <VisorPdf cita={cita} visor={visor} cerrar={() => setAbierta(false)} />}
    </>
  )
}

export { Fragmento }
