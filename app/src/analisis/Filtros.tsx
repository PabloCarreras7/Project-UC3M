import { X } from "@/lib/iconos"
import { Button } from "@/components/ui/button"
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select"
import type { Filtros as Valores, Opciones } from "@/lib/api"

export type Campo = keyof Valores
const TODOS = "todos"

const Selector = ({
  nombre,
  todos,
  valor,
  opciones,
  alCambiar,
}: {
  nombre: string
  todos: string
  valor: string | null
  opciones: { id: string; nombre: string }[]
  alCambiar: (valor: string | null) => void
}) => (
  <Select value={valor ?? TODOS} onValueChange={(nuevo) => alCambiar(nuevo === TODOS ? null : nuevo)}>
    <SelectTrigger size="sm" className="vidrio-fino w-44 font-medium" aria-label={nombre}>
      <SelectValue />
    </SelectTrigger>
    <SelectContent>
      <SelectItem value={TODOS}>{todos}</SelectItem>
      {opciones.map((opcion) => (
        <SelectItem key={opcion.id} value={opcion.id}>
          {opcion.nombre}
        </SelectItem>
      ))}
    </SelectContent>
  </Select>
)

const Filtros = ({
  opciones,
  valores,
  campos,
  alCambiar,
}: {
  opciones: Opciones
  valores: Valores
  /** Los filtros que tienen efecto en la sección abierta. */
  campos: Campo[]
  alCambiar: (valores: Valores) => void
}) => {
  const activo = campos.some((campo) => valores[campo] !== null)
  return (
    <div className="flex items-center gap-2">
      {campos.includes("distrito") && (
        <Selector
          nombre="Distrito"
          todos="Todos los distritos"
          valor={valores.distrito === null ? null : String(valores.distrito)}
          opciones={opciones.distritos.map((d) => ({ id: String(d.id), nombre: d.nombre }))}
          alCambiar={(valor) => alCambiar({ ...valores, distrito: valor === null ? null : Number(valor) })}
        />
      )}
      {campos.includes("mes") && (
        <Selector
          nombre="Mes"
          todos="Todo el año"
          valor={valores.mes === null ? null : String(valores.mes)}
          opciones={opciones.meses.map((m) => ({ id: String(m.id), nombre: m.nombre }))}
          alCambiar={(valor) => alCambiar({ ...valores, mes: valor === null ? null : Number(valor) })}
        />
      )}
      {campos.includes("franja") && (
        <Selector
          nombre="Franja horaria"
          todos="Todo el día"
          valor={valores.franja}
          opciones={opciones.franjas}
          alCambiar={(franja) => alCambiar({ ...valores, franja })}
        />
      )}
      {campos.includes("categoria") && (
        <Selector
          nombre="Categoría"
          todos="Todas las categorías"
          valor={valores.categoria}
          opciones={opciones.categorias.map((c) => ({ id: c, nombre: c }))}
          alCambiar={(categoria) => alCambiar({ ...valores, categoria })}
        />
      )}
      <Button
        variant="ghost"
        size="icon-sm"
        className="vidrio-fino size-8 rounded-lg"
        disabled={!activo}
        aria-label="Quitar filtros"
        onClick={() => alCambiar({ distrito: null, mes: null, categoria: null, franja: null })}
      >
        <X />
      </Button>
    </div>
  )
}

export default Filtros
