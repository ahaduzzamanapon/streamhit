const WATCHLIST_KEY = 'nxly_watchlist_v2';
const HISTORY_KEY = 'nxly_history_v2';
const QUALITY_KEY = 'nxly_preferred_quality';
const SEARCH_KEY = 'nxly_recent_searches';

function readJson(key, fallback) {
  try {
    const raw = localStorage.getItem(key);
    return raw ? JSON.parse(raw) : fallback;
  } catch {
    return fallback;
  }
}

export const storage = {
  getWatchlist() {
    return readJson(WATCHLIST_KEY, []);
  },
  isInWatchlist(subjectId) {
    return this.getWatchlist().some((x) => String(x.subjectId) === String(subjectId));
  },
  toggleWatchlist(item) {
    const list = this.getWatchlist();
    const sid = String(item.subjectId || item.id || '');
    const exists = list.some((x) => String(x.subjectId) === sid);
    const next = exists
      ? list.filter((x) => String(x.subjectId) !== sid)
      : [
          {
            subjectId: sid,
            detailPath: item.detailPath || sid,
            title: item.title || '',
            cover: item.cover || item.image || '',
            subjectType: item.subjectType || 1,
            imdbRatingValue: item.imdbRatingValue || '7.5',
            releaseDate: item.releaseDate || '',
            addedAt: Date.now(),
          },
          ...list,
        ].slice(0, 60);
    localStorage.setItem(WATCHLIST_KEY, JSON.stringify(next));
    return !exists;
  },

  getHistory() {
    return readJson(HISTORY_KEY, []);
  },
  saveProgress({ subjectId, detailPath, title, cover, subjectType, se = 0, ep = 0, currentTime = 0, duration = 0 }) {
    if (!subjectId || currentTime < 5) return;
    const list = this.getHistory().filter((x) => String(x.subjectId) !== String(subjectId));
    const entry = {
      subjectId: String(subjectId),
      detailPath: detailPath || String(subjectId),
      title: title || '',
      cover: cover || '',
      subjectType: Number(subjectType) || 1,
      se: Number(se) || 0,
      ep: Number(ep) || 0,
      currentTime: Math.floor(currentTime),
      duration: Math.floor(duration || 0),
      updatedAt: Date.now(),
    };
    localStorage.setItem(HISTORY_KEY, JSON.stringify([entry, ...list].slice(0, 30)));
  },
  getProgress(subjectId, se = 0, ep = 0) {
    const item = this.getHistory().find((x) => String(x.subjectId) === String(subjectId));
    if (!item) return 0;
    if (item.subjectType === 2 && (item.se !== se || item.ep !== ep)) return 0;
    return item.currentTime || 0;
  },
  removeHistory(subjectId) {
    const next = this.getHistory().filter((x) => String(x.subjectId) !== String(subjectId));
    localStorage.setItem(HISTORY_KEY, JSON.stringify(next));
  },

  getPreferredQuality() {
    const v = parseInt(localStorage.getItem(QUALITY_KEY) || '0', 10);
    return Number.isFinite(v) ? v : 0;
  },
  setPreferredQuality(q) {
    localStorage.setItem(QUALITY_KEY, String(q));
  },

  getRecentSearches() {
    return readJson(SEARCH_KEY, []);
  },
  addRecentSearch(q) {
    const clean = String(q || '').trim();
    if (clean.length < 2) return;
    const next = [clean, ...this.getRecentSearches().filter((x) => x.toLowerCase() !== clean.toLowerCase())].slice(0, 8);
    localStorage.setItem(SEARCH_KEY, JSON.stringify(next));
  },
  clearRecentSearches() {
    localStorage.removeItem(SEARCH_KEY);
  },
};

