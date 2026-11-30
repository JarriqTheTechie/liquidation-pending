const { spawn } = require('node:child_process');
const { createInterface } = require('node:readline');
const { read, json } = require('./files.cjs');

const defaults = {layout:'auto', xboxStyle:'colored', player1:'auto', player2:'auto'};
const layouts = ['auto', 'xbox', 'playstation', 'nintendo', 'generic'];
const styles = ['colored', 'monochrome'];
const assignment = value => typeof value === 'string' && (['auto', 'keyboard'].includes(value) || /^[a-f0-9]{32}$/.test(value));

function normalize(value) {
  if (!value || !layouts.includes(value.layout) || !styles.includes(value.xboxStyle) ||
      !assignment(value.player1) || !assignment(value.player2)) {
    throw new Error('Choose a supported controller layout, icon style and player assignment.');
  }
  const {layout, xboxStyle, player1, player2} = value;
  if (player1 === player2 && player1 !== 'auto') throw new Error('Assign each device to one player.');
  return {layout, xboxStyle, player1, player2};
}

function controllerManager(file, python, resources, environment) {
  let process, timeout, retryAt = 0, latest = {devices: []};
  function stop() {
    clearTimeout(timeout);
    const active = process;
    process = undefined;
    active?.kill();
    retryAt = 0;
    latest = {devices: []};
  }
  function start() {
    const proc = spawn(python, ['-B', '-m', 'engine.controller_monitor'], {
      cwd: resources, env: environment(), windowsHide: true, stdio: ['ignore', 'pipe', 'pipe'],
    });
    process = proc;
    const lines = createInterface({input:proc.stdout});
    let stderr = '';
    lines.on('line', line => {
      if (process !== proc || line.length > 64_000) return;
      try {
        const snapshot = JSON.parse(line);
        if (snapshot && Array.isArray(snapshot.devices)) latest = snapshot;
      } catch {}
    });
    proc.stderr.on('data', chunk => {stderr = (stderr + chunk.toString()).slice(-2000);});
    proc.once('error', error => {stderr = error.message;});
    proc.once('close', () => {
      if (process !== proc) return;
      process = undefined;
      retryAt = Date.now() + 2000;
      latest = {devices:[], error:stderr.trim().split(/\r?\n/).at(-1) || 'The controller monitor closed.'};
    });
  }
  return {
    settings() {
      try { return normalize(read(file(), defaults)); }
      catch { return {...defaults}; }
    },
    save(value) {
      const settings = normalize(value);
      json(file(), settings);
      return settings;
    },
    status() {
      clearTimeout(timeout);
      timeout = setTimeout(stop, 1800).unref();
      if (!process && Date.now() >= retryAt) start();
      return latest;
    },
    stop,
  };
}

module.exports = {controllerManager};
