import React, { useState, useEffect } from 'react'
import { motion } from 'framer-motion'

const STATUS_STEPS = [
  'Detecting media source & platform...',
  'Resolving direct video & audio streams...',
  'Extracting highest resolution assets (up to 4K)...',
  'Analyzing photo gallery & uncompressed files...',
]

const PLATFORM_EMOJIS = ['▶️', '📸', '🎵', '📌', '𝕏', '☁️', '🤖']

export const FetchingLoader: React.FC<{ dark?: boolean }> = ({ dark = false }) => {
  const [stepIdx, setStepIdx] = useState(0)
  const [emojiIdx, setEmojiIdx] = useState(0)

  useEffect(() => {
    const stepTimer = setInterval(() => {
      setStepIdx((prev) => (prev + 1) % STATUS_STEPS.length)
    }, 1200)

    const emojiTimer = setInterval(() => {
      setEmojiIdx((prev) => (prev + 1) % PLATFORM_EMOJIS.length)
    }, 600)

    return () => {
      clearInterval(stepTimer)
      clearInterval(emojiTimer)
    }
  }, [])

  return (
    <motion.div
      initial={{ opacity: 0, y: 15 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: 15 }}
      className={`rounded-2xl border-2 p-5 space-y-4 overflow-hidden relative ${
        dark
          ? 'bg-[#15192B] border-white/15 shadow-[0_4px_0_#05060C]'
          : 'bg-white border-[#17121F] shadow-[0_4px_0_#17121F]'
      }`}
    >
      {/* Background Ambient Glow */}
      <div className="absolute -top-10 -right-10 w-36 h-36 bg-[#E8194A]/15 rounded-full blur-3xl pointer-events-none animate-pulse" />
      <div className="absolute -bottom-10 -left-10 w-36 h-36 bg-[#1FC8F0]/15 rounded-full blur-3xl pointer-events-none animate-pulse" />

      {/* Center Radar / Spinning Icon */}
      <div className="flex flex-col items-center justify-center py-3 space-y-3">
        <div className="relative w-18 h-18 flex items-center justify-center">
          {/* Pulsing Outer Rings */}
          <motion.div
            className="absolute inset-0 rounded-full border-2 border-[#E8194A]/40"
            animate={{ scale: [1, 1.35, 1], opacity: [0.8, 0, 0.8] }}
            transition={{ repeat: Infinity, duration: 1.8, ease: 'easeInOut' }}
          />
          <motion.div
            className="absolute inset-0 rounded-full border border-[#1FC8F0]/35"
            animate={{ scale: [1, 1.6, 1], opacity: [0.6, 0, 0.6] }}
            transition={{ repeat: Infinity, duration: 2.4, ease: 'easeInOut', delay: 0.3 }}
          />

          {/* Central Rotating Card */}
          <motion.div
            className="w-13 h-13 rounded-2xl bg-[#17121F] border-2 border-[#E8194A] text-white flex items-center justify-center text-2xl shadow-[0_3px_0_#E8194A] relative z-10"
            animate={{ rotate: [0, 8, -8, 0] }}
            transition={{ repeat: Infinity, duration: 3, ease: 'easeInOut' }}
          >
            <span>{PLATFORM_EMOJIS[emojiIdx]}</span>
          </motion.div>
        </div>

        {/* Dynamic Status Text */}
        <div className="text-center space-y-1">
          <h4 className={`font-display font-extrabold text-sm flex items-center justify-center gap-1.5 ${
            dark ? 'text-[#F4F2FC]' : 'text-[#17121F]'
          }`}>
            <span>Extracting Media</span>
            <span className="flex gap-0.5">
              <motion.span animate={{ opacity: [0, 1, 0] }} transition={{ repeat: Infinity, duration: 1.2, delay: 0 }}>.</motion.span>
              <motion.span animate={{ opacity: [0, 1, 0] }} transition={{ repeat: Infinity, duration: 1.2, delay: 0.2 }}>.</motion.span>
              <motion.span animate={{ opacity: [0, 1, 0] }} transition={{ repeat: Infinity, duration: 1.2, delay: 0.4 }}>.</motion.span>
            </span>
          </h4>
          <p className="text-xs text-neutral-500 font-medium h-4 transition-all duration-300">
            {STATUS_STEPS[stepIdx]}
          </p>
        </div>
      </div>

      {/* Shimmering Skeleton Preview Box */}
      <div className={`p-3 border rounded-xl flex gap-3.5 items-center animate-pulse ${
        dark ? 'bg-[#101322] border-white/12' : 'bg-[#EFE8DA]/75 border-[#17121F]/20'
      }`}>
        <div className={`w-20 h-14 rounded-lg flex-shrink-0 ${dark ? 'bg-white/10' : 'bg-[#17121F]/10'}`} />
        <div className="flex-1 space-y-2">
          <div className={`h-3.5 rounded-md w-3/4 ${dark ? 'bg-white/10' : 'bg-[#17121F]/10'}`} />
          <div className={`h-2.5 rounded-md w-1/2 ${dark ? 'bg-white/[0.06]' : 'bg-[#17121F]/10'}`} />
        </div>
      </div>
    </motion.div>
  )
}

