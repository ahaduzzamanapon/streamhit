import React, { useEffect, useRef, useState, useCallback } from 'react';
import {
  Play,
  Pause,
  Volume2,
  VolumeX,
  Maximize,
  Minimize,
  RotateCcw,
  RotateCw,
  Subtitles,
  Settings,
  Loader2,
  AlertCircle,
  RefreshCw,
  Download,
  Gauge,
  PictureInPicture2,
} from 'lucide-react';
import { formatBytes, buildDownloadUrl } from '../lib/api';

function formatTime(sec) {
  if (!Number.isFinite(sec) || sec < 0) return '0:00';
  const h = Math.floor(sec / 3600);
  const m = Math.floor((sec % 3600) / 60);
  const s = Math.floor(sec % 60);
  if (h > 0) return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  return `${m}:${String(s).padStart(2, '0')}`;
}

export default function VideoPlayer({
  resources = [],
  activeResource = null,
  onSelectResource,
  captions = [],
  poster = '',
  title = '',
  initialTime = 0,
  isLive = false,
  loadingResources = false,
  onProgress,
  onEnded,
  onRetryFresh,
}) {
  const containerRef = useRef(null);
  const videoRef = useRef(null);
  const hlsRef = useRef(null);
  const hideTimerRef = useRef(null);
  const pendingSeekRef = useRef(initialTime || 0);
  const resumeAppliedRef = useRef(false);

  const [playing, setPlaying] = useState(false);
  const [buffering, setBuffering] = useState(true);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [bufferedEnd, setBufferedEnd] = useState(0);
  const [muted, setMuted] = useState(false);
  const [volume, setVolume] = useState(1);
  const [isFullscreen, setIsFullscreen] = useState(false);
  const [isPip, setIsPip] = useState(false);
  const [pipSupported, setPipSupported] = useState(false);
  const [showControls, setShowControls] = useState(true);
  const [speed, setSpeed] = useState(1);
  const [openMenu, setOpenMenu] = useState(null); // 'quality' | 'captions' | 'speed' | null
  const [activeCaptionIdx, setActiveCaptionIdx] = useState(-1); // -1 = Off
  const [errorMsg, setErrorMsg] = useState('');
  const [seekFlash, setSeekFlash] = useState(null); // '-10s' | '+10s'
  const [slowBufferHint, setSlowBufferHint] = useState(false);
  const [hoverPreview, setHoverPreview] = useState(null); // { time, pct, leftPx, thumb, loading }
  const stallRetriesRef = useRef(0);
  const scrubBarRef = useRef(null);
  const previewVideoRef = useRef(null);
  const previewCanvasRef = useRef(null);
  const previewCacheRef = useRef(new Map());
  const previewDebounceRef = useRef(null);
  const previewBusyRef = useRef(false);
  const previewSeekingBucketRef = useRef(null);
  const previewTargetRef = useRef(null);
  const previewLoadedUrlRef = useRef('');
  const lastThumbRef = useRef(null);

  const streamUrl = activeResource?.resourceLink || activeResource?.proxyUrl || activeResource?.url || '';
  const previewUrl = React.useMemo(() => {
    if (isLive) return '';
    const mp4s = resources
      .map((r) => ({
        res: Number(r.resolution) || 9999,
        url: r.resourceLink || r.proxyUrl || r.url || '',
      }))
      .filter((r) => r.url && !r.url.toLowerCase().includes('.m3u8'))
      .sort((a, b) => a.res - b.res);
    if (mp4s.length > 0) return mp4s[0].url;
    return streamUrl && !streamUrl.toLowerCase().includes('.m3u8') ? streamUrl : '';
  }, [resources, streamUrl, isLive]);
  const lowerQualityResource = React.useMemo(() => {
    if (!activeResource?.resolution || resources.length < 2) return null;
    const curRes = Number(activeResource.resolution);
    const lower = resources
      .filter((r) => Number(r.resolution) > 0 && Number(r.resolution) < curRes)
      .sort((a, b) => Number(a.resolution) - Number(b.resolution));
    return lower[0] || null;
  }, [resources, activeResource]);

  // Reset initial resume pointer when content title changes
  useEffect(() => {
    resumeAppliedRef.current = false;
    pendingSeekRef.current = initialTime || 0;
  }, [title, initialTime]);

  const scheduleHideControls = useCallback(() => {
    clearTimeout(hideTimerRef.current);
    setShowControls(true);
    hideTimerRef.current = setTimeout(() => {
      if (videoRef.current && !videoRef.current.paused && !openMenu) {
        setShowControls(false);
      }
    }, 3200);
  }, [openMenu]);

  // Clear stale errors whenever parent starts loading a new dub / episode
  useEffect(() => {
    if (loadingResources) {
      setErrorMsg('');
      setBuffering(true);
      setSlowBufferHint(false);
      stallRetriesRef.current = 0;
    }
  }, [loadingResources]);

  // Stall-recovery watchdog: auto-nudge/reconnect if buffering hangs > 7s, and show lower-quality hint > 5s
  useEffect(() => {
    if (!buffering || !streamUrl || loadingResources || errorMsg) {
      setSlowBufferHint(false);
      return;
    }
    const hintTimer = setTimeout(() => {
      setSlowBufferHint(true);
    }, 5000);

    const recoverTimer = setTimeout(() => {
      const v = videoRef.current;
      if (!v || v.paused || isLive) return;
      if (stallRetriesRef.current === 0) {
        stallRetriesRef.current = 1;
        try {
          if (v.currentTime > 0 && (!v.duration || v.currentTime + 0.2 < v.duration)) {
            v.currentTime = v.currentTime + 0.05;
          }
          v.play().catch(() => {});
        } catch {}
      } else if (stallRetriesRef.current === 1 && !streamUrl.toLowerCase().includes('.m3u8')) {
        stallRetriesRef.current = 2;
        const resumeAt = v.currentTime || 0;
        pendingSeekRef.current = resumeAt;
        resumeAppliedRef.current = false;
        try {
          v.src = streamUrl;
          v.load();
          v.addEventListener(
            'loadedmetadata',
            () => {
              if (resumeAt > 2) {
                try {
                  v.currentTime = resumeAt;
                  resumeAppliedRef.current = true;
                } catch {}
              }
              v.play().catch(() => {});
            },
            { once: true }
          );
        } catch {}
      }
    }, 7500);

    return () => {
      clearTimeout(hintTimer);
      clearTimeout(recoverTimer);
    };
  }, [buffering, streamUrl, loadingResources, errorMsg, isLive]);

  // Attach stream (MP4 fast-range OR HLS.js)
  useEffect(() => {
    const video = videoRef.current;
    if (!video || !streamUrl) return;

    setErrorMsg('');
    setBuffering(true);

    if (hlsRef.current) {
      hlsRef.current.destroy();
      hlsRef.current = null;
    }

    const isHls = streamUrl.toLowerCase().includes('.m3u8');

    const startPlayback = () => {
      if (!isLive && pendingSeekRef.current > 3 && !resumeAppliedRef.current) {
        try {
          video.currentTime = pendingSeekRef.current;
          resumeAppliedRef.current = true;
        } catch {}
      }
      video.playbackRate = speed;
      const playPromise = video.play();
      if (playPromise && typeof playPromise.catch === 'function') {
        playPromise.catch(() => {
          // Autoplay policy fallback: stay ready for 1 tap
          setBuffering(false);
          setShowControls(true);
        });
      }
    };

    let cancelled = false;
    if (isHls) {
      import('hls.js')
        .then(({ default: Hls }) => {
          if (cancelled || !videoRef.current) return;
          if (Hls.isSupported()) {
            const hls = new Hls({
              enableWorker: true,
              lowLatencyMode: isLive,
              maxBufferLength: 18,
              maxMaxBufferLength: 35,
              fragLoadingMaxRetry: 6,
            });
            hlsRef.current = hls;
            hls.loadSource(streamUrl);
            hls.attachMedia(video);
            hls.on(Hls.Events.MANIFEST_PARSED, startPlayback);
            hls.on(Hls.Events.ERROR, (_, data) => {
              if (data.fatal) {
                setBuffering(false);
                setErrorMsg('Stream temporarily unavailable. Try switching quality or refreshing.');
              }
            });
          } else if (video.canPlayType('application/vnd.apple.mpegurl')) {
            video.src = streamUrl;
            video.load();
            video.addEventListener('loadedmetadata', startPlayback, { once: true });
          }
        })
        .catch(() => {
          if (!cancelled) {
            setBuffering(false);
            setErrorMsg('HLS player failed to load. Please refresh.');
          }
        });
      return () => {
        cancelled = true;
        if (hlsRef.current) {
          hlsRef.current.destroy();
          hlsRef.current = null;
        }
      };
    } else {
      video.src = streamUrl;
      video.preload = 'auto';
      video.load();
      const onMeta = () => startPlayback();
      video.addEventListener('loadedmetadata', onMeta, { once: true });
      return () => {
        cancelled = true;
        video.removeEventListener('loadedmetadata', onMeta);
      };
    }
  }, [streamUrl, isLive]);

  // Sync text tracks (captions)
  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;
    const tracks = video.textTracks;
    for (let i = 0; i < tracks.length; i++) {
      tracks[i].mode = i === activeCaptionIdx ? 'showing' : 'hidden';
    }
  }, [activeCaptionIdx, captions, streamUrl]);

  // Auto-select English or Bangla subtitle off by default? Keep Off by default unless user clicks CC
  useEffect(() => {
    setActiveCaptionIdx(-1);
  }, [title]);

  // Track fullscreen change
  useEffect(() => {
    const onFs = () => setIsFullscreen(Boolean(document.fullscreenElement));
    document.addEventListener('fullscreenchange', onFs);
    return () => document.removeEventListener('fullscreenchange', onFs);
  }, []);

  // Track Picture-in-Picture support & active state (W3C + Safari WebKit)
  useEffect(() => {
    const v = videoRef.current;
    if (!v) return;

    const refreshPipSupport = () => {
      const stdSupported =
        Boolean(document.pictureInPictureEnabled) &&
        typeof v.requestPictureInPicture === 'function' &&
        !v.disablePictureInPicture;
      const webkitSupported =
        typeof v.webkitSupportsPresentationMode === 'function' &&
        v.webkitSupportsPresentationMode('picture-in-picture');
      setPipSupported(stdSupported || webkitSupported);
    };

    refreshPipSupport();

    const onEnterPip = () => setIsPip(true);
    const onLeavePip = () => setIsPip(false);
    const onWebkitMode = () => {
      setIsPip(v.webkitPresentationMode === 'picture-in-picture');
    };

    v.addEventListener('loadedmetadata', refreshPipSupport);
    v.addEventListener('enterpictureinpicture', onEnterPip);
    v.addEventListener('leavepictureinpicture', onLeavePip);
    v.addEventListener('webkitpresentationmodechanged', onWebkitMode);
    return () => {
      v.removeEventListener('loadedmetadata', refreshPipSupport);
      v.removeEventListener('enterpictureinpicture', onEnterPip);
      v.removeEventListener('leavepictureinpicture', onLeavePip);
      v.removeEventListener('webkitpresentationmodechanged', onWebkitMode);
      if (document.pictureInPictureElement === v) {
        document.exitPictureInPicture().catch(() => {});
      }
    };
  }, []);

  // Populate Media Session metadata for rich PiP / OS media controls
  useEffect(() => {
    if (!title || !('mediaSession' in navigator)) return;
    try {
      navigator.mediaSession.metadata = new window.MediaMetadata({
        title,
        artist: 'NXLY Stream',
        artwork: poster ? [{ src: poster, sizes: '512x512', type: 'image/jpeg' }] : [],
      });
    } catch {}
  }, [title, poster]);

  // Keyboard shortcuts
  useEffect(() => {
    const onKey = (e) => {
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)) return;
      const v = videoRef.current;
      if (!v) return;
      if (e.code === 'Space' || e.key.toLowerCase() === 'k') {
        e.preventDefault();
        togglePlay();
      } else if (e.key === 'ArrowRight' || e.key.toLowerCase() === 'l') {
        e.preventDefault();
        seekBy(10);
      } else if (e.key === 'ArrowLeft' || e.key.toLowerCase() === 'j') {
        e.preventDefault();
        seekBy(-10);
      } else if (e.key.toLowerCase() === 'f') {
        e.preventDefault();
        toggleFullscreen();
      } else if (e.key.toLowerCase() === 'p') {
        e.preventDefault();
        togglePip();
      } else if (e.key.toLowerCase() === 'm') {
        e.preventDefault();
        toggleMute();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  const togglePlay = () => {
    const v = videoRef.current;
    if (!v) return;
    if (v.paused) {
      v.play().catch(() => {});
    } else {
      v.pause();
    }
    scheduleHideControls();
  };

  const seekBy = (delta) => {
    const v = videoRef.current;
    if (!v || isLive) return;
    v.currentTime = Math.max(0, Math.min(v.duration || 0, v.currentTime + delta));
    setSeekFlash(delta > 0 ? `+${delta}s` : `${delta}s`);
    setTimeout(() => setSeekFlash(null), 650);
    scheduleHideControls();
  };

  const toggleMute = () => {
    const v = videoRef.current;
    if (!v) return;
    v.muted = !v.muted;
    setMuted(v.muted);
  };

  const togglePip = async () => {
    const v = videoRef.current;
    if (!v) return;
    try {
      if (document.pictureInPictureElement === v) {
        await document.exitPictureInPicture();
        setIsPip(false);
      } else if (
        Boolean(document.pictureInPictureEnabled) &&
        typeof v.requestPictureInPicture === 'function'
      ) {
        await v.requestPictureInPicture();
        setIsPip(true);
      } else if (
        typeof v.webkitSupportsPresentationMode === 'function' &&
        v.webkitSupportsPresentationMode('picture-in-picture')
      ) {
        const nextMode = v.webkitPresentationMode === 'picture-in-picture' ? 'inline' : 'picture-in-picture';
        v.webkitSetPresentationMode(nextMode);
        setIsPip(nextMode === 'picture-in-picture');
      }
    } catch {}
    scheduleHideControls();
  };

  const toggleFullscreen = async () => {
    const el = containerRef.current;
    if (!el) return;
    try {
      if (!document.fullscreenElement) {
        if (document.pictureInPictureElement) {
          await document.exitPictureInPicture().catch(() => {});
        }
        await el.requestFullscreen();
      } else {
        await document.exitFullscreen();
      }
    } catch {}
  };

  const handleQualityPick = (res) => {
    const v = videoRef.current;
    if (v && v.currentTime > 2) {
      pendingSeekRef.current = v.currentTime;
      resumeAppliedRef.current = false;
    }
    setOpenMenu(null);
    onSelectResource?.(res);
  };

  const handleSpeedPick = (val) => {
    setSpeed(val);
    if (videoRef.current) videoRef.current.playbackRate = val;
    setOpenMenu(null);
  };

  // Reset preview cache & detach hidden preview video whenever stream source changes
  useEffect(() => {
    clearTimeout(previewDebounceRef.current);
    previewCacheRef.current.clear();
    previewBusyRef.current = false;
    previewSeekingBucketRef.current = null;
    previewTargetRef.current = null;
    previewLoadedUrlRef.current = '';
    lastThumbRef.current = null;
    setHoverPreview(null);
    const pv = previewVideoRef.current;
    if (pv) {
      try {
        pv.removeAttribute('src');
        pv.load();
      } catch {}
    }
  }, [previewUrl]);

  // Wire hidden preview <video> seeked/metadata pipeline for YouTube-style scrub thumbnails
  useEffect(() => {
    const pv = previewVideoRef.current;
    if (!pv) return;

    const startNextSeek = () => {
      if (previewBusyRef.current || previewTargetRef.current === null) return;
      if (pv.readyState < 1) return;
      const target = previewTargetRef.current;
      if (previewCacheRef.current.has(target)) {
        const cached = previewCacheRef.current.get(target);
        lastThumbRef.current = cached;
        previewTargetRef.current = null;
        setHoverPreview((prev) => (prev ? { ...prev, thumb: cached, loading: false } : prev));
        return;
      }
      previewBusyRef.current = true;
      previewSeekingBucketRef.current = target;
      const seekTime = Math.min(Math.max(0.1, target), Math.max(0.1, (pv.duration || target) - 0.2));
      try {
        if (Math.abs(pv.currentTime - seekTime) < 0.02 && pv.readyState >= 2) {
          onSeeked();
        } else {
          pv.currentTime = seekTime;
        }
      } catch {
        previewBusyRef.current = false;
      }
    };

    const onLoadedMetadata = () => {
      startNextSeek();
    };

    const onSeeked = () => {
      const capturedBucket = previewSeekingBucketRef.current;
      try {
        if (!previewCanvasRef.current) {
          const c = document.createElement('canvas');
          c.width = 192;
          c.height = 108;
          previewCanvasRef.current = c;
        }
        const canvas = previewCanvasRef.current;
        const ctx = canvas.getContext('2d');
        if (ctx && pv.videoWidth > 0 && pv.videoHeight > 0) {
          ctx.fillStyle = '#000000';
          ctx.fillRect(0, 0, canvas.width, canvas.height);
          const scale = Math.min(canvas.width / pv.videoWidth, canvas.height / pv.videoHeight);
          const dw = pv.videoWidth * scale;
          const dh = pv.videoHeight * scale;
          ctx.drawImage(pv, (canvas.width - dw) / 2, (canvas.height - dh) / 2, dw, dh);
          const dataUrl = canvas.toDataURL('image/jpeg', 0.72);
          if (capturedBucket !== null) {
            if (previewCacheRef.current.size >= 80) {
              const firstKey = previewCacheRef.current.keys().next().value;
              previewCacheRef.current.delete(firstKey);
            }
            previewCacheRef.current.set(capturedBucket, dataUrl);
          }
          lastThumbRef.current = dataUrl;
          setHoverPreview((prev) => (prev ? { ...prev, thumb: dataUrl, loading: false } : prev));
        }
      } catch {
        setHoverPreview((prev) => (prev ? { ...prev, loading: false } : prev));
      } finally {
        previewBusyRef.current = false;
        previewSeekingBucketRef.current = null;
        if (previewTargetRef.current !== null && previewTargetRef.current !== capturedBucket) {
          startNextSeek();
        } else {
          previewTargetRef.current = null;
        }
      }
    };

    const onPreviewError = () => {
      previewBusyRef.current = false;
      previewSeekingBucketRef.current = null;
      previewTargetRef.current = null;
      setHoverPreview((prev) => (prev ? { ...prev, loading: false } : prev));
    };

    pv.addEventListener('loadedmetadata', onLoadedMetadata);
    pv.addEventListener('seeked', onSeeked);
    pv.addEventListener('error', onPreviewError);
    return () => {
      pv.removeEventListener('loadedmetadata', onLoadedMetadata);
      pv.removeEventListener('seeked', onSeeked);
      pv.removeEventListener('error', onPreviewError);
    };
  }, []);

  const requestPreviewAt = useCallback(
    (hoverSec) => {
      if (!previewUrl || !duration || isLive) return;
      const step = duration <= 300 ? 1 : duration <= 1800 ? 2 : 3;
      const bucket = Math.max(0, Math.min(Math.floor(duration), Math.round(hoverSec / step) * step));

      const cached = previewCacheRef.current.get(bucket);
      if (cached) {
        lastThumbRef.current = cached;
        clearTimeout(previewDebounceRef.current);
        setHoverPreview((prev) => (prev ? { ...prev, thumb: cached, loading: false } : prev));
        return;
      }

      clearTimeout(previewDebounceRef.current);
      previewDebounceRef.current = setTimeout(() => {
        const pv = previewVideoRef.current;
        if (!pv) return;
        previewTargetRef.current = bucket;
        if (previewLoadedUrlRef.current !== previewUrl) {
          previewLoadedUrlRef.current = previewUrl;
          pv.src = previewUrl;
          pv.preload = 'metadata';
          pv.load();
          return;
        }
        if (pv.readyState >= 1 && !previewBusyRef.current) {
          previewBusyRef.current = true;
          previewSeekingBucketRef.current = bucket;
          try {
            pv.currentTime = Math.min(Math.max(0.1, bucket), Math.max(0.1, (pv.duration || bucket) - 0.2));
          } catch {
            previewBusyRef.current = false;
          }
        }
      }, 90);
    },
    [previewUrl, duration, isLive]
  );

  const updateScrubHover = useCallback(
    (clientX) => {
      const bar = scrubBarRef.current;
      if (!bar || !duration || isLive) return;
      const rect = bar.getBoundingClientRect();
      if (rect.width <= 0) return;
      const x = Math.max(0, Math.min(rect.width, clientX - rect.left));
      const ratio = x / rect.width;
      const hoverSec = ratio * duration;
      const halfCard = rect.width < 460 ? 74 : 88;
      const clampedLeft = Math.max(halfCard, Math.min(rect.width - halfCard, x));
      const step = duration <= 300 ? 1 : duration <= 1800 ? 2 : 3;
      const bucket = Math.max(0, Math.min(Math.floor(duration), Math.round(hoverSec / step) * step));
      const cached = previewCacheRef.current.get(bucket) || null;
      if (cached) lastThumbRef.current = cached;

      setHoverPreview({
        time: hoverSec,
        pct: ratio * 100,
        leftPx: clampedLeft,
        thumb: cached || lastThumbRef.current,
        loading: Boolean(previewUrl) && !cached,
      });

      if (previewUrl) {
        requestPreviewAt(hoverSec);
      }
    },
    [duration, isLive, previewUrl, requestPreviewAt]
  );

  const clearScrubHover = useCallback(() => {
    clearTimeout(previewDebounceRef.current);
    previewTargetRef.current = null;
    setHoverPreview(null);
  }, []);

  const handleScrub = (e) => {
    const v = videoRef.current;
    if (!v || !duration || isLive) return;
    const rect = e.currentTarget.getBoundingClientRect();
    const ratio = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width));
    v.currentTime = ratio * duration;
    setCurrentTime(ratio * duration);
  };

  const progressPct = duration > 0 ? (currentTime / duration) * 100 : 0;
  const bufferedPct = duration > 0 ? Math.min(100, (bufferedEnd / duration) * 100) : 0;

  return (
    <div
      ref={containerRef}
      onMouseMove={scheduleHideControls}
      onMouseLeave={() => playing && !openMenu && setShowControls(false)}
      className="relative w-full aspect-video bg-black rounded-2xl overflow-hidden ring-1 ring-white/10 shadow-2xl shadow-black/70 select-none group"
    >
      <video
        ref={videoRef}
        poster={poster}
        playsInline
        crossOrigin="anonymous"
        onClick={() => {
          setOpenMenu(null);
          togglePlay();
        }}
        onPlay={() => {
          setPlaying(true);
          setBuffering(false);
          scheduleHideControls();
        }}
        onPause={() => {
          setPlaying(false);
          setShowControls(true);
        }}
        onWaiting={() => setBuffering(true)}
        onPlaying={() => {
          setBuffering(false);
          setSlowBufferHint(false);
          stallRetriesRef.current = 0;
          setErrorMsg('');
        }}
        onCanPlay={() => {
          setBuffering(false);
          setSlowBufferHint(false);
        }}
        onTimeUpdate={(e) => {
          const v = e.currentTarget;
          setCurrentTime(v.currentTime);
          if (v.duration) setDuration(v.duration);
          if (v.buffered && v.buffered.length > 0) {
            setBufferedEnd(v.buffered.end(v.buffered.length - 1));
          }
          if (!isLive && onProgress && Math.floor(v.currentTime) % 5 === 0) {
            onProgress(v.currentTime, v.duration || 0);
          }
        }}
        onProgress={(e) => {
          const v = e.currentTarget;
          if (v.buffered && v.buffered.length > 0) {
            setBufferedEnd(v.buffered.end(v.buffered.length - 1));
          }
        }}
        onEnded={() => onEnded?.()}
        onError={() => {
          if (streamUrl) {
            setBuffering(false);
            setErrorMsg('Playback interrupted. Try switching quality or refreshing stream.');
          }
        }}
        className="w-full h-full object-contain bg-black cursor-pointer"
      >
        {captions.map((cap, i) => (
          <track
            key={`${cap.url}-${i}`}
            kind="subtitles"
            src={cap.url}
            srcLang={cap.lang || 'en'}
            label={cap.label || `Subtitle ${i + 1}`}
          />
        ))}
      </video>

      {/* Hidden offscreen video for fast low-res YouTube-style scrub thumbnail previews */}
      {!isLive && (
        <video
          ref={previewVideoRef}
          muted
          playsInline
          preload="metadata"
          crossOrigin="anonymous"
          aria-hidden="true"
          tabIndex={-1}
          style={{ position: 'absolute', width: 1, height: 1, opacity: 0, pointerEvents: 'none', left: -9999 }}
        />
      )}

      {/* Buffering / Loading Spinner */}
      {(loadingResources || (buffering && streamUrl)) && !errorMsg && (
        <div className="absolute inset-0 flex flex-col items-center justify-center bg-black/45 pointer-events-none z-20">
          <Loader2 className="w-11 h-11 text-emerald-400 animate-spin" />
          <span className="mt-2.5 text-xs font-semibold text-slate-200 bg-black/75 px-3 py-1 rounded-full">
            {loadingResources
              ? 'Connecting to fastest stream server...'
              : `Buffering ${activeResource?.resolution ? `${activeResource.resolution}p` : 'HD'}...`}
          </span>
          {!loadingResources && slowBufferHint && lowerQualityResource && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                handleQualityPick(lowerQualityResource);
              }}
              className="pointer-events-auto mt-3 px-3.5 py-1.5 rounded-full bg-emerald-400/90 hover:bg-emerald-300 text-[#041019] text-xs font-extrabold shadow-lg transition-colors"
            >
              Switch to {lowerQualityResource.resolution}p (Faster)
            </button>
          )}
        </div>
      )}

      {/* Seek Flash Badge */}
      {seekFlash && (
        <div className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 px-5 py-2.5 rounded-full bg-black/75 backdrop-blur-md text-white font-display font-bold text-lg z-30 pointer-events-none">
          {seekFlash}
        </div>
      )}

      {/* Error / No Stream State */}
      {(errorMsg || (!loadingResources && !streamUrl)) && (
        <div className="absolute inset-0 flex flex-col items-center justify-center bg-[#060913]/95 p-6 text-center z-30">
          <AlertCircle className="w-10 h-10 text-amber-400 mb-3" />
          <h3 className="font-display font-bold text-lg text-white">
            {errorMsg || 'Streaming sources not yet available'}
          </h3>
          <p className="text-xs sm:text-sm text-slate-400 mt-1 max-w-md">
            Try refreshing the stream or selecting another quality / audio dub below.
          </p>
          <div className="flex flex-wrap justify-center gap-2.5 mt-4">
            {onRetryFresh && (
              <button
                type="button"
                onClick={onRetryFresh}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-emerald-400 text-[#041019] font-bold text-xs sm:text-sm hover:brightness-110"
              >
                <RefreshCw className="w-4 h-4" /> Refresh Stream
              </button>
            )}
            {resources.length > 1 && (
              <button
                type="button"
                onClick={() => {
                  const idx = resources.findIndex((r) => r === activeResource);
                  const next = resources[(idx + 1) % resources.length];
                  handleQualityPick(next);
                }}
                className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-white/10 text-white font-semibold text-xs sm:text-sm hover:bg-white/20"
              >
                Switch Quality
              </button>
            )}
          </div>
        </div>
      )}

      {/* Top Gradient Title Bar */}
      <div
        className={`absolute top-0 inset-x-0 z-20 p-3 sm:p-4 bg-gradient-to-b from-black/85 via-black/40 to-transparent flex items-center justify-between transition-opacity duration-200 pointer-events-none ${
          showControls ? 'opacity-100' : 'opacity-0'
        }`}
      >
        <div className="min-w-0 pr-4">
          <div className="flex items-center gap-2">
            {isLive && (
              <span className="px-2 py-0.5 rounded bg-red-600 text-[10px] font-extrabold text-white animate-pulse">
                ● LIVE
              </span>
            )}
            {activeResource?.resolution && (
              <span className="px-2 py-0.5 rounded bg-emerald-400/20 border border-emerald-400/40 text-emerald-300 text-[10px] font-bold">
                {activeResource.resolution >= 2160 ? '4K' : `${activeResource.resolution}p`}
              </span>
            )}
            <span className="text-xs sm:text-sm font-bold text-white truncate">{title}</span>
          </div>
        </div>
      </div>

      {/* Picture-in-Picture Active Placeholder */}
      {isPip && (
        <div className="absolute inset-0 flex flex-col items-center justify-center bg-[#060913]/90 backdrop-blur-sm z-20 p-4 text-center">
          <PictureInPicture2 className="w-10 h-10 text-emerald-400 mb-2.5" />
          <p className="font-display font-bold text-sm sm:text-base text-white">
            Playing in Picture-in-Picture
          </p>
          <button
            type="button"
            onClick={togglePip}
            className="mt-3 px-4 py-1.5 rounded-full bg-emerald-400 hover:bg-emerald-300 text-[#041019] text-xs font-extrabold transition-colors"
          >
            Return to Player
          </button>
        </div>
      )}

      {/* Center Play Button when Paused */}
      {!playing && !buffering && streamUrl && !errorMsg && !isPip && (
        <button
          type="button"
          onClick={togglePlay}
          className="absolute top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 z-20 w-16 h-16 rounded-full bg-emerald-400/95 text-[#041019] flex items-center justify-center shadow-2xl shadow-emerald-500/40 hover:scale-105 transition-transform"
        >
          <Play className="w-7 h-7 fill-current ml-0.5" />
        </button>
      )}

      {/* Bottom Controls Bar */}
      <div
        className={`absolute bottom-0 inset-x-0 z-30 px-3 sm:px-4 pt-8 pb-3 bg-gradient-to-t from-black/95 via-black/70 to-transparent transition-opacity duration-200 ${
          showControls || openMenu || hoverPreview ? 'opacity-100' : 'opacity-0 pointer-events-none'
        }`}
      >
        {/* Scrub Bar */}
        {!isLive && (
          <div
            ref={scrubBarRef}
            onClick={handleScrub}
            onMouseMove={(e) => updateScrubHover(e.clientX)}
            onMouseLeave={clearScrubHover}
            onTouchMove={(e) => {
              if (e.touches?.[0]) updateScrubHover(e.touches[0].clientX);
            }}
            onTouchEnd={clearScrubHover}
            className="group/bar relative h-4 flex items-center cursor-pointer mb-1.5"
          >
            {/* YouTube-style Hover Thumbnail & Timestamp Preview */}
            {hoverPreview && duration > 0 && (
              <div
                className="absolute bottom-6 -translate-x-1/2 pointer-events-none z-40 flex flex-col items-center"
                style={{ left: `${hoverPreview.leftPx}px` }}
              >
                {previewUrl && (
                  <div className="w-36 sm:w-44 aspect-video rounded-xl overflow-hidden bg-[#060a14] border-2 border-white/25 shadow-2xl shadow-black/90 relative mb-1.5">
                    {hoverPreview.thumb ? (
                      <img
                        src={hoverPreview.thumb}
                        alt=""
                        className={`w-full h-full object-contain bg-black transition-opacity duration-100 ${
                          hoverPreview.loading ? 'opacity-70' : 'opacity-100'
                        }`}
                      />
                    ) : (
                      <div className="w-full h-full flex items-center justify-center bg-[#0a1020]">
                        {poster && (
                          <img
                            src={poster}
                            alt=""
                            className="absolute inset-0 w-full h-full object-cover opacity-25 blur-[2px]"
                          />
                        )}
                        <Loader2 className="w-5 h-5 text-emerald-400 animate-spin relative z-10" />
                      </div>
                    )}
                    {hoverPreview.loading && hoverPreview.thumb && (
                      <div className="absolute top-1.5 right-1.5 w-5 h-5 rounded-full bg-black/70 flex items-center justify-center">
                        <Loader2 className="w-3 h-3 text-emerald-400 animate-spin" />
                      </div>
                    )}
                  </div>
                )}
                <div className="px-2.5 py-0.5 rounded-md bg-black/90 border border-white/15 text-[11px] font-extrabold text-white tabular-nums shadow-lg">
                  {formatTime(hoverPreview.time)}
                </div>
              </div>
            )}

            <div className="w-full h-1.5 group-hover/bar:h-2 transition-all bg-white/20 rounded-full overflow-hidden relative">
              <div
                className="absolute inset-y-0 left-0 bg-white/35 rounded-full transition-all"
                style={{ width: `${bufferedPct}%` }}
              />
              {hoverPreview && (
                <div
                  className="absolute inset-y-0 left-0 bg-white/30 rounded-full pointer-events-none"
                  style={{ width: `${hoverPreview.pct}%` }}
                />
              )}
              <div
                className="absolute inset-y-0 left-0 bg-gradient-to-r from-emerald-400 to-cyan-400 rounded-full"
                style={{ width: `${progressPct}%` }}
              />
            </div>
            {hoverPreview && (
              <div
                className="w-0.5 h-3 bg-white/90 rounded-full absolute pointer-events-none"
                style={{ left: `${hoverPreview.pct}%` }}
              />
            )}
            <div
              className="w-3.5 h-3.5 rounded-full bg-white shadow-md absolute -ml-1.5 opacity-0 group-hover/bar:opacity-100 transition-opacity pointer-events-none"
              style={{ left: `${progressPct}%` }}
            />
          </div>
        )}

        <div className="flex items-center justify-between gap-2">
          {/* Left Controls */}
          <div className="flex items-center gap-1.5 sm:gap-2.5">
            <button
              type="button"
              onClick={togglePlay}
              className="p-1.5 rounded-lg text-white hover:bg-white/15 transition-colors"
              title="Play/Pause (Space)"
            >
              {playing ? <Pause className="w-5 h-5" /> : <Play className="w-5 h-5 fill-current" />}
            </button>

            {!isLive && (
              <>
                <button
                  type="button"
                  onClick={() => seekBy(-10)}
                  className="p-1.5 rounded-lg text-slate-200 hover:text-white hover:bg-white/15 transition-colors"
                  title="Back 10s (←)"
                >
                  <RotateCcw className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={() => seekBy(10)}
                  className="p-1.5 rounded-lg text-slate-200 hover:text-white hover:bg-white/15 transition-colors"
                  title="Forward 10s (→)"
                >
                  <RotateCw className="w-4 h-4" />
                </button>
              </>
            )}

            <button
              type="button"
              onClick={toggleMute}
              className="p-1.5 rounded-lg text-slate-200 hover:text-white hover:bg-white/15 transition-colors"
              title="Mute (M)"
            >
              {muted || volume === 0 ? <VolumeX className="w-4 h-4" /> : <Volume2 className="w-4 h-4" />}
            </button>

            <input
              type="range"
              min="0"
              max="1"
              step="0.05"
              value={muted ? 0 : volume}
              onChange={(e) => {
                const v = parseFloat(e.target.value);
                setVolume(v);
                setMuted(v === 0);
                if (videoRef.current) {
                  videoRef.current.volume = v;
                  videoRef.current.muted = v === 0;
                }
              }}
              className="hidden sm:block w-16 accent-emerald-400 cursor-pointer"
            />

            {!isLive && (
              <span className="text-[11px] sm:text-xs font-semibold text-slate-200 tabular-nums ml-1">
                {formatTime(currentTime)} <span className="text-slate-500">/</span> {formatTime(duration)}
              </span>
            )}
          </div>

          {/* Right Controls */}
          <div className="flex items-center gap-1 sm:gap-2 relative">
            {/* Speed */}
            {!isLive && (
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setOpenMenu(openMenu === 'speed' ? null : 'speed')}
                  className="px-2 py-1 rounded-lg text-xs font-bold text-slate-200 hover:bg-white/15 flex items-center gap-1"
                  title="Playback Speed"
                >
                  <Gauge className="w-3.5 h-3.5" />
                  <span className="hidden sm:inline">{speed}x</span>
                </button>
                {openMenu === 'speed' && (
                  <div className="absolute bottom-10 right-0 w-28 bg-[#0c1324]/95 backdrop-blur-xl border border-white/15 rounded-xl p-1 shadow-2xl">
                    {[0.75, 1, 1.25, 1.5, 2].map((s) => (
                      <button
                        key={s}
                        type="button"
                        onClick={() => handleSpeedPick(s)}
                        className={`w-full text-left px-3 py-1.5 rounded-lg text-xs font-semibold ${
                          speed === s ? 'bg-emerald-400/20 text-emerald-300' : 'text-slate-200 hover:bg-white/10'
                        }`}
                      >
                        {s}x {s === 1 ? '(Normal)' : ''}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Subtitles */}
            {captions.length > 0 && (
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setOpenMenu(openMenu === 'captions' ? null : 'captions')}
                  className={`px-2 py-1 rounded-lg text-xs font-bold flex items-center gap-1 ${
                    activeCaptionIdx >= 0 ? 'bg-emerald-400/20 text-emerald-300' : 'text-slate-200 hover:bg-white/15'
                  }`}
                  title="Subtitles"
                >
                  <Subtitles className="w-4 h-4" />
                  <span className="hidden sm:inline">CC</span>
                </button>
                {openMenu === 'captions' && (
                  <div className="absolute bottom-10 right-0 w-44 max-h-56 overflow-y-auto bg-[#0c1324]/95 backdrop-blur-xl border border-white/15 rounded-xl p-1 shadow-2xl">
                    <button
                      type="button"
                      onClick={() => {
                        setActiveCaptionIdx(-1);
                        setOpenMenu(null);
                      }}
                      className={`w-full text-left px-3 py-1.5 rounded-lg text-xs font-semibold ${
                        activeCaptionIdx === -1 ? 'bg-emerald-400/20 text-emerald-300' : 'text-slate-200 hover:bg-white/10'
                      }`}
                    >
                      Off
                    </button>
                    {captions.map((c, idx) => (
                      <button
                        key={`${c.url}-${idx}`}
                        type="button"
                        onClick={() => {
                          setActiveCaptionIdx(idx);
                          setOpenMenu(null);
                        }}
                        className={`w-full text-left px-3 py-1.5 rounded-lg text-xs font-semibold truncate ${
                          activeCaptionIdx === idx ? 'bg-emerald-400/20 text-emerald-300' : 'text-slate-200 hover:bg-white/10'
                        }`}
                      >
                        {c.label || c.lang}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Quality Selector */}
            {resources.length > 0 && (
              <div className="relative">
                <button
                  type="button"
                  onClick={() => setOpenMenu(openMenu === 'quality' ? null : 'quality')}
                  className="px-2.5 py-1 rounded-lg bg-white/10 hover:bg-white/20 text-xs font-extrabold text-emerald-300 flex items-center gap-1"
                  title="Video Quality"
                >
                  <Settings className="w-3.5 h-3.5" />
                  {activeResource?.resolution
                    ? activeResource.resolution >= 2160
                      ? '4K'
                      : `${activeResource.resolution}p`
                    : 'Auto'}
                </button>
                {openMenu === 'quality' && (
                  <div className="absolute bottom-10 right-0 w-44 bg-[#0c1324]/95 backdrop-blur-xl border border-white/15 rounded-xl p-1 shadow-2xl">
                    <div className="px-2.5 py-1 text-[10px] font-bold text-slate-400 uppercase">Select Quality</div>
                    {resources.map((res, idx) => {
                      const isSel = res === activeResource;
                      const label = res.resolution >= 2160 ? '4K UHD' : `${res.resolution}p`;
                      return (
                        <button
                          key={`${res.resourceId}-${res.resolution}-${idx}`}
                          type="button"
                          onClick={() => handleQualityPick(res)}
                          className={`w-full flex items-center justify-between px-3 py-1.5 rounded-lg text-xs font-semibold ${
                            isSel ? 'bg-emerald-400/20 text-emerald-300' : 'text-slate-200 hover:bg-white/10'
                          }`}
                        >
                          <span>{label}</span>
                          <span className="text-[10px] text-slate-400">{formatBytes(res.size)}</span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            )}

            {/* Direct Download (non-live) */}
            {!isLive && streamUrl && (() => {
              const dl = buildDownloadUrl(streamUrl, title, activeResource?.resolution);
              const isExternal = !dl.href.includes('/fetch?');
              return (
                <a
                  href={dl.href}
                  target={isExternal ? '_blank' : undefined}
                  rel={isExternal ? 'noreferrer' : undefined}
                  download={dl.filename}
                  className="hidden sm:inline-flex p-1.5 rounded-lg text-slate-200 hover:text-emerald-300 hover:bg-white/15 transition-colors"
                  title={`Download ${dl.filename}`}
                >
                  <Download className="w-4 h-4" />
                </a>
              );
            })()}

            {/* Picture-in-Picture */}
            {pipSupported && streamUrl && (
              <button
                type="button"
                onClick={togglePip}
                className={`p-1.5 rounded-lg transition-colors ${
                  isPip
                    ? 'bg-emerald-400/20 text-emerald-300'
                    : 'text-white hover:bg-white/15'
                }`}
                title={isPip ? 'Exit Picture-in-Picture (P)' : 'Picture-in-Picture (P)'}
                aria-label={isPip ? 'Exit Picture-in-Picture' : 'Picture-in-Picture'}
              >
                <PictureInPicture2 className="w-4 h-4" />
              </button>
            )}

            <button
              type="button"
              onClick={toggleFullscreen}
              className="p-1.5 rounded-lg text-white hover:bg-white/15 transition-colors"
              title="Fullscreen (F)"
            >
              {isFullscreen ? <Minimize className="w-4 h-4" /> : <Maximize className="w-4 h-4" />}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

