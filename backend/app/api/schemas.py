from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class SectionModel(BaseModel):
    name: str
    type: Literal["intro", "verse", "chorus", "bridge", "outro"] = "verse"
    bars: int = Field(4, ge=1, le=64)


class StyleSettings(BaseModel):
    genre: Literal["Rap", "Trap", "Hip-Hop"] = "Trap"
    substyle: str = "melodic_trap"
    bpm: int = Field(140, ge=60, le=180)
    key: str = "C Minor"
    structure: list[SectionModel] = Field(default_factory=list)
    prompt: str = ""


class ProjectCreate(BaseModel):
    name: str = "Untitled Session"
    settings: StyleSettings = Field(default_factory=StyleSettings)


class ProjectUpdate(BaseModel):
    name: str | None = None
    settings: StyleSettings | None = None
    lyrics: dict | None = None
    mixer: dict[str, dict] | None = None


class GenerateRequest(BaseModel):
    engine: Literal["test_synth", "musicgen", "ace_step", "yue", "minimax"] = "test_synth"
    mode: Literal["beat", "full"] = "full"
    separate_stems: bool = True
    seed: int | None = None
    settings: StyleSettings | None = None
    # current AI Lyricist editor content, sung by ACE-Step / YuE in "full" mode
    lyrics: list[LyricsSectionIn] | None = None
    language: Literal["it", "en", "fr"] | None = None
    # "Fonetica Pro": let the Ollama model accent the Italian lyrics before the vocal engine
    phonetic_ai: bool = False
    # "Controllo Qualità Voce": faster-whisper checks every sung block
    quality_gate: bool = False
    # YuE2 classifier-free guidance (semantic stage): >1 anchors the model to the
    # lyrics/style instead of improvising (slower). None = engine default.
    guidance: float | None = Field(None, ge=1.0, le=3.0)
    # YuE2 semantic sampling temperature: lower = more faithful, less improvised.
    vocal_temperature: float | None = Field(None, ge=0.5, le=1.2)
    # YuE2 chain-of-thought plan: "full" plans melody+lyrics, "melody" only the
    # melodic structure, "off" skips planning (None = engine default).
    vocal_cot: Literal["full", "melody", "off"] | None = None
    # Best-of-N: generate N vocal takes (seeds, seed+1, ...) and whisper-rerank them.
    takes: int = Field(1, ge=1, le=5)
    lyricist_model: str | None = Field(None, max_length=120)
    # "Cloud (RunPod)": generation on a remote serverless endpoint at full precision;
    # credentials from the request, RUNPOD_ENDPOINT_URL/RUNPOD_API_KEY env as fallback
    execution: Literal["local", "cloud"] = "local"
    runpod_endpoint_url: str | None = Field(None, max_length=300)
    runpod_api_key: str | None = Field(None, max_length=300)


class ChannelState(BaseModel):
    volume: float = Field(0.8, ge=0, le=1.25)
    pan: float = Field(0.0, ge=-1, le=1)
    mute: bool = False
    solo: bool = False


class ExportRequest(BaseModel):
    format: Literal["wav", "mp3"] = "wav"
    bitrate: int = Field(320, ge=128, le=320)
    master: float = Field(0.8, ge=0, le=1.25)
    mixer: dict[str, ChannelState] = Field(default_factory=dict)


class ProbeRequest(BaseModel):
    size_gb: float = Field(4.0, ge=0.25, le=12.0)


class LyricsSectionIn(BaseModel):
    name: str
    type: Literal["intro", "verse", "chorus", "bridge", "outro"] = "verse"
    text: str = ""
    flow: str = ""


class LyricsRequest(BaseModel):
    settings: StyleSettings
    sections: list[LyricsSectionIn]
    targets: list[int] | None = None  # section indices to (re)write; None = all
    complete: bool = False  # "Completa": keep the written bars, add only the missing ones
    theme: str = Field("", max_length=400)
    language: Literal["it", "en", "fr"] = "it"
    model: str | None = None
    temperature: float = Field(0.75, ge=0.1, le=1.5)


class PullRequest(BaseModel):
    model: str = Field(..., min_length=1, max_length=120)


GenerateRequest.model_rebuild()
ProjectUpdate.model_rebuild()
