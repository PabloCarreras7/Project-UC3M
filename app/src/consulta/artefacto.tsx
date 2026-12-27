import { useState, type ReactNode } from "react"
import { Maximize2, X, type TipoIcono } from "@/lib/iconos"
import { Button } from "@/components/ui/button"
import { Card } from "@/components/ui/card"
import { Dialog, DialogClose, DialogContent, DialogDescription, DialogTitle } from "@/components/ui/dialog"
import { Spinner } from "@/components/ui/spinner"

const Cabecera = ({
  icono: Icono,
  titulo,
  detalle,
  children,
}: {
  icono: TipoIcono
  titulo: ReactNode
  detalle: ReactNode
  children?: ReactNode
}) => (
  <header className="flex shrink-0 items-center gap-3 border-b px-4 py-2.5">
    <Icono className="size-4 shrink-0 text-muted-foreground" />
    <div className="min-w-0 flex-1">
      <div className="truncate text-sm leading-5 font-medium">{titulo}</div>
      <div className="truncate text-xs leading-4 text-muted-foreground">{detalle}</div>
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
  icono: TipoIcono
  titulo: string
  detalle: string
  acciones?: ReactNode
  children: ReactNode
}) => (
  <Dialog open={abierta} onOpenChange={alCambiar}>
    <DialogContent showCloseButton={false} className="flex h-[92vh] flex-col gap-0 overflow-hidden p-0 sm:max-w-5xl">
      <Cabecera
        icono={icono}
        titulo={<DialogTitle className="truncate text-sm leading-5 font-medium">{titulo}</DialogTitle>}
        detalle={<DialogDescription className="truncate text-xs leading-4">{detalle}</DialogDescription>}
      >
        {acciones}
        <DialogClose asChild>
          <Button variant="ghost" size="icon-sm" aria-label="Cerrar">
            <X />
          </Button>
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
  icono: TipoIcono
  titulo: string
  detalle: string
  acciones?: ReactNode
  contenido: (ampliado: boolean) => ReactNode
}) => {
  const [abierta, setAbierta] = useState(false)
  return (
    <Card className="gap-0 py-0">
      <Cabecera icono={icono} titulo={titulo} detalle={detalle}>
        {acciones}
        <Button variant="ghost" size="icon-sm" onClick={() => setAbierta(true)} aria-label="Ampliar">
          <Maximize2 />
        </Button>
      </Cabecera>
      {contenido(false)}
      <Ventana abierta={abierta} alCambiar={setAbierta} icono={icono} titulo={titulo} detalle={detalle} acciones={acciones}>
        {contenido(true)}
      </Ventana>
    </Card>
  )
}

const Creando = ({ alto }: { alto: string }) => (
  <div className={`flex items-center justify-center ${alto}`}>
    <Spinner className="text-muted-foreground" />
  </div>
)

export { Artefacto, Creando, Ventana }
