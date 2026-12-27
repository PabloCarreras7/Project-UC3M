import { useEffect, useRef, useState } from "react"
import { Send } from "@/lib/iconos"
import { AnimatePresence, motion } from "motion/react"

const PLACEHOLDERS = [
  "Heridos trasladados a La Paz",
  "Accidentes con vertido de combustible",
  "Caídas de motorista en la M30",
  "Qué pasó en un alcance con grúa del seguro",
]

type AIChatInputProps = {
  onSend: (value: string) => void
  disabled?: boolean
}

const placeholderContainerVariants = {
  initial: {},
  animate: { transition: { staggerChildren: 0.025 } },
  exit: { transition: { staggerChildren: 0.015, staggerDirection: -1 } },
}

const letterVariants = {
  initial: { opacity: 0, filter: "blur(12px)", y: 10 },
  animate: {
    opacity: 1,
    filter: "blur(0px)",
    y: 0,
    transition: {
      opacity: { duration: 0.25 },
      filter: { duration: 0.4 },
      y: { type: "spring" as const, stiffness: 80, damping: 20 },
    },
  },
  exit: {
    opacity: 0,
    filter: "blur(12px)",
    y: -10,
    transition: {
      opacity: { duration: 0.2 },
      filter: { duration: 0.3 },
      y: { type: "spring" as const, stiffness: 80, damping: 20 },
    },
  },
}

/** La barra de preguntas del chat del caso 2.1: una píldora blanca con ejemplos que se van turnando. */
const AIChatInput = ({ onSend, disabled = false }: AIChatInputProps) => {
  const [placeholderIndex, setPlaceholderIndex] = useState(0)
  const [showPlaceholder, setShowPlaceholder] = useState(true)
  const [isActive, setIsActive] = useState(false)
  const [inputValue, setInputValue] = useState("")
  const wrapperRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (isActive || inputValue) return
    let swap = 0
    const interval = window.setInterval(() => {
      setShowPlaceholder(false)
      swap = window.setTimeout(() => {
        setPlaceholderIndex((prev) => (prev + 1) % PLACEHOLDERS.length)
        setShowPlaceholder(true)
      }, 400)
    }, 3000)
    return () => {
      window.clearInterval(interval)
      window.clearTimeout(swap)
    }
  }, [isActive, inputValue])

  useEffect(() => {
    const handleClickOutside = (event: MouseEvent) => {
      if (wrapperRef.current && !wrapperRef.current.contains(event.target as Node) && !inputValue) setIsActive(false)
    }
    document.addEventListener("mousedown", handleClickOutside)
    return () => document.removeEventListener("mousedown", handleClickOutside)
  }, [inputValue])

  const submit = () => {
    const value = inputValue.trim()
    if (!value || disabled) return
    onSend(value)
    setInputValue("")
  }

  return (
    <div className="flex w-full justify-center text-black">
      <div
        ref={wrapperRef}
        className="h-[52px] w-full max-w-5xl overflow-hidden rounded-[26px] bg-white shadow-[0_2px_8px_0_rgba(0,0,0,0.08)]"
        onClick={() => setIsActive(true)}
      >
        <div className="flex h-full w-full items-center gap-1.5 rounded-full bg-white pr-1.5 pl-5">
          <div className="relative flex-1">
            <input
              type="text"
              value={inputValue}
              onChange={(event) => setInputValue(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && !event.nativeEvent.isComposing) submit()
              }}
              aria-label="Pregunta"
              className="relative z-[1] w-full flex-1 rounded-md border-0 bg-transparent py-1 text-sm font-normal outline-0"
              onFocus={() => setIsActive(true)}
              disabled={disabled}
            />
            <div className="pointer-events-none absolute top-0 left-0 flex h-full w-full items-center">
              <AnimatePresence mode="wait">
                {showPlaceholder && !isActive && !inputValue && (
                  <motion.span
                    key={placeholderIndex}
                    className="pointer-events-none absolute top-1/2 left-0 z-0 -translate-y-1/2 overflow-hidden text-sm text-ellipsis whitespace-nowrap text-gray-400 select-none"
                    variants={placeholderContainerVariants}
                    initial="initial"
                    animate="animate"
                    exit="exit"
                  >
                    {PLACEHOLDERS[placeholderIndex].split("").map((char, index) => (
                      <motion.span key={index} variants={letterVariants} style={{ display: "inline-block" }}>
                        {char === " " ? "\u00A0" : char}
                      </motion.span>
                    ))}
                  </motion.span>
                )}
              </AnimatePresence>
            </div>
          </div>

          <button
            className="flex items-center justify-center gap-1 rounded-full bg-black p-2.5 font-medium text-white transition hover:bg-zinc-700 disabled:opacity-40"
            aria-label="Enviar"
            type="button"
            disabled={disabled || !inputValue.trim()}
            onClick={(event) => {
              event.stopPropagation()
              submit()
            }}
          >
            <Send size={15} />
          </button>
        </div>
      </div>
    </div>
  )
}

export { AIChatInput }
