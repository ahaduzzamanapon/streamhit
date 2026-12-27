import React, { useEffect, lazy, Suspense } from 'react';
import { BrowserRouter, Routes, Route, Navigate, useLocation } from 'react-router-dom';
import Navbar from './components/Navbar';
import Footer from './components/Footer';
import HomePage from './pages/HomePage';
import { api } from './lib/api';

// Code-split secondary pages so Homepage boots ultra-fast (~70% lighter initial JS!)
const ExplorePage = lazy(() => import('./pages/ExplorePage'));
const DetailsPage = lazy(() => import('./pages/DetailsPage'));
const WatchPage = lazy(() => import('./pages/WatchPage'));
const SportsPage = lazy(() => import('./pages/SportsPage'));
const SearchPage = lazy(() => import('./pages/SearchPage'));
const WatchlistPage = lazy(() => import('./pages/WatchlistPage'));
const DownloadPage = lazy(() => import('./pages/DownloadPage'));

function PageFallback() {
  return (
    <div className="min-h-screen pt-24 max-w-[1440px] mx-auto px-4 sm:px-6 space-y-6">
      <div className="h-[300px] rounded-3xl skeleton-shimmer" />
      <div className="grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-6 gap-4">
        {Array.from({ length: 12 }).map((_, i) => (
          <div key={i} className="aspect-[2/3] rounded-xl skeleton-shimmer" />
        ))}
      </div>
    </div>
  );
}

function ScrollAndHeartbeat() {
  const { pathname, search } = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
    if (!pathname.startsWith('/watch')) {
      api.setWatching(false);
    }
    const qs = new URLSearchParams(search);
    if (pathname === '/') api.setPageLabel('Home');
    else if (pathname === '/movies') api.setPageLabel('Movies');
    else if (pathname === '/tv') api.setPageLabel('TV Series');
    else if (pathname === '/anime') api.setPageLabel('Anime');
    else if (pathname.startsWith('/sports') || pathname.startsWith('/live-events')) api.setPageLabel('Live Sports');
    else if (pathname.startsWith('/search')) {
      const q = (qs.get('q') || qs.get('keyword') || '').trim();
      api.setPageLabel(q ? `Search: ${q}` : 'Search');
    } else if (pathname.startsWith('/watchlist')) api.setPageLabel('My List');
    else if (pathname.startsWith('/download') || pathname === '/app') api.setPageLabel('Download App');
  }, [pathname, search]);

  useEffect(() => {
    api.sendHeartbeat();
    const id = setInterval(() => api.sendHeartbeat(), 30_000);
    const onVis = () => {
      if (document.visibilityState === 'visible') {
        api.sendHeartbeat(true);
      }
    };
    document.addEventListener('visibilitychange', onVis);
    return () => {
      clearInterval(id);
      document.removeEventListener('visibilitychange', onVis);
    };
  }, []);

  return null;
}

export default function App() {
  return (
    <BrowserRouter>
      <ScrollAndHeartbeat />
      <div className="min-h-screen flex flex-col bg-[#060913] text-slate-100 relative overflow-x-hidden" style={{ backgroundImage: 'radial-gradient(ellipse 80% 45% at 50% -10%, rgba(16,185,129,0.11), transparent 70%)' }}>
        <Navbar />
        <main className="flex-1 relative z-10">
          <Suspense fallback={<PageFallback />}>
            <Routes>
              <Route path="/" element={<HomePage />} />
              <Route path="/movies" element={<ExplorePage mode="movies" />} />
              <Route path="/tv" element={<ExplorePage mode="tv" />} />
              <Route path="/anime" element={<ExplorePage mode="anime" />} />
              <Route path="/sports" element={<SportsPage />} />
              <Route path="/live-events" element={<SportsPage />} />
              <Route path="/search" element={<SearchPage />} />
              <Route path="/watchlist" element={<WatchlistPage />} />
              <Route path="/download" element={<DownloadPage />} />
              <Route path="/download.html" element={<DownloadPage />} />
              <Route path="/app" element={<DownloadPage />} />
              <Route path="/movie/:slug" element={<DetailsPage type="movie" />} />
              <Route path="/tv/:slug" element={<DetailsPage type="tv" />} />
              <Route path="/series/:slug" element={<DetailsPage type="tv" />} />
              <Route path="/watch/movie/:slug" element={<WatchPage type="movie" />} />
              <Route path="/watch/tv/:slug" element={<WatchPage type="tv" />} />
              <Route path="/watch/series/:slug" element={<WatchPage type="tv" />} />
              <Route path="*" element={<Navigate to="/" replace />} />
            </Routes>
          </Suspense>
        </main>
        <Footer />
      </div>
    </BrowserRouter>
  );
}
