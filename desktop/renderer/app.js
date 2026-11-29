const API_BASE = 'https://nxly.online';

const appState = {
  deviceInfo: null,
  localState: { watchHistory: [], searchHistory: [], downloads: [] },
  vipInfo: { is_premium: false, referral_code: '------', premium_days_left: 0, total_referrals: 0, has_claimed: false },
  adConfig: { enabled: true, sponsor_url: 'https://uplcm.com/4/12189723', duration_clicked: 10, duration_no_click: 25, playback_interval_minutes: 25, placements: {} },
  lastAdUnlockTime: 0,
  heroItems: [],
  heroIndex: 0,
  heroTimer: null,
  explorePage: 1,
  exploreType: 0,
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
    title: '',
    detailPath: '',
    subjectId: '',
    seasonNum: 1,
    episodeNum: 1,
    isSeries: false,
    isLive: false,
    subtitleBlobUrls: [],
    intervalTimer: null
  },
  sponsorPendingCallback: null,
  sponsorCountdownTimer: null
};

// ── INIT & BOOT ──────────────────────────────────────────────────────────────
document.addEventListener('DOMContentLoaded', async () => {
  bindWindowControls();
  bindNavigation();
  bindShortcuts();

  appState.deviceInfo = await window.nxlyDesktop.getDeviceInfo();
  appState.localState = await window.nxlyDesktop.getLocalState();

  updateDeviceTelemetryUI();
  renderDownloadsList();
  renderRecentSearches();
  renderContinueWatching();

  window.nxlyDesktop.onDownloadProgress((item) => {
    const idx = appState.localState.downloads.findIndex((d) => d.id === item.id);
    if (idx >= 0) appState.localState.downloads[idx] = item;
    else appState.localState.downloads.unshift(item);
    renderDownloadsList();
  });

  // Load core feeds & sync admin configs
  await Promise.allSettled([
    loadHomeFeed(),
    syncReferralStatus(false),
    fetchAdConfig(),
    fetchPopupNotice()
  ]);

  sendHeartbeat();
  setInterval(sendHeartbeat, 30000);
  setInterval(() => {
    fetchAdConfig();
    syncReferralStatus(false);
  }, 20000);
});

function bindWindowControls() {
  document.getElementById('btnWinMin').onclick = () => window.nxlyDesktop.windowControl('minimize');
  document.getElementById('btnWinMax').onclick = () => window.nxlyDesktop.windowControl('maximize');
  document.getElementById('btnWinClose').onclick = () => window.nxlyDesktop.windowControl('close');

  const maxBtn = document.getElementById('btnWinMax');
  window.nxlyDesktop.onWindowMaximizedChanged((isMax) => {
    maxBtn.innerHTML = isMax ? '&#x2750;' : '&#x25A1;';
  });
}

function bindNavigation() {
  document.querySelectorAll('.nav-item').forEach((btn) => {
    btn.addEventListener('click', () => {
      switchView(btn.dataset.view);
    });
  });

  // Explore type pills
  document.querySelectorAll('#exploreTypePills .pill').forEach((pill) => {
    pill.addEventListener('click', () => {
      document.querySelectorAll('#exploreTypePills .pill').forEach((p) => p.classList.remove('active'));
      pill.classList.add('active');
      appState.exploreType = parseInt(pill.dataset.type || '0', 10);
      loadExploreFeed(true);
    });
  });

  // Sports filter chips
  document.querySelectorAll('#sportsFilterChips .chip').forEach((chip) => {
    chip.addEventListener('click', () => {
      document.querySelectorAll('#sportsFilterChips .chip').forEach((c) => c.classList.remove('active'));
      chip.classList.add('active');
      appState.sportsFilter = chip.dataset.filter;
      renderSportsGrid();
    });
  });

  // Global search bar in titlebar
  const globalSearch = document.getElementById('globalSearchInput');
  globalSearch.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      const q = globalSearch.value.trim();
      if (q) {
        document.getElementById('searchPageInput').value = q;
        switchView('search');
        executeSearch();
      }
    }
  });

  const pageSearch = document.getElementById('searchPageInput');
  pageSearch.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') executeSearch();
  });

  const tvSearch = document.getElementById('tvSearchInput');
  tvSearch.addEventListener('input', () => renderTvGrid());
}

function bindShortcuts() {
  document.addEventListener('keydown', (e) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'k') {
      e.preventDefault();
      document.getElementById('globalSearchInput').focus();
      return;
    }

    const playerOpen = document.getElementById('playerOverlay').style.display !== 'none';
    if (!playerOpen) {
      if (e.key === 'Escape') {
        closeDetailsModal();
        closeServerModal();
        closeQualityModal();
      }
      return;
    }

    const video = document.getElementById('desktopVideo');
    if (e.code === 'Space') {
      e.preventDefault();
      if (video.paused) video.play();
      else video.pause();
    } else if (e.key === 'ArrowRight') {
      e.preventDefault();
      video.currentTime = Math.min(video.duration || 99999, video.currentTime + 10);
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      video.currentTime = Math.max(0, video.currentTime - 10);
    } else if (e.key === 'ArrowUp') {
      e.preventDefault();
      video.volume = Math.min(1, video.volume + 0.1);
    } else if (e.key === 'ArrowDown') {
      e.preventDefault();
      video.volume = Math.max(0, video.volume - 0.1);
    } else if (e.key.toLowerCase() === 'm') {
      video.muted = !video.muted;
    } else if (e.key.toLowerCase() === 'f') {
      togglePlayerFullscreen();
    } else if (e.key === 'Escape') {
      closePlayer();
    }
  });
}

function switchView(viewName) {
  document.querySelectorAll('.nav-item').forEach((n) => {
    n.classList.toggle('active', n.dataset.view === viewName);
  });
  document.querySelectorAll('.view').forEach((v) => {
    v.classList.toggle('active', v.id === `view-${viewName}`);
  });
  document.getElementById('mainScrollArea').scrollTop = 0;

  if (viewName === 'explore' && document.getElementById('exploreGrid').children.length === 0) {
    loadExploreFeed(true);
  } else if (viewName === 'sports' && appState.sportsEvents.length === 0) {
    loadLiveSports();
  } else if (viewName === 'tv' && appState.tvChannels.length === 0) {
    loadLiveTv();
  } else if (viewName === 'downloads') {
    renderDownloadsList();
  } else if (viewName === 'account') {
    syncReferralStatus(false);
  }
}

// ── API HELPERS ──────────────────────────────────────────────────────────────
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

function showToast(msg) {
  const container = document.getElementById('toastContainer');
  const el = document.createElement('div');
  el.className = 'toast';
  el.textContent = msg;
  container.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

function esc(str) {
  return String(str || '').replace(/[&<>"']/g, (m) => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[m]));
}

function extractImageUrl(raw) {
  if (!raw) return '';
  if (typeof raw === 'string') return raw;
  return raw.url || '';
}

function formatBytes(bytes) {
  if (!bytes || bytes <= 0) return '';
  const mb = bytes / (1024 * 1024);
  return mb >= 1024 ? `${(mb / 1024).toFixed(2)} GB` : `${mb.toFixed(1)} MB`;
}

// ── HOME FEED & HERO BANNERS ─────────────────────────────────────────────────
async function loadHomeFeed() {
  try {
    const [bannersRes, homeRes] = await Promise.allSettled([
      apiFetch('/api/banners'),
      apiFetch('/api/home?page=1&tabId=0')
    ]);

    let banners = [];
    if (bannersRes.status === 'fulfilled') {
      banners = bannersRes.value?.data?.list || [];
    }

    const sections = homeRes.status === 'fulfilled'
      ? (homeRes.value?.data?.operatingList || homeRes.value?.data?.items || [])
      : [];

    if (!banners.length) {
      const bSec = sections.find((s) => s.type === 'BANNER' && s.banner?.items?.length);
      if (bSec) banners = bSec.banner.items;
    }

    appState.heroItems = banners.slice(0, 8);
    renderHeroSlider();

    const container = document.getElementById('homeFeedContainer');
    const subjectSections = sections.filter((s) => Array.isArray(s.subjects) && s.subjects.length > 0);
    if (!subjectSections.length) {
      container.innerHTML = '<div class="empty-hint">No home feed items available right now.</div>';
      return;
    }

    container.innerHTML = subjectSections.map((sec) => `
      <div class="section-block">
        <div class="section-head">
          <h3>${esc(sec.title || 'Trending Now')}</h3>
        </div>
        <div class="carousel-row">
          ${sec.subjects.map(renderMediaCard).join('')}
        </div>
      </div>
    `).join('');
  } catch (e) {
    document.getElementById('homeFeedContainer').innerHTML = `<div class="empty-hint">Failed to load home feed: ${esc(e.message)}</div>`;
  }
}

function renderHeroSlider() {
  const slider = document.getElementById('heroSlider');
  const items = appState.heroItems;
  if (!items.length) {
    slider.style.display = 'none';
    return;
  }
  slider.style.display = 'block';
  const item = items[appState.heroIndex % items.length];
  const img = extractImageUrl(item.image) || extractImageUrl(item.subject?.cover);
  const dPath = item.detailPath || item.subject?.detailPath || item.subjectId || item.id || '';
  const sId = item.subjectId || item.id || item.subject?.subjectId || '';
  const title = item.title || item.subject?.title || 'Featured';
  const desc = item.content || item.subject?.description || 'Watch in Full HD with Bangla & Hindi Dubbing on NXLY Stream PC.';

  slider.innerHTML = `
    <div class="hero-slide">
      <img src="${esc(img)}" alt="${esc(title)}" onerror="this.style.opacity=0.2">
      <div class="hero-gradient"></div>
      <div class="hero-content">
        <span class="hero-tag">🔥 FEATURED ON NXLY STREAM</span>
        <h2>${esc(title)}</h2>
        <p>${esc(desc)}</p>
        <div style="display:flex; gap:10px;">
          <button class="btn-primary" onclick="openDetails('${esc(dPath)}', '${esc(sId)}')">▶ Watch / Details</button>
        </div>
      </div>
      <button class="hero-nav-btn prev" onclick="stepHero(-1)">‹</button>
      <button class="hero-nav-btn next" onclick="stepHero(1)">›</button>
      <div class="hero-dots">
        ${items.map((_, idx) => `<div class="hero-dot ${idx === appState.heroIndex ? 'active' : ''}" onclick="setHero(${idx})"></div>`).join('')}
      </div>
    </div>
  `;

  clearInterval(appState.heroTimer);
  appState.heroTimer = setInterval(() => stepHero(1), 6500);
}

function stepHero(delta) {
  if (!appState.heroItems.length) return;
  appState.heroIndex = (appState.heroIndex + delta + appState.heroItems.length) % appState.heroItems.length;
  renderHeroSlider();
}

function setHero(idx) {
  appState.heroIndex = idx;
  renderHeroSlider();
}

function renderMediaCard(item) {
  const sid = item.subjectId || item.id || '';
  const dPath = item.detailPath || sid;
  const title = item.title || 'Untitled';
  const cover = extractImageUrl(item.cover);
  const rating = item.imdbRatingValue || '7.5';
  const year = (item.releaseDate || '').split('-')[0] || 'HD';
  const typeLabel = item.subjectType === 2 ? 'Series' : 'Movie';

  return `
    <div class="media-card" onclick="openDetails('${esc(dPath)}', '${esc(sid)}')">
      <img class="media-thumb" src="${esc(cover)}" loading="lazy" alt="${esc(title)}" onerror="this.src='../assets/icon.png'">
      <span class="rating-badge">★ ${esc(rating)}</span>
      <div class="media-meta">
        <div class="media-title">${esc(title)}</div>
        <div class="media-sub">${esc(year)} • ${typeLabel}</div>
      </div>
    </div>
  `;
}

function renderContinueWatching() {
  const wrap = document.getElementById('continueWatchingContainer');
  const list = appState.localState.watchHistory || [];
  if (!list.length) {
    wrap.innerHTML = '';
    return;
  }
  wrap.innerHTML = `
    <div class="section-block">
      <div class="section-head">
        <h3>🕒 Continue Watching</h3>
      </div>
      <div class="carousel-row">
        ${list.slice(0, 12).map((h) => `
          <div class="media-card" onclick="openDetails('${esc(h.detailPath)}', '${esc(h.subjectId)}')">
            <img class="media-thumb" src="${esc(h.coverUrl)}" loading="lazy" onerror="this.src='../assets/icon.png'">
            <div class="media-meta">
              <div class="media-title">${esc(h.title)}</div>
              <div class="media-sub">${h.isSeries ? `S${h.seasonNum} E${h.episodeNum}` : 'Movie'}</div>
            </div>
          </div>
        `).join('')}
      </div>
    </div>
  `;
}

// ── EXPLORE FILTER ───────────────────────────────────────────────────────────
async function loadExploreFeed(reset = false) {
  const grid = document.getElementById('exploreGrid');
  const moreBtn = document.getElementById('btnExploreMore');
  if (reset) {
    appState.explorePage = 1;
    grid.innerHTML = '<div class="loading-box" style="grid-column:1/-1;">Loading catalog...</div>';
  }

  const genre = document.getElementById('filterGenre').value;
  const year = document.getElementById('filterYear').value;
  const sort = document.getElementById('filterSort').value;

  try {
    const res = await apiFetch('/api/filter', {
      method: 'POST',
      body: JSON.stringify({
        page: appState.explorePage,
        pageSize: 24,
        subjectType: appState.exploreType,
        genre,
        sort,
        year
      })
    });
    const items = res?.data?.items || [];
    if (reset) grid.innerHTML = '';
    if (!items.length && appState.explorePage === 1) {
      grid.innerHTML = '<div class="empty-hint" style="grid-column:1/-1;">No matching titles found.</div>';
      moreBtn.style.display = 'none';
      return;
    }
    grid.insertAdjacentHTML('beforeend', items.map(renderMediaCard).join(''));
    appState.explorePage += 1;
    moreBtn.style.display = items.length >= 18 ? 'inline-block' : 'none';
  } catch (e) {
    if (reset) grid.innerHTML = `<div class="empty-hint" style="grid-column:1/-1;">Error loading explore: ${esc(e.message)}</div>`;
  }
}

// ── LIVE SPORTS ──────────────────────────────────────────────────────────────
async function loadLiveSports(force = false) {
  const grid = document.getElementById('sportsGrid');
  if (force || !appState.sportsEvents.length) {
    grid.innerHTML = '<div class="loading-box" style="grid-column:1/-1;">Fetching live sports matches...</div>';
  }
  try {
    const res = await apiFetch('/api/sports/live');
    // Combine standard list and WorldSports matches cleanly
    const rawList = Array.isArray(res?.list) ? res.list : [];
    const rawMatches = Array.isArray(res?.matches) ? res.matches : [];

    const normalized = [];
    rawList.forEach((ev) => {
      const links = Array.isArray(ev.streamLinks) ? ev.streamLinks : (Array.isArray(ev.stream_links) ? ev.stream_links : []);
      const servers = links.map((l, idx) => ({
        label: l.label || `Server ${idx + 1}`,
        url: l.url || '',
        licenseKey: l.licenseKey || l.license_key || l.drm_key || ev.drm_key || ev.drmKey || '',
        headers: l.headers || null
      })).filter((s) => s.url);
      if (servers.length) {
        normalized.push({
          title: ev.title || ev.match_title || 'Live Match',
          league: ev.league || 'Sports',
          isLive: (ev.match_time || '').toUpperCase().includes('LIVE'),
          matchTime: ev.match_time || 'LIVE',
          team1Name: ev.team1Name || ev.team1_name || '',
          team2Name: ev.team2Name || ev.team2_name || '',
          team1Logo: ev.team1Logo || ev.team1_logo || '',
          team2Logo: ev.team2Logo || ev.team2_logo || '',
          cover: ev.coverImage || ev.cover_image || ev.thumbnail || ev.logo || '',
          servers
        });
      }
    });

    rawMatches.forEach((m) => {
      const urls = Array.isArray(m.server_urls) ? m.server_urls : [];
      const servers = urls.filter(Boolean).map((u, idx) => ({
        label: `Server ${idx + 1}`,
        url: u,
        licenseKey: '',
        headers: null
      }));
      if (servers.length) {
        normalized.push({
          title: m.teams || m.title || 'Live Match',
          league: m.league || m.sport || 'Live Sports',
          isLive: (m.status || '').toLowerCase() === 'live' || (m.status_display || '').toUpperCase() === 'LIVE',
          matchTime: m.status_display || 'LIVE',
          team1Name: '',
          team2Name: '',
          team1Logo: '',
          team2Logo: '',
          cover: m.thumbnail || '',
          servers
        });
      }
    });

    appState.sportsEvents = normalized;
    renderSportsGrid();
  } catch (e) {
    grid.innerHTML = `<div class="empty-hint" style="grid-column:1/-1;">Unable to load live sports: ${esc(e.message)}</div>`;
  }
}

function renderSportsGrid() {
  const grid = document.getElementById('sportsGrid');
  const f = appState.sportsFilter;
  const filtered = appState.sportsEvents.filter((ev) => {
    if (f === 'Live Now') return ev.isLive;
    if (f === 'Upcoming') return !ev.isLive;
    if (f === 'Cricket') return /cricket|ipl|bpl|psl|t20|odi|test|asia cup/i.test(ev.league + ' ' + ev.title);
    if (f === 'Football') return /football|soccer|epl|laliga|champions|uefa|fc/i.test(ev.league + ' ' + ev.title);
    return true;
  });

  if (!filtered.length) {
    grid.innerHTML = '<div class="empty-hint" style="grid-column:1/-1;">No matches found in this category right now.</div>';
    return;
  }

  grid.innerHTML = filtered.map((ev, idx) => {
    const hasTeams = ev.team1Name && ev.team2Name;
    return `
      <div class="sport-card" onclick="openSportsMatch(${idx})">
        <div class="sport-top">
          <span class="sport-league">${esc(ev.league)}</span>
          <span class="sport-live-pill">${ev.isLive ? '🔴 LIVE NOW' : esc(ev.matchTime)}</span>
        </div>
        ${hasTeams ? `
          <div class="sport-teams">
            <div class="team-col">
              ${ev.team1Logo ? `<img src="${esc(ev.team1Logo)}" onerror="this.style.display='none'">` : ''}
              <span>${esc(ev.team1Name)}</span>
            </div>
            <div class="vs-badge">VS</div>
            <div class="team-col">
              ${ev.team2Logo ? `<img src="${esc(ev.team2Logo)}" onerror="this.style.display='none'">` : ''}
              <span>${esc(ev.team2Name)}</span>
            </div>
          </div>
        ` : `
          <div style="font-size:15px; font-weight:800; margin:10px 0;">${esc(ev.title)}</div>
        `}
        <div style="display:flex; justify-content:space-between; align-items:center; margin-top:10px; font-size:12px; color:var(--accent-cyan); font-weight:700;">
          <span>${ev.servers.length} Server(s) Available</span>
          <span>▶ Watch Live</span>
        </div>
      </div>
    `;
  }).join('');
  appState._filteredSports = filtered;
}

function openSportsMatch(idx) {
  const ev = (appState._filteredSports || [])[idx];
  if (!ev || !ev.servers.length) return;

  if (ev.servers.length === 1) {
    startLiveStreamWithSponsorCheck(ev.title, ev.servers[0], 'livetv');
    return;
  }
  openServerPicker(ev.title, ev.servers, (srv) => {
    startLiveStreamWithSponsorCheck(ev.title, srv, 'livetv');
  });
}

// ── LIVE TV ──────────────────────────────────────────────────────────────────
async function loadLiveTv(force = false) {
  const grid = document.getElementById('tvGrid');
  if (force || !appState.tvChannels.length) {
    grid.innerHTML = '<div class="loading-box" style="grid-column:1/-1;">Loading Live TV channels...</div>';
  }
  try {
    const res = await apiFetch('/api/tv/channels');
    appState.tvChannels = res?.list || [];

    const cats = ['All', ...new Set(appState.tvChannels.map((c) => c.category).filter(Boolean))].sort((a, b) => a === 'All' ? -1 : a.localeCompare(b));
    const chipsWrap = document.getElementById('tvCategoryChips');
    chipsWrap.innerHTML = cats.map((c) => `
      <button class="chip ${c === appState.tvCategory ? 'active' : ''}" onclick="selectTvCategory('${esc(c)}')">${esc(c)}</button>
    `).join('');
    renderTvGrid();
  } catch (e) {
    grid.innerHTML = `<div class="empty-hint" style="grid-column:1/-1;">Error loading Live TV: ${esc(e.message)}</div>`;
  }
}

function selectTvCategory(cat) {
  appState.tvCategory = cat;
  document.querySelectorAll('#tvCategoryChips .chip').forEach((btn) => {
    btn.classList.toggle('active', btn.textContent === cat);
  });
  renderTvGrid();
}

function renderTvGrid() {
  const grid = document.getElementById('tvGrid');
  const q = (document.getElementById('tvSearchInput').value || '').trim().toLowerCase();
  const filtered = appState.tvChannels.filter((ch) => {
    const catOk = appState.tvCategory === 'All' || (ch.category || '').toLowerCase() === appState.tvCategory.toLowerCase();
    const qOk = !q || (ch.name || '').toLowerCase().includes(q);
    return catOk && qOk;
  });

  if (!filtered.length) {
    grid.innerHTML = '<div class="empty-hint" style="grid-column:1/-1;">No channels found.</div>';
    return;
  }

  appState._filteredTv = filtered;
  grid.innerHTML = filtered.map((ch, idx) => `
    <div class="tv-card" onclick="openTvChannel(${idx})">
      <img src="${esc(ch.logo)}" alt="${esc(ch.name)}" onerror="this.src='../assets/icon.png'">
      <div class="tv-name">${esc(ch.name)}</div>
      <div class="tv-cat">${esc(ch.category || 'Live TV')}</div>
    </div>
  `).join('');
}

function openTvChannel(idx) {
  const ch = (appState._filteredTv || [])[idx];
  if (!ch) return;
  const rawServers = (ch.servers && ch.servers.length) ? ch.servers : (ch.streamLinks || []);
  const servers = rawServers.map((s, i) => ({
    label: s.label || `Server ${i + 1}`,
    url: s.url || '',
    licenseKey: s.licenseKey || s.license_key || s.drm_key || '',
    headers: s.headers || null
  })).filter((s) => s.url);

  if (!servers.length) {
    showToast('No working stream server found for this channel.');
    return;
  }

  if (servers.length === 1) {
    startLiveStreamWithSponsorCheck(ch.name, servers[0], 'livetv');
  } else {
    openServerPicker(ch.name, servers, (srv) => {
      startLiveStreamWithSponsorCheck(ch.name, srv, 'livetv');
    });
  }
}

function openServerPicker(title, servers, onPick) {
  document.getElementById('serverModalTitle').textContent = `${title} — Select Server`;
  const listEl = document.getElementById('serverModalList');
  listEl.innerHTML = '';
  servers.forEach((srv) => {
    const btn = document.createElement('button');
    btn.className = 'server-option-btn';
    btn.innerHTML = `<span>${esc(srv.label)}</span><span style="color:var(--accent-cyan);">▶ Play</span>`;
    btn.onclick = () => {
      closeServerModal();
      onPick(srv);
    };
    listEl.appendChild(btn);
  });
  document.getElementById('serverModal').style.display = 'flex';
}

function closeServerModal() {
  document.getElementById('serverModal').style.display = 'none';
}

// ── SEARCH ───────────────────────────────────────────────────────────────────
async function executeSearch() {
  const q = document.getElementById('searchPageInput').value.trim();
  if (!q) return;

  const searches = [q, ...(appState.localState.searchHistory || []).filter((x) => x.toLowerCase() !== q.toLowerCase())].slice(0, 12);
  appState.localState.searchHistory = searches;
  window.nxlyDesktop.saveSearchHistory(searches);
  renderRecentSearches();

  const grid = document.getElementById('searchGrid');
  grid.innerHTML = '<div class="loading-box" style="grid-column:1/-1;">Searching catalog...</div>';
  try {
    const res = await apiFetch('/api/search', {
      method: 'POST',
      body: JSON.stringify({ keyword: q, page: 1, perPage: 30, subjectType: 0 })
    });
    const items = res?.data?.items || [];
    if (!items.length) {
      grid.innerHTML = `<div class="empty-hint" style="grid-column:1/-1;">No results found for "${esc(q)}".</div>`;
      return;
    }
    grid.innerHTML = items.map(renderMediaCard).join('');
  } catch (e) {
    grid.innerHTML = `<div class="empty-hint" style="grid-column:1/-1;">Search error: ${esc(e.message)}</div>`;
  }
}

function renderRecentSearches() {
  const row = document.getElementById('recentSearchesRow');
  const list = appState.localState.searchHistory || [];
  if (!list.length) {
    row.innerHTML = '';
    return;
  }
  row.innerHTML = list.map((kw) => `
    <button class="chip" onclick="document.getElementById('searchPageInput').value='${esc(kw)}'; executeSearch();">🕒 ${esc(kw)}</button>
  `).join('');
}

// ── DETAILS MODAL ────────────────────────────────────────────────────────────
async function openDetails(detailPath, subjectId = '') {
  const modal = document.getElementById('detailsModal');
  const box = document.getElementById('detailsModalContent');
  modal.style.display = 'flex';
  box.innerHTML = '<div class="loading-box">Fetching movie & episode details...</div>';

  try {
    const res = await apiFetch(`/api/detail?detailPath=${encodeURIComponent(detailPath)}&subjectId=${encodeURIComponent(subjectId)}`);
    const detail = res?.data;
    if (!detail || !detail.title) {
      box.innerHTML = '<div class="empty-hint">Details unavailable right now.</div>';
      return;
    }

    appState.currentDetail = detail;
    const seasons = (detail.seasons || []).filter((s) => (s.maxEp || s.episodeCount || s.episodes?.length || 0) > 0);
    appState.selectedSeason = seasons.length ? (seasons[0].se || seasons[0].seasonNumber || 1) : 1;

    renderDetailsContent(detail);
  } catch (e) {
    box.innerHTML = `<div class="empty-hint">Failed to load details: ${esc(e.message)}</div>`;
  }
}

function renderDetailsContent(detail) {
  const box = document.getElementById('detailsModalContent');
  const cover = extractImageUrl(detail.cover);
  const year = (detail.releaseDate || '').split('-')[0] || '2026';
  const genres = Array.isArray(detail.genre) ? detail.genre.join(', ') : (detail.genre || 'Entertainment');
  const isSeries = detail.subjectType === 2 || (detail.seasons && detail.seasons.length > 0);
  const seasons = detail.seasons || [];
  const dubs = detail.dubs || [];

  let seasonHtml = '';
  if (isSeries && seasons.length) {
    const activeSeasonObj = seasons.find((s) => (s.se || s.seasonNumber || 1) === appState.selectedSeason) || seasons[0];
    const epNumbers = getEpisodeNumbers(activeSeasonObj);

    seasonHtml = `
      <div style="margin-top:18px; border-top:1px solid var(--border-subtle); padding-top:16px;">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px; margin-bottom:10px;">
          <h4>📺 Seasons & Episodes</h4>
          <div class="chip-row" style="margin:0;">
            ${seasons.map((s) => {
              const sNum = s.se || s.seasonNumber || 1;
              return `<button class="chip ${sNum === appState.selectedSeason ? 'active' : ''}" onclick="selectDetailSeason(${sNum})">Season ${sNum}</button>`;
            }).join('')}
          </div>
        </div>
        <div class="episodes-grid">
          ${epNumbers.map((ep) => `
            <div style="display:flex; gap:4px;">
              <button class="ep-btn" style="flex:1;" onclick="prepareMoviePlayback(${appState.selectedSeason}, ${ep})">▶ Ep ${ep}</button>
              <button class="ep-btn" style="padding:9px 8px;" title="Download Ep ${ep}" onclick="prepareMovieDownload(${appState.selectedSeason}, ${ep})">📥</button>
            </div>
          `).join('')}
        </div>
      </div>
    `;
  }

  let dubsHtml = '';
  if (dubs.length > 1) {
    dubsHtml = `
      <div style="margin-bottom:14px;">
        <div class="label-sm" style="margin-bottom:6px;">AUDIO / DUBBING LANGUAGE</div>
        <div class="chip-row" style="margin:0;">
          ${dubs.map((d) => {
            const label = d.lanName || d.name || d.language || 'Audio';
            const active = String(d.subjectId) === String(detail.subjectId);
            return `<button class="chip ${active ? 'active' : ''}" onclick="openDetails('${esc(d.detailPath || detail.detailPath)}', '${esc(d.subjectId)}')">${esc(label)}</button>`;
          }).join('')}
        </div>
      </div>
    `;
  }

  box.innerHTML = `
    <div class="details-hero">
      <img class="details-poster" src="${esc(cover)}" onerror="this.src='../assets/icon.png'">
      <div class="details-info">
        <h2>${esc(detail.title)}</h2>
        <div class="details-badges">
          <span class="badge-chip" style="color:var(--accent-gold);">★ ${esc(detail.imdbRatingValue || '7.5')}</span>
          <span class="badge-chip">${esc(year)}</span>
          <span class="badge-chip">${esc(detail.countryName || 'Global')}</span>
          <span class="badge-chip">${esc(genres)}</span>
        </div>
        <p class="details-desc">${esc(detail.description || 'Stream in 1080p Full HD with subtitles and multi-language audio on NXLY Stream Desktop.')}</p>
        ${dubsHtml}
        <div class="details-actions">
          <button class="btn-primary" onclick="prepareMoviePlayback(${appState.selectedSeason}, 1)">▶ ${isSeries ? `Play S${appState.selectedSeason} E1` : 'Watch Now in HD'}</button>
          <button class="btn-secondary" onclick="prepareMovieDownload(${appState.selectedSeason}, 1)">📥 Download MP4</button>
        </div>
      </div>
    </div>
    ${seasonHtml}
  `;
}

function getEpisodeNumbers(seasonObj) {
  if (!seasonObj) return [1];
  if (Array.isArray(seasonObj.episodes) && seasonObj.episodes.length) {
    return seasonObj.episodes.map((e) => e.ep || e.episodeNumber || 1);
  }
  if (seasonObj.allEp) {
    const arr = seasonObj.allEp.split(',').map((x) => parseInt(x.trim(), 10)).filter((n) => n > 0);
    if (arr.length) return arr;
  }
  const maxEp = seasonObj.maxEp || seasonObj.episodeCount || 1;
  return Array.from({ length: maxEp }, (_, i) => i + 1);
}

function selectDetailSeason(sNum) {
  appState.selectedSeason = sNum;
  if (appState.currentDetail) renderDetailsContent(appState.currentDetail);
}

function closeDetailsModal() {
  document.getElementById('detailsModal').style.display = 'none';
}

// ── STREAM RESOLUTION, SPONSOR CHECK & PLAYBACK ──────────────────────────────
async function fetchMediaResources(detail, seasonNum, episodeNum) {
  const sid = detail.subjectId || '';
  const dPath = detail.detailPath || sid;
  const res = await apiFetch(`/api/resource?subjectId=${encodeURIComponent(sid)}&detailPath=${encodeURIComponent(dPath)}&se=${seasonNum}&ep=${episodeNum}&t=${Date.now()}`);
  const rawList = res?.data?.list || [];
  return rawList.map((r) => {
    const rawUrl = r.url || r.resourceLink || '';
    const proxyUrl = r.proxyUrl || (rawUrl.startsWith('http') ? `${API_BASE}/fetch?source_url=${encodeURIComponent(rawUrl)}` : rawUrl);
    return {
      resourceId: r.resourceId || '0',
      resolution: r.resolution || 720,
      qualityLabel: r.resolution ? `${r.resolution}p` : (r.quality || 'HD'),
      size: r.size || 0,
      url: rawUrl,
      proxyUrl
    };
  }).filter((r) => r.url || r.proxyUrl);
}

async function prepareMoviePlayback(seasonNum = 1, episodeNum = 1) {
  const detail = appState.currentDetail;
  if (!detail) return;
  showToast('Fetching HD streams...');

  try {
    const resources = await fetchMediaResources(detail, seasonNum, episodeNum);
    if (!resources.length) {
      showToast('No playable video stream found yet.');
      return;
    }
    const isSeries = detail.subjectType === 2 || (detail.seasons && detail.seasons.length > 0);
    const title = isSeries ? `${detail.title} — S${seasonNum}E${episodeNum}` : detail.title;

    // Pick 720p or highest available
    const sorted = [...resources].sort((a, b) => (b.resolution || 0) - (a.resolution || 0));
    const preferred = sorted.find((r) => r.resolution === 720) || sorted[0];

    const startPlayback = () => {
      closeDetailsModal();
      saveToWatchHistory(detail, seasonNum, episodeNum, isSeries);
      launchPlayer({
        title,
        url: preferred.url,
        proxyFallbackUrl: preferred.proxyUrl,
        resources: sorted,
        subjectId: detail.subjectId || '',
        detailPath: detail.detailPath || '',
        seasonNum,
        episodeNum,
        isSeries,
        isLive: false
      });
    };

    checkSponsorGate('player_start', title, startPlayback);
  } catch (e) {
    showToast('Error fetching video stream: ' + e.message);
  }
}

async function prepareMovieDownload(seasonNum = 1, episodeNum = 1) {
  const detail = appState.currentDetail;
  if (!detail) return;
  showToast('Loading download qualities...');
  try {
    const resources = await fetchMediaResources(detail, seasonNum, episodeNum);
    if (!resources.length) {
      showToast('Download stream unavailable.');
      return;
    }
    const isSeries = detail.subjectType === 2 || (detail.seasons && detail.seasons.length > 0);
    const title = isSeries ? `${detail.title} S${seasonNum}E${episodeNum}` : detail.title;
    const coverUrl = extractImageUrl(detail.cover);

    const listEl = document.getElementById('qualityModalList');
    document.getElementById('qualityModalTitle').textContent = `Download: ${title}`;
    listEl.innerHTML = '';

    [...resources].sort((a, b) => (b.resolution || 0) - (a.resolution || 0)).forEach((r) => {
      const btn = document.createElement('button');
      btn.className = 'server-option-btn';
      btn.innerHTML = `<span>${esc(r.qualityLabel)} MP4</span><span style="color:var(--accent-cyan);">${formatBytes(r.size) || 'Download'}</span>`;
      btn.onclick = () => {
        closeQualityModal();
        checkSponsorGate('download_single', title, () => {
          window.nxlyDesktop.startDownload({
            title,
            quality: r.qualityLabel,
            coverUrl,
            subjectId: detail.subjectId || '',
            detailPath: detail.detailPath || '',
            seasonNum,
            episodeNum,
            url: r.url || r.proxyUrl,
            sizeBytes: r.size || 0
          });
          showToast(`Downloading ${title} (${r.qualityLabel})...`);
          switchView('downloads');
        });
      };
      listEl.appendChild(btn);
    });
    document.getElementById('qualityModal').style.display = 'flex';
  } catch (e) {
    showToast('Download failed: ' + e.message);
  }
}

function closeQualityModal() {
  document.getElementById('qualityModal').style.display = 'none';
}

function startLiveStreamWithSponsorCheck(title, serverItem, placement) {
  checkSponsorGate(placement, title, () => {
    launchPlayer({
      title,
      url: serverItem.url,
      proxyFallbackUrl: `${API_BASE}/fetch?source_url=${encodeURIComponent(serverItem.url)}`,
      licenseKey: serverItem.licenseKey || '',
      headers: serverItem.headers || null,
      resources: [],
      isLive: true
    });
  });
}

function saveToWatchHistory(detail, seasonNum, episodeNum, isSeries) {
  const entry = {
    subjectId: detail.subjectId || '',
    detailPath: detail.detailPath || '',
    title: detail.title,
    coverUrl: extractImageUrl(detail.cover),
    seasonNum,
    episodeNum,
    isSeries,
    ts: Date.now()
  };
  const filtered = (appState.localState.watchHistory || []).filter((x) => x.detailPath !== entry.detailPath);
  appState.localState.watchHistory = [entry, ...filtered].slice(0, 30);
  window.nxlyDesktop.saveWatchHistory(appState.localState.watchHistory);
  renderContinueWatching();
}

// ── BUILT-IN DESKTOP PLAYER (MP4 / HLS / DASH + CLEARKEY DRM + SUBTITLES) ───
async function launchPlayer(opts) {
  const overlay = document.getElementById('playerOverlay');
  const video = document.getElementById('desktopVideo');
  const loader = document.getElementById('playerLoader');
  const errBox = document.getElementById('playerErrorBox');

  cleanupPlayerInstances();

  appState.player = {
    ...appState.player,
    hls: null,
    dash: null,
    resources: opts.resources || [],
    currentUrl: opts.url,
    proxyFallbackUrl: opts.proxyFallbackUrl || '',
    triedProxy: false,
    licenseKey: opts.licenseKey || '',
    headers: opts.headers || null,
    title: opts.title || 'Playing Video',
    detailPath: opts.detailPath || '',
    subjectId: opts.subjectId || '',
    seasonNum: opts.seasonNum || 1,
    episodeNum: opts.episodeNum || 1,
    isSeries: !!opts.isSeries,
    isLive: !!opts.isLive,
    subtitleBlobUrls: []
  };

  document.getElementById('playerTitle').textContent = appState.player.title;
  document.getElementById('playerSubLabel').textContent = opts.isLive ? '🔴 LIVE STREAM' : 'HD Stream';
  document.getElementById('btnNextEpisode').style.display = opts.isSeries ? 'inline-block' : 'none';

  // Quality selector
  const qSel = document.getElementById('playerQualitySelect');
  if (appState.player.resources.length > 1) {
    qSel.style.display = 'inline-block';
    qSel.innerHTML = appState.player.resources.map((r, idx) => `<option value="${idx}" ${r.url === opts.url ? 'selected' : ''}>${esc(r.qualityLabel)}</option>`).join('');
  } else {
    qSel.style.display = 'none';
  }

  overlay.style.display = 'flex';
  loader.style.display = 'flex';
  errBox.style.display = 'none';

  await window.nxlyDesktop.setStreamHeaders({ url: opts.url, headers: opts.headers || {} });
  loadStreamUrlIntoVideo(opts.url, opts.licenseKey);

  // Load Subtitles for Movies/Series
  const subSel = document.getElementById('playerSubtitleSelect');
  subSel.style.display = 'none';
  if (!opts.isLive && opts.subjectId) {
    loadPlayerCaptions(opts.subjectId, opts.detailPath, opts.seasonNum, opts.episodeNum);
  }

  // Send immediate watching heartbeat
  sendHeartbeat();

  // Periodic interval ad check (if not VIP & not Live)
  clearInterval(appState.player.intervalTimer);
  appState.player.intervalTimer = setInterval(() => {
    if (document.getElementById('playerOverlay').style.display === 'none') return;
    const pl = appState.adConfig?.placements?.player_interval;
    if (!appState.vipInfo.is_premium && appState.adConfig.enabled && pl?.enabled) {
      const intervalMs = (pl.interval_minutes || appState.adConfig.playback_interval_minutes || 25) * 60000;
      if (Date.now() - appState.lastAdUnlockTime >= intervalMs) {
        video.pause();
        checkSponsorGate('player_interval', appState.player.title, () => {
          video.play();
        });
      }
    }
  }, 30000);
}

function loadStreamUrlIntoVideo(url, licenseKey = '') {
  const video = document.getElementById('desktopVideo');
  const loader = document.getElementById('playerLoader');
  const errBox = document.getElementById('playerErrorBox');

  loader.style.display = 'flex';
  errBox.style.display = 'none';

  const lower = (url || '').toLowerCase();
  const isHls = lower.includes('.m3u8') || lower.includes('/hls/');
  const isDash = lower.includes('.mpd') || lower.includes('/dash/');

  video.onplaying = () => {
    loader.style.display = 'none';
    errBox.style.display = 'none';
  };
  video.onwaiting = () => { loader.style.display = 'flex'; };
  video.onerror = () => handlePlayerStreamError();

  if (isHls && window.Hls && window.Hls.isSupported()) {
    const hls = new window.Hls({ maxBufferLength: 30, enableWorker: true });
    hls.loadSource(url);
    hls.attachMedia(video);
    hls.on(window.Hls.Events.MANIFEST_PARSED, () => {
      video.play().catch(() => {});
    });
    hls.on(window.Hls.Events.ERROR, (_e, data) => {
      if (data.fatal) handlePlayerStreamError();
    });
    appState.player.hls = hls;
  } else if (isDash && window.dashjs) {
    const player = window.dashjs.MediaPlayer().create();
    if (licenseKey && licenseKey.includes(':')) {
      const [kidHex, keyHex] = licenseKey.split(':').map((s) => s.trim());
      const hexToB64Url = (hex) => {
        const bytes = hex.match(/.{1,2}/g).map((b) => parseInt(b, 16));
        return btoa(String.fromCharCode(...bytes)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
      };
      try {
        player.setProtectionData({
          'org.w3.clearkey': {
            clearkeys: { [hexToB64Url(kidHex)]: hexToB64Url(keyHex) }
          }
        });
      } catch (_) {}
    }
    player.initialize(video, url, true);
    appState.player.dash = player;
  } else {
    video.src = url;
    video.play().catch(() => {});
  }
}

function handlePlayerStreamError() {
  if (!appState.player.triedProxy && appState.player.proxyFallbackUrl && appState.player.currentUrl !== appState.player.proxyFallbackUrl) {
    appState.player.triedProxy = true;
    loadStreamUrlIntoVideo(appState.player.proxyFallbackUrl, appState.player.licenseKey);
    return;
  }
  document.getElementById('playerLoader').style.display = 'none';
  document.getElementById('playerErrorBox').style.display = 'flex';
}

function retryPlayerWithProxy() {
  if (appState.player.proxyFallbackUrl) {
    appState.player.triedProxy = true;
    loadStreamUrlIntoVideo(appState.player.proxyFallbackUrl, appState.player.licenseKey);
  }
}

function switchPlayerQuality(idxStr) {
  const r = appState.player.resources[parseInt(idxStr, 10)];
  if (!r) return;
  const video = document.getElementById('desktopVideo');
  const pos = video.currentTime || 0;
  cleanupPlayerInstances(true);
  appState.player.currentUrl = r.url;
  appState.player.proxyFallbackUrl = r.proxyUrl;
  appState.player.triedProxy = false;
  loadStreamUrlIntoVideo(r.url);
  video.addEventListener('loadedmetadata', () => {
    if (pos > 0) video.currentTime = pos;
  }, { once: true });
}

async function loadPlayerCaptions(subjectId, detailPath, se, ep) {
  try {
    const res = await apiFetch(`/api/captions?subjectId=${encodeURIComponent(subjectId)}&detailPath=${encodeURIComponent(detailPath)}&se=${se}&ep=${ep}`);
    const list = res?.data?.list || [];
    if (!list.length) return;
    const subSel = document.getElementById('playerSubtitleSelect');
    subSel.innerHTML = `<option value="-1">Subtitles: Off</option>` + list.map((c, idx) => `<option value="${idx}">${esc(c.label || c.lang)}</option>`).join('');
    subSel.style.display = 'inline-block';
    appState.player.captions = list;
  } catch (_) {}
}

async function switchPlayerSubtitle(idxStr) {
  const video = document.getElementById('desktopVideo');
  video.querySelectorAll('track').forEach((t) => t.remove());
  const idx = parseInt(idxStr, 10);
  if (idx < 0 || !appState.player.captions?.[idx]) return;

  const cap = appState.player.captions[idx];
  try {
    const resp = await fetch(cap.url);
    let text = await resp.text();
    if (!text.trim().startsWith('WEBVTT')) {
      text = 'WEBVTT\n\n' + text.replace(/\r\n/g, '\n').replace(/(\d{2}:\d{2}:\d{2}),(\d{3})/g, '$1.$2');
    }
    const blobUrl = URL.createObjectURL(new Blob([text], { type: 'text/vtt' }));
    appState.player.subtitleBlobUrls.push(blobUrl);

    const track = document.createElement('track');
    track.kind = 'subtitles';
    track.label = cap.label || 'Subtitle';
    track.srclang = cap.lang || 'en';
    track.src = blobUrl;
    track.default = true;
    video.appendChild(track);
    if (video.textTracks[0]) video.textTracks[0].mode = 'showing';
  } catch (_) {
    showToast('Unable to load subtitle file.');
  }
}

async function playNextEpisodeFromPlayer() {
  const detail = appState.currentDetail;
  if (!detail) return;
  const nextEp = appState.player.episodeNum + 1;
  const resources = await fetchMediaResources(detail, appState.player.seasonNum, nextEp);
  if (!resources.length) {
    showToast('No next episode available.');
    return;
  }
  const preferred = resources.find((r) => r.resolution === 720) || resources[0];
  launchPlayer({
    title: `${detail.title} — S${appState.player.seasonNum}E${nextEp}`,
    url: preferred.url,
    proxyFallbackUrl: preferred.proxyUrl,
    resources,
    subjectId: detail.subjectId || '',
    detailPath: detail.detailPath || '',
    seasonNum: appState.player.seasonNum,
    episodeNum: nextEp,
    isSeries: true,
    isLive: false
  });
}

function togglePlayerFullscreen() {
  const overlay = document.getElementById('playerOverlay');
  if (!document.fullscreenElement) {
    overlay.requestFullscreen().catch(() => {});
  } else {
    document.exitFullscreen().catch(() => {});
  }
}

function cleanupPlayerInstances(keepOverlay = false) {
  const video = document.getElementById('desktopVideo');
  if (appState.player.hls) {
    try { appState.player.hls.destroy(); } catch (_) {}
    appState.player.hls = null;
  }
  if (appState.player.dash) {
    try { appState.player.dash.reset(); } catch (_) {}
    appState.player.dash = null;
  }
  video.pause();
  video.removeAttribute('src');
  video.querySelectorAll('track').forEach((t) => t.remove());
  video.load();
  (appState.player.subtitleBlobUrls || []).forEach((u) => URL.revokeObjectURL(u));
  if (!keepOverlay) {
    clearInterval(appState.player.intervalTimer);
  }
}

function closePlayer() {
  if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
  cleanupPlayerInstances(false);
  document.getElementById('playerOverlay').style.display = 'none';
  sendHeartbeat();
}

// ── DOWNLOADS RENDERER ───────────────────────────────────────────────────────
function renderDownloadsList() {
  const list = appState.localState.downloads || [];
  const badge = document.getElementById('navDownloadsBadge');
  const activeCount = list.filter((d) => d.status === 'downloading').length;
  if (activeCount > 0) {
    badge.style.display = 'inline-block';
    badge.textContent = activeCount;
  } else {
    badge.style.display = 'none';
  }

  if (appState.deviceInfo?.downloadsDir) {
    document.getElementById('downloadsFolderPath').textContent = appState.deviceInfo.downloadsDir;
  }

  const container = document.getElementById('downloadsList');
  if (!list.length) {
    container.innerHTML = '<div class="empty-hint">No downloaded movies or episodes yet. Open any title and click Download MP4!</div>';
    return;
  }

  container.innerHTML = list.map((d) => {
    const isDone = d.status === 'completed';
    const isFailed = d.status === 'failed';
    const speedMb = d.speedBps ? `${(d.speedBps / (1024 * 1024)).toFixed(1)} MB/s` : '';
    const sizeTxt = `${formatBytes(d.downloadedBytes)} ${d.totalBytes ? `/ ${formatBytes(d.totalBytes)}` : ''}`;
    const sub = isDone ? `✅ Ready Offline (${d.quality}) • ${formatBytes(d.totalBytes || d.downloadedBytes)}`
      : isFailed ? `⚠️ ${esc(d.error || 'Failed')}`
      : `⬇ ${d.progress || 0}% • ${sizeTxt} ${speedMb}`;

    return `
      <div class="dl-row">
        <img class="dl-cover" src="${esc(d.coverUrl)}" onerror="this.src='../assets/icon.png'">
        <div class="dl-info">
          <div class="dl-title">${esc(d.title)}</div>
          <div class="dl-sub">${sub}</div>
          ${!isDone && !isFailed ? `<div class="progress-track"><div class="progress-fill" style="width:${d.progress || 0}%"></div></div>` : ''}
        </div>
        <div style="display:flex; gap:8px;">
          ${isDone ? `<button class="btn-primary" onclick="playOfflineDownload('${esc(d.id)}')">▶ Play Offline</button>` : ''}
          ${!isDone && !isFailed ? `<button class="btn-secondary" onclick="window.nxlyDesktop.cancelDownload('${esc(d.id)}')">Cancel</button>`
            : `<button class="btn-secondary" onclick="deleteOfflineDownload('${esc(d.id)}')">Delete</button>`}
        </div>
      </div>
    `;
  }).join('');
}

function playOfflineDownload(id) {
  const item = (appState.localState.downloads || []).find((d) => d.id === id);
  if (!item) return;
  const fileUrl = 'file:///' + item.filePath.replace(/\\/g, '/');
  launchPlayer({
    title: `${item.title} (Offline)`,
    url: fileUrl,
    proxyFallbackUrl: '',
    isLive: false
  });
}

async function deleteOfflineDownload(id) {
  await window.nxlyDesktop.deleteDownload(id);
  appState.localState.downloads = appState.localState.downloads.filter((d) => d.id !== id);
  renderDownloadsList();
}

// ── SPONSOR ADS, NOTICE POPUP, VIP REFERRAL & TELEMETRY ──────────────────────
async function fetchAdConfig() {
  try {
    const cfg = await apiFetch('/api/ad/config');
    appState.adConfig = cfg || appState.adConfig;
  } catch (_) {}
}

async function fetchPopupNotice() {
  try {
    const p = await apiFetch('/api/app/popup');
    if (p && p.enabled && (p.title || p.message)) {
      document.getElementById('noticeModalTitle').textContent = p.title || '📢 Notice';
      document.getElementById('noticeModalMsg').textContent = p.message || '';
      const actBtn = document.getElementById('noticeModalActionBtn');
      if (p.action_url) {
        actBtn.style.display = 'inline-block';
        actBtn.textContent = p.button_text || 'Open';
        actBtn.onclick = () => {
          window.nxlyDesktop.openExternal(p.action_url);
          closeNoticeModal();
        };
      } else {
        actBtn.style.display = 'none';
      }
      document.getElementById('noticeModal').style.display = 'flex';
    }
  } catch (_) {}
}

function closeNoticeModal() {
  document.getElementById('noticeModal').style.display = 'none';
}

function checkSponsorGate(placement, title, onProceed) {
  const cfg = appState.adConfig || {};
  const pl = cfg.placements?.[placement];
  const isVip = !!appState.vipInfo?.is_premium;

  if (isVip || !cfg.enabled || (pl && pl.enabled === false)) {
    onProceed();
    return;
  }

  // If player_interval already unlocked recently, proceed immediately
  if (placement === 'player_start' && appState.lastAdUnlockTime > 0) {
    const intervalMs = (cfg.playback_interval_minutes || 25) * 60000;
    if (Date.now() - appState.lastAdUnlockTime < intervalMs) {
      onProceed();
      return;
    }
  }

  const sponsorUrl = (pl?.url && pl.url.startsWith('http')) ? pl.url : (cfg.sponsor_url || 'https://uplcm.com/4/12189723');
  const waitSec = parseInt(cfg.duration_clicked || 8, 10);

  appState.sponsorPendingCallback = onProceed;
  appState.currentSponsorUrl = sponsorUrl;

  document.getElementById('sponsorTitle').textContent = cfg.dialog_title || '👑 VIP Sponsor Center';
  document.getElementById('sponsorMsg').textContent = cfg.dialog_message || 'Wait a few seconds to unlock HD streaming on NXLY PC (or activate VIP for zero ads).';

  const wrap = document.getElementById('sponsorWebviewWrap');
  wrap.innerHTML = `<webview src="${esc(sponsorUrl)}" allowpopups></webview>`;

  const continueBtn = document.getElementById('sponsorContinueBtn');
  const pill = document.getElementById('sponsorCountdownPill');
  continueBtn.disabled = true;

  let left = waitSec;
  pill.textContent = `Wait ${left}s...`;
  clearInterval(appState.sponsorCountdownTimer);
  appState.sponsorCountdownTimer = setInterval(() => {
    left -= 1;
    if (left <= 0) {
      clearInterval(appState.sponsorCountdownTimer);
      pill.textContent = '✅ Ready!';
      continueBtn.disabled = false;
    } else {
      pill.textContent = `Wait ${left}s...`;
    }
  }, 1000);

  document.getElementById('sponsorModal').style.display = 'flex';
  recordAdEvent('impression', title);
}

function openSponsorInBrowser() {
  if (appState.currentSponsorUrl) {
    window.nxlyDesktop.openExternal(appState.currentSponsorUrl);
    recordAdEvent('click', 'sponsor_browser_open');
    clearInterval(appState.sponsorCountdownTimer);
    document.getElementById('sponsorCountdownPill').textContent = '✅ Unlocked!';
    document.getElementById('sponsorContinueBtn').disabled = false;
  }
}

function completeSponsorUnlock() {
  clearInterval(appState.sponsorCountdownTimer);
  document.getElementById('sponsorModal').style.display = 'none';
  document.getElementById('sponsorWebviewWrap').innerHTML = '';
  appState.lastAdUnlockTime = Date.now();
  recordAdEvent('click', 'ad_timeout_unlocked');
  const cb = appState.sponsorPendingCallback;
  appState.sponsorPendingCallback = null;
  if (cb) cb();
}

function cancelSponsorUnlock() {
  clearInterval(appState.sponsorCountdownTimer);
  document.getElementById('sponsorModal').style.display = 'none';
  document.getElementById('sponsorWebviewWrap').innerHTML = '';
  appState.sponsorPendingCallback = null;
  recordAdEvent('cancel', 'sponsor_cancelled');
}

function recordAdEvent(eventType, videoTitle) {
  const info = appState.deviceInfo || {};
  apiFetch('/api/ad/event', {
    method: 'POST',
    body: JSON.stringify({
      event: eventType,
      device_id: info.deviceId || '',
      device_model: info.deviceModel || 'Windows PC',
      video_title: videoTitle || 'PC Media'
    })
  }).catch(() => {});
}

async function syncReferralStatus(showFeedback = false) {
  if (!appState.deviceInfo?.deviceId) return;
  try {
    const res = await apiFetch('/api/referral/sync', {
      method: 'POST',
      body: JSON.stringify({
        device_id: appState.deviceInfo.deviceId,
        device_model: appState.deviceInfo.deviceModel
      })
    });
    if (res && res.code === 0) {
      appState.vipInfo = res;
      updateVipUI();
      if (showFeedback) showToast(res.is_premium ? `👑 VIP Active (${res.premium_days_left} days left)!` : 'Synced with NXLY Server.');
    }
  } catch (_) {}
}

async function claimFriendReferralCode() {
  const input = document.getElementById('claimCodeInput');
  const msgEl = document.getElementById('claimStatusMsg');
  const code = (input.value || '').trim().toUpperCase();
  if (code.length < 4) {
    msgEl.style.display = 'block';
    msgEl.style.color = '#FCA5A5';
    msgEl.textContent = 'Please enter a valid 6-character referral code.';
    return;
  }
  try {
    const res = await apiFetch('/api/referral/claim', {
      method: 'POST',
      body: JSON.stringify({
        device_id: appState.deviceInfo.deviceId,
        referral_code: code,
        device_model: appState.deviceInfo.deviceModel
      })
    });
    msgEl.style.display = 'block';
    if (res.code === 0) {
      msgEl.style.color = '#6EE7B7';
      msgEl.textContent = res.message || '3-Day Ad-Free VIP Activated!';
      await syncReferralStatus(false);
    } else {
      msgEl.style.color = '#FCA5A5';
      msgEl.textContent = res.error || 'Could not claim referral code.';
    }
  } catch (e) {
    msgEl.style.display = 'block';
    msgEl.style.color = '#FCA5A5';
    msgEl.textContent = 'Error: ' + e.message;
  }
}

function copyMyReferralCode() {
  const code = appState.vipInfo?.referral_code || '';
  if (!code || code === '------') return;
  navigator.clipboard.writeText(code);
  showToast(`Referral Code ${code} copied!`);
}

function updateVipUI() {
  const v = appState.vipInfo || {};
  const isVip = !!v.is_premium;
  const code = v.referral_code || '------';

  document.getElementById('sidebarRefCode').textContent = code;
  document.getElementById('accountMyCode').textContent = code;
  document.getElementById('accountTotalRefs').textContent = v.total_referrals || 0;

  const pill = document.getElementById('titlebarVipPill');
  const pillTxt = document.getElementById('titlebarVipText');
  const badge = document.getElementById('accountVipBadge');
  const heading = document.getElementById('accountVipHeading');
  const sideSub = document.getElementById('sidebarVipStatus');

  if (isVip) {
    pill.classList.add('active');
    pillTxt.textContent = `👑 VIP • ${v.premium_days_left}d Left`;
    badge.classList.add('vip');
    badge.textContent = `👑 VIP ACTIVE (${v.premium_days_left} DAYS LEFT)`;
    heading.textContent = 'Ad-Free VIP Experience Active';
    sideSub.textContent = `${v.premium_days_left} Days Ad-Free Left`;
  } else {
    pill.classList.remove('active');
    pillTxt.textContent = '👑 Free VIP';
    badge.classList.remove('vip');
    badge.textContent = 'FREE PLAN';
    heading.textContent = 'Unlock 3-Day Ad-Free VIP';
    sideSub.textContent = 'Invite for 3-Day VIP';
  }
}

function updateDeviceTelemetryUI() {
  const d = appState.deviceInfo;
  if (!d) return;
  document.getElementById('infoDeviceModel').textContent = d.deviceModel;
  document.getElementById('infoOsVersion').textContent = d.osVersion;
  document.getElementById('infoAppVersion').textContent = d.appVersion;
  document.getElementById('infoDeviceId').textContent = d.deviceId;
  document.getElementById('sidebarVersion').textContent = `v${d.rawVersion} • Windows`;
}

function sendHeartbeat() {
  const d = appState.deviceInfo;
  if (!d) return;
  const isPlaying = document.getElementById('playerOverlay').style.display !== 'none';
  apiFetch('/api/app/heartbeat', {
    method: 'POST',
    body: JSON.stringify({
      device_id: d.deviceId,
      device_model: d.deviceModel,
      os_version: d.osVersion,
      app_version: d.appVersion,
      current_watching: isPlaying ? appState.player.title : '',
      detail_path: isPlaying ? appState.player.detailPath : '',
      is_watching: isPlaying ? '1' : '0'
    })
  }).catch(() => {});
}

