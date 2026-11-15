export type Genre = 'Rap' | 'Trap' | 'Hip-Hop'
export type SectionType = 'intro' | 'verse' | 'chorus' | 'bridge' | 'outro'

export interface Section {
  name: string
  type: SectionType
  bars: number
}

export interface Substyle {
  id: string
  label: string
  genres: Genre[]
  bpm: number
  key: string
  swing: number
  color: string
  prompt: string
  flow: string
  adlibs: string[]
  syllables: [number, number]
  lead: string
  bass: string
  drums: string
}

export interface Catalog {
  genres: Genre[]
  substyles: Substyle[]
  key_roots: string[]
  scales: string[]
  bpm_range: [number, number]
  default_structure: Section[]
  section_types: SectionType[]
}

export interface StyleSettings {
  genre: Genre
  substyle: string
  bpm: number
  key: string
  structure: Section[]
  prompt: string
}

export interface ChannelState {
  volume: number
  pan: number
  mute: boolean
  solo: boolean
}

export interface TrackInfo {
  id: string
  stem: string
  name: string
  color: string
  file: string
  url: string
  duration: number
  source: string
  mixer: ChannelState
}

export interface LyricsSection {
  id: string
  name: string
  type: SectionType
  text: string
  flow?: string
}

export interface Project {
  id: string
  name: string
  created: number
  updated: number
  settings: StyleSettings
  lyrics: { sections: LyricsSection[] }
  tracks: TrackInfo[]
  renders: {
    take: string
    engine: string
    mode: string
    seed: number
    planned_seconds?: number
    vocals_from_lyricist?: boolean
    peak_vram_gb?: Record<string, number | null>
  }[]
}

export interface ProjectSummary {
  id: string
  name: string
  created: number
  updated: number
  settings: StyleSettings
}

export type NodeStateName = 'dormant' | 'loading' | 'active' | 'releasing' | 'error'

export interface NodeInfo {
  name: string
  label: string
  description: string
  model_id: string
  precision: string
  est_vram_gb: number
  device_preference: string
  step: number
  tags: string[]
  available: boolean
  availability_reason: string | null
  runtime: {
    state: NodeStateName
    activations: number
    last_load_s: number | null
    last_compute_s: number | null
    last_release_s: number | null
    last_peak_vram_gb: number | null
    last_error: string | null
    device: string | null
  }
}

export interface NodeEvent {
  type: 'node'
  node: string
  label: string
  state: NodeStateName
  stage: string | null
  ts: number
  device?: string
  precision?: string
  load_s?: number
  release_s?: number
  peak_vram_gb?: number | null
  free_vram_gb?: number | null
  error?: string
}

export interface Telemetry {
  ts: number
  cpu_percent: number
  ram_used_gb: number
  ram_total_gb: number
  ram_percent: number
  process_rss_gb: number
  gpu: null | {
    vram_used_gb: number
    vram_total_gb: number
    vram_percent: number
    util_percent: number
    temp_c?: number
    power_w?: number
  }
  torch_allocated_gb?: number
  torch_reserved_gb?: number
  active_node: string | null
  stage: string | null
}

export interface SystemInfo {
  platform: string
  python: string
  cpu_cores: number
  ram_total_gb: number
  gpu: null | { name: string; vram_total_gb: number; driver?: string }
  torch: {
    torch: string | null
    cuda: boolean
    cuda_version?: string
    device?: string
    compute_capability?: string
    fp8_capable?: boolean
    bf16_capable?: boolean
  }
}

export interface Job {
  id: string
  kind: string
  status: 'queued' | 'running' | 'done' | 'error'
  progress: number
  message: string
  result: unknown
  error: string | null
}

export interface OllamaModel {
  name: string
  size_gb: number
  family: string | null
  params: string | null
  quant: string | null
}

export interface LyricistStatus {
  ollama: boolean
  version: string | null
  host: string
  model: string
  default_model: string
  models: OllamaModel[]
  loaded: { name: string; vram_gb: number }[]
  available: boolean
  reason: string | null
}
