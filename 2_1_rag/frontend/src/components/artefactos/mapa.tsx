import { useEffect, useMemo, useRef, useState } from "react"
import * as maplibregl from "maplibre-gl"
import type { StyleSpecification } from "maplibre-gl"
import "maplibre-gl/dist/maplibre-gl.css"
import urlTrabajador from "maplibre-gl/dist/maplibre-gl-worker.mjs?url"
import { ChevronLeft, ChevronRight } from "lucide-react"
import { BOTON, Creando } from "@/components/artefactos/artefacto"
import lugares from "@/lugares.json"
import type { MapaDatos, Parte } from "@/types"

// Vite mueve la biblioteca de sitio y su trabajador deja de encontrarse por ruta relativa.
maplibregl.setWorkerUrl(urlTrabajador)

const ESTILO = "https://tiles.openfreemap.org/styles/positron"
const MADRID: [number, number] = [-3.695, 40.435]
const ANCHO_FICHA = 288
const COLOR_GRAVE = "#dc3c3d"
const COLOR = "#257de0"

type Grupo = { partes: Parte[]; lon: number; lat: number; grave: boolean }

// Los partes y el estilo se piden una vez y sirven para todos los mapas de la conversación.
let pedidos: Promise<[Map<string, Parte>, StyleSpecification]> | null = null

const pedir = async <T,>(url: string): Promise<T> => {
  const respuesta = await fetch(url)
  if (!respuesta.ok) throw new Error(`${url}: ${respuesta.status}`)
  return respuesta.json() as Promise<T>
}

/** Deja el mapa en blanco: fondo, parques y edificios sin color, con el agua y las vías en gris. */
const enBlanco = (estilo: StyleSpecification): StyleSpecification => ({
  ...estilo,
  layers: estilo.layers.map((capa) => {
    if (capa.type === "background") return { ...capa, paint: { "background-color": "#ffffff" } }
    if (capa.type === "fill" && !/water/.test(capa.id)) {
      return { ...capa, paint: { "fill-color": "#fafafa", "fill-opacity": 0.6 } }
    }
    return capa
  }),
})

const cargar = () => {
  pedidos ??= Promise.all([pedir<Parte[]>("/partes"), pedir<StyleSpecification>(ESTILO)])
    .then(([partes, estilo]): [Map<string, Parte>, StyleSpecification] => [
      new Map(partes.map((parte) => [parte.numero, parte])),
      enBlanco(estilo),
    ])
    .catch((error: unknown) => {
      pedidos = null
      throw error
    })
  return pedidos
}

const frase = (texto: string | null) =>
  texto ? texto.charAt(0).toUpperCase() + texto.slice(1).toLowerCase() : "Sin dato"

const fecha = (parte: Parte) =>
  `${new Date(`${parte.fecha}T12:00:00`).toLocaleDateString("es-ES", { day: "numeric", month: "long", year: "numeric" })}, ${parte.hora.slice(0, 5)}`

const Ficha = ({ grupo }: { grupo: Grupo }) => {
  const [indice, setIndice] = useState(0)
  const parte = grupo.partes[Math.min(indice, grupo.partes.length - 1)]
  const total = grupo.partes.length
  const foto = lugares[parte.foto as keyof typeof lugares]
  const victimas: [string, number | null, boolean][] = [
    ["Fallecidos", parte.victimas_mortales, true],
    ["Graves", parte.heridos_graves, true],
    ["Leves", parte.heridos_leves, false],
  ]
  const datos: [string, string][] = [
    ["Carretera", `${parte.carretera ?? "Sin dato"} · ${frase(parte.tipo_via)}`],
    ["Accidente", frase(parte.tipo_accidente)],
    ["Colisión", frase(parte.tipo_colision)],
    [
      "Vehículos",
      [
        parte.vehiculos_implicados ?? "sin dato",
        parte.motos_implicadas ? `${parte.motos_implicadas} moto${parte.motos_implicadas > 1 ? "s" : ""}` : "",
        parte.pesados_implicados ? `${parte.pesados_implicados} pesado${parte.pesados_implicados > 1 ? "s" : ""}` : "",
      ]
        .filter((dato) => dato !== "")
        .join(" · "),
    ],
    ["Firme", frase(parte.estado_firme)],
  ]
  return (
    <div className="overflow-hidden rounded-xl border border-zinc-200 bg-white text-left shadow-xl">
      <div className="relative">
        <img src={`/lugares/${parte.foto}.jpg`} alt={foto.titulo} className="block h-28 w-full object-cover" />
        <span className="absolute left-2 top-2 rounded-md bg-black/65 px-1.5 py-0.5 text-[10px] leading-4 text-white">
          Lugar similar, no es el del accidente
        </span>
      </div>
      <div className="px-3 py-2.5">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <p className="text-sm font-medium leading-5 text-zinc-900">{parte.lugar}</p>
            <p className="text-xs leading-4 text-zinc-500">{fecha(parte)}</p>
          </div>
          {total > 1 && (
            <div className="-mr-1 flex shrink-0 items-center text-xs tabular-nums text-zinc-500">
              <button
                type="button"
                className={BOTON.replace("h-8 w-8", "h-6 w-6")}
                onClick={() => setIndice((indice + total - 1) % total)}
                aria-label="Accidente anterior en este punto"
              >
                <ChevronLeft size={14} />
              </button>
              {indice + 1} de {total}
              <button
                type="button"
                className={BOTON.replace("h-8 w-8", "h-6 w-6")}
                onClick={() => setIndice((indice + 1) % total)}
                aria-label="Accidente siguiente en este punto"
              >
                <ChevronRight size={14} />
              </button>
            </div>
          )}
        </div>
        <div className="mt-2 grid grid-cols-3 gap-1.5">
          {victimas.map(([nombre, valor, seria]) => (
            <div key={nombre} className="rounded-lg bg-zinc-50 px-2 py-1">
              <p className={`text-base font-semibold leading-5 tabular-nums ${seria && valor ? "text-red-700" : "text-zinc-900"}`}>
                {valor ?? "–"}
              </p>
              <p className="text-[11px] leading-4 text-zinc-500">{nombre}</p>
            </div>
          ))}
        </div>
        <dl className="mt-2 space-y-0.5 text-xs leading-4">
          {datos.map(([nombre, valor]) => (
            <div key={nombre} className="flex gap-2">
              <dt className="w-16 shrink-0 text-zinc-500">{nombre}</dt>
              <dd className="min-w-0 text-zinc-800">{valor}</dd>
            </div>
          ))}
        </dl>
        {parte.descripcion && (
          <p className="mt-2 line-clamp-3 text-xs leading-4 text-zinc-600">{frase(parte.descripcion)}</p>
        )}
        <p className="mt-2 border-t border-zinc-100 pt-1.5 text-[10px] leading-3.5 text-zinc-400">
          Parte {parte.numero}
          {parte.aproximado ? " · posición aproximada" : ""}
          <br />
          Foto:{" "}
          <a className="underline" href={foto.origen} target="_blank" rel="noreferrer">
            {foto.autor}
          </a>
          ,{" "}
          <a className="underline" href={foto.url_licencia} target="_blank" rel="noreferrer">
            {foto.licencia}
          </a>
          , recortada
        </p>
      </div>
    </div>
  )
}

const Mapa = ({ datos, ampliado }: { datos: MapaDatos; ampliado: boolean }) => {
  const marco = useRef<HTMLDivElement>(null)
  const lienzo = useRef<HTMLDivElement>(null)
  const ficha = useRef<HTMLDivElement>(null)
  const cierre = useRef(0)
  const fijada = useRef(false)
  const [recursos, setRecursos] = useState<[Map<string, Parte>, StyleSpecification] | null>(null)
  const [fallo, setFallo] = useState(false)
  const [activa, setActiva] = useState<{ indice: number; x: number; y: number } | null>(null)
  const [sitio, setSitio] = useState({ left: 0, top: 0 })

  useEffect(() => {
    let vigente = true
    cargar()
      .then((todo) => vigente && setRecursos(todo))
      .catch(() => vigente && setFallo(true))
    return () => {
      vigente = false
      window.clearTimeout(cierre.current)
    }
  }, [])

  // Los accidentes del mismo PK comparten punto: la ficha permite pasar de uno a otro.
  const grupos = useMemo(() => {
    const porPunto = new Map<string, Grupo>()
    for (const numero of recursos ? datos.partes : []) {
      const parte = recursos?.[0].get(numero)
      if (!parte) continue
      const clave = `${parte.lon},${parte.lat}`
      const grupo = porPunto.get(clave) ?? { partes: [], lon: parte.lon, lat: parte.lat, grave: false }
      if (parte.grave) grupo.partes.unshift(parte)
      else grupo.partes.push(parte)
      grupo.grave ||= parte.grave
      porPunto.set(clave, grupo)
    }
    return [...porPunto.values()]
  }, [recursos, datos.partes])

  const cerrar = () => {
    fijada.current = false
    setActiva(null)
  }
  const cerrarLuego = () => {
    window.clearTimeout(cierre.current)
    cierre.current = window.setTimeout(() => !fijada.current && setActiva(null), 180)
  }

  useEffect(() => {
    if (!recursos || !lienzo.current || grupos.length === 0) return
    let mapa: maplibregl.Map
    try {
      mapa = new maplibregl.Map({
        container: lienzo.current,
        style: recursos[1],
        center: MADRID,
        zoom: 10.5,
        // Dentro del chat, la rueda sigue moviendo la conversación.
        cooperativeGestures: !ampliado,
        attributionControl: { compact: true },
        locale: {
          "CooperativeGesturesHandler.WindowsHelpText": "Usa Ctrl y la rueda para acercar el mapa",
          "CooperativeGesturesHandler.MacHelpText": "Usa ⌘ y la rueda para acercar el mapa",
          "CooperativeGesturesHandler.MobileHelpText": "Usa dos dedos para mover el mapa",
          "NavigationControl.ZoomIn": "Acercar",
          "NavigationControl.ZoomOut": "Alejar",
        },
      })
    } catch {
      setFallo(true) // El navegador no tiene WebGL.
      return
    }
    mapa.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right")
    mapa.dragRotate.disable()
    mapa.touchZoomRotate.disableRotation()
    const limites = new maplibregl.LngLatBounds()
    grupos.forEach((grupo) => limites.extend([grupo.lon, grupo.lat]))
    mapa.fitBounds(limites, { padding: 48, maxZoom: 13, animate: false })

    mapa.on("load", () => {
      mapa.addSource("accidentes", {
        type: "geojson",
        data: {
          type: "FeatureCollection",
          features: grupos.map((grupo, indice) => ({
            type: "Feature",
            properties: { indice, total: grupo.partes.length, grave: grupo.grave },
            geometry: { type: "Point", coordinates: [grupo.lon, grupo.lat] },
          })),
        },
      })
      mapa.addLayer({
        id: "accidentes",
        type: "circle",
        source: "accidentes",
        layout: { "circle-sort-key": ["case", ["get", "grave"], 1, 0] },
        paint: {
          "circle-color": ["case", ["get", "grave"], COLOR_GRAVE, COLOR],
          "circle-radius": ["+", 4, ["min", 8, ["*", 1.2, ["sqrt", ["get", "total"]]]]],
          "circle-opacity": 0.85,
          "circle-stroke-color": "#ffffff",
          "circle-stroke-width": 1.5,
        },
      })
    })

    const bajo = (punto: maplibregl.Point) => {
      if (!mapa.getLayer("accidentes")) return undefined
      const margen = 4
      return mapa.queryRenderedFeatures(
        [
          [punto.x - margen, punto.y - margen],
          [punto.x + margen, punto.y + margen],
        ],
        { layers: ["accidentes"] },
      )[0]?.properties.indice as number | undefined
    }
    const abrir = (indice: number) => {
      window.clearTimeout(cierre.current)
      const { x, y } = mapa.project([grupos[indice].lon, grupos[indice].lat])
      setActiva((actual) => (actual?.indice === indice ? actual : { indice, x, y }))
    }
    mapa.on("mousemove", (evento) => {
      const indice = bajo(evento.point)
      mapa.getCanvas().style.cursor = indice === undefined ? "" : "pointer"
      if (fijada.current) return
      if (indice === undefined) cerrarLuego()
      else abrir(indice)
    })
    mapa.on("mouseout", cerrarLuego)
    mapa.on("click", (evento) => {
      const indice = bajo(evento.point)
      if (indice === undefined) return cerrar()
      fijada.current = true
      abrir(indice)
    })
    mapa.on("movestart", cerrar)
    return () => mapa.remove()
  }, [recursos, grupos, ampliado])

  // La ficha va al lado del punto que deje sitio, sin salirse del marco.
  useEffect(() => {
    if (!activa || !marco.current || !ficha.current) return
    const { clientWidth, clientHeight } = marco.current
    const alto = ficha.current.offsetHeight
    const derecha = activa.x + 14
    const left = derecha + ANCHO_FICHA <= clientWidth - 8 ? derecha : Math.max(8, activa.x - 14 - ANCHO_FICHA)
    setSitio({ left, top: Math.max(8, Math.min(activa.y - alto / 2, clientHeight - alto - 8)) })
  }, [activa])

  const alto = ampliado ? "h-full" : "h-[480px]"
  if (fallo) {
    return <p className="p-6 text-sm text-zinc-500">No se ha podido cargar el mapa. Comprueba la conexión.</p>
  }
  if (!recursos) return <Creando alto={alto} />

  const graves = grupos.some((grupo) => grupo.grave)
  const resto = grupos.some((grupo) => !grupo.grave)
  return (
    <div className={ampliado ? "flex h-full flex-col" : ""}>
      <div ref={marco} className={`relative overflow-hidden ${ampliado ? "min-h-0 flex-1" : alto}`}>
        <div ref={lienzo} className="h-full w-full" role="region" aria-label={datos.titulo} />
        {activa && (
          <div
            ref={ficha}
            className="absolute z-10"
            style={{ width: ANCHO_FICHA, ...sitio }}
            onMouseEnter={() => window.clearTimeout(cierre.current)}
            onMouseLeave={cerrarLuego}
          >
            <Ficha key={activa.indice} grupo={grupos[activa.indice]} />
          </div>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1 border-t border-zinc-200 px-4 py-2 text-xs leading-5 text-zinc-500">
        {resto && (
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full" style={{ background: COLOR }} />
            Accidente
          </span>
        )}
        {graves && (
          <span className="inline-flex items-center gap-1.5">
            <span className="h-2.5 w-2.5 rounded-full" style={{ background: COLOR_GRAVE }} />
            Al menos uno con heridos graves o fallecidos
          </span>
        )}
        <span>El tamaño indica cuántos hay en el punto</span>
        {datos.sin_situar > 0 && <span>{datos.sin_situar} sin punto kilométrico válido</span>}
      </div>
    </div>
  )
}

export default Mapa
