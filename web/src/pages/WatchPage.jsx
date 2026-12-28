import React, { useEffect, useState, useMemo, useCallback, useRef } from 'react';
import { Link, useParams, useSearchParams, useNavigate } from 'react-router-dom';
import {
  ArrowLeft,
  ChevronRight,
  ChevronLeft,
  Bookmark,
  BookmarkCheck,
  Languages,
  Download,
  Zap,
  Play,
  Maximize2,
  Minimize2,
} from 'lucide-react';
import VideoPlayer from '../components/VideoPlayer';
import MediaCard from '../components/MediaCard';
import { SponsorBanner, SponsorGateModal, triggerDownloadSponsor } from '../components/SponsorAd';
import { api, getCoverUrl, formatBytes, buildDetailUrl, buildWatchUrl, buildDownloadUrl } from '../lib/api';
import { storage } from '../lib/storage';

function pickFastDefaultResource(list, requestedQ = 0) {
  if (!list || list.length === 0) return null;
  if (requestedQ > 0) {
    const exact = list.find((r) => Number(r.resolution) === Number(requestedQ));
    if (exact) return exact;
  }
  const savedQ = storage.getPreferredQuality();
  if (savedQ > 0) {
    const pref = list.find((r) => Number(r.resolution) === savedQ);
    if (pref) return pref;
  }
  // Fast-start default: prefer 480p -> 360p -> lowest available so playback starts in ~1-2s!
  return (
    list.find((r) => Number(r.resolution) === 480) ||
    list.find((r) => Number(r.resolution) === 360) ||
    list[0]
  );
}

function parseEpisodes(seasonObj) {
  if (!seasonObj) return [];
  if (seasonObj.allEp) {
    const arr = String(seasonObj.allEp)
      .split(',')
      .map((x) => parseInt(x.trim(), 10))
      .filter((n) => Number.isFinite(n) && n > 0);
    if (arr.length) return arr;
  }
  const maxEp = parseInt(seasonObj.maxEp || 0, 10);
  return maxEp > 0 ? Array.from({ length: maxEp }, (_, i) => i + 1) : [1];
}

export default function WatchPage({ type = 'movie' }) {
  const { slug } = useParams();
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();

  const queryId = searchParams.get('id') || '';
  const queryQ = parseInt(searchParams.get('q') || '0', 10) || 0;
  const initSe = parseInt(searchParams.get('se') || '1', 10) || 1;
  const initEp = parseInt(searchParams.get('ep') || '1', 10) || 1;

  const [detail, setDetail] = useState(() => api.getCachedDetail(slug || '', queryId));
  const [seasons, setSeasons] = useState([]);
  const [selectedDub, setSelectedDub] = useState(null);
  const [season, setSeason] = useState(initSe);
  const [episode, setEpisode] = useState(initEp);
  const [theaterMode, setTheaterMode] = useState(false);

  const [resources, setResources] = useState([]);
  const [activeResource, setActiveResource] = useState(null);
  const [loadingRes, setLoadingRes] = useState(true);
  const [gateUnlocked, setGateUnlocked] = useState(false);
  const [captions, setCaptions] = useState([]);
  const [recs, setRecs] = useState([]);
  const [inWatchlist, setInWatchlist] = useState(false);

  const fetchReqIdRef = useRef(0);
  const isTv = type === 'tv' || Number(detail?.subjectType) === 2;
  const activeSid = selectedDub?.subjectId || detail?.subjectId || queryId;
  const activeDpath =
    selectedDub?.detailPath ||
    (String(activeSid) === String(detail?.subjectId) ? detail?.detailPath || slug || '' : '');

  // 1. PARALLEL initial load: detail + immediate first resource request simultaneously!
  useEffect(() => {
    window.scrollTo(0, 0);
    let cancelled = false;
    setSelectedDub(null);
    setSeason(initSe);
    setEpisode(initEp);
    setLoadingRes(true);

    async function loadInitial() {
      const targetIsTv = type === 'tv';
      const [detRes, resRes] = await Promise.allSettled([
        api.getDetail(slug || '', queryId),
        api.getResources({
          subjectId: queryId,
          detailPath: slug || '',
          se: targetIsTv ? initSe : 0,
          ep: targetIsTv ? initEp : 0,
        }),
      ]);
      if (cancelled) return;

      const d = detRes.status === 'fulfilled' ? detRes.value : null;
      setDetail(d);
      if (d) {
        document.title = `Watching ${d.title} — NXLY Stream`;
        setInWatchlist(storage.isInWatchlist(d.subjectId));
        const dubs = d.dubs || [];
        const matched = dubs.find((x) => String(x.subjectId) === String(d.subjectId)) || dubs.find((x) => x.original) || dubs[0] || null;
        setSelectedDub(matched);

        let sList = d.seasons || [];
        if (Number(d.subjectType) === 2 && sList.length === 0) {
          sList = await api.getSeasonInfo(d.detailPath || slug, d.subjectId || queryId);
        }
        if (!cancelled) setSeasons(sList);

        api
          .filter({ subjectType: Number(d.subjectType) === 2 ? 2 : 1, page: 1, perPage: 10, sort: 'RECOMMEND' })
          .then((r) => {
            if (!cancelled) setRecs((r.items || []).filter((x) => String(x.subjectId) !== String(d.subjectId)).slice(0, 8));
          })
          .catch(() => {});
      }

      const initialList = resRes.status === 'fulfilled' ? resRes.value : [];
      if (initialList.length > 0) {
        setResources(initialList);
        setActiveResource(pickFastDefaultResource(initialList, queryQ));
        setLoadingRes(false);
      } else if (d && (d.subjectId !== queryId || d.detailPath !== slug)) {
        // Retry once with resolved detail IDs if initial slug didn't carry ID
        try {
          const retryList = await api.getResources({
            subjectId: d.subjectId,
            detailPath: d.detailPath || slug,
            se: Number(d.subjectType) === 2 ? initSe : 0,
            ep: Number(d.subjectType) === 2 ? initEp : 0,
          });
          if (!cancelled) {
            setResources(retryList);
            setActiveResource(pickFastDefaultResource(retryList, queryQ));
          }
        } finally {
          if (!cancelled) setLoadingRes(false);
        }
      } else {
        setLoadingRes(false);
      }
    }

    loadInitial();
    return () => {
      cancelled = true;
    };
  }, [slug, queryId, type]);

  // 2. Reload streams cleanly whenever Dub, Season, or Episode changes (no stale closure, drops out-of-order responses)
  const fetchEpisodeStreams = useCallback(
    async (forceFresh = false, override = {}) => {
      const targetDub = override.dub !== undefined ? override.dub : selectedDub;
      const targetSe = override.se !== undefined ? override.se : season;
      const targetEp = override.ep !== undefined ? override.ep : episode;
      const targetSid = targetDub?.subjectId || detail?.subjectId || queryId;
      const targetDpath =
        targetDub?.detailPath ||
        (String(targetSid) === String(detail?.subjectId) ? detail?.detailPath || slug || '' : '');
      const targetIsTv = type === 'tv' || Number(detail?.subjectType) === 2;

      if (!targetSid && !targetDpath) return;
      const reqId = ++fetchReqIdRef.current;
      setResources([]);
      setActiveResource(null);
      setLoadingRes(true);
      try {
        let list = await api.getResources({
          subjectId: targetSid,
          detailPath: targetDpath,
          se: targetIsTv ? targetSe : 0,
          ep: targetIsTv ? targetEp : 0,
          forceFresh,
        });
        // Auto-retry once fresh if a dub/episode transiently returned empty
        if (list.length === 0 && !forceFresh && reqId === fetchReqIdRef.current) {
          list = await api.getResources({
            subjectId: targetSid,
            detailPath: targetDpath,
            se: targetIsTv ? targetSe : 0,
            ep: targetIsTv ? targetEp : 0,
            forceFresh: true,
          });
        }
        if (reqId !== fetchReqIdRef.current) return;
        setResources(list);
        setActiveResource(pickFastDefaultResource(list, queryQ));
      } catch {
        if (reqId !== fetchReqIdRef.current) return;
        setResources([]);
        setActiveResource(null);
      } finally {
        if (reqId === fetchReqIdRef.current) setLoadingRes(false);
      }
    },
    [selectedDub, detail, queryId, slug, type, season, episode, queryQ]
  );

  // 3. Load subtitles lazily in background (never blocks video startup!)
  useEffect(() => {
    if (!activeSid || !activeResource) return;
    let cancelled = false;
    const t = setTimeout(async () => {
      try {
        const list = await api.getCaptions({
          subjectId: activeSid,
          detailPath: activeDpath,
          se: isTv ? season : 0,
          ep: isTv ? episode : 0,
          resourceId: activeResource.resourceId || '',
        });
        if (!cancelled) setCaptions(list);
      } catch {
        if (!cancelled) setCaptions([]);
      }
    }, 1200);
    return () => {
      cancelled = true;
      clearTimeout(t);
    };
  }, [activeSid, activeDpath, isTv, season, episode, activeResource?.resourceId]);

  const currentSeasonObj = useMemo(
    () => seasons.find((s) => Number(s.se) === Number(season)) || seasons[0],
    [seasons, season]
  );
  const episodes = useMemo(() => parseEpisodes(currentSeasonObj), [currentSeasonObj]);
  const hasPrevEp = isTv && episodes.indexOf(episode) > 0;
  const hasNextEp = isTv && episodes.indexOf(episode) >= 0 && episodes.indexOf(episode) < episodes.length - 1;

  const switchEpisode = (newSe, newEp) => {
    setSeason(newSe);
    setEpisode(newEp);
    const next = new URLSearchParams(searchParams);
    next.set('se', String(newSe));
    next.set('ep', String(newEp));
    setSearchParams(next, { replace: true });
    fetchEpisodeStreams(false, { se: newSe, ep: newEp });
  };

  const handleDubChange = (dub) => {
    if (!dub || String(dub.subjectId) === String(activeSid)) return;
    setSelectedDub(dub);
    fetchEpisodeStreams(false, { dub });
  };

  const handleSelectQuality = (res) => {
    setActiveResource(res);
    if (res?.resolution) storage.setPreferredQuality(res.resolution);
  };

  const initialResumeSec = useMemo(
    () => storage.getProgress(activeSid, isTv ? season : 0, isTv ? episode : 0),
    [activeSid, isTv, season, episode]
  );

  const playerTitle = detail
    ? `${detail.title}${isTv ? ` — S${season} E${String(episode).padStart(2, '0')}` : ''}`
    : 'Loading...';

  // Report live Web watching status to Admin console while on WatchPage
  useEffect(() => {
    if (detail && activeResource) {
      api.setWatching(true, playerTitle, activeDpath || detail.detailPath || '');
    } else if (detail) {
      api.setWatching(false);
      api.setPageLabel(`Loading: ${playerTitle}`);
    } else {
      api.setWatching(false);
    }
    return () => api.setWatching(false);
  }, [detail?.subjectId, activeResource?.resourceId, playerTitle, activeDpath]);

  return (
    <div className="min-h-screen pt-20 pb-10 max-w-[1440px] mx-auto px-4 sm:px-6">
      {!gateUnlocked && (
        <SponsorGateModal
          title={playerTitle}
          onUnlock={() => setGateUnlocked(true)}
        />
      )}
      {/* Top Breadcrumb */}
      <div className="flex items-center justify-between gap-3 mb-4">
        <button
          type="button"
          onClick={() => navigate(detail ? buildDetailUrl(detail) : '/')}
          className="inline-flex items-center gap-1.5 text-xs sm:text-sm font-semibold text-slate-300 hover:text-white px-3.5 py-1.5 rounded-full bg-white/[0.06] border border-white/10"
        >
          <ArrowLeft className="w-4 h-4" /> Back to Details
        </button>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => setTheaterMode((v) => !v)}
            className="hidden xl:inline-flex items-center gap-1.5 text-xs font-bold text-slate-200 hover:text-white bg-white/[0.06] hover:bg-white/[0.14] border border-white/10 px-3 py-1.5 rounded-full transition-colors"
          >
            {theaterMode ? <Minimize2 className="w-3.5 h-3.5" /> : <Maximize2 className="w-3.5 h-3.5" />}
            {theaterMode ? 'Exit Theater' : 'Theater Mode'}
          </button>
          <div className="flex items-center gap-1.5 text-xs text-emerald-300 bg-emerald-400/10 border border-emerald-400/30 px-3 py-1.5 rounded-full font-bold">
            <Zap className="w-3.5 h-3.5" /> Fast-Range Turbo
          </div>
        </div>
      </div>

      {/* Main Cinema Layout */}
      <div className="grid grid-cols-1 xl:grid-cols-12 gap-6 items-start">
        {/* Player Column */}
        <div className={`${theaterMode ? 'xl:col-span-12' : 'xl:col-span-8'} space-y-4`}>
          <VideoPlayer
            resources={resources}
            activeResource={gateUnlocked ? activeResource : null}
            onSelectResource={handleSelectQuality}
            captions={captions}
            poster={getCoverUrl(detail)}
            title={playerTitle}
            initialTime={initialResumeSec}
            loadingResources={loadingRes || !gateUnlocked}
            onRetryFresh={() => fetchEpisodeStreams(true)}
            onProgress={(cur, dur) => {
              if (!detail) return;
              storage.saveProgress({
                subjectId: activeSid || detail.subjectId,
                detailPath: activeDpath || detail.detailPath,
                title: detail.title,
                cover: getCoverUrl(detail),
                subjectType: isTv ? 2 : 1,
                se: isTv ? season : 0,
                ep: isTv ? episode : 0,
                currentTime: cur,
                duration: dur,
              });
            }}
            onEnded={() => {
              if (hasNextEp) {
                switchEpisode(season, episodes[episodes.indexOf(episode) + 1]);
              }
            }}
          />

          {/* Quick Episode Prev / Next Bar */}
          {isTv && (
            <div className="flex items-center justify-between gap-2 p-3 rounded-2xl bg-[#0c1222] border border-white/10">
              <button
                type="button"
                disabled={!hasPrevEp}
                onClick={() => switchEpisode(season, episodes[episodes.indexOf(episode) - 1])}
                className="inline-flex items-center gap-1 px-3.5 py-2 rounded-xl bg-white/[0.06] hover:bg-white/[0.12] text-xs font-bold text-white disabled:opacity-35"
              >
                <ChevronLeft className="w-4 h-4" /> Prev Ep
              </button>
              <div className="text-xs sm:text-sm font-bold text-slate-200">
                Season {season} • Episode {String(episode).padStart(2, '0')}
              </div>
              <button
                type="button"
                disabled={!hasNextEp}
                onClick={() => switchEpisode(season, episodes[episodes.indexOf(episode) + 1])}
                className="inline-flex items-center gap-1 px-3.5 py-2 rounded-xl bg-emerald-400 text-[#041019] text-xs font-extrabold disabled:opacity-35"
              >
                Next Ep <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          )}

          {/* Quick Quality Pills + Actions Bar */}
          <div className="p-4 sm:p-5 rounded-2xl bg-[#0c1222] border border-white/10 space-y-4">
            <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
              <div>
                <h1 className="font-display font-black text-xl sm:text-2xl text-white">
                  {detail?.title || 'Loading...'}
                </h1>
                <p className="text-xs text-slate-400 mt-1">
                  Starts on fast 480p/360p for instant playback — switch up to 1080p/4K anytime below.
                </p>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                {detail && (
                  <button
                    type="button"
                    onClick={() => setInWatchlist(storage.toggleWatchlist(detail))}
                    className={`inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl border text-xs font-bold ${
                      inWatchlist
                        ? 'bg-emerald-400/15 border-emerald-400/50 text-emerald-300'
                        : 'bg-white/[0.06] border-white/10 text-white hover:bg-white/[0.12]'
                    }`}
                  >
                    {inWatchlist ? <BookmarkCheck className="w-4 h-4" /> : <Bookmark className="w-4 h-4" />}
                    {inWatchlist ? 'Saved' : 'Watchlist'}
                  </button>
                )}
                {activeResource?.resourceLink && (() => {
                  const dl = buildDownloadUrl(activeResource.resourceLink, playerTitle, activeResource.resolution);
                  const isExternal = !dl.href.includes('/fetch?');
                  return (
                    <a
                      href={dl.href}
                      target={isExternal ? '_blank' : undefined}
                      rel={isExternal ? 'noreferrer' : undefined}
                      download={dl.filename}
                      onClick={() => triggerDownloadSponsor(playerTitle)}
                      className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white/[0.06] hover:bg-emerald-400 hover:text-[#041019] border border-white/10 text-xs font-bold text-white transition-colors"
                      title={`Download ${dl.filename}`}
                    >
                      <Download className="w-4 h-4" /> Download
                    </a>
                  );
                })()}
              </div>
            </div>

            {resources.length > 0 && (
              <div className="flex flex-wrap items-center gap-2 pt-2 border-t border-white/5">
                <span className="text-xs font-bold text-slate-400 mr-1">Quality:</span>
                {resources.map((res, idx) => {
                  const isSel = res === activeResource;
                  const label = res.resolution >= 2160 ? '4K' : `${res.resolution}p`;
                  return (
                    <button
                      key={`${res.resourceId}-${res.resolution}-${idx}`}
                      type="button"
                      onClick={() => handleSelectQuality(res)}
                      className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
                        isSel
                          ? 'bg-emerald-400 text-[#041019] shadow-md'
                          : 'bg-white/[0.06] text-slate-200 hover:bg-white/[0.14]'
                      }`}
                    >
                      {label} {res.size ? `(${formatBytes(res.size)})` : ''}
                    </button>
                  );
                })}
              </div>
            )}

            {detail?.description && (
              <p className="text-sm text-slate-300 leading-relaxed pt-2 border-t border-white/5">
                {detail.description}
              </p>
            )}
          </div>

          <SponsorBanner placement="player_webview" title={playerTitle} />
        </div>

        {/* Right Resources Sidebar */}
        <aside className={`${theaterMode ? 'xl:col-span-12 grid grid-cols-1 md:grid-cols-2 gap-5' : 'xl:col-span-4 space-y-5'}`}>
          <SponsorBanner placement="player_webview" title={playerTitle} variant="sidebar" />
          {/* Audio Dub Switcher */}
          {detail?.dubs?.length > 1 && (
            <div className="p-4 rounded-2xl bg-[#0c1222] border border-white/10">
              <div className="flex items-center gap-2 text-xs font-bold text-slate-300 uppercase tracking-wider mb-3">
                <Languages className="w-4 h-4 text-emerald-400" /> Switch Audio / Dub
              </div>
              <div className="flex flex-wrap gap-2">
                {detail.dubs.map((d) => {
                  const active = String(d.subjectId) === String(activeSid);
                  return (
                    <button
                      key={d.subjectId}
                      type="button"
                      onClick={() => handleDubChange(d)}
                      className={`px-3 py-1.5 rounded-lg text-xs font-bold transition-all ${
                        active ? 'bg-emerald-400 text-[#041019]' : 'bg-white/[0.06] text-slate-200 hover:bg-white/[0.12]'
                      }`}
                    >
                      {d.lanName || d.name}
                    </button>
                  );
                })}
              </div>
            </div>
          )}

          {/* TV Episodes Panel */}
          {isTv && seasons.length > 0 && (
            <div className="p-4 rounded-2xl bg-[#0c1222] border border-white/10">
              <div className="flex items-center justify-between gap-2 mb-3">
                <span className="font-display font-bold text-sm text-white">Seasons &amp; Episodes</span>
                <select
                  value={season}
                  onChange={(e) => switchEpisode(Number(e.target.value), 1)}
                  className="px-3 py-1.5 rounded-lg bg-[#11192c] border border-white/15 text-xs font-bold text-white outline-none"
                >
                  {seasons.map((s) => (
                    <option key={s.se} value={s.se}>
                      Season {s.se}
                    </option>
                  ))}
                </select>
              </div>
              <div className="grid grid-cols-4 sm:grid-cols-5 gap-2 max-h-[280px] overflow-y-auto pr-1">
                {episodes.map((ep) => (
                  <button
                    key={ep}
                    type="button"
                    onClick={() => switchEpisode(season, ep)}
                    className={`py-2 rounded-lg text-xs font-bold flex items-center justify-center gap-1 transition-all ${
                      ep === episode
                        ? 'bg-emerald-400 text-[#041019]'
                        : 'bg-white/[0.05] text-slate-200 hover:bg-white/[0.12]'
                    }`}
                  >
                    <Play className="w-2.5 h-2.5 fill-current" /> {ep}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Recommended */}
          {recs.length > 0 && (
            <div className="p-4 rounded-2xl bg-[#0c1222] border border-white/10">
              <h3 className="font-display font-bold text-sm text-white mb-3">Recommended For You</h3>
              <div className="grid grid-cols-2 gap-3">
                {recs.slice(0, 6).map((item) => (
                  <MediaCard key={item.subjectId} item={item} />
                ))}
              </div>
            </div>
          )}
        </aside>
      </div>
    </div>
  );
}

