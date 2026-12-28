// Unified API client with Multi-Layer Caching:
// 1. window.__NXLY_BOOT__ (0ms SSR inlined first paint)
// 2. In-memory RAM Map (instant in-session navigation)
// 3. Persistent localStorage SWR Cache (0ms instant paint across reloads + background refresh)
// 4. In-flight request deduplication + hover prefetching

const _memCache = new Map();
const _inflight = new Map();
const SWR_PREFIX = 'nxly_swr_v2:';

function readSwr(key, maxStaleMs = 1000 * 60 * 60 * 6) {
  if (_memCache.has(key)) return _memCache.get(key);
  try {
    const raw = localStorage.getItem(SWR_PREFIX + key);
    if (!raw) return null;
    const parsed = JSON.parse(raw);
    if (Date.now() - parsed.ts > maxStaleMs) {
      localStorage.removeItem(SWR_PREFIX + key);
      return null;
    }
    _memCache.set(key, parsed);
    return parsed;
  } catch {
    return null;
  }
}

function writeSwr(key, data) {
  const entry = { data, ts: Date.now() };
  _memCache.set(key, entry);
  try {
    const serialized = JSON.stringify(entry);
    if (serialized.length < 350_000) {
      localStorage.setItem(SWR_PREFIX + key, serialized);
    }
  } catch {
    // Quota full: evict oldest nxly_swr_v2 keys
    try {
      const swrKeys = [];
      for (let i = 0; i < localStorage.length; i++) {
        const k = localStorage.key(i);
        if (k && k.startsWith(SWR_PREFIX)) {
          const item = JSON.parse(localStorage.getItem(k) || '{}');
          swrKeys.push({ k, ts: item.ts || 0 });
        }
      }
      swrKeys.sort((a, b) => a.ts - b.ts);
      swrKeys.slice(0, Math.max(4, Math.ceil(swrKeys.length / 2))).forEach((x) => localStorage.removeItem(x.k));
      localStorage.setItem(SWR_PREFIX + key, JSON.stringify(entry));
    } catch {}
  }
}

// Seed cache synchronously from server-inlined window.__NXLY_BOOT__ (0ms initial paint!)
(function hydrateFromBoot() {
  try {
    const boot = typeof window !== 'undefined' ? window.__NXLY_BOOT__ : null;
    if (!boot) return;
    if (Array.isArray(boot.banners) && boot.banners.length) {
      writeSwr('banners', { code: 0, data: { list: boot.banners } });
    }
    if (Array.isArray(boot.home) && boot.home.length) {
      writeSwr('home:1:0', { code: 0, data: { operatingList: boot.home, items: boot.home } });
    }
  } catch {}
})();

async function fetchJson(url, options = {}, { cacheKey = null, ttlMs = 0, persist = false } = {}) {
  const isGet = !options.method || options.method.toUpperCase() === 'GET';
  const key = cacheKey || (isGet ? url : `${url}:${options.body || ''}`);

  if (ttlMs > 0) {
    const existing = persist ? readSwr(key) : _memCache.get(key);
    if (existing && Date.now() - existing.ts < ttlMs) {
      return existing.data;
    }
  }

  if (_inflight.has(key)) {
    return _inflight.get(key);
  }

  const p = (async () => {
    try {
      const res = await fetch(url, {
        headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
        ...options,
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      if (ttlMs > 0 && data) {
        if (persist) writeSwr(key, data);
        else _memCache.set(key, { data, ts: Date.now() });
      }
      return data;
    } finally {
      _inflight.delete(key);
    }
  })();

  _inflight.set(key, p);
  return p;
}

export function getCoverUrl(item) {
  if (!item) return '/default-cover.png';
  const cov = item.cover || item.image || item.poster || item.subject?.cover;
  if (!cov) return '/default-cover.png';
  if (typeof cov === 'string') return cov || '/default-cover.png';
  if (typeof cov === 'object' && cov.url) return cov.url;
  return '/default-cover.png';
}

export function getGenreList(item) {
  const g = item?.genre || item?.subject?.genre;
  if (!g) return [];
  if (Array.isArray(g)) return g.filter(Boolean);
  return String(g)
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean);
}

export function getYear(item) {
  const d = item?.releaseDate || item?.subject?.releaseDate || item?.year || '';
  if (!d) return '';
  return String(d).split('-')[0].slice(0, 4);
}

export function formatBytes(bytes) {
  const n = Number(bytes || 0);
  if (!n) return '';
  if (n >= 1024 * 1024 * 1024) return `${(n / (1024 * 1024 * 1024)).toFixed(2)} GB`;
  return `${Math.round(n / (1024 * 1024))} MB`;
}

export function buildDetailUrl(item) {
  const isTv = Number(item?.subjectType || item?.subject?.subjectType) === 2;
  const sid = item?.subjectId || item?.id || item?.subject?.subjectId || '';
  const dp = item?.detailPath || item?.subject?.detailPath || sid;
  return `/${isTv ? 'tv' : 'movie'}/${encodeURIComponent(dp)}${sid ? `?id=${encodeURIComponent(sid)}` : ''}`;
}

export function buildWatchUrl(item, se = null, ep = null, quality = null) {
  const isTv = Number(item?.subjectType || item?.subject?.subjectType) === 2;
  const sid = item?.subjectId || item?.id || item?.subject?.subjectId || '';
  const dp = item?.detailPath || item?.subject?.detailPath || sid;
  const qs = new URLSearchParams();
  if (sid) qs.set('id', sid);
  if (isTv && se != null) qs.set('se', String(se));
  if (isTv && ep != null) qs.set('ep', String(ep));
  if (quality) qs.set('q', String(quality));
  const qStr = qs.toString();
  return `/watch/${isTv ? 'tv' : 'movie'}/${encodeURIComponent(dp)}${qStr ? `?${qStr}` : ''}`;
}

const _prefetched = new Set();

export function buildDownloadUrl(rawUrl, title = '', resolution = '') {
  if (!rawUrl) return { href: '', filename: 'NXLY Stream Video.mp4' };
  const cleanTitle = String(title || 'NXLY Stream Video')
    .replace(/[—–]/g, '-')
    .replace(/[<>:"/\\|?*\u0000-\u001f]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  const resTag = resolution ? (Number(resolution) >= 2160 ? '4K' : `${resolution}p`) : '';
  const baseName =
    resTag && !cleanTitle.toLowerCase().includes(resTag.toLowerCase())
      ? `${cleanTitle} (${resTag})`
      : cleanTitle;
  const filename = `${baseName || 'NXLY Stream Video'}.mp4`;
  if (rawUrl.includes('/fetch?')) {
    return {
      href: `${rawUrl}&dl=1&nxly_name=${encodeURIComponent(filename)}`,
      filename,
    };
  }
  return { href: rawUrl, filename };
}

export const api = {
  // Synchronous instant cache readers (0ms first frame before background revalidation!)
  getCachedBanners() {
    const c = readSwr('banners');
    return c?.data?.data?.list || [];
  },
  getCachedHome(page = 1, tabId = 0) {
    const c = readSwr(`home:${page}:${tabId}`);
    return c?.data?.data?.operatingList || c?.data?.data?.items || [];
  },
  getCachedSports() {
    const c = readSwr('sports');
    const d = c?.data;
    return d ? { matches: d.matches || d.list || [], liveCount: d.live_count || 0 } : null;
  },
  getCachedDetail(detailPath = '', subjectId = '') {
    const key = `detail:${detailPath}:${subjectId}`;
    return readSwr(key)?.data?.data || null;
  },

  async getBanners(force = false) {
    const res = await fetchJson('/api/banners', {}, { cacheKey: 'banners', ttlMs: force ? 0 : 180_000, persist: true });
    return res?.data?.list || [];
  },

  async getHome(page = 1, tabId = 0, force = false) {
    const res = await fetchJson(
      `/api/home?page=${page}&tabId=${tabId}`,
      {},
      { cacheKey: `home:${page}:${tabId}`, ttlMs: force ? 0 : 180_000, persist: true }
    );
    return res?.data?.operatingList || res?.data?.items || [];
  },

  async filter({ subjectType = 1, page = 1, perPage = 24, genre = 'ALL', year = 'ALL', country = 'ALL', sort = 'RECOMMEND' }) {
    const key = `filter:${subjectType}:${page}:${perPage}:${genre}:${year}:${country}:${sort}`;
    const res = await fetchJson(
      '/api/filter',
      {
        method: 'POST',
        body: JSON.stringify({ subjectType, page, perPage, genre, year, country, sort }),
      },
      { cacheKey: key, ttlMs: 180_000, persist: page === 1 }
    );
    return {
      items: res?.data?.items || [],
      pager: res?.data?.pager || { hasMore: false, page, perPage },
    };
  },

  async search(keyword, page = 1, perPage = 24, subjectType = 0) {
    const qs = new URLSearchParams({
      keyword,
      page: String(page),
      perPage: String(perPage),
      subjectType: String(subjectType),
    });
    const res = await fetchJson(
      `/api/search?${qs.toString()}`,
      {},
      { cacheKey: `search:${keyword.toLowerCase()}:${page}:${perPage}:${subjectType}`, ttlMs: 120_000, persist: page === 1 }
    );
    return {
      items: res?.data?.items || [],
      hasMore: Boolean(res?.data?.pager?.hasMore),
    };
  },

  async getDetail(detailPath = '', subjectId = '') {
    const qs = new URLSearchParams();
    if (detailPath) qs.set('detailPath', detailPath);
    if (subjectId) qs.set('subjectId', subjectId);
    const res = await fetchJson(
      `/api/detail?${qs.toString()}`,
      {},
      { cacheKey: `detail:${detailPath}:${subjectId}`, ttlMs: 300_000, persist: true }
    );
    return res?.data || null;
  },

  async getSeasonInfo(detailPath = '', subjectId = '') {
    const qs = new URLSearchParams();
    if (detailPath) qs.set('detailPath', detailPath);
    if (subjectId) qs.set('subjectId', subjectId);
    const res = await fetchJson(
      `/api/season-info?${qs.toString()}`,
      {},
      { cacheKey: `seasons:${detailPath}:${subjectId}`, ttlMs: 300_000, persist: false }
    );
    return res?.data?.seasons || [];
  },

  async getResources({ subjectId = '', detailPath = '', se = null, ep = null, forceFresh = false }) {
    const qs = new URLSearchParams();
    if (subjectId) qs.set('subjectId', subjectId);
    if (detailPath) qs.set('detailPath', detailPath);
    if (se !== null && se !== undefined) qs.set('se', String(se));
    if (ep !== null && ep !== undefined) qs.set('ep', String(ep));
    if (forceFresh) qs.set('force_fresh', 'true');
    const url = `/api/resource?${qs.toString()}`;
    const cacheKey = `res:${subjectId}:${detailPath}:${se}:${ep}`;
    const res = await fetchJson(
      url,
      {},
      { cacheKey, ttlMs: forceFresh ? 0 : 180_000, persist: false }
    );
    const list = res?.data?.list || [];
    // Never cache empty results — a transient upstream miss shouldn't lock a dub/episode for 3 minutes
    if (list.length === 0) {
      _memCache.delete(cacheKey);
    }
    return [...list].sort((a, b) => (Number(a.resolution) || 0) - (Number(b.resolution) || 0));
  },

  // Hover/touch smart prefetch: warms Detail + Stream Resources before click completes!
  prefetchItem(item) {
    if (!item) return;
    const sid = item.subjectId || item.id || item.subject?.subjectId || '';
    const dp = item.detailPath || item.subject?.detailPath || '';
    const key = `${sid}:${dp}`;
    if (!sid && !dp) return;
    if (_prefetched.has(key)) return;
    _prefetched.add(key);
    const isTv = Number(item.subjectType || item.subject?.subjectType) === 2;
    this.getDetail(dp, sid).catch(() => {});
    this.getResources({ subjectId: sid, detailPath: dp, se: isTv ? 1 : 0, ep: isTv ? 1 : 0 }).catch(() => {});
  },

  async getCaptions({ subjectId = '', detailPath = '', se = 0, ep = 0, resourceId = '' }) {
    const qs = new URLSearchParams();
    if (subjectId) qs.set('subjectId', subjectId);
    if (detailPath) qs.set('detailPath', detailPath);
    qs.set('se', String(se));
    qs.set('ep', String(ep));
    if (resourceId) qs.set('resourceId', resourceId);
    const res = await fetchJson(
      `/api/captions?${qs.toString()}`,
      {},
      { cacheKey: `caps:${subjectId}:${se}:${ep}`, ttlMs: 600_000, persist: false }
    );
    return res?.data?.list || [];
  },

  async getLiveSports(force = false) {
    const res = await fetchJson('/api/sports/live', {}, { cacheKey: 'sports', ttlMs: force ? 0 : 90_000, persist: true });
    return {
      matches: res?.matches || res?.list || [],
      liveCount: res?.live_count || 0,
      upcomingCount: res?.upcoming_count || 0,
    };
  },

  async getAppVersion() {
    const res = await fetchJson('/api/app/version', {}, { cacheKey: 'app_ver', ttlMs: 600_000, persist: true });
    return res?.version || res || null;
  },

  _watchState: { isWatching: false, title: '', detailPath: '' },
  _pageLabel: 'Home',

  getSessionId() {
    try {
      let sid = sessionStorage.getItem('nxly_web_sid');
      if (!sid) {
        sid = `web_${Math.random().toString(36).slice(2, 10)}${Date.now().toString(36).slice(-4)}`;
        sessionStorage.setItem('nxly_web_sid', sid);
      }
      return sid;
    } catch {
      return '';
    }
  },

  setPageLabel(label = '') {
    const clean = String(label || '').trim().slice(0, 100);
    if (this._pageLabel === clean) return;
    this._pageLabel = clean;
    if (!this._watchState.isWatching) {
      this.sendHeartbeat(true);
    }
  },

  setWatching(isWatching, title = '', detailPath = '') {
    const next = {
      isWatching: Boolean(isWatching),
      title: isWatching ? String(title || '').trim() : '',
      detailPath: isWatching ? String(detailPath || '').trim() : '',
    };
    const changed =
      this._watchState.isWatching !== next.isWatching ||
      this._watchState.title !== next.title;
    this._watchState = next;
    if (changed) {
      this.sendHeartbeat(true);
    }
  },

  sendHeartbeat(force = false) {
    try {
      // Do not inflate Online count from idle hidden/minimized background tabs unless actively watching
      if (!force && typeof document !== 'undefined' && document.visibilityState === 'hidden' && !this._watchState.isWatching) {
        return;
      }
      const sid = this.getSessionId() || undefined;
      fetch('/api/heartbeat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          client: 'web',
          session_id: sid,
          is_watching: this._watchState.isWatching ? 1 : 0,
          current_watching: this._watchState.isWatching ? this._watchState.title : '',
          detail_path: this._watchState.isWatching ? this._watchState.detailPath : '',
          page_label: this._pageLabel || '',
        }),
        keepalive: true,
      })
        .then((r) => r.json())
        .then((d) => {
          if (d?.session_id) sessionStorage.setItem('nxly_web_sid', d.session_id);
        })
        .catch(() => {});
    } catch {}
  },
};
