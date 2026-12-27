import { useRef, useState, type ReactNode } from "react"
import { AnimatePresence, motion, useReducedMotion } from "motion/react"
import { Dialog as Primitiva } from "radix-ui"
import { Button } from "@/components/ui/button"
import { Dialog, DialogClose, DialogPortal, DialogTitle, DialogTrigger } from "@/components/ui/dialog"
import { Maximize2, X, type TipoIcono } from "@/lib/iconos"
import { Tarjeta } from "@/analisis/graficos"

/** Separación de la ventana con los bordes de la pantalla, en píxeles. */
const MARGEN = 16
const BOTON = "vidrio-fino size-8 rounded-lg text-foreground"

type Origen = { x: number; y: number; scale: number }

/** Tarjeta de un mapa que se puede ampliar: la ventana crece desde la propia tarjeta y vuelve a ella al cerrarse. */
const TarjetaMapa = ({
  icono: Icono,
  titulo,
  accion,
  leyenda,
  className,
  children,
}: {
  icono: TipoIcono
  titulo: string
  accion?: ReactNode
  leyenda: ReactNode
  className?: string
  /** El mapa. Se monta otra vez en la ventana, encuadrado a su tamaño. */
  children: ReactNode
}) => {
  const [abierta, setAbierta] = useState(false)
  const [origen, setOrigen] = useState<Origen>({ x: 0, y: 0, scale: 0.9 })
  const hueco = useRef<HTMLDivElement>(null)
  const quieto = useReducedMotion()

  const cambiar = (abrir: boolean) => {
    const caja = hueco.current?.getBoundingClientRect()
    if (caja) {
      // De centro a centro, con una sola escala para que el mapa no se deforme.
      setOrigen({
        x: caja.left + caja.width / 2 - window.innerWidth / 2,
        y: caja.top + caja.height / 2 - window.innerHeight / 2,
        scale: Math.min(caja.width / (window.innerWidth - 2 * MARGEN), caja.height / (window.innerHeight - 2 * MARGEN)),
      })
    }
    setAbierta(abrir)
  }
  const plegada = quieto ? { opacity: 0 } : { ...origen, opacity: 0 }

  return (
    <Dialog open={abierta} onOpenChange={cambiar}>
      <div ref={hueco} className={className}>
        <Tarjeta
          icono={Icono}
          titulo={titulo}
          accion={
            <div className="flex items-center gap-2">
              {accion}
              <DialogTrigger asChild>
                <Button variant="ghost" size="icon-sm" className={BOTON} aria-label="Ampliar el mapa" title="Ampliar el mapa">
                  <Maximize2 />
                </Button>
              </DialogTrigger>
            </div>
          }
        >
          {children}
          {leyenda}
        </Tarjeta>
      </div>
      <AnimatePresence>
        {abierta && (
          <DialogPortal forceMount>
            <Primitiva.Overlay forceMount asChild>
              <motion.div
                className="fixed inset-0 z-50 bg-[rgb(24_40_70/22%)] backdrop-blur-sm"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.25 }}
              />
            </Primitiva.Overlay>
            <Primitiva.Content forceMount asChild aria-describedby={undefined}>
              <motion.div
                className="fixed z-50 rounded-2xl bg-background outline-none"
                style={{ inset: MARGEN }}
                initial={plegada}
                animate={{ x: 0, y: 0, scale: 1, opacity: 1 }}
                exit={{ ...plegada, transition: { duration: 0.26, ease: [0.4, 0, 0.2, 1] } }}
                transition={quieto ? { duration: 0.15 } : { type: "spring", duration: 0.55, bounce: 0.12, opacity: { duration: 0.18 } }}
              >
                <div className="vidrio flex size-full flex-col gap-3 rounded-2xl p-4">
                  <div className="flex items-center gap-2">
                    <Icono className="size-4 shrink-0 text-muted-foreground" />
                    <DialogTitle className="truncate text-sm font-semibold">{titulo}</DialogTitle>
                    <div className="ml-auto flex items-center gap-2">
                      {accion}
                      <DialogClose asChild>
                        <Button variant="ghost" size="icon-sm" className={BOTON} aria-label="Cerrar el mapa" title="Cerrar">
                          <X />
                        </Button>
                      </DialogClose>
                    </div>
                  </div>
                  {children}
                  {leyenda}
                </div>
              </motion.div>
            </Primitiva.Content>
          </DialogPortal>
        )}
      </AnimatePresence>
    </Dialog>
  )
}

export default TarjetaMapa
