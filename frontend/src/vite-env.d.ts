/// <reference types="vite/client" />

import type { DetailedHTMLProps, HTMLAttributes } from 'react'

export interface AuraClashRuntime {
  version: string
  theme: 'paper' | 'dark'
  motion: 'smooth' | 'twos'
  element: 'arcane' | 'thunder' | 'solar'
  muted: boolean
  fieldOn: boolean
  setTheme: (mode: 'paper' | 'dark' | boolean) => void
  setMotion: (mode: 'smooth' | 'twos' | boolean) => void
  setElement: (key: 'arcane' | 'thunder' | 'solar', opts?: { wave?: boolean }) => string
  field: (on?: boolean) => boolean
  sounds: (url: string) => void
  on: (fn: (state: { dark: boolean; stepped: boolean; el: string }) => void) => () => void
}

export interface AuraSliderElement extends HTMLElement {
  value: number
  set: (n: number) => void
}

export interface AuraButtonElement extends HTMLElement {
  disabled: boolean
  fire: (power?: number) => void
}

export interface AuraMeterElement extends HTMLElement {
  value: number
  level: number
  set: (fraction: number) => void
  replay: () => void
}

export interface AuraInputElement extends HTMLElement {
  value: string
  focus: () => void
  type: (text: string, opts?: { finish?: boolean }) => void
}

export interface AuraTabsElement extends HTMLElement {
  selected: number
  select: (i: number) => void
}

export interface AuraToggleElement extends HTMLElement {
  checked: boolean
  set: (on: boolean) => void
}

export interface AuraRadioElement extends HTMLElement {
  value: string | null
  pick: (name: 'Flame' | 'Volt' | 'Gale') => void
}

export interface AuraHoldElement extends HTMLElement {
  progress: number
  state: string
  reset: () => void
}

export interface AuraToastElement extends HTMLElement {
  open: boolean
  arrive: (text?: string) => void
  dismiss: () => void
}

export interface AuraCopyElement extends HTMLElement {
  text: string
  reset: () => void
}

declare global {
  interface Window {
    AuraClash?: AuraClashRuntime
  }
}

type AuraBaseProps<T extends HTMLElement> = DetailedHTMLProps<HTMLAttributes<T>, T>

declare module 'react' {
  namespace JSX {
    interface IntrinsicElements {
      'aura-slider': AuraBaseProps<AuraSliderElement> & { value?: string | number; label?: string; demo?: boolean; status?: boolean }
      'aura-button': AuraBaseProps<AuraButtonElement> & { label?: string; disabled?: boolean; demo?: boolean; status?: boolean }
      'aura-meter': AuraBaseProps<AuraMeterElement> & { value?: string | number; label?: string; demo?: boolean; status?: boolean }
      'aura-input': AuraBaseProps<AuraInputElement> & { value?: string; placeholder?: string; label?: string; demo?: boolean; status?: boolean }
      'aura-tabs': AuraBaseProps<AuraTabsElement> & { tabs?: string; panels?: string; demo?: boolean; status?: boolean }
      'aura-toggle': AuraBaseProps<AuraToggleElement> & { label?: string; checked?: boolean; demo?: boolean; status?: boolean }
      'aura-radio': AuraBaseProps<AuraRadioElement> & { value?: string; label?: string; demo?: boolean; status?: boolean }
      'aura-hold': AuraBaseProps<AuraHoldElement> & { label?: string; demo?: boolean; status?: boolean }
      'aura-toast': AuraBaseProps<AuraToastElement> & { heading?: string; message?: string; demo?: boolean; status?: boolean }
      'aura-copy': AuraBaseProps<AuraCopyElement> & { text?: string; demo?: boolean; status?: boolean }
      'aura-checkbox': AuraBaseProps<HTMLElement> & { items?: string; demo?: boolean; status?: boolean }
      'aura-dropzone': AuraBaseProps<HTMLElement> & { label?: string; accept?: string; demo?: boolean; status?: boolean }
    }
  }
}
