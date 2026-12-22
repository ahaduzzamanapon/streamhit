import React, { useState, useEffect } from 'react';
import { Link } from 'react-router-dom';
import { Bookmark, Clock, Trash2, Play } from 'lucide-react';
import MediaCard from '../components/MediaCard';
import { storage } from '../lib/storage';
import { buildWatchUrl, getCoverUrl } from '../lib/api';

export default function WatchlistPage() {
  const [watchlist, setWatchlist] = useState(() => storage.getWatchlist());
  const [history, setHistory] = useState(() => storage.getHistory());

  useEffect(() => {
    document.title = 'My List & Continue Watching — NXLY Stream';
  }, []);

  return (
    <div className="min-h-screen pt-20 pb-10 max-w-[1440px] mx-auto px-4 sm:px-6 space-y-10">
      <section>
        <div className="flex items-center gap-2.5 mb-5">
          <Bookmark className="w-6 h-6 text-emerald-400" />
          <h1 className="font-display font-black text-2xl sm:text-3xl text-white">My Watchlist</h1>
        </div>
        {watchlist.length === 0 ? (
          <div className="p-10 rounded-2xl bg-[#0c1222] border border-white/10 text-center">
            <p className="text-slate-400 text-sm">Your watchlist is empty. Tap "+ My List" on any movie or series to save it here.</p>
            <Link to="/movies" className="inline-block mt-4 px-5 py-2.5 rounded-full bg-emerald-400 text-[#041019] font-bold text-xs">
              Browse Movies
            </Link>
          </div>
        ) : (
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-4">
            {watchlist.map((item) => (
              <div key={item.subjectId} className="relative group">
                <MediaCard item={item} />
                <button
                  type="button"
                  onClick={() => {
                    storage.toggleWatchlist(item);
                    setWatchlist(storage.getWatchlist());
                  }}
                  className="absolute top-2 right-2 z-20 p-1.5 rounded-full bg-black/80 text-red-400 hover:bg-red-500 hover:text-white opacity-0 group-hover:opacity-100 transition-opacity"
                  title="Remove from list"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
            ))}
          </div>
        )}
      </section>

      <section>
        <div className="flex items-center gap-2.5 mb-5">
          <Clock className="w-6 h-6 text-cyan-400" />
          <h2 className="font-display font-bold text-xl sm:text-2xl text-white">Continue Watching</h2>
        </div>
        {history.length === 0 ? (
          <div className="p-8 rounded-2xl bg-[#0c1222] border border-white/10 text-center text-sm text-slate-400">
            No watch history yet.
          </div>
        ) : (
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {history.map((h) => {
              const pct = h.duration > 0 ? Math.min(98, Math.round((h.currentTime / h.duration) * 100)) : 20;
              return (
                <Link
                  key={h.subjectId}
                  to={buildWatchUrl(h, h.subjectType === 2 ? h.se || 1 : null, h.subjectType === 2 ? h.ep || 1 : null)}
                  className="group rounded-2xl overflow-hidden bg-[#0c1222] border border-white/10 hover:border-emerald-400/50 transition-all"
                >
                  <div className="relative aspect-video bg-slate-900">
                    <img src={getCoverUrl(h)} alt={h.title} className="w-full h-full object-cover" />
                    <div className="absolute inset-0 bg-black/40 flex items-center justify-center">
                      <div className="w-11 h-11 rounded-full bg-emerald-400 text-[#041019] flex items-center justify-center">
                        <Play className="w-5 h-5 fill-current ml-0.5" />
                      </div>
                    </div>
                    <div className="absolute bottom-0 inset-x-0 h-1 bg-white/20">
                      <div className="h-full bg-emerald-400" style={{ width: `${pct}%` }} />
                    </div>
                  </div>
                  <div className="p-3 flex items-center justify-between gap-2">
                    <div className="min-w-0">
                      <div className="text-sm font-bold text-white truncate">{h.title}</div>
                      <div className="text-xs text-slate-400">{h.subjectType === 2 ? `S${h.se} E${h.ep} • ` : ''}{pct}% watched</div>
                    </div>
                    <button
                      type="button"
                      onClick={(e) => {
                        e.preventDefault();
                        storage.removeHistory(h.subjectId);
                        setHistory(storage.getHistory());
                      }}
                      className="p-1.5 text-slate-400 hover:text-red-400"
                    >
                      <Trash2 className="w-4 h-4" />
                    </button>
                  </div>
                </Link>
              );
            })}
          </div>
        )}
      </section>
    </div>
  );
}

