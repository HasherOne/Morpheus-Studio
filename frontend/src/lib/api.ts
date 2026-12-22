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
  StyleSettings,
  SystemInfo,
} from './types'

async function req<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(path, {
    ...init,
    headers: init?.body instanceof FormData ? init?.headers : { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!res.ok) {
    let detail = res.statusText
    try {
      const body = await res.json()
      detail = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch {
      /* ignore */
    }
    throw new Error(detail)
  }
  return res.json() as Promise<T>
}

const json = (body: unknown) => JSON.stringify(body)

export const api = {
  catalog: () => req<Catalog>('/api/catalog'),
  system: () => req<SystemInfo>('/api/system'),
  nodes: () => req<{ active: string | null; stage: string | null; nodes: NodeInfo[]; history: NodeEvent[] }>('/api/nodes'),
  fireProbe: (size_gb: number) => req<Job>('/api/nodes/tensor_probe/fire', { method: 'POST', body: json({ size_gb }) }),
  job: (id: string) => req<Job>(`/api/jobs/${id}`),
  lyricistStatus: () => req<LyricistStatus>('/api/lyricist/status'),
  pullModel: (model: string) => req<Job>('/api/lyricist/pull', { method: 'POST', body: json({ model }) }),
  generateLyrics: (
    id: string,
    body: {
      settings: StyleSettings
      sections: Pick<LyricsSection, 'name' | 'type' | 'text' | 'flow'>[]
      targets: number[] | null
      complete?: boolean
      theme: string
      language: 'it' | 'en' | 'fr'
      model: string | null
      temperature: number
    },
  ) => req<Job>(`/api/projects/${id}/lyrics/generate`, { method: 'POST', body: json(body) }),
  projects: () => req<ProjectSummary[]>('/api/projects'),
  project: (id: string) => req<Project>(`/api/projects/${id}`),
  createProject: (name: string, settings: StyleSettings) =>
    req<Project>('/api/projects', { method: 'POST', body: json({ name, settings }) }),
  updateProject: (id: string, patch: Partial<{ name: string; settings: StyleSettings; lyrics: Project['lyrics']; mixer: Record<string, ChannelState> }>) =>
    req<Project>(`/api/projects/${id}`, { method: 'PUT', body: json(patch) }),
  deleteProject: (id: string) => req<{ ok: boolean }>(`/api/projects/${id}`, { method: 'DELETE' }),
  generate: (
    id: string,
    body: {
      engine: string
      mode: 'beat' | 'full'
      separate_stems: boolean
      settings: StyleSettings
      seed?: number
      lyrics?: { name: string; type: string; text: string; flow?: string }[]
      language?: 'it' | 'en' | 'fr'
      phonetic_ai?: boolean
      quality_gate?: boolean
      guidance?: number
      vocal_temperature?: number
      vocal_cot?: 'full' | 'melody' | 'off'
      takes?: number
      lyricist_model?: string | null
      execution?: 'local' | 'cloud'
      runpod_endpoint_url?: string
      runpod_api_key?: string
    },
  ) =>
    req<Job>(`/api/projects/${id}/generate`, { method: 'POST', body: json(body) }),
  importTrack: (id: string, file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return req<{ project: Project }>(`/api/projects/${id}/tracks`, { method: 'POST', body: fd })
  },
  deleteTrack: (id: string, tid: string) => req<Project>(`/api/projects/${id}/tracks/${tid}`, { method: 'DELETE' }),
  exportMix: async (id: string, body: { format: 'wav' | 'mp3'; bitrate: number; master: number; mixer: Record<string, ChannelState> }) => {
    const res = await fetch(`/api/projects/${id}/export`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: json(body) })
    if (!res.ok) throw new Error((await res.json().catch(() => ({ detail: res.statusText }))).detail)
    const cd = res.headers.get('Content-Disposition') ?? ''
    const name = /filename="([^"]+)"/.exec(cd)?.[1] ?? `morpheus_mix.${body.format}`
    return { blob: await res.blob(), name }
  },
}
