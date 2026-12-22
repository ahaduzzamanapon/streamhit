const API_BASE = 'https://nxly.online';

const appState = {
  deviceInfo: null,
  localState: { watchHistory: [], searchHistory: [], downloads: [] },
  vipInfo: { is_premium: false, referral_code: '------', premium_days_left: 0, total_referrals: 0 },
  adConfig: { enabled: true, sponsor_url: 'https://uplcm.com/4/12189723', duration_clicked: 10, playback_interval_minutes: 25, placements: {} },
  lastAdUnlockTime: 0,
  focusedHubIdx: 0,
  moviesTab: 'home',
  moviesLoaded: false,
  explorePage: 1,
  sportsEvents: [],
  sportsFilter: 'All',
  tvChannels: [],
  tvCategory: 'All',
  currentDetail: null,
  selectedSeason: 1,
  player: {
    hls: null,
    dash: null,
    resources: [],
    currentUrl: '',
    proxyFallbackUrl: '',
    triedProxy: false,
    licenseKey: '',
    title: '',
    detailPath: '',
    subjectId: '',
    seasonNum: 1,
    episodeNum: 1,
    isSeries: false,
    isLive: false,
    captions: [],
    subtitleUrls: [],
    intervalTimer: null
  },
  sponsorCallback: null,
  sponsorTimer: null,
  sponsorUrl: ''
};

document.addEventListener('DOMContentLoaded', async () => {
  // Titlebar controls
  document.getElementById('btnWinMin').onclick = () => window.nxlyDesktop.windowControl('minimize');
  document.getElementById('btnWinMax').onclick = () => window.nxlyDesktop.windowControl('maximize');
  document.getElementById('btnWinClose').onclick = () => window.nxlyDesktop.windowControl('close');

  // Clock
  const updateClock = () => {
    document.getElementById('tbClock').textContent = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  };
  updateClock();
  setInterval(updateClock, 15000);

  appState.deviceInfo = await window.nxlyDesktop.getDeviceInfo();
  appState.localState = await window.nxlyDesktop.getLocalState();

  updateDeviceUI();
  renderDownloads();
  renderRecentSearches();

  window.nxlyDesktop.onDownloadProgress((item) => {
    const idx = appState.localState.downloads.findIndex((d) => d.id === item.id);
    if (idx >= 0) appState.localState.downloads[idx] = item;
    else appState.localState.downloads.unshift(item);
    renderDownloads();
  });

  bindKeys();

  // Hide TV splash smoothly after 750ms
  setTimeout(() => {
    const sp = document.getElementById('tvSplash');
    if (sp) {
      sp.style.opacity = '0';
      setTimeout(() => { sp.style.display = 'none'; }, 280);
    }
  }, 750);

  // Sync light configs in background (do NOT load heavy movie images until user opens Movies!)
  Promise.allSettled([
    syncReferralStatus(false),
    fetchAdConfig(),
    fetchPopupNotice()
  ]);

  sendHeartbeat();
  setInterval(sendHeartbeat, 30000);
  setInterval(() => {
    fetchAdConfig();
    syncReferralStatus(false);
  }, 25000);
});

function bindKeys() {
  const cards = document.querySelectorAll('#hubTilesRow .tv-hub-card');
  cards.forEach((c, idx) => {
    c.addEventListener('mouseenter', () => setHubFocus(idx));
  });

  document.getElementById('searchInput').addEventListener('keydown', (e) => {
    if (e.key === 'Enter') runSearch();
  });

  document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      openSubView('search');
      setTimeout(() => document.getElementById('searchInput').focus(), 50);
      return;
    }

    const playerOpen = document.getElementById('playerOverlay').style.display !== 'none';
    if (playerOpen) {
      const v = document.getElementById('desktopVideo');
      if (e.code === 'Space') { e.preventDefault(); v.paused ? v.play() : v.pause(); }
      else if (e.key === 'ArrowRight') { e.preventDefault(); v.currentTime = Math.min(v.duration || 99999, v.currentTime + 10); }
      else if (e.key === 'ArrowLeft') { e.preventDefault(); v.currentTime = Math.max(0, v.currentTime - 10); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); v.volume = Math.min(1, v.volume + 0.1); }
      else if (e.key === 'ArrowDown') { e.preventDefault(); v.volume = Math.max(0, v.volume - 0.1); }
      else if (e.key.toLowerCase() === 'f') togglePlayerFull();
      else if (e.key.toLowerCase() === 'm') v.muted = !v.muted;
      else if (e.key === 'Escape') closePlayer();
      return;
    }

    if (e.key === 'Escape') {
      if (document.getElementById('pickerModal').style.display !== 'none') return closePicker();
      if (document.getElementById('detailsModal').style.display !== 'none') return closeDetails();
      backToHub();
      return;
    }

    const hubActive = document.getElementById('screen-hub').classList.contains('active');
    if (hubActive && document.activeElement?.tagName !== 'INPUT') {
      if (e.key === 'ArrowRight') {
        e.preventDefault();
        setHubFocus((appState.focusedHubIdx + 1) % 3);
      } else if (e.key === 'ArrowLeft') {
        e.preventDefault();
        setHubFocus((appState.focusedHubIdx + 2) % 3);
      } else if (e.key === 'Enter') {
        e.preventDefault();
        const activeCard = document.querySelectorAll('#hubTilesRow .tv-hub-card')[appState.focusedHubIdx];
        if (activeCard) activeCard.click();
      }
    }
  });
}

function setHubFocus(idx) {
  appState.focusedHubIdx = idx;
  document.querySelectorAll('#hubTilesRow .tv-hub-card').forEach((c, i) => {
    c.classList.toggle('focused', i === idx);
  });
}

function showScreen(id) {
  document.querySelectorAll('.screen').forEach((s) => s.classList.toggle('active', s.id === id));
}

function backToHub() {
  showScreen('screen-hub');
}

function openSubView(name) {
  showScreen(`screen-${name}`);
  if (name === 'downloads') renderDownloads();
  if (name === 'account') syncReferralStatus(false);
}

// ── HELPERS ──────────────────────────────────────────────────────────────────
async function apiFetch(endpoint, options = {}) {
  const url = endpoint.startsWith('http') ? endpoint : `${API_BASE}${endpoint}`;
  const res = await fetch(url, {
    ...options,
    headers: {
      'Accept': 'application/json',
      ...(options.body ? { 'Content-Type': 'application/json' } : {}),
      ...(options.headers || {})
    }
  });
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return await res.json();
}

function esc(s) {
  return String(s || '').replace(/[&<>"']/g, (m) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[m]));
}

function imgUrl(raw) {
  if (!raw) return '../assets/icon.png';
  return typeof raw === 'string' ? raw : (raw.url || '../assets/icon.png');
}

function fmtBytes(b) {
  if (!b || b <= 0) return '';
  const mb = b / (1024 * 1024);
  return mb >= 1024 ? `${(mb / 1024).toFixed(2)} GB` : `${mb.toFixed(1)} MB`;
}

function toast(msg) {
  const wrap = document.getElementById('toastWrap');
  const el = document.createElement('div');
  el.className = 'toast-msg';
  el.textContent = msg;
  wrap.appendChild(el);
  setTimeout(() => el.remove(), 3200);
}

// ── TILE 1: MOVIES & SERIES ──────────────────────────────────────────────────
function openMoviesBrowser() {
  showScreen('screen-movies');
  if (!appState.moviesLoaded) {
    loadMoviesHomeFeed();
  }
}

function switchMoviesTab(tab) {
  appState.moviesTab = tab;
  document.querySelectorAll('#moviesModeTabs .tab-pill').forEach((b) => {
    b.classList.toggle('active', b.dataset.tab === tab);
  });

  const isHome = tab === 'home';
  document.getElementById('moviesHomeFeed').style.display = isHome ? 'block' : 'none';
  document.getElementById('moviesFilterBar').style.display = isHome ? 'none' : 'flex';
  document.getElementById('moviesExploreGrid').style.display = isHome ? 'none' : 'grid';
  document.getElementById('btnLoadMoreMovies').style.display = 'none';

  if (isHome) {
    if (!appState.moviesLoaded) loadMoviesHomeFeed();
  } else {
    loadExploreGrid(true);
  }
}

async function loadMoviesHomeFeed() {
  const box = document.getElementById('moviesHomeFeed');
  box.innerHTML = '<div class="hint-empty">Loading Movies &amp; Series...</div>';
  try {
    const res = await apiFetch('/api/home?page=1&tabId=0');
    const sections = (res?.data?.operatingList || res?.data?.items || []).filter((s) => Array.isArray(s.subjects) && s.subjects.length > 0);
    // Limit initial DOM sections to top 10 for crisp 60fps scrolling
    const sliced = sections.slice(0, 10);
    appState.moviesLoaded = true;

    let historyHtml = '';
    const hist = appState.localState.watchHistory || [];
    if (hist.length) {
      historyHtml = `
        <div class="section-wrap">
          <div class="section-title">🕒 Continue Watching</div>
          <div class="row-scroll">
            ${hist.slice(0, 10).map((h) => `
              <div class="m-card" onclick="openDetails('${esc(h.detailPath)}','${esc(h.subjectId)}')">
                <img src="${esc(h.coverUrl)}" loading="lazy" decoding="async" onerror="this.src='../assets/icon.png'">
                <div class="m-meta">
                  <div class="m-title">${esc(h.title)}</div>
                  <div class="m-sub">${h.isSeries ? `S${h.seasonNum} E${h.episodeNum}` : 'Movie'}</div>
                </div>
              </div>
            `).join('')}
          </div>
        </div>
      `;
    }

    box.innerHTML = historyHtml + sliced.map((sec) => `
      <div class="section-wrap">
        <div class="section-title">${esc(sec.title || 'Featured')}</div>
        <div class="row-scroll">
          ${sec.subjects.slice(0, 16).map(renderMovieCard).join('')}
        </div>
      </div>
    `).join('');
  } catch (e) {
    box.innerHTML = `<div class="hint-empty">Failed to load: ${esc(e.message)}</div>`;
  }
}

async function loadExploreGrid(reset = false) {
  const grid = document.getElementById('moviesExploreGrid');
  const moreBtn = document.getElementById('btnLoadMoreMovies');
  if (reset) {
    appState.explorePage = 1;
    grid.innerHTML = '<div class="hint-empty" style="grid-column:1/-1;">Loading...</div>';
  }
  const typeNum = parseInt(appState.moviesTab, 10) || 1;
  const genre = document.getElementById('filterGenre').value;
  const year = document.getElementById('filterYear').value;
  const sort = document.getElementById('filterSort').value;

  try {
    const res = await apiFetch('/api/filter', {
      method: 'POST',
      body: JSON.stringify({ page: appState.explorePage, pageSize: 24, subjectType: typeNum, genre, sort, year })
    });
    const items = res?.data?.items || [];
    if (reset) grid.innerHTML = '';
    if (!items.length && appState.explorePage === 1) {
      grid.innerHTML = '<div class="hint-empty" style="grid-column:1/-1;">No matching items found.</div>';
      moreBtn.style.display = 'none';
      return;
    }
    grid.insertAdjacentHTML('beforeend', items.map(renderMovieCard).join(''));
    appState.explorePage += 1;
    moreBtn.style.display = items.length >= 18 ? 'inline-block' : 'none';
  } catch (e) {
    if (reset) grid.innerHTML = `<div class="hint-empty" style="grid-column:1/-1;">Error: ${esc(e.message)}</div>`;
  }
}

function renderMovieCard(it) {
  const sid = it.subjectId || it.id || '';
  const dPath = it.detailPath || sid;
  const title = it.title || 'Title';
  const cover = imgUrl(it.cover);
  const year = (it.releaseDate || '').split('-')[0] || 'HD';
  const rate = it.imdbRatingValue || '7.5';
  const label = it.subjectType === 2 ? 'Series' : 'Movie';
  return `
    <div class="m-card" onclick="openDetails('${esc(dPath)}','${esc(sid)}')">
      <img src="${esc(cover)}" loading="lazy" decoding="async" onerror="this.src='../assets/icon.png'">
      <span class="m-rate">★ ${esc(rate)}</span>
      <div class="m-meta">
        <div class="m-title">${esc(title)}</div>
        <div class="m-sub">${esc(year)} • ${label}</div>
      </div>
    </div>
  `;
}

// ── TILE 2: LIVE EVENTS (SPORTS) ─────────────────────────────────────────────
function openLiveEventsScreen() {
  showScreen('screen-events');
  if (!appState.sportsEvents.length) loadLiveSports();
}

function setSportsFilter(f, btnEl) {
  appState.sportsFilter = f;
  document.querySelectorAll('#sportsChips .tab-pill').forEach((b) => b.classList.remove('active'));
  btnEl.classList.add('active');
  renderSportsEvents();
}

async function loadLiveSports(force = false) {
  const grid = document.getElementById('eventsGrid');
  if (force || !appState.sportsEvents.length) {
    grid.innerHTML = '<div class="hint-empty" style="grid-column:1/-1;">Loading live sports matches...</div>';
  }
  try {
    const res = await apiFetch('/api/sports/live');
    const list = Array.isArray(res?.list) ? res.list : [];
    const matches = Array.isArray(res?.matches) ? res.matches : [];
    const out = [];

    list.forEach((ev) => {
      const links = ev.streamLinks || ev.stream_links || [];
      const servers = links.map((l, i) => ({
        label: l.label || `Server ${i + 1}`,
        url: l.url || '',
        licenseKey: l.licenseKey || l.license_key || l.drm_key || ev.drm_key || ev.drmKey || '',
        headers: l.headers || null
      })).filter((s) => s.url);
      if (servers.length) {
        out.push({
          title: ev.title || ev.match_title || 'Live Match',
          league: ev.league || 'International Sports',
          isLive: (ev.match_time || '').toUpperCase().includes('LIVE'),
          matchTime: ev.match_time || 'UPCOMING',
          servers
        });
      }
    });

    matches.forEach((m) => {
      const urls = m.server_urls || [];
      const servers = urls.filter(Boolean).map((u, i) => ({ label: `Server ${i + 1}`, url: u, licenseKey: '', headers: null }));
      if (servers.length) {
        out.push({
          title: m.teams || m.title || 'Live Match',
          league: m.league || m.sport || 'Live Sports',
          isLive: (m.status || '').toLowerCase() === 'live' || (m.status_display || '').toUpperCase() === 'LIVE',
          matchTime: m.status_display || 'LIVE',
          servers
        });
      }
    });

    appState.sportsEvents = out;
    renderSportsEvents();
  } catch (e) {
    grid.innerHTML = `<div class="hint-empty" style="grid-column:1/-1;">Unable to load sports: ${esc(e.message)}</div>`;
  }
}

function renderSportsEvents() {
  const grid = document.getElementById('eventsGrid');
  const f = appState.sportsFilter;
  const list = appState.sportsEvents.filter((ev) => {
    if (f === 'Live Now') return ev.isLive;
    if (f === 'Cricket') return /cricket|ipl|bpl|psl|t20|odi|test|asia/i.test(ev.league + ' ' + ev.title);
    if (f === 'Football') return /football|soccer|epl|laliga|uefa|fc/i.test(ev.league + ' ' + ev.title);
    return true;
  });

  if (!list.length) {
    grid.innerHTML = '<div class="hint-empty" style="grid-column:1/-1;">No live sports matches streaming right now.</div>';
    return;
  }

  appState._visibleEvents = list;
  grid.innerHTML = list.map((ev, idx) => `
    <div class="ev-card" onclick="playSportsIdx(${idx})">
      <div class="ev-top">
        <span class="ev-league">${esc(ev.league)}</span>
        ${ev.isLive ? '<span class="ev-live">LIVE NOW</span>' : `<span class="ev-up">${esc(ev.matchTime)}</span>`}
      </div>
      <div class="ev-title">${esc(ev.title)}</div>
      <div class="ev-foot">
        <span class="ev-srv">${ev.servers.length} Server(s) Available</span>
        <div class="ev-play">▶</div>
      </div>
    </div>
  `).join('');
}

function playSportsIdx(idx) {
  const ev = (appState._visibleEvents || [])[idx];
  if (!ev || !ev.servers.length) return;
  if (ev.servers.length === 1) {
    playLiveWithSponsor(ev.title, ev.servers[0]);
  } else {
    openPicker(`${ev.title} — Select Server`, ev.servers.map((s) => ({
      left: s.label,
      right: '▶ Play',
      onClick: () => playLiveWithSponsor(ev.title, s)
    })));
  }
}

// ── TILE 3: LIVE TV ──────────────────────────────────────────────────────────
function openLiveTvScreen() {
  showScreen('screen-tv');
  if (!appState.tvChannels.length) loadLiveTv();
}

async function loadLiveTv(force = false) {
  const grid = document.getElementById('tvChannelsGrid');
  if (force || !appState.tvChannels.length) {
    grid.innerHTML = '<div class="hint-empty" style="grid-column:1/-1;">Loading Live TV channels...</div>';
  }
  try {
    const res = await apiFetch('/api/tv/channels');
    appState.tvChannels = res?.list || [];
    const cats = ['All', ...new Set(appState.tvChannels.map((c) => c.category).filter(Boolean))].sort((a, b) => a === 'All' ? -1 : a.localeCompare(b));
    document.getElementById('tvCatChips').innerHTML = cats.map((c) => `
      <button class="tab-pill ${c === appState.tvCategory ? 'active' : ''}" onclick="setTvCat('${esc(c)}', this)">${esc(c)}</button>
    `).join('');
    renderTvChannels();
  } catch (e) {
    grid.innerHTML = `<div class="hint-empty" style="grid-column:1/-1;">Failed to load channels: ${esc(e.message)}</div>`;
  }
}

function setTvCat(cat, btnEl) {
  appState.tvCategory = cat;
  document.querySelectorAll('#tvCatChips .tab-pill').forEach((b) => b.classList.remove('active'));
  btnEl.classList.add('active');
  renderTvChannels();
}

function renderTvChannels() {
  const grid = document.getElementById('tvChannelsGrid');
  const q = (document.getElementById('tvFilterInput').value || '').trim().toLowerCase();
  const list = appState.tvChannels.filter((ch) => {
    const cOk = appState.tvCategory === 'All' || (ch.category || '').toLowerCase() === appState.tvCategory.toLowerCase();
    const qOk = !q || (ch.name || '').toLowerCase().includes(q);
    return cOk && qOk;
  });

  if (!list.length) {
    grid.innerHTML = '<div class="hint-empty" style="grid-column:1/-1;">No channels found.</div>';
    return;
  }
  appState._visibleTv = list;
  grid.innerHTML = list.map((ch, idx) => `
    <div class="ch-card" onclick="playTvIdx(${idx})">
      <img src="${esc(ch.logo)}" loading="lazy" decoding="async" onerror="this.src='../assets/icon.png'">
      <div class="ch-name">${esc(ch.name)}</div>
      <div class="ch-cat">${esc(ch.category || 'Live TV')}</div>
    </div>
  `).join('');
}

function playTvIdx(idx) {
  const ch = (appState._visibleTv || [])[idx];
  if (!ch) return;
  const raw = (ch.servers && ch.servers.length) ? ch.servers : (ch.streamLinks || []);
  const servers = raw.map((s, i) => ({
    label: s.label || `Server ${i + 1}`,
    url: s.url || '',
    licenseKey: s.licenseKey || s.license_key || s.drm_key || '',
    headers: s.headers || null
  })).filter((s) => s.url);

  if (!servers.length) return toast('No stream server available.');
  if (servers.length === 1) {
    playLiveWithSponsor(ch.name, servers[0]);
  } else {
    openPicker(`${ch.name} — Select Server`, servers.map((s) => ({
      left: s.label,
      right: '▶ Watch',
      onClick: () => playLiveWithSponsor(ch.name, s)
    })));
  }
}

// ── SEARCH ───────────────────────────────────────────────────────────────────
async function runSearch() {
  const q = document.getElementById('searchInput').value.trim();
  if (!q) return;

  const rec = [q, ...(appState.localState.searchHistory || []).filter((x) => x.toLowerCase() !== q.toLowerCase())].slice(0, 10);
  appState.localState.searchHistory = rec;
  window.nxlyDesktop.saveSearchHistory(rec);
  renderRecentSearches();

  const grid = document.getElementById('searchResultsGrid');
  grid.innerHTML = '<div class="hint-empty" style="grid-column:1/-1;">Searching...</div>';
  try {
    const res = await apiFetch('/api/search', {
      method: 'POST',
      body: JSON.stringify({ keyword: q, page: 1, perPage: 30, subjectType: 0 })
    });
    const items = res?.data?.items || [];
    grid.innerHTML = items.length ? items.map(renderMovieCard).join('') : `<div class="hint-empty" style="grid-column:1/-1;">No results for "${esc(q)}".</div>`;
  } catch (e) {
    grid.innerHTML = `<div class="hint-empty" style="grid-column:1/-1;">Search error: ${esc(e.message)}</div>`;
  }
}

function renderRecentSearches() {
  const box = document.getElementById('recentSearchChips');
  const list = appState.localState.searchHistory || [];
  box.innerHTML = list.map((kw) => `<button class="tab-pill" onclick="document.getElementById('searchInput').value='${esc(kw)}'; runSearch();">🕒 ${esc(kw)}</button>`).join('');
}

// ── DETAILS & STREAM PLAYBACK ────────────────────────────────────────────────
async function openDetails(detailPath, subjectId = '') {
  const modal = document.getElementById('detailsModal');
  const body = document.getElementById('detailsBody');
  modal.style.display = 'flex';
  body.innerHTML = '<div class="hint-empty">Loading details...</div>';

  try {
    const res = await apiFetch(`/api/detail?detailPath=${encodeURIComponent(detailPath)}&subjectId=${encodeURIComponent(subjectId)}`);
    const detail = res?.data;
    if (!detail || !detail.title) {
      body.innerHTML = '<div class="hint-empty">Details unavailable.</div>';
      return;
    }
    appState.currentDetail = detail;
    const seasons = (detail.seasons || []).filter((s) => (s.maxEp || s.episodeCount || s.episodes?.length || 0) > 0);
    appState.selectedSeason = seasons.length ? (seasons[0].se || seasons[0].seasonNumber || 1) : 1;
    renderDetails(detail);
  } catch (e) {
    body.innerHTML = `<div class="hint-empty">Error: ${esc(e.message)}</div>`;
  }
}

function renderDetails(detail) {
  const body = document.getElementById('detailsBody');
  const cover = imgUrl(detail.cover);
  const year = (detail.releaseDate || '').split('-')[0] || '2026';
  const isSeries = detail.subjectType === 2 || (detail.seasons && detail.seasons.length > 0);
  const seasons = detail.seasons || [];
  const dubs = detail.dubs || [];

  let dubsHtml = '';
  if (dubs.length > 1) {
    dubsHtml = `
      <div style="margin:12px 0;">
        <div style="font-size:11px; color:#94A3B8; font-weight:700; margin-bottom:6px;">AUDIO / DUBBING</div>
        <div class="tab-pills">
          ${dubs.map((d) => {
            const lbl = d.lanName || d.name || d.language || 'Audio';
            const act = String(d.subjectId) === String(detail.subjectId);
            return `<button class="tab-pill ${act ? 'active' : ''}" onclick="openDetails('${esc(d.detailPath || detail.detailPath)}','${esc(d.subjectId)}')">${esc(lbl)}</button>`;
          }).join('')}
        </div>
      </div>
    `;
  }

  let seasonsHtml = '';
  if (isSeries && seasons.length) {
    const activeS = seasons.find((s) => (s.se || s.seasonNumber || 1) === appState.selectedSeason) || seasons[0];
    const eps = getEpList(activeS);
    seasonsHtml = `
      <div style="margin-top:18px; border-top:1px solid rgba(255,255,255,0.08); padding-top:14px;">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
          <h4>Episodes</h4>
          <div class="tab-pills">
            ${seasons.map((s) => {
              const n = s.se || s.seasonNumber || 1;
              return `<button class="tab-pill ${n === appState.selectedSeason ? 'active' : ''}" onclick="appState.selectedSeason=${n}; renderDetails(appState.currentDetail);">Season ${n}</button>`;
            }).join('')}
          </div>
        </div>
        <div class="ep-grid">
          ${eps.map((ep) => `
            <div style="display:flex; gap:4px;">
              <button class="ep-btn" style="flex:1;" onclick="playMovieEp(${appState.selectedSeason},${ep})">▶ Ep ${ep}</button>
              <button class="ep-btn" onclick="downloadMovieEp(${appState.selectedSeason},${ep})">📥</button>
            </div>
          `).join('')}
        </div>
      </div>
    `;
  }

  body.innerHTML = `
    <div class="details-flex">
      <img src="${esc(cover)}" onerror="this.src='../assets/icon.png'">
      <div style="flex:1; min-width:260px;">
        <h2 style="font-size:24px; font-weight:900; margin-bottom:8px;">${esc(detail.title)}</h2>
        <div style="display:flex; gap:8px; flex-wrap:wrap; margin-bottom:12px;">
          <span class="tag-gold">★ ${esc(detail.imdbRatingValue || '7.5')}</span>
          <span class="tab-pill">${esc(year)}</span>
          <span class="tab-pill">${esc(detail.countryName || 'Global')}</span>
        </div>
        <p style="font-size:13.5px; color:#CBD5E1; line-height:1.55; margin-bottom:16px;">${esc(detail.description || 'Watch in 1080p Full HD on NXLY Stream Desktop.')}</p>
        ${dubsHtml}
        <div style="display:flex; gap:10px; flex-wrap:wrap;">
          <button class="btn-green" onclick="playMovieEp(${appState.selectedSeason}, 1)">▶ ${isSeries ? `Play S${appState.selectedSeason} E1` : 'Watch Now in HD'}</button>
          <button class="back-btn" onclick="downloadMovieEp(${appState.selectedSeason}, 1)">📥 Download MP4</button>
        </div>
      </div>
    </div>
    ${seasonsHtml}
  `;
}

function getEpList(s) {
  if (!s) return [1];
  if (Array.isArray(s.episodes) && s.episodes.length) return s.episodes.map((e) => e.ep || e.episodeNumber || 1);
  if (s.allEp) {
    const arr = s.allEp.split(',').map((x) => parseInt(x.trim(), 10)).filter((n) => n > 0);
    if (arr.length) return arr;
  }
  return Array.from({ length: s.maxEp || s.episodeCount || 1 }, (_, i) => i + 1);
}

function closeDetails() {
  document.getElementById('detailsModal').style.display = 'none';
}

async function fetchResources(detail, se, ep) {
  const sid = detail.subjectId || '';
  const dPath = detail.detailPath || sid;
  const res = await apiFetch(`/api/resource?subjectId=${encodeURIComponent(sid)}&detailPath=${encodeURIComponent(dPath)}&se=${se}&ep=${ep}&t=${Date.now()}`);
  return (res?.data?.list || []).map((r) => {
    const u = r.url || r.resourceLink || '';
    const p = r.proxyUrl || (u.startsWith('http') ? `${API_BASE}/fetch?source_url=${encodeURIComponent(u)}` : u);
    return { resolution: r.resolution || 720, qualityLabel: r.resolution ? `${r.resolution}p` : (r.quality || 'HD'), size: r.size || 0, url: u, proxyUrl: p };
  }).filter((r) => r.url || r.proxyUrl).sort((a, b) => (b.resolution || 0) - (a.resolution || 0));
}

async function playMovieEp(se = 1, ep = 1) {
  const detail = appState.currentDetail;
  if (!detail) return;
  toast('Loading HD stream...');
  try {
    const resources = await fetchResources(detail, se, ep);
    if (!resources.length) return toast('Stream unavailable right now.');
    const isSeries = detail.subjectType === 2 || (detail.seasons && detail.seasons.length > 0);
    const title = isSeries ? `${detail.title} — S${se}E${ep}` : detail.title;
    const pref = resources.find((r) => r.resolution === 720) || resources[0];

    checkSponsorGate('player_start', title, () => {
      closeDetails();
      saveHistory(detail, se, ep, isSeries);
      launchPlayer({
        title, url: pref.url, proxyFallbackUrl: pref.proxyUrl, resources,
        subjectId: detail.subjectId || '', detailPath: detail.detailPath || '',
        seasonNum: se, episodeNum: ep, isSeries, isLive: false
      });
    });
  } catch (e) {
    toast('Error: ' + e.message);
  }
}

async function downloadMovieEp(se = 1, ep = 1) {
  const detail = appState.currentDetail;
  if (!detail) return;
  toast('Checking download qualities...');
  try {
    const resources = await fetchResources(detail, se, ep);
    if (!resources.length) return toast('No download link available.');
    const isSeries = detail.subjectType === 2 || (detail.seasons && detail.seasons.length > 0);
    const title = isSeries ? `${detail.title} S${se}E${ep}` : detail.title;

    openPicker(`Download: ${title}`, resources.map((r) => ({
      left: `${r.qualityLabel} MP4`,
      right: fmtBytes(r.size) || 'Download',
      onClick: () => {
        checkSponsorGate('download_single', title, () => {
          window.nxlyDesktop.startDownload({
            title, quality: r.qualityLabel, coverUrl: imgUrl(detail.cover),
            subjectId: detail.subjectId || '', detailPath: detail.detailPath || '',
            seasonNum: se, episodeNum: ep, url: r.url || r.proxyUrl, sizeBytes: r.size || 0
          });
          toast(`Downloading ${title}...`);
          openSubView('downloads');
        });
      }
    })));
  } catch (e) {
    toast('Error: ' + e.message);
  }
}

function playLiveWithSponsor(title, srv) {
  checkSponsorGate('livetv', title, () => {
    launchPlayer({
      title, url: srv.url,
      proxyFallbackUrl: `${API_BASE}/fetch?source_url=${encodeURIComponent(srv.url)}`,
      licenseKey: srv.licenseKey || '', headers: srv.headers || null,
      resources: [], isLive: true
    });
  });
}

function saveHistory(detail, se, ep, isSeries) {
  const item = { subjectId: detail.subjectId || '', detailPath: detail.detailPath || '', title: detail.title, coverUrl: imgUrl(detail.cover), seasonNum: se, episodeNum: ep, isSeries, ts: Date.now() };
  appState.localState.watchHistory = [item, ...(appState.localState.watchHistory || []).filter((x) => x.detailPath !== item.detailPath)].slice(0, 25);
  window.nxlyDesktop.saveWatchHistory(appState.localState.watchHistory);
}

// ── PICKER MODAL ─────────────────────────────────────────────────────────────
function openPicker(title, options) {
  document.getElementById('pickerTitle').textContent = title;
  const list = document.getElementById('pickerList');
  list.innerHTML = '';
  options.forEach((opt) => {
    const btn = document.createElement('button');
    btn.className = 'pick-btn';
    btn.innerHTML = `<span>${esc(opt.left)}</span><span style="color:#10B981;">${esc(opt.right)}</span>`;
    btn.onclick = () => { closePicker(); opt.onClick(); };
    list.appendChild(btn);
  });
  document.getElementById('pickerModal').style.display = 'flex';
}
function closePicker() { document.getElementById('pickerModal').style.display = 'none'; }

// ── BUILT-IN PLAYER ──────────────────────────────────────────────────────────
async function launchPlayer(opts) {
  cleanupPlayer();
  appState.player = {
    ...appState.player, hls: null, dash: null,
    resources: opts.resources || [], currentUrl: opts.url, proxyFallbackUrl: opts.proxyFallbackUrl || '',
    triedProxy: false, licenseKey: opts.licenseKey || '', title: opts.title || 'Playing',
    detailPath: opts.detailPath || '', subjectId: opts.subjectId || '',
    seasonNum: opts.seasonNum || 1, episodeNum: opts.episodeNum || 1,
    isSeries: !!opts.isSeries, isLive: !!opts.isLive, captions: [], subtitleUrls: []
  };

  document.getElementById('playerTitle').textContent = appState.player.title;
  document.getElementById('playerTag').textContent = opts.isLive ? '🔴 LIVE' : 'HD STREAM';
  document.getElementById('btnPlayerNextEp').style.display = opts.isSeries ? 'inline-block' : 'none';

  const qSel = document.getElementById('playerQSelect');
  if (appState.player.resources.length > 1) {
    qSel.style.display = 'inline-block';
    qSel.innerHTML = appState.player.resources.map((r, i) => `<option value="${i}" ${r.url === opts.url ? 'selected' : ''}>${esc(r.qualityLabel)}</option>`).join('');
  } else {
    qSel.style.display = 'none';
  }

  document.getElementById('playerSubSelect').style.display = 'none';
  document.getElementById('playerOverlay').style.display = 'flex';
  await window.nxlyDesktop.setStreamHeaders({ url: opts.url, headers: opts.headers || {} });
  attachStream(opts.url, opts.licenseKey);

  if (!opts.isLive && opts.subjectId) loadSubtitles(opts.subjectId, opts.detailPath, opts.seasonNum, opts.episodeNum);
  sendHeartbeat();

  clearInterval(appState.player.intervalTimer);
  appState.player.intervalTimer = setInterval(() => {
    if (document.getElementById('playerOverlay').style.display === 'none') return;
    const pl = appState.adConfig?.placements?.player_interval;
    if (!appState.vipInfo.is_premium && appState.adConfig.enabled && pl?.enabled) {
      const ms = (pl.interval_minutes || appState.adConfig.playback_interval_minutes || 25) * 60000;
      if (Date.now() - appState.lastAdUnlockTime >= ms) {
        const v = document.getElementById('desktopVideo');
        v.pause();
        checkSponsorGate('player_interval', appState.player.title, () => v.play());
      }
    }
  }, 30000);
}

function attachStream(url, licenseKey = '') {
  const v = document.getElementById('desktopVideo');
  const busy = document.getElementById('playerBusy');
  const err = document.getElementById('playerErr');
  busy.style.display = 'flex';
  err.style.display = 'none';

  const low = (url || '').toLowerCase();
  v.onplaying = () => { busy.style.display = 'none'; err.style.display = 'none'; };
  v.onwaiting = () => { busy.style.display = 'flex'; };
  v.onerror = () => onPlayerErr();

  if ((low.includes('.m3u8') || low.includes('/hls/')) && window.Hls?.isSupported()) {
    const hls = new window.Hls({ maxBufferLength: 30, enableWorker: true });
    hls.loadSource(url);
    hls.attachMedia(v);
    hls.on(window.Hls.Events.MANIFEST_PARSED, () => v.play().catch(() => {}));
    hls.on(window.Hls.Events.ERROR, (_e, d) => { if (d.fatal) onPlayerErr(); });
    appState.player.hls = hls;
  } else if ((low.includes('.mpd') || low.includes('/dash/')) && window.dashjs) {
    const dash = window.dashjs.MediaPlayer().create();
    if (licenseKey && licenseKey.includes(':')) {
      const [kidHex, keyHex] = licenseKey.split(':').map((s) => s.trim());
      const toB64Url = (h) => btoa(String.fromCharCode(...h.match(/.{1,2}/g).map((b) => parseInt(b, 16)))).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
      try { dash.setProtectionData({ 'org.w3.clearkey': { clearkeys: { [toB64Url(kidHex)]: toB64Url(keyHex) } } }); } catch (_) {}
    }
    dash.initialize(v, url, true);
    appState.player.dash = dash;
  } else {
    v.src = url;
    v.play().catch(() => {});
  }
}

function onPlayerErr() {
  if (!appState.player.triedProxy && appState.player.proxyFallbackUrl && appState.player.currentUrl !== appState.player.proxyFallbackUrl) {
    appState.player.triedProxy = true;
    attachStream(appState.player.proxyFallbackUrl, appState.player.licenseKey);
    return;
  }
  document.getElementById('playerBusy').style.display = 'none';
  document.getElementById('playerErr').style.display = 'flex';
}

function tryProxyFallback() {
  if (appState.player.proxyFallbackUrl) {
    appState.player.triedProxy = true;
    attachStream(appState.player.proxyFallbackUrl, appState.player.licenseKey);
  }
}

function changePlayerQuality(idx) {
  const r = appState.player.resources[parseInt(idx, 10)];
  if (!r) return;
  const v = document.getElementById('desktopVideo');
  const pos = v.currentTime || 0;
  cleanupPlayer(true);
  appState.player.currentUrl = r.url;
  appState.player.proxyFallbackUrl = r.proxyUrl;
  appState.player.triedProxy = false;
  attachStream(r.url);
  v.addEventListener('loadedmetadata', () => { if (pos > 0) v.currentTime = pos; }, { once: true });
}

async function loadSubtitles(sid, dPath, se, ep) {
  try {
    const res = await apiFetch(`/api/captions?subjectId=${encodeURIComponent(sid)}&detailPath=${encodeURIComponent(dPath)}&se=${se}&ep=${ep}`);
    const list = res?.data?.list || [];
    if (!list.length) return;
    appState.player.captions = list;
    const sel = document.getElementById('playerSubSelect');
    sel.innerHTML = '<option value="-1">Subtitles: Off</option>' + list.map((c, i) => `<option value="${i}">${esc(c.label || c.lang)}</option>`).join('');
    sel.style.display = 'inline-block';
  } catch (_) {}
}

async function changePlayerSubtitle(idxStr) {
  const v = document.getElementById('desktopVideo');
  v.querySelectorAll('track').forEach((t) => t.remove());
  const cap = appState.player.captions[parseInt(idxStr, 10)];
  if (!cap) return;
  try {
    let txt = await (await fetch(cap.url)).text();
    if (!txt.trim().startsWith('WEBVTT')) txt = 'WEBVTT\n\n' + txt.replace(/\r\n/g, '\n').replace(/(\d{2}:\d{2}:\d{2}),(\d{3})/g, '$1.$2');
    const url = URL.createObjectURL(new Blob([txt], { type: 'text/vtt' }));
    appState.player.subtitleUrls.push(url);
    const tr = document.createElement('track');
    tr.kind = 'subtitles'; tr.label = cap.label || 'Sub'; tr.srclang = cap.lang || 'en'; tr.src = url; tr.default = true;
    v.appendChild(tr);
    if (v.textTracks[0]) v.textTracks[0].mode = 'showing';
  } catch (_) {}
}

async function playNextEp() {
  const d = appState.currentDetail;
  if (!d) return;
  const nextEp = appState.player.episodeNum + 1;
  const resources = await fetchResources(d, appState.player.seasonNum, nextEp);
  if (!resources.length) return toast('No next episode found.');
  const pref = resources.find((r) => r.resolution === 720) || resources[0];
  launchPlayer({
    title: `${d.title} — S${appState.player.seasonNum}E${nextEp}`,
    url: pref.url, proxyFallbackUrl: pref.proxyUrl, resources,
    subjectId: d.subjectId || '', detailPath: d.detailPath || '',
    seasonNum: appState.player.seasonNum, episodeNum: nextEp, isSeries: true, isLive: false
  });
}

function togglePlayerFull() {
  const el = document.getElementById('playerOverlay');
  if (!document.fullscreenElement) el.requestFullscreen().catch(() => {});
  else document.exitFullscreen().catch(() => {});
}

function cleanupPlayer(keepTimer = false) {
  const v = document.getElementById('desktopVideo');
  if (appState.player.hls) { try { appState.player.hls.destroy(); } catch (_) {} appState.player.hls = null; }
  if (appState.player.dash) { try { appState.player.dash.reset(); } catch (_) {} appState.player.dash = null; }
  v.pause(); v.removeAttribute('src'); v.querySelectorAll('track').forEach((t) => t.remove()); v.load();
  (appState.player.subtitleUrls || []).forEach((u) => URL.revokeObjectURL(u));
  if (!keepTimer) clearInterval(appState.player.intervalTimer);
}

function closePlayer() {
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  cleanupPlayer(false);
  document.getElementById('playerOverlay').style.display = 'none';
  sendHeartbeat();
}

// ── DOWNLOADS ────────────────────────────────────────────────────────────────
function renderDownloads() {
  const list = appState.localState.downloads || [];
  const active = list.filter((d) => d.status === 'downloading').length;
  const b = document.getElementById('hubDlBadge');
  b.style.display = active > 0 ? 'inline-block' : 'none';
  b.textContent = active;

  if (appState.deviceInfo?.downloadsDir) document.getElementById('dlDirPath').textContent = appState.deviceInfo.downloadsDir;

  const box = document.getElementById('downloadsList');
  if (!list.length) {
    box.innerHTML = '<div class="hint-empty">No downloaded videos yet. Open any Movie or Series to download MP4!</div>';
    return;
  }

  box.innerHTML = list.map((d) => {
    const done = d.status === 'completed';
    const fail = d.status === 'failed';
    const spd = d.speedBps ? `${(d.speedBps / (1024 * 1024)).toFixed(1)} MB/s` : '';
    const sub = done ? `✅ Saved Offline (${d.quality}) • ${fmtBytes(d.totalBytes || d.downloadedBytes)}`
      : fail ? `⚠️ ${esc(d.error || 'Failed')}`
      : `⬇ ${d.progress || 0}% • ${fmtBytes(d.downloadedBytes)} ${spd}`;
    return `
      <div class="dl-row">
        <img src="${esc(d.coverUrl)}" onerror="this.src='../assets/icon.png'">
        <div style="flex:1;">
          <div style="font-size:14px; font-weight:700;">${esc(d.title)}</div>
          <div style="font-size:12px; color:#94A3B8; margin-top:3px;">${sub}</div>
          ${!done && !fail ? `<div class="dl-prog-track"><div class="dl-prog-fill" style="width:${d.progress || 0}%"></div></div>` : ''}
        </div>
        <div style="display:flex; gap:8px;">
          ${done ? `<button class="btn-green" onclick="playOffline('${esc(d.id)}')">▶ Play</button>` : ''}
          ${!done && !fail ? `<button class="back-btn" onclick="window.nxlyDesktop.cancelDownload('${esc(d.id)}')">Cancel</button>`
            : `<button class="back-btn" onclick="deleteOffline('${esc(d.id)}')">Delete</button>`}
        </div>
      </div>
    `;
  }).join('');
}

function playOffline(id) {
  const item = (appState.localState.downloads || []).find((d) => d.id === id);
  if (!item) return;
  launchPlayer({ title: `${item.title} (Offline)`, url: 'file:///' + item.filePath.replace(/\\/g, '/'), isLive: false });
}

async function deleteOffline(id) {
  await window.nxlyDesktop.deleteDownload(id);
  appState.localState.downloads = appState.localState.downloads.filter((d) => d.id !== id);
  renderDownloads();
}

// ── SPONSOR, VIP, NOTICE, HEARTBEAT ──────────────────────────────────────────
async function fetchAdConfig() {
  try { const cfg = await apiFetch('/api/ad/config'); if (cfg) appState.adConfig = cfg; } catch (_) {}
}

async function fetchPopupNotice() {
  try {
    const p = await apiFetch('/api/app/popup');
    if (p && p.enabled && (p.title || p.message)) {
      document.getElementById('noticeTitle').textContent = p.title || '📢 Notice';
      document.getElementById('noticeText').textContent = p.message || '';
      const act = document.getElementById('noticeActBtn');
      if (p.action_url) {
        act.style.display = 'inline-block';
        act.textContent = p.button_text || 'Open';
        act.onclick = () => { window.nxlyDesktop.openExternal(p.action_url); closeNotice(); };
      } else act.style.display = 'none';
      document.getElementById('noticeModal').style.display = 'flex';
    }
  } catch (_) {}
}
function closeNotice() { document.getElementById('noticeModal').style.display = 'none'; }

function checkSponsorGate(placement, title, onProceed) {
  const cfg = appState.adConfig || {};
  const pl = cfg.placements?.[placement];
  if (appState.vipInfo?.is_premium || !cfg.enabled || (pl && pl.enabled === false)) {
    onProceed();
    return;
  }
  if (placement === 'player_start' && appState.lastAdUnlockTime > 0) {
    if (Date.now() - appState.lastAdUnlockTime < (cfg.playback_interval_minutes || 25) * 60000) {
      onProceed();
      return;
    }
  }

  const url = (pl?.url && pl.url.startsWith('http')) ? pl.url : (cfg.sponsor_url || 'https://uplcm.com/4/12189723');
  const sec = parseInt(cfg.duration_clicked || 8, 10);
  appState.sponsorCallback = onProceed;
  appState.sponsorUrl = url;

  document.getElementById('sponsorTitle').textContent = cfg.dialog_title || '👑 VIP Sponsor Center';
  document.getElementById('sponsorMsg').textContent = cfg.dialog_message || 'Support NXLY Stream! Wait a few seconds to unlock HD playback.';
  document.getElementById('sponsorWebWrap').innerHTML = `<webview src="${esc(url)}" allowpopups></webview>`;

  const okBtn = document.getElementById('sponsorOkBtn');
  const pill = document.getElementById('sponsorTimer');
  okBtn.disabled = true;

  let left = sec;
  pill.textContent = `Wait ${left}s...`;
  clearInterval(appState.sponsorTimer);
  appState.sponsorTimer = setInterval(() => {
    left -= 1;
    if (left <= 0) {
      clearInterval(appState.sponsorTimer);
      pill.textContent = '✅ Ready!';
      okBtn.disabled = false;
    } else pill.textContent = `Wait ${left}s...`;
  }, 1000);

  document.getElementById('sponsorModal').style.display = 'flex';
  logAd('impression', title);
}

function openSponsorExternal() {
  if (!appState.sponsorUrl) return;
  window.nxlyDesktop.openExternal(appState.sponsorUrl);
  logAd('click', 'sponsor_browser');
  clearInterval(appState.sponsorTimer);
  document.getElementById('sponsorTimer').textContent = '✅ Unlocked!';
  document.getElementById('sponsorOkBtn').disabled = false;
}

function finishSponsorUnlock() {
  clearInterval(appState.sponsorTimer);
  document.getElementById('sponsorModal').style.display = 'none';
  document.getElementById('sponsorWebWrap').innerHTML = '';
  appState.lastAdUnlockTime = Date.now();
  logAd('click', 'ad_timeout_unlocked');
  const cb = appState.sponsorCallback;
  appState.sponsorCallback = null;
  if (cb) cb();
}

function cancelSponsor() {
  clearInterval(appState.sponsorTimer);
  document.getElementById('sponsorModal').style.display = 'none';
  document.getElementById('sponsorWebWrap').innerHTML = '';
  appState.sponsorCallback = null;
  logAd('cancel', 'sponsor_cancelled');
}

function logAd(ev, title) {
  const d = appState.deviceInfo || {};
  apiFetch('/api/ad/event', {
    method: 'POST',
    body: JSON.stringify({ event: ev, device_id: d.deviceId || '', device_model: d.deviceModel || 'Windows PC', video_title: title || 'PC' })
  }).catch(() => {});
}

async function syncReferralStatus(feedback = false) {
  if (!appState.deviceInfo?.deviceId) return;
  try {
    const res = await apiFetch('/api/referral/sync', {
      method: 'POST',
      body: JSON.stringify({ device_id: appState.deviceInfo.deviceId, device_model: appState.deviceInfo.deviceModel })
    });
    if (res && res.code === 0) {
      appState.vipInfo = res;
      updateVipUI();
      if (feedback) toast(res.is_premium ? `👑 VIP Active (${res.premium_days_left} days left)!` : 'Synced with NXLY Server.');
    }
  } catch (_) {}
}

async function claimReferral() {
  const code = (document.getElementById('claimInput').value || '').trim().toUpperCase();
  const msg = document.getElementById('claimMsg');
  if (code.length < 4) { msg.style.color = '#FCA5A5'; msg.textContent = 'Enter a valid code.'; return; }
  try {
    const res = await apiFetch('/api/referral/claim', {
      method: 'POST',
      body: JSON.stringify({ device_id: appState.deviceInfo.deviceId, referral_code: code, device_model: appState.deviceInfo.deviceModel })
    });
    if (res.code === 0) {
      msg.style.color = '#6EE7B7'; msg.textContent = res.message || 'VIP Activated!';
      await syncReferralStatus(false);
    } else {
      msg.style.color = '#FCA5A5'; msg.textContent = res.error || 'Invalid code.';
    }
  } catch (e) { msg.style.color = '#FCA5A5'; msg.textContent = e.message; }
}

function copyReferralCode() {
  const c = appState.vipInfo?.referral_code || '';
  if (c && c !== '------') { navigator.clipboard.writeText(c); toast(`Copied ${c}`); }
}

function updateVipUI() {
  const v = appState.vipInfo || {};
  const prem = !!v.is_premium;
  const code = v.referral_code || '------';

  document.getElementById('accMyCode').textContent = code;
  document.getElementById('accRefCount').textContent = v.total_referrals || 0;

  const tb = document.getElementById('tbVipBadge');
  const hubVip = document.getElementById('hubVipChip');
  const accB = document.getElementById('accVipBadge');
  const accT = document.getElementById('accVipTitle');

  if (prem) {
    tb.classList.add('vip');
    tb.textContent = `👑 VIP (${v.premium_days_left}d)`;
    hubVip.textContent = `👑 VIP (${v.premium_days_left}d Left)`;
    accB.textContent = `👑 VIP ACTIVE (${v.premium_days_left} DAYS)`;
    accT.textContent = 'Ad-Free VIP Active';
  } else {
    tb.classList.remove('vip');
    tb.textContent = code !== '------' ? `CODE: ${code}` : 'VIP INACTIVE';
    hubVip.textContent = '👑 Free VIP';
    accB.textContent = 'FREE PLAN';
    accT.textContent = 'Unlock 3-Day Ad-Free VIP';
  }
}

function updateDeviceUI() {
  const d = appState.deviceInfo;
  if (!d) return;
  document.getElementById('devModelTxt').textContent = d.deviceModel;
  document.getElementById('devOsTxt').textContent = d.osVersion;
  document.getElementById('devVerTxt').textContent = d.appVersion;
  document.getElementById('devIdTxt').textContent = d.deviceId;
}

function sendHeartbeat() {
  const d = appState.deviceInfo;
  if (!d) return;
  const playing = document.getElementById('playerOverlay').style.display !== 'none';
  apiFetch('/api/app/heartbeat', {
    method: 'POST',
    body: JSON.stringify({
      device_id: d.deviceId, device_model: d.deviceModel, os_version: d.osVersion, app_version: d.appVersion,
      current_watching: playing ? appState.player.title : '',
      detail_path: playing ? appState.player.detailPath : '',
      is_watching: playing ? '1' : '0'
    })
  }).catch(() => {});
}
