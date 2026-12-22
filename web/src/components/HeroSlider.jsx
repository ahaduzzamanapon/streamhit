import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { Play, Info, Star, ChevronLeft, ChevronRight, Sparkles } from 'lucide-react';
import { buildDetailUrl, buildWatchUrl, getCoverUrl, getGenreList, getYear } from '../lib/api';

export default function HeroSlider({ banners = [], loading = false }) {
  const [index, setIndex] = useState(0);
  const items = banners.slice(0, 8);

  useEffect(() => {
    if (items.length <= 1) return;
    const t = setInterval(() => setIndex((i) => (i + 1) % items.length), 6000);
    return () => clearInterval(t);
  }, [items.length]);

  // Preload ONLY the next slide image cleanly (never all 10 at once!)
  useEffect(() => {
    if (items.length <= 1) return;
    const nextItem = items[(index + 1) % items.length];
    const nextUrl = nextItem?.image || getCoverUrl(nextItem?.subject || nextItem);
    if (nextUrl) {
      const img = new Image();
      img.src = nextUrl;
    }
  }, [index, items]);

  if (loading && items.length === 0) {
    return (
      <div className="relative w-full h-[52vh] sm:h-[62vh] lg:h-[72vh] min-h-[380px] max-h-[660px] skeleton-shimmer" />
    );
  }

  if (!items.length) return null;

  const active = items[index] || items[0];
  const sub = active.subject || active;
  const title = active.title || sub.title || 'Featured';
  const img = active.image || getCoverUrl(sub);
  const genres = getGenreList(active).slice(0, 3);
  const rating = sub.imdbRatingValue || active.imdbRatingValue || '7.8';
  const year = getYear(active) || '2026';
  const isTv = Number(active.subjectType || sub.subjectType) === 2;

  return (
    <section className="relative w-full h-[54vh] sm:h-[64vh] lg:h-[74vh] min-h-[390px] max-h-[680px] overflow-hidden select-none bg-[#060913]">
      {/* Render ONLY active image (cuts initial hero bandwidth by ~90%!) */}
      <img
        key={img}
        src={img}
        alt={title}
        fetchPriority="high"
        decoding="async"
        onError={(e) => (e.currentTarget.src = '/default-cover.png')}
        className="absolute inset-0 w-full h-full object-cover object-center z-10 transition-opacity duration-500"
      />

      {/* Luxury Cinema Vignettes */}
      <div className="absolute inset-0 z-20 bg-gradient-to-r from-[#060913] via-[#060913]/75 to-transparent" />
      <div className="absolute inset-0 z-20 bg-gradient-to-t from-[#060913] via-[#060913]/25 to-[#060913]/40" />

      {/* Content */}
      <div className="relative z-30 max-w-[1440px] mx-auto h-full px-4 sm:px-6 flex flex-col justify-end pb-10 sm:pb-14">
        <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-6">
          <div className="max-w-2xl">
            <div className="flex flex-wrap items-center gap-2 mb-3">
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-emerald-400/20 border border-emerald-400/40 text-emerald-300 text-xs font-bold">
                <Sparkles className="w-3 h-3" /> Trending #{index + 1}
              </span>
              <span className="px-2.5 py-1 rounded-full bg-white/10 text-xs font-semibold text-white">
                {isTv ? 'TV Series' : 'Movie'}
              </span>
              {genres.slice(0, 2).map((g) => (
                <span key={g} className="px-2.5 py-1 rounded-full bg-white/10 text-xs font-medium text-slate-200">
                  {g}
                </span>
              ))}
            </div>

            <h1 className="font-display font-black text-3xl sm:text-5xl lg:text-6xl text-white leading-[1.06] tracking-tight drop-shadow-lg line-clamp-2">
              {title}
            </h1>

            <div className="flex flex-wrap items-center gap-4 mt-3.5 text-sm font-semibold text-slate-300">
              <span className="inline-flex items-center gap-1 text-amber-400">
                <Star className="w-4 h-4 fill-amber-400" /> {rating}
              </span>
              <span>{year}</span>
              <span className="text-cyan-300 font-bold">Full HD • 1080p</span>
              {sub.countryName && <span className="text-slate-400">{sub.countryName}</span>}
            </div>

            <div className="flex flex-wrap items-center gap-3 mt-5">
              <Link
                to={buildWatchUrl(active, isTv ? 1 : null, isTv ? 1 : null)}
                className="inline-flex items-center gap-2 px-6 sm:px-7 py-3 rounded-full bg-gradient-to-r from-emerald-400 to-cyan-400 text-[#041019] font-extrabold text-sm sm:text-base shadow-xl shadow-emerald-500/30 hover:brightness-110 active:scale-95 transition-all"
              >
                <Play className="w-5 h-5 fill-current" /> Watch Now
              </Link>
              <Link
                to={buildDetailUrl(active)}
                className="inline-flex items-center gap-2 px-5 sm:px-6 py-3 rounded-full bg-white/10 hover:bg-white/20 border border-white/15 text-white font-bold text-sm sm:text-base transition-all"
              >
                <Info className="w-4 h-4" /> Details
              </Link>
            </div>
          </div>

          {/* Prime/Hotstar-Style Mini Thumbnail Strip (Desktop) */}
          {items.length > 1 && (
            <div className="hidden lg:flex items-center gap-2 bg-[#060913]/80 border border-white/10 rounded-2xl p-2">
              {items.slice(0, 6).map((b, i) => {
                const thumb = b.image || getCoverUrl(b.subject || b);
                const activeThumb = i === index;
                return (
                  <button
                    key={`${b.subjectId}-${i}`}
                    type="button"
                    onClick={() => setIndex(i)}
                    title={b.title}
                    className={`relative w-16 h-10 rounded-lg overflow-hidden transition-all ${
                      activeThumb
                        ? 'ring-2 ring-emerald-400 scale-105 opacity-100'
                        : 'opacity-50 hover:opacity-90'
                    }`}
                  >
                    <img
                      src={thumb}
                      alt={b.title || ''}
                      loading="lazy"
                      decoding="async"
                      className="w-full h-full object-cover"
                    />
                  </button>
                );
              })}
              <div className="flex flex-col gap-1 pl-1">
                <button
                  type="button"
                  aria-label="Previous"
                  onClick={() => setIndex((i) => (i - 1 + items.length) % items.length)}
                  className="w-6 h-5 rounded bg-white/10 hover:bg-white/20 flex items-center justify-center text-white"
                >
                  <ChevronLeft className="w-3.5 h-3.5" />
                </button>
                <button
                  type="button"
                  aria-label="Next"
                  onClick={() => setIndex((i) => (i + 1) % items.length)}
                  className="w-6 h-5 rounded bg-white/10 hover:bg-white/20 flex items-center justify-center text-white"
                >
                  <ChevronRight className="w-3.5 h-3.5" />
                </button>
              </div>
            </div>
          )}
        </div>

        {/* Mobile Dots */}
        {items.length > 1 && (
          <div className="mt-5 flex lg:hidden items-center gap-1.5">
            {items.map((_, i) => (
              <button
                key={i}
                aria-label={`Slide ${i + 1}`}
                onClick={() => setIndex(i)}
                className={`h-1.5 rounded-full transition-all duration-300 ${
                  i === index ? 'w-7 bg-emerald-400' : 'w-2 bg-white/30'
                }`}
              />
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
