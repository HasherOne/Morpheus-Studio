import type { SectionType } from './types'

export const SECTION_COLORS: Record<SectionType, string> = {
  intro: '#64748b',
  verse: '#7c3aed',
  chorus: '#06b6d4',
  bridge: '#d946ef',
  outro: '#475569',
}

export const SECTION_LABEL: Record<SectionType, string> = {
  intro: 'Intro',
  verse: 'Strofa',
  chorus: 'Ritornello',
  bridge: 'Bridge',
  outro: 'Outro',
}
