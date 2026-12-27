import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Play, Download, Trophy, Clock, Smartphone, Tv, Monitor, X } from 'lucide-react';
import HeroSlider from '../components/HeroSlider';
import MediaRow from '../components/MediaRow';
import MediaCard, { MediaCardSkeleton } from '../components/MediaCard';
import { SponsorBanner } from '../components/SponsorAd';
import { api, buildWatchUrl, getCoverUrl } from '../lib/api';
import { storage } from '../lib/storage';

const CATEGORY_PILLS = [
  { id: 'trending', label: '🔥 Trending' },
  { id: 'movies', label: '🎬 Movies' },
  { id: 'tv', label: '📺 TV Shows' },
  { id: 'bengali', label: '🇧🇩 Bengali' },
  { id: 'hindi', label: '🇮🇳 Hindi Dub' },
  { id: 'anime', label: '⚡ Anime' },
];

export default function HomePage() {
  // 0ms Instant Hydrate from window.__NXLY_BOOT__ or persistent localStorage SWR cache!
  const [banners, setBanners] = useState(() => api.getCachedBanners());
  const [sections, setSections] = useState(() =>
    api.getCachedHome(1, 0).filter((x) => x.type !== 'BANNER' && x.subjects?.length)
  );
  const [liveSports, setLiveSports] = useState(() => (api.getCachedSports()?.matches || []).slice(0, 8));
  const [history, setHistory] = useState(() => storage.getHistory());
  const [loadingHome, setLoadingHome] = useState(() => banners.length === 0 && sections.length === 0);

  const [activePill, setActivePill] = useState('trending');
  const [pillItems, setPillItems] = useState([]);
  const [pillLoading, setPillLoading] = useState(false);

  useEffect(() => {
    document.title = 'NXLY Stream — Watch Free HD Movies, Series, Anime & Live Sports';
    let cancelled = false;

    async function revalidate() {
      const [bRes, hRes] = await Promise.allSettled([api.getBanners(), api.getHome(1, 0)]);
      if (cancelled) return;

      const bList = bRes.status === 'fulfilled' ? bRes.value : [];
      const hList = hRes.status === 'fulfilled' ? hRes.value : [];
      const fallbackBanner = hList.find((x) => x.type === 'BANNER')?.banner?.items || [];

      if (bList.length || fallbackBanner.length) {
        setBanners(bList.length ? bList : fallbackBanner);
      }
      const cleanSecs = hList.filter((x) => x.type !== 'BANNER' && x.subjects?.length);
      if (cleanSecs.length) {
        setSections(cleanSecs);
      }
      setLoadingHome(false);
    }

    revalidate();

    // Defer sports strip fetch slightly so Hero + Top 10 paint instantaneously first
    const sportsTimer = setTimeout(() => {
      api
        .getLiveSports()
        .then((s) => {
          if (!cancelled && s.matches?.length) {
            setLiveSports(s.matches.slice(0, 8));
          }
        })
        .catch(() => {});
    }, 350);

    return () => {
      cancelled = true;
      clearTimeout(sportsTimer);
    };
  }, []);

  // Load ONLY the selected category when the user clicks that tab (true on-demand lazy load!)
  useEffect(() => {
    if (activePill === 'trending') return;
    let cancelled = false;
    setPillLoading(true);

    async function loadPill() {
      try {
        let items = [];
        if (activePill === 'movies') {
          items = (await api.filter({ subjectType: 1, page: 1, perPage: 24, sort: 'RECOMMEND' })).items;
        } else if (activePill === 'tv') {
          items = (await api.filter({ subjectType: 2, page: 1, perPage: 24, sort: 'RECOMMEND' })).items;
        } else if (activePill === 'bengali') {
          items = (await api.search('Bengali', 1, 24)).items;
        } else if (activePill === 'hindi') {
          items = (await api.search('Hindi', 1, 24)).items;
        } else if (activePill === 'anime') {
          items = (await api.search('Anime', 1, 24)).items;
        }
        if (!cancelled) setPillItems(items);
      } catch {
        if (!cancelled) setPillItems([]);
      } finally {
        if (!cancelled) setPillLoading(false);
      }
    }

    loadPill();
    return () => {
      cancelled = true;
    };
  }, [activePill]);

  const removeHistoryItem = (sid, e) => {
    e.preventDefault();
    e.stopPropagation();
    storage.removeHistory(sid);
    setHistory(storage.getHistory());
  };

  return (
    <div className="min-h-screen">
      {/* Live Dynamic Hero Banner */}
      <HeroSlider banners={banners} loading={loadingHome && banners.length === 0} />

      {/* App-Style Category Quick Filter Strip */}
      <div className="max-w-[1440px] mx-auto px-4 sm:px-6 mt-4 mb-2">
        <div className="flex items-center gap-2 overflow-x-auto no-scrollbar py-1">
          {CATEGORY_PILLS.map((pill) => {
            const active = activePill === pill.id;
            return (
              <button
                key={pill.id}
                type="button"
                onClick={() => setActivePill(pill.id)}
                className={`px-4 py-2 rounded-full text-xs sm:text-sm font-bold whitespace-nowrap transition-all ${
                  active
                    ? 'bg-emerald-400 text-[#041019] shadow-lg shadow-emerald-500/25'
                    : 'bg-white/[0.06] text-slate-200 border border-white/10 hover:bg-white/[0.12]'
                }`}
              >
                {pill.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* On-Demand Category Grid */}
      {activePill !== 'trending' ? (
        <section className="max-w-[1440px] mx-auto px-4 sm:px-6 py-5">
          <div className="flex items-center justify-between mb-4">
            <h2 className="font-display font-bold text-xl text-white">
              {CATEGORY_PILLS.find((p) => p.id === activePill)?.label}
            </h2>
            <Link
              to={
                activePill === 'tv'
                  ? '/tv'
                  : activePill === 'anime'
                  ? '/anime'
                  : activePill === 'movies'
                  ? '/movies'
                  : `/search?q=${encodeURIComponent(activePill)}`
              }
              className="text-xs sm:text-sm font-semibold text-emerald-400 hover:underline"
            >
              Explore Full Catalog →
            </Link>
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3.5 sm:gap-4">
            {pillLoading
              ? Array.from({ length: 12 }).map((_, i) => <MediaCardSkeleton key={i} />)
              : pillItems.map((it) => <MediaCard key={`${it.subjectId}-${it.detailPath}`} item={it} />)}
          </div>
        </section>
      ) : (
        <>
          {/* Continue Watching Strip */}
          {history.length > 0 && (
            <section className="max-w-[1440px] mx-auto px-4 sm:px-6 py-4">
              <div className="flex items-center gap-2.5 mb-3.5">
                <Clock className="w-5 h-5 text-emerald-400" />
                <h2 className="font-display font-bold text-lg sm:text-xl text-white">Continue Watching</h2>
              </div>
              <div className="flex gap-3.5 overflow-x-auto no-scrollbar pb-2">
                {history.slice(0, 8).map((h) => {
                  const pct = h.duration > 0 ? Math.min(98, Math.round((h.currentTime / h.duration) * 100)) : 20;
                  return (
                    <Link
                      key={h.subjectId}
                      to={buildWatchUrl(h, h.subjectType === 2 ? h.se || 1 : null, h.subjectType === 2 ? h.ep || 1 : null)}
                      className="group relative w-[220px] sm:w-[245px] shrink-0 rounded-xl overflow-hidden bg-[#0e1526] border border-white/10 hover:border-emerald-400/50 transition-all"
                    >
                      <div className="relative aspect-video bg-slate-900">
                        <img
                          src={getCoverUrl(h)}
                          alt={h.title}
                          loading="lazy"
                          decoding="async"
                          onError={(e) => (e.currentTarget.src = '/default-cover.png')}
                          className="w-full h-full object-cover group-hover:scale-105 transition-transform duration-300"
                        />
                        <div className="absolute inset-0 bg-gradient-to-t from-black/90 via-black/25 to-transparent" />
                        <button
                          type="button"
                          onClick={(e) => removeHistoryItem(h.subjectId, e)}
                          className="absolute top-2 right-2 w-6 h-6 rounded-full bg-black/70 text-slate-300 hover:text-white flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity"
                          title="Remove"
                        >
                          <X className="w-3.5 h-3.5" />
                        </button>
                        <div className="absolute inset-0 flex items-center justify-center">
                          <div className="w-10 h-10 rounded-full bg-emerald-400/90 text-[#041019] flex items-center justify-center shadow-lg">
                            <Play className="w-4 h-4 fill-current ml-0.5" />
                          </div>
                        </div>
                        <div className="absolute bottom-0 inset-x-0 h-1 bg-white/20">
                          <div className="h-full bg-emerald-400" style={{ width: `${pct}%` }} />
                        </div>
                      </div>
                      <div className="p-2.5">
                        <div className="text-xs font-bold text-white truncate">{h.title}</div>
                        <div className="text-[11px] text-slate-400 mt-0.5">
                          {h.subjectType === 2 ? `S${h.se || 1} E${h.ep || 1} • ` : ''}
                          {pct}% watched
                        </div>
                      </div>
                    </Link>
                  );
                })}
              </div>
            </section>
          )}

          {/* Live Sports Matches Strip (Drives App Downloads!) */}
          <section className="max-w-[1440px] mx-auto px-4 sm:px-6 pt-2 pb-1">
            <SponsorBanner placement="player_webview" title="Home" />
          </section>
          {liveSports.length > 0 && (
            <section className="max-w-[1440px] mx-auto px-4 sm:px-6 py-4">
              <div className="flex items-center justify-between mb-3.5">
                <div className="flex items-center gap-2.5">
                  <span className="w-2.5 h-2.5 rounded-full bg-red-500 animate-pulse" />
                  <h2 className="font-display font-bold text-lg sm:text-xl text-white flex items-center gap-2">
                    <Trophy className="w-5 h-5 text-amber-400" /> Live Sports &amp; Events
                  </h2>
                </div>
                <Link to="/sports" className="text-xs sm:text-sm font-semibold text-emerald-400 hover:underline">
                  All Matches →
                </Link>
              </div>
              <div className="flex gap-3 overflow-x-auto no-scrollbar pb-2">
                {liveSports.map((m, idx) => {
                  const isLive = String(m.status || '').toUpperCase() === 'LIVE';
                  return (
                    <Link
                      key={m.id || idx}
                      to={`/sports?match=${encodeURIComponent(m.id || String(idx))}`}
                      className="w-[240px] sm:w-[260px] shrink-0 p-3.5 rounded-xl bg-gradient-to-br from-[#10192e] to-[#0a1020] border border-white/10 hover:border-emerald-400/50 transition-all"
                    >
                      <div className="flex items-center justify-between gap-2 mb-2">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[10px] font-extrabold ${
                            isLive ? 'bg-red-500/20 text-red-400 border border-red-500/40' : 'bg-amber-500/15 text-amber-300'
                          }`}
                        >
                          {isLive ? '● LIVE IN APP' : 'UPCOMING'}
                        </span>
                        <span className="text-[11px] font-semibold text-slate-400 truncate">{m.category || 'Sports'}</span>
                      </div>
                      <div className="text-sm font-bold text-white line-clamp-2 min-h-[40px]">{m.title}</div>
                      <div className="text-[11px] text-emerald-400 font-semibold mt-2 truncate inline-flex items-center gap-1">
                        <Download className="w-3 h-3" /> Watch Live in NXLY App →
                      </div>
                    </Link>
                  );
                })}
              </div>
            </section>
          )}

          {/* Dynamic MovieBox BD Home Rows — Row 1 & 2 Eager (Row 1 = Top 10 Ranked!), Rows 3+ True Lazy Mounted on Scroll! */}
          {loadingHome && sections.length === 0 ? (
            <>
              <MediaRow title="🔥 Trending Now" loading eager />
              <MediaRow title="🎬 Latest Movies" loading eager />
            </>
          ) : (
            sections.map((sec, idx) => (
              <MediaRow
                key={`${sec.title}-${idx}`}
                title={sec.title}
                items={sec.subjects}
                eager={idx < 2}
                ranked={idx === 0}
                seeAllTo={
                  (sec.title || '').toLowerCase().includes('series') || (sec.title || '').toLowerCase().includes('drama')
                    ? '/tv'
                    : (sec.title || '').toLowerCase().includes('anime')
                    ? '/anime'
                    : '/movies'
                }
              />
            ))
          )}
        </>
      )}

      {/* High-Converting App Download Banner */}
      <section className="max-w-[1440px] mx-auto px-4 sm:px-6 mt-8">
        <div className="relative overflow-hidden rounded-3xl bg-gradient-to-r from-[#0d1f2d] via-[#0c1a30] to-[#11152c] border border-emerald-400/25 p-6 sm:p-10">
          <div className="relative flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
            <div>
              <span className="inline-block px-3 py-1 rounded-full bg-emerald-400/15 text-emerald-300 text-xs font-bold mb-3">
                ⚡ 10× Faster Direct Playback + Offline Downloads + Live TV
              </span>
              <h3 className="font-display font-black text-2xl sm:text-3xl text-white">
                Get the Official NXLY Stream App
              </h3>
              <p className="text-sm text-slate-300 mt-2 max-w-xl">
                Watch Star Jalsha, Zee Bangla, Live Cricket, Movies &amp; Series buffer-free with 1080p offline downloads on Android Mobile, Android TV &amp; Windows PC.
              </p>
              <div className="flex flex-wrap gap-3 mt-4 text-xs text-slate-300 font-semibold">
                <span className="inline-flex items-center gap-1.5"><Smartphone className="w-4 h-4 text-emerald-400" /> Android Mobile</span>
                <span className="inline-flex items-center gap-1.5"><Tv className="w-4 h-4 text-cyan-400" /> Android TV</span>
                <span className="inline-flex items-center gap-1.5"><Monitor className="w-4 h-4 text-indigo-400" /> Windows PC</span>
              </div>
            </div>
            <Link
              to="/download"
              className="inline-flex items-center gap-2 px-7 py-3.5 rounded-full bg-gradient-to-r from-emerald-400 to-cyan-400 text-[#041019] font-extrabold text-sm sm:text-base shadow-xl shadow-emerald-500/25 hover:brightness-110 transition-all shrink-0"
            >
              <Download className="w-5 h-5" /> Download Free App
            </Link>
          </div>
        </div>
      </section>
    </div>
  );
}
