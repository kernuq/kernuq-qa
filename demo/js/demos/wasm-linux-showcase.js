/**
 * wasm-linux-showcase.js — Batch 1 Flagship Capability Reference Showcase
 * =======================================================================
 * Exercises all 5 WASM-Linux & L3 VNC Workstation runtime modes against a live
 * running `kernuq` instance:
 *   1. Mode 1 (`wasm_linux_only` / Tier 1 `wasm_posix`): Pure WASI-POSIX Linux container (`wazero` + `posixbox`),
 *      interactive terminal, 4 geek playbooks (POSIX pipeline, pure-Go gitkern, diff/patch/tar, Ring-2 security redlines),
 *      and live synthetic Linux FHS browser & file editor.
 *   2. Mode 3B (`exoskeleton_headless`): 0MB desktop-default isolated Chrome + Go CDP-to-RFB 003.008 VNC canvas,
 *      direct mouse/keyboard/clipboard, 3s Human Courtesy Yield Lock, Scale-to-Zero Freeze/Wake/Keep-Awake,
 *      Dual-Brain `@e1` AXTree semantic actuation with Copper Ghost Cursor, Chrome->Linux Downloads bridge,
 *      and QR/2FA HITL compliance takeover & handback (`sandbox.resume_hitl`).
 *   3. Mode 3A (`alpine_xvnc`): 168MB headless-server Alpine 3.21 + TigerVNC Xvnc + JWM micro-desktop probe &
 *      live Ring-0 `Fail-Closed` guard verification when `vnc.sock` is absent.
 *   4. Mode 2 (`wasm_linux_vm` / Tier 2 `unkernel`): Browser same-origin isolated `/_knq_wasm/vm_host.html`
 *      (`COOP/COEP` pod isolation + HTTP `206` Range probe) & local directory zero-upload edge DevBox (`fs_grep`/`fs_glob`).
 *   5. Auto & SDK Reference (`auto_exoskeleton_first`): Live `sandbox.runtimes` catalog matrix, multi-tenant actor
 *      seat switcher (Loopback Owner vs provisioned employee `demo_wasm_actor`), and copyable JS/RPC/CLI integration code.
 */
import { t, getLang } from '../i18n.js';
import { KernuqRfbVncClient, mapDomKeyToX11Keysym } from '../kernuq-sdk.js';

function esc(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');
}

function encodeUtf8Base64(str) {
  const bytes = new TextEncoder().encode(str);
  let bin = '';
  for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
  return btoa(bin);
}

/**
 * Mirrors Kernuq's `classifyWorkspaceEntry` policy (`krbpUnkernelVm.ts`):
 * - Allows `.git/**`, `.gitignore`, `.github/**`, `.env.example`, `.env.sample`
 * - Blocks Chromium `*.crswap` temporary write files
 * - Masks `.env` / `.env.*` secret values before sending to Agent context
 */
export function classifyEdgeWorkspaceEntry(relPath) {
  const name = relPath.split('/').pop() || '';
  if (name.endsWith('.crswap')) {
    return { action: 'ignore_crswap', badge: 'err', detail: 'Blocked Chromium .crswap temp artifact' };
  }
  if (relPath === '.git' || relPath.startsWith('.git/') || name === '.gitignore' || relPath.startsWith('.github/')) {
    return { action: 'allow_git', badge: 'info', detail: 'Allowed engineering VCS metadata' };
  }
  if ((name === '.env' || name.startsWith('.env.')) && name !== '.env.example' && name !== '.env.sample') {
    return { action: 'mask_secret', badge: 'warn', detail: 'Ring-0 secret values auto-masked' };
  }
  return { action: 'allow_source', badge: 'ok', detail: 'Zero-upload edge readable/writable' };
}

function maskDotEnvContent(raw) {
  return raw
    .split('\n')
    .map((line) => {
      const trimmed = line.trim();
      if (!trimmed || trimmed.startsWith('#') || !trimmed.includes('=')) return line;
      const idx = line.indexOf('=');
      return `${line.slice(0, idx)}=[REDACTED_BY_KERNUQ_EDGE_GUARD]`;
    })
    .join('\n');
}

export class WasmLinuxShowcase {
  constructor({ rootEl, rpcClient, onGlobalStatus }) {
    this.rootEl = rootEl;
    this.rpc = rpcClient;
    this.onGlobalStatus = onGlobalStatus || (() => {});

    this.activeTab = 'mode_posix'; // mode_posix | mode_3b | mode_3a | mode_tier2_vm | mode_auto_matrix
    this.workstation = null;
    this.runtimesInfo = null;
    this.busy = false;
    this.flashMsg = '';
    this.flashTone = 'info';

    // Mode 1: POSIX Terminal & FHS state
    this.termHistory = [];
    this.cmdHistory = [];
    this.cmdHistIdx = -1;
    this.fhsDir = '/workspace';
    this.fhsEntries = [];
    this.editFilePath = '/workspace/demo_note.txt';
    this.editFileContent = 'Kernuq WASM-POSIX Linux Unified Harness\nZero host shell dialect drift.\n';

    // Mode 3B / 3A: RFB VNC & Dual-Brain AXTree state
    this.vnc = null;
    this.vncState = { connected: false, connecting: false, width: 1280, height: 800, framesReceived: 0, bytesReceived: 0 };
    this.ghostCursor = null;
    this.yieldUntilMs = 0;
    this.navUrl = 'https://example.com';
    this.axSnapshot = null;
    this.browserTabs = [];
    this.pointerMask = 0;
    this.mode3aProbeReceipt = null;

    // Mode 2 (Tier 2): Browser Same-Origin unkernel Pod & Edge DevBox state
    this.wasmPodProbe = null;
    this.edgeFiles = [];
    this.edgeMountName = '';
    this.edgeQuery = 'SubstrateWASMLinux';
    this.edgeOutput = '';

    // Mode 5: Actor RBAC seat state
    this.activeActorLabel = 'Loopback Owner (group_owner)';

    this._yieldTimer = setInterval(() => {
      if (this.yieldUntilMs > 0 && Date.now() >= this.yieldUntilMs) {
        this.yieldUntilMs = 0;
        this._updateYieldBadge();
      }
    }, 250);
  }

  destroy() {
    clearInterval(this._yieldTimer);
    if (this.vnc) this.vnc.disconnect();
  }

  setFlash(msg, tone = 'info') {
    this.flashMsg = msg;
    this.flashTone = tone;
    this.render();
  }

  async bootstrap() {
    await Promise.all([this.refreshRuntimes(), this.refreshWorkstation()]);
    if (this.termHistory.length === 0) {
      await this.execCommand('uname -a && pwd && ls -la /');
    }
    await this.refreshFhsDir(this.fhsDir);
    this.render();
  }

  async refreshRuntimes() {
    try {
      this.runtimesInfo = await this.rpc.call('sandbox.runtimes', {});
    } catch (err) {
      this.flashMsg = err.message;
      this.flashTone = 'err';
    }
  }

  async refreshWorkstation() {
    try {
      this.workstation = await this.rpc.call('sandbox.get', {});
      this.onGlobalStatus({ workstation: this.workstation, runtimes: this.runtimesInfo });
      this._syncVncConnection();
    } catch (err) {
      this.flashMsg = err.message;
      this.flashTone = 'err';
    }
  }

  _syncVncConnection() {
    const wks = this.workstation;
    const shouldStream =
      (this.activeTab === 'mode_3b' || this.activeTab === 'mode_3a') &&
      wks &&
      (wks.lifecycle_state === 'running' || wks.lifecycle_state === 'awaiting_human_vnc');

    if (!shouldStream) {
      if (this.vnc && (this.vnc.connected || this.vnc.connecting)) {
        this.vnc.disconnect();
      }
      return;
    }

    if (this.vnc && (this.vnc.connected || this.vnc.connecting)) {
      const cvs = this.rootEl.querySelector('#demo-vnc-canvas');
      if (cvs) this.vnc.setCanvas(cvs);
      return;
    }

    void this.connectLiveVnc();
  }

  async connectLiveVnc() {
    try {
      const tk = await this.rpc.call('sandbox.issue_vnc_ticket', {});
      if (tk?.workstation) this.workstation = tk.workstation;
      const wsPath = tk.websocket_path || `/rpc/ws/vnc/${tk.ticket}`;
      const wsUrl = this.rpc.resolveWsUrl(wsPath);

      if (!this.vnc) {
        this.vnc = new KernuqRfbVncClient({
          canvas: this.rootEl.querySelector('#demo-vnc-canvas'),
          onStateChange: (st) => {
            this.vncState = st;
            this._updateVncHudDom();
          },
          onGhostCursor: (g) => {
            this.ghostCursor = g;
            this._updateGhostCursorDom();
          },
        });
      } else {
        this.vnc.setCanvas(this.rootEl.querySelector('#demo-vnc-canvas'));
      }
      this.vnc.connectWithTicketUrl(
        wsUrl,
        this.workstation?.viewport_width || 1280,
        this.workstation?.viewport_height || 800
      );
    } catch (err) {
      this.setFlash(`VNC Ticket Error: ${err.message}`, 'err');
    }
  }

  _markHumanYield() {
    this.yieldUntilMs = Date.now() + 3000;
    this._updateYieldBadge();
  }

  _updateYieldBadge() {
    const el = this.rootEl.querySelector('#vnc-yield-pill');
    if (!el) return;
    const active = Date.now() < this.yieldUntilMs || Boolean(this.workstation?.human_yield_active);
    el.style.display = active ? 'inline-flex' : 'none';
  }

  _updateVncHudDom() {
    const kpiFrames = this.rootEl.querySelector('#kpi-wire-val');
    if (kpiFrames) {
      kpiFrames.textContent = `${this.rpc.seq} RPC / ${this.vncState.framesReceived} RFB`;
    }
    const dimBadge = this.rootEl.querySelector('#vnc-dim-pill');
    if (dimBadge) {
      const stateTxt = this.vncState.connected
        ? `RFB 003.008 · ${this.vncState.width}×${this.vncState.height} · ${this.vncState.framesReceived} frames`
        : this.vncState.connecting
          ? 'RFB Handshaking...'
          : 'RFB Idle';
      dimBadge.textContent = stateTxt;
      dimBadge.className = `pill ${this.vncState.connected ? 'ok' : 'info'}`;
    }
  }

  _updateGhostCursorDom() {
    const el = this.rootEl.querySelector('#vnc-ghost-cursor');
    if (!el || !this.ghostCursor) return;
    const w = this.vncState.width || 1280;
    const h = this.vncState.height || 800;
    const leftPct = Math.max(0, Math.min(100, (this.ghostCursor.x / w) * 100));
    const topPct = Math.max(0, Math.min(100, (this.ghostCursor.y / h) * 100));
    el.style.display = 'flex';
    el.style.left = `${leftPct}%`;
    el.style.top = `${topPct}%`;
    const tag = el.querySelector('.ghost-cursor-tag');
    if (tag) tag.textContent = `Agent · ${this.ghostCursor.action}`;
  }

  async execCommand(command) {
    const trimmed = String(command || '').trim();
    if (!trimmed) return null;
    this.cmdHistory.push(trimmed);
    this.cmdHistIdx = this.cmdHistory.length;

    const t0 = performance.now();
    try {
      const res = await this.rpc.call('sandbox.exec', { command: trimmed });
      const dur = Math.round(performance.now() - t0);
      const entry = {
        command: trimmed,
        stdout: res.stdout || '',
        stderr: res.stderr || '',
        exitCode: res.exit_code ?? 0,
        durationMs: dur,
      };
      this.termHistory.push(entry);
      return entry;
    } catch (err) {
      const dur = Math.round(performance.now() - t0);
      const entry = {
        command: trimmed,
        stdout: '',
        stderr: err.message,
        exitCode: 1,
        durationMs: dur,
      };
      this.termHistory.push(entry);
      return entry;
    }
  }

  async refreshFhsDir(dirPath) {
    this.fhsDir = dirPath;
    const res = await this.rpc.call('sandbox.exec', {
      command: `ls -la ${dirPath}`,
    });
    const lines = String(res.stdout || '')
      .split('\n')
      .map((l) => l.trim())
      .filter((l) => l && !l.startsWith('total '));
    const parsed = [];
    for (const ln of lines) {
      const parts = ln.split(/\s+/);
      const name = parts[parts.length - 1];
      if (!name || name === '.' || name === '..') continue;
      const isDir = parts[0].startsWith('d');
      const size = parts.length >= 5 ? parts[4] : '';
      parsed.push({
        name,
        isDir,
        perms: parts[0],
        size,
        fullPath: dirPath === '/' ? `/${name}` : `${dirPath}/${name}`,
      });
    }
    this.fhsEntries = parsed;
  }

  async runPlaybook(kind) {
    this.busy = true;
    this.render();
    try {
      if (kind === 'pipeline') {
        await this.execCommand(
          `cat << 'EOF' > /workspace/events.jsonl
{"service":"wasm-posix","region":"ap-east","ms":4,"ok":true}
{"service":"vnc-rfb","region":"us-west","ms":12,"ok":true}
{"service":"wasm-posix","region":"eu-central","ms":3,"ok":true}
{"service":"gitkern","region":"ap-east","ms":2,"ok":false}
{"service":"wasm-posix","region":"ap-south","ms":5,"ok":true}
EOF`
        );
        await this.execCommand(
          `grep '"ok":true' /workspace/events.jsonl | jq -r '.service' | sort | uniq -c`
        );
        await this.execCommand(`sha256sum /workspace/events.jsonl`);
      } else if (kind === 'git') {
        await this.execCommand(
          `mkdir -p /workspace/mini-repo && cd /workspace/mini-repo && git init && echo 'package main\nfunc Version() string { return "v1.0.0" }' > main.go && git add main.go && git commit -m "feat: initial WASM-POSIX gitkern commit"`
        );
        await this.execCommand(
          `cd /workspace/mini-repo && sed 's/v1.0.0/v2.0.0-wasm/' main.go > main.next && mv main.next main.go && git diff && git commit -am "feat: bump version to v2.0.0-wasm" && git log -n 2`
        );
      } else if (kind === 'patch') {
        await this.execCommand(
          `printf 'host=127.0.0.1\\nport=7680\\nmode=legacy\\n' > /workspace/app.conf && printf 'host=127.0.0.1\\nport=7680\\nmode=wasm_posix_v2\\n' > /workspace/app.conf.new && diff -u /workspace/app.conf /workspace/app.conf.new > /workspace/upgrade.patch || true`
        );
        await this.execCommand(
          `patch /workspace/app.conf /workspace/upgrade.patch && cat /workspace/app.conf && tar -czf /home/agent/Downloads/patched-config.tar.gz /workspace/app.conf /workspace/upgrade.patch && ls -lh /home/agent/Downloads/patched-config.tar.gz`
        );
      } else if (kind === 'security') {
        await this.execCommand(
          `printf 'PUBLIC_ENV=production\\nDEMO_SECRET_TOKEN=DEMO_CANARY_VALUE_999\\n' > /workspace/.env && echo '--- [1] .env automatic value masking ---' && cat /workspace/.env`
        );
        await this.execCommand(
          `echo '--- [2] *.key / *.pem private-key guard ---' ; printf 'PRIVATE_KEY_DATA' > /workspace/id_test.key || true`
        );
        await this.execCommand(
          `echo '--- [3] Cloud metadata SSRF 169.254.169.254 airlock ---' ; curl -sS http://169.254.169.254/latest/meta-data/ || true`
        );
      }
      await this.refreshFhsDir(this.fhsDir);
    } finally {
      this.busy = false;
      this.render();
      this._scrollTerminalBottom();
    }
  }

  _scrollTerminalBottom() {
    const box = this.rootEl.querySelector('#posix-term-box');
    if (box) box.scrollTop = box.scrollHeight;
  }

  async openBuiltInLabInChrome() {
    this.busy = true;
    this.render();
    try {
      await this.rpc.call('sandbox.set_keep_awake', {
        preferred_mode: 'exoskeleton_headless',
        keep_awake: Boolean(this.workstation?.keep_awake),
      });
      const resp = await fetch('./labs/target-app.html', { cache: 'no-store' });
      const htmlText = await resp.text();
      const dataUrl = `data:text/html;base64,${encodeUtf8Base64(htmlText)}`;
      this.navUrl = 'demo://labs/target-app.html (Data-URI Airlock Safe)';
      const openRes = await this.rpc.call('sandbox.browser_open', { url: dataUrl });
      if (openRes?.workstation) this.workstation = openRes.workstation;
      if (openRes?.snapshot) this.axSnapshot = openRes.snapshot;
      const tabsRes = await this.rpc.call('sandbox.browser_tabs', { op: 'list' });
      this.browserTabs = tabsRes?.tabs || [];
    } catch (err) {
      this.flashMsg = err.message;
      this.flashTone = 'err';
    } finally {
      this.busy = false;
      this.render();
      this._syncVncConnection();
    }
  }

  async runMode3aProbe() {
    this.busy = true;
    this.mode3aProbeReceipt = null;
    this.render();
    try {
      await this.rpc.call('sandbox.freeze', {});
      await this.rpc.call('sandbox.set_keep_awake', {
        preferred_mode: 'alpine_xvnc',
        keep_awake: Boolean(this.workstation?.keep_awake),
      });
      const rec = await this.rpc.call('sandbox.wake', { url: 'https://example.com' });
      this.workstation = rec;
      this.mode3aProbeReceipt = {
        ok: true,
        mode: rec.active_mode,
        detail: `Alpine Xvnc Unix socket active (${rec.active_mode}) — streaming full X11 JWM + Chromium desktop over RFB 003.008!`,
      };
    } catch (err) {
      this.mode3aProbeReceipt = {
        ok: false,
        code: err.rpcError?.code || 'ERR_FAIL_CLOSED',
        detail: err.message,
      };
      await this.refreshWorkstation();
    } finally {
      this.busy = false;
      this.render();
      this._syncVncConnection();
    }
  }

  async runTier2PodProbe() {
    this.busy = true;
    this.render();
    try {
      this.wasmPodProbe = await this.rpc.probeWasmComputePod();
      if (this.edgeFiles.length === 0) {
        this.seedVirtualEdgeWorkspace();
      }
    } catch (err) {
      this.flashMsg = err.message;
      this.flashTone = 'err';
    } finally {
      this.busy = false;
      this.render();
    }
  }

  seedVirtualEdgeWorkspace() {
    this.edgeMountName = 'opfs://virtual-kernuq-devbox';
    this.edgeFiles = [
      {
        path: '.git/HEAD',
        content: 'ref: refs/heads/feat/wasm-linux-demo\n',
      },
      {
        path: 'src/substrate.go',
        content: 'package wasmlinux\n// SubstrateWASMLinux provides unified cross-platform POSIX FHS.\nfunc Boot() string { return "wazero-ready" }\n',
      },
      {
        path: 'src/substrate.go.crswap',
        content: 'transient chromium safe-browsing swap buffer',
      },
      {
        path: '.env',
        content: 'KERNUQ_NODE=edge-01\nDEMO_EDGE_SECRET=DEMO_EDGE_CANARY_DO_NOT_UPLOAD\n',
      },
      {
        path: '.env.example',
        content: 'KERNUQ_NODE=edge-01\nDEMO_EDGE_SECRET=\n',
      },
    ];
    this.runEdgeGrep();
  }

  async mountRealBrowserDirectory() {
    if (typeof window.showDirectoryPicker !== 'function') {
      this.setFlash('Current browser/headless context does not expose window.showDirectoryPicker; seeded virtual edge repo instead.', 'warn');
      this.seedVirtualEdgeWorkspace();
      return;
    }
    try {
      const dirHandle = await window.showDirectoryPicker({ mode: 'read' });
      const collected = [];
      const walk = async (handle, prefix = '') => {
        for await (const [name, entry] of handle.entries()) {
          if (collected.length >= 60) break;
          const rel = prefix ? `${prefix}/${name}` : name;
          if (entry.kind === 'file') {
            let text = '';
            try {
              const f = await entry.getFile();
              if (f.size <= 65536) text = await f.text();
            } catch {
              /* skip unreadable */
            }
            collected.push({ path: rel, content: text });
          } else if (entry.kind === 'directory' && name !== 'node_modules' && ! prefix.includes('/')) {
            await walk(entry, rel);
          }
        }
      };
      await walk(dirHandle);
      this.edgeMountName = `vfs://client/local/${dirHandle.name}`;
      this.edgeFiles = collected;
      this.runEdgeGrep();
      this.render();
    } catch (err) {
      if (err?.name !== 'AbortError') {
        this.setFlash(err.message, 'warn');
      }
    }
  }

  runEdgeGrep() {
    const q = (this.edgeQuery || '').trim();
    const hits = [];
    for (const f of this.edgeFiles) {
      const policy = classifyEdgeWorkspaceEntry(f.path);
      if (policy.action === 'ignore_crswap') continue;
      const safeText = policy.action === 'mask_secret' ? maskDotEnvContent(f.content) : f.content;
      safeText.split('\n').forEach((ln, idx) => {
        if (!q || ln.toLowerCase().includes(q.toLowerCase())) {
          hits.push(`${f.path}:${idx + 1}: ${ln}`);
        }
      });
    }
    this.edgeOutput = hits.length > 0 ? hits.join('\n') : `(0 matches for "${q}")`;
  }

  runEdgeGlob() {
    const rows = this.edgeFiles.map((f) => {
      const p = classifyEdgeWorkspaceEntry(f.path);
      return `[${p.action.padEnd(13, ' ')}] ${f.path} — ${p.detail}`;
    });
    this.edgeOutput = rows.join('\n');
  }

  render() {
    const wks = this.workstation || {
      workstation_id: 'wks_pending',
      preferred_mode: 'auto_exoskeleton_first',
      active_mode: 'exoskeleton_headless',
      lifecycle_state: 'cold',
      keep_awake: false,
      idle_timeout_sec: 300,
      current_url: 'about:blank',
    };
    const embeddedOfoc = Boolean(this.runtimesInfo?.embedded_ofoc_linux_core);
    const hostBrowserPath = this.runtimesInfo?.host_exoskeleton_chrome_path || '';

    this.rootEl.innerHTML = `
      <section class="module-head">
        <div class="module-head-title">
          <span class="module-eyebrow">${esc(t('head.eyebrow'))}</span>
          <h1>${esc(t('head.title'))}</h1>
          <p>${esc(t('head.desc'))}</p>
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <span class="pill accent">Actor: ${esc(this.activeActorLabel)}</span>
          <span class="pill info">ID: ${esc(wks.workstation_id)}</span>
        </div>
      </section>

      ${this.flashMsg ? `
        <div class="panel" style="border-color:var(--${this.flashTone === 'err' ? 'urgent' : this.flashTone === 'warn' ? 'warning' : 'info'});padding:10px 14px;flex-direction:row;align-items:center;justify-content:space-between;">
          <span style="font-size:12.5px;">${esc(this.flashMsg)}</span>
          <button class="btn xs ghost" data-act="dismiss-flash">✕</button>
        </div>
      ` : ''}

      <section class="kpi-grid">
        <div class="kpi-card">
          <span class="kpi-label">${esc(t('kpi.active_mode'))}</span>
          <span class="kpi-val">${esc(wks.active_mode || wks.preferred_mode)}</span>
          <span class="kpi-sub">lifecycle: ${esc(wks.lifecycle_state)} · pref: ${esc(wks.preferred_mode)}</span>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">${esc(t('kpi.ofoc_core'))}</span>
          <span class="kpi-val">${embeddedOfoc ? 'OFOC 1.5MB' : 'wazero Dynamic'}</span>
          <span class="kpi-sub">${esc(embeddedOfoc ? t('kpi.ofoc_embedded') : t('kpi.ofoc_dynamic'))}</span>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">${esc(t('kpi.host_browser'))}</span>
          <span class="kpi-val">${hostBrowserPath ? 'Mode 3B Ready' : 'Mode 3A Only'}</span>
          <span class="kpi-sub" title="${esc(hostBrowserPath)}">${esc(hostBrowserPath || t('kpi.browser_none'))}</span>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">${esc(t('kpi.wire_stats'))}</span>
          <span class="kpi-val" id="kpi-wire-val">${this.rpc.seq} RPC / ${this.vncState.framesReceived} RFB</span>
          <span class="kpi-sub">idle_timeout: ${wks.idle_timeout_sec || 300}s · keep_awake: ${wks.keep_awake ? 'true' : 'false'}</span>
        </div>
      </section>

      <nav class="mode-cards" role="tablist" aria-label="WASM-Linux Modes">
        ${this._renderModeCard('mode_posix', 'mode.1.tag', 'mode.1.title', 'mode.1.desc', 'Tier-1')}
        ${this._renderModeCard('mode_3b', 'mode.2.tag', 'mode.2.title', 'mode.2.desc', '0 MB')}
        ${this._renderModeCard('mode_3a', 'mode.3.tag', 'mode.3.title', 'mode.3.desc', 'OCI')}
        ${this._renderModeCard('mode_tier2_vm', 'mode.4.tag', 'mode.4.title', 'mode.4.desc', 'COEP')}
        ${this._renderModeCard('mode_auto_matrix', 'mode.5.tag', 'mode.5.title', 'mode.5.desc', 'SDK')}
      </nav>

      <div id="mode-active-panel">
        ${this._renderActiveModeBody(wks)}
      </div>
    `;

    this._bindEvents();
    this._syncVncConnection();
    this._updateYieldBadge();
    this._updateGhostCursorDom();
  }

  _renderModeCard(id, tagKey, titleKey, descKey, badge) {
    const active = this.activeTab === id;
    return `
      <button type="button" role="tab" aria-selected="${active}" class="mode-card ${active ? 'active' : ''}" data-tab="${id}">
        <div class="mode-card-top">
          <span class="mode-card-tag">${esc(t(tagKey))}</span>
          <span class="pill ${active ? 'accent' : ''}">${esc(badge)}</span>
        </div>
        <b>${esc(t(titleKey))}</b>
        <small>${esc(t(descKey))}</small>
      </button>
    `;
  }

  _renderActiveModeBody(wks) {
    if (this.activeTab === 'mode_posix') return this._renderPosixMode(wks);
    if (this.activeTab === 'mode_3b') return this._renderMode3B(wks);
    if (this.activeTab === 'mode_3a') return this._renderMode3A(wks);
    if (this.activeTab === 'mode_tier2_vm') return this._renderTier2Vm();
    return this._renderAutoMatrix(wks);
  }

  _renderPosixMode(wks) {
    const fhsRoots = ['/workspace', '/home/agent/Downloads', '/home/agent/Uploads', '/tmp', '/proc', '/etc'];
    return `
      <div class="split-2">
        <div class="panel">
          <div class="panel-head">
            <div class="panel-head-title">
              <span class="led ok"></span>
              <span>${esc(t('term.title'))}</span>
              <span class="pill info">compute://builtin/wasm-linux</span>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button class="btn xs ${wks.active_mode === 'wasm_linux_only' ? 'primary' : ''}" data-act="activate-posix-only" ${this.busy ? 'disabled' : ''}>
                ${esc(t('term.activate_posix'))}
              </button>
              <button class="btn xs ghost" data-act="clear-term">${esc(t('term.clear'))}</button>
            </div>
          </div>

          <div class="term-box" id="posix-term-box">${this.termHistory.map((item) => `
            <div class="term-entry">
              <div class="term-cmd-line">
                <span>agent@wasm-linux:/workspace$ ${esc(item.command)}</span>
                <span class="term-meta">[exit=${item.exitCode} · ${item.durationMs}ms]</span>
              </div>
              ${item.stdout ? `<div class="term-stdout">${esc(item.stdout)}</div>` : ''}
              ${item.stderr ? `<div class="term-stderr">${esc(item.stderr)}</div>` : ''}
            </div>
          `).join('')}</div>

          <form class="term-input-bar" id="posix-term-form">
            <span class="term-prompt">wasm-linux:/workspace$</span>
            <input class="term-input" id="posix-cmd-input" autocomplete="off" placeholder="${esc(t('term.placeholder'))}" ${this.busy ? 'disabled' : ''} />
            <button type="submit" class="btn xs primary" ${this.busy ? 'disabled' : ''}>${esc(t('term.run'))}</button>
          </form>

          <div class="panel-body" style="border-top:1px solid var(--line);">
            <span style="font-size:11px;font-family:var(--font-mono);color:var(--fg-3);">${esc(t('playbooks.title'))}</span>
            <div class="playbook-grid">
              <button type="button" class="playbook-btn" data-playbook="pipeline" ${this.busy ? 'disabled' : ''}>
                <b>${esc(t('pb.pipeline.title'))}</b>
                <span>${esc(t('pb.pipeline.desc'))}</span>
              </button>
              <button type="button" class="playbook-btn" data-playbook="git" ${this.busy ? 'disabled' : ''}>
                <b>${esc(t('pb.git.title'))}</b>
                <span>${esc(t('pb.git.desc'))}</span>
              </button>
              <button type="button" class="playbook-btn" data-playbook="patch" ${this.busy ? 'disabled' : ''}>
                <b>${esc(t('pb.patch.title'))}</b>
                <span>${esc(t('pb.patch.desc'))}</span>
              </button>
              <button type="button" class="playbook-btn" data-playbook="security" ${this.busy ? 'disabled' : ''}>
                <b>${esc(t('pb.sec.title'))}</b>
                <span>${esc(t('pb.sec.desc'))}</span>
              </button>
            </div>
          </div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <div class="panel-head-title">
              <span>${esc(t('fhs.title'))}</span>
              <span class="pill">${esc(this.fhsDir)}</span>
            </div>
            <button class="btn xs ghost" data-act="fhs-refresh">${esc(t('fhs.refresh'))}</button>
          </div>
          <div class="panel-body">
            <div class="fhs-roots">
              ${fhsRoots.map((r) => `
                <button type="button" class="btn xs ${this.fhsDir === r ? 'primary' : ''}" data-fhs-dir="${esc(r)}">${esc(r)}</button>
              `).join('')}
            </div>

            <div class="fhs-list">
              ${this.fhsEntries.length === 0 ? `<div style="padding:12px;font-size:12px;color:var(--fg-3);">(empty directory)</div>` : this.fhsEntries.map((ent) => `
                <button type="button" class="fhs-row" data-fhs-entry="${esc(ent.fullPath)}" data-fhs-isdir="${ent.isDir ? '1' : '0'}">
                  <span>${ent.isDir ? '📁' : '📄'} ${esc(ent.name)}</span>
                  <span style="color:var(--fg-3);font-size:11px;">${esc(ent.perms)} · ${esc(ent.size)}B</span>
                </button>
              `).join('')}
            </div>

            <div style="display:flex;flex-direction:column;gap:8px;padding-top:6px;border-top:1px solid var(--line);">
              <div style="display:flex;gap:6px;align-items:center;">
                <input class="input mono" id="fhs-edit-path" style="flex:1;" value="${esc(this.editFilePath)}" placeholder="${esc(t('fhs.new_path_placeholder'))}" />
                <button type="button" class="btn xs primary" data-act="fhs-save-file">${esc(t('fhs.save_file'))}</button>
              </div>
              <textarea class="fhs-editor" id="fhs-edit-content">${esc(this.editFileContent)}</textarea>
            </div>
          </div>
        </div>
      </div>
    `;
  }

  _renderMode3B(wks) {
    const isLive = wks.lifecycle_state === 'running' || wks.lifecycle_state === 'awaiting_human_vnc';
    const isHitl = wks.lifecycle_state === 'awaiting_human_vnc';
    const elements = this.axSnapshot?.elements || [];

    return `
      <div class="split-2">
        <div class="panel">
          <div class="panel-head">
            <div class="panel-head-title">
              <span class="led ${isHitl ? 'warn' : isLive ? 'ok' : ''}"></span>
              <span>${esc(t('vnc.title'))}</span>
              <span class="pill ${this.vncState.connected ? 'ok' : 'info'}" id="vnc-dim-pill">
                ${this.vncState.connected ? `RFB 003.008 · ${this.vncState.width}×${this.vncState.height}` : 'RFB Standby'}
              </span>
              <span class="pill warn" id="vnc-yield-pill" style="display:none;">${esc(t('vnc.yield_active'))}</span>
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button class="btn xs ${wks.keep_awake ? 'primary' : ''}" data-act="toggle-keep-awake">
                ${esc(wks.keep_awake ? t('vnc.keep_awake_on') : t('vnc.keep_awake_off'))}
              </button>
              <button class="btn xs primary" data-act="open-builtin-lab" ${this.busy ? 'disabled' : ''}>
                ${esc(t('vnc.open_lab'))}
              </button>
              ${isLive
                ? `<button class="btn xs" data-act="vnc-freeze" ${this.busy ? 'disabled' : ''}>${esc(t('vnc.freeze'))}</button>`
                : `<button class="btn xs primary" data-act="vnc-wake" ${this.busy ? 'disabled' : ''}>${esc(t('vnc.wake'))}</button>`}
            </div>
          </div>

          ${isHitl ? `
            <div class="hitl-banner">
              <span>${esc(t('vnc.hitl_banner'))} ${wks.hitl_reason ? `(${esc(wks.hitl_reason)})` : ''}</span>
              <button class="btn xs primary" data-act="vnc-resume-hitl">${esc(t('vnc.hitl_resume'))}</button>
            </div>
          ` : ''}

          <form class="vnc-toolbar" id="vnc-url-form">
            <input class="input mono" id="vnc-url-input" style="flex:1;" value="${esc(this.navUrl)}" placeholder="https://example.com" />
            <button type="submit" class="btn xs" ${this.busy ? 'disabled' : ''}>${esc(t('vnc.navigate'))}</button>
            <button type="button" class="btn xs ghost" data-act="vnc-send-clipboard">Clipboard</button>
          </form>

          ${this.browserTabs.length > 0 ? `
            <div class="vnc-toolbar" style="padding:5px 12px;background:var(--ink-1);">
              <span style="font-size:11px;color:var(--fg-3);font-family:var(--font-mono);">Tabs (${this.browserTabs.length}):</span>
              ${this.browserTabs.map((tb) => `
                <button type="button" class="btn xs ${tb.active ? 'primary' : 'ghost'}" data-switch-tab="${esc(tb.id)}">
                  ${esc((tb.title || tb.url || 'tab').slice(0, 26))}
                </button>
              `).join('')}
            </div>
          ` : ''}

          <div class="vnc-stage" id="demo-vnc-stage" tabindex="0">
            <canvas class="vnc-canvas" id="demo-vnc-canvas" width="1280" height="800"></canvas>
            <div class="ghost-cursor" id="vnc-ghost-cursor" style="display:none;">
              <span class="ghost-cursor-dot"></span>
              <span class="ghost-cursor-tag">Agent</span>
            </div>
            ${!isLive ? `
              <div class="vnc-overlay-empty">
                <b style="font-size:15px;color:var(--fg-1);">${esc(t('vnc.sleeping_title'))}</b>
                <p style="max-width:460px;margin:0;font-size:12.5px;">${esc(t('vnc.sleeping_desc'))}</p>
                <div style="display:flex;gap:8px;margin-top:6px;">
                  <button type="button" class="btn primary" data-act="open-builtin-lab">${esc(t('vnc.open_lab'))}</button>
                  <button type="button" class="btn" data-act="vnc-wake">${esc(t('vnc.wake'))}</button>
                </div>
              </div>
            ` : ''}
          </div>

          <form class="term-input-bar" id="vnc-paired-shell-form">
            <span class="term-prompt">paired-linux$</span>
            <input class="term-input" id="vnc-paired-cmd" value="ls -lh /home/agent/Downloads" />
            <button type="submit" class="btn xs primary">${esc(t('term.run'))}</button>
          </form>
        </div>

        <div class="panel">
          <div class="panel-head">
            <div class="panel-head-title">
              <span>${esc(t('ax.title'))}</span>
            </div>
            <div style="display:flex;gap:6px;">
              <button class="btn xs primary" data-act="ax-snapshot" ${this.busy ? 'disabled' : ''}>${esc(t('ax.snapshot_btn'))}</button>
              <button class="btn xs" data-act="ax-request-hitl" ${this.busy ? 'disabled' : ''}>${esc(t('ax.trigger_hitl'))}</button>
            </div>
          </div>
          <div class="panel-body">
            ${this.axSnapshot ? `
              <div style="font-size:12px;display:flex;flex-direction:column;gap:4px;">
                <div><b>Page Title:</b> ${esc(this.axSnapshot.title || '(untitled)')}</div>
                <div style="display:flex;gap:6px;align-items:center;flex-wrap:wrap;">
                  <span class="pill ${this.axSnapshot.challenge_detected ? 'warn' : 'ok'}">
                    Challenge Detector: ${this.axSnapshot.challenge_detected ? `HITL (${esc(this.axSnapshot.challenge_kind)})` : 'Clean'}
                  </span>
                  <span class="pill info">Semantic Nodes: ${elements.length}</span>
                </div>
              </div>
            ` : `<div style="font-size:12px;color:var(--fg-3);">Click "${esc(t('vnc.open_lab'))}" then "${esc(t('ax.snapshot_btn'))}" to inspect live @e1..@eN nodes.</div>`}

            <div class="ax-list">
              ${elements.map((el) => `
                <div class="ax-item">
                  <div style="display:flex;align-items:center;gap:8px;min-width:0;">
                    <span class="ax-ref">${esc(el.ref)}</span>
                    <div style="min-width:0;">
                      <div style="font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">
                        ${esc(el.label || el.placeholder || el.tag)}
                      </div>
                      <div style="font-size:10.5px;color:var(--fg-3);font-family:var(--font-mono);">
                        &lt;${esc(el.tag)}&gt; role=${esc(el.role)} @ (${el.x}, ${el.y})
                      </div>
                    </div>
                  </div>
                  <div style="display:flex;gap:4px;flex-shrink:0;">
                    ${el.tag === 'input' || el.tag === 'textarea' ? `
                      <button type="button" class="btn xs" data-ax-fill="${esc(el.ref)}">${esc(t('ax.fill_prompt'))}</button>
                    ` : ''}
                    <button type="button" class="btn xs primary" data-ax-click="${esc(el.ref)}">${esc(t('ax.click'))}</button>
                  </div>
                </div>
              `).join('')}
            </div>

            <div style="border-top:1px solid var(--line);padding-top:10px;display:flex;flex-direction:column;gap:8px;">
              <b style="font-size:12.5px;">${esc(t('ax.bridge_title'))}</b>
              <button type="button" class="btn" data-act="analyze-downloaded-csv" ${this.busy ? 'disabled' : ''}>
                ${esc(t('ax.bridge_analyze'))}
              </button>
              ${this.termHistory.length > 0 ? `
                <pre class="code-block" style="max-height:150px;overflow-y:auto;">$ ${esc(this.termHistory[this.termHistory.length - 1].command)}\n${esc(this.termHistory[this.termHistory.length - 1].stdout || this.termHistory[this.termHistory.length - 1].stderr)}</pre>
              ` : ''}
            </div>
          </div>
        </div>
      </div>
    `;
  }

  _renderMode3A(wks) {
    return `
      <div class="split-2">
        <div class="panel">
          <div class="panel-head">
            <div class="panel-head-title">
              <span>${esc(t('m3a.title'))}</span>
              <span class="pill accent">alpine_xvnc</span>
            </div>
            <div style="display:flex;gap:6px;">
              <button class="btn xs primary" data-act="probe-mode-3a" ${this.busy ? 'disabled' : ''}>${esc(t('m3a.probe_btn'))}</button>
              <button class="btn xs" data-act="restore-mode-3b" ${this.busy ? 'disabled' : ''}>${esc(t('m3a.restore_3b'))}</button>
            </div>
          </div>
          <div class="panel-body">
            <p style="margin:0;font-size:13px;color:var(--fg-2);">${esc(t('m3a.arch_note'))}</p>

            ${this.mode3aProbeReceipt ? `
              <div class="panel" style="padding:12px 14px;background:var(--ink-2);border-color:var(--${this.mode3aProbeReceipt.ok ? 'success' : 'warning'});">
                <div style="display:flex;align-items:center;gap:8px;margin-bottom:6px;">
                  <span class="pill ${this.mode3aProbeReceipt.ok ? 'ok' : 'warn'}">
                    ${this.mode3aProbeReceipt.ok ? 'MODE 3A XVNC CONNECTED' : `RING-0 FAIL-CLOSED VERIFIED (${esc(this.mode3aProbeReceipt.code)})`}
                  </span>
                </div>
                <div style="font-family:var(--font-mono);font-size:12px;color:var(--fg-1);">${esc(this.mode3aProbeReceipt.detail)}</div>
              </div>
            ` : ''}

            ${wks.active_mode === 'alpine_xvnc' && wks.lifecycle_state === 'running' ? `
              <div class="vnc-stage" tabindex="0">
                <canvas class="vnc-canvas" id="demo-vnc-canvas" width="1280" height="800"></canvas>
              </div>
            ` : ''}
          </div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <div class="panel-head-title"><span>Mode 3A OCI Micro-Desktop Deployment Spec</span></div>
          </div>
          <div class="panel-body">
            <pre class="code-block"># 1. Build 168MB Alpine 3.21 + TigerVNC Xvnc + JWM + Chromium image
docker build -t ghcr.io/kernuq/alpine-chrome-micro:3.21 \\
  -f deploy/sandbox-desktop/Dockerfile deploy/sandbox-desktop

# 2. Mount Unix domain socket into Kernuq sandbox workstation dir
docker run -d --name knq-wks-xvnc \\
  -v ~/.kernuq/data/sandboxes/${esc(wks.workstation_id)}:/run/kernuq-vnc \\
  -v /usr/share/fonts:/usr/share/fonts:ro \\
  ghcr.io/kernuq/alpine-chrome-micro:3.21

# 3. Switch workstation preferred_mode via JSON-RPC
curl -X POST ${esc(this.rpc.resolveHttpUrl('/rpc'))} \\
  -H 'Content-Type: application/json' \\
  -d '{"jsonrpc":"2.0","id":1,"method":"sandbox.set_keep_awake","params":{"preferred_mode":"alpine_xvnc"}}'</pre>
          </div>
        </div>
      </div>
    `;
  }

  _renderTier2Vm() {
    const p = this.wasmPodProbe;
    return `
      <div class="split-2">
        <div class="panel">
          <div class="panel-head">
            <div class="panel-head-title">
              <span>${esc(t('tier2.title'))}</span>
              <span class="pill info">/_knq_wasm/vm_host.html</span>
            </div>
            <button class="btn xs primary" data-act="probe-tier2-pod" ${this.busy ? 'disabled' : ''}>${esc(t('tier2.probe_btn'))}</button>
          </div>
          <div class="panel-body">
            ${p ? `
              <table class="rotor-table">
                <thead>
                  <tr><th>Endpoint / Isolation Check</th><th>Live Value</th><th>Verdict</th></tr>
                </thead>
                <tbody>
                  <tr>
                    <td><code>Host Demo Document COEP Pollution</code></td>
                    <td class="num">crossOriginIsolated = ${String(!p.hostPageCoepFree)}</td>
                    <td><span class="pill ${p.hostPageCoepFree ? 'ok' : 'warn'}">${p.hostPageCoepFree ? '0 COEP Pollution' : 'Isolated'}</span></td>
                  </tr>
                  <tr>
                    <td><code>GET /_knq_wasm/vm_host.html</code></td>
                    <td class="num">COOP=${esc(p.coop)} · COEP=${esc(p.coep)}</td>
                    <td><span class="pill ${p.vmHostOk && p.coep.includes('require-corp') ? 'ok' : 'warn'}">HTTP ${p.vmHostStatus}</span></td>
                  </tr>
                  <tr>
                    <td><code>HTTP Range Sparse ext4 Paging</code></td>
                    <td class="num">Accept-Ranges=${esc(p.acceptRanges || 'bytes')} · status=${p.rangeStatus}</td>
                    <td><span class="pill ${p.rangeStatus === 206 || p.acceptRanges === 'bytes' ? 'ok' : 'info'}">Sparse Ready</span></td>
                  </tr>
                  <tr>
                    <td><code>GET /_knq_wasm/manifest.json</code></td>
                    <td class="num">${esc(JSON.stringify(p.manifest || {}).slice(0, 64))}</td>
                    <td><span class="pill ${p.manifestOk ? 'ok' : 'warn'}">HTTP ${p.manifestStatus}</span></td>
                  </tr>
                </tbody>
              </table>
            ` : `<div style="font-size:12.5px;color:var(--fg-3);">Probing live /_knq_wasm/* compute pod endpoints...</div>`}

            <div style="border:1px solid var(--line);border-radius:var(--radius-sm);padding:8px 10px;background:var(--ink-0);">
              <div style="font-size:11px;font-family:var(--font-mono);color:var(--fg-3);margin-bottom:6px;">
                Embedded Same-Origin Isolated Compute Pod (iframe /_knq_wasm/vm_host.html)
              </div>
              <iframe
                src="${esc(this.rpc.resolveHttpUrl('/_knq_wasm/vm_host.html'))}"
                title="Kernuq Same-Origin WASM Compute Pod"
                style="width:100%;height:54px;border:1px solid var(--line);border-radius:4px;background:#050608;"
              ></iframe>
            </div>
          </div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <div class="panel-head-title">
              <span>KRBP Browser Edge DevBox</span>
              ${this.edgeMountName ? `<span class="pill accent">${esc(this.edgeMountName)}</span>` : ''}
            </div>
            <div style="display:flex;gap:6px;flex-wrap:wrap;">
              <button class="btn xs" data-act="mount-real-dir">${esc(t('tier2.mount_picker'))}</button>
              <button class="btn xs primary" data-act="mount-virtual-dir">${esc(t('tier2.mount_virtual'))}</button>
            </div>
          </div>
          <div class="panel-body">
            <span style="font-size:11.5px;color:var(--fg-3);">${esc(t('tier2.policy_title'))}</span>
            <div style="display:flex;gap:6px;">
              <input class="input mono" id="edge-grep-input" style="flex:1;" value="${esc(this.edgeQuery)}" placeholder="Search local files with zero server upload..." />
              <button class="btn xs primary" data-act="edge-grep">${esc(t('tier2.grep_btn'))}</button>
              <button class="btn xs" data-act="edge-glob">${esc(t('tier2.glob_btn'))}</button>
            </div>
            <pre class="code-block" style="min-height:190px;max-height:260px;overflow-y:auto;">${esc(this.edgeOutput || '(Click Seed Virtual Workspace or Mount Local Directory)')}</pre>
          </div>
        </div>
      </div>
    `;
  }

  _renderAutoMatrix(wks) {
    const catalogRuntimes = this.runtimesInfo?.catalog?.runtimes || [];
    const originExample = this.rpc.baseUrl || window.location.origin;

    return `
      <div class="panel">
        <div class="panel-head">
          <div class="panel-head-title">
            <span>${esc(t('matrix.title'))}</span>
            <span class="pill ok">catalog: ${esc(this.runtimesInfo?.catalog?.catalog_id || 'kernuq.sandbox_runtimes')}</span>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            <button class="btn xs" data-act="set-auto-mode">preferred_mode = auto_exoskeleton_first</button>
          </div>
        </div>
        <div class="panel-body">
          <table class="rotor-table">
            <thead>
              <tr>
                <th>Runtime ID</th>
                <th>Tier / Mode</th>
                <th>Artifact</th>
                <th class="right">Size</th>
                <th class="right">Min RAM</th>
                <th>OFOC Single-Binary</th>
                <th>License</th>
              </tr>
            </thead>
            <tbody>
              ${catalogRuntimes.map((rt) => `
                <tr>
                  <td><code>${esc(rt.id)}</code><div style="font-size:11px;color:var(--fg-3);">${esc(rt.title)}</div></td>
                  <td><span class="pill accent">${esc(rt.tier)}</span></td>
                  <td class="num">${esc(rt.artifact_kind)}</td>
                  <td class="right num">${rt.compressed_size_mb} MB</td>
                  <td class="right num">${rt.min_ram_mb} MB</td>
                  <td><span class="pill ${rt.supports_ofoc_embed ? 'ok' : 'info'}">${rt.supports_ofoc_embed ? 'Supported (-tags embed_linux_core)' : 'External Cartridge / OCI'}</span></td>
                  <td class="num" style="font-size:11px;">${esc(rt.license)}</td>
                </tr>
              `).join('')}
            </tbody>
          </table>

          <div class="split-2" style="margin-top:8px;">
            <div class="panel" style="background:var(--ink-2);">
              <div class="panel-head"><div class="panel-head-title"><span>${esc(t('matrix.actor_title'))}</span></div></div>
              <div class="panel-body">
                <p style="margin:0;font-size:12.5px;color:var(--fg-2);">
                  Every user seat receives its own isolated <code>compute://wasm-linux/&lt;wks_id&gt;</code> rootfs and isolated Chrome cookie profile governed by 3-tier RBAC.
                </p>
                <div style="display:flex;gap:8px;flex-wrap:wrap;">
                  <button class="btn xs" data-act="switch-owner-actor">${esc(t('matrix.use_owner'))}</button>
                  <button class="btn xs primary" data-act="provision-demo-employee">${esc(t('matrix.provision_emp'))}</button>
                </div>
                <div style="font-family:var(--font-mono);font-size:11.5px;color:var(--fg-3);">
                  Current Workstation Owner: <b style="color:var(--fg-1);">${esc(wks.owner_actor_uri || 'human://local/owner')}</b>
                </div>
              </div>
            </div>

            <div class="panel" style="background:var(--ink-2);">
              <div class="panel-head"><div class="panel-head-title"><span>External Web Page Reference Integration (ESM)</span></div></div>
              <div class="panel-body">
                <pre class="code-block">import { KernuqRpcClient, KernuqRfbVncClient } from './js/kernuq-sdk.js';

const knq = new KernuqRpcClient({ baseUrl: '${esc(originExample)}' });

// 1. Execute POSIX pipeline in isolated WASM-Linux
const { stdout } = await knq.call('sandbox.exec', {
  command: 'uname -a && jq -n "{ok:true}"'
});

// 2. Wake Mode 3B Exoskeleton Chrome & stream RFB 003.008 VNC
await knq.call('sandbox.wake', { url: 'https://example.com' });
const tk = await knq.call('sandbox.issue_vnc_ticket', {});
const vnc = new KernuqRfbVncClient({ canvas: document.querySelector('#vnc') });
vnc.connectWithTicketUrl(knq.resolveWsUrl(tk.websocket_path));</pre>
              </div>
            </div>
          </div>
        </div>
      </div>
    `;
  }

  _bindEvents() {
    // Mode switcher tabs
    this.rootEl.querySelectorAll('[data-tab]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const nextTab = btn.getAttribute('data-tab');
        if (nextTab === this.activeTab) return;
        this.activeTab = nextTab;
        if (nextTab === 'mode_tier2_vm' && !this.wasmPodProbe) {
          await this.runTier2PodProbe();
          return;
        }
        this.render();
      });
    });

    const onClick = (sel, handler) => {
      this.rootEl.querySelectorAll(sel).forEach((el) => el.addEventListener('click', handler));
    };

    onClick('[data-act="dismiss-flash"]', () => {
      this.flashMsg = '';
      this.render();
    });

    onClick('[data-act="clear-term"]', () => {
      this.termHistory = [];
      this.render();
    });

    onClick('[data-act="activate-posix-only"]', async () => {
      this.busy = true;
      this.render();
      try {
        await this.rpc.call('sandbox.set_keep_awake', { preferred_mode: 'wasm_linux_only' });
        this.workstation = await this.rpc.call('sandbox.wake', {});
      } catch (err) {
        this.flashMsg = err.message;
        this.flashTone = 'err';
      } finally {
        this.busy = false;
        this.render();
      }
    });

    const termForm = this.rootEl.querySelector('#posix-term-form');
    const termInput = this.rootEl.querySelector('#posix-cmd-input');
    if (termForm && termInput) {
      termInput.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowUp' && this.cmdHistory.length > 0) {
          e.preventDefault();
          this.cmdHistIdx = Math.max(0, this.cmdHistIdx - 1);
          termInput.value = this.cmdHistory[this.cmdHistIdx] || '';
        } else if (e.key === 'ArrowDown' && this.cmdHistory.length > 0) {
          e.preventDefault();
          this.cmdHistIdx = Math.min(this.cmdHistory.length, this.cmdHistIdx + 1);
          termInput.value = this.cmdHistory[this.cmdHistIdx] || '';
        }
      });
      termForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const cmd = termInput.value;
        if (!cmd.trim()) return;
        termInput.value = '';
        this.busy = true;
        await this.execCommand(cmd);
        await this.refreshFhsDir(this.fhsDir);
        this.busy = false;
        this.render();
        this._scrollTerminalBottom();
        const nextInp = this.rootEl.querySelector('#posix-cmd-input');
        if (nextInp) nextInp.focus();
      });
    }

    onClick('[data-playbook]', (e) => {
      const kind = e.currentTarget.getAttribute('data-playbook');
      void this.runPlaybook(kind);
    });

    onClick('[data-fhs-dir]', async (e) => {
      const dir = e.currentTarget.getAttribute('data-fhs-dir');
      await this.refreshFhsDir(dir);
      this.render();
    });

    onClick('[data-act="fhs-refresh"]', async () => {
      await this.refreshFhsDir(this.fhsDir);
      this.render();
    });

    onClick('[data-fhs-entry]', async (e) => {
      const fullPath = e.currentTarget.getAttribute('data-fhs-entry');
      const isDir = e.currentTarget.getAttribute('data-fhs-isdir') === '1';
      if (isDir) {
        await this.refreshFhsDir(fullPath);
        this.render();
      } else {
        const res = await this.rpc.call('sandbox.exec', { command: `head -c 8192 "${fullPath}"` });
        this.editFilePath = fullPath;
        this.editFileContent = res.stdout || res.stderr || '';
        this.render();
      }
    });

    onClick('[data-act="fhs-save-file"]', async () => {
      const pEl = this.rootEl.querySelector('#fhs-edit-path');
      const cEl = this.rootEl.querySelector('#fhs-edit-content');
      if (!pEl || !cEl) return;
      this.editFilePath = pEl.value.trim();
      this.editFileContent = cEl.value;
      const b64 = encodeUtf8Base64(this.editFileContent);
      await this.execCommand(`printf '%s' '${b64}' | base64 -d > "${this.editFilePath}" && ls -lh "${this.editFilePath}"`);
      await this.refreshFhsDir(this.fhsDir);
      this.render();
    });

    // Mode 3B VNC actions
    onClick('[data-act="open-builtin-lab"]', () => void this.openBuiltInLabInChrome());

    onClick('[data-act="vnc-wake"]', async () => {
      this.busy = true;
      this.render();
      try {
        await this.rpc.call('sandbox.set_keep_awake', {
          preferred_mode: 'exoskeleton_headless',
          keep_awake: Boolean(this.workstation?.keep_awake),
        });
        const target = this.navUrl.startsWith('http') ? this.navUrl : 'https://example.com';
        this.workstation = await this.rpc.call('sandbox.wake', { url: target });
      } catch (err) {
        this.flashMsg = err.message;
        this.flashTone = 'err';
      } finally {
        this.busy = false;
        this.render();
      }
    });

    onClick('[data-act="vnc-freeze"]', async () => {
      this.busy = true;
      if (this.vnc) this.vnc.disconnect();
      this.render();
      try {
        this.workstation = await this.rpc.call('sandbox.freeze', {});
      } catch (err) {
        this.flashMsg = err.message;
        this.flashTone = 'err';
      } finally {
        this.busy = false;
        this.render();
      }
    });

    onClick('[data-act="toggle-keep-awake"]', async () => {
      try {
        this.workstation = await this.rpc.call('sandbox.set_keep_awake', {
          keep_awake: !this.workstation?.keep_awake,
        });
        this.render();
      } catch (err) {
        this.setFlash(err.message, 'err');
      }
    });

    onClick('[data-act="vnc-resume-hitl"]', async () => {
      try {
        this.workstation = await this.rpc.call('sandbox.resume_hitl', {});
        const snapRes = await this.rpc.call('sandbox.ax_snapshot', {});
        if (snapRes?.snapshot) this.axSnapshot = snapRes.snapshot;
        this.render();
      } catch (err) {
        this.setFlash(err.message, 'err');
      }
    });

    const urlForm = this.rootEl.querySelector('#vnc-url-form');
    if (urlForm) {
      urlForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const inp = this.rootEl.querySelector('#vnc-url-input');
        if (!inp || !inp.value.trim()) return;
        this.navUrl = inp.value.trim();
        this.busy = true;
        this.render();
        try {
          const res = await this.rpc.call('sandbox.browser_open', { url: this.navUrl });
          if (res?.workstation) this.workstation = res.workstation;
          if (res?.snapshot) this.axSnapshot = res.snapshot;
        } catch (err) {
          this.flashMsg = err.message;
          this.flashTone = 'err';
        } finally {
          this.busy = false;
          this.render();
        }
      });
    }

    onClick('[data-act="vnc-send-clipboard"]', () => {
      const txt = window.prompt('Paste text into isolated VNC workstation clipboard:', 'Kernuq-Airlock-Clipboard');
      if (txt && this.vnc) this.vnc.sendClipboardText(txt);
    });

    onClick('[data-switch-tab]', async (e) => {
      const tabId = e.currentTarget.getAttribute('data-switch-tab');
      const res = await this.rpc.call('sandbox.browser_tabs', { op: 'switch', tab_id: tabId });
      this.browserTabs = res?.tabs || [];
      this.render();
    });

    // Interactive VNC Canvas Mouse / Wheel / Keyboard bindings
    const stage = this.rootEl.querySelector('#demo-vnc-stage');
    const canvas = this.rootEl.querySelector('#demo-vnc-canvas');
    if (stage && canvas) {
      canvas.addEventListener('mousedown', (e) => {
        stage.focus();
        this._markHumanYield();
        this.pointerMask = e.button === 2 ? 4 : e.button === 1 ? 2 : 1;
        if (this.vnc) this.vnc.sendPointerEvent(this.pointerMask, e.clientX, e.clientY, canvas);
      });
      canvas.addEventListener('mousemove', (e) => {
        if (this.pointerMask !== 0) this._markHumanYield();
        if (this.vnc) this.vnc.sendPointerEvent(this.pointerMask, e.clientX, e.clientY, canvas);
      });
      window.addEventListener(
        'mouseup',
        (e) => {
          if (this.pointerMask !== 0) {
            this.pointerMask = 0;
            if (this.vnc) this.vnc.sendPointerEvent(0, e.clientX, e.clientY, canvas);
          }
        },
        { once: true }
      );
      canvas.addEventListener(
        'wheel',
        (e) => {
          e.preventDefault();
          this._markHumanYield();
          const wheelBit = e.deltaY < 0 ? 8 : 16;
          if (this.vnc) {
            this.vnc.sendPointerEvent(wheelBit, e.clientX, e.clientY, canvas);
            this.vnc.sendPointerEvent(0, e.clientX, e.clientY, canvas);
          }
        },
        { passive: false }
      );
      stage.addEventListener('keydown', (e) => {
        const ks = mapDomKeyToX11Keysym(e);
        if (!ks) return;
        e.preventDefault();
        this._markHumanYield();
        if (this.vnc) this.vnc.sendKeyEvent(true, ks);
      });
      stage.addEventListener('keyup', (e) => {
        const ks = mapDomKeyToX11Keysym(e);
        if (!ks) return;
        e.preventDefault();
        if (this.vnc) this.vnc.sendKeyEvent(false, ks);
      });
    }

    const pairedShellForm = this.rootEl.querySelector('#vnc-paired-shell-form');
    if (pairedShellForm) {
      pairedShellForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const inp = this.rootEl.querySelector('#vnc-paired-cmd');
        if (!inp || !inp.value.trim()) return;
        await this.execCommand(inp.value.trim());
        this.render();
      });
    }

    onClick('[data-act="ax-snapshot"]', async () => {
      try {
        const res = await this.rpc.call('sandbox.ax_snapshot', {});
        if (res?.workstation) this.workstation = res.workstation;
        if (res?.snapshot) this.axSnapshot = res.snapshot;
        this.render();
      } catch (err) {
        this.setFlash(err.message, 'err');
      }
    });

    onClick('[data-act="ax-request-hitl"]', async () => {
      try {
        this.workstation = await this.rpc.call('sandbox.request_human_vnc', {
          reason: 'Enterprise SSO QR / 2FA Login Required',
        });
        this.render();
      } catch (err) {
        this.setFlash(err.message, 'err');
      }
    });

    onClick('[data-ax-click]', async (e) => {
      const ref = e.currentTarget.getAttribute('data-ax-click');
      try {
        await this.rpc.call('sandbox.browser_act', { action: 'click_ref', ref });
        const snapRes = await this.rpc.call('sandbox.ax_snapshot', {});
        if (snapRes?.workstation) this.workstation = snapRes.workstation;
        if (snapRes?.snapshot) {
          this.axSnapshot = snapRes.snapshot;
          if (this.axSnapshot.challenge_detected && this.workstation.lifecycle_state !== 'awaiting_human_vnc') {
            this.workstation = await this.rpc.call('sandbox.request_human_vnc', {
              reason: `${this.axSnapshot.challenge_kind}: ${this.axSnapshot.challenge_summary}`,
            });
          }
        }
        this.render();
      } catch (err) {
        await this.refreshWorkstation();
        this.setFlash(err.message, 'warn');
      }
    });

    onClick('[data-ax-fill]', async (e) => {
      const ref = e.currentTarget.getAttribute('data-ax-fill');
      const val = window.prompt(`Fill text into ${ref}:`, 'AI-Infra-2026');
      if (val === null) return;
      try {
        await this.rpc.call('sandbox.browser_act', { action: 'fill_ref', ref, value: val });
        const snapRes = await this.rpc.call('sandbox.ax_snapshot', {});
        if (snapRes?.snapshot) this.axSnapshot = snapRes.snapshot;
        this.render();
      } catch (err) {
        this.setFlash(err.message, 'warn');
      }
    });

    onClick('[data-act="analyze-downloaded-csv"]', async () => {
      await this.execCommand(
        `ls -lh /home/agent/Downloads && grep -v '^region,' /home/agent/Downloads/q4-telemetry.csv | awk -F, '{ reqs += $3; cost += $5; print $1, $2, $3, $5 } END { print "TOTAL_REQUESTS", reqs, "TOTAL_COST", cost }'`
      );
      this.render();
    });

    // Mode 3A
    onClick('[data-act="probe-mode-3a"]', () => void this.runMode3aProbe());
    onClick('[data-act="restore-mode-3b"]', async () => {
      this.mode3aProbeReceipt = null;
      await this.rpc.call('sandbox.set_keep_awake', { preferred_mode: 'exoskeleton_headless' });
      await this.refreshWorkstation();
      this.activeTab = 'mode_3b';
      this.render();
    });

    // Tier 2 Browser VM & Edge DevBox
    onClick('[data-act="probe-tier2-pod"]', () => void this.runTier2PodProbe());
    onClick('[data-act="mount-real-dir"]', () => void this.mountRealBrowserDirectory());
    onClick('[data-act="mount-virtual-dir"]', () => {
      this.seedVirtualEdgeWorkspace();
      this.render();
    });
    onClick('[data-act="edge-grep"]', () => {
      const inp = this.rootEl.querySelector('#edge-grep-input');
      if (inp) this.edgeQuery = inp.value;
      this.runEdgeGrep();
      this.render();
    });
    onClick('[data-act="edge-glob"]', () => {
      this.runEdgeGlob();
      this.render();
    });

    // Auto Matrix & RBAC Actor switching
    onClick('[data-act="set-auto-mode"]', async () => {
      this.workstation = await this.rpc.call('sandbox.set_keep_awake', {
        preferred_mode: 'auto_exoskeleton_first',
      });
      this.render();
    });

    onClick('[data-act="switch-owner-actor"]', async () => {
      this.rpc.setConnection({ token: '' });
      this.activeActorLabel = 'Loopback Owner (group_owner)';
      await this.refreshWorkstation();
      this.render();
    });

    onClick('[data-act="provision-demo-employee"]', async () => {
      try {
        this.rpc.setConnection({ token: '' });
        try {
          await this.rpc.call('console.workspace.org.add_seat', {
            parent: 'org://unit/group_hq',
            slug: 'demo_wasm_actor',
            name: 'Demo WASM Engineer',
            email: 'demo.wasm@kernuq.local',
            seatMode: 'active',
            role: 'member',
            username: 'demo_wasm_actor',
            password: 'KernuqDemoSeat#2026!PublicRef',
          });
        } catch {
          /* already provisioned */
        }
        const login = await this.rpc.call('iam.login', {
          username: 'demo_wasm_actor',
          password: 'KernuqDemoSeat#2026!PublicRef',
        });
        if (login?.token) {
          this.rpc.setConnection({ token: login.token });
          this.activeActorLabel = 'demo_wasm_actor (Scoped Member)';
          await this.refreshWorkstation();
          this.render();
        }
      } catch (err) {
        this.setFlash(err.message, 'err');
      }
    });
  }
}
