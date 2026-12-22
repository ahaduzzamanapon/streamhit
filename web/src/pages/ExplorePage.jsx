import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { SlidersHorizontal, Loader2 } from 'lucide-react';
import MediaCard, { MediaCardSkeleton } from '../components/MediaCard';
import { api } from '../lib/api';

const GENRES = ['ALL', 'Action', 'Comedy', 'Drama', 'Romance', 'Animation', 'Sci-Fi', 'Horror', 'Thriller', 'Crime', 'Adventure', 'Fantasy'];
const YEARS = ['ALL', '2026', '2025', '2024', '2023', '2022', '2021', '2020'];
const SORTS = [
  { id: 'RECOMMEND', label: '🔥 Hottest' },
  { id: 'NEWEST', label: '🆕 Newest' },
  { id: 'RATING', label: '⭐ Top Rated' },
];

export default function ExplorePage({ mode = 'movies' }) {
  const [searchParams, setSearchParams] = useSearchParams();
  const isAnime = mode === 'anime';
  const subjectType = mode === 'tv' || isAnime ? 2 : 1;

  const [genre, setGenre] = useState(isAnime ? 'Anime' : searchParams.get('genre') || 'ALL');
  const [year, setYear] = useState(searchParams.get('year') || 'ALL');
  const [sort, setSort] = useState(searchParams.get('sort') || 'RECOMMEND');
  const [page, setPage] = useState(1);
  const [items, setItems] = useState([]);
  const [hasMore, setHasMore] = useState(true);
  const [loading, setLoading] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);

  useEffect(() => {
    const label = isAnime ? 'Anime' : mode === 'tv' ? 'TV Series' : 'Movies';
    document.title = `Watch Free HD ${label} Online — NXLY Stream`;
    setGenre(isAnime ? 'Anime' : searchParams.get('genre') || 'ALL');
    setYear(searchParams.get('year') || 'ALL');
    setSort(searchParams.get('sort') || 'RECOMMEND');
    setPage(1);
  }, [mode]);

  useEffect(() => {
    let cancelled = false;
    const isFirst = page === 1;
    if (isFirst) setLoading(true);
    else setLoadingMore(true);

    async function load() {
      try {
        const res = await api.filter({
          subjectType,
          page,
          perPage: 24,
          genre: isAnime ? 'Anime' : genre,
          year,
          sort,
        });
        if (cancelled) return;
        setItems((prev) => {
          if (isFirst) return res.items;
          const seen = new Set(prev.map((x) => x.subjectId));
          return [...prev, ...res.items.filter((x) => !seen.has(x.subjectId))];
        });
        setHasMore(Boolean(res.pager?.hasMore));
      } catch {
        if (!cancelled && isFirst) setItems([]);
      } finally {
        if (!cancelled) {
          setLoading(false);
          setLoadingMore(false);
        }
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [subjectType, genre, year, sort, page, isAnime]);

  const updateFilter = (key, val) => {
    setPage(1);
    const next = new URLSearchParams(searchParams);
    if (val === 'ALL') next.delete(key);
    else next.set(key, val);
    setSearchParams(next, { replace: true });
    if (key === 'genre') setGenre(val);
    if (key === 'year') setYear(val);
    if (key === 'sort') setSort(val);
  };

  const titleText = isAnime ? '⚡ Anime Hub' : mode === 'tv' ? '📺 TV Series & Dramas' : '🎬 Movies Library';

  return (
    <div className="min-h-screen pt-20 pb-10 max-w-[1440px] mx-auto px-4 sm:px-6">
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-6">
        <div>
          <h1 className="font-display font-black text-2xl sm:text-4xl text-white">{titleText}</h1>
          <p className="text-xs sm:text-sm text-slate-400 mt-1">
            Live updated catalog synced directly with NXLY Stream App
          </p>
        </div>

        {/* Sort + Year */}
        <div className="flex flex-wrap items-center gap-2">
          <div className="flex items-center gap-1 bg-white/[0.05] border border-white/10 rounded-full p-1">
            {SORTS.map((s) => (
              <button
                key={s.id}
                type="button"
                onClick={() => updateFilter('sort', s.id)}
                className={`px-3 py-1.5 rounded-full text-xs font-bold transition-all ${
                  sort === s.id ? 'bg-emerald-400 text-[#041019]' : 'text-slate-300 hover:text-white'
                }`}
              >
                {s.label}
              </button>
            ))}
          </div>

          <select
            value={year}
            onChange={(e) => updateFilter('year', e.target.value)}
            className="px-3.5 py-2 rounded-full bg-[#0f172a] border border-white/15 text-xs font-bold text-white outline-none focus:border-emerald-400"
          >
            {YEARS.map((y) => (
              <option key={y} value={y}>
                {y === 'ALL' ? 'All Years' : y}
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* Genre Chips */}
      {!isAnime && (
        <div className="flex items-center gap-2 overflow-x-auto no-scrollbar pb-3 mb-5">
          <SlidersHorizontal className="w-4 h-4 text-slate-400 shrink-0 mr-1" />
          {GENRES.map((g) => (
            <button
              key={g}
              type="button"
              onClick={() => updateFilter('genre', g)}
              className={`px-3.5 py-1.5 rounded-full text-xs font-bold whitespace-nowrap transition-all ${
                genre.toLowerCase() === g.toLowerCase()
                  ? 'bg-emerald-400/20 text-emerald-300 ring-1 ring-emerald-400/50'
                  : 'bg-white/[0.05] text-slate-300 hover:bg-white/[0.1]'
              }`}
            >
              {g === 'ALL' ? 'All Genres' : g}
            </button>
          ))}
        </div>
      )}

      {/* Content Grid */}
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3.5 sm:gap-4">
        {loading
          ? Array.from({ length: 18 }).map((_, i) => <MediaCardSkeleton key={i} />)
          : items.map((it, idx) => <MediaCard key={`${it.subjectId}-${idx}`} item={it} />)}
      </div>

      {!loading && items.length === 0 && (
        <div className="py-20 text-center text-slate-400">
          No titles matched this filter. Try switching Genre or Year.
        </div>
      )}

      {/* Load More */}
      {!loading && hasMore && items.length > 0 && (
        <div className="mt-10 flex justify-center">
          <button
            type="button"
            disabled={loadingMore}
            onClick={() => setPage((p) => p + 1)}
            className="inline-flex items-center gap-2 px-7 py-3 rounded-full bg-white/10 hover:bg-emerald-400 hover:text-[#041019] border border-white/15 font-bold text-sm text-white transition-all disabled:opacity-50"
          >
            {loadingMore && <Loader2 className="w-4 h-4 animate-spin" />}
            {loadingMore ? 'Loading more...' : 'Load More Titles'}
          </button>
        </div>
      )}
    </div>
  );
}

