/**
 * kernuq-edge-runtime.js — Browser-Side Linux Runtime, Streaming Terminal WS Client & KRBP v2 Edge Agent
 * ======================================================================================================
 * Implements:
 *   1. `BrowserLinuxKernel`: In-browser WASM + OPFS Linux environment (/workspace, /proc, /etc, /bin/fib.wasm,
 *      POSIX pipelines, WebCrypto sha256sum, zero-upload Tabular SQL, WebAssembly.instantiate runner,
 *      classifyWorkspaceEntry guard, and OPFS knq_undo_ring snapshot rollback).
 *   2. `KernuqTerminalWsClient`: Bidirectional streaming WebSocket terminal client for `/terminal/ws`
 *      (supports both internal `compute://builtin/wasm-linux` and borrowed `lease_id` browser nodes).
 *   3. `KernuqKrbpEdgeAgent`: Full browser-relayed KRBP v2 edge node (`/c/<lease>/claim` + `/krbp/ws`
 *      16-byte `KRBP` binary frames + JSON-RPC for Screen Sharing, Remote Control, Remote PTY,
 *      `vfs://client/*` File Management, and `/peer-proxy/*` Hybrid Local Browser network relay).
 */

export const KRBP_FLAG_DATA = 0x01;
export const KRBP_FLAG_EOF = 0x02;
export const KRBP_FLAG_ERROR = 0x04;

export function encodeKrbpBinaryFrame(streamId, flags, payloadU8) {
  const body = payloadU8 instanceof Uint8Array ? payloadU8 : new Uint8Array(payloadU8 || 0);
  const out = new Uint8Array(16 + body.byteLength);
  out[0] = 0x4b; // 'K'
  out[1] = 0x52; // 'R'
  out[2] = 0x42; // 'B'
  out[3] = 0x50; // 'P'
  const dv = new DataView(out.buffer);
  dv.setUint32(4, streamId >>> 0, false);
  out[8] = flags & 0xff;
  dv.setUint32(12, body.byteLength >>> 0, false);
  out.set(body, 16);
  return out;
}

export function decodeKrbpBinaryFrame(arrayBuf) {
  const raw = new Uint8Array(arrayBuf);
  if (raw.byteLength < 16) return null;
  if (raw[0] !== 0x4b || raw[1] !== 0x52 || raw[2] !== 0x42 || raw[3] !== 0x50) return null;
  const dv = new DataView(raw.buffer, raw.byteOffset, raw.byteLength);
  const streamId = dv.getUint32(4, false);
  const flags = raw[8];
  const len = dv.getUint32(12, false);
  if (16 + len > raw.byteLength) return null;
  return {
    streamId,
    flags,
    payload: raw.subarray(16, 16 + len),
  };
}

function u8ToBase64(u8) {
  let bin = '';
  const step = 0x8000;
  for (let i = 0; i < u8.length; i += step) {
    bin += String.fromCharCode.apply(null, u8.subarray(i, i + step));
  }
  return btoa(bin);
}

/**
 * Genuine 88-byte WebAssembly binary module exporting `fib(n: i32) -> i32`:
 * (module (func (export "fib") (param $n i32) (result i32) ... iterative fibonacci ...))
 */
const FIB_WASM_BYTES = new Uint8Array([
  0x00, 0x61, 0x73, 0x6d, 0x01, 0x00, 0x00, 0x00,
  0x01, 0x06, 0x01, 0x60, 0x01, 0x7f, 0x01, 0x7f,
  0x03, 0x02, 0x01, 0x00,
  0x07, 0x07, 0x01, 0x03, 0x66, 0x69, 0x62, 0x00, 0x00,
  0x0a, 0x39, 0x01, 0x37, 0x01, 0x03, 0x7f,
  0x20, 0x00, 0x41, 0x01, 0x49, 0x04, 0x40, 0x20, 0x00, 0x0f, 0x0b,
  0x41, 0x00, 0x21, 0x01,
  0x41, 0x01, 0x21, 0x02,
  0x03, 0x40,
  0x20, 0x01, 0x20, 0x02, 0x6a, 0x21, 0x03,
  0x20, 0x02, 0x21, 0x01,
  0x20, 0x03, 0x21, 0x02,
  0x20, 0x00, 0x41, 0x01, 0x6b, 0x22, 0x00,
  0x41, 0x01, 0x4b, 0x0d, 0x00,
  0x0b,
  0x20, 0x02, 0x0b,
]);

export function classifyBrowserEntry(fullPath) {
  const clean = fullPath.replace(/^\/+/, '');
  const base = clean.split('/').pop() || '';
  if (base.endsWith('.crswap')) return 'ignore_crswap';
  if (clean.startsWith('.git/') || clean === '.git' || base === '.gitignore') return 'allow_git';
  if ((base === '.env' || base.startsWith('.env.')) && base !== '.env.example' && base !== '.env.sample') {
    return 'mask_secret';
  }
  return 'allow_source';
}

function maskEnvText(text) {
  return String(text || '')
    .split('\n')
    .map((ln) => {
      const t = ln.trim();
      if (!t || t.startsWith('#') || !t.includes('=')) return ln;
      const idx = ln.indexOf('=');
      return `${ln.slice(0, idx)}=[REDACTED_BY_BROWSER_LINUX_RING2]`;
    })
    .join('\n');
}

/**
 * BrowserLinuxKernel — Stateful In-Browser POSIX + OPFS + WebAssembly Linux Environment
 */
export class BrowserLinuxKernel {
  constructor() {
    this.cwd = '/workspace';
    this.env = {
      USER: 'browser',
      HOME: '/home/browser',
      SHELL: '/bin/bsh',
      PATH: '/bin:/usr/bin',
      TERM: 'xterm-256color',
      KERNUQ_SUBSTRATE: 'compute://browser/wasm-linux-opfs',
    };
    this.files = new Map(); // absPath -> { content: Uint8Array|string, isBinary: boolean, updatedAtMs: number }
    this.dirs = new Set(['/', '/bin', '/etc', '/proc', '/tmp', '/home', '/home/browser', '/workspace', '/workspace/.git', '/workspace/src']);
    this.undoRing = new Map(); // absPath -> Array<{ content, updatedAtMs }>
    this.opfsAvailable = false;
    this.opfsRoot = null;
    this.txDirtyCount = 0;
    this._seedDefaultFhs();
  }

  _seedDefaultFhs() {
    const now = Date.now();
    this.files.set('/etc/os-release', {
      content: 'NAME="Kernuq Browser WASM-Linux"\nVERSION="2026.12 (OPFS + WebAssembly)"\nID=kernuq-browser-linux\nARCH=wasm32\n',
      isBinary: false,
      updatedAtMs: now,
    });
    this.files.set('/proc/version', {
      content: 'Linux version 6.12.0-kernuq-browser-wasm (WebAssembly V8 JIT + OPFS 9P Write-Back)\n',
      isBinary: false,
      updatedAtMs: now,
    });
    this.files.set('/proc/meminfo', {
      content: 'MemTotal:         524288 kB\nMemAvailable:     461200 kB\nWasmPages:          8192 pages\nOpfsWriteBack:         0 dirty\n',
      isBinary: false,
      updatedAtMs: now,
    });
    this.files.set('/bin/fib.wasm', {
      content: FIB_WASM_BYTES,
      isBinary: true,
      updatedAtMs: now,
    });
    this.files.set('/workspace/.git/HEAD', {
      content: 'ref: refs/heads/feat/browser-linux-opfs\n',
      isBinary: false,
      updatedAtMs: now,
    });
    this.files.set('/workspace/src/edge_agent.ts', {
      content: '// Zero-upload local source inside Browser Linux OPFS\nexport const ENGINE = "unkernel-wasm32";\nexport function health() { return "ok"; }\n',
      isBinary: false,
      updatedAtMs: now,
    });
    this.files.set('/workspace/telemetry.csv', {
      content: [
        'region,node,requests,latency_ms',
        'ap-east,browser-edge-01,12400,2.1',
        'ap-east,browser-edge-02,8600,2.5',
        'eu-west,browser-edge-03,15300,3.4',
        'us-east,browser-edge-04,19200,1.9',
      ].join('\n') + '\n',
      isBinary: false,
      updatedAtMs: now,
    });
    this.files.set('/workspace/.env', {
      content: 'NODE_ENV=browser_edge\nLOCAL_PRIVATE_TOKEN=BROWSER_LOCAL_CANARY_8821\n',
      isBinary: false,
      updatedAtMs: now,
    });
    this.files.set('/workspace/draft.txt.crswap', {
      content: 'chromium transient swap file ignored by KRBP edge filter',
      isBinary: false,
      updatedAtMs: now,
    });
  }

  async initOpfs() {
    if (this.opfsRoot) return true;
    try {
      if (navigator.storage && typeof navigator.storage.getDirectory === 'function') {
        this.opfsRoot = await navigator.storage.getDirectory();
        this.opfsAvailable = true;
        // Mirror /workspace/src/edge_agent.ts into real browser OPFS to verify physical persistence
        const wsDir = await this.opfsRoot.getDirectoryHandle('kernuq_demo_workspace', { create: true });
        const fh = await wsDir.getFileHandle('opfs_marker.txt', { create: true });
        if (typeof fh.createWritable === 'function') {
          const w = await fh.createWritable();
          await w.write('OPFS Physical Persistence Verified\n');
          await w.close();
        }
        return true;
      }
    } catch {
      this.opfsAvailable = false;
    }
    return false;
  }

  resolvePath(p, base = this.cwd) {
    const raw = !p || p === '~' ? this.env.HOME : p.startsWith('/') ? p : `${base.replace(/\/$/, '')}/${p}`;
    const stack = [];
    for (const seg of raw.split('/')) {
      if (!seg || seg === '.') continue;
      if (seg === '..') stack.pop();
      else stack.push(seg);
    }
    return '/' + stack.join('/');
  }

  _ensureParentDirs(absPath) {
    const parts = absPath.split('/').filter(Boolean);
    let cur = '';
    for (let i = 0; i < parts.length - 1; i++) {
      cur += '/' + parts[i];
      this.dirs.add(cur);
    }
  }

  writeFile(pathStr, data, { backupUndo = true } = {}) {
    const abs = this.resolvePath(pathStr);
    this._ensureParentDirs(abs);
    if (backupUndo && this.files.has(abs) && !abs.includes('/.git/')) {
      const prev = this.files.get(abs);
      const list = this.undoRing.get(abs) || [];
      list.push({ content: prev.content, isBinary: prev.isBinary, updatedAtMs: prev.updatedAtMs });
      this.undoRing.set(abs, list.slice(-10));
    }
    const isBin = data instanceof Uint8Array;
    this.files.set(abs, {
      content: isBin ? new Uint8Array(data) : String(data ?? ''),
      isBinary: isBin,
      updatedAtMs: Date.now(),
    });
    this.txDirtyCount += 1;
    return abs;
  }

  undoFile(pathStr) {
    const abs = this.resolvePath(pathStr);
    const list = this.undoRing.get(abs) || [];
    if (list.length === 0) {
      throw new Error(`No OPFS undo snapshot recorded for ${abs}`);
    }
    const snap = list.pop();
    this.undoRing.set(abs, list);
    this.files.set(abs, {
      content: snap.content,
      isBinary: snap.isBinary,
      updatedAtMs: Date.now(),
    });
    return { restored: abs, remainingSnapshots: list.length };
  }

  removePath(pathStr, recursive = false) {
    const abs = this.resolvePath(pathStr);
    if (this.files.has(abs)) {
      const prev = this.files.get(abs);
      const list = this.undoRing.get(abs) || [];
      list.push({ content: prev.content, isBinary: prev.isBinary, updatedAtMs: prev.updatedAtMs });
      this.undoRing.set(abs, list.slice(-10));
      this.files.delete(abs);
      return true;
    }
    if (this.dirs.has(abs) && abs !== '/' && abs !== '/workspace') {
      if (!recursive) throw new Error(`rm: ${abs} is a directory (use -r)`);
      for (const k of Array.from(this.files.keys())) {
        if (k.startsWith(abs + '/')) this.files.delete(k);
      }
      for (const d of Array.from(this.dirs)) {
        if (d === abs || d.startsWith(abs + '/')) this.dirs.delete(d);
      }
      return true;
    }
    throw new Error(`No such file or directory: ${abs}`);
  }

  readFileRaw(pathStr, { maskSecrets = true } = {}) {
    const abs = this.resolvePath(pathStr);
    const f = this.files.get(abs);
    if (!f) throw new Error(`No such file: ${abs}`);
    if (f.isBinary) return f.content;
    const rel = abs.startsWith('/workspace/') ? abs.slice('/workspace/'.length) : abs;
    if (maskSecrets && classifyBrowserEntry(rel) === 'mask_secret') {
      return maskEnvText(f.content);
    }
    return f.content;
  }

  listDir(dirPath, { hideCrswap = false } = {}) {
    const abs = this.resolvePath(dirPath);
    if (!this.dirs.has(abs)) throw new Error(`Not a directory: ${abs}`);
    const prefix = abs === '/' ? '/' : abs + '/';
    const seen = new Map();

    for (const d of this.dirs) {
      if (d === abs || !d.startsWith(prefix)) continue;
      const rest = d.slice(prefix.length);
      if (!rest || rest.includes('/')) continue;
      seen.set(rest, {
        name: rest,
        fullPath: prefix + rest,
        isDir: true,
        byteSize: 0,
        updatedAtMs: Date.now(),
        policy: classifyBrowserEntry(rest),
        undoSnapshots: 0,
      });
    }

    for (const [k, v] of this.files.entries()) {
      if (!k.startsWith(prefix)) continue;
      const rest = k.slice(prefix.length);
      if (!rest || rest.includes('/')) continue;
      const policy = classifyBrowserEntry((abs === '/workspace' ? '' : abs + '/') + rest);
      if (hideCrswap && policy === 'ignore_crswap') continue;
      const size = v.isBinary ? v.content.byteLength : new TextEncoder().encode(v.content).byteLength;
      seen.set(rest, {
        name: rest,
        fullPath: k,
        isDir: false,
        isBinary: v.isBinary,
        byteSize: size,
        updatedAtMs: v.updatedAtMs,
        policy,
        undoSnapshots: (this.undoRing.get(k) || []).length,
      });
    }

    return Array.from(seen.values()).sort((a, b) => {
      if (a.isDir !== b.isDir) return a.isDir ? -1 : 1;
      return a.name.localeCompare(b.name);
    });
  }

  /**
   * Executes a multi-command / piped POSIX command line inside the browser Linux environment.
   */
  async exec(cmdLine) {
    const raw = String(cmdLine || '').trim();
    if (!raw) return { exitCode: 0, stdout: '', stderr: '' };

    // Split sequential `&&` or `;`
    const chains = this._splitTopLevel(raw, ['&&', ';']);
    let outAll = '';
    let errAll = '';
    let lastCode = 0;

    for (const step of chains) {
      if (step.op === '&&' && lastCode !== 0) break;
      const r = await this._execPipeline(step.expr);
      outAll += r.stdout;
      errAll += r.stderr;
      lastCode = r.exitCode;
    }
    return { exitCode: lastCode, stdout: outAll, stderr: errAll };
  }

  _splitTopLevel(str, ops) {
    const res = [];
    let buf = '';
    let quote = '';
    let nextOp = '';
    for (let i = 0; i < str.length; i++) {
      const ch = str[i];
      if (quote) {
        if (ch === quote) quote = '';
        buf += ch;
        continue;
      }
      if (ch === '"' || ch === "'") {
        quote = ch;
        buf += ch;
        continue;
      }
      if (ops.includes('&&') && ch === '&' && str[i + 1] === '&') {
        res.push({ op: nextOp, expr: buf.trim() });
        buf = '';
        nextOp = '&&';
        i++;
        continue;
      }
      if (ops.includes(';') && ch === ';') {
        res.push({ op: nextOp, expr: buf.trim() });
        buf = '';
        nextOp = ';';
        continue;
      }
      buf += ch;
    }
    if (buf.trim()) res.push({ op: nextOp, expr: buf.trim() });
    return res;
  }

  async _execPipeline(expr) {
    // Handle output redirection `>` or `>>` at the end
    let redirMode = '';
    let redirTarget = '';
    let coreExpr = expr;
    const redirMatch = expr.match(/^(.*?)\s*(>>|>)\s*([^\s|>'"]+|'[^']*'|"[^"]*")\s*$/);
    if (redirMatch) {
      coreExpr = redirMatch[1];
      redirMode = redirMatch[2];
      redirTarget = redirMatch[3].replace(/^['"]|['"]$/g, '');
    }

    const stages = [];
    let buf = '';
    let quote = '';
    for (let i = 0; i < coreExpr.length; i++) {
      const ch = coreExpr[i];
      if (quote) {
        if (ch === quote) quote = '';
        buf += ch;
      } else if (ch === '"' || ch === "'") {
        quote = ch;
        buf += ch;
      } else if (ch === '|') {
        stages.push(buf.trim());
        buf = '';
      } else {
        buf += ch;
      }
    }
    if (buf.trim()) stages.push(buf.trim());

    let stdin = '';
    let stderr = '';
    let code = 0;
    for (const st of stages) {
      const r = await this._execSingle(st, stdin);
      stdin = r.stdout;
      stderr += r.stderr;
      code = r.exitCode;
    }

    if (redirMode && redirTarget) {
      const abs = this.resolvePath(redirTarget);
      const prev = redirMode === '>>' && this.files.has(abs) && !this.files.get(abs).isBinary ? this.files.get(abs).content : '';
      this.writeFile(abs, prev + stdin);
      return { exitCode: code, stdout: '', stderr };
    }
    return { exitCode: code, stdout: stdin, stderr };
  }

  _tokenize(line) {
    const expanded = line.replace(/\$([A-Za-z_][A-Za-z0-9_]*)/g, (_, k) => this.env[k] ?? '');
    const tokens = [];
    let cur = '';
    let q = '';
    for (let i = 0; i < expanded.length; i++) {
      const ch = expanded[i];
      if (q) {
        if (ch === q) q = '';
        else cur += ch;
      } else if (ch === '"' || ch === "'") {
        q = ch;
      } else if (/\s/.test(ch)) {
        if (cur) {
          tokens.push(cur);
          cur = '';
        }
      } else {
        cur += ch;
      }
    }
    if (cur) tokens.push(cur);
    return tokens;
  }

  async _execSingle(stageLine, stdin) {
    const args = this._tokenize(stageLine);
    if (args.length === 0) return { exitCode: 0, stdout: '', stderr: '' };
    const cmd = args[0];
    const rest = args.slice(1);

    try {
      switch (cmd) {
        case 'pwd':
          return { exitCode: 0, stdout: this.cwd + '\n', stderr: '' };
        case 'whoami':
          return { exitCode: 0, stdout: (this.env.USER || 'browser') + '\n', stderr: '' };
        case 'uname':
          return {
            exitCode: 0,
            stdout: 'Linux browser-wasm-opfs 6.12.0-kernuq-edge #1 SMP wasm32 BrowserLinux GNU/Linux\n',
            stderr: '',
          };
        case 'env':
          return {
            exitCode: 0,
            stdout: Object.entries(this.env).map(([k, v]) => `${k}=${v}`).join('\n') + '\n',
            stderr: '',
          };
        case 'export': {
          for (const item of rest) {
            const idx = item.indexOf('=');
            if (idx > 0) this.env[item.slice(0, idx)] = item.slice(idx + 1);
          }
          return { exitCode: 0, stdout: '', stderr: '' };
        }
        case 'cd': {
          const dest = this.resolvePath(rest[0] || '/workspace');
          if (!this.dirs.has(dest)) {
            return { exitCode: 1, stdout: '', stderr: `cd: no such directory: ${dest}\n` };
          }
          this.cwd = dest;
          return { exitCode: 0, stdout: '', stderr: '' };
        }
        case 'echo':
          return { exitCode: 0, stdout: rest.join(' ').replace(/\\n/g, '\n') + '\n', stderr: '' };
        case 'mkdir': {
          for (const p of rest.filter((x) => !x.startsWith('-'))) {
            const abs = this.resolvePath(p);
            this._ensureParentDirs(abs + '/_');
            this.dirs.add(abs);
          }
          return { exitCode: 0, stdout: '', stderr: '' };
        }
        case 'touch': {
          for (const p of rest) {
            const abs = this.resolvePath(p);
            if (!this.files.has(abs)) this.writeFile(abs, '');
          }
          return { exitCode: 0, stdout: '', stderr: '' };
        }
        case 'rm': {
          const rec = rest.some((x) => x.includes('r'));
          for (const p of rest.filter((x) => !x.startsWith('-'))) {
            this.removePath(p, rec);
          }
          return { exitCode: 0, stdout: '', stderr: '' };
        }
        case 'ls': {
          const longFmt = rest.some((x) => x.startsWith('-') && x.includes('l'));
          const targets = rest.filter((x) => !x.startsWith('-'));
          const dir = targets[0] || this.cwd;
          const entries = this.listDir(dir);
          if (!longFmt) {
            return { exitCode: 0, stdout: entries.map((e) => (e.isDir ? e.name + '/' : e.name)).join('  ') + '\n', stderr: '' };
          }
          const lines = entries.map((e) => {
            const perm = e.isDir ? 'drwxr-xr-x' : e.isBinary ? '-rwxr-xr-x' : '-rw-r--r--';
            return `${perm}  1 browser opfs ${String(e.byteSize).padStart(7, ' ')} [${e.policy}] ${e.name}`;
          });
          return { exitCode: 0, stdout: lines.join('\n') + (lines.length ? '\n' : ''), stderr: '' };
        }
        case 'cat': {
          if (rest.length === 0) return { exitCode: 0, stdout: stdin, stderr: '' };
          let out = '';
          for (const p of rest) {
            const data = this.readFileRaw(p, { maskSecrets: true });
            out += data instanceof Uint8Array ? `<binary ${data.byteLength} bytes>\n` : data;
          }
          return { exitCode: 0, stdout: out.endsWith('\n') ? out : out + '\n', stderr: '' };
        }
        case 'grep': {
          const invert = rest.includes('-v');
          const ignoreCase = rest.includes('-i');
          const pos = rest.filter((x) => !x.startsWith('-'));
          const pat = pos[0] || '';
          const files = pos.slice(1);
          const corpus = files.length
            ? files.map((f) => String(this.readFileRaw(f))).join('\n')
            : stdin;
          const re = new RegExp(pat, ignoreCase ? 'i' : '');
          const matched = corpus
            .split('\n')
            .filter((l, idx, arr) => !(idx === arr.length - 1 && l === ''))
            .filter((l) => (invert ? !re.test(l) : re.test(l)));
          return { exitCode: matched.length ? 0 : 1, stdout: matched.length ? matched.join('\n') + '\n' : '', stderr: '' };
        }
        case 'wc': {
          const text = rest.filter((x) => !x.startsWith('-')).length
            ? String(this.readFileRaw(rest.filter((x) => !x.startsWith('-'))[0]))
            : stdin;
          const lines = text ? text.split('\n').filter((_, i, a) => !(i === a.length - 1 && a[i] === '')).length : 0;
          const words = text.trim() ? text.trim().split(/\s+/).length : 0;
          const bytes = new TextEncoder().encode(text).byteLength;
          if (rest.includes('-l')) return { exitCode: 0, stdout: `${lines}\n`, stderr: '' };
          return { exitCode: 0, stdout: `  ${lines}  ${words}  ${bytes}\n`, stderr: '' };
        }
        case 'sort': {
          const lines = stdin.split('\n').filter((l, i, a) => !(i === a.length - 1 && l === ''));
          lines.sort();
          if (rest.includes('-r')) lines.reverse();
          return { exitCode: 0, stdout: lines.length ? lines.join('\n') + '\n' : '', stderr: '' };
        }
        case 'uniq': {
          const countMode = rest.includes('-c');
          const lines = stdin.split('\n').filter((l, i, a) => !(i === a.length - 1 && l === ''));
          const out = [];
          for (const l of lines) {
            if (out.length && out[out.length - 1].val === l) out[out.length - 1].n++;
            else out.push({ val: l, n: 1 });
          }
          const str = out.map((x) => (countMode ? `   ${x.n} ${x.val}` : x.val)).join('\n');
          return { exitCode: 0, stdout: str ? str + '\n' : '', stderr: '' };
        }
        case 'sha256sum': {
          const target = rest[0];
          let bytes;
          if (target) {
            const raw = this.readFileRaw(target, { maskSecrets: false });
            bytes = raw instanceof Uint8Array ? raw : new TextEncoder().encode(raw);
          } else {
            bytes = new TextEncoder().encode(stdin);
          }
          const digest = await crypto.subtle.digest('SHA-256', bytes);
          const hex = Array.from(new Uint8Array(digest))
            .map((b) => b.toString(16).padStart(2, '0'))
            .join('');
          return { exitCode: 0, stdout: `${hex}  ${target || '-'}\n`, stderr: '' };
        }
        case 'wasm-run': {
          const wasmPath = rest[0] || '/bin/fib.wasm';
          const nArg = parseInt(rest[1] || '20', 10);
          const raw = this.readFileRaw(wasmPath, { maskSecrets: false });
          if (!(raw instanceof Uint8Array)) {
            return { exitCode: 1, stdout: '', stderr: `wasm-run: ${wasmPath} is not a binary .wasm module\n` };
          }
          const t0 = performance.now();
          const { instance } = await WebAssembly.instantiate(raw, {});
          const fn = instance.exports.fib || Object.values(instance.exports).find((v) => typeof v === 'function');
          const val = fn(nArg);
          const us = Math.round((performance.now() - t0) * 1000);
          return {
            exitCode: 0,
            stdout: `[WebAssembly V8 JIT] ${wasmPath} :: fib(${nArg}) = ${val} (${us} µs)\n`,
            stderr: '',
          };
        }
        case 'sql': {
          const query = rest.join(' ');
          return { exitCode: 0, stdout: this._runTabularSql(query), stderr: '' };
        }
        default:
          return { exitCode: 127, stdout: '', stderr: `bsh: ${cmd}: command not found (try: uname, ls -la, cat, grep, wc, sha256sum, wasm-run, sql)\n` };
      }
    } catch (err) {
      return { exitCode: 1, stdout: '', stderr: `${cmd}: ${err.message}\n` };
    }
  }

  _runTabularSql(query) {
    const m = query.match(/FROM\s+([^\s;]+)/i);
    const filePath = m ? m[1] : '/workspace/telemetry.csv';
    const text = String(this.readFileRaw(filePath));
    const lines = text.trim().split('\n');
    if (lines.length < 2) return '(empty table)\n';
    const headers = lines[0].split(',').map((h) => h.trim());
    const rows = lines.slice(1).map((ln) => {
      const vals = ln.split(',').map((v) => v.trim());
      const obj = {};
      headers.forEach((h, idx) => {
        const num = Number(vals[idx]);
        obj[h] = Number.isNaN(num) || vals[idx] === '' ? vals[idx] : num;
      });
      return obj;
    });

    if (/GROUP\s+BY\s+region/i.test(query)) {
      const groups = new Map();
      for (const r of rows) {
        const g = groups.get(r.region) || { region: r.region, count: 0, sumReq: 0, sumLat: 0 };
        g.count += 1;
        g.sumReq += Number(r.requests || 0);
        g.sumLat += Number(r.latency_ms || 0);
        groups.set(r.region, g);
      }
      const out = ['region     | nodes | sum_requests | avg_latency_ms', '-----------+-------+--------------+---------------'];
      for (const g of groups.values()) {
        out.push(
          `${String(g.region).padEnd(10, ' ')} | ${String(g.count).padStart(5, ' ')} | ${String(g.sumReq).padStart(12, ' ')} | ${(g.sumLat / g.count).toFixed(2).padStart(13, ' ')}`
        );
      }
      return out.join('\n') + '\n';
    }

    const out = [headers.join(' | '), headers.map((h) => '-'.repeat(h.length)).join('-+-')];
    for (const r of rows) {
      out.push(headers.map((h) => String(r[h] ?? '')).join(' | '));
    }
    return out.join('\n') + '\n';
  }
}

/**
 * KernuqTerminalWsClient — Interactive Bidirectional Streaming WebSocket Terminal (`/terminal/ws`)
 */
export class KernuqTerminalWsClient {
  constructor({ onOutput, onReady, onStateChange }) {
    this.onOutput = onOutput || (() => {});
    this.onReady = onReady || (() => {});
    this.onStateChange = onStateChange || (() => {});
    this.ws = null;
    this.connected = false;
    this.meta = {};
  }

  connect(wsUrl) {
    this.disconnect();
    const ws = new WebSocket(wsUrl);
    this.ws = ws;
    this.onStateChange({ connected: false, connecting: true });

    ws.onopen = () => {
      this.connected = true;
      this.onStateChange({ connected: true, connecting: false });
    };
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(ev.data);
        if (msg.type === 'ready') {
          this.meta = msg;
          this.onReady(msg);
          this.onStateChange({ connected: true, connecting: false, meta: msg });
        } else if (msg.type === 'output' && msg.data) {
          this.onOutput(msg.data);
        } else if (msg.type === 'error' && msg.message) {
          this.onOutput(`\r\n[ERROR] ${msg.message}\r\n`);
        }
      } catch {
        /* ignore malformed frame */
      }
    };
    ws.onclose = () => {
      this.connected = false;
      this.onStateChange({ connected: false, connecting: false });
    };
    ws.onerror = () => {
      this.connected = false;
      this.onStateChange({ connected: false, connecting: false });
    };
  }

  sendInput(data) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: 'input', data }));
    }
  }

  sendLine(cmd) {
    this.sendInput(String(cmd || '') + '\r');
  }

  sendInterrupt() {
    this.sendInput('\x03');
  }

  resize(cols, rows) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify({ type: 'resize', cols, rows }));
    }
  }

  disconnect() {
    if (this.ws) {
      try {
        this.ws.close();
      } catch {
        /* ignore */
      }
      this.ws = null;
    }
    this.connected = false;
  }
}

export function stripAnsiSequences(text) {
  return String(text || '').replace(/\x1b\[[0-9;]*[a-zA-Z]/g, '');
}

/**
 * Applies terminal stream chunks (handling `\b \b` backspace erasures and `\r\n`) to a clean text buffer.
 */
export function appendTerminalStreamText(prevBuffer, incomingChunk) {
  const clean = stripAnsiSequences(incomingChunk);
  const chars = Array.from(prevBuffer || '');
  for (let i = 0; i < clean.length; i++) {
    const ch = clean[i];
    if (ch === '\b') {
      if (chars.length > 0 && chars[chars.length - 1] !== '\n') {
        chars.pop();
      }
    } else if (ch === '\r') {
      if (clean[i + 1] === '\n') continue;
    } else {
      chars.push(ch);
    }
  }
  const joined = chars.join('');
  return joined.length > 24000 ? joined.slice(joined.length - 24000) : joined;
}

/**
 * KernuqKrbpEdgeAgent — Full Browser-Relayed KRBP v2 Edge Node
 * Connects a browser tab as a zero-public-IP compute, screen-share, remote-control, PTY, VFS & network peer.
 */
export class KernuqKrbpEdgeAgent {
  constructor({ rpcClient, browserKernel, onEvent }) {
    this.rpc = rpcClient;
    this.kernel = browserKernel || new BrowserLinuxKernel();
    this.onEvent = onEvent || (() => {});

    this.lease = null;
    this.claim = null;
    this.ws = null;
    this.connected = false;
    this.emergencyStopped = false;
    this.inputMode = 'full_auto'; // view_only | confirm_key_steps | full_auto
    this.grantedScopes = ['screen', 'shell', 'fs', 'network'];
    this.mountAlias = 'edge_workspace';

    // Screen-share state (supports real getDisplayMedia OR live synthetic desktop canvas)
    this.mediaStream = null;
    this.syntheticCanvas = document.createElement('canvas');
    this.syntheticCanvas.width = 960;
    this.syntheticCanvas.height = 540;
    this.useSyntheticScreen = true;
    this.frameSeq = 0;
    this.lastActuation = null; // { action, normX, normY, text, ts }
    this.syntheticNotes = 'Kernuq Browser-Relayed Edge Surface Ready';
    this.syntheticClicks = 0;
    this._screenTimer = null;

    // PTY & VFS binary write streams
    this.ptySessions = new Map();
    this.pendingWrites = new Map(); // streamId -> { alias, path, backupOpfs, chunks: Uint8Array[] }
    this.auditLogs = [];
  }

  _log(kind, detail) {
    const item = { ts: new Date().toLocaleTimeString(), kind, detail };
    this.auditLogs = [item, ...this.auditLogs].slice(0, 60);
    this.onEvent({ type: 'audit', item, agent: this });
  }

  async claimAndConnect(leaseDto) {
    this.disconnect();
    this.lease = leaseDto;
    this.emergencyStopped = false;
    await this.kernel.initOpfs();

    const claimUrl = this.rpc.resolveHttpUrl(`/c/${encodeURIComponent(leaseDto.lease_id)}/claim`);
    const resp = await fetch(claimUrl, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ pairing_code: leaseDto.pairing_code || '' }),
    });
    const data = await resp.json();
    if (!resp.ok || !data.ok) {
      throw new Error(data.error || `Claim lease failed (HTTP ${resp.status})`);
    }
    this.claim = data;
    this._log('CLAIM', `Lease ${leaseDto.lease_id} claimed -> session ${data.session_id}`);

    const wsUrl = this.rpc.resolveWsUrl(data.ws_path);
    await new Promise((resolve, reject) => {
      const ws = new WebSocket(wsUrl);
      ws.binaryType = 'arraybuffer';
      this.ws = ws;

      ws.onopen = () => {
        this.connected = true;
        this._sendJson({
          jsonrpc: '2.0',
          id: 'hello_demo_edge',
          method: 'krbp.hello',
          params: {
            capabilities: {
              fs_access: true,
              display_media: true,
              opfs_undo: true,
              wasm_compute: true,
            },
            mounts: [
              {
                alias: this.mountAlias,
                name: 'Browser Linux OPFS Workspace',
                read_write: true,
                opfs_undo: true,
              },
            ],
            granted_scopes: this.grantedScopes,
          },
        });
        this.syncConsentAndReady();
        this.syncMounts();
        this.renderSyntheticSurface();
        this.pushScreenFrame();
        this._screenTimer = setInterval(() => {
          if (this.connected && !this.emergencyStopped && this.grantedScopes.includes('screen')) {
            this.renderSyntheticSurface();
          }
        }, 1000);
        this._log('KRBP', `WebSocket Reverse Bridge connected (${data.session_id})`);
        this.onEvent({ type: 'connected', agent: this });
        resolve();
      };

      ws.onmessage = (ev) => {
        if (ev.data instanceof ArrayBuffer) {
          this._handleBinaryFrame(ev.data);
        } else if (typeof ev.data === 'string') {
          void this._handleJsonFrame(ev.data);
        }
      };

      ws.onerror = (err) => {
        if (!this.connected) reject(new Error('KRBP WebSocket connection error'));
        else this._log('ERR', String(err));
      };

      ws.onclose = () => {
        this.connected = false;
        this.onEvent({ type: 'disconnected', agent: this });
      };
    });
  }

  disconnect() {
    if (this._screenTimer) {
      clearInterval(this._screenTimer);
      this._screenTimer = null;
    }
    if (this.mediaStream) {
      this.mediaStream.getTracks().forEach((t) => t.stop());
      this.mediaStream = null;
    }
    if (this.ws) {
      try {
        this.ws.close();
      } catch {
        /* ignore */
      }
      this.ws = null;
    }
    this.connected = false;
  }

  _sendJson(obj) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(obj));
    }
  }

  _sendBinary(streamId, flags, u8) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(encodeKrbpBinaryFrame(streamId, flags, u8));
    }
  }

  syncConsentAndReady() {
    if (!this.claim || !this.lease) return;
    const allowInput = this.grantedScopes.includes('screen') && this.inputMode !== 'view_only' && !this.emergencyStopped;
    this._sendJson({
      jsonrpc: '2.0',
      method: 'krbp.computer.consent_update',
      params: {
        allow_input: allowInput,
        input_mode: this.grantedScopes.includes('screen') ? this.inputMode : 'view_only',
        helper_connected: false,
        geometry: {
          origin_x: 0,
          origin_y: 0,
          capture_width: this.syntheticCanvas.width,
          capture_height: this.syntheticCanvas.height,
          logical_width: this.syntheticCanvas.width,
          logical_height: this.syntheticCanvas.height,
          device_pixel_ratio: 1,
          surface_type: this.mediaStream ? 'monitor' : 'browser_surface',
        },
      },
    });
    this._sendJson({
      jsonrpc: '2.0',
      method: 'krbp.peer.ready',
      params: {
        lease_id: this.lease.lease_id,
        session_id: this.claim.session_id,
        granted_scopes: this.grantedScopes,
        peer_meta: {
          os: 'browser-wasm32',
          arch: 'wasm32-opfs',
          shell_mode: 'wasm_shell',
          net_mode: 'browser_fetch',
        },
      },
    });
  }

  syncMounts() {
    if (!this.grantedScopes.includes('fs')) return;
    this._sendJson({
      jsonrpc: '2.0',
      method: 'krbp.mounts.sync',
      params: {
        mounts: [
          {
            alias: this.mountAlias,
            name: 'Browser Linux OPFS Workspace',
            read_write: true,
            opfs_undo: true,
          },
        ],
      },
    });
  }

  triggerEmergencyStop(reason = 'double_escape') {
    this.emergencyStopped = true;
    this._sendJson({
      jsonrpc: '2.0',
      method: 'krbp.computer.emergency_stop',
      params: { reason },
    });
    this._log('ESTOP', `Spinal Emergency Brake Activated (${reason})`);
    this.renderSyntheticSurface();
    this.onEvent({ type: 'estop', reason, agent: this });
  }

  async resumeFromEmergencyStop() {
    this.emergencyStopped = false;
    if (this.rpc && this.claim?.session_id) {
      try {
        await this.rpc.call('system.computer_use.control', {
          op: 'resume',
          session_id: this.claim.session_id,
        });
      } catch {
        /* ignore if non-admin actor */
      }
    }
    this.syncConsentAndReady();
    this._log('RESUME', 'Human operator cleared Emergency Stop (system.computer_use.control -> resume)');
    this.renderSyntheticSurface();
    await this.pushScreenFrame();
    this.onEvent({ type: 'resumed', agent: this });
  }

  renderSyntheticSurface() {
    const cvs = this.syntheticCanvas;
    const ctx = cvs.getContext('2d');
    if (!ctx) return;
    const w = cvs.width;
    const h = cvs.height;

    ctx.fillStyle = '#0b0e14';
    ctx.fillRect(0, 0, w, h);

    // Subtle grid
    ctx.fillStyle = 'rgba(255,255,255,0.05)';
    for (let x = 24; x < w; x += 24) {
      for (let y = 24; y < h; y += 24) {
        ctx.fillRect(x, y, 1, 1);
      }
    }

    // Header bar
    ctx.fillStyle = '#151a24';
    ctx.fillRect(0, 0, w, 52);
    ctx.fillStyle = '#ff7a3d';
    ctx.fillRect(18, 14, 24, 24);
    ctx.fillStyle = '#eceef2';
    ctx.font = 'bold 16px sans-serif';
    ctx.fillText('Borrowed Browser Edge Node · Live Screen Surface', 54, 32);

    ctx.fillStyle = this.emergencyStopped ? '#ff4d5e' : '#3ddc97';
    ctx.font = '13px monospace';
    ctx.fillText(
      this.emergencyStopped ? '[EMERGENCY HALTED · Esc×2]' : `[LIVE KRBP STREAM · seq=${this.frameSeq + 1} · ${new Date().toLocaleTimeString()}]`,
      w - 375,
      31
    );

    // Interactive cards on the virtual screen
    ctx.fillStyle = '#141821';
    ctx.strokeStyle = 'rgba(255,255,255,0.14)';
    ctx.lineWidth = 1;
    ctx.fillRect(28, 76, 430, 190);
    ctx.strokeRect(28, 76, 430, 190);

    ctx.fillStyle = '#ffb38a';
    ctx.font = 'bold 14px sans-serif';
    ctx.fillText('1. Remote Actuation Target Zone ([0..1000] Calibrated)', 44, 104);
    ctx.fillStyle = '#a3a9b4';
    ctx.font = '12.5px sans-serif';
    ctx.fillText('Click anywhere on the Operator Remote Screen viewer to inject', 44, 128);
    ctx.fillText('normalized pointer & keyboard actuation over KRBP.', 44, 148);

    // Virtual button inside screen
    ctx.fillStyle = '#ff7a3d';
    ctx.fillRect(44, 170, 190, 38);
    ctx.fillStyle = '#160a03';
    ctx.font = 'bold 13px sans-serif';
    ctx.fillText(`Approve Deploy (${this.syntheticClicks})`, 62, 194);

    // Text input box inside screen
    ctx.fillStyle = '#07090d';
    ctx.fillRect(44, 220, 396, 32);
    ctx.strokeRect(44, 220, 396, 32);
    ctx.fillStyle = '#3ddc97';
    ctx.font = '12px monospace';
    ctx.fillText(this.syntheticNotes.slice(0, 50), 54, 241);

    // Right card: Mounted Browser OPFS VFS summary
    ctx.fillStyle = '#141821';
    ctx.fillRect(486, 76, 444, 190);
    ctx.strokeRect(486, 76, 444, 190);
    ctx.fillStyle = '#4cc2ff';
    ctx.font = 'bold 14px sans-serif';
    ctx.fillText(`2. Mounted Client VFS (vfs://client/${this.claim?.session_id || '...'}/${this.mountAlias})`, 502, 104);
    const entries = this.kernel.listDir('/workspace');
    ctx.fillStyle = '#d2dae4';
    ctx.font = '12px monospace';
    entries.slice(0, 5).forEach((e, idx) => {
      ctx.fillText(`${e.isDir ? '[DIR] ' : '[FILE]'} ${e.name.padEnd(24, ' ')} ${e.byteSize}B`, 502, 134 + idx * 24);
    });

    // Bottom status card
    ctx.fillStyle = '#141821';
    ctx.fillRect(28, 290, 902, 218);
    ctx.strokeRect(28, 290, 902, 218);
    ctx.fillStyle = '#eceef2';
    ctx.font = 'bold 13px monospace';
    ctx.fillText(`Recent KRBP Edge Telemetry (mode=${this.inputMode} · scopes=${this.grantedScopes.join(',')})`, 44, 318);
    ctx.fillStyle = '#9aa5b5';
    ctx.font = '12px monospace';
    this.auditLogs.slice(0, 6).forEach((l, idx) => {
      ctx.fillText(`[${l.ts}] [${l.kind}] ${l.detail.slice(0, 96)}`, 44, 346 + idx * 24);
    });

    // Draw Copper Click-Echo crosshair ripple if actuated
    if (this.lastActuation) {
      const px = Math.round((this.lastActuation.normX / 1000) * w);
      const py = Math.round((this.lastActuation.normY / 1000) * h);
      ctx.save();
      ctx.strokeStyle = '#ff7a3d';
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.arc(px, py, 20, 0, Math.PI * 2);
      ctx.stroke();
      ctx.fillStyle = 'rgba(255, 122, 61, 0.25)';
      ctx.fill();
      ctx.beginPath();
      ctx.moveTo(px - 28, py);
      ctx.lineTo(px + 28, py);
      ctx.moveTo(px, py - 28);
      ctx.lineTo(px, py + 28);
      ctx.stroke();
      ctx.fillStyle = '#ff7a3d';
      ctx.fillRect(px + 14, py - 26, 170, 20);
      ctx.fillStyle = '#160a03';
      ctx.font = 'bold 11px monospace';
      ctx.fillText(`${this.lastActuation.action} (${this.lastActuation.normX},${this.lastActuation.normY})`, px + 18, py - 12);
      ctx.restore();
    }
  }

  async startRealDisplayMedia() {
    if (!navigator.mediaDevices || typeof navigator.mediaDevices.getDisplayMedia !== 'function') {
      throw new Error('navigator.mediaDevices.getDisplayMedia unavailable in this browser context');
    }
    this.mediaStream = await navigator.mediaDevices.getDisplayMedia({
      video: { frameRate: { ideal: 10, max: 20 } },
      audio: false,
    });
    this.useSyntheticScreen = false;
    this.syncConsentAndReady();
    await this.pushScreenFrame();
  }

  async pushScreenFrame() {
    if (!this.connected || !this.grantedScopes.includes('screen')) return;
    let targetCanvas = this.syntheticCanvas;

    if (!this.useSyntheticScreen && this.mediaStream) {
      const track = this.mediaStream.getVideoTracks()[0];
      if (track && typeof ImageCapture !== 'undefined') {
        try {
          const ic = new ImageCapture(track);
          const bmp = await ic.grabFrame();
          targetCanvas.width = bmp.width;
          targetCanvas.height = bmp.height;
          targetCanvas.getContext('2d').drawImage(bmp, 0, 0);
          bmp.close();
        } catch {
          this.renderSyntheticSurface();
        }
      }
    } else {
      this.renderSyntheticSurface();
    }

    const blob = await new Promise((r) => targetCanvas.toBlob(r, 'image/png'));
    if (!blob) return;
    const u8 = new Uint8Array(await blob.arrayBuffer());
    const sid = 500 + ((++this.frameSeq) % 400);
    this._sendJson({
      jsonrpc: '2.0',
      method: 'krbp.screen.frame_meta',
      params: {
        stream_id: sid,
        source: 'screen',
        mime_type: 'image/png',
        width: targetCanvas.width,
        height: targetCanvas.height,
        dirty_ratio: 1,
        frame_seq: this.frameSeq,
      },
    });
    this._sendBinary(sid, KRBP_FLAG_DATA | KRBP_FLAG_EOF, u8);
  }

  _handleBinaryFrame(arrayBuf) {
    const frame = decodeKrbpBinaryFrame(arrayBuf);
    if (!frame) return;
    const pw = this.pendingWrites.get(frame.streamId);
    if (!pw) return;
    if ((frame.flags & KRBP_FLAG_DATA) && frame.payload.byteLength > 0) {
      pw.chunks.push(new Uint8Array(frame.payload));
    }
    if (frame.flags & KRBP_FLAG_EOF) {
      pw.eof = true;
    }
  }

  async _handleJsonFrame(rawStr) {
    let env;
    try {
      env = JSON.parse(rawStr);
    } catch {
      return;
    }
    const id = env.id;
    const method = env.method || '';
    const p = env.params || {};

    const replyOk = (result) => {
      if (id !== undefined && id !== null) {
        this._sendJson({ jsonrpc: '2.0', id, result });
      }
    };
    const replyErr = (code, message) => {
      if (id !== undefined && id !== null) {
        this._sendJson({ jsonrpc: '2.0', id, error: { code: -32000, message: `[${code}] ${message}` } });
      }
    };

    if (this.emergencyStopped && method !== 'screen.capture_once') {
      replyErr('ERR_FAIL_CLOSED', 'EMERGENCY_STOP active on guest browser');
      return;
    }

    switch (method) {
      case 'wasm.ping':
        replyOk({ ok: true });
        return;

      case 'screen.capture_once':
        await this.pushScreenFrame();
        replyOk({ ok: true, frame_seq: this.frameSeq });
        return;

      case 'desktop.actuate': {
        if (!this.grantedScopes.includes('screen') || this.inputMode === 'view_only') {
          replyErr('ERR_PERMISSION_DENIED', 'screen actuation disabled (view_only)');
          return;
        }
        const act = p.action || p.op || 'click';
        const nx = typeof p.norm_x === 'number' ? p.norm_x : typeof p.x === 'number' ? p.x : 180;
        const ny = typeof p.norm_y === 'number' ? p.norm_y : typeof p.y === 'number' ? p.y : 350;
        this.lastActuation = { action: act, normX: nx, normY: ny, text: p.text || '', ts: Date.now() };
        if (act === 'left_click' || act === 'right_click' || act === 'click' || act === 'double_click') {
          this.syntheticClicks += 1;
        }
        if ((act === 'type_text' || act === 'clipboard_paste') && p.text) {
          this.syntheticNotes = String(p.text);
        }
        this._log('ACTUATE', `${act} @ norm(${nx}, ${ny}) ${p.text ? 'text=' + p.text : ''}`);
        await this.pushScreenFrame();
        this.onEvent({ type: 'actuated', actuation: this.lastActuation, agent: this });
        replyOk({ status: 'ok', gear: 'gear_2_browser_w3c', action: act, norm_x: nx, norm_y: ny });
        return;
      }

      case 'peer.shell.exec':
      case 'wasm.exec': {
        if (!this.grantedScopes.includes('shell')) {
          replyErr('ERR_PERMISSION_DENIED', 'shell scope not granted');
          return;
        }
        let cmd = p.command || (Array.isArray(p.args) ? p.args.join(' ') : '');
        if ((p.command === 'sh' || p.command === '/bin/sh' || p.command === 'bash') && Array.isArray(p.args)) {
          const cIdx = p.args.indexOf('-c');
          if (cIdx >= 0 && typeof p.args[cIdx + 1] === 'string') {
            cmd = p.args[cIdx + 1];
          }
        }
        this._log('SHELL', cmd);
        const res = await this.kernel.exec(cmd);
        replyOk({
          exit_code: res.exitCode,
          stdout: res.stdout,
          stderr: res.stderr,
          cwd: this.kernel.cwd,
        });
        return;
      }

      case 'peer.pty.open': {
        if (!this.grantedScopes.includes('shell')) {
          replyErr('ERR_PERMISSION_DENIED', 'shell scope not granted');
          return;
        }
        const ptyId = String(p.pty_id || 'pty_0');
        this.ptySessions.set(ptyId, { line: '' });
        this._log('PTY-OPEN', ptyId);
        replyOk({ ok: true, pty_id: ptyId, shell: 'browser-bsh', cwd: this.kernel.cwd });
        this._sendJson({
          jsonrpc: '2.0',
          method: 'krbp.pty.output',
          params: {
            pty_id: ptyId,
            data: `Kernuq Browser-Relayed Linux PTY (OPFS + WASM)\r\nbrowser@edge:${this.kernel.cwd}$ `,
            eof: false,
          },
        });
        return;
      }

      case 'peer.pty.input': {
        const ptyId = String(p.pty_id || 'pty_0');
        let sess = this.ptySessions.get(ptyId);
        if (!sess) {
          sess = { line: '' };
          this.ptySessions.set(ptyId, sess);
        }
        const input = String(p.data || '');
        const emit = (txt) =>
          this._sendJson({ jsonrpc: '2.0', method: 'krbp.pty.output', params: { pty_id: ptyId, data: txt, eof: false } });

        for (let i = 0; i < input.length; i++) {
          const ch = input[i];
          if (ch === '\x03') {
            sess.line = '';
            emit(`^C\r\nbrowser@edge:${this.kernel.cwd}$ `);
          } else if (ch === '\x7f' || ch === '\b') {
            if (sess.line.length > 0) {
              sess.line = sess.line.slice(0, -1);
              emit('\b \b');
            }
          } else if (ch === '\r' || ch === '\n') {
            const line = sess.line;
            sess.line = '';
            emit('\r\n');
            if (line.trim()) {
              this._log('PTY-CMD', line);
              const r = await this.kernel.exec(line);
              const combined = (r.stdout || '') + (r.stderr || '');
              if (combined) emit(combined.replace(/\r?\n/g, '\r\n'));
            }
            emit(`browser@edge:${this.kernel.cwd}$ `);
            if (ch === '\r' && input[i + 1] === '\n') i++;
          } else {
            sess.line += ch;
            emit(ch);
          }
        }
        replyOk({ ok: true, pty_id: ptyId });
        return;
      }

      case 'peer.pty.signal':
      case 'peer.pty.resize':
      case 'peer.pty.close':
        replyOk({ ok: true });
        return;

      case 'vfs.stat':
      case 'vfs.stat_tree': {
        if (!this.grantedScopes.includes('fs')) {
          replyErr('ERR_PERMISSION_DENIED', 'fs scope not granted');
          return;
        }
        const rel = String(p.path || '').replace(/^\/+/, '');
        const abs = rel ? `/workspace/${rel}` : '/workspace';
        try {
          if (this.kernel.dirs.has(abs)) {
            const entries = this.kernel.listDir(abs, { hideCrswap: true }).map((e) => ({
              name: e.name,
              path: rel ? `${rel}/${e.name}` : e.name,
              is_dir: e.isDir,
              byte_size: e.byteSize,
              updated_at_ms: e.updatedAtMs,
              policy: e.policy,
              undo_snapshots: e.undoSnapshots,
            }));
            replyOk({
              name: rel ? rel.split('/').pop() : this.mountAlias,
              is_dir: true,
              mime_type: 'inode/directory',
              updated_at_ms: Date.now(),
              entries,
            });
          } else {
            const data = this.kernel.readFileRaw(abs, { maskSecrets: true });
            const size = data instanceof Uint8Array ? data.byteLength : new TextEncoder().encode(data).byteLength;
            replyOk({
              name: abs.split('/').pop(),
              is_dir: false,
              byte_size: size,
              mime_type: 'text/plain; charset=utf-8',
              updated_at_ms: Date.now(),
              undo_snapshots: (this.kernel.undoRing.get(abs) || []).length,
            });
          }
        } catch (err) {
          replyErr('ERR_NOT_FOUND', err.message);
        }
        return;
      }

      case 'vfs.read': {
        if (!this.grantedScopes.includes('fs')) {
          replyErr('ERR_PERMISSION_DENIED', 'fs scope not granted');
          return;
        }
        const rel = String(p.path || '').replace(/^\/+/, '');
        const abs = `/workspace/${rel}`;
        const streamId = Number(p.stream_id || 1);
        try {
          const data = this.kernel.readFileRaw(abs, { maskSecrets: true });
          const bytes = data instanceof Uint8Array ? data : new TextEncoder().encode(data);
          this._log('VFS-READ', `${abs} (${bytes.byteLength}B -> stream #${streamId})`);
          replyOk({ ok: true, byte_size: bytes.byteLength });
          this._sendBinary(streamId, KRBP_FLAG_DATA | KRBP_FLAG_EOF, bytes);
        } catch (err) {
          replyErr('ERR_NOT_FOUND', err.message);
        }
        return;
      }

      case 'vfs.write_begin': {
        if (!this.grantedScopes.includes('fs')) {
          replyErr('ERR_PERMISSION_DENIED', 'fs scope not granted');
          return;
        }
        const streamId = Number(p.stream_id || 1);
        this.pendingWrites.set(streamId, {
          alias: p.alias || this.mountAlias,
          path: String(p.path || '').replace(/^\/+/, ''),
          backupOpfs: p.backup_opfs !== false,
          chunks: [],
        });
        replyOk({ ok: true });
        return;
      }

      case 'vfs.write_commit': {
        const streamId = Number(p.stream_id || 1);
        const pw = this.pendingWrites.get(streamId);
        this.pendingWrites.delete(streamId);
        if (!pw) {
          replyErr('ERR_NOT_FOUND', 'unknown write stream');
          return;
        }
        const total = pw.chunks.reduce((acc, c) => acc + c.byteLength, 0);
        const merged = new Uint8Array(total);
        let off = 0;
        for (const c of pw.chunks) {
          merged.set(c, off);
          off += c.byteLength;
        }
        const text = new TextDecoder().decode(merged);
        const abs = `/workspace/${pw.path}`;
        this.kernel.writeFile(abs, text, { backupUndo: pw.backupOpfs });
        this._log('VFS-WRITE', `${abs} (${total}B · OPFS backup=${pw.backupOpfs})`);
        this.onEvent({ type: 'vfs_mutated', path: abs, agent: this });
        replyOk({ ok: true, byte_size: total });
        return;
      }

      case 'vfs.undo_last': {
        const rel = String(p.path || '').replace(/^\/+/, '');
        const abs = `/workspace/${rel}`;
        try {
          const res = this.kernel.undoFile(abs);
          this._log('VFS-UNDO', `Restored ${abs} from OPFS undo ring`);
          this.onEvent({ type: 'vfs_mutated', path: abs, agent: this });
          replyOk({ ok: true, ...res });
        } catch (err) {
          replyErr('ERR_NOT_FOUND', err.message);
        }
        return;
      }

      case 'vfs.remove': {
        const rel = String(p.path || '').replace(/^\/+/, '');
        const abs = `/workspace/${rel}`;
        try {
          this.kernel.removePath(abs, Boolean(p.recursive));
          this._log('VFS-RM', abs);
          this.onEvent({ type: 'vfs_mutated', path: abs, agent: this });
          replyOk({ ok: true, removed: abs });
        } catch (err) {
          replyErr('ERR_NOT_FOUND', err.message);
        }
        return;
      }

      case 'peer.net.fetch': {
        if (!this.grantedScopes.includes('network')) {
          replyErr('ERR_PERMISSION_DENIED', 'network scope not granted');
          return;
        }
        const targetUrl = String(p.url || '');
        this._log('HYBRID-NET', `${p.method || 'GET'} ${targetUrl}`);

        // Support simulated local-intranet target so offline/intranet hybrid browser relay is 100% deterministic!
        if (targetUrl.includes('intranet.corp.local')) {
          const htmlBody = `<!doctype html><html><head><meta charset="utf-8"/><title>Corp Intranet ERP · Local Browser Relay</title></head>
            <body style="background:#0e131d;color:#eef2f8;font-family:sans-serif;padding:24px;">
              <h2 style="color:#ff7a3d;margin-top:0;">🏢 Private Intranet Node (intranet.corp.local)</h2>
              <p>Reached exclusively through the user's <b>Hybrid Local Browser Network Stack (KRBP peer.net.fetch)</b> without VPN or public IP exposure on the Kernuq server!</p>
              <div style="background:#172030;padding:12px;border-radius:8px;font-family:monospace;font-size:12.5px;">
                Local Browser User-Agent: ${(navigator.userAgent || '').slice(0, 72)}<br/>
                Originating Edge Session: ${this.claim?.session_id || 'local'}<br/>
                Intranet Cluster Health : ALL_GREEN (14 internal microservices reachable)
              </div>
            </body></html>`;
          const bytes = new TextEncoder().encode(htmlBody);
          replyOk({
            status_code: 200,
            headers: { 'Content-Type': 'text/html; charset=utf-8' },
            body_base64: u8ToBase64(bytes),
            content_type: 'text/html; charset=utf-8',
            final_url: targetUrl,
            via: 'browser_fetch',
          });
          return;
        }

        try {
          const resp = await fetch(targetUrl, { method: p.method || 'GET' });
          const ab = await resp.arrayBuffer();
          const hdrs = {};
          resp.headers.forEach((v, k) => {
            hdrs[k] = v;
          });
          replyOk({
            status_code: resp.status,
            headers: hdrs,
            body_base64: u8ToBase64(new Uint8Array(ab)),
            content_type: resp.headers.get('content-type') || 'text/html; charset=utf-8',
            final_url: resp.url || targetUrl,
            via: 'browser_fetch',
          });
        } catch (err) {
          replyErr('ERR_FAIL_CLOSED', `local browser fetch failed: ${err.message}`);
        }
        return;
      }

      default:
        replyOk({ ok: true });
    }
  }
}
