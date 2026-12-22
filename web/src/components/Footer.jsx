import React from 'react';
import { Link } from 'react-router-dom';
import { Smartphone, Tv, Monitor, Download } from 'lucide-react';

export default function Footer() {
  return (
    <footer className="mt-16 border-t border-white/10 bg-[#050811] pb-24 lg:pb-10">
      <div className="max-w-[1440px] mx-auto px-4 sm:px-6 py-10">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-8">
          <div className="md:col-span-2">
            <Link to="/" className="inline-flex items-center gap-2.5">
              <img src="/favicon.png" alt="NXLY" className="w-8 h-8 rounded-lg" />
              <span className="font-display font-black text-xl text-white">
                NXLY <span className="text-emerald-400">STREAM</span>
              </span>
            </Link>
            <p className="mt-3 text-sm text-slate-400 max-w-md leading-relaxed">
              Watch the latest HD Movies, Hindi Dubbed hits, Bengali Cinema, Anime, TV Series &amp; Live Sports free across Web, Android Mobile, Android TV &amp; Windows PC.
            </p>
            <div className="flex flex-wrap gap-2 mt-4">
              <Link
                to="/download"
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-emerald-400/15 border border-emerald-400/35 text-emerald-300 text-xs font-bold hover:bg-emerald-400/25 transition-colors"
              >
                <Smartphone className="w-3.5 h-3.5" /> Android APK
              </Link>
              <Link
                to="/download"
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-cyan-400/10 border border-cyan-400/30 text-cyan-300 text-xs font-bold hover:bg-cyan-400/20 transition-colors"
              >
                <Tv className="w-3.5 h-3.5" /> Android TV
              </Link>
              <Link
                to="/download"
                className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-xl bg-white/5 border border-white/10 text-slate-200 text-xs font-bold hover:bg-white/10 transition-colors"
              >
                <Monitor className="w-3.5 h-3.5" /> Windows PC
              </Link>
            </div>
          </div>

          <div>
            <h4 className="font-display font-bold text-sm text-white uppercase tracking-wider mb-3">Explore</h4>
            <ul className="space-y-2 text-sm text-slate-400">
              <li><Link to="/movies" className="hover:text-emerald-400 transition-colors">Movies</Link></li>
              <li><Link to="/tv" className="hover:text-emerald-400 transition-colors">TV Series</Link></li>
              <li><Link to="/anime" className="hover:text-emerald-400 transition-colors">Anime</Link></li>
              <li><Link to="/sports" className="hover:text-emerald-400 transition-colors">Live Sports</Link></li>
              <li><a href="https://videodownloader.nxly.online/" target="_blank" rel="noopener" className="hover:text-emerald-400 transition-colors">Video Downloader</a></li>
              <li><Link to="/download" className="hover:text-emerald-400 transition-colors inline-flex items-center gap-1"><Download className="w-3.5 h-3.5" /> Download App</Link></li>
            </ul>
          </div>

          <div>
            <h4 className="font-display font-bold text-sm text-white uppercase tracking-wider mb-3">Legal &amp; Info</h4>
            <ul className="space-y-2 text-sm text-slate-400">
              <li><a href="/about" className="hover:text-emerald-400 transition-colors">About Us</a></li>
              <li><a href="/contact" className="hover:text-emerald-400 transition-colors">Contact</a></li>
              <li><a href="/dmca" className="hover:text-emerald-400 transition-colors">DMCA Policy</a></li>
              <li><a href="/privacy-policy" className="hover:text-emerald-400 transition-colors">Privacy Policy</a></li>
              <li><a href="/terms-of-service" className="hover:text-emerald-400 transition-colors">Terms of Service</a></li>
            </ul>
          </div>
        </div>

        <div className="mt-8 pt-6 border-t border-white/5 flex flex-col sm:flex-row items-center justify-between gap-2 text-xs text-slate-500">
          <span>© {new Date().getFullYear()} NXLY Stream. All rights reserved.</span>
          <span>Optimized for Fast HD Streaming</span>
        </div>
      </div>
    </footer>
  );
}

