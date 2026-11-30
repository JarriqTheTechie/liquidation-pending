const { randomUUID } = require('node:crypto');
const readline = require('node:readline');

// One bounded stream belongs to one child. Late messages from a closed
// playtest must never appear as state or commands for its successor.
class RuleDebugger {
  constructor() {
    this.sequence = 0;
    this.reset();
  }
  reset() {
    this.session = null;
    this.proc = null;
    this.entries = [];
    this.animation = [];
    this.animationBytes = 0;
    this.adventure = [];
    this.adventureBytes = 0;
    this.paused = false;
    this.state = {};
    this.bytes = 0;
  }
  attach(proc) {
    this.reset();
    this.session = randomUUID();
    this.proc = proc;
    proc.stdin.on('error', () => {});
    const lines = readline.createInterface({ input: proc.stdout, crlfDelay: Infinity });
    lines.on('line', (line) => {
      if (this.proc !== proc || !line.startsWith('STUDIO_RULE ') || line.length > 1024 * 1024) return;
      let packet;
      try {
        packet = JSON.parse(line.slice('STUDIO_RULE '.length));
      } catch {
        return;
      }
      if (packet?.type === 'adventure') {
        this.adventure.push({row:{...packet,serial:++this.sequence},size:line.length});
        this.adventureBytes+=line.length;
        while (this.adventure.length>512 || this.adventureBytes>4*1024*1024)
          this.adventureBytes-=this.adventure.shift().size;
        return;
      }
      if (packet?.type === 'animation') {
        const row = {...packet,transition:packet.id,serial:++this.sequence};
        this.animation.push({row,size:line.length});
        this.animationBytes += line.length;
        while (this.animation.length > 256 || this.animationBytes > 4*1024*1024)
          this.animationBytes -= this.animation.shift().size;
        return;
      }
      if (!packet || !['trace', 'debug'].includes(packet.type)) return;
      if (typeof packet.paused === 'boolean') this.paused = packet.paused;
      if (packet.state) this.state = packet.state;
      this.entries.push({ payload: { ...packet, serial: ++this.sequence }, size: line.length });
      this.bytes += line.length;
      while (this.entries.length > 768 || this.bytes > 6 * 1024 * 1024)
        this.bytes -= this.entries.shift().size;
    });
    proc.once('close', () => {
      if (this.proc === proc) {
        this.proc = null;
        this.paused = false;
      }
    });
  }
  snapshot({ after = 0 } = {}) {
    return {
      session: this.session,
      live: !!this.proc,
      paused: this.paused,
      state: this.state,
      serial: this.sequence,
      entries: this.entries.filter((e) => e.payload.serial > after).map((e) => e.payload),
    };
  }
  animationSnapshot({after=0} = {}) {
    return {session:this.session,live:!!this.proc,serial:this.sequence,
      entries:this.animation.filter(item=>item.row.serial>after).map(item=>item.row)};
  }
  adventureSnapshot({after=0} = {}) {
    return {session:this.session,live:!!this.proc,serial:this.sequence,
      entries:this.adventure.filter(item=>item.row.serial>after).map(item=>item.row)};
  }
  command({ command, ids, session }) {
    if (!this.proc || this.proc.killed || (session && session !== this.session))
      throw Error('This rule playtest has ended.');
    if (!['pause', 'resume', 'stepTick', 'stepRule', 'breakpoints', 'state'].includes(command))
      throw Error('Unknown debugger command.');
    if (ids !== undefined && (!Array.isArray(ids) || ids.some((id) => typeof id !== 'string')))
      throw Error('Expected rule IDs.');
    this.proc.stdin.write(JSON.stringify({ command, ids }) + '\n');
    return true;
  }
}
module.exports = { RuleDebugger };
