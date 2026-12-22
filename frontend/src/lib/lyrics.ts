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

/** Word sets shared with the backend breath rules (prompts._WEAK_END/_PREPS/_BREATH_START). */
const WEAK_END: Record<string, Set<string>> = {
  it: new Set('a di da in con su per tra fra e ed o ma se che il lo la i gli le un una del della nel nella sul non più come quando dove mi ti si ci vi ne li'.split(' ')),
  en: new Set('a an the to of in on at for with by from and or but as if than that this these those my your his her our their its me you him us them be is are was were do does did have has had will would can could shall should may might must not no so just like i we he she it they'.split(' ')),
  fr: new Set('le la les un une des de du à au aux en dans sur sous pour par avec sans et ou mais que qui quoi dont où comme si ne pas plus je tu il elle nous vous ils elles me te se ce ces son sa ses mon ma mes ton ta tes leur leurs ni chez vers entre y là'.split(' ')),
}
const PREPS: Record<string, Set<string>> = {
  it: new Set('di a da in con su per tra fra del dello della dei nel nello nella sul sullo sulla al allo alla dal dallo dalla col coi'.split(' ')),
  en: new Set('of to in on at for with by from into onto upon about against between through during before after under over without within toward towards behind beneath beside besides beyond near across around along among'.split(' ')),
  fr: new Set('de du des à au aux en dans sur sous pour par avec sans chez entre vers avant après contre pendant depuis jusque selon malgré hormis sauf'.split(' ')),
}
const BREATH_START: Record<string, Set<string>> = {
  it: new Set('e ed o ma che se né come quando dove mentre insieme però poi dopo senza dentro fuori sotto sopra dietro contro verso fino anche pure ancora sempre mai già non qui là quasi'.split(' ')),
  en: new Set('and or but so yet that if when where while though although because unless until as like than then now still even never always again inside outside under over behind beyond without within toward through across once almost nearly'.split(' ')),
  fr: new Set('et ou mais que qui si ni quand où comme donc car alors encore déjà jamais toujours même aussi sans sous sur dans entre vers contre après avant presque plus puis tandis lorsque puisque parce'.split(' ')),
}
const pick = (t: Record<string, Set<string>>, lang: string) => t[lang] ?? t.it

/** Micro-suspense comma before the landing tail (4-8 syllables) in Italian bars over ~11
    syllables that don't already carry one — the singer's breath before the rhyme lands.
    Same rule the engines apply server-side; a comma written by hand always wins. */
export function internalBreath(bar: string, lang = 'it'): string {
  const words = bar.split(' ')
  if (words.length < 4 || bar.includes(',') || countSyllables(bar) <= 11) return bar
  const total = countSyllables(bar)
  let acc = 0, cut = 0, best = 1e9
  for (let i = 1; i < words.length; i++) {
    acc += countSyllables(words[i - 1])
    const tail = total - acc
    let score = tail >= 4 && tail <= 8 ? 0 : Math.min(Math.abs(tail - 4), Math.abs(tail - 8))
    if (pick(WEAK_END, lang).has(words[i - 1].replace(/,$/, '').toLowerCase())) score += 5
    if (pick(BREATH_START, lang).has(words[i].toLowerCase())) score -= 2
    if (pick(PREPS, lang).has(words[i].toLowerCase())) score += 3
    if (acc < 3 || tail < 3) score += 4
    if (score <= best) { cut = i; best = score }
  }
  if (!cut) return bar
  return words.slice(0, cut).join(' ').replace(/,$/, '') + ', ' + words.slice(cut).join(' ')
}

/** "Pulisci per Voce": drop ad-libs and mark the AABB phrasing — the first bar of every
    couplet ends with a comma (suspension), the rhyming second with a full stop (closure).
    Long Italian bars also get the internal breath comma. Bars are never split; blank
    lines are kept. Same rule the engines apply server-side. */
export function cleanForVoice(text: string, lang: string = 'it'): string {
  const out = text.split('\n')
  const idx: number[] = []
  const tails = new Map<number, string>()
  out.forEach((line, i) => {
    if (!line.trim()) {
      out[i] = ''
      return
    }
    const r = line.trim()
    tails.set(i, r.endsWith('...') ? '...' : ('.!?,'.includes(r.slice(-1)) ? r.slice(-1) : ''))
    const bar = line.replace(ADLIB_RE, ' ').replace(/\s*[!?]{2,}/g, '.').replace(/\s+/g, ' ').replace(/[\s,.;:!?…-]+$/, '').trim()
    if (bar) {
      idx.push(i)
      out[i] = internalBreath(bar, lang).replace(/\s+([,.;:!?])/g, '$1')
    } else {
      out[i] = ''
    }
  })
  idx.forEach((lineIdx, i) => {
    const tail = tails.get(lineIdx) ?? ''
    out[lineIdx] += tail || (i === idx.length - 1 || i % 2 ? '.' : ',')
  })
  return out.join('\n')
}
