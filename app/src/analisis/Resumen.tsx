import { useMemo, useState } from "react"
import { Activity, CalendarDays, CarFront, Clock, Grid3x3, Map as MapaIcono, Siren, Timer, Trophy } from "@/lib/iconos"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import { bandaDe, DIAS_MES, franjaDe, HORAS, tramo, type Analisis } from "@/lib/api"
import { decimal, entero } from "@/lib/formato"
import { Barras, Calor, Cifra, Conmutador, EscalaCalor, Numero, Tarjeta, Tendencia, LeyendaSitios } from "@/analisis/graficos"
import { detalleDistrito, filas, minutos, porciento } from "@/analisis/detalles"
import MapaDistritos from "@/analisis/MapaDistritos"
import TarjetaMapa from "@/analisis/TarjetaMapa"
import { COLOR_GRUPO, metrica as definicion, METRICAS, pintar, RAMPA, type Metrica } from "@/analisis/metricas"

const Resumen = ({ d, opciones, filtros, alternar, fijar }: Analisis) => {
  const [metrica, setMetrica] = useState<Metrica>("por_1000")
  const [eje, setEje] = useState<"mes" | "hora">("mes")
  // Distrito bajo el cursor, en el mapa o en la lista: se señala en los dos.
  const [sobre, setSobre] = useState<number | null>(null)
  const { nombre, valor, texto } = definicion(metrica)
  const { kpis } = d

  const ranking = useMemo(() => {
    const colores = metrica === "grupo" ? pintar(d.distritos, metrica) : null
    return d.distritos
      .map((distrito) => ({ distrito, v: valor(distrito) }))
      .filter((fila): fila is { distrito: (typeof d.distritos)[number]; v: number } => fila.v !== null)
      .sort((a, b) => b.v - a.v)
      .map(({ distrito, v }) => ({
        id: distrito.id,
        etiqueta: distrito.nombre,
        valor: v,
        color: colores?.get(distrito.id),
        detalle: detalleDistrito(distrito),
        tenue: filtros.distrito !== null && filtros.distrito !== distrito.id,
      }))
  }, [d.distritos, metrica, valor, filtros.distrito])

  const extremos = ranking.length ? [ranking[ranking.length - 1].valor, ranking[0].valor] : null
  const decimales = metrica === "vulnerabilidad" ? 2 : metrica === "renta" ? 0 : 1
  const unidad = metrica === "tiempo" ? "min" : metrica === "renta" ? "€" : ["alta", "mayores"].includes(metrica) ? "%" : undefined
  const medida = metrica === "grupo" ? "Activaciones por 1.000 habitantes" : nombre
  const mes = filtros.mes === null ? null : d.meses[filtros.mes - 1].nombre

  // Activaciones al día de cada mes en cada hora: así un mes de 31 días no pesa más que uno de 29.
  const alDia = d.mes_hora.map((horas, m) => horas.map((cuenta) => cuenta / DIAS_MES[m]))
  const tope = Math.max(...alDia.flat())

  return (
    <div className="grid h-full grid-rows-[auto_minmax(0,1fr)] gap-3">
      <div className="grid grid-cols-4 gap-3">
        <Cifra
          icono={Activity}
          nombre="Activaciones"
          valor={<Numero valor={kpis.activaciones} formato={entero} />}
          detalle={`${decimal(kpis.por_dia)} al día`}
          activa={metrica === "por_1000"}
          alPulsar={() => setMetrica("por_1000")}
        />
        <Cifra
          icono={Timer}
          nombre="Tiempo de respuesta"
          valor={kpis.tiempo === null ? "–" : <Numero valor={kpis.tiempo} formato={(v) => `${decimal(v)} min`} />}
          detalle={kpis.tiempo_p90 === null ? undefined : `Mediana · 90 % en ${decimal(kpis.tiempo_p90)} min`}
          activa={metrica === "tiempo"}
          alPulsar={() => setMetrica("tiempo")}
        />
        <Cifra
          icono={Siren}
          nombre="Prioridad alta"
          valor={kpis.alta === null ? "–" : <Numero valor={kpis.alta} formato={(v) => `${decimal(v)} %`} />}
          detalle="De las activaciones"
          activa={metrica === "alta"}
          alPulsar={() => setMetrica("alta")}
        />
        <Cifra
          icono={CarFront}
          nombre="Accidentes de tráfico"
          valor={<Numero valor={kpis.accidentes} formato={entero} />}
          detalle={`${entero(kpis.accidentes_graves)} ${kpis.accidentes_graves === 1 ? "grave o mortal" : "graves o mortales"}`}
          alPulsar={() => (window.location.hash = "accidentes")}
        />
      </div>

      <div className="grid min-h-0 grid-cols-12 gap-3">
        <TarjetaMapa
          className="col-span-5"
          icono={MapaIcono}
          titulo="Madrid por distritos"
          accion={
            <Select value={metrica} onValueChange={(nueva) => setMetrica(nueva as Metrica)}>
              <SelectTrigger size="sm" className="w-52" aria-label="Qué muestra el mapa">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {METRICAS.map((item) => (
                  <SelectItem key={item.id} value={item.id}>
                    {item.nombre}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          }
          leyenda={
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
              {metrica === "grupo"
                ? opciones.grupos.map((grupo, indice) => (
                    <span key={grupo} className="inline-flex items-center gap-1.5">
                      <span className="size-2.5 rounded-full" style={{ background: COLOR_GRUPO[indice] }} />
                      {grupo}
                    </span>
                  ))
                : extremos && (
                    <span className="inline-flex items-center gap-2 tabular-nums">
                      {texto(extremos[0])}
                      <span className="flex overflow-hidden rounded-full">
                        {RAMPA.map((color) => (
                          <span key={color} className="h-2 w-5" style={{ background: color }} />
                        ))}
                      </span>
                      {texto(extremos[1])}
                    </span>
                  )}
              <LeyendaSitios />
            </div>
          }
        >
          <MapaDistritos
            distritos={d.distritos}
            metrica={metrica}
            seleccionado={filtros.distrito}
            alSeleccionar={(id) => alternar("distrito", id)}
            partes={null}
            mes={filtros.mes}
            franja={filtros.franja}
            grupos={opciones.grupos}
            resaltado={sobre}
            alResaltar={setSobre}
          />
        </TarjetaMapa>

        <div className="col-span-4 grid min-h-0 grid-rows-[minmax(0,5fr)_minmax(0,4fr)] gap-3">
          <Tarjeta
            icono={Grid3x3}
            titulo="Por mes y hora"
            accion={<EscalaCalor desde="0" hasta={`${decimal(tope)} al día`} />}
          >
            <Calor
              filas={d.meses.map((fila) => fila.nombre)}
              columnas={HORAS}
              cada={3}
              valores={alDia}
              activa={(m, h) =>
                (filtros.mes === null || filtros.mes === m + 1) && (filtros.franja === null || filtros.franja === franjaDe(h))
              }
              ayuda={(m, h) => ({
                titulo: `${opciones.meses[m].nombre} · ${tramo(h)}`,
                filas: filas(
                  ["Activaciones", entero(d.mes_hora[m][h])],
                  ["Al día", decimal(alDia[m][h])],
                  minutos(d.mes_hora_tiempo[m][h]),
                ),
              })}
              alPulsar={(m, h) => fijar({ mes: m + 1, franja: franjaDe(h) })}
            />
          </Tarjeta>
          <Tarjeta
            icono={eje === "mes" ? CalendarDays : Clock}
            titulo={eje === "mes" ? "Activaciones al día" : "Activaciones por hora"}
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
                nombre="Al día"
                cifras={1}
                marca={mes}
                alPulsar={(indice) => alternar("mes", d.meses[indice].id)}
                datos={d.meses.map((fila) => ({
                  etiqueta: fila.nombre,
                  valor: fila.por_dia,
                  ayuda: opciones.meses[fila.id - 1].nombre,
                  detalle: filas(
                    ["Total", entero(fila.activaciones)],
                    minutos(fila.tiempo),
                    porciento("Prioridad alta", fila.alta),
                    fila.festivos > 0 && ["Festivos", entero(fila.festivos)],
                  ),
                }))}
              />
            ) : (
              <Tendencia
                nombre="Activaciones"
                banda={bandaDe(filtros.franja)}
                alPulsar={(indice) => alternar("franja", franjaDe(indice))}
                datos={d.horas.map((fila) => ({
                  etiqueta: String(fila.hora),
                  valor: fila.activaciones,
                  ayuda: tramo(fila.hora),
                  detalle: filas(minutos(fila.tiempo), porciento("Prioridad alta", fila.alta)),
                }))}
              />
            )}
          </Tarjeta>
        </div>

        <Tarjeta className="col-span-3" icono={Trophy} titulo={medida}>
          <Barras
            apilada
            datos={ranking}
            nombre={medida}
            cifras={decimales}
            unidad={unidad}
            resaltada={sobre === null ? null : ranking.findIndex((fila) => fila.id === sobre)}
            alSobre={(indice) => setSobre(indice === null ? null : ranking[indice].id)}
            alPulsar={(indice) => alternar("distrito", ranking[indice].id)}
          />
        </Tarjeta>
      </div>
    </div>
  )
}

export default Resumen
