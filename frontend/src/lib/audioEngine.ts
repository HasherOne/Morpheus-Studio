import { faderToGain } from './gain'
import type { ChannelState } from './types'

interface EngineTrack {
  id: string
  buffer: AudioBuffer
  gain: GainNode
  panner: StereoPannerNode
  analyser: AnalyserNode
  source: AudioBufferSourceNode | null
  state: ChannelState
}

const METER_SIZE = 1024

/** Sample-accurate multitrack playback on the Web Audio graph:
 *  source -> fader gain -> stereo panner -> analyser -> master -> limiter -> out */
export class AudioEngine {
  ctx: AudioContext
  private master: GainNode
  private limiter: DynamicsCompressorNode
  private masterAnalyser: AnalyserNode
  private tracks = new Map<string, EngineTrack>()
  private startCtxTime = 0
  private startOffset = 0
  private scratch = new Float32Array(METER_SIZE)
  playing = false
  loop = false
  onEnded: (() => void) | null = null

  constructor() {
    this.ctx = new AudioContext({ latencyHint: 'interactive', sampleRate: 44100 })
    this.master = this.ctx.createGain()
    this.master.gain.value = faderToGain(0.8)
    this.limiter = this.ctx.createDynamicsCompressor()
    this.limiter.threshold.value = -0.5
    this.limiter.knee.value = 0
    this.limiter.ratio.value = 20
    this.limiter.attack.value = 0.002
    this.limiter.release.value = 0.08
    this.masterAnalyser = this.ctx.createAnalyser()
    this.masterAnalyser.fftSize = METER_SIZE
    this.master.connect(this.limiter).connect(this.masterAnalyser).connect(this.ctx.destination)
  }

  get duration(): number {
    let d = 0
    this.tracks.forEach((t) => (d = Math.max(d, t.buffer.duration)))
    return d
  }

  get position(): number {
    if (!this.playing) return this.startOffset
    return this.startOffset + (this.ctx.currentTime - this.startCtxTime)
  }

  async decode(url: string): Promise<AudioBuffer> {
    const res = await fetch(url)
    if (!res.ok) throw new Error(`Audio fetch failed: ${url}`)
    return this.ctx.decodeAudioData(await res.arrayBuffer())
  }

  addTrack(id: string, buffer: AudioBuffer, state: ChannelState): void {
    this.removeTrack(id)
    const gain = this.ctx.createGain()
    const panner = this.ctx.createStereoPanner()
    const analyser = this.ctx.createAnalyser()
    analyser.fftSize = METER_SIZE
    gain.connect(panner).connect(analyser).connect(this.master)
    const t: EngineTrack = { id, buffer, gain, panner, analyser, source: null, state }
    this.tracks.set(id, t)
    this.applyMix()
    if (this.playing) this.startSource(t, this.position)
  }

  removeTrack(id: string): void {
    const t = this.tracks.get(id)
    if (!t) return
    this.stopSource(t)
    t.analyser.disconnect()
    t.panner.disconnect()
    t.gain.disconnect()
    this.tracks.delete(id)
  }

  clear(): void {
    this.pause()
    Array.from(this.tracks.keys()).forEach((id) => this.removeTrack(id))
    this.startOffset = 0
  }

  setChannel(id: string, state: ChannelState): void {
    const t = this.tracks.get(id)
    if (!t) return
    t.state = state
    this.applyMix()
  }

  setMaster(v: number): void {
    this.master.gain.setTargetAtTime(faderToGain(v), this.ctx.currentTime, 0.01)
  }

  private applyMix(): void {
    const anySolo = Array.from(this.tracks.values()).some((t) => t.state.solo)
    const now = this.ctx.currentTime
    this.tracks.forEach((t) => {
      const audible = !t.state.mute && (!anySolo || t.state.solo)
      t.gain.gain.setTargetAtTime(audible ? faderToGain(t.state.volume) : 0, now, 0.01)
      t.panner.pan.setTargetAtTime(t.state.pan, now, 0.01)
    })
  }

  private startSource(t: EngineTrack, offset: number, when = 0): void {
    this.stopSource(t)
    if (offset >= t.buffer.duration) return
    const src = this.ctx.createBufferSource()
    src.buffer = t.buffer
    src.connect(t.gain)
    src.start(when || this.ctx.currentTime, Math.max(0, offset))
    t.source = src
  }

  private stopSource(t: EngineTrack): void {
    if (t.source) {
      try {
        t.source.stop()
      } catch {
        /* already stopped */
      }
      t.source.disconnect()
      t.source = null
    }
  }

  async play(): Promise<void> {
    if (this.playing || this.tracks.size === 0) return
    if (this.ctx.state !== 'running') await this.ctx.resume()
    if (this.startOffset >= this.duration - 0.01) this.startOffset = 0
    const when = this.ctx.currentTime + 0.03
    this.tracks.forEach((t) => this.startSource(t, this.startOffset, when))
    this.startCtxTime = when
    this.playing = true
  }

  pause(): void {
    if (!this.playing) return
    const pos = this.position
    this.tracks.forEach((t) => this.stopSource(t))
    this.playing = false
    this.startOffset = Math.min(Math.max(0, pos), this.duration)
  }

  stop(): void {
    this.pause()
    this.startOffset = 0
  }

  seek(time: number): void {
    const t = Math.min(Math.max(0, time), this.duration)
    const wasPlaying = this.playing
    if (wasPlaying) this.pause()
    this.startOffset = t
    if (wasPlaying) void this.play()
  }

  /** Called every animation frame by the transport clock. */
  tick(): void {
    if (this.playing && this.position >= this.duration) {
      if (this.loop) {
        this.pause()
        this.startOffset = 0
        void this.play()
      } else {
        this.pause()
        this.startOffset = this.duration
        this.onEnded?.()
      }
    }
  }

  private peakOf(a: AnalyserNode): number {
    a.getFloatTimeDomainData(this.scratch)
    let m = 0
    for (let i = 0; i < this.scratch.length; i++) {
      const v = Math.abs(this.scratch[i])
      if (v > m) m = v
    }
    return m
  }

  levels(): { tracks: Record<string, number>; master: number } {
    const tracks: Record<string, number> = {}
    this.tracks.forEach((t, id) => (tracks[id] = this.playing ? this.peakOf(t.analyser) : 0))
    return { tracks, master: this.playing ? this.peakOf(this.masterAnalyser) : 0 }
  }
}

export function computePeaks(buffer: AudioBuffer, perSecond = 120): Float32Array {
  const buckets = Math.max(1, Math.ceil(buffer.duration * perSecond))
  const chans = Array.from({ length: Math.min(2, buffer.numberOfChannels) }, (_, c) => buffer.getChannelData(c))
  const len = chans[0].length
  const size = Math.max(1, Math.floor(len / buckets))
  const out = new Float32Array(buckets * 2)
  for (let b = 0; b < buckets; b++) {
    let min = 0
    let max = 0
    const start = b * size
    const end = Math.min(len, start + size)
    for (let i = start; i < end; i++) {
      for (const ch of chans) {
        const v = ch[i]
        if (v > max) max = v
        else if (v < min) min = v
      }
    }
    out[b * 2] = max
    out[b * 2 + 1] = min
  }
  return out
}

export const engine = new AudioEngine()
