import { useEffect, useState } from 'react'
import { engine } from './audioEngine'

export function usePlayhead(): number {
  const [pos, setPos] = useState(0)
  useEffect(() => {
    let raf = 0
    const loop = () => {
      engine.tick()
      setPos(engine.position)
      raf = requestAnimationFrame(loop)
    }
    raf = requestAnimationFrame(loop)
    return () => cancelAnimationFrame(raf)
  }, [])
  return pos
}
