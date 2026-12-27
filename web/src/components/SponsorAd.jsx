import React, { useEffect, useState, useRef } from 'react';
import { ExternalLink, Sparkles, ShieldCheck } from 'lucide-react';
import { api } from '../lib/api';

let _adConfigCache = null;
let _adConfigTs = 0;
let _adConfigInflight = null;
let _urlRotateIdx = 0;
const AD_CONFIG_TTL_MS = 5 * 60 * 1000;
const GATE_STORAGE_KEY = 'nxly_web_sponsor_gate_ts';
const DL_AD_STORAGE_KEY = 'nxly_web_dl_sponsor_ts';

export async function fetchAdConfig(force = false) {
  const now = Date.now();
  if (!force && _adConfigCache && now - _adConfigTs < AD_CONFIG_TTL_MS) {
    return _adConfigCache;
  }
  if (_adConfigInflight) return _adConfigInflight;

  _adConfigInflight = fetch('/api/ad/config')
    .then((r) => (r.ok ? r.json() : null))
    .then((d) => {
      if (d && d.code === 0) {
        _adConfigCache = d;
        _adConfigTs = Date.now();
      }
      return d;
    })
    .catch(() => null)
    .finally(() => {
      _adConfigInflight = null;
    });

  return _adConfigInflight;
}

export function resolveSponsorUrl(config, placementKey = '') {
  if (!config || !config.enabled) return '';
  const placement = placementKey ? config.placements?.[placementKey] : null;
  if (placement && placement.enabled === false) return '';
  const placementUrl = (placement?.url || '').trim();
  if (placementUrl.startsWith('http://') || placementUrl.startsWith('https://')) {
    return placementUrl;
  }
  const pool = (config.player_webview?.urls || []).filter(
    (u) => typeof u === 'string' && (u.startsWith('http://') || u.startsWith('https://'))
  );
  if (pool.length > 0) {
    const picked = pool[_urlRotateIdx % pool.length];
    _urlRotateIdx = (_urlRotateIdx + 1) % pool.length;
    return picked;
  }
  const fallback = (config.sponsor_url || '').trim();
  return fallback.startsWith('http://') || fallback.startsWith('https://') ? fallback : '';
}

export function logAdEvent(eventType, videoTitle = '') {
  try {
    const deviceId = api.getSessionId();
    fetch('/api/ad/event', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        event: eventType,
        device_id: deviceId,
        device_model: 'Web Browser',
        video_title: String(videoTitle || 'Web Sponsor').slice(0, 120),
      }),
      keepalive: true,
    }).catch(() => {});
  } catch {}
}

export function triggerDownloadSponsor(videoTitle = '') {
  try {
    const last = Number(sessionStorage.getItem(DL_AD_STORAGE_KEY) || '0');
    if (Date.now() - last < 15 * 60 * 1000) return;
    const cfg = _adConfigCache;
    if (!cfg || !cfg.enabled || cfg.placements?.download_single?.enabled === false) return;
    const url = resolveSponsorUrl(cfg, 'download_single');
    if (!url) return;
    sessionStorage.setItem(DL_AD_STORAGE_KEY, String(Date.now()));
    logAdEvent('click', `Download: ${videoTitle || 'Web'}`);
    window.open(url, '_blank', 'noopener,noreferrer');
  } catch {}
}

export function SponsorBanner({ placement = 'player_webview', title = 'NXLY Web', variant = 'wide', className = '' }) {
  const [config, setConfig] = useState(_adConfigCache);
  const [sponsorUrl, setSponsorUrl] = useState('');
  const impressedRef = useRef('');

  useEffect(() => {
    let cancelled = false;
    fetchAdConfig().then((cfg) => {
      if (cancelled || !cfg) return;
      setConfig(cfg);
      const url = resolveSponsorUrl(cfg, placement === 'player_webview' ? '' : placement);
      setSponsorUrl(url);
    });
    return () => {
      cancelled = true;
    };
  }, [placement]);

  // Rotate link if refresh_seconds is configured in Admin
  useEffect(() => {
    if (!config?.enabled || !config?.player_webview?.enabled) return;
    const urls = config.player_webview?.urls || [];
    if (urls.length < 2) return;
    const ms = Math.max(60, Number(config.player_webview?.refresh_seconds || 300)) * 1000;
    const t = setInterval(() => {
      const next = resolveSponsorUrl(config, placement === 'player_webview' ? '' : placement);
      if (next) setSponsorUrl(next);
    }, ms);
    return () => clearInterval(t);
  }, [config, placement]);

  // Record 1 honest impression when banner becomes visible
  useEffect(() => {
    if (!sponsorUrl) return;
    const key = `${placement}:${title}`;
    if (impressedRef.current === key) return;
    impressedRef.current = key;
    logAdEvent('impression', `Web Banner (${title})`);
  }, [sponsorUrl, placement, title]);

  if (!config?.enabled || !sponsorUrl) return null;
  if (placement === 'player_webview' && config.player_webview?.enabled === false) return null;

  const handleClick = () => {
    logAdEvent('click', `Web Banner (${title})`);
  };

  if (variant === 'sidebar') {
    return (
      <a
        href={sponsorUrl}
        target="_blank"
        rel="noopener noreferrer"
        onClick={handleClick}
        className={`group block relative overflow-hidden rounded-2xl bg-gradient-to-br from-[#0e1c2e] via-[#10162b] to-[#1a1030] border border-emerald-400/35 hover:border-emerald-400 p-4 transition-all shadow-lg shadow-black/40 ${className}`}
      >
        <div className="flex items-center justify-between gap-2 mb-2.5">
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-400/15 border border-amber-400/40 text-amber-300 text-[10px] font-extrabold uppercase tracking-wider">
            <Sparkles className="w-3 h-3" /> Sponsored
          </span>
          <span className="text-[10px] font-bold text-slate-400 border border-white/10 px-1.5 py-0.5 rounded">AD</span>
        </div>
        <div className="font-display font-bold text-sm text-white leading-snug">
          Support Free HD Streaming on NXLY
        </div>
        <p className="text-[11px] text-slate-400 mt-1">
          Opens sponsor in a new tab — your video stays right here.
        </p>
        <div className="mt-3 w-full inline-flex items-center justify-center gap-1.5 py-2 rounded-xl bg-gradient-to-r from-emerald-400 to-cyan-400 text-[#041019] font-extrabold text-xs group-hover:brightness-110 transition-all">
          Visit Sponsor <ExternalLink className="w-3.5 h-3.5" />
        </div>
      </a>
    );
  }

  return (
    <a
      href={sponsorUrl}
      target="_blank"
      rel="noopener noreferrer"
      onClick={handleClick}
      className={`group flex flex-col sm:flex-row sm:items-center justify-between gap-4 relative overflow-hidden rounded-2xl bg-gradient-to-r from-[#0d1c2e] via-[#0f162b] to-[#171230] border border-emerald-400/30 hover:border-emerald-400/80 px-4 sm:px-5 py-3.5 transition-all shadow-lg shadow-black/40 ${className}`}
    >
      <div className="flex items-center gap-3.5 min-w-0">
        <div className="w-10 h-10 rounded-xl bg-emerald-400/15 border border-emerald-400/35 flex items-center justify-center shrink-0">
          <Sparkles className="w-5 h-5 text-emerald-300" />
        </div>
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <span className="text-[10px] font-extrabold uppercase tracking-wider px-2 py-0.5 rounded bg-amber-400/15 text-amber-300 border border-amber-400/35">
              Sponsored AD
            </span>
            <span className="text-[11px] text-slate-400 hidden sm:inline">Opens in new tab</span>
          </div>
          <div className="font-display font-bold text-sm sm:text-base text-white truncate mt-0.5">
            Support NXLY Stream — Unlock Free Ultra-Fast HD Servers
          </div>
        </div>
      </div>

      <span className="self-start sm:self-center shrink-0 inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-gradient-to-r from-emerald-400 to-cyan-400 text-[#041019] font-extrabold text-xs sm:text-sm group-hover:brightness-110 transition-all shadow-md shadow-emerald-500/20">
        Open Sponsor <ExternalLink className="w-3.5 h-3.5" />
      </span>
    </a>
  );
}

export function SponsorGateModal({ title = 'Video', onUnlock }) {
  const [config, setConfig] = useState(null);
  const [sponsorUrl, setSponsorUrl] = useState('');
  const [active, setActive] = useState(false);
  const doneRef = useRef(false);

  const finish = () => {
    if (doneRef.current) return;
    doneRef.current = true;
    try {
      sessionStorage.setItem(GATE_STORAGE_KEY, String(Date.now()));
    } catch {}
    setActive(false);
    onUnlock?.();
  };

  useEffect(() => {
    let cancelled = false;
    fetchAdConfig().then((cfg) => {
      if (cancelled) return;
      if (!cfg || !cfg.enabled || cfg.placements?.player_start?.enabled === false) {
        finish();
        return;
      }
      const intervalMin = Math.max(1, Number(cfg.playback_interval_minutes || 30));
      const last = Number(sessionStorage.getItem(GATE_STORAGE_KEY) || '0');
      if (last > 0 && Date.now() - last < intervalMin * 60 * 1000) {
        finish();
        return;
      }
      const url = resolveSponsorUrl(cfg, 'player_start');
      if (!url) {
        finish();
        return;
      }
      setConfig(cfg);
      setSponsorUrl(url);
      setActive(true);
      logAdEvent('impression', `Web Pre-Roll (${title})`);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  if (!active || !sponsorUrl) return null;

  const handleSponsorClick = () => {
    logAdEvent('click', `Web Pre-Roll (${title})`);
    finish();
  };

  return (
    <div className="fixed inset-0 z-[120] bg-[#040711]/92 backdrop-blur-md flex items-center justify-center p-4">
      <div className="relative w-full max-w-md rounded-3xl bg-gradient-to-br from-[#0e1a2f] via-[#0b1324] to-[#171130] border border-emerald-400/45 p-6 sm:p-7 shadow-2xl shadow-black/80 text-center">
        <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-amber-400/15 border border-amber-400/40 text-amber-300 text-xs font-extrabold mb-4">
          <Sparkles className="w-3.5 h-3.5" /> {config?.dialog_title || 'VIP Sponsor Center'}
        </div>

        <h3 className="font-display font-black text-xl sm:text-2xl text-white leading-tight">
          Unlock HD Video Playback
        </h3>
        <p className="text-xs sm:text-sm text-slate-300 mt-2 leading-relaxed">
          Click the Sponsor button below to unlock and start watching immediately — the sponsor opens in a new tab so your video stays right here.
        </p>

        <a
          href={sponsorUrl}
          target="_blank"
          rel="noopener noreferrer"
          onClick={handleSponsorClick}
          className="mt-6 w-full inline-flex items-center justify-center gap-2 py-4 px-5 rounded-2xl bg-gradient-to-r from-emerald-400 to-cyan-400 text-[#041019] font-extrabold text-sm sm:text-base shadow-xl shadow-emerald-500/35 hover:brightness-110 active:scale-[0.98] transition-all"
        >
          <ExternalLink className="w-5 h-5" />
          Open Sponsor &amp; Watch Now
        </a>

        <div className="mt-4 pt-3 border-t border-white/10 flex items-center justify-center gap-1.5 text-[11px] text-slate-400">
          <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
          <span>Opens in a new tab • Video unlocks instantly after click</span>
        </div>
      </div>
    </div>
  );
}

