import { useState, type ReactNode } from "react"
import { Maximize2, X, type LucideIcon } from "lucide-react"
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog"

const BOTON =
  "inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-zinc-500 transition-colors hover:bg-zinc-100 hover:text-zinc-900 disabled:pointer-events-none disabled:opacity-30"

const Cabecera = ({
  icono: Icono,
  titulo,
  detalle,
  children,
}: {
  icono: LucideIcon
  titulo: ReactNode
  detalle: ReactNode
  children?: ReactNode
}) => (
  <header className="flex shrink-0 items-center gap-3 border-b border-zinc-200 bg-zinc-50/70 px-4 py-2.5">
    <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-zinc-200 bg-white text-zinc-600">
      <Icono size={16} />
    </span>
    <div className="min-w-0 flex-1">
      <div className="truncate text-sm font-medium leading-5 text-zinc-900">{titulo}</div>
      <div className="truncate text-xs leading-4 text-zinc-500">{detalle}</div>
    </div>
    <div className="flex items-center gap-1">{children}</div>
  </header>
)

/** Ventana emergente con la misma cabecera que el artefacto. */
const Ventana = ({
  abierta,
  alCambiar,
  icono,
  titulo,
  detalle,
  acciones,
  children,
}: {
  abierta: boolean
  alCambiar: (abierta: boolean) => void
  icono: LucideIcon
  titulo: string
  detalle: string
  acciones?: ReactNode
  children: ReactNode
}) => (
  <Dialog open={abierta} onOpenChange={alCambiar}>
    <DialogContent
      showCloseButton={false}
      className="flex h-[92vh] flex-col gap-0 overflow-hidden rounded-2xl p-0 sm:max-w-5xl"
    >
      <Cabecera
        icono={icono}
        titulo={<DialogTitle className="truncate text-sm font-medium leading-5">{titulo}</DialogTitle>}
        detalle={<DialogDescription className="truncate text-xs leading-4">{detalle}</DialogDescription>}
      >
        {acciones}
        <DialogClose className={BOTON} aria-label="Cerrar">
          <X size={16} />
        </DialogClose>
      </Cabecera>
      <div className="min-h-0 flex-1">{children}</div>
    </DialogContent>
  </Dialog>
)

/** Marco común de gráficos y mapas. `contenido` se dibuja dentro del chat y también ampliado. */
const Artefacto = ({
  icono,
  titulo,
  detalle,
  acciones,
  contenido,
}: {
  icono: LucideIcon
  titulo: string
  detalle: string
  acciones?: ReactNode
  contenido: (ampliado: boolean) => ReactNode
}) => {
  const [abierta, setAbierta] = useState(false)
  return (
    <section className="mb-3 overflow-hidden rounded-2xl border border-zinc-200 bg-white shadow-sm">
      <Cabecera icono={icono} titulo={titulo} detalle={detalle}>
        {acciones}
        <button type="button" className={BOTON} onClick={() => setAbierta(true)} aria-label="Ampliar">
          <Maximize2 size={15} />
        </button>
      </Cabecera>
      {contenido(false)}
      <Ventana
        abierta={abierta}
        alCambiar={setAbierta}
        icono={icono}
        titulo={titulo}
        detalle={detalle}
        acciones={acciones}
      >
        {contenido(true)}
      </Ventana>
    </section>
  )
}

const Creando = ({ alto }: { alto: string }) => (
  <div className={`flex items-center justify-center text-sm text-zinc-500 ${alto}`}>
    <span className="animate-pulse">Creando artefacto…</span>
  </div>
)

export { Artefacto, BOTON, Creando, Ventana }
