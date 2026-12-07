const fs = require('node:fs');

// Watching the project root also catches art/ being created, renamed or replaced.
function watchProjectArtwork(root, changed) {
  let watcher, timer, retry, closed = false;
  function notify() {
    if (closed) return;
    clearTimeout(timer);
    timer = setTimeout(changed, 120);
  }
  function retryWatch() {
    if (closed || retry) return;
    retry = setTimeout(() => {
      retry = undefined;
      listen();
      notify();
    }, 3000);
    retry.unref();
  }
  function listen() {
    if (watcher || closed) return;
    try {
      watcher = fs.watch(root, {recursive:true, persistent:false}, (_, name) => {
        if (!name || /^art(?:[\\/]|$)/i.test(name)) notify();
      });
      clearTimeout(retry);
      retry = undefined;
      watcher.on('error', () => {
        watcher?.close();
        watcher = undefined;
        notify();
        retryWatch();
      });
    } catch {
      // Rescan periodically on filesystems that cannot deliver native notifications.
      retryWatch();
    }
  }
  listen();
  return {
    refresh() { listen(); notify(); },
    close() {
      closed = true;
      clearTimeout(timer);
      clearTimeout(retry);
      watcher?.close();
    },
  };
}

module.exports = {watchProjectArtwork};
