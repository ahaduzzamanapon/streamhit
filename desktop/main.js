const { app, BrowserWindow, ipcMain, session, shell, dialog } = require('electron');
const path = require('path');
const fs = require('fs');
const os = require('os');
const crypto = require('crypto');
const http = require('http');
const https = require('https');

const APP_VERSION = '1.0.36';
const API_BASE = 'https://nxly.online';

app.setAppUserModelId('com.nxly.stream.desktop');

let mainWindow = null;
let activeStreamConfig = {
  url: '',
  headers: {}
};

// Active downloads map: id -> { req, writeStream, cancelled }
const activeDownloadJobs = new Map();

function getDataFilePath() {
  return path.join(app.getPath('userData'), 'nxly_desktop_state.json');
}

function getDownloadsDir() {
  const dir = path.join(app.getPath('videos'), 'NXLY Stream');
  if (!fs.existsSync(dir)) {
    fs.mkdirSync(dir, { recursive: true });
  }
  return dir;
}

function getWindowsOsLabel() {
  const release = os.release(); // e.g. 10.0.22621 (Win 11 is build >= 22000)
  const parts = release.split('.');
  const major = parseInt(parts[0] || '10', 10);
  const build = parseInt(parts[2] || '0', 10);
  if (major === 10 && build >= 22000) return `Windows 11 (${release})`;
  if (major >= 10) return `Windows 10 (${release})`;
  return `Windows (${release})`;
}

function loadLocalState() {
  const filePath = getDataFilePath();
  let state = {
    deviceId: '',
    downloads: [],
    watchHistory: [],
    searchHistory: [],
    referral: { hasClaimed: false, referralCode: '' }
  };
  try {
    if (fs.existsSync(filePath)) {
      const raw = JSON.parse(fs.readFileSync(filePath, 'utf8'));
      state = { ...state, ...raw };
    }
  } catch (_) {}
  if (!state.deviceId) {
    state.deviceId = 'win-' + crypto.randomUUID();
    saveLocalState(state);
  }
  return state;
}

function saveLocalState(state) {
  try {
    fs.writeFileSync(getDataFilePath(), JSON.stringify(state, null, 2), 'utf8');
  } catch (_) {}
}

let desktopState = null;

function sanitizeFilename(name) {
  return String(name || 'video')
    .replace(/[<>:"/\\|?*\x00-\x1F]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, 120) || 'video';
}

function setupNetworkInterceptors() {
  const ses = session.defaultSession;

  ses.webRequest.onBeforeSendHeaders((details, callback) => {
    const url = details.url || '';
    const lowerUrl = url.toLowerCase();
    const headers = { ...details.requestHeaders };

    // 1. NXLY API identity headers (matches RetrofitClient.kt)
    if (url.startsWith(API_BASE)) {
      headers['X-App-Device-Id'] = desktopState.deviceId;
      headers['X-App-Model'] = `Windows PC (${os.hostname().slice(0, 18)})`;
      headers['X-App-OS'] = getWindowsOsLabel();
      headers['X-App-Version'] = `${APP_VERSION} (Desktop)`;
    }

    // 2. Host-specific media CDN headers (matches MediaCacheManager.kt)
    if (lowerUrl.includes('tapmad')) {
      headers['User-Agent'] = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36';
      headers['Referer'] = 'https://www.tapmad.com/';
    } else if (lowerUrl.includes('bcdnxw')) {
      headers['Origin'] = 'https://123movienow.cc';
      headers['Referer'] = 'https://123movienow.cc/';
    }

    // 3. Active custom stream headers from Live TV / Live Sports
    if (activeStreamConfig.headers && typeof activeStreamConfig.headers === 'object') {
      const isMediaReq =
        (activeStreamConfig.url && url.startsWith(activeStreamConfig.url.split('?')[0].slice(0, 32))) ||
        /\.(m3u8|ts|mpd|m4s|mp4|aac|key)(\?|$)/i.test(lowerUrl);
      if (isMediaReq) {
        for (const [k, v] of Object.entries(activeStreamConfig.headers)) {
          if (v && typeof v === 'string') {
            headers[k] = v;
          }
        }
      }
    }

    callback({ requestHeaders: headers });
  });

  // Enable CORS & allow playback for third-party HLS/DASH/MP4 CDNs AND NXLY API from file:// origin
  ses.webRequest.onHeadersReceived((details, callback) => {
    const url = details.url || '';
    if (url.startsWith('http://') || url.startsWith('https://')) {
      const responseHeaders = { ...details.responseHeaders };
      delete responseHeaders['access-control-allow-origin'];
      delete responseHeaders['Access-Control-Allow-Origin'];
      delete responseHeaders['access-control-allow-headers'];
      delete responseHeaders['Access-Control-Allow-Headers'];
      delete responseHeaders['access-control-allow-methods'];
      delete responseHeaders['Access-Control-Allow-Methods'];

      responseHeaders['Access-Control-Allow-Origin'] = ['*'];
      responseHeaders['Access-Control-Allow-Headers'] = ['*'];
      responseHeaders['Access-Control-Allow-Methods'] = ['GET, POST, PUT, DELETE, HEAD, OPTIONS'];

      callback({ responseHeaders });
      return;
    }
    callback({ responseHeaders: details.responseHeaders });
  });
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1340,
    height: 840,
    minWidth: 960,
    minHeight: 620,
    frame: false,
    titleBarStyle: 'hidden',
    backgroundColor: '#080C16',
    icon: path.join(__dirname, 'assets', 'icon.png'),
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      webviewTag: true,
      spellcheck: false
    }
  });

  mainWindow.loadFile(path.join(__dirname, 'renderer', 'index.html'));

  if (process.argv.includes('--smoke-test')) {
    mainWindow.webContents.on('console-message', (_e, level, msg) => {
      if (level >= 2) console.error('RENDERER_ERR:', msg);
    });
    mainWindow.webContents.once('did-finish-load', async () => {
      try {
        for (let i = 0; i < 12; i++) {
          await new Promise((r) => setTimeout(r, 800));
          const ready = await mainWindow.webContents.executeJavaScript(`(document.getElementById('accMyCode')?.textContent !== '------')`);
          if (ready) break;
        }
        await mainWindow.webContents.executeJavaScript(`openMoviesBrowser();`);
        for (let i = 0; i < 10; i++) {
          await new Promise((r) => setTimeout(r, 800));
          const loaded = await mainWindow.webContents.executeJavaScript(`(document.querySelectorAll('#moviesHomeFeed .section-wrap').length > 0)`);
          if (loaded) break;
        }
        const report = await mainWindow.webContents.executeJavaScript(`({
          title: document.title,
          hubCards: document.querySelectorAll('#hubTilesRow .tv-hub-card').length,
          sections: document.querySelectorAll('#moviesHomeFeed .section-wrap').length,
          refCode: document.getElementById('accMyCode')?.textContent || '',
          deviceId: appState.deviceInfo?.deviceId || ''
        })`);
        console.log('SMOKE_TEST_OK', JSON.stringify(report));
        app.exit(0);
      } catch (err) {
        console.error('SMOKE_TEST_FAIL', err);
        app.exit(1);
      }
    });
  }

  mainWindow.on('maximize', () => {
    mainWindow?.webContents.send('window-maximized-changed', true);
  });
  mainWindow.on('unmaximize', () => {
    mainWindow?.webContents.send('window-maximized-changed', false);
  });

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    if (url && /^https?:\/\//i.test(url)) {
      shell.openExternal(url);
    }
    return { action: 'deny' };
  });
}

function downloadFileWithRedirects(downloadItem, targetUrl, redirectCount = 0) {
  if (redirectCount > 6) {
    downloadItem.status = 'failed';
    downloadItem.error = 'Too many redirects';
    persistDownloadsUpdate(downloadItem);
    return;
  }

  const client = targetUrl.startsWith('https://') ? https : http;
  const reqHeaders = {
    'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36',
    'Accept': '*/*'
  };
  if (targetUrl.toLowerCase().includes('bcdnxw')) {
    reqHeaders['Referer'] = 'https://123movienow.cc/';
    reqHeaders['Origin'] = 'https://123movienow.cc';
  }

  const req = client.get(targetUrl, { headers: reqHeaders }, (res) => {
    if ([301, 302, 303, 307, 308].includes(res.statusCode) && res.headers.location) {
      const nextUrl = new URL(res.headers.location, targetUrl).toString();
      res.resume();
      downloadFileWithRedirects(downloadItem, nextUrl, redirectCount + 1);
      return;
    }

    if (res.statusCode < 200 || res.statusCode >= 300) {
      downloadItem.status = 'failed';
      downloadItem.error = `HTTP ${res.statusCode}`;
      res.resume();
      activeDownloadJobs.delete(downloadItem.id);
      persistDownloadsUpdate(downloadItem);
      return;
    }

    const totalBytes = parseInt(res.headers['content-length'] || '0', 10) || downloadItem.totalBytes || 0;
    downloadItem.totalBytes = totalBytes;
    downloadItem.status = 'downloading';

    const tempPath = downloadItem.filePath + '.part';
    const writeStream = fs.createWriteStream(tempPath);
    const job = activeDownloadJobs.get(downloadItem.id) || {};
    job.req = req;
    job.writeStream = writeStream;
    activeDownloadJobs.set(downloadItem.id, job);

    let received = 0;
    let lastEmit = Date.now();
    let lastBytes = 0;

    res.on('data', (chunk) => {
      if (job.cancelled) return;
      received += chunk.length;
      downloadItem.downloadedBytes = received;
      if (totalBytes > 0) {
        downloadItem.progress = Math.min(100, Math.round((received / totalBytes) * 100));
      }
      const now = Date.now();
      if (now - lastEmit >= 350) {
        const dt = (now - lastEmit) / 1000;
        downloadItem.speedBps = dt > 0 ? Math.round((received - lastBytes) / dt) : 0;
        lastEmit = now;
        lastBytes = received;
        mainWindow?.webContents.send('download-progress', downloadItem);
      }
    });

    res.pipe(writeStream);

    writeStream.on('finish', () => {
      activeDownloadJobs.delete(downloadItem.id);
      if (job.cancelled) {
        try { fs.unlinkSync(tempPath); } catch (_) {}
        return;
      }
      try {
        if (fs.existsSync(downloadItem.filePath)) fs.unlinkSync(downloadItem.filePath);
        fs.renameSync(tempPath, downloadItem.filePath);
      } catch (err) {
        downloadItem.status = 'failed';
        downloadItem.error = err.message;
        persistDownloadsUpdate(downloadItem);
        return;
      }
      downloadItem.status = 'completed';
      downloadItem.progress = 100;
      downloadItem.speedBps = 0;
      downloadItem.completedAt = Date.now();
      persistDownloadsUpdate(downloadItem);
    });

    writeStream.on('error', (err) => {
      activeDownloadJobs.delete(downloadItem.id);
      if (!job.cancelled) {
        downloadItem.status = 'failed';
        downloadItem.error = err.message;
        persistDownloadsUpdate(downloadItem);
      }
    });
  });

  req.on('error', (err) => {
    const job = activeDownloadJobs.get(downloadItem.id);
    activeDownloadJobs.delete(downloadItem.id);
    if (!job?.cancelled) {
      downloadItem.status = 'failed';
      downloadItem.error = err.message;
      persistDownloadsUpdate(downloadItem);
    }
  });

  const job = activeDownloadJobs.get(downloadItem.id) || {};
  job.req = req;
  activeDownloadJobs.set(downloadItem.id, job);
}

function persistDownloadsUpdate(item) {
  const idx = desktopState.downloads.findIndex((d) => d.id === item.id);
  if (idx >= 0) {
    desktopState.downloads[idx] = { ...item };
  } else {
    desktopState.downloads.unshift({ ...item });
  }
  saveLocalState(desktopState);
  mainWindow?.webContents.send('download-progress', item);
}

function registerIpcHandlers() {
  ipcMain.handle('get-device-info', () => ({
    deviceId: desktopState.deviceId,
    deviceModel: `Windows PC (${os.hostname().slice(0, 18)})`,
    osVersion: getWindowsOsLabel(),
    appVersion: `${APP_VERSION} (Desktop)`,
    rawVersion: APP_VERSION,
    downloadsDir: getDownloadsDir()
  }));

  ipcMain.handle('get-local-state', () => {
    // Verify completed files still exist on disk
    desktopState.downloads = (desktopState.downloads || []).map((d) => {
      if (d.status === 'downloading') {
        return { ...d, status: 'failed', error: 'Interrupted' };
      }
      return d;
    });
    saveLocalState(desktopState);
    return desktopState;
  });

  ipcMain.handle('save-watch-history', (_e, history) => {
    desktopState.watchHistory = Array.isArray(history) ? history.slice(0, 40) : [];
    saveLocalState(desktopState);
    return true;
  });

  ipcMain.handle('save-search-history', (_e, searches) => {
    desktopState.searchHistory = Array.isArray(searches) ? searches.slice(0, 15) : [];
    saveLocalState(desktopState);
    return true;
  });

  ipcMain.handle('set-stream-headers', (_e, cfg) => {
    activeStreamConfig = {
      url: cfg?.url || '',
      headers: cfg?.headers || {}
    };
    return true;
  });

  ipcMain.handle('window-control', (_e, action) => {
    if (!mainWindow) return;
    if (action === 'minimize') mainWindow.minimize();
    else if (action === 'maximize') {
      if (mainWindow.isMaximized()) mainWindow.unmaximize();
      else mainWindow.maximize();
    } else if (action === 'close') mainWindow.close();
    else if (action === 'fullscreen-toggle') {
      mainWindow.setFullScreen(!mainWindow.isFullScreen());
    } else if (action === 'fullscreen-off') {
      if (mainWindow.isFullScreen()) mainWindow.setFullScreen(false);
    }
    return mainWindow.isMaximized();
  });

  ipcMain.handle('open-external', (_e, url) => {
    if (url && /^https?:\/\//i.test(url)) {
      shell.openExternal(url);
    }
  });

  ipcMain.handle('open-downloads-folder', () => {
    shell.openPath(getDownloadsDir());
  });

  ipcMain.handle('start-download', (_e, payload) => {
    const id = 'dl_' + Date.now() + '_' + Math.random().toString(36).slice(2, 7);
    const safeTitle = sanitizeFilename(payload.title || 'NXLY_Video');
    const qLabel = sanitizeFilename(payload.quality || 'HD');
    const filename = `${safeTitle} [${qLabel}].mp4`;
    const filePath = path.join(getDownloadsDir(), filename);

    const item = {
      id,
      title: payload.title || 'NXLY Video',
      quality: payload.quality || 'HD',
      coverUrl: payload.coverUrl || '',
      subjectId: payload.subjectId || '',
      detailPath: payload.detailPath || '',
      seasonNum: payload.seasonNum || 1,
      episodeNum: payload.episodeNum || 1,
      url: payload.url,
      filePath,
      downloadedBytes: 0,
      totalBytes: Number(payload.sizeBytes || 0),
      progress: 0,
      speedBps: 0,
      status: 'downloading',
      createdAt: Date.now()
    };

    activeDownloadJobs.set(id, { cancelled: false });
    persistDownloadsUpdate(item);
    downloadFileWithRedirects(item, payload.url);
    return item;
  });

  ipcMain.handle('cancel-download', (_e, id) => {
    const job = activeDownloadJobs.get(id);
    if (job) {
      job.cancelled = true;
      try { job.req?.destroy(); } catch (_) {}
      try { job.writeStream?.close(); } catch (_) {}
      activeDownloadJobs.delete(id);
    }
    desktopState.downloads = desktopState.downloads.filter((d) => d.id !== id);
    saveLocalState(desktopState);
    return true;
  });

  ipcMain.handle('delete-download', (_e, id) => {
    const item = desktopState.downloads.find((d) => d.id === id);
    if (item && item.filePath && fs.existsSync(item.filePath)) {
      try { fs.unlinkSync(item.filePath); } catch (_) {}
    }
    desktopState.downloads = desktopState.downloads.filter((d) => d.id !== id);
    saveLocalState(desktopState);
    return true;
  });
}

app.whenReady().then(() => {
  desktopState = loadLocalState();
  setupNetworkInterceptors();
  registerIpcHandlers();
  createWindow();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') app.quit();
});
