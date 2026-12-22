import React, { useRef, useState, useEffect, memo } from 'react';
import { Link } from 'react-router-dom';
import { ChevronLeft, ChevronRight } from 'lucide-react';
import MediaCard, { MediaCardSkeleton } from './MediaCard';

const MediaRow = memo(function MediaRow({
  title,
  items = [],
  loading = false,
  seeAllTo = null,
  eager = false,
  ranked = false,
}) {
  const sectionRef = useRef(null);
  const scrollRef = useRef(null);
  // True lazy mounting: off-screen rows do NOT mount cards or load images until scrolled near viewport!
  const [isVisible, setIsVisible] = useState(eager);

  useEffect(() => {
    if (eager || isVisible) return;
    const el = sectionRef.current;
    if (!el || typeof IntersectionObserver === 'undefined') {
      setIsVisible(true);
      return;
    }
    const obs = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting) {
          setIsVisible(true);
          obs.disconnect();
        }
      },
      { rootMargin: '220px 0px' }
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, [eager, isVisible]);

  const slide = (dir) => {
    const el = scrollRef.current;
    if (!el) return;
    el.scrollBy({ left: dir * Math.max(el.clientWidth * 0.78, 320), behavior: 'smooth' });
  };

  if (!loading && (!items || items.length === 0)) return null;

  // Limit each row to max 14 posters for ultra-smooth 60fps scrolling (full list via "See All")
  const visibleItems = ranked ? items.slice(0, 10) : items.slice(0, 14);

  return (
    <section ref={sectionRef} className="relative py-4 sm:py-5 min-h-[260px]">
      <div className="max-w-[1440px] mx-auto px-4 sm:px-6">
        <div className="flex items-center justify-between mb-3.5">
          <div className="flex items-center gap-2.5">
            <span className="w-1 h-5 rounded-full bg-gradient-to-b from-emerald-400 to-cyan-400" />
            <h2 className="font-display font-bold text-lg sm:text-xl text-white tracking-tight">
              {ranked ? `🏆 Top 10 — ${title}` : title}
            </h2>
          </div>
          <div className="flex items-center gap-2">
            {seeAllTo && (
              <Link
                to={seeAllTo}
                className="text-xs sm:text-sm font-semibold text-emerald-400 hover:text-emerald-300 transition-colors"
              >
                See All →
              </Link>
            )}
            <div className="hidden md:flex items-center gap-1.5 ml-2">
              <button
                type="button"
                aria-label="Scroll left"
                onClick={() => slide(-1)}
                className="w-8 h-8 rounded-full bg-white/[0.06] hover:bg-white/[0.14] border border-white/10 flex items-center justify-center text-slate-200 transition-colors"
              >
                <ChevronLeft className="w-4 h-4" />
              </button>
              <button
                type="button"
                aria-label="Scroll right"
                onClick={() => slide(1)}
                className="w-8 h-8 rounded-full bg-white/[0.06] hover:bg-white/[0.14] border border-white/10 flex items-center justify-center text-slate-200 transition-colors"
              >
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>

        <div
          ref={scrollRef}
          className="flex gap-3 sm:gap-4 overflow-x-auto no-scrollbar pb-2 -mx-1 px-1"
        >
          {loading || !isVisible
            ? Array.from({ length: 7 }).map((_, idx) => <MediaCardSkeleton key={idx} compact />)
            : visibleItems.map((item, idx) => (
                <MediaCard
                  key={`${item.subjectId || item.id || idx}-${idx}`}
                  item={item}
                  compact
                  rank={ranked ? idx + 1 : null}
                />
              ))}
        </div>
      </div>
    </section>
  );
});

export default MediaRow;
