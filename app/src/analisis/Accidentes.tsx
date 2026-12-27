import { useEffect, useState } from "react"
import { Bike, CalendarDays, CarFront, Clock, Grid3x3, HeartPulse, MapPin, Route, Split, TriangleAlert } from "@/lib/iconos"
import { bandaDe, franjaDe, HORAS, tramo, type Analisis } from "@/lib/api"
import { entero } from "@/lib/formato"
import { COLOR_ACCIDENTE, COLOR_GRAVE, partesSituados } from "@/lib/mapa"
import type { Parte } from "@/lib/tipos"
import { Barras, Calor, Cifra, colorFijo, Conmutador, EscalaCalor, Numero, Rosquilla, Tarjeta, Tendencia, LeyendaSitios } from "@/analisis/graficos"
import { detalleAccidentes } from "@/analisis/detalles"
import MapaDistritos from "@/analisis/MapaDistritos"
import TarjetaMapa from "@/analisis/TarjetaMapa"

const DIAS = ["lun", "mar", "mié", "jue", "vie", "sáb", "dom"]
const DIAS_LARGOS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]

const Accidentes = ({ d, opciones, filtros, alternar }: Analisis) => {
  const [partes, setPartes] = useState<Parte[] | null>(null)
  const [eje, setEje] = useState<"mes" | "hora">("mes")
  useEffect(() => {
    partesSituados().then(setPartes, () => setPartes([]))
  }, [])
  const { kpis, accidentes } = d
  const mes = filtros.mes === null ? null : accidentes.meses[filtros.mes - 1].nombre
  const tope = Math.max(...accidentes.dia_hora.flat())

  return (
    <div className="grid h-full grid-rows-[auto_minmax(0,1fr)] gap-3">
      <div className="grid grid-cols-4 gap-3">
        <Cifra
          icono={CarFront}
          nombre="Accidentes"
          valor={<Numero valor={kpis.accidentes} formato={entero} />}
          detalle="M-30 y sus accesos, 2024"
        />
        <Cifra
          icono={TriangleAlert}
          nombre="Graves o mortales"
          valor={<Numero valor={kpis.accidentes_graves} formato={entero} />}
          detalle={`${entero(kpis.fallecidos)} ${kpis.fallecidos === 1 ? "fallecido" : "fallecidos"}`}
        />
        <Cifra
          icono={Bike}
          nombre="Con moto implicada"
          valor={<Numero valor={kpis.accidentes_moto} formato={entero} />}
          detalle={kpis.accidentes ? `${Math.round((100 * kpis.accidentes_moto) / kpis.accidentes)} % de los accidentes` : undefined}
        />
        <Cifra
          icono={HeartPulse}
          nombre="Heridos"
          valor={<Numero valor={kpis.heridos} formato={entero} />}
          detalle="Leves y graves"
        />
      </div>

      <div className="grid min-h-0 grid-cols-12 gap-3">
        <TarjetaMapa
          className="col-span-5"
          icono={MapPin}
          titulo="Dónde ocurren"
          leyenda={
            <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
              {(
                [
                  [COLOR_ACCIDENTE, "Accidente"],
                  [COLOR_GRAVE, "Grave o mortal"],
                ] as const
              ).map(([color, nombre]) => (
                <span key={nombre} className="inline-flex items-center gap-1.5">
                  <span className="size-2.5 rounded-full" style={{ background: color }} />
                  {nombre}
                </span>
              ))}
              <LeyendaSitios />
            </div>
          }
        >
          <MapaDistritos
            distritos={d.distritos}
            metrica="accidentes"
            seleccionado={null}
            alSeleccionar={() => undefined}
            partes={partes}
            mes={filtros.mes}
            franja={filtros.franja}
            grupos={opciones.grupos}
          />
        </TarjetaMapa>

        <div className="col-span-4 grid min-h-0 grid-rows-[minmax(0,5fr)_minmax(0,6fr)] gap-3">
          <Tarjeta
            icono={Grid3x3}
            titulo="Por día de la semana y hora"
            accion={<EscalaCalor desde="0" hasta={entero(tope)} />}
          >
            <Calor
              filas={DIAS}
              columnas={HORAS}
              cada={3}
              valores={accidentes.dia_hora}
              activa={(_, h) => filtros.franja === null || filtros.franja === franjaDe(h)}
              ayuda={(dia, h) => ({
                titulo: `${DIAS_LARGOS[dia]} · ${tramo(h)}`,
                filas: [
                  ["Accidentes", entero(accidentes.dia_hora[dia][h])],
                  ["Graves o mortales", entero(accidentes.dia_hora_graves[dia][h])],
                ],
              })}
              alPulsar={(_, h) => alternar("franja", franjaDe(h))}
            />
          </Tarjeta>
          <Tarjeta icono={Split} titulo="Tipo de colisión">
            <Rosquilla
              nombre="Accidentes"
              datos={accidentes.colision.map((fila) => ({
                etiqueta: fila.nombre,
                valor: fila.accidentes,
                color: colorFijo("colision", fila.nombre),
                detalle: detalleAccidentes(fila),
              }))}
            />
          </Tarjeta>
        </div>

        <div className="col-span-3 grid min-h-0 grid-rows-[minmax(0,1fr)_minmax(0,1fr)] gap-3">
          <Tarjeta icono={Route} titulo="Por carretera">
            <Barras
              apilada
              nombre="Accidentes"
              datos={accidentes.carreteras.map((fila) => ({ etiqueta: fila.nombre, valor: fila.accidentes, detalle: detalleAccidentes(fila) }))}
            />
          </Tarjeta>
          <Tarjeta
            icono={eje === "mes" ? CalendarDays : Clock}
            titulo={eje === "mes" ? "Por mes" : "Por hora"}
            accion={
              <Conmutador
                valor={eje}
                alCambiar={setEje}
                opciones={[
                  { id: "mes", nombre: "Mes" },
                  { id: "hora", nombre: "Hora" },
                ]}
              />
            }
          >
            {eje === "mes" ? (
              <Tendencia
                proporcion={1.7}
                nombre="Accidentes"
                marca={mes}
                alPulsar={(indice) => alternar("mes", accidentes.meses[indice].id)}
                datos={accidentes.meses.map((fila) => ({
                  etiqueta: fila.nombre,
                  valor: fila.accidentes,
                  ayuda: opciones.meses[fila.id - 1].nombre,
                  detalle: [
                    ["Graves o mortales", entero(fila.graves)],
                    ["Con firme mojado", entero(fila.mojado)],
                  ],
                }))}
              />
            ) : (
              <Tendencia
                proporcion={1.7}
                nombre="Accidentes"
                banda={bandaDe(filtros.franja)}
                alPulsar={(indice) => alternar("franja", franjaDe(indice))}
                datos={accidentes.horas.map((fila) => ({
                  etiqueta: String(fila.hora),
                  valor: fila.sin_graves + fila.graves,
                  ayuda: tramo(fila.hora),
                  detalle: [["Graves o mortales", entero(fila.graves)]],
                }))}
              />
            )}
          </Tarjeta>
        </div>
      </div>
    </div>
  )
}

export default Accidentes
