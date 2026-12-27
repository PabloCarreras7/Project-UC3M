import { useEffect, useRef, useState } from "react"
import type { GeoJSONSource, Map as Mapa } from "maplibre-gl"
import type { Distrito } from "@/lib/api"
import { HORAS_FRANJA, useDatos } from "@/lib/api"
import { COLOR_ACCIDENTE, COLOR_GRAVE, estiloBlanco, dibujarInsignia, MADRID, maplibregl, TEXTOS_MAPA } from "@/lib/mapa"
import type { Parte } from "@/lib/tipos"
import { detalleDistrito, filas as sinHuecos, minutos } from "@/analisis/detalles"
import { Ficha, type FilaDetalle } from "@/analisis/graficos"
import { entero } from "@/lib/formato"
import { metrica as definicion, pintar, SIN_DATO, type Metrica } from "@/analisis/metricas"

type Limites = {
  type: "FeatureCollection"
  features: {
    type: "Feature"
    id: number
    properties: { id: number }
    geometry: { type: "Polygon"; coordinates: number[][][] } | { type: "MultiPolygon"; coordinates: number[][][][] }
  }[]
}

type Hospital = { nombre: string; lon: number; lat: number; tipo: string; camas: number | null; urgencias: boolean; helipuerto: boolean; traslados: number }

type Geo = {
  distritos: Limites
  bases: { nombre: string; direccion: string; lon: number; lat: number; unidades: number; tipo: string; distrito: number }[]
  hospitales: Hospital[]
}

type Nota = { titulo: string; sub?: string; filas: FilaDetalle[] }
type Sobre = Nota & { x: number; y: number }

const fecha = (parte: Parte) =>
  `${new Date(`${parte.fecha}T12:00:00`).toLocaleDateString("es-ES", { day: "numeric", month: "long" })}, ${parte.hora.slice(0, 5)}`

/** Aspecto de una capa de insignias: siempre visibles y algo mayores al acercarse. */
const insignia = (cual: "base" | "hospital"): maplibregl.SymbolLayerSpecification["layout"] => ({
  "icon-image": `insignia-${cual}`,
  "icon-size": ["interpolate", ["linear"], ["zoom"], 9, 0.8, 13, 1.3],
  "icon-allow-overlap": true,
  "icon-ignore-placement": true,
})

const fichaHospital = ({ tipo, camas, urgencias, helipuerto, traslados }: Hospital) =>
  sinHuecos(
    ["Tipo", tipo],
    camas !== null && ["Camas", entero(camas)],
    ["Urgencias 24 h", urgencias ? "Sí" : "No"],
    ["Helipuerto", helipuerto ? "Sí" : "No"],
    ["Traslados en 2024", entero(traslados)],
  )

const enFrase = (texto: string) => texto.charAt(0).toUpperCase() + texto.slice(1).toLowerCase()

const fichaParte = (parte: Parte) =>
  sinHuecos(
    ["Víctimas", victimas(parte)],
    parte.tipo_colision !== null && ["Colisión", enFrase(parte.tipo_colision.replace(/^COLISIÓN /, ""))],
    parte.vehiculos_implicados !== null && ["Vehículos", entero(parte.vehiculos_implicados)],
    Boolean(parte.motos_implicadas) && ["Motos", entero(parte.motos_implicadas!)],
    Boolean(parte.pesados_implicados) && ["Pesados", entero(parte.pesados_implicados!)],
    parte.estado_firme !== null && ["Firme", parte.estado_firme],
    parte.circulacion !== null && ["Circulación", enFrase(parte.circulacion)],
  )

/** Relleno de los distritos que quedan fuera de la selección. */
const APAGADO = "#e4e7ec"

const victimas = (parte: Parte) => {
  const partes = [
    parte.victimas_mortales ? `${parte.victimas_mortales} fallecido${parte.victimas_mortales > 1 ? "s" : ""}` : "",
    parte.heridos_graves ? `${parte.heridos_graves} grave${parte.heridos_graves > 1 ? "s" : ""}` : "",
    parte.heridos_leves ? `${parte.heridos_leves} leve${parte.heridos_leves > 1 ? "s" : ""}` : "",
  ].filter(Boolean)
  return partes.length ? partes.join(" · ") : "Sin heridos"
}

const MapaDistritos = ({
  distritos,
  metrica,
  seleccionado,
  alSeleccionar,
  partes,
  mes,
  franja,
  grupos,
  resaltado = null,
  alResaltar,
}: {
  grupos: string[]
  /** Distrito señalado desde otro gráfico. */
  resaltado?: number | null
  /** Avisa del distrito bajo el cursor. */
  alResaltar?: (id: number | null) => void
  distritos: Distrito[]
  metrica: Metrica | "accidentes"
  seleccionado: number | null
  alSeleccionar: (id: number) => void
  partes: Parte[] | null
  mes: number | null
  franja: string | null
}) => {
  const lienzo = useRef<HTMLDivElement>(null)
  const mapa = useRef<Mapa | null>(null)
  // Lo que leen los manejadores del mapa, que se registran una sola vez.
  const actual = useRef({ distritos, metrica, alSeleccionar, partes, grupos, alResaltar })
  actual.current = { distritos, metrica, alSeleccionar, partes, grupos, alResaltar }
  const bajoCursor = useRef<number | null>(null)
  const ciudad = useRef<maplibregl.LngLatBounds | null>(null)
  const [listo, setListo] = useState(false)
  const [fallo, setFallo] = useState(false)
  const [sobre, setSobre] = useState<Sobre | null>(null)
  const geo = useDatos<Geo>("/api/mapa")

  useEffect(() => {
    if (!geo.datos || !lienzo.current) return
    const { distritos: limites, bases, hospitales } = geo.datos
    let vigente = true
    estiloBlanco()
      .then((estilo) => {
        if (!vigente || !lienzo.current) return
        const m = new maplibregl.Map({
          container: lienzo.current,
          style: estilo,
          center: MADRID,
          zoom: 9.8,
          attributionControl: { compact: true },
          locale: TEXTOS_MAPA,
          trackResize: false, // lo hace el observador de abajo
        })
        mapa.current = m
        m.addControl(new maplibregl.NavigationControl({ showCompass: false }), "top-right")
        m.dragRotate.disable()
        m.touchZoomRotate.disableRotation()
        const marco = new maplibregl.LngLatBounds()
        for (const feature of limites.features) {
          const { geometry } = feature
          const anillos = geometry.type === "Polygon" ? geometry.coordinates : geometry.coordinates.flat()
          for (const anillo of anillos) anillo.forEach((punto) => marco.extend(punto as [number, number]))
        }
        ciudad.current = marco
        m.fitBounds(marco, { padding: 20, animate: false })

        m.on("load", () => {
          // Debajo de los rótulos del mapa base, para que los nombres se sigan leyendo.
          const rotulos = m.getStyle().layers.find((capa) => capa.type === "symbol")?.id
          m.addSource("distritos", { type: "geojson", data: limites })
          m.addLayer({ id: "relleno", type: "fill", source: "distritos", paint: { "fill-color": SIN_DATO, "fill-opacity": 0.8 } }, rotulos)
          m.addLayer({ id: "borde", type: "line", source: "distritos", paint: { "line-color": "#ffffff", "line-width": 1.5 } }, rotulos)
          m.addLayer({
            id: "elegido",
            type: "line",
            source: "distritos",
            filter: ["==", ["get", "id"], -1],
            paint: { "line-color": "#101623", "line-width": 2.5 },
          })
          m.addLayer({
            id: "sobre",
            type: "line",
            source: "distritos",
            filter: ["==", ["get", "id"], -1],
            paint: { "line-color": "#101623", "line-width": 1.5, "line-opacity": 0.7 },
          })
          m.addSource("partes", { type: "geojson", data: { type: "FeatureCollection", features: [] } })
          m.addLayer({
            id: "partes",
            type: "circle",
            source: "partes",
            layout: { visibility: "none", "circle-sort-key": ["case", ["get", "grave"], 1, 0] },
            paint: {
              "circle-color": ["case", ["get", "grave"], COLOR_GRAVE, COLOR_ACCIDENTE],
              "circle-radius": ["case", ["get", "grave"], 5.5, 4],
              "circle-opacity": 0.8,
              "circle-stroke-color": "#ffffff",
              "circle-stroke-width": 1.5,
            },
          })
          for (const cual of ["base", "hospital"] as const) {
            m.addImage(`insignia-${cual}`, dibujarInsignia(cual), { pixelRatio: 4 })
          }
          m.addSource("bases", {
            type: "geojson",
            data: {
              type: "FeatureCollection",
              features: bases.map((base, indice) => ({
                type: "Feature",
                properties: { indice },
                geometry: { type: "Point", coordinates: [base.lon, base.lat] },
              })),
            },
          })
          m.addLayer({
            id: "bases",
            type: "symbol",
            source: "bases",
            layout: insignia("base"),
          })
          m.addSource("hospitales", {
            type: "geojson",
            data: {
              type: "FeatureCollection",
              features: hospitales.map((hospital, indice) => ({
                type: "Feature",
                properties: { indice },
                geometry: { type: "Point", coordinates: [hospital.lon, hospital.lat] },
              })),
            },
          })
          m.addLayer({
            id: "hospitales",
            type: "symbol",
            source: "hospitales",
            layout: insignia("hospital"),
          })
          setListo(true)
        })

        const bajo = (evento: maplibregl.MapMouseEvent) => {
          const capas = ["hospitales", "bases", "partes", "relleno"].filter((capa) => m.getLayer(capa))
          return m.queryRenderedFeatures(evento.point, { layers: capas })[0]
        }
        m.on("mousemove", (evento) => {
          const feature = bajo(evento)
          const { distritos: filas, metrica: elegida, partes: situados } = actual.current
          const { x, y } = evento.point
          let nota: Nota | null = null
          if (feature?.layer.id === "hospitales") {
            const hospital = hospitales[feature.properties.indice as number]
            nota = { titulo: hospital.nombre, filas: fichaHospital(hospital) }
          } else if (feature?.layer.id === "bases") {
            const base = bases[feature.properties.indice as number]
            const distrito = filas.find((item) => item.id === base.distrito)
            nota = {
              titulo: base.nombre,
              sub: base.direccion,
              filas: sinHuecos(
                ["Tipo", base.tipo],
                ["Unidades asignadas", entero(base.unidades)],
                distrito && ["Activaciones del distrito", entero(distrito.activaciones)],
                minutos(distrito?.tiempo),
              ),
            }
          } else if (feature?.layer.id === "partes") {
            const parte = situados?.find((item) => item.numero === feature.properties.numero)
            if (parte) nota = { titulo: parte.lugar, sub: fecha(parte), filas: fichaParte(parte) }
          } else if (feature && elegida !== "accidentes") {
            const fila = filas.find((item) => item.id === feature.properties.id)
            if (fila) {
              // El índice de vulnerabilidad solo se enseña si es lo que pinta el mapa.
              const { nombre, texto } = definicion("vulnerabilidad")
              nota = {
                titulo: fila.nombre,
                sub: actual.current.grupos[fila.grupo],
                filas: sinHuecos(elegida === "vulnerabilidad" && [nombre, texto(fila.vulnerabilidad)], ...detalleDistrito(fila)),
              }
            }
          }
          m.getCanvas().style.cursor = nota && feature?.layer.id === "relleno" ? "pointer" : ""
          const encima = feature?.layer.id === "relleno" && elegida !== "accidentes" ? (feature.properties.id as number) : null
          if (encima !== bajoCursor.current) {
            bajoCursor.current = encima
            actual.current.alResaltar?.(encima)
          }
          setSobre(nota && { ...nota, x, y })
        })
        m.on("mouseout", () => {
          setSobre(null)
          if (bajoCursor.current !== null) {
            bajoCursor.current = null
            actual.current.alResaltar?.(null)
          }
        })
        m.on("click", (evento) => {
          const feature = bajo(evento)
          if (feature?.layer.id === "relleno" && actual.current.metrica !== "accidentes") {
            actual.current.alSeleccionar(feature.properties.id as number)
          }
        })
      })
      .catch(() => vigente && setFallo(true))
    return () => {
      vigente = false
      mapa.current?.remove()
      mapa.current = null
      setListo(false)
    }
  }, [geo.datos])

  // Colores de los distritos y capa de accidentes, según la métrica.
  useEffect(() => {
    const m = mapa.current
    if (!m || !listo) return
    const accidentes = metrica === "accidentes"
    const colores = pintar(distritos, metrica)
    const propio = colores.size ? ["match", ["get", "id"], ...[...colores].flatMap(([id, color]) => [id, color]), SIN_DATO] : SIN_DATO
    // Con un distrito elegido solo él conserva su color: los demás se apagan.
    const solo = !accidentes && seleccionado !== null
    const es = ["==", ["get", "id"], seleccionado ?? -1]
    m.setPaintProperty("relleno", "fill-color", (solo ? ["case", es, propio, APAGADO] : propio) as unknown as maplibregl.ExpressionSpecification)
    m.setPaintProperty(
      "relleno",
      "fill-opacity",
      (accidentes ? 0 : solo ? ["case", es, 0.9, 0.55] : 0.82) as unknown as maplibregl.ExpressionSpecification,
    )
    m.setPaintProperty("borde", "line-color", accidentes ? "#a1a1aa" : "#ffffff")
    m.setPaintProperty("borde", "line-width", accidentes ? 1 : 1.5)
    m.setLayoutProperty("partes", "visibility", accidentes ? "visible" : "none")
  }, [listo, distritos, metrica, seleccionado])

  // Los accidentes están en la M-30 y sus accesos: el mapa se acerca a ellos y vuelve a la ciudad al salir.
  const acercar = metrica === "accidentes" && partes !== null && partes.length > 0
  useEffect(() => {
    const m = mapa.current
    if (!m || !listo || !ciudad.current) return
    if (!acercar) return void m.fitBounds(ciudad.current, { padding: 20 })
    const marco = new maplibregl.LngLatBounds()
    actual.current.partes?.forEach((parte) => marco.extend([parte.lon, parte.lat]))
    m.fitBounds(marco, { padding: 36 })
  }, [listo, acercar])

  useEffect(() => {
    if (!listo) return
    mapa.current?.setFilter("sobre", ["==", ["get", "id"], metrica === "accidentes" ? -1 : (resaltado ?? -1)])
  }, [listo, resaltado, metrica])

  // El mapa ocupa su celda: se reajusta si cambia (al plegar la barra lateral o al volver a la sección).
  useEffect(() => {
    if (!listo || !lienzo.current) return
    const observador = new ResizeObserver(() => {
      // Cambiar de tamaño borra el lienzo: se vuelve a pintar en el mismo cuadro para que no parpadee.
      mapa.current?.resize()
      mapa.current?.redraw()
    })
    observador.observe(lienzo.current)
    return () => observador.disconnect()
  }, [listo])

  useEffect(() => {
    if (!listo) return
    mapa.current?.setFilter("elegido", ["==", ["get", "id"], metrica === "accidentes" ? -1 : (seleccionado ?? -1)])
  }, [listo, seleccionado, metrica])

  useEffect(() => {
    const m = mapa.current
    if (!m || !listo || !partes) return
    ;(m.getSource("partes") as GeoJSONSource).setData({
      type: "FeatureCollection",
      features: partes.map((parte) => ({
        type: "Feature",
        properties: {
          numero: parte.numero,
          grave: parte.grave,
          mes: Number(parte.fecha.slice(5, 7)),
          hora: Number(parte.hora.slice(0, 2)),
        },
        geometry: { type: "Point", coordinates: [parte.lon, parte.lat] },
      })),
    })
  }, [listo, partes])

  useEffect(() => {
    if (!listo) return
    const horas = franja ? HORAS_FRANJA[franja] : null
    const condiciones: maplibregl.ExpressionSpecification[] = []
    if (mes) condiciones.push(["==", ["get", "mes"], mes])
    if (horas) condiciones.push([">=", ["get", "hora"], horas[0]], ["<", ["get", "hora"], horas[1]])
    mapa.current?.setFilter("partes", condiciones.length ? ["all", ...condiciones] : null)
  }, [listo, mes, franja])

  if (fallo || geo.error) {
    return (
      <p className="flex min-h-0 flex-1 items-center justify-center text-sm text-muted-foreground">
        No se ha podido cargar el mapa. Comprueba la conexión.
      </p>
    )
  }
  return (
    <div className="relative min-h-0 flex-1 overflow-hidden rounded-xl ring-1 ring-foreground/10">
      <div ref={lienzo} className="size-full" role="region" aria-label="Mapa de Madrid por distritos" />
      {sobre && (
        <div
          className="pointer-events-none absolute z-10 w-max max-w-72 min-w-48 rounded-xl border border-white bg-popover/95 px-2.5 py-2 text-xs shadow-[0_0_0_1px_rgb(16_22_35/6%),0_12px_28px_-10px_rgb(16_22_35/28%)]"
          // Se abre hacia el lado con más sitio, para no salirse del mapa.
          style={{
            left: Math.max(4, Math.min(sobre.x + 12, (lienzo.current?.clientWidth ?? 600) - 292)),
            ...(sobre.y > (lienzo.current?.clientHeight ?? 600) / 2
              ? { bottom: (lienzo.current?.clientHeight ?? 600) - sobre.y + 12 }
              : { top: sobre.y + 12 }),
          }}
        >
          <Ficha titulo={sobre.titulo} sub={sobre.sub} filas={sobre.filas} />
        </div>
      )}
    </div>
  )
}

export default MapaDistritos
