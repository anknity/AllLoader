/**
 * All-in-One Media Downloader — Mobile Mini App (Aura Clash UI Edition)
 *
 * Wired with Aura Clash custom elements (<aura-input>, <aura-button>, <aura-slider>,
 * <aura-tabs>, <aura-meter>, <aura-toggle>, <aura-radio>, <aura-hold>, <aura-copy>, <aura-toast>)
 * installed via `npx shadcn add finktheartist/aura-clash-ui/...`.
 */

import React, { useState, useRef, useEffect, useCallback } from 'react'
import { motion, AnimatePresence } from 'framer-motion'
import toast, { Toaster } from 'react-hot-toast'
import { SlidingBanner } from './components/SlidingBanner'
import { CategoryCards } from './components/CategoryCards'
import { FetchingLoader } from './components/FetchingLoader'
import { MarqueeLogos } from './components/MarqueeLogos'
import {
  AuraButton,
  AuraCopy,
  AuraHold,
  AuraInput,
  AuraMeter,
  AuraRadio,
  AuraSlider,
  AuraTabs,
  AuraToast,
  AuraToggle,
} from './components/AuraControls'
import type {
  AuraButtonElement,
  AuraInputElement,
  AuraToastElement,
} from './vite-env'

const API_BASE = import.meta.env.VITE_API_BASE || ''
const RECENT_STORAGE_KEY = 'allloader_recent_links_v1'

// ── Platform Brand Styling ────────────────────────────────────
const PLATFORM_ICONS: Record<string, { emoji: string; gradient: string }> = {
  youtube:     { emoji: '▶️',  gradient: 'from-red-500 to-red-700' },
  instagram:   { emoji: '📸', gradient: 'from-pink-500 via-purple-500 to-orange-400' },
  tiktok:      { emoji: '🎵', gradient: 'from-black to-gray-800' },
  twitter:     { emoji: '𝕏',  gradient: 'from-blue-400 to-blue-600' },
  facebook:    { emoji: '📘', gradient: 'from-blue-600 to-blue-800' },
  pinterest:   { emoji: '📌', gradient: 'from-red-600 to-red-800' },
  reddit:      { emoji: '🤖', gradient: 'from-orange-500 to-orange-700' },
  bluesky:     { emoji: '🦋', gradient: 'from-sky-400 to-blue-600' },
  threads:     { emoji: '🧵', gradient: 'from-gray-800 to-black' },
  vimeo:       { emoji: '🎬', gradient: 'from-cyan-500 to-cyan-700' },
  dailymotion: { emoji: '🎞️', gradient: 'from-blue-500 to-blue-700' },
  soundcloud:  { emoji: '🔊', gradient: 'from-orange-500 to-orange-600' },
  twitch:      { emoji: '🟣', gradient: 'from-purple-500 to-purple-700' },
  bilibili:    { emoji: '📺', gradient: 'from-cyan-400 to-cyan-600' },
  terabox:     { emoji: '☁️', gradient: 'from-blue-500 to-blue-700' },
  diskwala:    { emoji: '💾', gradient: 'from-blue-600 to-indigo-700' },
  mdisk:       { emoji: '💿', gradient: 'from-emerald-500 to-teal-700' },
  likee:       { emoji: '💚', gradient: 'from-green-400 to-green-600' },
  snapchat:    { emoji: '👻', gradient: 'from-yellow-400 to-yellow-500' },
  linkedin:    { emoji: '💼', gradient: 'from-blue-600 to-blue-800' },
  tumblr:      { emoji: '📝', gradient: 'from-gray-600 to-gray-800' },
  imgur:       { emoji: '🖼️', gradient: 'from-emerald-500 to-green-700' },
  streamable:  { emoji: '📹', gradient: 'from-blue-500 to-indigo-600' },
  other:       { emoji: '🌐', gradient: 'from-gray-600 to-gray-800' },
}

// ── Types ─────────────────────────────────────────────────────
interface PlatformInfo {
  id: string
  name: string
  color: string
}

interface GalleryImage {
  id: string
  index: number
  url: string
  preview_url: string
  resolution: string
  ext: string
  title: string
}

interface ImageQuality {
  format_id: string
  resolution: string
  width?: number
  height?: number
  ext: string
  filesize_mb?: number
  url: string
  quality_label?: string
}

interface MediaInfo {
  id: string
  title: string
  channel: string
  duration_formatted: string
  view_count: number
  like_count: number
  thumbnail: string
  platform: PlatformInfo
  webpage_url: string
  description: string
  is_image_only?: boolean
  is_multi_image?: boolean
  gallery_images?: GalleryImage[]
  video_qualities: Array<{
    format_id: string
    resolution: string
    height: number
    ext: string
    filesize_mb: number
  }>
  audio_qualities: Array<{
    format: string
    bitrate: string
    quality_label: string
  }>
  image_qualities?: Array<ImageQuality>
}

interface JobProgressState {
  percent: number
  stage: string
  speedText: string
  downloadedMb: number
  totalMb: number
}

interface RecentHistoryItem {
  url: string
  title: string
  platformId: string
  platformName: string
}

function extractFilenameFromResponse(res: Response, fallback: string): string {
  const disposition = res.headers.get('content-disposition') || ''
  const utf8Match = disposition.match(/filename\*=UTF-8''([^;]+)/)
  if (utf8Match && utf8Match[1]) {
    try {
      return decodeURIComponent(utf8Match[1])
    } catch {}
  }
  const basicMatch = disposition.match(/filename="?([^";]+)"?/)
  if (basicMatch && basicMatch[1]) {
    return basicMatch[1]
  }
  return fallback
}

async function triggerBrowserFileSave(res: Response, fallbackName: string) {
  const filename = extractFilenameFromResponse(res, fallbackName)
  const blob = await res.blob()
  const downloadUrl = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = downloadUrl
  a.download = filename
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  setTimeout(() => URL.revokeObjectURL(downloadUrl), 4000)
}

function getBalanceLabel(val: number): { tag: string; desc: string } {
  if (val <= 33) return { tag: '⚡ SPEED MODE', desc: 'Fastest fetch (480p / 192kbps)' }
  if (val <= 66) return { tag: '⚖️ BALANCED', desc: 'Crisp HD (720p / 320kbps MP3)' }
  return { tag: '🔥 OVERPOWER', desc: 'Max 1080p–4K UHD & Lossless WAV' }
}

const ELEMENT_MAP: Record<'Flame' | 'Volt' | 'Gale', 'solar' | 'thunder' | 'arcane'> = {
  Flame: 'solar',
  Volt: 'thunder',
  Gale: 'arcane',
}

export default function App() {
  const [urlInput, setUrlInput] = useState('')
  const [placeholder, setPlaceholder] = useState('Paste YouTube, Instagram, Pinterest, TikTok...')
  const [isBoxGlow, setIsBoxGlow] = useState(false)
  const [isFetching, setIsFetching] = useState(false)
  const [fetchError, setFetchError] = useState<string | null>(null)
  const [mediaInfo, setMediaInfo] = useState<MediaInfo | null>(null)
  const [mediaType, setMediaType] = useState<'video' | 'audio' | 'image'>('video')
  const [selectedQuality, setSelectedQuality] = useState('720')

  // Aura Clash Interactive Controls State
  const [powerBalance, setPowerBalance] = useState(50)
  const [showFxStudio, setShowFxStudio] = useState(false)
  const [darkTheme, setDarkTheme] = useState(false)
  const [auraElement, setAuraElement] = useState<'Flame' | 'Volt' | 'Gale'>('Flame')
  const [animeMotionTwos, setAnimeMotionTwos] = useState(false)
  const [soundMuted, setSoundMuted] = useState(false)

  // Cut-in Notification (<aura-toast>) state
  const [cutInHeading, setCutInHeading] = useState('MEDIA READY')
  const [cutInOpen, setCutInOpen] = useState(false)
  const cutInTimerRef = useRef<number | null>(null)

  const [isDownloading, setIsDownloading] = useState(false)
  const [jobProgress, setJobProgress] = useState<JobProgressState | null>(null)
  const [downloadingImgId, setDownloadingImgId] = useState<string | null>(null)
  const [downloadingAll, setDownloadingAll] = useState(false)
  const [lightboxIdx, setLightboxIdx] = useState<number | null>(null)

  const [recentLinks, setRecentLinks] = useState<RecentHistoryItem[]>(() => {
    try {
      const raw = localStorage.getItem(RECENT_STORAGE_KEY)
      return raw ? JSON.parse(raw) : []
    } catch {
      return []
    }
  })

  const inputApiRef = useRef<AuraInputElement | null>(null)
  const fetchBtnApiRef = useRef<AuraButtonElement | null>(null)
  const mainDlBtnApiRef = useRef<AuraButtonElement | null>(null)
  const zipBtnApiRef = useRef<AuraButtonElement | null>(null)
  const toastApiRef = useRef<AuraToastElement | null>(null)
  const isMountedRef = useRef(true)

  useEffect(() => {
    isMountedRef.current = true
    return () => {
      isMountedRef.current = false
    }
  }, [])

  const fireCutInAlert = useCallback((heading: string, message: string, autoHideMs = 3600) => {
    if (cutInTimerRef.current) {
      window.clearTimeout(cutInTimerRef.current)
    }
    setCutInHeading(heading)
    setCutInOpen(true)
    setTimeout(() => {
      toastApiRef.current?.arrive?.(message)
    }, 30)
    cutInTimerRef.current = window.setTimeout(() => {
      toastApiRef.current?.dismiss?.()
    }, autoHideMs)
  }, [])

  const handleCutInDismiss = useCallback(() => {
    if (cutInTimerRef.current) {
      window.clearTimeout(cutInTimerRef.current)
      cutInTimerRef.current = null
    }
    // Wait for the 14deg katana bisect animation before hiding container
    window.setTimeout(() => {
      if (isMountedRef.current) setCutInOpen(false)
    }, 520)
  }, [])

  // Sync AuraClash page-wide theme, motion, element, and sound settings
  useEffect(() => {
    const ac = window.AuraClash
    if (ac) {
      ac.setTheme(darkTheme ? 'dark' : 'paper')
      ac.setElement(ELEMENT_MAP[auraElement], { wave: true })
      ac.setMotion(animeMotionTwos ? 'twos' : 'smooth')
      ac.muted = soundMuted
    }
    document.documentElement.dataset.auraTheme = darkTheme ? 'dark' : 'paper'
    document.documentElement.dataset.auraElement = ELEMENT_MAP[auraElement]
    document.body.style.backgroundColor = darkTheme ? '#0B0D17' : '#F6F1E7'
    document.body.style.color = darkTheme ? '#F4F2FC' : '#17121F'
    try {
      const tg = (window as any).Telegram?.WebApp
      tg?.setHeaderColor?.(darkTheme ? '#0B0D17' : '#F6F1E7')
      tg?.setBackgroundColor?.(darkTheme ? '#0B0D17' : '#F6F1E7')
    } catch {}
  }, [darkTheme, auraElement, animeMotionTwos, soundMuted])

  const platform = mediaInfo?.platform || null
  const platformStyle = PLATFORM_ICONS[platform?.id || 'other'] || PLATFORM_ICONS.other
  const tgUser = (window as any).Telegram?.WebApp?.initDataUnsafe?.user

  const [isMember, setIsMember] = useState<boolean>(true)
  const [channelInfo, setChannelInfo] = useState<{ channel: string; channel_url: string }>({
    channel: '@toolboxkit',
    channel_url: 'https://t.me/toolboxkit',
  })

  useEffect(() => {
    if (tgUser?.id) {
      fetch(`${API_BASE}/api/telegram/check-membership?user_id=${tgUser.id}`)
        .then((res) => res.json())
        .then((data) => {
          if (data && typeof data.is_member === 'boolean') {
            setIsMember(data.is_member)
            if (data.channel) {
              setChannelInfo({ channel: data.channel, channel_url: data.channel_url || 'https://t.me/toolboxkit' })
            }
          }
        })
        .catch(() => {})
    }
  }, [tgUser?.id])

  useEffect(() => {
    const tg = (window as any).Telegram?.WebApp
    if (tg) {
      tg.ready?.()
      tg.expand?.()
    }

    const params = new URLSearchParams(window.location.search)
    const initialUrl = params.get('url')
    if (initialUrl && initialUrl.trim().startsWith('http')) {
      const cleaned = initialUrl.trim()
      setUrlInput(cleaned)
      setIsBoxGlow(true)
      setTimeout(() => setIsBoxGlow(false), 2000)
      handleFetch(cleaned)
    }
  }, [])

  // Keyboard navigation for lightbox
  useEffect(() => {
    if (lightboxIdx === null || !mediaInfo?.gallery_images?.length) return
    const total = mediaInfo.gallery_images.length
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') setLightboxIdx(null)
      else if (e.key === 'ArrowRight') setLightboxIdx((prev) => (prev === null ? null : (prev + 1) % total))
      else if (e.key === 'ArrowLeft') setLightboxIdx((prev) => (prev === null ? null : (prev - 1 + total) % total))
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [lightboxIdx, mediaInfo])

  const triggerHaptic = (type: 'light' | 'medium' | 'heavy' | 'success' | 'error' = 'medium') => {
    try {
      const tg = (window as any).Telegram?.WebApp
      if (!tg?.HapticFeedback) return
      if (type === 'success' || type === 'error') {
        tg.HapticFeedback.notificationOccurred(type)
      } else {
        tg.HapticFeedback.impactOccurred(type)
      }
    } catch {}
  }

  // Wire <aura-slider value="50" label="Balance"> -> dynamically picks Video/Audio quality preset
  const applyBalancePreset = useCallback((val: number, info: MediaInfo | null, currentType: 'video' | 'audio' | 'image') => {
    setPowerBalance(val)
    if (!info) return

    if (currentType === 'video' && info.video_qualities?.length) {
      const sorted = [...info.video_qualities].sort((a, b) => a.height - b.height)
      let target = sorted[sorted.length - 1]
      if (val <= 33) {
        target = sorted.find((q) => q.height >= 480) || sorted[0]
      } else if (val <= 66) {
        target = sorted.find((q) => q.height === 720) || sorted[Math.floor(sorted.length / 2)] || sorted[0]
      } else {
        target = sorted[sorted.length - 1]
      }
      if (target) {
        setSelectedQuality(target.resolution.replace('p', '').replace('Best', '9999'))
      }
    } else if (currentType === 'audio' && info.audio_qualities?.length) {
      if (val <= 33) setSelectedQuality('192')
      else if (val <= 66) setSelectedQuality('320')
      else {
        const hasWav = info.audio_qualities.some((q) => q.format === 'wav')
        setSelectedQuality(hasWav ? 'wav' : '320')
      }
    }
  }, [])

  const handleSliderInput = useCallback((val: number) => {
    applyBalancePreset(val, mediaInfo, mediaType)
  }, [applyBalancePreset, mediaInfo, mediaType])

  const handleSliderChange = useCallback((val: number) => {
    applyBalancePreset(val, mediaInfo, mediaType)
    const { tag, desc } = getBalanceLabel(val)
    toast(`${tag}: ${desc}`, { icon: '⚡', duration: 2000 })
  }, [applyBalancePreset, mediaInfo, mediaType])

  const pushRecentHistory = (url: string, info: MediaInfo) => {
    const item: RecentHistoryItem = {
      url,
      title: (info.title || 'Media').slice(0, 28),
      platformId: info.platform?.id || 'other',
      platformName: info.platform?.name || 'Media',
    }
    setRecentLinks((prev) => {
      const next = [item, ...prev.filter((p) => p.url !== url)].slice(0, 5)
      try {
        localStorage.setItem(RECENT_STORAGE_KEY, JSON.stringify(next))
      } catch {}
      return next
    })
  }

  const handleClearRecentHistory = useCallback(() => {
    setRecentLinks([])
    try {
      localStorage.removeItem(RECENT_STORAGE_KEY)
    } catch {}
    triggerHaptic('success')
    fireCutInAlert('HISTORY DETONATED', 'Recent download links cleared!')
  }, [fireCutInAlert])

  const handleCategorySelect = (type: string, promptText: string) => {
    triggerHaptic('light')
    setPlaceholder(promptText)
    setIsBoxGlow(true)
    setTimeout(() => setIsBoxGlow(false), 2200)
    const cardEl = document.getElementById('url-input-card')
    cardEl?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    inputApiRef.current?.focus?.()
    toast(`Paste your ${type.toUpperCase()} link!`, { icon: '🎯' })
  }

  // ── Paste & Auto-Fetch ───────────────────────────────────────
  const handlePaste = async () => {
    try {
      if (navigator.clipboard && navigator.clipboard.readText) {
        const text = (await navigator.clipboard.readText()).trim()
        if (text.startsWith('http://') || text.startsWith('https://')) {
          setUrlInput(text)
          fetchBtnApiRef.current?.fire?.(1.25)
          toast.success('Link pasted! Firing extraction...')
          handleFetch(text)
          return
        }
      }
      toast('Paste your link directly in the Aura input box', { icon: '📋' })
    } catch {
      toast('Long-press the input box and tap Paste', { icon: '👉' })
    }
  }

  // ── Fetch Media Metadata ────────────────────────────────────
  const handleFetch = async (overrideUrl?: string) => {
    const targetUrl = (overrideUrl || urlInput).trim()
    if (!targetUrl) {
      toast.error('Please paste a video or photo link')
      return
    }
    if (overrideUrl) {
      setUrlInput(targetUrl)
    }

    setIsFetching(true)
    setFetchError(null)
    setMediaInfo(null)
    setLightboxIdx(null)
    triggerHaptic('medium')

    try {
      const res = await fetch(`${API_BASE}/api/downloader/info`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url: targetUrl }),
      })

      if (!res.ok) {
        const errJson = await res.json().catch(() => ({}))
        throw new Error(errJson.detail || 'Could not process media link')
      }

      const data: MediaInfo = await res.json()
      if (!isMountedRef.current) return
      setMediaInfo(data)
      pushRecentHistory(targetUrl, data)

      let nextType: 'video' | 'audio' | 'image' = 'video'
      if (data.video_qualities && data.video_qualities.length > 0) {
        nextType = 'video'
        setMediaType('video')
        applyBalancePreset(powerBalance, data, 'video')
      } else if (data.is_image_only && data.image_qualities && data.image_qualities.length > 0) {
        nextType = 'image'
        setMediaType('image')
        setSelectedQuality(data.image_qualities[0].format_id || 'orig')
      } else if (data.audio_qualities && data.audio_qualities.length > 0) {
        nextType = 'audio'
        setMediaType('audio')
        applyBalancePreset(powerBalance, data, 'audio')
      }

      triggerHaptic('success')
      fireCutInAlert(
        `${(data.platform?.name || 'MEDIA').toUpperCase()} LOCKED`,
        `${data.title.slice(0, 56)} (${nextType.toUpperCase()})`
      )
    } catch (err: any) {
      if (!isMountedRef.current) return
      const msg = err.message || 'Failed to extract media'
      setFetchError(msg)
      triggerHaptic('error')
      toast.error(msg, { duration: 4500 })
    } finally {
      if (isMountedRef.current) setIsFetching(false)
    }
  }

  // ── Shared Async Job Download Runner (Zero Timeout + Live <aura-meter>) ──
  const runDownloadJob = async (
    payload: Record<string, any>,
    fallbackFilename: string,
    toastId: string,
  ) => {
    setJobProgress({
      percent: 8,
      stage: 'Charging stream...',
      speedText: '',
      downloadedMb: 0,
      totalMb: 0,
    })

    const createRes = await fetch(`${API_BASE}/api/downloader/jobs`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    if (!createRes.ok) {
      const errJson = await createRes.json().catch(() => ({}))
      throw new Error(errJson.detail || 'Could not start download job')
    }
    const { job_id } = await createRes.json()

    let done = false
    while (!done && isMountedRef.current) {
      await new Promise((r) => setTimeout(r, 350))
      const stRes = await fetch(`${API_BASE}/api/downloader/jobs/${job_id}`)
      if (!stRes.ok) {
        const errJson = await stRes.json().catch(() => ({}))
        throw new Error(errJson.detail || 'Download job interrupted')
      }
      const st = await stRes.json()
      if (!isMountedRef.current) return

      setJobProgress({
        percent: typeof st.percent === 'number' ? st.percent : 20,
        stage: st.stage || 'Downloading...',
        speedText: st.speed_text || '',
        downloadedMb: st.downloaded_mb || 0,
        totalMb: st.total_mb || 0,
      })

      toast.loading(
        `${st.stage || 'Downloading...'}${st.percent ? ` (${Math.round(st.percent)}%)` : ''}`,
        { id: toastId }
      )

      if (st.status === 'completed') {
        done = true
      } else if (st.status === 'failed') {
        throw new Error(st.error || 'Download failed on server')
      }
    }

    if (!isMountedRef.current) return
    const fileRes = await fetch(`${API_BASE}/api/downloader/jobs/${job_id}/file`)
    if (!fileRes.ok) {
      const errJson = await fileRes.json().catch(() => ({}))
      throw new Error(errJson.detail || 'Failed to retrieve downloaded file')
    }
    await triggerBrowserFileSave(fileRes, fallbackFilename)
  }

  // ── Main Video / Audio / Image Download ─────────────────────
  const handleDownloadMain = async () => {
    if (!mediaInfo || !urlInput.trim()) return

    setIsDownloading(true)
    const pName = platform?.name || 'Media'
    const tgUserId = (window as any).Telegram?.WebApp?.initDataUnsafe?.user?.id
    const toastId = toast.loading(`Starting ${pName} download...`)

    let ext = 'mp4'
    if (mediaType === 'audio') ext = selectedQuality === 'wav' ? 'wav' : 'mp3'
    else if (mediaType === 'image') ext = 'jpg'
    const cleanTitle = (mediaInfo.title || 'media').replace(/[^a-zA-Z0-9_\-\s]/g, '_').trim().slice(0, 35)
    const fallbackName = `${cleanTitle}_${selectedQuality}.${ext}`

    const selectedImageUrl =
      mediaType === 'image'
        ? mediaInfo.image_qualities?.find((q) => q.format_id === selectedQuality)?.url ||
          mediaInfo.gallery_images?.[0]?.url
        : undefined

    try {
      await runDownloadJob(
        {
          url: urlInput.trim(),
          media_type: mediaType,
          quality: selectedQuality,
          image_url: selectedImageUrl,
          title: mediaInfo.title,
          telegram_user_id: tgUserId,
        },
        fallbackName,
        toastId,
      )

      mainDlBtnApiRef.current?.fire?.(1.35)
      triggerHaptic('success')
      toast.dismiss(toastId)
      const chatNote = tgUserId ? ' & sent to your Telegram chat!' : '!'
      fireCutInAlert('DOWNLOAD COMPLETE', `${pName} file saved${chatNote}`)
    } catch (err: any) {
      triggerHaptic('error')
      toast.error(err.message || 'Download failed', { id: toastId, duration: 6000 })
    } finally {
      if (isMountedRef.current) {
        setIsDownloading(false)
        setJobProgress(null)
      }
    }
  }

  // ── Single Photo Download from Carousel ─────────────────────
  const handleDownloadSingleImage = async (img: GalleryImage) => {
    if (!mediaInfo || !urlInput.trim()) return

    setDownloadingImgId(img.id)
    const toastId = toast.loading(`Saving Photo #${img.index}...`)
    const tgUserId = (window as any).Telegram?.WebApp?.initDataUnsafe?.user?.id

    try {
      const res = await fetch(`${API_BASE}/api/downloader/download`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          url: urlInput.trim(),
          media_type: 'image',
          quality: 'orig',
          image_url: img.url,
          title: mediaInfo.title,
          telegram_user_id: tgUserId,
        }),
      })
      if (!res.ok) {
        const errJson = await res.json().catch(() => ({}))
        throw new Error(errJson.detail || `Download failed for Photo #${img.index}`)
      }

      const cleanTitle = (mediaInfo?.title || 'photo').replace(/[^a-zA-Z0-9_\-\s]/g, '_').trim().slice(0, 30)
      await triggerBrowserFileSave(res, `${cleanTitle}_photo_${img.index}.${img.ext || 'jpg'}`)
      triggerHaptic('success')
      const chatNote = tgUserId ? ' & sent to your Telegram chat!' : '!'
      toast.success(`Photo #${img.index} saved${chatNote}`, { id: toastId })
    } catch (err: any) {
      triggerHaptic('error')
      toast.error(`Error: ${err.message}`, { id: toastId })
    } finally {
      if (isMountedRef.current) setDownloadingImgId(null)
    }
  }

  // ── Fast Concurrent Batch ZIP Download for Albums ───────────
  const handleDownloadAlbumZip = async () => {
    if (!mediaInfo?.gallery_images?.length || !urlInput.trim()) return

    setDownloadingAll(true)
    const total = mediaInfo.gallery_images.length
    const toastId = toast.loading(`Packaging ${total} photos into ZIP...`)
    const tgUserId = (window as any).Telegram?.WebApp?.initDataUnsafe?.user?.id
    const cleanTitle = (mediaInfo.title || 'album').replace(/[^a-zA-Z0-9_\-\s]/g, '_').trim().slice(0, 30)

    try {
      await runDownloadJob(
        {
          url: urlInput.trim(),
          media_type: 'album_zip',
          quality: 'orig',
          image_urls: mediaInfo.gallery_images.map((g) => g.url),
          title: mediaInfo.title,
          telegram_user_id: tgUserId,
        },
        `${cleanTitle}_${total}_photos.zip`,
        toastId,
      )
      zipBtnApiRef.current?.fire?.(1.4)
      triggerHaptic('success')
      toast.dismiss(toastId)
      fireCutInAlert('ALBUM FORGED', `All ${total} original photos saved as ZIP!`)
    } catch (err: any) {
      triggerHaptic('error')
      toast.error(`Error: ${err.message}`, { id: toastId })
    } finally {
      if (isMountedRef.current) {
        setDownloadingAll(false)
        setJobProgress(null)
      }
    }
  }

  const hasVideo = Boolean(mediaInfo && mediaInfo.video_qualities && mediaInfo.video_qualities.length > 0)
  const hasAudio = Boolean(mediaInfo && mediaInfo.audio_qualities && mediaInfo.audio_qualities.length > 0)
  const hasImages = Boolean(mediaInfo && mediaInfo.image_qualities && mediaInfo.image_qualities.length > 0)

  const activeTabIdx = mediaType === 'video' ? 0 : mediaType === 'audio' ? 1 : 2
  const handleTabSelect = useCallback((idx: number) => {
    if (!mediaInfo) return
    if (idx === 0) {
      if (!hasVideo) {
        toast('This post has no video stream — choose Image or Audio', { icon: 'ℹ️' })
        return
      }
      setMediaType('video')
      applyBalancePreset(powerBalance, mediaInfo, 'video')
    } else if (idx === 1) {
      if (!hasAudio) {
        toast('This post has no audio track — switch to Image', { icon: 'ℹ️' })
        return
      }
      setMediaType('audio')
      applyBalancePreset(powerBalance, mediaInfo, 'audio')
    } else {
      if (!hasImages) {
        toast('No standalone cover photo detected', { icon: 'ℹ️' })
        return
      }
      setMediaType('image')
      setSelectedQuality(mediaInfo.image_qualities![0].format_id || 'orig')
    }
  }, [mediaInfo, hasVideo, hasAudio, hasImages, applyBalancePreset, powerBalance])

  const activeLightboxImg =
    lightboxIdx !== null && mediaInfo?.gallery_images?.[lightboxIdx]
      ? mediaInfo.gallery_images[lightboxIdx]
      : null

  const cardSurface = darkTheme
    ? 'bg-[#15192B] border-2 border-white/15 shadow-[0_4px_0_#05060C] text-[#F4F2FC]'
    : 'bg-white border-2 border-[#17121F] shadow-[0_4px_0_#17121F] text-[#17121F]'
  const subSurface = darkTheme
    ? 'bg-[#101322] border border-white/12 hover:border-white/25'
    : 'bg-[#EFE8DA]/75 border border-[#17121F]/20 hover:border-[#17121F]/45'
  const balanceMeta = getBalanceLabel(powerBalance)

  return (
    <div className="min-h-screen flex flex-col justify-between safe-top safe-bottom pb-36 transition-colors duration-300">
      <Toaster position="top-center" toastOptions={{ style: { borderRadius: '16px', background: '#0F0F12', color: '#fff', fontSize: '13px' } }} />

      {/* ── Anime Super Cut-In Notification (<aura-toast>) ─────── */}
      <AuraToast
        heading={cutInHeading}
        apiRef={toastApiRef}
        open={cutInOpen}
        onDismiss={handleCutInDismiss}
      />

      {/* ── Mandatory Channel Membership Modal ─────────────────── */}
      {!isMember && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 backdrop-blur-md p-4">
          <motion.div
            initial={{ scale: 0.9, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            className={`rounded-3xl border max-w-sm w-full p-6 text-center shadow-2xl space-y-4 overflow-visible ${cardSurface}`}
          >
            <div className="w-16 h-16 bg-blue-500/10 border border-blue-500/30 rounded-2xl mx-auto flex items-center justify-center text-3xl">
              📢
            </div>
            <div>
              <h3 className="text-xl font-bold">Join Channel to Continue</h3>
              <p className="text-xs text-neutral-400 mt-1.5 leading-relaxed">
                To unlock 4K downloads, 320kbps audio, and high-speed extraction, join our official channel:
              </p>
              <div className="inline-block mt-3 px-3.5 py-1 bg-blue-500/10 border border-blue-500/30 rounded-full text-blue-500 font-bold text-xs tracking-wide">
                {channelInfo.channel}
              </div>
            </div>

            <div className="space-y-2 pt-2 overflow-visible">
              <AuraButton
                label={`Join ${channelInfo.channel}`}
                compactHeight={64}
                fontSizePx={14}
                onClick={() => {
                  triggerHaptic('medium')
                  const tg = (window as any).Telegram?.WebApp
                  if (tg?.openTelegramLink) {
                    tg.openTelegramLink(channelInfo.channel_url)
                  } else {
                    window.open(channelInfo.channel_url, '_blank')
                  }
                }}
              />
              <button
                onClick={() => {
                  triggerHaptic('light')
                  if (tgUser?.id) {
                    const tId = toast.loading('Verifying membership...')
                    fetch(`${API_BASE}/api/telegram/check-membership?user_id=${tgUser.id}`)
                      .then((res) => res.json())
                      .then((data) => {
                        if (data?.is_member) {
                          setIsMember(true)
                          toast.dismiss(tId)
                          fireCutInAlert('VERIFIED', `Welcome to ${channelInfo.channel}!`)
                          triggerHaptic('success')
                        } else {
                          toast.error(`Please tap the button above to join ${channelInfo.channel} first!`, { id: tId })
                          triggerHaptic('error')
                        }
                      })
                      .catch(() => {
                        setIsMember(true)
                        toast.dismiss(tId)
                      })
                  } else {
                    setIsMember(true)
                  }
                }}
                className="w-full py-2.5 bg-gray-100 hover:bg-gray-200 text-gray-800 text-xs font-bold rounded-2xl border border-gray-200 transition active:scale-[0.98]"
              >
                ✅ I Have Joined (Verify)
              </button>
            </div>
          </motion.div>
        </div>
      )}

      {/* ── Full-Screen Photo Lightbox Modal ──────────────────── */}
      <AnimatePresence>
        {activeLightboxImg && mediaInfo?.gallery_images && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 bg-black/90 backdrop-blur-md flex flex-col justify-between p-4 safe-top safe-bottom"
            onClick={() => setLightboxIdx(null)}
          >
            <div className="flex items-center justify-between text-white" onClick={(e) => e.stopPropagation()}>
              <span className="px-3 py-1 rounded-full bg-white/10 text-xs font-mono font-bold">
                Photo #{activeLightboxImg.index} / {mediaInfo.gallery_images.length} • {activeLightboxImg.resolution}
              </span>
              <button
                onClick={() => setLightboxIdx(null)}
                className="w-9 h-9 rounded-full bg-white/15 hover:bg-white/25 flex items-center justify-center text-sm font-bold"
              >
                ✕
              </button>
            </div>

            <div className="flex-1 flex items-center justify-center relative my-3 overflow-hidden" onClick={(e) => e.stopPropagation()}>
              {mediaInfo.gallery_images.length > 1 && (
                <button
                  onClick={() => setLightboxIdx((prev) => (prev === null ? 0 : (prev - 1 + mediaInfo.gallery_images!.length) % mediaInfo.gallery_images!.length))}
                  className="absolute left-1 sm:left-4 z-10 w-10 h-10 rounded-full bg-black/60 hover:bg-black/80 text-white flex items-center justify-center text-lg border border-white/15"
                >
                  ‹
                </button>
              )}

              <img
                src={activeLightboxImg.url}
                alt={activeLightboxImg.title}
                referrerPolicy="no-referrer"
                className="max-h-[72vh] max-w-full rounded-2xl object-contain shadow-2xl"
              />

              {mediaInfo.gallery_images.length > 1 && (
                <button
                  onClick={() => setLightboxIdx((prev) => (prev === null ? 0 : (prev + 1) % mediaInfo.gallery_images!.length))}
                  className="absolute right-1 sm:right-4 z-10 w-10 h-10 rounded-full bg-black/60 hover:bg-black/80 text-white flex items-center justify-center text-lg border border-white/15"
                >
                  ›
                </button>
              )}
            </div>

            <div className="max-w-xs w-full mx-auto overflow-visible" onClick={(e) => e.stopPropagation()}>
              <AuraButton
                label={downloadingImgId === activeLightboxImg.id ? 'Saving Original...' : 'Save Original Photo'}
                disabled={downloadingImgId === activeLightboxImg.id}
                compactHeight={68}
                fontSizePx={14}
                onClick={() => handleDownloadSingleImage(activeLightboxImg)}
              />
            </div>
          </motion.div>
        )}
      </AnimatePresence>

      {/* ── Mobile Header ────────────────────────────────────── */}
      <header className={`sticky top-0 z-30 backdrop-blur-md border-b-2 px-4 py-2.5 transition-colors ${
        darkTheme ? 'bg-[#0B0D17]/92 border-white/12' : 'bg-[#F6F1E7]/92 border-[#17121F]/15'
      }`}>
        <div className="max-w-xl mx-auto flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <div className={`w-9 h-9 rounded-xl bg-[#17121F] text-white flex items-center justify-center font-bold border-2 border-[#E8194A] ${
              darkTheme ? 'shadow-[0_2px_0_#05060C]' : 'shadow-[0_2px_0_#17121F]'
            }`}>
              <svg className="w-4 h-4 text-[#E8194A]" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.5}>
                <path strokeLinecap="round" strokeLinejoin="round" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
              </svg>
            </div>
            <div>
              <h1 className="font-display font-extrabold text-sm leading-tight flex items-center gap-1.5">
                All-in-One Downloader
                <span className="text-[9.5px] px-1.5 py-0.5 bg-[#E8194A]/15 text-[#E8194A] border border-[#E8194A]/30 font-mono rounded-md font-bold">
                  {auraElement.toUpperCase()}
                </span>
              </h1>
              <p className="text-[10px] text-neutral-400 font-medium">Up to 4K • Video, Audio & Albums</p>
            </div>
          </div>

          <div className="flex items-center gap-1.5">
            {tgUser?.first_name && (
              <span className="hidden sm:inline-block px-2 py-0.5 bg-blue-500/10 text-blue-500 border border-blue-500/20 rounded-full text-[10px] font-bold">
                👋 {tgUser.first_name}
              </span>
            )}
            <button
              type="button"
              onClick={() => setDarkTheme((d) => !d)}
              title={darkTheme ? 'Switch to Paper Light theme' : 'Switch to Midnight Dark theme'}
              className={`w-8 h-8 rounded-xl border-2 flex items-center justify-center text-xs transition cursor-pointer active:translate-y-0.5 ${
                darkTheme
                  ? 'bg-[#15192B] text-amber-300 border-white/15 shadow-[0_2px_0_#05060C] hover:border-[#E8194A]'
                  : 'bg-white text-[#17121F] border-[#17121F] shadow-[0_2px_0_#17121F] hover:border-[#E8194A]'
              }`}
            >
              {darkTheme ? '☀️' : '🌙'}
            </button>
            <button
              type="button"
              onClick={() => setShowFxStudio((prev) => !prev)}
              className={`px-2.5 py-1 rounded-xl text-[10.5px] font-bold font-mono border-2 transition cursor-pointer active:translate-y-0.5 ${
                showFxStudio
                  ? 'bg-[#E8194A] text-white border-[#17121F] shadow-[0_2px_0_#17121F]'
                  : darkTheme
                  ? 'bg-[#15192B] text-[#F4F2FC] border-white/15 shadow-[0_2px_0_#05060C] hover:border-[#E8194A]'
                  : 'bg-white text-[#17121F] border-[#17121F] shadow-[0_2px_0_#17121F] hover:border-[#E8194A]'
              }`}
            >
              ⚔️ Aura FX
            </button>
          </div>
        </div>
      </header>

      {/* ── Main Scrollable Body ─────────────────────────────── */}
      <main className="max-w-xl mx-auto w-full px-4 pt-3.5 space-y-3.5 flex-1 overflow-visible">
        <MarqueeLogos onSelect={handleCategorySelect} dark={darkTheme} />

        {/* ── Collapsible Aura Clash Studio Controls (<aura-radio> & <aura-toggle>) ── */}
        <AnimatePresence>
          {showFxStudio && (
            <motion.div
              initial={{ opacity: 0, y: -8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -8 }}
              className={`rounded-2xl border-2 p-3.5 sm:p-4 space-y-2.5 overflow-visible ${cardSurface}`}
            >
              <div className="flex items-center justify-between flex-wrap gap-2">
                <div>
                  <h3 className="font-display font-extrabold text-xs flex items-center gap-1.5">
                    <span>⚔️</span> Aura Clash FX Studio
                  </h3>
                  <p className="text-[10px] text-neutral-400">Tune element shaders, Midnight theme & motion</p>
                </div>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    onClick={() => setAnimeMotionTwos((v) => !v)}
                    className={`px-2.5 py-1 rounded-lg text-[10px] font-bold border transition ${
                      animeMotionTwos ? 'bg-[#FFBE2E] text-[#17121F] border-[#17121F]' : 'border-neutral-500/30 text-neutral-400 hover:border-[#E8194A]'
                    }`}
                  >
                    {animeMotionTwos ? '🎞️ 12fps On Twos' : '✨ Smooth 60fps'}
                  </button>
                  <button
                    type="button"
                    onClick={() => setSoundMuted((m) => !m)}
                    className={`px-2.5 py-1 rounded-lg text-[10px] font-bold border transition ${
                      soundMuted ? 'border-red-500/40 text-red-400' : 'border-emerald-500/40 text-emerald-500'
                    }`}
                  >
                    {soundMuted ? '🔇 Muted' : '🔊 SFX On'}
                  </button>
                </div>
              </div>

              <div className={`space-y-3 pt-2.5 border-t border-dashed overflow-visible ${
                darkTheme ? 'border-white/12' : 'border-[#17121F]/15'
              }`}>
                <AuraRadio
                  value={auraElement}
                  label="Element Affinity"
                  onChange={setAuraElement}
                />
                <div className={`flex items-center justify-between px-3 py-1.5 rounded-xl border overflow-visible ${subSurface}`}>
                  <div className="min-w-0 pr-2">
                    <div className="text-[11px] font-display font-extrabold">Midnight Theme</div>
                    <div className="text-[10px] text-neutral-400">Switch between Dojo Paper & Dark Canvas</div>
                  </div>
                  <div className="flex-shrink-0 overflow-visible">
                    <AuraToggle
                      label="Midnight"
                      checked={darkTheme}
                      onChange={setDarkTheme}
                    />
                  </div>
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* ── Unified Primary Command Console (<aura-input> + <aura-slider> + <aura-button> + <aura-hold>) ── */}
        <div
          id="url-input-card"
          className={`rounded-2xl border-2 p-4 sm:p-5 space-y-3 overflow-visible transition-all ${cardSurface} ${
            isBoxGlow ? 'ring-2 ring-[#E8194A]' : ''
          }`}
        >
          <div className="flex items-center justify-between">
            <label className="text-[11px] font-display font-extrabold text-neutral-400 uppercase tracking-wider flex items-center gap-1.5">
              <span className="w-1.5 h-1.5 rounded-full bg-[#E8194A]" />
              <span>Paste Media Link</span>
            </label>
            <div className="flex items-center gap-3">
              {urlInput && (
                <button
                  onClick={() => {
                    setUrlInput('')
                    setFetchError(null)
                  }}
                  className="text-[11px] font-bold text-neutral-400 hover:text-[#E8194A]"
                >
                  Clear
                </button>
              )}
              <button
                onClick={handlePaste}
                className="text-[11px] font-display font-extrabold text-[#E8194A] hover:underline flex items-center gap-1 active:scale-95 cursor-pointer"
              >
                <span>📋</span> Paste & Fetch
              </button>
            </div>
          </div>

          <AuraInput
            value={urlInput}
            placeholder={placeholder}
            label="Media Link"
            apiRef={inputApiRef}
            onChange={(val) => setUrlInput(val)}
            onSubmit={(submitted) => handleFetch(submitted)}
          />

          {/* Integrated Quality vs Speed Beam Clash (<aura-slider value="50" label="Balance">) */}
          <div
            id="aura-slider-card"
            className={`pt-2.5 border-t border-dashed overflow-visible ${
              darkTheme ? 'border-white/12' : 'border-[#17121F]/15'
            }`}
          >
            <div className="flex items-center justify-between flex-wrap gap-1.5">
              <div className="flex items-center gap-2 min-w-0">
                <span className="text-[10.5px] font-display font-extrabold text-neutral-400 uppercase tracking-wider flex-shrink-0">
                  Beam Balance:
                </span>
                <p className="text-[11.5px] font-bold truncate">{balanceMeta.desc}</p>
              </div>
              <span className="px-2 py-0.5 rounded-md bg-[#E8194A]/12 text-[#E8194A] font-mono text-[10px] font-extrabold border border-[#E8194A]/30">
                {balanceMeta.tag} ({powerBalance}%)
              </span>
            </div>

            <AuraSlider
              value={powerBalance}
              label="Balance"
              onInput={handleSliderInput}
              onChange={handleSliderChange}
            />
          </div>

          <AuraButton
            label={isFetching ? 'Extracting Stream...' : 'Fetch Media'}
            disabled={isFetching || !urlInput.trim()}
            apiRef={fetchBtnApiRef}
            compactHeight={54}
            fontSizePx={15}
            onClick={() => handleFetch()}
          />

          {/* Recent Links Tray + Compact Hold-to-Clear (<aura-hold>) */}
          {recentLinks.length > 0 && !isFetching && (
            <div className={`pt-2.5 border-t border-dashed flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 overflow-visible ${
              darkTheme ? 'border-white/12' : 'border-[#17121F]/15'
            }`}>
              <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5 flex-1 min-w-0">
                <span className="text-[10px] font-bold text-neutral-400 flex-shrink-0">Recent:</span>
                {recentLinks.map((item) => {
                  const icon = PLATFORM_ICONS[item.platformId]?.emoji || '🌐'
                  return (
                    <button
                      key={item.url}
                      onClick={() => handleFetch(item.url)}
                      className={`flex items-center gap-1 px-2.5 py-1 rounded-lg border text-[10px] font-semibold flex-shrink-0 transition active:scale-95 ${
                        darkTheme
                          ? 'bg-[#101322] border-white/12 hover:border-[#E8194A] text-neutral-200'
                          : 'bg-[#EFE8DA] border-[#17121F]/20 hover:border-[#E8194A] text-[#17121F]'
                      }`}
                    >
                      <span>{icon}</span>
                      <span className="max-w-[110px] truncate">{item.title}</span>
                    </button>
                  )
                })}
              </div>
              <div className="flex-shrink-0 self-end sm:self-center overflow-visible">
                <AuraHold label="Hold to Clear" onConfirm={handleClearRecentHistory} />
              </div>
            </div>
          )}
        </div>

        {/* ── Inline Diagnostic Error Card ──────────────────────── */}
        <AnimatePresence>
          {fetchError && !isFetching && (
            <motion.div
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: 10 }}
              className="bg-red-50/95 border border-red-200 rounded-[22px] p-4 space-y-2.5 text-red-900 overflow-visible"
            >
              <div className="flex items-start gap-2.5">
                <span className="text-lg">⚠️</span>
                <div className="flex-1 min-w-0">
                  <h4 className="font-display font-bold text-xs">Could not extract link</h4>
                  <p className="text-[11px] text-red-700 mt-0.5 leading-relaxed">{fetchError}</p>
                </div>
              </div>
              <div className="flex items-center gap-2 pt-1 overflow-visible">
                <div className="w-32">
                  <AuraButton label="Retry" compactHeight={60} fontSizePx={13} onClick={() => handleFetch()} />
                </div>
                {urlInput.trim().startsWith('http') && (
                  <a
                    href={urlInput.trim()}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="px-3 py-2 bg-white border border-red-200 text-red-800 rounded-xl text-[11px] font-bold hover:bg-red-100/50 transition"
                  >
                    Open Original Post ↗
                  </a>
                )}
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        {/* ── Animated Extraction Loader ────────────────────────── */}
        <AnimatePresence>
          {isFetching && <FetchingLoader dark={darkTheme} />}
        </AnimatePresence>

        {/* ── Extracted Media Details Card ──────────────────────── */}
        <AnimatePresence>
          {mediaInfo && !isFetching && (
            <motion.div
              initial={{ opacity: 0, y: 15 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: 15 }}
              className={`rounded-2xl border-2 p-4 sm:p-5 space-y-3.5 overflow-visible ${cardSurface}`}
            >
              {/* Platform header */}
              <div className="flex items-center justify-between flex-wrap gap-2">
                <div className="flex items-center gap-1.5">
                  <span className={`inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-white text-[11px] font-bold border border-[#17121F] shadow-[0_2px_0_#17121F] bg-gradient-to-r ${platformStyle.gradient}`}>
                    <span>{platformStyle.emoji}</span>
                    <span>{platform?.name || 'Media'}</span>
                  </span>
                  {mediaInfo.gallery_images && mediaInfo.gallery_images.length > 1 ? (
                    <span className="px-2 py-0.5 rounded-full bg-blue-500/10 text-blue-500 border border-blue-500/20 text-[10px] font-bold">
                      📸 {mediaInfo.gallery_images.length} Photos
                    </span>
                  ) : mediaInfo.is_image_only ? (
                    <span className="px-2 py-0.5 rounded-full bg-purple-500/10 text-purple-500 border border-purple-500/20 text-[10px] font-bold">
                      📸 Image Post
                    </span>
                  ) : null}
                </div>

                {mediaInfo.webpage_url && (
                  <a
                    href={mediaInfo.webpage_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="text-[11px] font-semibold text-neutral-400 hover:text-[#E8194A] flex items-center gap-1 underline"
                  >
                    <span>Original</span>
                    <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={2}>
                      <path strokeLinecap="round" strokeLinejoin="round" d="M7 17L17 7M17 7H7M17 7V17" />
                    </svg>
                  </a>
                )}
              </div>

              {/* Media Preview Box */}
              <div className={`flex gap-3.5 p-2.5 border rounded-xl items-center ${subSurface}`}>
                {mediaInfo.thumbnail && (
                  <button
                    type="button"
                    onClick={() => (mediaInfo.gallery_images?.length ? setLightboxIdx(0) : null)}
                    className="w-24 h-18 rounded-lg overflow-hidden border border-[#17121F]/20 flex-shrink-0 relative bg-neutral-900 flex items-center justify-center group"
                  >
                    <img
                      src={mediaInfo.thumbnail}
                      alt={mediaInfo.title}
                      referrerPolicy="no-referrer"
                      className="w-full h-full object-cover"
                    />
                    {mediaInfo.duration_formatted && mediaInfo.duration_formatted !== '0:00' && (
                      <span className="absolute bottom-1 right-1 px-1 py-0.2 bg-black/80 text-white font-mono text-[9px] rounded font-bold">
                        {mediaInfo.duration_formatted}
                      </span>
                    )}
                  </button>
                )}
                <div className="flex-1 min-w-0 space-y-1">
                  <h3 className="font-display font-bold text-xs line-clamp-2 leading-tight">
                    {mediaInfo.title}
                  </h3>
                  <p className="text-[11px] text-neutral-400 truncate">
                    By: <strong className={darkTheme ? 'text-white' : 'text-[#17121F]'}>{mediaInfo.channel}</strong>
                  </p>
                </div>
              </div>

              {/* Copy Normalized Link (<aura-copy>) */}
              {mediaInfo.webpage_url && (
                <div className="overflow-visible">
                  <AuraCopy
                    text={mediaInfo.webpage_url}
                    onCopied={() => toast.success('Source URL copied!', { icon: '⚡' })}
                  />
                </div>
              )}

              {/* Live Super Meter Job Progress (<aura-meter>) */}
              {(isDownloading || downloadingAll) && jobProgress && (
                <div className="space-y-1 overflow-visible">
                  <div className="flex items-center justify-between text-[11px] font-bold px-1">
                    <span className="truncate pr-2">{jobProgress.stage}</span>
                    <span className="font-mono text-[#E8194A] flex-shrink-0">
                      {jobProgress.downloadedMb > 0
                        ? `${jobProgress.downloadedMb.toFixed(1)} MB`
                        : `${Math.round(jobProgress.percent)}%`}
                      {jobProgress.speedText ? ` • ${jobProgress.speedText}` : ''}
                    </span>
                  </div>
                  <AuraMeter value={jobProgress.percent} label="Download Power Charge" />
                </div>
              )}

              {/* TeraBox Fast Download Direct Card */}
              {platform?.id === 'terabox' && (
                <div className="p-3 bg-blue-500/10 border border-blue-500/20 rounded-xl flex items-center justify-between">
                  <div className="flex items-center gap-2">
                    <span className="text-sm">☁️</span>
                    <div>
                      <div className="text-[11px] font-display font-bold">TeraBox Cloud Media</div>
                      <div className="text-[10px] text-blue-500">Direct server stream ready for device save</div>
                    </div>
                  </div>
                  <span className="text-[10px] font-mono font-bold bg-blue-500/20 text-blue-500 px-2.5 py-1 rounded-full">
                    Direct
                  </span>
                </div>
              )}

              {/* Stance Output Format Switcher (<aura-tabs>) */}
              <div className="space-y-1 overflow-visible">
                <label className="text-[11px] font-display font-extrabold text-neutral-400 uppercase tracking-wider">
                  Select Format Stance:
                </label>
                <AuraTabs
                  tabs="🎬 Video|🎵 Audio|📸 Image"
                  panels={[
                    hasVideo ? `${mediaInfo.video_qualities.length} MP4 streams available (up to 4K)` : 'No video stream — switch to Image/Audio',
                    hasAudio ? `${mediaInfo.audio_qualities.length} Studio audio formats (320kbps / WAV)` : 'No audio track detected',
                    hasImages ? `${mediaInfo.gallery_images?.length || mediaInfo.image_qualities?.length || 1} uncompressed high-res asset(s)` : 'No photo asset detected',
                  ].join('|')}
                  selectedIndex={activeTabIdx}
                  onSelect={handleTabSelect}
                />
              </div>

              {/* Resolution Options Grid */}
              <div className="space-y-2">
                <label className="text-[11px] font-display font-extrabold text-neutral-400 uppercase tracking-wider">
                  {mediaType === 'video' ? 'Video Resolution:' : mediaType === 'audio' ? 'Audio Bitrate:' : 'Quality:'}
                </label>
                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2">
                  {mediaType === 'video' &&
                    mediaInfo.video_qualities.map((q) => {
                      const qVal = q.resolution.replace('p', '').replace('Best', '9999')
                      const isSel = selectedQuality === qVal
                      const is4K = q.height >= 2160
                      const isHD = q.height >= 1080
                      return (
                        <button
                          key={q.resolution}
                          onClick={() => {
                            setSelectedQuality(qVal)
                            setPowerBalance(q.height >= 1080 ? 92 : q.height >= 720 ? 50 : 20)
                          }}
                          className={`p-2.5 rounded-xl border-2 text-left transition-all ${
                            isSel
                              ? 'bg-[#17121F] text-white border-[#E8194A] shadow-[0_3px_0_#E8194A]'
                              : `${subSurface}`
                          }`}
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-display font-bold text-xs">{q.resolution}</span>
                            {is4K && (
                              <span className={`text-[8px] px-1 py-0.2 rounded font-bold ${isSel ? 'bg-amber-400/30 text-amber-200' : 'bg-amber-100 text-amber-700'}`}>
                                4K
                              </span>
                            )}
                            {isHD && !is4K && (
                              <span className={`text-[8px] px-1 py-0.2 rounded font-bold ${isSel ? 'bg-blue-400/30 text-blue-200' : 'bg-blue-100 text-blue-700'}`}>
                                HD
                              </span>
                            )}
                          </div>
                          <span className="text-[10px] mt-0.5 block text-neutral-400">
                            {q.filesize_mb > 0 ? `~${q.filesize_mb} MB` : 'MP4'}
                          </span>
                        </button>
                      )
                    })}

                  {mediaType === 'audio' &&
                    mediaInfo.audio_qualities.map((q) => {
                      const qVal = q.format === 'wav' ? 'wav' : q.bitrate.replace('kbps', '')
                      const isSel = selectedQuality === qVal
                      return (
                        <button
                          key={q.quality_label}
                          onClick={() => {
                            setSelectedQuality(qVal)
                            setPowerBalance(qVal === 'wav' ? 95 : qVal === '320' ? 50 : 25)
                          }}
                          className={`p-2.5 rounded-xl border-2 text-left transition-all ${
                            isSel ? 'bg-[#17121F] text-white border-[#E8194A] shadow-[0_3px_0_#E8194A]' : `${subSurface}`
                          }`}
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-display font-bold text-xs uppercase">{q.format}</span>
                            <span className={`text-[9px] px-1 py-0.2 rounded font-bold ${isSel ? 'bg-white/20' : 'bg-neutral-500/20'}`}>
                              {q.bitrate}
                            </span>
                          </div>
                          <span className="text-[10px] mt-0.5 truncate block text-neutral-400">
                            {q.quality_label}
                          </span>
                        </button>
                      )
                    })}

                  {mediaType === 'image' &&
                    mediaInfo.image_qualities &&
                    mediaInfo.image_qualities.map((img) => {
                      const isSel = selectedQuality === img.format_id
                      return (
                        <button
                          key={img.format_id}
                          onClick={() => setSelectedQuality(img.format_id)}
                          className={`p-2.5 rounded-xl border-2 text-left transition-all ${
                            isSel ? 'bg-[#17121F] text-white border-[#E8194A] shadow-[0_3px_0_#E8194A]' : `${subSurface}`
                          }`}
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-display font-bold text-xs">{img.resolution}</span>
                            <span className={`text-[9px] px-1 py-0.2 rounded font-bold uppercase ${isSel ? 'bg-white/20' : 'bg-neutral-500/20'}`}>
                              {img.ext}
                            </span>
                          </div>
                          <span className="text-[10px] mt-0.5 truncate block text-neutral-400">
                            {img.quality_label || 'Original Photo'}
                          </span>
                        </button>
                      )
                    })}
                </div>
              </div>

              {/* ── Multi-Image Album Gallery Grid ──────────────── */}
              {mediaInfo.gallery_images && mediaInfo.gallery_images.length > 1 && (
                <div className={`pt-4 border-t border-dashed space-y-3 overflow-visible ${darkTheme ? 'border-white/12' : 'border-[#17121F]/15'}`}>
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <div>
                      <h4 className="font-display font-bold text-xs flex items-center gap-1.5">
                        <span>📸</span> Album Gallery ({mediaInfo.gallery_images.length} Photos)
                      </h4>
                      <p className="text-[10px] text-neutral-400">Tap any photo to zoom or batch save as ZIP</p>
                    </div>

                    <div className="w-40 overflow-visible">
                      <AuraButton
                        label={downloadingAll ? `${Math.round(jobProgress?.percent || 0)}% ZIP` : 'Save All (ZIP)'}
                        disabled={downloadingAll || downloadingImgId !== null || isDownloading}
                        apiRef={zipBtnApiRef}
                        compactHeight={48}
                        fontSizePx={12}
                        onClick={handleDownloadAlbumZip}
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                    {mediaInfo.gallery_images.map((img, idx) => {
                      const isDownloadingThis = downloadingImgId === img.id
                      return (
                        <div
                          key={img.id}
                          className={`border rounded-xl p-2 flex flex-col justify-between space-y-2 ${subSurface}`}
                        >
                          <button
                            type="button"
                            onClick={() => setLightboxIdx(idx)}
                            className="relative aspect-[3/4] rounded-lg overflow-hidden bg-neutral-900 flex items-center justify-center group cursor-pointer"
                          >
                            <img
                              src={img.preview_url || img.url}
                              alt={img.title}
                              loading="lazy"
                              referrerPolicy="no-referrer"
                              className="w-full h-full object-cover transition-transform duration-300 group-hover:scale-105"
                            />
                            <span className="absolute top-1.5 left-1.5 px-1.5 py-0.2 bg-black/80 text-white text-[9px] font-mono font-bold rounded">
                              #{img.index}
                            </span>
                            <span className="absolute top-1.5 right-1.5 px-1.5 py-0.2 bg-emerald-500/90 text-white text-[8px] font-bold rounded uppercase">
                              {img.ext}
                            </span>
                          </button>

                          <button
                            onClick={() => handleDownloadSingleImage(img)}
                            disabled={isDownloadingThis || downloadingAll}
                            className="w-full py-1.5 bg-[#17121F] text-white border border-[#17121F] hover:bg-[#E8194A] disabled:opacity-50 rounded-lg text-[11px] font-display font-bold transition-all flex items-center justify-center gap-1 shadow-[0_2px_0_#17121F] active:translate-y-0.5"
                          >
                            {isDownloadingThis ? (
                              <span>Saving...</span>
                            ) : (
                              <>
                                <svg className="w-3 h-3" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={2}>
                                  <path strokeLinecap="round" strokeLinejoin="round" d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
                                </svg>
                                <span>Save</span>
                              </>
                            )}
                          </button>
                        </div>
                      )
                    })}
                  </div>
                </div>
              )}
            </motion.div>
          )}
        </AnimatePresence>

        {/* ── Sliding Banner Section (Carousel) ───────────────── */}
        <SlidingBanner onSelectType={(type, prompt) => handleCategorySelect(type, prompt || 'Paste your link...')} dark={darkTheme} />

        {/* ── Category Cards Grid ──────────────────────────────── */}
        <CategoryCards onSelect={(type, prompt) => handleCategorySelect(type, prompt)} dark={darkTheme} />
      </main>

      {/* ── Mobile Sticky Bottom Action Bar (<aura-button>) ───── */}
      {mediaInfo && (
        <div className={`fixed bottom-0 left-0 right-0 backdrop-blur-md border-t-2 px-4 py-2 safe-bottom z-40 overflow-visible ${
          darkTheme ? 'bg-[#0B0D17]/95 border-white/15' : 'bg-[#F6F1E7]/95 border-[#17121F]/20'
        }`}>
          <div className="max-w-xl mx-auto flex items-center gap-3 overflow-visible">
            <div className="flex-1 min-w-0">
              <span className="text-[10px] text-neutral-400 font-bold uppercase tracking-wider block">
                {isDownloading && jobProgress ? jobProgress.stage : 'Selected Output'}
              </span>
              <p className="text-xs font-display font-bold truncate">
                {platform?.name} {mediaType.toUpperCase()} ({selectedQuality === '9999' ? 'Best' : selectedQuality}
                {mediaType === 'video' && selectedQuality !== '9999' ? 'p' : mediaType === 'audio' ? 'kbps' : ''})
              </p>
            </div>

            <div className="w-44 sm:w-52 flex-shrink-0 overflow-visible">
              {mediaInfo.is_multi_image && !hasVideo && mediaInfo.gallery_images && mediaInfo.gallery_images.length > 1 ? (
                <AuraButton
                  label={downloadingAll ? `${Math.round(jobProgress?.percent || 0)}% ZIP` : `All (${mediaInfo.gallery_images.length}) ZIP`}
                  disabled={downloadingAll || isDownloading}
                  apiRef={zipBtnApiRef}
                  compactHeight={50}
                  fontSizePx={13}
                  onClick={handleDownloadAlbumZip}
                />
              ) : (
                <AuraButton
                  label={isDownloading ? `${Math.round(jobProgress?.percent || 0)}% Charging` : 'Download'}
                  disabled={isDownloading || downloadingAll}
                  apiRef={mainDlBtnApiRef}
                  compactHeight={50}
                  fontSizePx={14}
                  onClick={handleDownloadMain}
                />
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
