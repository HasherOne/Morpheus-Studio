/** Lightweight client-side bar analysis: syllables, end rhymes, internal rhymes, ad-libs. */

const VOWELS = /[aeiouyàèéìíòóùú]+/gi
export const ADLIB_RE = /(\([^)]*\)|\*[^*]+\*)/g

export function countSyllables(line: string): number {
  const clean = line.replace(ADLIB_RE, ' ').toLowerCase()
  let total = 0
  for (const raw of clean.split(/[^a-zàèéìíòóùú']+/i)) {
    const w = raw.replace(/'/g, '')
    if (!w) continue
    let n = (w.match(VOWELS) ?? []).length
    if (n > 1 && /[^aeiou]e$/.test(w) && /^[a-z]+$/.test(w) && !/le$/.test(w)) n -= 1
    total += Math.max(1, n)
  }
  return total
}

export function rhymeKey(word: string): string {
  const w = word.toLowerCase().replace(/[^a-zàèéìíòóùú]/g, '')
  if (w.length < 2) return ''
  const m = w.match(/[aeiouyàèéìíòóùú][^aeiouyàèéìíòóùú]*[aeiouyàèéìíòóùú]?[^aeiouyàèéìíòóùú]*$/i)
  return (m ? m[0] : w.slice(-2)).normalize('NFD').replace(/[\u0300-\u036f]/g, '')
}

export interface BarInfo {
  text: string
  syllables: number
  rhyme: string
  rhymeGroup: number
  adlibs: string[]
  internal: number
}

export function analyzeBars(text: string): BarInfo[] {
  const lines = text.split('\n')
  const groups = new Map<string, number>()
  const counts = new Map<string, number>()
  const keys = lines.map((l) => {
    const words = l.replace(ADLIB_RE, ' ').trim().split(/\s+/).filter(Boolean)
    const k = words.length ? rhymeKey(words[words.length - 1]) : ''
    if (k) counts.set(k, (counts.get(k) ?? 0) + 1)
    return k
  })
  return lines.map((l, i) => {
    const k = keys[i]
    let group = -1
    if (k && (counts.get(k) ?? 0) > 1) {
      if (!groups.has(k)) groups.set(k, groups.size)
      group = groups.get(k)!
    }
    const words = l.replace(ADLIB_RE, ' ').trim().split(/\s+/).filter((w) => w.length > 2)
    const inner = words.slice(0, -1).map(rhymeKey).filter(Boolean)
    const seen = new Map<string, number>()
    inner.forEach((r) => seen.set(r, (seen.get(r) ?? 0) + 1))
    const internal = [...seen.entries()].filter(([r, n]) => n > 1 || r === k).length
    return {
      text: l,
      syllables: l.trim() ? countSyllables(l) : 0,
      rhyme: k,
      rhymeGroup: group,
      adlibs: (l.match(ADLIB_RE) ?? []).map((a) => a.replace(/[()*]/g, '')),
      internal,
    }
  })
}

export const RHYME_COLORS = ['#b14bff', '#22e5ff', '#f472b6', '#facc15', '#34d399', '#fb923c', '#818cf8', '#f87171']

/** "Pulisci per Voce": drop ad-libs and mark the AABB phrasing — the first bar of every
    couplet ends with a comma (suspension), the rhyming second with a full stop (closure).
    Bars are never split; blank lines are kept. Same rule the engines apply server-side. */
export function cleanForVoice(text: string): string {
  const out = text.split('\n')
  const idx: number[] = []
  out.forEach((line, i) => {
    if (!line.trim()) {
      out[i] = ''
      return
    }
    const bar = line.replace(ADLIB_RE, ' ').replace(/\s*[!?]{2,}/g, '.').replace(/\s+/g, ' ').replace(/[\s,.;:!?…-]+$/, '').trim()
    if (bar) {
      idx.push(i)
      out[i] = bar.replace(/\s+([,.;:!?])/g, '$1')
    } else {
      out[i] = ''
    }
  })
  idx.forEach((lineIdx, i) => {
    out[lineIdx] += i === idx.length - 1 || i % 2 ? '.' : ','
  })
  return out.join('\n')
}
