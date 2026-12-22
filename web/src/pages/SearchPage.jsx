import React, { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Search, History, Trash2 } from 'lucide-react';
import MediaCard, { MediaCardSkeleton } from '../components/MediaCard';
import { api } from '../lib/api';
import { storage } from '../lib/storage';

const QUICK_CHIPS = ['Bengali', 'Hindi', 'Anime', 'Avengers Doomsday', 'Panchayat', 'Dark', 'Action', 'Horror'];

export default function SearchPage() {
  const [searchParams, setSearchParams] = useSearchParams();
  const initialQ = searchParams.get('q') || searchParams.get('keyword') || '';
  const [query, setQuery] = useState(initialQ);
  const [items, setItems] = useState([]);
  const [loading, setLoading] = useState(false);
  const [recent, setRecent] = useState(() => storage.getRecentSearches());

  useEffect(() => {
    setQuery(searchParams.get('q') || searchParams.get('keyword') || '');
  }, [searchParams]);

  useEffect(() => {
    const q = query.trim();
    document.title = q ? `Search: ${q} — NXLY Stream` : 'Search Movies & Series — NXLY Stream';
    if (q.length < 2) {
      setItems([]);
      setLoading(false);
      return;
    }

    let cancelled = false;
    const t = setTimeout(async () => {
      setLoading(true);
      try {
        const res = await api.search(q, 1, 30);
        if (!cancelled) {
          setItems(res.items);
          storage.addRecentSearch(q);
          setRecent(storage.getRecentSearches());
        }
      } catch {
        if (!cancelled) setItems([]);
      } finally {
        if (!cancelled) setLoading(false);
      }
    }, 280);

    return () => {
      cancelled = true;
      clearTimeout(t);
    };
  }, [query]);

  const applyQuery = (q) => {
    setQuery(q);
    setSearchParams(q ? { q } : {}, { replace: true });
  };

  return (
    <div className="min-h-screen pt-20 pb-10 max-w-[1440px] mx-auto px-4 sm:px-6">
      <div className="max-w-2xl mx-auto mb-8">
        <h1 className="font-display font-black text-2xl sm:text-3xl text-white text-center mb-4">
          Search NXLY Stream
        </h1>
        <div className="relative">
          <Search className="w-5 h-5 text-emerald-400 absolute left-4 top-1/2 -translate-y-1/2" />
          <input
            type="text"
            autoFocus
            value={query}
            onChange={(e) => applyQuery(e.target.value)}
            placeholder="Search any Movie, TV Series, Anime, Hindi Dub, Bengali..."
            className="w-full pl-12 pr-4 py-3.5 rounded-2xl bg-[#0c1222] border border-white/15 focus:border-emerald-400 text-white placeholder-slate-400 outline-none text-sm sm:text-base shadow-xl"
          />
        </div>

        {/* Quick Chips */}
        <div className="flex flex-wrap justify-center gap-2 mt-4">
          {QUICK_CHIPS.map((c) => (
            <button
              key={c}
              type="button"
              onClick={() => applyQuery(c)}
              className="px-3 py-1.5 rounded-full bg-white/[0.06] hover:bg-emerald-400/20 hover:text-emerald-300 border border-white/10 text-xs font-semibold text-slate-300 transition-colors"
            >
              {c}
            </button>
          ))}
        </div>

        {/* Recent Searches */}
        {recent.length > 0 && !query && (
          <div className="mt-6 p-4 rounded-2xl bg-[#0c1222] border border-white/10">
            <div className="flex items-center justify-between mb-2.5">
              <span className="text-xs font-bold text-slate-400 inline-flex items-center gap-1.5">
                <History className="w-3.5 h-3.5" /> Recent Searches
              </span>
              <button
                type="button"
                onClick={() => {
                  storage.clearRecentSearches();
                  setRecent([]);
                }}
                className="text-xs text-red-400 hover:underline inline-flex items-center gap-1"
              >
                <Trash2 className="w-3 h-3" /> Clear
              </button>
            </div>
            <div className="flex flex-wrap gap-2">
              {recent.map((r) => (
                <button
                  key={r}
                  type="button"
                  onClick={() => applyQuery(r)}
                  className="px-3 py-1.5 rounded-lg bg-white/5 hover:bg-white/10 text-xs font-semibold text-slate-200"
                >
                  {r}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Results Grid */}
      {query.trim().length >= 2 && (
        <>
          <div className="text-sm text-slate-400 mb-4 font-semibold">
            {loading ? `Searching "${query}"...` : `${items.length} results for "${query}"`}
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3.5 sm:gap-4">
            {loading
              ? Array.from({ length: 12 }).map((_, i) => <MediaCardSkeleton key={i} />)
              : items.map((it, idx) => <MediaCard key={`${it.subjectId}-${idx}`} item={it} />)}
          </div>
          {!loading && items.length === 0 && (
            <div className="py-16 text-center text-slate-400">No matches found for "{query}".</div>
          )}
        </>
      )}
    </div>
  );
}

