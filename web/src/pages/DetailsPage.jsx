import React, { useEffect, useState, useMemo } from 'react';
import { Link, useParams, useSearchParams, useNavigate } from 'react-router-dom';
import {
  Play,
  Bookmark,
  BookmarkCheck,
  Share2,
  Star,
  Clock,
  Globe,
  Calendar,
  Download,
  Languages,
  Server,
  Loader2,
  ArrowLeft,
} from 'lucide-react';
import { api, getCoverUrl, getGenreList, getYear, formatBytes, buildWatchUrl, buildDetailUrl, buildDownloadUrl } from '../lib/api';
import { storage } from '../lib/storage';
import MediaCard from '../components/MediaCard';
import { SponsorBanner, triggerDownloadSponsor } from '../components/SponsorAd';

function parseEpisodes(seasonObj) {
  if (!seasonObj) return [];
  if (seasonObj.allEp) {
    const list = String(seasonObj.allEp)
      .split(',')
      .map((x) => parseInt(x.trim(), 10))
      .filter((n) => Number.isFinite(n) && n > 0);
    if (list.length) return list;
  }
  const maxEp = parseInt(seasonObj.maxEp || 0, 10);
  if (maxEp > 0) return Array.from({ length: maxEp }, (_, i) => i + 1);
  return [1];
}

export default function DetailsPage({ type = 'movie' }) {
  const { slug } = useParams();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const queryId = searchParams.get('id') || '';

  const cachedInitial = api.getCachedDetail(slug || '', queryId);
  const [detail, setDetail] = useState(cachedInitial);
  const [seasons, setSeasons] = useState(cachedInitial?.seasons || []);
  const [selectedSeason, setSelectedSeason] = useState(
    cachedInitial?.seasons?.length ? Number(cachedInitial.seasons[0].se || 1) : 1
  );
  const [selectedEp, setSelectedEp] = useState(1);
  const [selectedDub, setSelectedDub] = useState(() => {
    const dubs = cachedInitial?.dubs || [];
    return (
      dubs.find((x) => String(x.subjectId) === String(cachedInitial?.subjectId)) ||
      dubs.find((x) => x.original) ||
      dubs[0] ||
      null
    );
  });
  const [resources, setResources] = useState([]);
  const [loadingDetail, setLoadingDetail] = useState(!cachedInitial);
  const [loadingRes, setLoadingRes] = useState(true);
  const [recs, setRecs] = useState([]);
  const [inWatchlist, setInWatchlist] = useState(() =>
    cachedInitial ? storage.isInWatchlist(cachedInitial.subjectId) : false
  );
  const [shareToast, setShareToast] = useState('');

  // Active target subjectId / detailPath (switches cleanly when user changes Audio Dub!)
  const activeSid = selectedDub?.subjectId || detail?.subjectId || queryId;
  const activeDpath =
    selectedDub?.detailPath ||
    (String(activeSid) === String(detail?.subjectId) ? detail?.detailPath || slug || '' : '');
  const isTv = Number(detail?.subjectType) === 2 || type === 'tv';

  // Load detail + seasons + recommendations (instant 0ms paint when prefetched or cached)
  useEffect(() => {
    window.scrollTo(0, 0);
    let cancelled = false;
    const cached = api.getCachedDetail(slug || '', queryId);
    if (cached) {
      setDetail(cached);
      setLoadingDetail(false);
      setInWatchlist(storage.isInWatchlist(cached.subjectId));
      const dubs = cached.dubs || [];
      setSelectedDub(
        dubs.find((x) => String(x.subjectId) === String(cached.subjectId)) ||
          dubs.find((x) => x.original) ||
          dubs[0] ||
          null
      );
      if (cached.seasons?.length) {
        setSeasons(cached.seasons);
        setSelectedSeason(Number(cached.seasons[0].se || 1));
      } else {
        setSeasons([]);
        setSelectedSeason(1);
      }
      setSelectedEp(1);
    } else {
      setLoadingDetail(true);
      setSelectedDub(null);
      setSeasons([]);
      setSelectedSeason(1);
      setSelectedEp(1);
    }

    async function load() {
      try {
        const d = await api.getDetail(slug || '', queryId);
        if (cancelled) return;
        setDetail(d);
        if (d) {
          document.title = `Watch ${d.title} Free HD Online — NXLY Stream`;
          api.setPageLabel(`Viewing: ${d.title}`);
          setInWatchlist(storage.isInWatchlist(d.subjectId));
          const dubs = d.dubs || [];
          const matched = dubs.find((x) => String(x.subjectId) === String(d.subjectId)) || dubs.find((x) => x.original) || dubs[0] || null;
          setSelectedDub(matched);

          // Seasons
          let sList = d.seasons || [];
          if (Number(d.subjectType) === 2 && sList.length === 0) {
            sList = await api.getSeasonInfo(d.detailPath || slug, d.subjectId || queryId);
          }
          if (!cancelled) {
            setSeasons(sList);
            if (sList.length > 0) setSelectedSeason(Number(sList[0].se || 1));
          }

          // Recommendations
          const recRes = await api.filter({
            subjectType: Number(d.subjectType) === 2 ? 2 : 1,
            page: 1,
            perPage: 12,
            sort: 'RECOMMEND',
          });
          if (!cancelled) {
            setRecs((recRes.items || []).filter((x) => String(x.subjectId) !== String(d.subjectId)).slice(0, 12));
          }
        }
      } catch {
        if (!cancelled) setDetail(null);
      } finally {
        if (!cancelled) setLoadingDetail(false);
      }
    }

    load();
    return () => {
      cancelled = true;
    };
  }, [slug, queryId]);

  // Background prefetch /api/resource so Watch Now starts instantaneously!
  useEffect(() => {
    if (!activeSid && !activeDpath) return;
    let cancelled = false;
    setLoadingRes(true);

    async function loadRes() {
      try {
        const list = await api.getResources({
          subjectId: activeSid,
          detailPath: activeDpath,
          se: isTv ? selectedSeason : 0,
          ep: isTv ? selectedEp : 0,
        });
        if (!cancelled) setResources(list);
      } catch {
        if (!cancelled) setResources([]);
      } finally {
        if (!cancelled) setLoadingRes(false);
      }
    }

    loadRes();
    return () => {
      cancelled = true;
    };
  }, [activeSid, activeDpath, isTv, selectedSeason, selectedEp]);

  const currentSeasonObj = useMemo(
    () => seasons.find((s) => Number(s.se) === Number(selectedSeason)) || seasons[0],
    [seasons, selectedSeason]
  );
  const episodes = useMemo(() => parseEpisodes(currentSeasonObj), [currentSeasonObj]);

  const handleToggleWatchlist = () => {
    if (!detail) return;
    const added = storage.toggleWatchlist(detail);
    setInWatchlist(added);
  };

  const handleShare = async () => {
    const shareUrl = window.location.href;
    try {
      if (navigator.share) {
        await navigator.share({ title: detail?.title || 'NXLY Stream', url: shareUrl });
        return;
      }
      await navigator.clipboard.writeText(shareUrl);
      setShareToast('Link copied!');
      setTimeout(() => setShareToast(''), 2000);
    } catch {}
  };

  if (loadingDetail) {
    return (
      <div className="min-h-screen pt-20 max-w-[1440px] mx-auto px-4 sm:px-6">
        <div className="h-[360px] rounded-3xl skeleton-shimmer" />
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-6 mt-6">
          <div className="lg:col-span-2 h-48 rounded-2xl skeleton-shimmer" />
          <div className="h-48 rounded-2xl skeleton-shimmer" />
        </div>
      </div>
    );
  }

  if (!detail) {
    return (
      <div className="min-h-screen pt-28 px-4 text-center">
        <h1 className="font-display font-bold text-2xl text-white">Title Not Found</h1>
        <p className="text-sm text-slate-400 mt-2">This content may have been removed or is unavailable.</p>
        <Link to="/" className="inline-flex items-center gap-2 mt-5 px-5 py-2.5 rounded-full bg-emerald-400 text-[#041019] font-bold text-sm">
          <ArrowLeft className="w-4 h-4" /> Back to Home
        </Link>
      </div>
    );
  }

  const cover = getCoverUrl(detail);
  const genres = getGenreList(detail);
  const year = getYear(detail);
  const dubs = detail.dubs || [];
  const watchTarget = {
    subjectId: activeSid,
    detailPath: activeDpath,
    subjectType: isTv ? 2 : 1,
  };
  const playHref = buildWatchUrl(watchTarget, isTv ? selectedSeason : null, isTv ? selectedEp : null);
  const isComingSoon = !loadingRes && resources.length === 0;

  return (
    <div className="min-h-screen pb-10">
      {/* Cinematic Hero Backdrop */}
      <div className="relative pt-20 pb-10 overflow-hidden">
        <div
          className="absolute inset-0 bg-cover bg-center scale-110 blur-2xl opacity-30 pointer-events-none"
          style={{ backgroundImage: `url('${cover}')` }}
        />
        <div className="absolute inset-0 bg-gradient-to-b from-[#060913]/80 via-[#060913]/85 to-[#060913]" />

        <div className="relative z-10 max-w-[1440px] mx-auto px-4 sm:px-6">
          <button
            type="button"
            onClick={() => navigate(-1)}
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-300 hover:text-white mb-5 px-3 py-1.5 rounded-full bg-white/5 border border-white/10"
          >
            <ArrowLeft className="w-3.5 h-3.5" /> Back
          </button>

          <div className="flex flex-col md:flex-row gap-6 sm:gap-8 items-start">
            {/* Poster */}
            <div className="w-40 sm:w-52 md:w-60 shrink-0 rounded-2xl overflow-hidden ring-1 ring-white/15 shadow-2xl shadow-black/70 bg-slate-900">
              <img
                src={cover}
                alt={detail.title}
                onError={(e) => (e.currentTarget.src = '/default-cover.png')}
                className="w-full aspect-[2/3] object-cover"
              />
            </div>

            {/* Meta Info */}
            <div className="flex-1 min-w-0">
              <div className="flex flex-wrap items-center gap-2 mb-3">
                <span className="px-2.5 py-1 rounded-full bg-emerald-400/20 border border-emerald-400/40 text-emerald-300 text-xs font-bold">
                  {isTv ? 'TV Series' : 'Movie'}
                </span>
                {(detail.hasResource === false || isComingSoon) && (
                  <span className="px-2.5 py-1 rounded-full bg-amber-500/20 border border-amber-400/50 text-amber-300 text-xs font-extrabold">
                    Coming Soon
                  </span>
                )}
                {genres.map((g) => (
                  <span key={g} className="px-2.5 py-1 rounded-full bg-white/10 text-xs font-medium text-slate-200">
                    {g}
                  </span>
                ))}
              </div>

              <h1 className="font-display font-black text-2xl sm:text-4xl lg:text-5xl text-white leading-tight">
                {detail.title}
              </h1>

              <div className="flex flex-wrap items-center gap-4 mt-4 text-sm text-slate-300 font-semibold">
                <span className="inline-flex items-center gap-1 text-amber-400">
                  <Star className="w-4 h-4 fill-amber-400" /> {detail.imdbRatingValue || '7.5'}
                </span>
                {year && (
                  <span className="inline-flex items-center gap-1">
                    <Calendar className="w-4 h-4 text-slate-400" /> {year}
                  </span>
                )}
                {detail.countryName && (
                  <span className="inline-flex items-center gap-1">
                    <Globe className="w-4 h-4 text-slate-400" /> {detail.countryName}
                  </span>
                )}
                {detail.duration && Number(detail.duration) > 0 && (
                  <span className="inline-flex items-center gap-1">
                    <Clock className="w-4 h-4 text-slate-400" /> {detail.duration} min
                  </span>
                )}
              </div>

              {detail.description && (
                <p className="mt-4 text-sm sm:text-[15px] text-slate-300 leading-relaxed max-w-3xl">
                  {detail.description}
                </p>
              )}

              {/* Primary CTAs */}
              <div className="flex flex-wrap items-center gap-3 mt-6">
                {isComingSoon ? (
                  <button
                    type="button"
                    disabled
                    className="inline-flex items-center gap-2 px-7 py-3.5 rounded-full bg-amber-500/20 border border-amber-400/50 text-amber-300 font-extrabold text-sm sm:text-base cursor-not-allowed"
                  >
                    <Clock className="w-5 h-5" />
                    Coming Soon
                  </button>
                ) : (
                  <Link
                    to={playHref}
                    className="inline-flex items-center gap-2 px-7 py-3.5 rounded-full bg-gradient-to-r from-emerald-400 to-cyan-400 text-[#041019] font-extrabold text-sm sm:text-base shadow-xl shadow-emerald-500/30 hover:brightness-110 active:scale-95 transition-all"
                  >
                    <Play className="w-5 h-5 fill-current" />
                    {isTv ? `Watch S${selectedSeason} E${selectedEp}` : 'Watch Online Now'}
                  </Link>
                )}

                <button
                  type="button"
                  onClick={handleToggleWatchlist}
                  className={`inline-flex items-center gap-2 px-5 py-3.5 rounded-full border font-bold text-sm transition-all ${
                    inWatchlist
                      ? 'bg-emerald-400/15 border-emerald-400/50 text-emerald-300'
                      : 'bg-white/[0.06] border-white/15 text-white hover:bg-white/[0.12]'
                  }`}
                >
                  {inWatchlist ? <BookmarkCheck className="w-4 h-4" /> : <Bookmark className="w-4 h-4" />}
                  {inWatchlist ? 'In My List' : 'My List'}
                </button>

                <button
                  type="button"
                  onClick={handleShare}
                  className="inline-flex items-center gap-2 px-5 py-3.5 rounded-full bg-white/[0.06] hover:bg-white/[0.12] border border-white/15 text-white font-bold text-sm transition-all"
                >
                  <Share2 className="w-4 h-4" /> {shareToast || 'Share'}
                </button>
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Main Details Content: Audio Dubs + Streams + Episodes */}
      <div className="max-w-[1440px] mx-auto px-4 sm:px-6 grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          {/* Audio Dub Switcher */}
          {dubs.length > 1 && (
            <div className="p-5 rounded-2xl bg-[#0c1222] border border-white/10">
              <div className="flex items-center gap-2 text-sm font-bold text-white mb-3">
                <Languages className="w-4 h-4 text-emerald-400" /> Audio / Subtitle Version
              </div>
              <div className="flex flex-wrap gap-2">
                {dubs.map((dub) => {
                  const active = String(dub.subjectId) === String(activeSid);
                  return (
                    <button
                      key={dub.subjectId}
                      type="button"
                      onClick={() => setSelectedDub(dub)}
                      className={`px-3.5 py-2 rounded-xl text-xs font-bold transition-all ${
                        active
                          ? 'bg-emerald-400 text-[#041019] shadow-md'
                          : 'bg-white/[0.06] text-slate-200 border border-white/10 hover:bg-white/[0.12]'
                      }`}
                    >
                      {dub.lanName || dub.name || 'Default'}
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* TV Seasons & Episodes */}
          {isTv && seasons.length > 0 && (
            <div className="p-5 rounded-2xl bg-[#0c1222] border border-white/10">
              <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
                <h2 className="font-display font-bold text-lg text-white">Episodes</h2>
                <div className="flex flex-wrap gap-1.5">
                  {seasons.map((s) => {
                    const sNum = Number(s.se || 1);
                    return (
                      <button
                        key={sNum}
                        type="button"
                        onClick={() => {
                          setSelectedSeason(sNum);
                          setSelectedEp(1);
                        }}
                        className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
                          selectedSeason === sNum
                            ? 'bg-emerald-400 text-[#041019]'
                            : 'bg-white/[0.06] text-slate-300 hover:bg-white/[0.12]'
                        }`}
                      >
                        Season {sNum}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="grid grid-cols-4 sm:grid-cols-6 md:grid-cols-8 gap-2">
                {episodes.map((ep) => {
                  const isSel = ep === selectedEp;
                  return (
                    <button
                      key={ep}
                      type="button"
                      onClick={() => setSelectedEp(ep)}
                      onDoubleClick={() => navigate(buildWatchUrl(watchTarget, selectedSeason, ep))}
                      className={`py-2.5 rounded-xl text-xs font-bold transition-all flex items-center justify-center gap-1 ${
                        isSel
                          ? 'bg-emerald-400 text-[#041019] shadow-lg shadow-emerald-500/20'
                          : 'bg-white/[0.05] text-slate-200 border border-white/10 hover:border-emerald-400/50'
                      }`}
                    >
                      <Play className="w-3 h-3 fill-current" /> EP {ep}
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* Available Streaming Resources & Direct Downloads */}
          <SponsorBanner placement="player_webview" title={detail?.title || 'Details'} className="mb-5" />
          <div className="p-5 rounded-2xl bg-[#0c1222] border border-white/10">
            <div className="flex items-center justify-between mb-4">
              <div className="flex items-center gap-2">
                <Server className="w-4 h-4 text-emerald-400" />
                <h2 className="font-display font-bold text-lg text-white">
                  Available Streams {isTv ? `(S${selectedSeason} E${selectedEp})` : ''}
                </h2>
              </div>
              {!loadingRes && resources.length > 0 && (
                <span className="text-xs font-bold text-emerald-400">{resources.length} Qualities Ready</span>
              )}
            </div>

            {loadingRes ? (
              <div className="flex items-center gap-2.5 py-4 text-sm text-slate-400">
                <Loader2 className="w-4 h-4 animate-spin text-emerald-400" />
                Checking fastest streaming links...
              </div>
            ) : resources.length === 0 ? (
              <div className="p-4 rounded-xl bg-amber-500/10 border border-amber-400/30 text-sm text-amber-200 font-medium">
                Coming Soon — No playable streaming source is available for this title yet. Please check back later or try another Audio Dub.
              </div>
            ) : (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                {resources.map((res, idx) => {
                  const qLabel = res.resolution >= 2160 ? '4K UHD' : `${res.resolution}p HD`;
                  const dlTitle = detail?.title
                    ? isTv
                      ? `${detail.title} - S${selectedSeason} E${String(selectedEp).padStart(2, '0')}`
                      : detail.title
                    : 'NXLY Stream Video';
                  const dl = buildDownloadUrl(res.resourceLink || res.url, dlTitle, res.resolution);
                  const isExternal = !dl.href.includes('/fetch?');
                  return (
                    <div
                      key={`${res.resourceId}-${res.resolution}-${idx}`}
                      className="flex items-center justify-between p-3.5 rounded-xl bg-white/[0.04] border border-white/10 hover:border-emerald-400/45 transition-all"
                    >
                      <Link
                        to={buildWatchUrl(watchTarget, isTv ? selectedSeason : null, isTv ? selectedEp : null, res.resolution)}
                        className="flex items-center gap-3 flex-1 min-w-0"
                      >
                        <span className="px-2.5 py-1 rounded-lg bg-emerald-400/15 text-emerald-300 font-extrabold text-xs shrink-0">
                          {qLabel}
                        </span>
                        <div className="min-w-0">
                          <div className="text-sm font-bold text-white truncate">Play {qLabel}</div>
                          <div className="text-[11px] text-slate-400">
                            {formatBytes(res.size) || 'High Speed Server'} • Fast Start
                          </div>
                        </div>
                      </Link>
                      {dl.href && (
                        <a
                          href={dl.href}
                          target={isExternal ? '_blank' : undefined}
                          rel={isExternal ? 'noreferrer' : undefined}
                          download={dl.filename}
                          onClick={() => triggerDownloadSponsor(dlTitle)}
                          className="p-2 rounded-lg bg-white/5 hover:bg-emerald-400 hover:text-[#041019] text-slate-300 transition-colors ml-2"
                          title={`Download ${dl.filename}`}
                        >
                          <Download className="w-4 h-4" />
                        </a>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </div>
        </div>

        {/* Right Sidebar: Related Recommendations */}
        <aside className="space-y-4">
          <h3 className="font-display font-bold text-lg text-white">You May Also Like</h3>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-2 gap-3">
            {recs.slice(0, 8).map((r) => (
              <MediaCard key={r.subjectId} item={r} />
            ))}
          </div>
        </aside>
      </div>
    </div>
  );
}

