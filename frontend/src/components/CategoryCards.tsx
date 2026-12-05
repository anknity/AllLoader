import React from 'react'

interface CategoryCardsProps {
  onSelect: (type: 'video' | 'audio' | 'image' | 'cloud', promptText: string) => void
  dark?: boolean
}

export const CategoryCards: React.FC<CategoryCardsProps> = ({ onSelect, dark = false }) => {
  const categories = [
    {
      id: 'video',
      title: 'Video',
      subtitle: 'YouTube, Reels, TikTok',
      badge: '4K Ultra HD',
      type: 'video' as const,
      prompt: 'Paste a Video link (YouTube, Instagram Reel, TikTok, Facebook, Twitter)...',
      iconBg: 'bg-[#10B981]', // Emerald / green
      icon: (
        <svg className="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M15 10l4.553-2.276A1 1 0 0121 8.618v6.764a1 1 0 01-1.447.894L15 14M5 18h8a2 2 0 002-2V8a2 2 0 00-2-2H5a2 2 0 00-2 2v8a2 2 0 002 2z" />
        </svg>
      ),
    },
    {
      id: 'audio',
      title: 'Audio',
      subtitle: 'MP3, 320kbps, WAV',
      badge: 'Studio Audio',
      type: 'audio' as const,
      prompt: 'Paste an Audio or Video link to extract MP3 (SoundCloud, YouTube, Podcasts)...',
      iconBg: 'bg-[#C026D3]', // Magenta / purple
      icon: (
        <svg className="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M9 19V6l12-3v13M9 19c0 1.105-1.343 2-3 2s-3-.895-3-2 1.343-2 3-2 3 .895 3 2zm12-3c0 1.105-1.343 2-3 2s-3-.895-3-2 1.343-2 3-2 3 .895 3 2zM9 10l12-3" />
        </svg>
      ),
    },
    {
      id: 'cloud',
      title: 'Cloud Media',
      subtitle: 'TeraBox, Reddit, Vimeo',
      badge: 'Unlimited GB',
      type: 'cloud' as const,
      prompt: 'Paste a Cloud Storage or Social link (TeraBox, Reddit, Vimeo, Dailymotion)...',
      iconBg: 'bg-[#FF4D26]', // Coral / orange
      icon: (
        <svg className="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M3 15a4 4 0 004 4h9a5 5 0 10-.1-9.999 5.002 5.002 0 00-9.78 2.096A4.001 4.001 0 003 15z" />
        </svg>
      ),
    },
    {
      id: 'image',
      title: 'Images',
      subtitle: 'Pinterest, Carousels',
      badge: 'Original HD',
      type: 'image' as const,
      prompt: 'Paste a Pinterest Pin, Instagram Photo Carousel, or Twitter photo link...',
      iconBg: 'bg-[#3B82F6]', // Electric Blue
      icon: (
        <svg className="w-5 h-5 text-white" fill="none" stroke="currentColor" viewBox="0 0 24 24" strokeWidth={2}>
          <path strokeLinecap="round" strokeLinejoin="round" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
        </svg>
      ),
    },
  ]

  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between px-1">
        <label className="text-[11px] font-display font-bold text-neutral-400 uppercase tracking-wider">
          Download by Category:
        </label>
        <span className="text-[10px] text-neutral-400 font-medium">Tap to paste</span>
      </div>

      <div className="grid grid-cols-2 gap-3">
        {categories.map((cat) => (
          <button
            key={cat.id}
            onClick={() => onSelect(cat.type, cat.prompt)}
            className={`group relative border-2 rounded-2xl p-3.5 text-left transition-all hover:-translate-y-0.5 active:translate-y-0.5 flex flex-col justify-between overflow-hidden ${
              dark
                ? 'bg-[#15192B] border-white/15 shadow-[0_3px_0_#05060C] hover:border-[#E8194A]'
                : 'bg-white border-[#17121F] shadow-[0_3px_0_#17121F] hover:border-[#E8194A]'
            }`}
          >
            {/* Top Row: Floating Icon & Info Badge */}
            <div className="flex items-center justify-between">
              <div
                className={`w-10 h-10 rounded-xl ${cat.iconBg} border-2 border-[#17121F] flex items-center justify-center shadow-[0_2px_0_#17121F] transition-transform group-hover:scale-105`}
              >
                {cat.icon}
              </div>
              <span className={`text-[10px] font-mono font-bold px-2 py-0.5 rounded-full border ${
                dark
                  ? 'bg-[#101322] text-neutral-300 border-white/15'
                  : 'bg-[#EFE8DA] text-[#17121F] border-[#17121F]/20'
              }`}>
                {cat.badge}
              </span>
            </div>

            {/* Bottom Row: Title and Subtitle */}
            <div className="mt-3 space-y-0.5">
              <h4 className={`font-display font-extrabold text-sm group-hover:text-[#E8194A] transition-colors flex items-center justify-between ${
                dark ? 'text-[#F4F2FC]' : 'text-[#17121F]'
              }`}>
                <span>{cat.title}</span>
                <span className="opacity-0 group-hover:opacity-100 transition-opacity text-xs text-[#E8194A]">
                  →
                </span>
              </h4>
              <p className="text-[10px] text-neutral-400 font-medium truncate">
                {cat.subtitle}
              </p>
            </div>
          </button>
        ))}
      </div>
    </div>
  )
}

