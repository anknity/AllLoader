/**
 * React 19 wrapper components for Aura Clash UI Custom Elements (<aura-*>)
 * Attaches shadow-safe custom event listeners, keeps properties synced, and tunes mobile spacing.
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

/** Trim excessive showcase stage height cleanly on compact controls without clipping overflow VFX */
function injectShadowCss(el: HTMLElement | null, cssText: string) {
  const root = el?.shadowRoot
  if (!root || root.querySelector('[data-aura-custom]')) return
  const style = document.createElement('style')
  style.setAttribute('data-aura-custom', '1')
  style.textContent = cssText
  root.appendChild(style)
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
      `.ac-body .stage { min-height: 220px !important; }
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
      className={`block w-full overflow-visible ${className}`}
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
  compactHeight = 76,
  fontSizePx = 15,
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
       .unleash { width: 100%; font-size: ${fontSizePx}px !important; padding: 11px 20px !important; }`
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
      `.ac-body .stage { min-height: 82px !important; }
       .ki { width: 100% !important; padding: 18px 2px 6px !important; }
       .ki input { font-size: 13px !important; padding: 11px 14px !important; }`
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
      `.ac-body .stage { min-height: 112px !important; }
       .tabs-wrap { width: 100% !important; max-width: 100% !important; }`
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
      className={`block w-full overflow-visible ${className}`}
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
      `.ac-body .stage { min-height: 98px !important; }
       .tp-wrap { padding: 8px 6px 4px !important; width: auto !important; }
       .tp-row { padding: 10px 20px !important; }`
    )

    const handleChange = (e: Event) => {
      if (syncing.current) return
      onChange(Boolean((e as CustomEvent).detail))
    }
    el.addEventListener('change', handleChange)
    return () => el.removeEventListener('change', handleChange)
  }, [onChange])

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
      `.ac-body .stage { min-height: 126px !important; }
       .radio-wrap { padding: 8px 8px 8px 50px !important; width: 100% !important; }
       .radio { gap: 9px !important; }
       .radio label { font-size: 14px !important; }`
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
      `.ac-body .stage { min-height: 76px !important; }
       .copy-wrap { width: 100% !important; max-width: 100% !important; padding: 6px 0 !important; }`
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
      `.ac-body .stage { min-height: 74px !important; }
       .seal-wrap { padding: 4px !important; }
       .seal-btn { font-size: 11px !important; padding: 8px 14px !important; }`
    )

    const handleConfirm = () => {
      onConfirm()
      setTimeout(() => ref.current?.reset?.(), 950)
    }
    el.addEventListener('aura-confirm', handleConfirm)
    return () => el.removeEventListener('aura-confirm', handleConfirm)
  }, [onConfirm])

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
      `.ac-body .stage { min-height: 205px !important; }
       .nm-outer { width: 100% !important; max-width: 100% !important; }
       .nm { border: none !important; background: transparent !important; box-shadow: none !important; }`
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
