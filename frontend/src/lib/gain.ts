/** Console-style fader taper shared with the backend mixdown (0.8 == 0 dB). */
export function faderToGain(v: number): number {
  if (v <= 0) return 0
  return v < 0.8 ? (v / 0.8) ** 3 : 10 ** ((((v - 0.8) / 0.45) * 6) / 20)
}

export function gainToDb(g: number): number {
  return g <= 0.00001 ? -Infinity : 20 * Math.log10(g)
}

export function formatDb(db: number): string {
  if (!isFinite(db)) return '-∞'
  return `${db > 0 ? '+' : ''}${db.toFixed(1)}`
}

export function formatTime(s: number): string {
  const m = Math.floor(s / 60)
  const sec = s - m * 60
  return `${String(m).padStart(2, '0')}:${sec.toFixed(2).padStart(5, '0')}`
}

export function formatBars(s: number, bpm: number): string {
  const beats = (s * bpm) / 60
  const bar = Math.floor(beats / 4) + 1
  const beat = Math.floor(beats % 4) + 1
  const tick = Math.floor((beats % 1) * 100)
  return `${String(bar).padStart(3, '0')}.${beat}.${String(tick).padStart(2, '0')}`
}
