import React, { useState, useRef, memo } from 'react';
import { Link } from 'react-router-dom';
import { Play, Star, Bookmark, BookmarkCheck } from 'lucide-react';
import { api, getCoverUrl, buildDetailUrl, getYear } from '../lib/api';
import { storage } from '../lib/storage';

const MediaCard = memo(function MediaCard({ item, compact = false, rank = null }) {
  if (!item) return null;
  const title = item.title || 'Untitled';
  const cover = getCoverUrl(item);
  const year = getYear(item);
  const rating = item.imdbRatingValue || '7.5';
  const isTv = Number(item.subjectType) === 2;
  const isComingSoon = item.hasResource === false;
  const href = buildDetailUrl(item);

  const [imgLoaded, setImgLoaded] = useState(false);
  const [saved, setSaved] = useState(() => storage.isInWatchlist(item.subjectId));
  const hoverTimerRef = useRef(null);

  const handleMouseEnter = () => {
    // Only prefetch if user genuinely dwells on card (250ms) — never spams API during scrolling!
    hoverTimerRef.current = setTimeout(() => {
      api.prefetchItem(item);
    }, 250);
  };

  const handleMouseLeave = () => {
    clearTimeout(hoverTimerRef.current);
  };

  const handleBookmark = (e) => {
    e.preventDefault();
    e.stopPropagation();
    setSaved(storage.toggleWatchlist(item));
  };

  return (
    <Link
      to={href}
      onMouseEnter={handleMouseEnter}
      onMouseLeave={handleMouseLeave}
      className={`group relative block shrink-0 ${
        rank
          ? 'w-[164px] sm:w-[192px] pl-6 sm:pl-8'
          : compact
          ? 'w-[136px] sm:w-[158px] md:w-[174px]'
          : 'w-full'
      }`}
    >
      {/* Netflix-Style Giant Rank Numeral for Top 10 Row */}
      {rank && (
        <span
          aria-hidden="true"
          style={{
            WebkitTextStroke: '2px rgba(52, 211, 153, 0.55)',
            color: 'rgba(6, 9, 19, 0.85)',
          }}
          className="font-display font-black text-[76px] sm:text-[92px] leading-none absolute left-0 bottom-7 z-0 select-none pointer-events-none group-hover:scale-105 transition-transform"
        >
          {rank}
        </span>
      )}

      <div className="relative z-10 aspect-[2/3] rounded-xl overflow-hidden bg-[#10182b] ring-1 ring-white/10 group-hover:ring-emerald-400/70 group-hover:-translate-y-1 transition-all duration-200 shadow-lg shadow-black/50">
        {!imgLoaded && <div className="absolute inset-0 skeleton-shimmer" />}
        <img
          src={cover}
          alt={title}
          loading="lazy"
          decoding="async"
          onLoad={() => setImgLoaded(true)}
          onError={(e) => {
            e.currentTarget.onerror = null;
            e.currentTarget.src = '/default-cover.png';
            setImgLoaded(true);
          }}
          className={`w-full h-full object-cover group-hover:scale-105 transition-all duration-300 ${
            imgLoaded ? 'opacity-100' : 'opacity-0'
          }`}
        />

        {/* Bottom gradient */}
        <div className="absolute inset-x-0 bottom-0 h-20 bg-gradient-to-t from-black/90 via-black/40 to-transparent pointer-events-none" />

        {/* Top Badges */}
        <div className="absolute top-2 left-2 right-2 flex items-center justify-between gap-1">
          {isComingSoon ? (
            <span className="px-1.5 py-0.5 rounded-md bg-amber-500/90 text-[10px] font-extrabold text-[#160f00] border border-amber-300/60 shadow">
              SOON
            </span>
          ) : (
            <span className="px-1.5 py-0.5 rounded-md bg-black/75 text-[10px] font-extrabold text-emerald-300 border border-emerald-400/35">
              {item.isCam ? 'CAM' : 'HD'}
            </span>
          )}
          <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-md bg-black/75 text-[10px] font-bold text-amber-300">
            <Star className="w-2.5 h-2.5 fill-amber-400 text-amber-400" />
            {rating}
          </span>
        </div>

        {/* Center Play + Quick Bookmark on Hover */}
        <div className="absolute inset-0 bg-black/40 opacity-0 group-hover:opacity-100 transition-opacity duration-200 flex items-center justify-center">
          <div className="w-11 h-11 rounded-full bg-gradient-to-br from-emerald-400 to-cyan-400 text-[#041019] flex items-center justify-center shadow-xl shadow-emerald-500/40 scale-90 group-hover:scale-100 transition-transform">
            <Play className="w-5 h-5 fill-current ml-0.5" />
          </div>
          <button
            type="button"
            onClick={handleBookmark}
            title={saved ? 'Remove from My List' : 'Add to My List'}
            className="absolute bottom-8 right-2 w-7 h-7 rounded-full bg-black/80 hover:bg-emerald-400 hover:text-[#041019] text-white flex items-center justify-center border border-white/15 transition-colors"
          >
            {saved ? <BookmarkCheck className="w-3.5 h-3.5 text-emerald-400" /> : <Bookmark className="w-3.5 h-3.5" />}
          </button>
        </div>

        {/* Bottom Meta */}
        <div className="absolute bottom-2 left-2 right-2 flex items-center justify-between text-[10px] font-semibold text-slate-300">
          <span>{year || '2026'}</span>
          <span className="px-1.5 py-0.5 rounded bg-black/60 text-white/90">
            {isTv ? 'Series' : 'Movie'}
          </span>
        </div>
      </div>

      <h3
        title={title}
        className="relative z-10 mt-2 text-xs sm:text-[13px] font-semibold text-slate-100 group-hover:text-emerald-300 transition-colors line-clamp-1"
      >
        {title}
      </h3>
    </Link>
  );
});

export default MediaCard;

export function MediaCardSkeleton({ compact = false }) {
  return (
    <div className={`shrink-0 ${compact ? 'w-[136px] sm:w-[158px] md:w-[174px]' : 'w-full'}`}>
      <div className="aspect-[2/3] rounded-xl skeleton-shimmer" />
      <div className="h-3.5 w-3/4 rounded mt-2 skeleton-shimmer" />
    </div>
  );
}
