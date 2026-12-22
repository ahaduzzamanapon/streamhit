import React, { useState, useEffect, useRef } from 'react';
import { Link, NavLink, useNavigate, useLocation } from 'react-router-dom';
import { Search, Home, Film, Tv, Trophy, Bookmark, Download, X, Sparkles } from 'lucide-react';
import { api, getCoverUrl, buildDetailUrl, getYear } from '../lib/api';

export default function Navbar() {
  const navigate = useNavigate();
  const location = useLocation();
  const [scrolled, setScrolled] = useState(false);
  const [query, setQuery] = useState('');
  const [results, setResults] = useState([]);
  const [openDropdown, setOpenDropdown] = useState(false);
  const [searching, setSearching] = useState(false);
  const searchWrapRef = useRef(null);
  const inputRef = useRef(null);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 18);
    window.addEventListener('scroll', onScroll, { passive: true });
    return () => window.removeEventListener('scroll', onScroll);
  }, []);

  // Keyboard shortcut: press '/' or Ctrl+K to jump to search
  useEffect(() => {
    const onKey = (e) => {
      if (['INPUT', 'TEXTAREA', 'SELECT'].includes(document.activeElement?.tagName)) return;
      if (e.key === '/' || ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k')) {
        e.preventDefault();
        inputRef.current?.focus();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, []);

  useEffect(() => {
    const onClickOut = (e) => {
      if (searchWrapRef.current && !searchWrapRef.current.contains(e.target)) {
        setOpenDropdown(false);
      }
    };
    document.addEventListener('mousedown', onClickOut);
    return () => document.removeEventListener('mousedown', onClickOut);
  }, []);

  useEffect(() => {
    setOpenDropdown(false);
  }, [location.pathname, location.search]);

  useEffect(() => {
    const q = query.trim();
    if (q.length < 2) {
      setResults([]);
      setSearching(false);
      setOpenDropdown(false);
      return;
    }
    setOpenDropdown(true);
    const timer = setTimeout(async () => {
      setSearching(true);
      try {
        const { items } = await api.search(q, 1, 8);
        setResults(items);
      } catch {
        setResults([]);
      } finally {
        setSearching(false);
      }
    }, 260);
    return () => clearTimeout(timer);
  }, [query]);

  const handleSubmit = (e) => {
    e.preventDefault();
    if (query.trim()) {
      setOpenDropdown(false);
      navigate(`/search?q=${encodeURIComponent(query.trim())}`);
    }
  };

  const navLinkClass = ({ isActive }) =>
    `px-3.5 py-2 rounded-full text-sm font-semibold transition-all flex items-center gap-1.5 ${
      isActive
        ? 'bg-emerald-400/15 text-emerald-300 ring-1 ring-emerald-400/35'
        : 'text-slate-300 hover:text-white hover:bg-white/5'
    }`;

  return (
    <>
      <header
        className={`fixed top-0 inset-x-0 z-50 transition-colors duration-200 ${
          scrolled
            ? 'bg-[#060a15]/95 backdrop-blur-md border-b border-white/10 shadow-xl shadow-black/50'
            : 'bg-gradient-to-b from-[#060913]/95 via-[#060913]/70 to-transparent'
        }`}
      >
        <div className="max-w-[1440px] mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-3">
          {/* Brand */}
          <Link to="/" className="flex items-center gap-2.5 shrink-0 group">
            <img
              src="/favicon.png"
              alt="NXLY Stream"
              className="w-8 h-8 rounded-lg object-cover ring-1 ring-emerald-400/40 group-hover:scale-105 transition-transform"
            />
            <span className="font-display font-black text-lg sm:text-xl tracking-tight text-white">
              NXLY <span className="text-emerald-400">STREAM</span>
            </span>
          </Link>

          {/* Desktop Navigation */}
          <nav className="hidden lg:flex items-center gap-1">
            <NavLink to="/" end className={navLinkClass}>
              <Home className="w-4 h-4" /> Home
            </NavLink>
            <NavLink to="/movies" className={navLinkClass}>
              <Film className="w-4 h-4" /> Movies
            </NavLink>
            <NavLink to="/tv" className={navLinkClass}>
              <Tv className="w-4 h-4" /> TV Series
            </NavLink>
            <NavLink to="/anime" className={navLinkClass}>
              <Sparkles className="w-4 h-4" /> Anime
            </NavLink>
            <NavLink to="/sports" className={navLinkClass}>
              <Trophy className="w-4 h-4" /> Live Sports
            </NavLink>
            <NavLink to="/watchlist" className={navLinkClass}>
              <Bookmark className="w-4 h-4" /> My List
            </NavLink>
          </nav>

          {/* Search + App Download */}
          <div className="flex items-center gap-2.5 flex-1 lg:flex-initial justify-end max-w-md">
            <div ref={searchWrapRef} className="relative flex-1 max-w-[290px] sm:max-w-[330px]">
              <form onSubmit={handleSubmit} className="relative">
                <Search className="w-4 h-4 text-emerald-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                <input
                  ref={inputRef}
                  type="text"
                  value={query}
                  onFocus={() => query.trim().length >= 2 && setOpenDropdown(true)}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Search movies, series... (/)"
                  className="w-full pl-10 pr-8 py-2 rounded-full bg-[#0d1527] hover:bg-[#131d35] focus:bg-[#0b1222] border border-white/15 focus:border-emerald-400/70 text-sm text-white placeholder-slate-400 outline-none transition-colors"
                />
                {query && (
                  <button
                    type="button"
                    onClick={() => {
                      setQuery('');
                      setResults([]);
                      setOpenDropdown(false);
                    }}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-white p-0.5"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                )}
              </form>

              {/* Solid High-Contrast Live Search Dropdown */}
              {openDropdown && (
                <div
                  style={{ backgroundColor: '#090f1e' }}
                  className="fixed sm:absolute left-3 right-3 sm:left-auto sm:right-0 top-[68px] sm:top-full sm:w-[390px] sm:mt-2.5 border border-emerald-400/30 rounded-2xl shadow-[0_24px_65px_rgba(0,0,0,0.95)] overflow-hidden z-[100]"
                >
                  <div className="px-3.5 py-2 border-b border-white/10 flex items-center justify-between bg-[#060b16]">
                    <span className="text-[11px] font-bold uppercase tracking-wider text-slate-400">
                      {searching ? 'Searching...' : `Results for "${query.trim()}"`}
                    </span>
                    <button
                      type="button"
                      onClick={() => setOpenDropdown(false)}
                      className="text-slate-400 hover:text-white p-0.5"
                    >
                      <X className="w-3.5 h-3.5" />
                    </button>
                  </div>

                  {searching ? (
                    <div className="p-4 space-y-2.5">
                      {[1, 2, 3].map((n) => (
                        <div key={n} className="flex items-center gap-3">
                          <div className="w-10 h-14 rounded-lg skeleton-shimmer shrink-0" />
                          <div className="flex-1 space-y-2">
                            <div className="h-3.5 w-3/4 rounded skeleton-shimmer" />
                            <div className="h-3 w-1/2 rounded skeleton-shimmer" />
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : results.length === 0 ? (
                    <div className="p-6 text-xs text-slate-400 text-center">No results found for "{query}".</div>
                  ) : (
                    <div className="max-h-[420px] overflow-y-auto divide-y divide-white/[0.06]">
                      {results.map((it) => (
                        <Link
                          key={`${it.subjectId}-${it.detailPath}`}
                          to={buildDetailUrl(it)}
                          onClick={() => setOpenDropdown(false)}
                          className="flex items-center gap-3 p-3 bg-[#090f1e] hover:bg-[#131e36] transition-colors"
                        >
                          <img
                            src={getCoverUrl(it)}
                            alt={it.title}
                            loading="lazy"
                            decoding="async"
                            onError={(e) => (e.currentTarget.src = '/default-cover.png')}
                            className="w-11 h-16 rounded-lg object-cover bg-slate-900 ring-1 ring-white/10 shrink-0"
                          />
                          <div className="min-w-0 flex-1">
                            <div className="text-sm font-bold text-white truncate">{it.title}</div>
                            <div className="flex items-center gap-2 mt-1.5 text-xs text-slate-300">
                              <span className="text-amber-400 font-bold">★ {it.imdbRatingValue || '7.5'}</span>
                              {getYear(it) && <span className="text-slate-400">{getYear(it)}</span>}
                              <span className="px-2 py-0.5 rounded-md bg-emerald-400/15 text-emerald-300 text-[10px] font-bold">
                                {Number(it.subjectType) === 2 ? 'Series' : 'Movie'}
                              </span>
                            </div>
                          </div>
                        </Link>
                      ))}
                      <button
                        type="button"
                        onClick={handleSubmit}
                        className="w-full py-3 text-xs font-extrabold text-emerald-400 bg-[#070c18] hover:bg-emerald-400/15 transition-colors"
                      >
                        See all results for "{query}" →
                      </button>
                    </div>
                  )}
                </div>
              )}
            </div>

            <Link
              to="/download"
              className="hidden sm:inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-gradient-to-r from-emerald-400 to-cyan-400 text-[#041019] font-extrabold text-xs sm:text-sm shadow-lg shadow-emerald-500/20 hover:brightness-110 transition-all shrink-0"
            >
              <Download className="w-4 h-4" /> Get App
            </Link>
          </div>
        </div>
      </header>

      {/* Mobile Bottom Navigation Bar */}
      <nav className="lg:hidden fixed bottom-0 inset-x-0 z-50 bg-[#070c18]/95 backdrop-blur-md border-t border-white/10 px-2 pb-[env(safe-area-inset-bottom)]">
        <div className="grid grid-cols-5 py-1.5">
          {[
            { to: '/', label: 'Home', Icon: Home, end: true },
            { to: '/movies', label: 'Movies', Icon: Film },
            { to: '/tv', label: 'Series', Icon: Tv },
            { to: '/sports', label: 'Live', Icon: Trophy },
            { to: '/download', label: 'App', Icon: Download },
          ].map(({ to, label, Icon, end }) => (
            <NavLink
              key={to}
              to={to}
              end={end}
              className={({ isActive }) =>
                `flex flex-col items-center justify-center gap-0.5 py-1 rounded-xl text-[10px] font-semibold transition-colors ${
                  isActive ? 'text-emerald-400' : 'text-slate-400 hover:text-slate-200'
                }`
              }
            >
              <Icon className="w-5 h-5" />
              <span>{label}</span>
            </NavLink>
          ))}
        </div>
      </nav>
    </>
  );
}
