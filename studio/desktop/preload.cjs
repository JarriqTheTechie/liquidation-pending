const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('studio', {
  invoke: (command, payload = {}) => ipcRenderer.invoke('studio', command, payload),
  onAppearance: (callback) => {
    const listener = (_, value) => callback(value);
    ipcRenderer.on('studio-appearance', listener);
    return () => ipcRenderer.removeListener('studio-appearance', listener);
  },
  onWindowState: (callback) => {
    const listener = (_, value) => callback(value);
    ipcRenderer.on('studio-window-state', listener);
    return () => ipcRenderer.removeListener('studio-window-state', listener);
  },
  onArtProgress: (callback) => {
    const listener = (_, value) => callback(value);
    ipcRenderer.on('studio-art-progress', listener);
    return () => ipcRenderer.removeListener('studio-art-progress', listener);
  },
  onStatus: (callback) => {
    const listener = (_, value) => callback(value);
    ipcRenderer.on('studio-status', listener);
    return () => ipcRenderer.removeListener('studio-status', listener);
  },
});
