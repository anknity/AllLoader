/**
 * React 19 wrapper components for Aura Clash UI Custom Elements (<aura-*>)
 * Strips showcase-only chrome (.cell-head, .line, *-chips), compacts stage padding while
 * preserving exact WebGL2 hitboxes/coordinates, and syncs properties safely after mount.
 */
import React, { useEffect, useLayoutEffect, useRef } from 'react'
import type {
  AuraButtonElement,
  AuraCopyElement,
  AuraHoldElement,
  AuraInputElement,
  AuraMeterElement,
  AuraRadioElement,
  AuraSliderElement,
  AuraTabsElement,
  AuraToastElement,
  AuraToggleElement,
} from '../vite-env'

const SHARED_SHADOW_RESET = `
:host { display: block; overflow: visible !important; }
.ac-body .cell { min-height: 0 !important; padding: 0 !important; }
.ac-body .cell-head,
.ac-body .line,
.ac-body [class$="-chips"] { display: none !important; }
`

function injectShadowCss(el: HTMLElement | null, cssText: string) {
  if (!el) return
  const apply = () => {
    const root = el.shadowRoot
    if (!root || root.querySelector('[data-aura-custom]')) return
    const style = document.createElement('style')
    style.setAttribute('data-aura-custom', '1')
    style.textContent = SHARED_SHADOW_RESET + '\n' + cssText
    root.appendChild(style)
  }
  apply()
  if (!el.shadowRoot) {
    customElements.whenDefined(el.tagName.toLowerCase()).then(apply).catch(() => {})
  }
}

interface AuraSliderProps {
  value: number
  label?: string
  onInput?: (value: number) => void
  onChange?: (value: number) => void
  className?: string
}

export const AuraSlider: React.FC<AuraSliderProps> = ({
  value,
  label = 'Balance',
  onInput,
  onChange,
  className = '',
}) => {
  const ref = useRef<AuraSliderElement | null>(null)
  const lastExternal = useRef<number>(-1)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    injectShadowCss(
      el,
      `.ac-body .stage { min-height: 196px !important; }
       .clash-wrap { width: 100% !important; max-width: 100% !important; }`
    )

    const handleInput = (e: Event) => {
      const target = e.target as any
      const val = typeof (e as CustomEvent).detail === 'number'
        ? (e as CustomEvent).detail
        : Number(target?.value ?? el.value)
      if (!Number.isNaN(val)) {
        lastExternal.current = val
        onInput?.(val)
      }
    }

    const handleChange = (e: Event) => {
      const val = typeof (e as CustomEvent).detail === 'number'
        ? (e as CustomEvent).detail
        : Number(el.value)
      if (!Number.isNaN(val)) {
        lastExternal.current = val
        onChange?.(val)
      }
    }

    el.addEventListener('input', handleInput)
    el.addEventListener('change', handleChange)
    return () => {
      el.removeEventListener('input', handleInput)
      el.removeEventListener('change', handleChange)
    }
  }, [onInput, onChange])

  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    el.setAttribute('value', String(value))
    if (typeof el.set !== 'function') return
    if (Math.abs(lastExternal.current - value) >= 1) {
      lastExternal.current = value
      el.set(value)
    }
  }, [value])

  return (
    <aura-slider
      ref={ref}
      label={label}
      className={`block w-full overflow-visible -mt-3 mb-1 ${className}`}
    />
  )
}

interface AuraButtonProps {
  label: string
  disabled?: boolean
  onClick?: () => void
  apiRef?: React.MutableRefObject<AuraButtonElement | null>
  compactHeight?: number
  fontSizePx?: number
  className?: string
}

export const AuraButton: React.FC<AuraButtonProps> = ({
  label,
  disabled = false,
  onClick,
  apiRef,
  compactHeight = 56,
  fontSizePx = 14,
  className = '',
}) => {
  const ref = useRef<AuraButtonElement | null>(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    if (apiRef) apiRef.current = el
    injectShadowCss(
      el,
      `.ac-body .stage { min-height: ${compactHeight}px !important; }
       .unleash { width: 100%; font-size: ${fontSizePx}px !important; padding: 11px 18px !important; border-radius: 14px !important; }`
    )

    const handleClick = () => {
      if (!disabled) onClick?.()
    }
    el.addEventListener('click', handleClick)
    return () => el.removeEventListener('click', handleClick)
  }, [disabled, onClick, apiRef, compactHeight, fontSizePx])

  useEffect(() => {
    const el = ref.current
    if (!el) return
    el.disabled = disabled
    const btn = el.shadowRoot?.querySelector('.unleash')
    if (btn) btn.textContent = label
  }, [label, disabled])

  return (
    <aura-button
      ref={ref}
      label={label}
      disabled={disabled || undefined}
      className={`block w-full overflow-visible ${className}`}
    />
  )
}

interface AuraInputProps {
  value: string
  placeholder?: string
  label?: string
  onChange: (val: string) => void
  onSubmit?: (val: string) => void
  apiRef?: React.MutableRefObject<AuraInputElement | null>
  className?: string
}

export const AuraInput: React.FC<AuraInputProps> = ({
  value,
  placeholder = 'Paste media URL...',
  label = 'Media URL',
  onChange,
  onSubmit,
  apiRef,
  className = '',
}) => {
  const ref = useRef<AuraInputElement | null>(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    if (apiRef) apiRef.current = el
    injectShadowCss(
      el,
      `.ac-body .stage { min-height: 54px !important; }
       .ki { width: 100% !important; padding: 2px 0 4px !important; }
       .ki-combo { top: -8px !important; right: 8px !important; transform: scale(0.75) !important; transform-origin: right top !important; }
       .ki input { font-size: 13.5px !important; font-weight: 600 !important; padding: 12px 14px !important; border-radius: 14px !important; }`
    )

    const handleInput = () => {
      const inner = el.shadowRoot?.querySelector('input')
      onChange(inner?.value ?? el.value ?? '')
    }
    const handleSubmit = (e: Event) => {
      const text = (e as CustomEvent).detail ?? el.value ?? ''
      onSubmit?.(String(text))
    }

    el.addEventListener('input', handleInput)
    el.addEventListener('aura-submit', handleSubmit)
    return () => {
      el.removeEventListener('input', handleInput)
      el.removeEventListener('aura-submit', handleSubmit)
    }
  }, [onChange, onSubmit, apiRef])

  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    el.setAttribute('value', value)
    const inner = el.shadowRoot?.querySelector('input')
    if (inner && inner.value !== value) {
      inner.value = value
    }
    if (inner && placeholder) inner.placeholder = placeholder
  }, [value, placeholder])

  return (
    <aura-input
      ref={ref}
      placeholder={placeholder}
      label={label}
      className={`block w-full overflow-visible ${className}`}
    />
  )
}

interface AuraTabsProps {
  tabs: string
  panels: string
  selectedIndex: number
  onSelect: (index: number) => void
  className?: string
}

export const AuraTabs: React.FC<AuraTabsProps> = ({
  tabs,
  panels,
  selectedIndex,
  onSelect,
  className = '',
}) => {
  const ref = useRef<AuraTabsElement | null>(null)
  const syncing = useRef(false)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    injectShadowCss(
      el,
      `.ac-body .stage { min-height: 78px !important; }
       .tabs-wrap { width: 100% !important; max-width: 100% !important; padding: 4px 0 0 !important; align-items: stretch !important; }
       .tabs { width: 100% !important; justify-content: space-between !important; }
       .tabs button { flex: 1 1 0 !important; font-size: 13px !important; padding: 9px 6px !important; }
       .tabpanel { width: 100% !important; min-height: 0 !important; margin-top: 8px !important; padding: 6px 10px !important; font-size: 11px !important; text-align: center !important; }`
    )

    const handleChange = (e: Event) => {
      if (syncing.current) return
      const idx = Number((e as CustomEvent).detail)
      if (!Number.isNaN(idx)) onSelect(idx)
    }
    el.addEventListener('change', handleChange)
    return () => el.removeEventListener('change', handleChange)
  }, [onSelect])

  useEffect(() => {
    const el = ref.current
    if (!el) return
    const btnEls = [...(el.shadowRoot?.querySelectorAll('[role=tab]') || [])]
    const names = tabs.split('|').map((s) => s.trim())
    btnEls.forEach((b, i) => { if (names[i]) b.textContent = names[i] })

    if (typeof el.select === 'function' && el.selected !== selectedIndex) {
      syncing.current = true
      el.select(selectedIndex)
      setTimeout(() => { syncing.current = false }, 50)
    }

    const panelTexts = panels.split('|').map((s) => s.trim())
    const syncPanel = () => {
      const panelNode = el.shadowRoot?.querySelector('[role=tabpanel]')
      if (panelNode && panelTexts[selectedIndex]) {
        panelNode.textContent = panelTexts[selectedIndex]
      }
    }
    syncPanel()
    const t = setTimeout(syncPanel, 20)
    return () => clearTimeout(t)
  }, [selectedIndex, tabs, panels])

  return (
    <aura-tabs
      ref={ref}
      tabs={tabs}
      panels={panels}
      className={`block w-full overflow-visible ${className}`}
    />
  )
}

interface AuraMeterProps {
  value: number
  label?: string
  className?: string
}

export const AuraMeter: React.FC<AuraMeterProps> = ({
  value,
  label = 'Download Charge',
  className = '',
}) => {
  const ref = useRef<AuraMeterElement | null>(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    injectShadowCss(
      el,
      `.ac-body .stage { min-height: 220px !important; }
       .meter-wrap { width: 100% !important; max-width: 100% !important; }`
    )
  }, [])

  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    el.setAttribute('value', String(Math.round(value)))
    if (typeof el.set !== 'function') return
    el.set(Math.max(0, Math.min(100, value)) / 100)
  }, [value])

  return (
    <aura-meter
      ref={ref}
      label={label}
      className={`block w-full overflow-visible -my-8 ${className}`}
    />
  )
}

interface AuraToggleProps {
  label: string
  checked: boolean
  onChange: (checked: boolean) => void
  className?: string
}

export const AuraToggle: React.FC<AuraToggleProps> = ({
  label,
  checked,
  onChange,
  className = '',
}) => {
  const ref = useRef<AuraToggleElement | null>(null)
  const syncing = useRef(false)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    injectShadowCss(
      el,
      `.ac-body .stage { min-height: 46px !important; }
       .tp-wrap { padding: 0 !important; width: auto !important; }
       .tp-row { padding: 2px 4px !important; gap: 0 !important; }
       .tp-cap { display: none !important; }
       .tp { transform: scale(0.84); transform-origin: right center; }`
    )
    const cap = el.shadowRoot?.querySelector('.tp-cap')
    if (cap) cap.textContent = label.toUpperCase()

    const handleChange = (e: Event) => {
      if (syncing.current) return
      onChange(Boolean((e as CustomEvent).detail))
    }
    el.addEventListener('change', handleChange)
    return () => el.removeEventListener('change', handleChange)
  }, [onChange, label])

  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    el.toggleAttribute('checked', checked)
    if (typeof el.set !== 'function') return
    if (el.checked !== checked) {
      syncing.current = true
      el.set(checked)
      setTimeout(() => { syncing.current = false }, 50)
    }
  }, [checked])

  return (
    <aura-toggle
      ref={ref}
      label={label}
      className={`block overflow-visible ${className}`}
    />
  )
}

interface AuraRadioProps {
  value: 'Flame' | 'Volt' | 'Gale'
  label?: string
  onChange: (val: 'Flame' | 'Volt' | 'Gale') => void
  className?: string
}

export const AuraRadio: React.FC<AuraRadioProps> = ({
  value,
  label = 'Aura Element',
  onChange,
  className = '',
}) => {
  const ref = useRef<AuraRadioElement | null>(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    injectShadowCss(
      el,
      `.ac-body .stage { min-height: 52px !important; }
       .radio-wrap { padding: 6px 4px !important; width: 100% !important; }
       .radio { display: flex !important; justify-content: space-between !important; align-items: center !important; gap: 8px !important; flex-wrap: wrap !important; }
       .radio label { font-size: 13.5px !important; gap: 8px !important; }`
    )

    const handleChange = (e: Event) => {
      const val = String((e as CustomEvent).detail || 'Flame') as 'Flame' | 'Volt' | 'Gale'
      onChange(val)
    }
    el.addEventListener('change', handleChange)
    return () => el.removeEventListener('change', handleChange)
  }, [onChange])

  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    el.setAttribute('value', value)
    if (typeof el.pick === 'function' && el.value !== value) {
      el.pick(value)
    }
  }, [value])

  return (
    <aura-radio
      ref={ref}
      label={label}
      className={`block w-full overflow-visible ${className}`}
    />
  )
}

interface AuraCopyProps {
  text: string
  onCopied?: (text: string) => void
  className?: string
}

export const AuraCopy: React.FC<AuraCopyProps> = ({ text, onCopied, className = '' }) => {
  const ref = useRef<AuraCopyElement | null>(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    injectShadowCss(
      el,
      `.ac-body .stage { min-height: 54px !important; }
       .copy-wrap { width: 100% !important; max-width: 100% !important; padding: 2px 0 !important; }
       .copy-stage { width: 100% !important; height: 48px !important; }
       .copy-bar { height: 46px !important; padding: 0 8px 0 14px !important; border-radius: 12px !important; }
       .copy-code { font-size: 11.5px !important; overflow: hidden !important; text-overflow: ellipsis !important; white-space: nowrap !important; }`
    )

    const handleCopy = (e: Event) => {
      onCopied?.(String((e as CustomEvent).detail || text))
    }
    el.addEventListener('aura-copy', handleCopy)
    return () => el.removeEventListener('aura-copy', handleCopy)
  }, [onCopied, text])

  useEffect(() => {
    const el = ref.current
    if (el) el.text = text
  }, [text])

  return (
    <aura-copy
      ref={ref}
      text={text}
      className={`block w-full overflow-visible ${className}`}
    />
  )
}

interface AuraHoldProps {
  label?: string
  onConfirm: () => void
  className?: string
}

export const AuraHold: React.FC<AuraHoldProps> = ({
  label = 'Hold to Clear',
  onConfirm,
  className = '',
}) => {
  const ref = useRef<AuraHoldElement | null>(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    injectShadowCss(
      el,
      `.ac-body .stage { min-height: 52px !important; }
       .seal-wrap { padding: 0 !important; width: auto !important; }
       .seal { height: 52px !important; width: auto !important; }
       .seal-btn { width: auto !important; min-width: 148px !important; height: 38px !important; font-size: 10.5px !important; padding: 6px 14px !important; }`
    )
    const lblNode = el.shadowRoot?.querySelector('.seal-btn .en')
    if (lblNode) lblNode.textContent = label.toUpperCase()

    const handleConfirm = () => {
      onConfirm()
      setTimeout(() => ref.current?.reset?.(), 950)
    }
    el.addEventListener('aura-confirm', handleConfirm)
    return () => el.removeEventListener('aura-confirm', handleConfirm)
  }, [onConfirm, label])

  return (
    <aura-hold
      ref={ref}
      label={label}
      className={`block overflow-visible ${className}`}
    />
  )
}

interface AuraToastProps {
  heading?: string
  apiRef: React.MutableRefObject<AuraToastElement | null>
  open: boolean
  onDismiss: () => void
}

export const AuraToast: React.FC<AuraToastProps> = ({
  heading = 'Ready',
  apiRef,
  open,
  onDismiss,
}) => {
  const ref = useRef<AuraToastElement | null>(null)

  useEffect(() => {
    const el = ref.current
    if (!el) return
    apiRef.current = el
    injectShadowCss(
      el,
      `.ac-body .stage { min-height: 112px !important; }
       .nm-outer { width: 100% !important; max-width: 100% !important; }
       .nm { border: none !important; background: transparent !important; box-shadow: none !important; min-height: 0 !important; }
       .toast-slot { top: 8px !important; left: 8px !important; right: 8px !important; }`
    )

    const handleDismiss = () => onDismiss()
    el.addEventListener('aura-dismiss', handleDismiss)
    return () => el.removeEventListener('aura-dismiss', handleDismiss)
  }, [apiRef, onDismiss])

  useEffect(() => {
    const headEl = ref.current?.shadowRoot?.querySelector('.toast b')
    if (headEl) headEl.textContent = heading
  }, [heading])

  return (
    <div
      className={`fixed top-2 left-1/2 -translate-x-1/2 z-50 w-[min(96vw,480px)] transition-opacity duration-200 ${
        open ? 'pointer-events-auto opacity-100' : 'pointer-events-none opacity-0'
      }`}
    >
      <aura-toast ref={ref} heading={heading} className="block w-full overflow-visible" />
    </div>
  )
}
