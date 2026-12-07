const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('studio', {
  invoke: (command, payload = {}) => ipcRenderer.invoke('studio', command, payload),
  onProjectArtworkChanged: (callback) => {
    const listener = (_, value) => callback(value);
    ipcRenderer.on('studio-project-artwork-changed', listener);
    return () => ipcRenderer.removeListener('studio-project-artwork-changed', listener);
  },
  onDockEvent: (callback) => {
    const listener = (_, value) => callback(value);
    ipcRenderer.on('studio-dock-event', listener);
    return () => ipcRenderer.removeListener('studio-dock-event', listener);
  },
  onAppearance: (callback) => {
    const listener = (_, value) => callback(value);
    ipcRenderer.on('studio-appearance', listener);
    return () => ipcRenderer.removeListener('studio-appearance', listener);
  },
  onArtProgress: (callback) => {
    const listener = (_, value) => callback(value);
    ipcRenderer.on('studio-art-progress', listener);
    return () => ipcRenderer.removeListener('studio-art-progress', listener);
  },
  onProposalProgress: (callback) => {
    const listener = (_, value) => callback(value);
    ipcRenderer.on('studio-proposal-progress', listener);
    return () => ipcRenderer.removeListener('studio-proposal-progress', listener);
  },
  onStatus: (callback) => {
    const listener = (_, value) => callback(value);
    ipcRenderer.on('studio-status', listener);
    return () => ipcRenderer.removeListener('studio-status', listener);
  },
});
