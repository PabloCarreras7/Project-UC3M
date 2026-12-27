import { useState } from "react"
import { Activity, Ambulance, Flag, Grid3x3, Hospital, ListOrdered, Shapes, Siren, Timer } from "@/lib/iconos"
import { bandaDe, franjaDe, HORAS, tramo, type Analisis } from "@/lib/api"
import { decimal, entero } from "@/lib/formato"
import { Barras, Calor, Cifra, colorFijo, Conmutador, ESCALA, EscalaCalor, Numero, Rosquilla, Tarjeta, Tendencia } from "@/analisis/graficos"
import { detalleCuenta, filas, minutos, porciento } from "@/analisis/detalles"

/** Nombre completo de las siglas de cada unidad. */
const UNIDADES: Record<string, string> = {
  UVI: "UVI móvil",
  SVB: "Soporte vital básico",
  VIR: "Vehículo de intervención rápida",
}

const LISTAS = {
  tipos: { nombre: "Tipos", titulo: "Tipos más frecuentes", icono: ListOrdered, mide: "Activaciones" },
  hospitales: { nombre: "Hospitales", titulo: "Hospital de destino", icono: Hospital, mide: "Traslados" },
  unidades: { nombre: "Unidades", titulo: "Unidad enviada", icono: Ambulance, mide: "Activaciones" },
} as const
type Lista = keyof typeof LISTAS

const Emergencias = ({ d, opciones, filtros, alternar, fijar }: Analisis) => {
  const [lista, setLista] = useState<Lista>("tipos")
  // Los colores se reparten por el orden fijo del catálogo, no por el de mayor a menor.
  opciones.categorias.forEach((categoria) => colorFijo("categoria", categoria))
  const { kpis } = d

  // Qué parte de cada categoría cae en cada hora: las filas se comparan aunque unas categorías sean mucho mayores.
  const totales = d.categoria_hora.map((fila) => fila.horas.reduce((suma, cuenta) => suma + cuenta, 0))
  const reparto = d.categoria_hora.map((fila, f) => fila.horas.map((cuenta) => (totales[f] ? (100 * cuenta) / totales[f] : 0)))
  const tope = Math.max(...reparto.flat())

  const datosLista = {
    tipos: d.tipos.map((fila) => ({
      etiqueta: fila.nombre,
      valor: fila.activaciones,
      detalle: filas(
        fila.categoria !== null && ["Categoría", fila.categoria],
        // Cada tipo tiene siempre la misma prioridad: se dice cuál, no en qué porcentaje.
        fila.prioridad !== null && ["Prioridad", fila.prioridad.charAt(0).toUpperCase() + fila.prioridad.slice(1)],
        minutos(fila.objetivo, "Tiempo objetivo"),
        ...detalleCuenta({ ...fila, alta: null }),
      ),
    })),
    hospitales: d.hospitales.map((fila) => ({
      etiqueta: fila.nombre,
      valor: fila.activaciones,
      detalle: filas(
        porciento("De los traslados", (100 * fila.activaciones) / kpis.traslados),
        fila.camas !== null && ["Camas", entero(fila.camas)],
        ...detalleCuenta(fila),
      ),
    })),
    unidades: d.unidades.map((fila) => ({
      etiqueta: fila.nombre,
      ayuda: UNIDADES[fila.nombre],
      valor: fila.activaciones,
      detalle: filas(["Vehículos en flota", entero(fila.vehiculos)], ...detalleCuenta(fila)),
    })),
  }[lista]

  return (
    <div className="grid h-full grid-rows-[auto_minmax(0,1fr)_minmax(0,1fr)] gap-3">
      <div className="grid grid-cols-4 gap-3">
        <Cifra
          icono={Activity}
          nombre="Activaciones"
          valor={<Numero valor={kpis.activaciones} formato={entero} />}
          detalle={`${decimal(kpis.por_dia)} al día`}
        />
        <Cifra
          icono={Timer}
          nombre="Tiempo de respuesta"
          valor={kpis.tiempo === null ? "–" : <Numero valor={kpis.tiempo} formato={(v) => `${decimal(v)} min`} />}
          detalle={kpis.tiempo_p90 === null ? undefined : `Mediana · 90 % en ${decimal(kpis.tiempo_p90)} min`}
        />
        <Cifra
          icono={Siren}
          nombre="Prioridad alta"
          valor={kpis.alta === null ? "–" : <Numero valor={kpis.alta} formato={(v) => `${decimal(v)} %`} />}
          detalle="De las activaciones"
        />
        <Cifra
          icono={Hospital}
          nombre="Traslados a hospital"
          valor={<Numero valor={kpis.traslados} formato={entero} />}
          detalle={kpis.activaciones ? `${decimal((100 * kpis.traslados) / kpis.activaciones)} % de las activaciones` : undefined}
        />
      </div>

      <div className="grid min-h-0 grid-cols-12 gap-3">
        <Tarjeta className="col-span-4" icono={Shapes} titulo="Categoría de la emergencia">
          <Rosquilla
            nombre="Activaciones"
            alPulsar={(indice) => alternar("categoria", d.categorias[indice].nombre)}
            datos={d.categorias.map((fila) => ({
              etiqueta: fila.nombre,
              valor: fila.activaciones,
              color: colorFijo("categoria", fila.nombre),
              detalle: detalleCuenta(fila),
              tenue: filtros.categoria !== null && filtros.categoria !== fila.nombre,
            }))}
          />
        </Tarjeta>
        <Tarjeta
          className="col-span-8"
          icono={Grid3x3}
          titulo="A qué hora ocurre cada categoría"
          accion={<EscalaCalor desde="0 %" hasta={`${decimal(tope)} % de la categoría`} />}
        >
          <Calor
            filas={d.categoria_hora.map((fila) => fila.nombre)}
            marcas={d.categoria_hora.map((fila) => colorFijo("categoria", fila.nombre))}
            columnas={HORAS}
            valores={reparto}
            activa={(f, h) =>
              (filtros.categoria === null || filtros.categoria === d.categoria_hora[f].nombre) &&
              (filtros.franja === null || filtros.franja === franjaDe(h))
            }
            ayuda={(f, h) => ({
              titulo: `${d.categoria_hora[f].nombre} · ${tramo(h)}`,
              filas: filas(
                ["Activaciones", entero(d.categoria_hora[f].horas[h])],
                ["De la categoría", `${decimal(reparto[f][h])} %`],
                minutos(d.categoria_hora[f].tiempos[h]),
              ),
            })}
            alPulsar={(f, h) => fijar({ categoria: d.categoria_hora[f].nombre, franja: franjaDe(h) })}
          />
        </Tarjeta>
      </div>

      <div className="grid min-h-0 grid-cols-12 gap-3">
        <Tarjeta className="col-span-4" icono={Flag} titulo="Prioridad">
          <Rosquilla
            nombre="Activaciones"
            datos={d.prioridades.map((fila, indice) => ({ etiqueta: fila.nombre, valor: fila.activaciones,
              color: ESCALA[indice],
              // El porcentaje de prioridad alta sobra aquí: es la propia división.
              detalle: detalleCuenta({ ...fila, alta: null }),
            }))}
          />
        </Tarjeta>
        <Tarjeta className="col-span-4" icono={Timer} titulo="Tiempo de respuesta por hora (mediana)">
          <Tendencia
            nombre="Mediana"
            cifras={1}
            unidad="min"
            relleno={false}
            banda={bandaDe(filtros.franja)}
            alPulsar={(indice) => alternar("franja", franjaDe(indice))}
            datos={d.horas
              .filter((fila) => fila.tiempo !== null)
              .map((fila) => ({ etiqueta: String(fila.hora), valor: fila.tiempo!,
                ayuda: tramo(fila.hora),
                detalle: filas(["Activaciones", entero(fila.activaciones)], porciento("Prioridad alta", fila.alta)),
              }))}
          />
        </Tarjeta>
        <Tarjeta
          className="col-span-4"
          icono={LISTAS[lista].icono}
          titulo={LISTAS[lista].titulo}
          accion={
            <Conmutador
              valor={lista}
              alCambiar={setLista}
              opciones={(Object.keys(LISTAS) as Lista[]).map((id) => ({ id, nombre: LISTAS[id].nombre, icono: LISTAS[id].icono }))}
            />
          }
        >
          <Barras
            apilada
            nombre={LISTAS[lista].mide}
            datos={datosLista}
          />
        </Tarjeta>
      </div>
    </div>
  )
}

export default Emergencias
