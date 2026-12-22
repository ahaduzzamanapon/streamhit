import React, { useEffect, useState } from 'react';
import { Smartphone, Tv, Monitor, Download, CheckCircle2, ShieldCheck, Zap, Sparkles } from 'lucide-react';
import { api } from '../lib/api';

export default function DownloadPage() {
  const [ver, setVer] = useState({ versionName: '1.0.37', versionCode: 37 });

  useEffect(() => {
    document.title = 'Download NXLY Stream App — Android Mobile, Android TV & PC';
    // Preserve exact Meta Pixel funnel event for Ads optimization
    try {
      if (typeof window.fbq === 'function') {
        window.fbq('track', 'InitiateCheckout', {
          content_name: 'NXLY Stream App Download Page',
          content_category: 'App Download',
        });
      }
    } catch {}

    api
      .getAppVersion()
      .then((v) => {
        if (v?.versionName) setVer(v);
      })
      .catch(() => {});
  }, []);

  const handleTrackDownload = (platform, href) => {
    try {
      if (typeof window.fbq === 'function') {
        window.fbq('track', 'Lead', {
          content_name: 'NXLY Stream App',
          content_category: platform,
        });
        window.fbq('trackCustom', 'download', {
          content_name: 'NXLY Stream App',
          platform,
          download_url: href,
        });
      }
    } catch {}
  };

  return (
    <div className="min-h-screen pt-24 pb-16 max-w-5xl mx-auto px-4 sm:px-6">
      {/* Hero */}
      <div className="text-center max-w-2xl mx-auto mb-12">
        <span className="inline-flex items-center gap-1.5 px-3.5 py-1.5 rounded-full bg-emerald-400/15 border border-emerald-400/35 text-emerald-300 text-xs font-extrabold mb-4">
          <Sparkles className="w-3.5 h-3.5" /> Official Latest Release v{ver.versionName}
        </span>
        <h1 className="font-display font-black text-3xl sm:text-5xl text-white leading-tight">
          Download <span className="text-emerald-400">NXLY Stream</span> Free
        </h1>
        <p className="text-sm sm:text-base text-slate-300 mt-3 leading-relaxed">
          Star Jalsha, Zee Bangla, Live Cricket &amp; Football, Latest Movies, Hindi Dubbed Series &amp; Anime — all in one ultra-fast app with 1080p Offline Downloads.
        </p>
      </div>

      {/* 3 Platform Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        {/* Android Mobile */}
        <div className="relative p-6 rounded-3xl bg-gradient-to-b from-emerald-500/15 to-[#0c1222] border-2 border-emerald-400/60 shadow-2xl shadow-emerald-500/10 flex flex-col">
          <span className="absolute -top-3 right-5 px-3 py-1 rounded-full bg-emerald-400 text-[#041019] text-[10px] font-black uppercase">
            Most Popular
          </span>
          <div className="w-12 h-12 rounded-2xl bg-emerald-400/20 text-emerald-300 flex items-center justify-center mb-4">
            <Smartphone className="w-6 h-6" />
          </div>
          <h2 className="font-display font-bold text-xl text-white">Android Mobile</h2>
          <p className="text-xs text-slate-400 mt-1">Android 7.0+ • ~15 MB • Direct Fast CDN</p>
          <ul className="space-y-2 mt-5 text-xs text-slate-300 flex-1">
            <li className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" /> Live TV (Star Jalsha, Zee Bangla, Sports)</li>
            <li className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" /> 10× Faster Direct Playback (No Buffering)</li>
            <li className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" /> Offline 360p–1080p Downloads + AI Subtitles</li>
          </ul>
          <a
            href="/app.apk"
            onClick={() => handleTrackDownload('Android Mobile', '/app.apk')}
            className="mt-6 w-full inline-flex items-center justify-center gap-2 py-3.5 rounded-2xl bg-gradient-to-r from-emerald-400 to-cyan-400 text-[#041019] font-extrabold text-sm shadow-lg shadow-emerald-500/25 hover:brightness-110 transition-all"
          >
            <Download className="w-4 h-4" /> Download Android APK
          </a>
        </div>

        {/* Android TV */}
        <div className="p-6 rounded-3xl bg-[#0c1222] border border-white/10 hover:border-cyan-400/50 transition-all flex flex-col">
          <div className="w-12 h-12 rounded-2xl bg-cyan-400/15 text-cyan-300 flex items-center justify-center mb-4">
            <Tv className="w-6 h-6" />
          </div>
          <h2 className="font-display font-bold text-xl text-white">Android TV / TV Box</h2>
          <p className="text-xs text-slate-400 mt-1">Full Remote D-Pad UI • 4K Ready</p>
          <ul className="space-y-2 mt-5 text-xs text-slate-300 flex-1">
            <li className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-cyan-400 shrink-0" /> Dedicated Big-Screen Cinema Portal</li>
            <li className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-cyan-400 shrink-0" /> Smooth TV Remote Navigation</li>
            <li className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-cyan-400 shrink-0" /> Live TV Channels + Live Sports</li>
          </ul>
          <a
            href="/download/tv"
            onClick={() => handleTrackDownload('Android TV', '/download/tv')}
            className="mt-6 w-full inline-flex items-center justify-center gap-2 py-3.5 rounded-2xl bg-cyan-400/15 hover:bg-cyan-400 hover:text-[#041019] border border-cyan-400/40 text-cyan-300 font-extrabold text-sm transition-all"
          >
            <Download className="w-4 h-4" /> Download TV APK
          </a>
        </div>

        {/* Windows PC */}
        <div className="p-6 rounded-3xl bg-[#0c1222] border border-white/10 hover:border-indigo-400/50 transition-all flex flex-col">
          <div className="w-12 h-12 rounded-2xl bg-indigo-400/15 text-indigo-300 flex items-center justify-center mb-4">
            <Monitor className="w-6 h-6" />
          </div>
          <h2 className="font-display font-bold text-xl text-white">Windows PC / Laptop</h2>
          <p className="text-xs text-slate-400 mt-1">Windows 10 / 11 • Desktop Installer</p>
          <ul className="space-y-2 mt-5 text-xs text-slate-300 flex-1">
            <li className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-indigo-400 shrink-0" /> Full Desktop Cinema Experience</li>
            <li className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-indigo-400 shrink-0" /> Keyboard Shortcuts &amp; Fullscreen HD</li>
            <li className="flex items-center gap-2"><CheckCircle2 className="w-4 h-4 text-indigo-400 shrink-0" /> Free Movies, Series &amp; Live Sports</li>
          </ul>
          <a
            href="/download/windows"
            onClick={() => handleTrackDownload('Windows PC', '/download/windows')}
            className="mt-6 w-full inline-flex items-center justify-center gap-2 py-3.5 rounded-2xl bg-white/10 hover:bg-white/20 border border-white/15 text-white font-extrabold text-sm transition-all"
          >
            <Download className="w-4 h-4" /> Download for Windows
          </a>
        </div>
      </div>

      {/* Quick Install Guide */}
      <div className="mt-10 p-6 rounded-2xl bg-[#0c1222] border border-white/10 grid grid-cols-1 sm:grid-cols-3 gap-4 text-center">
        <div>
          <ShieldCheck className="w-6 h-6 text-emerald-400 mx-auto mb-2" />
          <div className="font-bold text-sm text-white">100% Safe &amp; Verified</div>
          <div className="text-xs text-slate-400 mt-1">Clean official signed APK — no account or login needed.</div>
        </div>
        <div>
          <Zap className="w-6 h-6 text-cyan-400 mx-auto mb-2" />
          <div className="font-bold text-sm text-white">1-Tap Install</div>
          <div className="text-xs text-slate-400 mt-1">Tap the downloaded APK → Allow Unknown Sources → Install!</div>
        </div>
        <div>
          <Sparkles className="w-6 h-6 text-amber-400 mx-auto mb-2" />
          <div className="font-bold text-sm text-white">Always Free</div>
          <div className="text-xs text-slate-400 mt-1">Zero monthly fees — share with friends to unlock VIP!</div>
        </div>
      </div>
    </div>
  );
}

