import React, { useEffect, useState, useMemo } from 'react';
import { useSearchParams } from 'react-router-dom';
import { Trophy, Radio, RefreshCw, Tv, Download, Smartphone, Monitor, CheckCircle2, Sparkles, X } from 'lucide-react';
import { api } from '../lib/api';
import { SponsorBanner } from '../components/SponsorAd';

function trackDownloadPixel(platform, href) {
  try {
    if (typeof window.fbq === 'function') {
      window.fbq('track', 'Lead', { content_name: 'NXLY Stream App', content_category: platform });
      window.fbq('trackCustom', 'download', { content_name: 'NXLY Stream App', platform, download_url: href });
    }
  } catch {}
}

export default function SportsPage() {
  const [searchParams] = useSearchParams();
  const [matches, setMatches] = useState(() => api.getCachedSports()?.matches || []);
  const [loading, setLoading] = useState(() => matches.length === 0);
  const [category, setCategory] = useState('ALL');
  const [selectedMatch, setSelectedMatch] = useState(null);

  const loadSports = async (force = false) => {
    if (force || matches.length === 0) setLoading(true);
    try {
      const { matches: list } = await api.getLiveSports(force);
      setMatches(list);
      const qMatch = searchParams.get('match');
      if (qMatch && list.length) {
        const found = list.find((m, idx) => String(m.id || idx) === qMatch);
        if (found) setSelectedMatch(found);
      }
    } catch {
      if (matches.length === 0) setMatches([]);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    document.title = 'Live Cricket, Football & Live TV — Watch Free on NXLY Stream App';
    loadSports(false);
  }, []);

  useEffect(() => {
    if (selectedMatch?.title) {
      api.setPageLabel(`Sports: ${selectedMatch.title}`);
    } else {
      api.setPageLabel('Live Sports');
    }
  }, [selectedMatch?.title]);

  const categories = useMemo(() => {
    const set = new Set(['ALL', 'LIVE']);
    matches.forEach((m) => {
      if (m.category) set.add(String(m.category));
    });
    return Array.from(set);
  }, [matches]);

  const filtered = useMemo(() => {
    return matches.filter((m) => {
      if (category === 'ALL') return true;
      if (category === 'LIVE') return String(m.status || '').toUpperCase() === 'LIVE';
      return String(m.category || '').toLowerCase() === category.toLowerCase();
    });
  }, [matches, category]);

  const liveCount = useMemo(
    () => matches.filter((m) => String(m.status || '').toUpperCase() === 'LIVE').length,
    [matches]
  );

  return (
    <div className="min-h-screen pt-20 pb-12 max-w-[1440px] mx-auto px-4 sm:px-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4 mb-6">
        <div>
          <div className="inline-flex items-center gap-2 text-xs font-extrabold text-red-400 bg-red-500/15 border border-red-500/35 px-3 py-1 rounded-full mb-2">
            <Radio className="w-3.5 h-3.5 animate-pulse" /> {liveCount > 0 ? `${liveCount} LIVE MATCHES NOW` : 'LIVE SPORTS ARENA'}
          </div>
          <h1 className="font-display font-black text-2xl sm:text-4xl text-white flex items-center gap-2.5">
            <Trophy className="w-7 h-7 text-amber-400" /> Live Cricket, Football &amp; Live TV
          </h1>
          <p className="text-xs sm:text-sm text-slate-400 mt-1">
            সব লাইভ ক্রিকেট, ফুটবল, Star Jalsha, Zee Bangla ও স্পোর্টস চ্যানেল বাফারিং ছাড়া ফ্রিতে দেখতে NXLY Stream অ্যাপ ডাউনলোড করুন।
          </p>
        </div>

        <button
          type="button"
          onClick={() => loadSports(true)}
          className="self-start sm:self-auto inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-white/[0.06] hover:bg-white/[0.14] border border-white/10 text-xs font-bold text-white"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh Schedule
        </button>
      </div>

      {/* App-Required Cinema Banner (Always visible for selected match OR general Live Sports/TV!) */}
      <div className="mb-8 relative overflow-hidden rounded-3xl bg-gradient-to-br from-[#0e1f2d] via-[#0c162b] to-[#11122a] border border-emerald-400/35 p-6 sm:p-8 shadow-2xl shadow-black/60">
        {selectedMatch && (
          <button
            type="button"
            onClick={() => setSelectedMatch(null)}
            className="absolute top-4 right-4 p-1.5 rounded-full bg-white/10 hover:bg-white/20 text-slate-300 hover:text-white"
            title="Close match selection"
          >
            <X className="w-4 h-4" />
          </button>
        )}

        <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-center">
          <div className="lg:col-span-7 space-y-3">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-red-500/20 border border-red-500/40 text-red-300 text-xs font-extrabold">
                <Radio className="w-3.5 h-3.5 animate-pulse" />
                {selectedMatch
                  ? String(selectedMatch.status || '').toUpperCase() === 'LIVE'
                    ? 'LIVE STREAM READY IN APP'
                    : 'UPCOMING LIVE STREAM IN APP'
                  : 'APP EXCLUSIVE LIVE STREAMING'}
              </span>
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full bg-emerald-400/15 text-emerald-300 text-xs font-bold">
                <Sparkles className="w-3 h-3" /> 100% Free HD
              </span>
            </div>

            <h2 className="font-display font-black text-2xl sm:text-3xl text-white leading-tight">
              {selectedMatch ? (
                <>
                  Watch <span className="text-emerald-400">{selectedMatch.title}</span> Live in NXLY Stream App!
                </>
              ) : (
                <>
                  লাইভ খেলা ও লাইভ টিভি দেখতে <span className="text-emerald-400">NXLY Stream অ্যাপ</span> ডাউনলোড করুন!
                </>
              )}
            </h2>

            <p className="text-sm text-slate-300 leading-relaxed max-w-2xl">
              {selectedMatch
                ? `${selectedMatch.tournament ? `${selectedMatch.tournament} — ` : ''}ব্রাউজারে লাইভ স্পোর্টস সার্ভার ব্লক থাকে, কিন্তু আমাদের অফিসিয়াল Android / Android TV / PC অ্যাপে ১ ক্লিকেই বাফারিং ছাড়া ফুল HD লাইভ খেলা দেখতে পারবেন!`
                : 'Live Cricket, Football, Star Jalsha, Zee Bangla, T Sports, Sony Sports — সব লাইভ স্ট্রিম ব্রাউজারের বদলে সরাসরি আমাদের ফ্রি অ্যাপে ১০× দ্রুত ও বাফারিং ছাড়া চলে।'}
            </p>

            <div className="flex flex-wrap gap-x-5 gap-y-2 pt-1 text-xs font-semibold text-slate-300">
              <span className="inline-flex items-center gap-1.5"><CheckCircle2 className="w-4 h-4 text-emerald-400" /> Zero Buffering Direct Servers</span>
              <span className="inline-flex items-center gap-1.5"><CheckCircle2 className="w-4 h-4 text-emerald-400" /> Star Jalsha, Zee Bangla &amp; T Sports</span>
              <span className="inline-flex items-center gap-1.5"><CheckCircle2 className="w-4 h-4 text-emerald-400" /> No Login or Subscription Needed</span>
            </div>
          </div>

          <div className="lg:col-span-5 flex flex-col gap-2.5">
            <a
              href="/app.apk"
              onClick={() => trackDownloadPixel('Android Mobile (Sports)', '/app.apk')}
              className="w-full inline-flex items-center justify-center gap-2.5 py-3.5 px-6 rounded-2xl bg-gradient-to-r from-emerald-400 to-cyan-400 text-[#041019] font-extrabold text-sm sm:text-base shadow-xl shadow-emerald-500/25 hover:brightness-110 active:scale-[0.99] transition-all"
            >
              <Smartphone className="w-5 h-5" /> Download Android App (Free APK)
            </a>
            <div className="grid grid-cols-2 gap-2.5">
              <a
                href="/download/tv"
                onClick={() => trackDownloadPixel('Android TV (Sports)', '/download/tv')}
                className="inline-flex items-center justify-center gap-1.5 py-2.5 px-4 rounded-xl bg-cyan-400/15 hover:bg-cyan-400 hover:text-[#041019] border border-cyan-400/40 text-cyan-300 font-bold text-xs transition-all"
              >
                <Tv className="w-4 h-4" /> Android TV APK
              </a>
              <a
                href="/download/windows"
                onClick={() => trackDownloadPixel('Windows PC (Sports)', '/download/windows')}
                className="inline-flex items-center justify-center gap-1.5 py-2.5 px-4 rounded-xl bg-white/10 hover:bg-white/20 border border-white/15 text-white font-bold text-xs transition-all"
              >
                <Monitor className="w-4 h-4" /> Windows PC
              </a>
            </div>
          </div>
        </div>
      </div>

      {/* Sponsor Banner */}
      <SponsorBanner placement="livetv" title={selectedMatch?.title || 'Live Sports'} className="mb-6" />

      {/* Category Filter Pills */}
      <div className="flex items-center gap-2 overflow-x-auto no-scrollbar pb-3 mb-5">
        {categories.map((cat) => (
          <button
            key={cat}
            type="button"
            onClick={() => setCategory(cat)}
            className={`px-4 py-2 rounded-full text-xs font-bold whitespace-nowrap transition-all ${
              category === cat
                ? 'bg-emerald-400 text-[#041019]'
                : 'bg-white/[0.06] text-slate-300 border border-white/10 hover:bg-white/[0.12]'
            }`}
          >
            {cat === 'LIVE' ? `🔴 Live Now (${liveCount})` : cat === 'ALL' ? `All Matches (${matches.length})` : cat}
          </button>
        ))}
      </div>

      {/* Matches Grid */}
      {loading ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {Array.from({ length: 6 }).map((_, i) => (
            <div key={i} className="h-36 rounded-2xl skeleton-shimmer" />
          ))}
        </div>
      ) : filtered.length === 0 ? (
        <div className="py-16 text-center text-slate-400">No matches available in this category right now.</div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
          {filtered.map((m, idx) => {
            const isLive = String(m.status || '').toUpperCase() === 'LIVE';
            const isSelected = selectedMatch === m;
            return (
              <button
                key={m.id || idx}
                type="button"
                onClick={() => {
                  setSelectedMatch(m);
                  window.scrollTo({ top: 0, behavior: 'smooth' });
                }}
                className={`text-left p-4 rounded-2xl border transition-all ${
                  isSelected
                    ? 'bg-emerald-400/15 border-emerald-400 ring-1 ring-emerald-400/40'
                    : 'bg-[#0c1222] border-white/10 hover:border-emerald-400/50'
                }`}
              >
                <div className="flex items-center justify-between gap-2 mb-2.5">
                  <span
                    className={`px-2.5 py-0.5 rounded-full text-[10px] font-extrabold ${
                      isLive ? 'bg-red-500/20 text-red-400 border border-red-500/40' : 'bg-amber-500/15 text-amber-300'
                    }`}
                  >
                    {isLive ? '● LIVE NOW' : m.start_time || 'UPCOMING'}
                  </span>
                  <span className="text-[11px] font-semibold text-slate-400">{m.category || 'Sports'}</span>
                </div>
                <div className="font-display font-bold text-base text-white line-clamp-2">{m.title}</div>
                {m.tournament && <div className="text-xs text-slate-400 mt-1.5 truncate">{m.tournament}</div>}
                <div className="mt-3 text-xs font-bold text-emerald-400 inline-flex items-center gap-1.5">
                  <Download className="w-3.5 h-3.5" />
                  {isLive ? 'Watch Live in NXLY App →' : 'Get App to Watch Live →'}
                </div>
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
