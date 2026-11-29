import { useEffect, useRef, useState } from 'react'

export default function RespuestaProgresiva({ texto }) {
  const reloj = useRef(null)
  const [visibles, setVisibles] = useState(0)
  useEffect(() => {
    const preferencia = window.matchMedia('(prefers-reduced-motion: reduce)')
    let intervalo
    const completar = () => { clearInterval(intervalo); setVisibles(Array.from(texto).length) }
    if (preferencia.matches) { completar(); return }
    const total = Array.from(texto).length
    const inicio = performance.now()
    const duracion = Math.min(4500, Math.max(700, total * 12))
    setVisibles(0)
    intervalo = setInterval(() => {
      const cantidad = Math.min(total, Math.ceil(total * (performance.now() - inicio) / duracion))
      setVisibles(cantidad)
      if (cantidad >= total) clearInterval(intervalo)
    }, 30)
    reloj.current = intervalo
    const cambiar = () => { if (preferencia.matches) completar() }
    preferencia.addEventListener('change', cambiar)
    return () => { clearInterval(intervalo); preferencia.removeEventListener('change', cambiar) }
  }, [texto])
  const letras = Array.from(texto)
  const escribiendo = visibles < letras.length
  return <>
    <p className="respuesta-progresiva" aria-hidden="true" data-escribiendo={escribiendo}>{letras.slice(0, visibles).join('')}{escribiendo && <span className="respuesta-cursor" />}</p>
    <span className="asistente-sr" role="status">{texto}</span>
    {escribiendo && <button type="button" className="link respuesta-completar" onClick={() => { clearInterval(reloj.current); setVisibles(letras.length) }}>Mostrar respuesta completa</button>}
  </>
}
