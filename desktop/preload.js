const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('nxlyDesktop', {
  getDeviceInfo: () => ipcRenderer.invoke('get-device-info'),
  getLocalState: () => ipcRenderer.invoke('get-local-state'),
  saveWatchHistory: (history) => ipcRenderer.invoke('save-watch-history', history),
  saveSearchHistory: (searches) => ipcRenderer.invoke('save-search-history', searches),
  setStreamHeaders: (cfg) => ipcRenderer.invoke('set-stream-headers', cfg),
  windowControl: (action) => ipcRenderer.invoke('window-control', action),
  onWindowMaximizedChanged: (cb) => {
    ipcRenderer.on('window-maximized-changed', (_e, isMax) => cb(isMax));
  },
  openExternal: (url) => ipcRenderer.invoke('open-external', url),
  openDownloadsFolder: () => ipcRenderer.invoke('open-downloads-folder'),
  startDownload: (payload) => ipcRenderer.invoke('start-download', payload),
  cancelDownload: (id) => ipcRenderer.invoke('cancel-download', id),
  deleteDownload: (id) => ipcRenderer.invoke('delete-download', id),
  onDownloadProgress: (cb) => {
    ipcRenderer.on('download-progress', (_e, item) => cb(item));
  }
});

