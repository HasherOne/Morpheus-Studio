import { create } from 'zustand'
import { api } from '../lib/api'
import { computePeaks, engine } from '../lib/audioEngine'
import type {
  Catalog,
  ChannelState,
  Job,
  LyricistStatus,
  LyricsSection,
  NodeEvent,
  NodeInfo,
  Project,
  ProjectSummary,
  Section,
  StyleSettings,
  SystemInfo,
  Telemetry,
  TrackInfo,
} from '../lib/types'

export type BottomTab = 'mixer' | 'lyrics' | 'nodes'
export type Engine = 'test_synth' | 'musicgen' | 'ace_step' | 'yue' | 'minimax'
export type Execution = 'local' | 'cloud'
export interface RunPodCreds { url: string; key: string }

interface Toast {
  id: number
  kind: 'info' | 'error' | 'success'
  text: string
}

interface StudioState {
  catalog: Catalog | null
  system: SystemInfo | null
  nodes: NodeInfo[]
  nodeHistory: NodeEvent[]
  telemetry: Telemetry | null
  vramHistory: number[]
  wsConnected: boolean

  projects: ProjectSummary[]
  project: Project | null
  settings: StyleSettings
  tracks: TrackInfo[]
  peaks: Record<string, Float32Array>
  loadingAudio: boolean
  master: number
  isPlaying: boolean
  loop: boolean
  pxPerSec: number

  engineChoice: Engine
  mode: 'beat' | 'full'
  separateStems: boolean
  qualityGate: boolean
  seedInput: string
  guidance: number
  vocalTemp: number
  vocalCot: 'auto' | 'full' | 'melody' | 'off'
  takes: number
  execution: Execution
  runpod: RunPodCreds
  activeJob: Job | null
  probeResult: Record<string, unknown> | null

  bottomTab: BottomTab
  toasts: Toast[]
  uiLang: 'it' | 'en' | 'fr'
  setUiLang: (l: 'it' | 'en' | 'fr') => void

  init: () => Promise<void>
  toast: (text: string, kind?: Toast['kind']) => void
  setBottomTab: (t: BottomTab) => void
  setPxPerSec: (v: number) => void

  setGenre: (g: StyleSettings['genre']) => void
  applySubstyle: (id: string) => void
  setSettings: (patch: Partial<StyleSettings>) => void
  setStructure: (s: Section[]) => void
  setEngineChoice: (e: Engine) => void
  setMode: (m: 'beat' | 'full') => void
  setSeparateStems: (v: boolean) => void
  setQualityGate: (v: boolean) => void
  setSeedInput: (v: string) => void
  setGuidance: (v: number) => void
  setVocalTemp: (v: number) => void
  setVocalCot: (v: 'auto' | 'full' | 'melody' | 'off') => void
  setTakes: (v: number) => void
  setExecution: (v: Execution) => void
  setRunpod: (patch: Partial<RunPodCreds>) => void

  openProject: (id: string) => Promise<void>
  newProject: (name?: string) => Promise<Project>
  renameProject: (name: string) => void
  deleteProject: (id: string) => Promise<void>
  generate: () => Promise<void>
  importFile: (file: File) => Promise<void>
  removeTrack: (id: string) => Promise<void>

  setChannel: (id: string, patch: Partial<ChannelState>) => void
  setMaster: (v: number) => void
  play: () => Promise<void>
  pause: () => void
  stop: () => void
  togglePlay: () => void
  seek: (t: number) => void
  toggleLoop: () => void
  exportMix: (fmt: 'wav' | 'mp3') => Promise<void>

  setLyrics: (sections: LyricsSection[]) => void
  lyricist: LyricistStatus | null
  lyricOpts: { model: string | null; theme: string; language: 'it' | 'en' | 'fr'; temperature: number; phonetic: boolean }
  writing: { job: string; targets: number[]; current: number | null; live: string } | null
  refreshLyricist: () => Promise<void>
  setLyricOpts: (patch: Partial<StudioState['lyricOpts']>) => void
  generateLyrics: (targets?: number[], complete?: boolean) => Promise<void>
  pullModel: (model: string) => Promise<void>
  fireProbe: (sizeGb: number) => Promise<void>
}

const debouncers = new Map<string, ReturnType<typeof setTimeout>>()
function debounce(key: string, fn: () => void, ms = 500) {
  clearTimeout(debouncers.get(key))
  debouncers.set(key, setTimeout(fn, ms))
}

let toastId = 0
let ws: WebSocket | null = null

const defaultSettings: StyleSettings = {
  genre: 'Trap',
  substyle: 'melodic_trap',
  bpm: 140,
  key: 'C Minor',
  structure: [],
  prompt: '',
}

export function lyricsFromStructure(structure: Section[], existing: LyricsSection[]): LyricsSection[] {
  return structure.map((s, i) => {
    const match = existing.find((e) => e.name === s.name) ?? existing[i]
    return { id: `${i}-${s.name}`, name: s.name, type: s.type, text: match?.text ?? '', flow: match?.flow ?? '' }
  })
}

export const useStudio = create<StudioState>((set, get) => {
  const persist = (patch: Parameters<typeof api.updateProject>[1], key = 'project') => {
    const p = get().project
    if (!p) return
    debounce(key, () => {
      api.updateProject(p.id, patch).catch((e) => get().toast(`Salvataggio fallito: ${e.message}`, 'error'))
    })
  }

  const loadTracks = async (tracks: TrackInfo[]) => {
    engine.clear()
    set({ tracks, peaks: {}, isPlaying: false, loadingAudio: true })
    try {
      const decoded = await Promise.all(tracks.map((t) => engine.decode(t.url)))
      const peaks: Record<string, Float32Array> = {}
      decoded.forEach((buf, i) => {
        engine.addTrack(tracks[i].id, buf, tracks[i].mixer)
        peaks[tracks[i].id] = computePeaks(buf)
      })
      set({ peaks })
    } catch (e) {
      get().toast(`Errore caricamento audio: ${(e as Error).message}`, 'error')
    } finally {
      set({ loadingAudio: false })
    }
  }

  const setProject = async (p: Project) => {
    const settings = { ...defaultSettings, ...p.settings }
    const lyrics = lyricsFromStructure(settings.structure, p.lyrics?.sections ?? [])
    set({ project: { ...p, lyrics: { sections: lyrics } }, settings })
    localStorage.setItem('morpheus:lastProject', p.id)
    await loadTracks(p.tracks)
  }

  const handleJob = async (job: Job) => {
    const current = get().activeJob
    if (!current || current.id !== job.id) return
    set({ activeJob: job })
    if (job.status === 'done') {
      if (job.kind === 'generate') {
        const { project } = job.result as { project: Project }
        await setProject(project)
        get().toast('Stems generati e caricati nella timeline', 'success')
      } else if (job.kind === 'lyrics') {
        const r = job.result as { sections: LyricsSection[]; tokens_per_s: number | null; model: string }
        const p = get().project
        if (p) set({ project: { ...p, lyrics: { sections: lyricsFromStructure(get().settings.structure, r.sections) } } })
        set({ writing: null })
        get().toast(`Testo scritto da ${r.model}${r.tokens_per_s ? ` · ${r.tokens_per_s} tok/s` : ''} · VRAM rilasciata`, 'success')
      } else if (job.kind === 'lyricist_pull') {
        get().toast('Modello scaricato', 'success')
        void get().refreshLyricist()
      } else if (job.kind === 'tensor_probe') {
        set({ probeResult: job.result as Record<string, unknown> })
        get().toast('Tensor Core Probe completato: VRAM rilasciata', 'success')
      }
      setTimeout(() => get().activeJob?.id === job.id && set({ activeJob: null }), 1200)
    } else if (job.status === 'error') {
      if (job.kind === 'lyrics') set({ writing: null })
      get().toast(job.error ?? 'Job fallito', 'error')
      setTimeout(() => get().activeJob?.id === job.id && set({ activeJob: null }), 2500)
    }
  }

  const refreshNodes = () =>
    api.nodes().then((n) => set({ nodes: n.nodes, nodeHistory: n.history })).catch(() => undefined)

  const connectWs = () => {
    const proto = location.protocol === 'https:' ? 'wss' : 'ws'
    ws = new WebSocket(`${proto}://${location.host}/ws`)
    ws.onopen = () => set({ wsConnected: true })
    ws.onclose = () => {
      set({ wsConnected: false })
      setTimeout(connectWs, 1500)
    }
    ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data)
      if (msg.type === 'telemetry') {
        const vram = msg.gpu ? msg.gpu.vram_percent : 0
        set((s) => ({ telemetry: msg, vramHistory: [...s.vramHistory.slice(-119), vram] }))
      } else if (msg.type === 'node') {
        set((s) => ({ nodeHistory: [msg as NodeEvent, ...s.nodeHistory].slice(0, 60) }))
        refreshNodes()
      } else if (msg.type === 'stage') {
        set((s) => (s.telemetry ? { telemetry: { ...s.telemetry, stage: msg.stage, active_node: msg.node } } : {}))
      } else if (msg.type === 'job') {
        void handleJob(msg.job as Job)
      } else if (msg.type === 'lyrics_stream' || msg.type === 'lyrics_section') {
        const w = get().writing
        if (!w || w.job !== msg.job) return
        if (msg.type === 'lyrics_stream') {
          set({ writing: { ...w, current: msg.section, live: msg.text } })
        } else {
          const p = get().project
          if (p) {
            const sections = p.lyrics.sections.map((s, i) => (i === msg.section ? { ...s, text: msg.text, flow: msg.flow } : s))
            set({ project: { ...p, lyrics: { sections } } })
          }
          set({ writing: { ...w, current: null, live: '' } })
        }
      } else if (msg.type === 'hello') {
        set({ nodes: msg.nodes.nodes })
      }
    }
  }

  const waitJob = (job: Job) => {
    set({ activeJob: job })
    // Polling fallback in case the socket drops mid-job.
    const poll = async () => {
      const cur = get().activeJob
      if (!cur || cur.id !== job.id || cur.status === 'done' || cur.status === 'error') return
      try {
        await handleJob(await api.job(job.id))
      } catch {
        /* ignore */
      }
      setTimeout(poll, 1500)
    }
    setTimeout(poll, 1500)
  }

  engine.onEnded = () => set({ isPlaying: false })

  return {
    catalog: null,
    system: null,
    nodes: [],
    nodeHistory: [],
    telemetry: null,
    vramHistory: [],
    wsConnected: false,
    projects: [],
    project: null,
    settings: defaultSettings,
    tracks: [],
    peaks: {},
    loadingAudio: false,
    master: 0.8,
    isPlaying: false,
    loop: false,
    pxPerSec: 0,
    engineChoice: 'test_synth',
    mode: 'full',
    separateStems: true,
    qualityGate: false,
    seedInput: '',
    guidance: 1.0,
    vocalTemp: 0.95,
    vocalCot: 'auto',
    takes: 1,
    execution: 'local',
    runpod: { url: '', key: '' },
    activeJob: null,
    probeResult: null,
    bottomTab: 'mixer',
    uiLang: ((): 'it' | 'en' | 'fr' => {
      const saved = localStorage.getItem('morpheus:uiLang')
      return saved === 'en' || saved === 'fr' ? saved : 'it'
    })(),
    setUiLang: (l) => {
      set({ uiLang: l })
      localStorage.setItem('morpheus:uiLang', l)
    },
    lyricist: null,
    lyricOpts: { model: null, theme: '', language: 'it', temperature: 0.75, phonetic: true },
    writing: null,
    toasts: [],

    init: async () => {
      connectWs()
      const [catalog, system, projects] = await Promise.all([api.catalog(), api.system(), api.projects()])
      set({ catalog, system, projects, settings: { ...defaultSettings, structure: catalog.default_structure } })
      get().applySubstyle('melodic_trap')
      await refreshNodes()
      try {
        const saved = JSON.parse(localStorage.getItem('morpheus:lyricOpts') ?? 'null')
        if (saved) set({ lyricOpts: { ...get().lyricOpts, ...saved } })
      } catch {
        /* ignore */
      }
      try {
        const savedRunpod = JSON.parse(localStorage.getItem('morpheus:runpod') ?? 'null')
        if (savedRunpod) set({ runpod: { ...get().runpod, ...savedRunpod } })
        const savedExec = localStorage.getItem('morpheus:execution')
        if (savedExec === 'local' || savedExec === 'cloud') set({ execution: savedExec })
      } catch {
        /* ignore */
      }
      void get().refreshLyricist()
      const last = localStorage.getItem('morpheus:lastProject')
      const target = projects.find((p) => p.id === last) ?? projects[0]
      if (target) {
        await get().openProject(target.id)
      } else {
        await get().newProject('Morpheus Session 01')
        get().toast('Benvenuto in Morpheus Studio: genero una sessione demo…')
        await get().generate()
      }
    },

    toast: (text, kind = 'info') => {
      const id = ++toastId
      set((s) => ({ toasts: [...s.toasts, { id, kind, text }] }))
      setTimeout(() => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })), kind === 'error' ? 6000 : 3500)
    },
    setBottomTab: (bottomTab) => set({ bottomTab }),
    setPxPerSec: (pxPerSec) => set({ pxPerSec }),

    setGenre: (genre) => {
      get().setSettings({ genre })
      const subs = get().catalog?.substyles ?? []
      const current = subs.find((s) => s.id === get().settings.substyle)
      if (!current?.genres.includes(genre)) {
        const first = subs.find((s) => s.genres.includes(genre))
        if (first) get().applySubstyle(first.id)
      }
    },
    applySubstyle: (id) => {
      const sub = get().catalog?.substyles.find((s) => s.id === id)
      if (!sub) return
      get().setSettings({ substyle: id, bpm: sub.bpm, key: sub.key, prompt: sub.prompt })
    },
    setSettings: (patch) => {
      const settings = { ...get().settings, ...patch }
      set({ settings })
      const p = get().project
      if (p && patch.structure) {
        const sections = lyricsFromStructure(settings.structure, p.lyrics.sections)
        set({ project: { ...p, lyrics: { sections } } })
      }
      persist({ settings }, 'settings')
    },
    setStructure: (structure) => get().setSettings({ structure }),
    setEngineChoice: (engineChoice) => set({ engineChoice }),
    setMode: (mode) => set({ mode }),
    setSeparateStems: (separateStems) => set({ separateStems }),
    setQualityGate: (qualityGate: boolean) => set({ qualityGate }),
    setSeedInput: (seedInput: string) => set({ seedInput }),
    setGuidance: (guidance: number) => set({ guidance }),
    setVocalTemp: (vocalTemp: number) => set({ vocalTemp }),
    setVocalCot: (vocalCot: 'auto' | 'full' | 'melody' | 'off') => set({ vocalCot }),
    setTakes: (takes: number) => set({ takes }),
    setExecution: (execution: Execution) => {
      set({ execution })
      localStorage.setItem('morpheus:execution', execution)
    },
    setRunpod: (patch) => {
      const runpod = { ...get().runpod, ...patch }
      set({ runpod })
      localStorage.setItem('morpheus:runpod', JSON.stringify(runpod))
    },

    openProject: async (id) => {
      const p = await api.project(id)
      await setProject(p)
    },
    newProject: async (name) => {
      const n = name ?? `Morpheus Session ${String(get().projects.length + 1).padStart(2, '0')}`
      const p = await api.createProject(n, get().settings)
      set({ projects: await api.projects() })
      await setProject(p)
      return p
    },
    renameProject: (name) => {
      const p = get().project
      if (!p) return
      set({ project: { ...p, name }, projects: get().projects.map((x) => (x.id === p.id ? { ...x, name } : x)) })
      persist({ name }, 'name')
    },
    deleteProject: async (id) => {
      await api.deleteProject(id)
      const projects = await api.projects()
      set({ projects })
      if (get().project?.id === id) {
        engine.clear()
        set({ project: null, tracks: [], peaks: {} })
        if (projects[0]) await get().openProject(projects[0].id)
        else await get().newProject()
      }
    },
    generate: async () => {
      if (get().activeJob) return
      let p = get().project
      if (!p) p = await get().newProject()
      try {
        get().pause()
        const { engineChoice, mode, separateStems, qualityGate, seedInput, settings, lyricOpts, execution, runpod, guidance, vocalTemp, vocalCot, takes } = get()
        const vocal = mode === 'full' && engineChoice !== 'test_synth'
        const sections = get().project?.lyrics.sections ?? []
        const job = await api.generate(p.id, {
          engine: engineChoice,
          mode,
          separate_stems: separateStems,
          quality_gate: qualityGate,
          seed: seedInput.trim() ? Number(seedInput) : undefined,
          settings,
          execution,
          ...(engineChoice === 'yue' && guidance > 1 && { guidance }),
          ...(engineChoice === 'yue' && vocalTemp !== 0.95 && { vocal_temperature: vocalTemp }),
          ...(engineChoice === 'yue' && vocalCot !== 'auto' && { vocal_cot: vocalCot }),
          ...(vocal && takes > 1 && { takes }),
          ...(execution === 'cloud' && {
            runpod_endpoint_url: runpod.url.trim(),
            runpod_api_key: runpod.key.trim(),
          }),
          ...(vocal && {
            lyrics: sections.map(({ name, type, text, flow }) => ({ name, type, text, flow: flow ?? '' })),
            language: lyricOpts.language,
            phonetic_ai: lyricOpts.language === 'it' && lyricOpts.phonetic,
            lyricist_model: lyricOpts.model,
          }),
        })
        waitJob(job)
      } catch (e) {
        get().toast((e as Error).message, 'error')
      }
    },
    importFile: async (file) => {
      const p = get().project
      if (!p) return
      try {
        const { project } = await api.importTrack(p.id, file)
        get().pause()
        await setProject(project)
        get().toast(`Traccia importata: ${file.name}`, 'success')
      } catch (e) {
        get().toast((e as Error).message, 'error')
      }
    },
    removeTrack: async (id) => {
      const p = get().project
      if (!p) return
      const project = await api.deleteTrack(p.id, id)
      engine.removeTrack(id)
      set({ project: { ...project, lyrics: p.lyrics }, tracks: get().tracks.filter((t) => t.id !== id) })
    },

    setChannel: (id, patch) => {
      const tracks = get().tracks.map((t) => (t.id === id ? { ...t, mixer: { ...t.mixer, ...patch } } : t))
      set({ tracks })
      const t = tracks.find((x) => x.id === id)
      if (t) engine.setChannel(id, t.mixer)
      persist({ mixer: Object.fromEntries(tracks.map((x) => [x.id, x.mixer])) }, 'mixer')
    },
    setMaster: (master) => {
      engine.setMaster(master)
      set({ master })
    },
    play: async () => {
      await engine.play()
      set({ isPlaying: engine.playing })
    },
    pause: () => {
      engine.pause()
      set({ isPlaying: false })
    },
    stop: () => {
      engine.stop()
      set({ isPlaying: false })
    },
    togglePlay: () => (get().isPlaying ? get().pause() : void get().play()),
    seek: (t) => engine.seek(t),
    toggleLoop: () => {
      engine.loop = !engine.loop
      set({ loop: engine.loop })
    },
    exportMix: async (fmt) => {
      const p = get().project
      if (!p || !get().tracks.length) return
      get().toast(`Rendering mixdown ${fmt === 'wav' ? 'WAV 24-bit' : 'MP3 320 kbps'}…`)
      try {
        const { blob, name } = await api.exportMix(p.id, {
          format: fmt,
          bitrate: 320,
          master: get().master,
          mixer: Object.fromEntries(get().tracks.map((t) => [t.id, t.mixer])),
        })
        const url = URL.createObjectURL(blob)
        const a = document.createElement('a')
        a.href = url
        a.download = name
        a.click()
        setTimeout(() => URL.revokeObjectURL(url), 5000)
        get().toast(`Export completato: ${name}`, 'success')
      } catch (e) {
        get().toast(`Export fallito: ${(e as Error).message}`, 'error')
      }
    },

    setLyrics: (sections) => {
      const p = get().project
      if (!p) return
      set({ project: { ...p, lyrics: { sections } } })
      persist({ lyrics: { sections } }, 'lyrics')
    },
    refreshLyricist: async () => {
      try {
        const lyricist = await api.lyricistStatus()
        set({ lyricist })
        if (!get().lyricOpts.model) set({ lyricOpts: { ...get().lyricOpts, model: lyricist.model } })
      } catch {
        set({ lyricist: null })
      }
    },
    setLyricOpts: (patch) => {
      const lyricOpts = { ...get().lyricOpts, ...patch }
      if (patch.language && patch.phonetic === undefined) lyricOpts.phonetic = patch.language === 'it'
      set({ lyricOpts })
      localStorage.setItem('morpheus:lyricOpts', JSON.stringify(lyricOpts))
    },
    generateLyrics: async (targets, complete = false) => {
      const p = get().project
      if (!p || get().activeJob) return
      const { settings, lyricOpts } = get()
      const sections = lyricsFromStructure(settings.structure, p.lyrics.sections)
      try {
        const job = await api.generateLyrics(p.id, {
          settings,
          sections: sections.map(({ name, type, text, flow }) => ({ name, type, text, flow })),
          targets: targets ?? null,
          complete,
          theme: lyricOpts.theme,
          language: lyricOpts.language,
          model: lyricOpts.model,
          temperature: lyricOpts.temperature,
        })
        set({ writing: { job: job.id, targets: targets ?? sections.map((_, i) => i), current: null, live: '' } })
        waitJob(job)
      } catch (e) {
        get().toast((e as Error).message, 'error')
        void get().refreshLyricist()
      }
    },
    pullModel: async (model) => {
      if (get().activeJob) return
      try {
        waitJob(await api.pullModel(model))
        get().toast(`Download di ${model} avviato…`)
      } catch (e) {
        get().toast((e as Error).message, 'error')
      }
    },
    fireProbe: async (sizeGb) => {
      if (get().activeJob) return
      try {
        waitJob(await api.fireProbe(sizeGb))
      } catch (e) {
        get().toast((e as Error).message, 'error')
      }
    },
  }
})
