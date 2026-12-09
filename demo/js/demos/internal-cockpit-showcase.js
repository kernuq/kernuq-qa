/**
 * internal-cockpit-showcase.js — Module 4: Internal WASM-Linux Terminal, Running Desktop & Hybrid Local Browser Cockpit
 * =====================================================================================================================
 * Glass-box browser observatory into a live running `kernuq` instance's internal compute & browser organs:
 *   1. Internal WASM-Linux Live Terminal: Bidirectional WebSocket ANSI PTY (`/terminal/ws?compute_uri=compute://builtin/wasm-linux`)
 *      attached directly to the kernel's `wasmlinux.Substrate`, with stateful `cd`/`export`, `Tab` completion,
 *      `/proc` telemetry, and Browser <-> `/home/agent/Uploads` & `/home/agent/Downloads` file transfer.
 *   2. Internal Running Desktop: Live RFC 6143 RFB 003.008 WebSocket VNC stream (`/rpc/ws/vnc/<ticket>`) with
 *      full mouse/keyboard/clipboard control, Ghost Cursor overlay, 3s Human Yield Lock, and Wake/Freeze/Keep-Awake.
 *   3. Hybrid Local Browser Workbench: Dual-engine browser architecture uniting:
 *      - Engine A: Internal Isolated Kernel Chrome (`sandbox.browser_open`, `sandbox.browser_tabs`, `@e1` `sandbox.ax_snapshot` & `sandbox.browser_act`)
 *      - Engine B: Local Browser Hybrid Network Relay (`peer.browser.navigate` + `/peer-proxy/{lease_id}?url=...` via `KRBP` `peer.net.fetch`),
 *        plus 1-click Intranet Snapshot Projection from Local Browser -> Internal Kernel Chrome VNC & AXTree!
 */
import { t } from '../i18n.js';
import { KernuqRfbVncClient, mapDomKeyToX11Keysym } from '../kernuq-sdk.js';
import {
  KernuqKrbpEdgeAgent,
  KernuqTerminalWsClient,
  appendTerminalStreamText,
} from '../kernuq-edge-runtime.js';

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
  const step = 0x8000;
  for (let i = 0; i < bytes.length; i += step) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, i + step));
  }
  return btoa(bin);
}

export class InternalCockpitShowcase {
  constructor({ rootEl, rpcClient }) {
    this.root = rootEl;
    this.rpc = rpcClient;

    this.layoutMode = 'all'; // all | terminal | desktop | hybrid_browser
    this.busy = false;
    this.bannerError = '';
    this.statusNotice = '';

    // 1. Internal WASM-Linux Streaming Terminal state
    this.termText = '';
    this.termConnected = false;
    this.termMeta = null;
    this.termClient = new KernuqTerminalWsClient({
      onReady: (meta) => {
        this.termMeta = meta;
        this._patchTermDom();
      },
      onOutput: (chunk) => {
        this.termText = appendTerminalStreamText(this.termText, chunk);
        this._patchTermDom();
      },
      onStateChange: (st) => {
        this.termConnected = Boolean(st.connected);
        this._patchTermDom();
      },
    });
    this.internalUploads = [];
    this.internalDownloads = [];
    this.downloadPreview = '';

    // 2. Internal Running Desktop (RFB 003.008 VNC) state
    this.workstation = null;
    this.vnc = null;
    this.vncState = { connected: false, connecting: false, width: 1280, height: 800, framesReceived: 0, bytesReceived: 0 };
    this.ghostCursor = null;
    this.pointerMask = 0;
    this.yieldUntilMs = 0;

    // 3. Dual-Engine Hybrid Browser state (Internal Chrome + Local Browser Relay)
    this.internalUrl = 'https://example.com';
    this.browserTabs = [];
    this.axSnapshot = null;

    this.hybridEdge = new KernuqKrbpEdgeAgent({
      rpcClient: this.rpc,
      onEvent: () => {},
    });
    this.hybridLease = null;
    this.hybridUrl = 'http://intranet.corp.local/erp-metrics';
    this.hybridNavResult = null;
  }

  async bootstrap() {
    this.connectInternalTerminal();
    await Promise.all([this.refreshWorkstation(), this.refreshTransferLists()]);
    this.render();
  }

  destroy() {
    this.termClient.disconnect();
    if (this.vnc) this.vnc.disconnect();
    this.hybridEdge.disconnect();
  }

  connectInternalTerminal() {
    this.termText = '';
    const wsUrl = this.rpc.resolveWsUrl(
      `/terminal/ws?compute_uri=${encodeURIComponent('compute://builtin/wasm-linux')}`
    );
    this.termClient.connect(wsUrl);
  }

  _patchTermDom() {
    const pre = this.root.querySelector('#cockpit-term-screen');
    if (pre) {
      pre.textContent = this.termText || '(Connecting to internal WASM-Linux /terminal/ws...)';
      pre.scrollTop = pre.scrollHeight;
    }
    const pill = this.root.querySelector('#cockpit-term-pill');
    if (pill) {
      pill.textContent = this.termConnected
        ? `LIVE · ${this.termMeta?.shell || 'wasm-posix-sh'}`
        : 'RECONNECTING';
      pill.className = `pill ${this.termConnected ? 'ok' : 'warn'}`;
    }
  }

  async refreshTransferLists() {
    try {
      const res = await this.rpc.call('sandbox.exec', {
        command: 'mkdir -p /home/agent/Uploads /home/agent/Downloads && ls -1 /home/agent/Downloads',
      });
      this.internalDownloads = String(res?.stdout || '')
        .split('\n')
        .map((s) => s.trim())
        .filter(Boolean);
    } catch {
      /* ignore before first boot */
    }
  }

  async uploadFileToInternalLinux(fileName, contentStr) {
    const cleanName = String(fileName || 'note.txt').replace(/[^A-Za-z0-9._-]/g, '_');
    const b64 = encodeUtf8Base64(contentStr);
    try {
      this.bannerError = '';
      await this.rpc.call('sandbox.exec', {
        command: `mkdir -p /home/agent/Uploads /home/agent/Downloads && printf '%s' '${b64}' | base64 -d > "/home/agent/Uploads/${cleanName}" && cp "/home/agent/Uploads/${cleanName}" "/home/agent/Downloads/${cleanName}"`,
      });
      this.termClient.sendLine(`ls -la /home/agent/Uploads && head -n 5 /home/agent/Uploads/${cleanName}`);
      await this.refreshTransferLists();
      this.statusNotice = `Uploaded ${cleanName} -> /home/agent/Uploads/${cleanName}`;
      this.render();
    } catch (err) {
      this.bannerError = err.message;
      this.render();
    }
  }

  async downloadFromInternalLinux(fileName) {
    const cleanName = String(fileName || '').replace(/[^A-Za-z0-9._-]/g, '');
    if (!cleanName) return;
    try {
      const res = await this.rpc.call('sandbox.exec', {
        command: `cat "/home/agent/Downloads/${cleanName}"`,
      });
      this.downloadPreview = `[Downloaded from /home/agent/Downloads/${cleanName}]\n${res?.stdout || ''}`;
      const blob = new Blob([res?.stdout || ''], { type: 'text/plain;charset=utf-8' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = cleanName;
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 1500);
      this.render();
    } catch (err) {
      this.bannerError = err.message;
      this.render();
    }
  }

  async refreshWorkstation() {
    try {
      this.workstation = await this.rpc.call('sandbox.get', {});
      if (this.workstation?.lifecycle_state === 'running' || this.workstation?.lifecycle_state === 'awaiting_human_vnc') {
        const tabsRes = await this.rpc.call('sandbox.browser_tabs', { op: 'list' }).catch(() => null);
        if (tabsRes?.tabs) this.browserTabs = tabsRes.tabs;
      }
      this._syncVncStream();
    } catch (err) {
      this.bannerError = err.message;
    }
  }

  _syncVncStream() {
    const wks = this.workstation;
    const desktopVisible = this.layoutMode === 'all' || this.layoutMode === 'desktop';
    const isRunning = wks && (wks.lifecycle_state === 'running' || wks.lifecycle_state === 'awaiting_human_vnc');

    if (!desktopVisible || !isRunning) {
      if (this.vnc && (this.vnc.connected || this.vnc.connecting)) {
        this.vnc.disconnect();
      }
      return;
    }

    const cvs = this.root.querySelector('#cockpit-vnc-canvas');
    if (this.vnc && (this.vnc.connected || this.vnc.connecting)) {
      if (cvs) this.vnc.setCanvas(cvs);
      return;
    }
    if (cvs) {
      void this._connectVncTicket(cvs);
    }
  }

  async _connectVncTicket(canvasEl) {
    try {
      const tk = await this.rpc.call('sandbox.issue_vnc_ticket', {});
      if (tk?.workstation) this.workstation = tk.workstation;
      const wsPath = tk.websocket_path || `/rpc/ws/vnc/${tk.ticket}`;
      const wsUrl = this.rpc.resolveWsUrl(wsPath);

      if (!this.vnc) {
        this.vnc = new KernuqRfbVncClient({
          canvas: canvasEl,
          onStateChange: (st) => {
            this.vncState = st;
            this._patchVncBadge();
          },
          onGhostCursor: (g) => {
            this.ghostCursor = g;
            this._patchGhostCursor();
          },
        });
      } else {
        this.vnc.setCanvas(canvasEl);
      }
      this.vnc.connectWithTicketUrl(
        wsUrl,
        this.workstation?.viewport_width || 1280,
        this.workstation?.viewport_height || 800
      );
    } catch (err) {
      this.bannerError = err.message;
    }
  }

  _patchVncBadge() {
    const el = this.root.querySelector('#cockpit-vnc-pill');
    if (!el) return;
    el.textContent = this.vncState.connected
      ? `RFB 003.008 · ${this.vncState.width}×${this.vncState.height} · ${this.vncState.framesReceived} frames`
      : this.vncState.connecting
        ? 'RFB Connecting...'
        : 'Desktop Cold (0 MB)';
    el.className = `pill ${this.vncState.connected ? 'ok' : 'info'}`;
  }

  _patchGhostCursor() {
    const el = this.root.querySelector('#cockpit-ghost-cursor');
    if (!el || !this.ghostCursor) return;
    const w = this.vncState.width || 1280;
    const h = this.vncState.height || 800;
    el.style.display = 'flex';
    el.style.left = `${Math.max(0, Math.min(100, (this.ghostCursor.x / w) * 100))}%`;
    el.style.top = `${Math.max(0, Math.min(100, (this.ghostCursor.y / h) * 100))}%`;
    const tag = el.querySelector('.ghost-cursor-tag');
    if (tag) tag.textContent = `Agent · ${this.ghostCursor.action}`;
  }

  async wakeInternalDesktopWithLab() {
    this.busy = true;
    this.bannerError = '';
    this.render();
    try {
      await this.rpc.call('sandbox.set_keep_awake', {
        preferred_mode: 'exoskeleton_headless',
        keep_awake: Boolean(this.workstation?.keep_awake),
      });
      const resp = await fetch('./labs/target-app.html', { cache: 'no-store' });
      const html = await resp.text();
      const dataUrl = `data:text/html;base64,${encodeUtf8Base64(html)}`;
      this.internalUrl = 'demo://labs/target-app.html';
      const openRes = await this.rpc.call('sandbox.browser_open', { url: dataUrl });
      if (openRes?.workstation) this.workstation = openRes.workstation;
      if (openRes?.snapshot) this.axSnapshot = openRes.snapshot;
      const tabsRes = await this.rpc.call('sandbox.browser_tabs', { op: 'list' }).catch(() => null);
      if (tabsRes?.tabs) this.browserTabs = tabsRes.tabs;
      await this.refreshTransferLists();
    } catch (err) {
      this.bannerError = err.message;
    } finally {
      this.busy = false;
      this.render();
      this._syncVncStream();
    }
  }

  async freezeInternalDesktop() {
    this.busy = true;
    if (this.vnc) this.vnc.disconnect();
    this.render();
    try {
      this.workstation = await this.rpc.call('sandbox.freeze', {});
    } catch (err) {
      this.bannerError = err.message;
    } finally {
      this.busy = false;
      this.render();
    }
  }

  async openInternalBrowserUrl(rawUrl) {
    const target = String(rawUrl || '').trim();
    if (!target) return;
    this.busy = true;
    this.bannerError = '';
    this.render();
    try {
      await this.rpc.call('sandbox.set_keep_awake', {
        preferred_mode: 'exoskeleton_headless',
        keep_awake: Boolean(this.workstation?.keep_awake),
      });
      const openRes = await this.rpc.call('sandbox.browser_open', { url: target });
      this.internalUrl = target;
      if (openRes?.workstation) this.workstation = openRes.workstation;
      if (openRes?.snapshot) this.axSnapshot = openRes.snapshot;
      const tabsRes = await this.rpc.call('sandbox.browser_tabs', { op: 'list' }).catch(() => null);
      if (tabsRes?.tabs) this.browserTabs = tabsRes.tabs;
    } catch (err) {
      this.bannerError = err.message;
    } finally {
      this.busy = false;
      this.render();
      this._syncVncStream();
    }
  }

  async extractInternalAxSnapshot() {
    try {
      const snapRes = await this.rpc.call('sandbox.ax_snapshot', {});
      if (snapRes?.snapshot) this.axSnapshot = snapRes.snapshot;
      this.render();
    } catch (err) {
      this.bannerError = err.message;
      this.render();
    }
  }

  async clickInternalAxNode(refId) {
    try {
      const actRes = await this.rpc.call('sandbox.browser_act', { action: 'click', ref: refId });
      if (actRes?.snapshot) this.axSnapshot = actRes.snapshot;
      if (actRes?.workstation) this.workstation = actRes.workstation;
      await this.refreshTransferLists();
      this.render();
    } catch (err) {
      this.bannerError = err.message;
      this.render();
    }
  }

  async ensureHybridLocalBridge() {
    if (this.hybridEdge.connected && this.hybridLease) return this.hybridLease;
    const created = await this.rpc.call('peer.lease.create', {
      label: 'Cockpit Hybrid Local Browser Relay',
      input_mode: 'view_only',
      ttl_seconds: 1800,
      requested_scopes: ['network', 'fs', 'shell'],
    });
    this.hybridLease = created.lease;
    this.hybridEdge.grantedScopes = ['network', 'fs', 'shell'];
    await this.hybridEdge.claimAndConnect(this.hybridLease);
    return this.hybridLease;
  }

  async navigateHybridLocalBrowser(targetUrl = this.hybridUrl) {
    this.busy = true;
    this.bannerError = '';
    this.render();
    try {
      const lease = await this.ensureHybridLocalBridge();
      this.hybridUrl = String(targetUrl || 'http://intranet.corp.local/erp-metrics').trim();
      const nav = await this.rpc.call('peer.browser.navigate', {
        lease_id: lease.lease_id,
        url: this.hybridUrl,
        mode: 'fetch',
      });
      this.hybridNavResult = nav;
    } catch (err) {
      this.bannerError = err.message;
    } finally {
      this.busy = false;
      this.render();
    }
  }

  async projectHybridSnapshotIntoInternalChrome() {
    this.busy = true;
    this.bannerError = '';
    this.render();
    try {
      if (!this.hybridNavResult) {
        await this.navigateHybridLocalBrowser(this.hybridUrl);
      }
      if (!this.hybridNavResult?.proxy_url) {
        throw new Error('Hybrid local browser relay has no active proxy snapshot');
      }
      const proxyResp = await fetch(this.rpc.resolveHttpUrl(this.hybridNavResult.proxy_url));
      const htmlText = await proxyResp.text();
      const dataUrl = `data:text/html;base64,${encodeUtf8Base64(htmlText)}`;
      const openRes = await this.rpc.call('sandbox.browser_open', { url: dataUrl });
      if (openRes?.workstation) this.workstation = openRes.workstation;
      if (openRes?.snapshot) this.axSnapshot = openRes.snapshot;
      this.internalUrl = `hybrid-projected://${this.hybridUrl.replace(/^https?:\/\//, '')}`;
      this.statusNotice = `Projected Local Browser intranet page (${this.hybridUrl}) into Internal Isolated Chrome VNC & AXTree!`;
    } catch (err) {
      this.bannerError = err.message;
    } finally {
      this.busy = false;
      this.render();
      this._syncVncStream();
    }
  }

  render() {
    const wks = this.workstation || { lifecycle_state: 'cold', active_mode: 'exoskeleton_headless' };
    const isDesktopRunning = wks.lifecycle_state === 'running' || wks.lifecycle_state === 'awaiting_human_vnc';
    const axNodes = Array.isArray(this.axSnapshot?.elements)
      ? this.axSnapshot.elements
      : Array.isArray(this.axSnapshot?.nodes)
        ? this.axSnapshot.nodes
        : [];

    const showTerm = this.layoutMode === 'all' || this.layoutMode === 'terminal';
    const showDesk = this.layoutMode === 'all' || this.layoutMode === 'desktop';
    const showBrowser = this.layoutMode === 'all' || this.layoutMode === 'hybrid_browser';

    this.root.innerHTML = `
      <section class="module-head">
        <div class="module-head-title">
          <div class="module-eyebrow">
            <span>/terminal/ws?compute_uri=compute://builtin/wasm-linux · /rpc/ws/vnc/* · /peer-proxy/{lease_id}</span>
          </div>
          <h1>${esc(t('cockpit.head.title'))}</h1>
          <p>${esc(t('cockpit.head.desc'))}</p>
        </div>
        <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
          <div class="seg" role="group" aria-label="Cockpit Layout">
            <button type="button" class="${this.layoutMode === 'all' ? 'active' : ''}" data-cockpit-layout="all">${esc(t('cockpit.view.all'))}</button>
            <button type="button" class="${this.layoutMode === 'terminal' ? 'active' : ''}" data-cockpit-layout="terminal">${esc(t('cockpit.view.term'))}</button>
            <button type="button" class="${this.layoutMode === 'desktop' ? 'active' : ''}" data-cockpit-layout="desktop">${esc(t('cockpit.view.desk'))}</button>
            <button type="button" class="${this.layoutMode === 'hybrid_browser' ? 'active' : ''}" data-cockpit-layout="hybrid_browser">${esc(t('cockpit.view.browser'))}</button>
          </div>
        </div>
      </section>

      ${this.bannerError ? `
        <div class="hitl-banner" style="border-radius:var(--radius-sm);">
          <span>${esc(this.bannerError)}</span>
          <button type="button" class="btn xs ghost" id="cockpit-clear-err">×</button>
        </div>
      ` : ''}

      ${this.statusNotice ? `
        <div class="panel" style="padding:8px 14px;border-color:var(--accent);background:var(--accent-soft);flex-direction:row;align-items:center;justify-content:space-between;">
          <span style="font-size:var(--text-xs);font-family:var(--font-mono);">${esc(this.statusNotice)}</span>
          <button type="button" class="btn xs ghost" id="cockpit-clear-notice">×</button>
        </div>
      ` : ''}

      <section class="${this.layoutMode === 'all' ? 'split-2' : ''}" style="display:${showTerm || showDesk ? 'grid' : 'none'};gap:14px;">
        ${showTerm ? this._renderInternalTerminalPanel() : ''}
        ${showDesk ? this._renderInternalDesktopPanel(wks, isDesktopRunning) : ''}
      </section>

      ${showBrowser ? this._renderHybridBrowserSection(axNodes) : ''}
    `;

    this._bindEvents();
    this._patchTermDom();
    this._patchVncBadge();
    this._syncVncStream();
  }

  _renderInternalTerminalPanel() {
    return `
      <div class="panel">
        <div class="panel-head">
          <div class="panel-head-title">
            <span class="led ${this.termConnected ? 'ok' : 'warn'}"></span>
            <span>${esc(t('cockpit.term.title'))}</span>
            <span class="pill ${this.termConnected ? 'ok' : 'warn'}" id="cockpit-term-pill">LIVE</span>
          </div>
          <div style="display:flex;gap:6px;">
            <button type="button" class="btn xs" id="cockpit-term-tab-btn">Tab ↹</button>
            <button type="button" class="btn xs" id="cockpit-term-ctrlc-btn">Ctrl+C</button>
            <button type="button" class="btn xs primary" id="cockpit-term-reconnect-btn">Reconnect</button>
          </div>
        </div>

        <pre class="term-box" id="cockpit-term-screen" style="margin:0;height:310px;"></pre>

        <form class="term-input-bar" id="cockpit-term-form">
          <span class="term-prompt">wasm-linux&gt;</span>
          <input class="term-input" id="cockpit-term-input" autocomplete="off" placeholder="Stateful /terminal/ws command (cd, export, git, awk, jq, cat /proc/version)..." />
          <button type="submit" class="btn xs primary">${esc(t('term.run'))}</button>
        </form>

        <div class="panel-body">
          <div style="display:flex;flex-wrap:wrap;gap:6px;">
            ${[
              'uname -a && pwd',
              'export STAGE=cockpit && cd /home/agent && pwd && echo $STAGE',
              'ls -la /workspace /home/agent/Downloads /home/agent/Uploads',
              'cat /proc/meminfo || ls -la /',
            ].map((cmd) => `
              <button type="button" class="btn xs" data-cockpit-term-cmd="${esc(cmd)}">${esc(cmd)}</button>
            `).join('')}
          </div>

          <!-- Browser <-> Internal WASM-Linux File Airlock -->
          <div style="border-top:1px solid var(--line);padding-top:10px;display:flex;flex-direction:column;gap:8px;">
            <div style="display:flex;align-items:center;justify-content:space-between;flex-wrap:wrap;gap:8px;">
              <strong style="font-size:var(--text-xs);">${esc(t('cockpit.transfer.title'))}</strong>
              <div style="display:flex;gap:6px;">
                <label class="btn xs" style="cursor:pointer;">
                  📤 ${esc(t('cockpit.transfer.upload_local'))}
                  <input type="file" id="cockpit-file-input" style="display:none;" />
                </label>
                <button type="button" class="btn xs primary" id="cockpit-seed-upload-btn">
                  ⚡ ${esc(t('cockpit.transfer.seed_sample'))}
                </button>
              </div>
            </div>
            <div style="display:flex;flex-wrap:wrap;gap:6px;align-items:center;">
              <span style="font-size:var(--text-2xs);color:var(--fg-3);font-family:var(--font-mono);">/home/agent/Downloads:</span>
              ${this.internalDownloads.length === 0 ? `<span class="pill">Empty</span>` : this.internalDownloads.map((fn) => `
                <button type="button" class="btn xs ghost" data-cockpit-dl="${esc(fn)}">📥 ${esc(fn)}</button>
              `).join('')}
            </div>
            ${this.downloadPreview ? `<pre class="code-block" style="max-height:95px;">${esc(this.downloadPreview)}</pre>` : ''}
          </div>
        </div>
      </div>
    `;
  }

  _renderInternalDesktopPanel(wks, isRunning) {
    return `
      <div class="panel">
        <div class="panel-head">
          <div class="panel-head-title">
            <span class="led ${isRunning ? 'ok' : 'warn'}"></span>
            <span>${esc(t('cockpit.desk.title'))}</span>
            <span class="pill ${isRunning ? 'ok' : 'info'}" id="cockpit-vnc-pill">${esc(wks.lifecycle_state)}</span>
          </div>
          <div style="display:flex;gap:6px;">
            <button type="button" class="btn xs primary" id="cockpit-desk-wake-btn" ${this.busy ? 'disabled' : ''}>
              ${esc(t('cockpit.desk.wake_lab'))}
            </button>
            ${isRunning ? `<button type="button" class="btn xs danger" id="cockpit-desk-freeze-btn">${esc(t('vnc.freeze'))}</button>` : ''}
          </div>
        </div>

        <div class="vnc-stage" id="cockpit-vnc-stage" tabindex="0" style="min-height:310px;">
          <canvas class="vnc-canvas" id="cockpit-vnc-canvas" width="1280" height="800"></canvas>
          <div class="ghost-cursor" id="cockpit-ghost-cursor" style="display:none;">
            <span class="ghost-cursor-dot"></span>
            <span class="ghost-cursor-tag">Agent</span>
          </div>
          ${!isRunning ? `
            <div class="vnc-overlay-empty">
              <span class="pill info">0 MB Scale-to-Zero Standby</span>
              <strong>${esc(t('vnc.sleeping_title'))}</strong>
              <span style="font-size:var(--text-xs);max-width:440px;">${esc(t('vnc.sleeping_desc'))}</span>
              <button type="button" class="btn primary" id="cockpit-desk-wake-hero" ${this.busy ? 'disabled' : ''}>
                🖥 ${esc(t('cockpit.desk.wake_lab'))}
              </button>
            </div>
          ` : ''}
        </div>

        <div class="panel-body" style="flex-direction:row;align-items:center;justify-content:space-between;flex-wrap:wrap;">
          <span style="font-size:var(--text-2xs);font-family:var(--font-mono);color:var(--fg-3);">
            Mode: ${esc(wks.active_mode || 'exoskeleton_headless')} · Active URL: ${esc((wks.current_url || this.internalUrl).slice(0, 56))}
          </span>
          <button type="button" class="btn xs" id="cockpit-desk-clipboard-btn">📋 Paste to VNC Clipboard</button>
        </div>
      </div>
    `;
  }

  _renderHybridBrowserSection(axNodes) {
    const hybridProxySrc = this.hybridNavResult?.proxy_url
      ? this.rpc.resolveHttpUrl(this.hybridNavResult.proxy_url)
      : '';

    return `
      <section class="panel">
        <div class="panel-head">
          <div class="panel-head-title">
            <span class="led ok"></span>
            <span>${esc(t('cockpit.hybrid.title'))}</span>
            <span class="pill accent">Internal Isolated Chrome ⇄ Local Browser Network Relay</span>
          </div>
          <div style="display:flex;gap:6px;flex-wrap:wrap;">
            <button type="button" class="btn xs primary" id="cockpit-project-hybrid-btn" ${this.busy ? 'disabled' : ''}>
              ⇄ ${esc(t('cockpit.hybrid.project_btn'))}
            </button>
            <button type="button" class="btn xs" id="cockpit-open-local-tab-btn">
              ↗ ${esc(t('cockpit.hybrid.open_local_btn'))}
            </button>
          </div>
        </div>

        <div class="panel-body">
          <div class="split-2">
            <!-- Engine A: Internal Isolated Kernel Chrome -->
            <div class="panel" style="background:var(--ink-0);">
              <div class="panel-head">
                <div class="panel-head-title">
                  <span>Engine A · ${esc(t('cockpit.hybrid.engine_a'))}</span>
                  <span class="pill info">${this.browserTabs.length || 1} tabs</span>
                </div>
                <button type="button" class="btn xs" id="cockpit-ax-refresh-btn">${esc(t('ax.snapshot_btn'))}</button>
              </div>
              <div class="panel-body">
                <form style="display:flex;gap:6px;" id="cockpit-internal-url-form">
                  <input class="input mono" id="cockpit-internal-url-input" style="flex:1;" value="${esc(this.internalUrl)}" placeholder="https://example.com" />
                  <button type="submit" class="btn xs primary">${esc(t('vnc.navigate'))}</button>
                </form>

                ${this.browserTabs.length > 0 ? `
                  <div style="display:flex;flex-wrap:wrap;gap:6px;">
                    ${this.browserTabs.map((tb) => `
                      <button type="button" class="btn xs ${tb.active ? 'primary' : 'ghost'}" data-cockpit-tab="${esc(tb.tab_id || tb.id || '')}">
                        ${esc((tb.title || tb.url || 'Tab').slice(0, 28))}
                      </button>
                    `).join('')}
                  </div>
                ` : ''}

                <div class="ax-list" style="max-height:205px;">
                  ${axNodes.length === 0 ? `
                    <div style="padding:16px;text-align:center;color:var(--fg-3);font-size:var(--text-xs);">
                      ${esc(t('cockpit.hybrid.ax_empty'))}
                    </div>
                  ` : axNodes.map((n) => `
                    <div class="ax-item">
                      <span style="display:flex;align-items:center;gap:8px;min-width:0;">
                        <span class="ax-ref">${esc(n.ref)}</span>
                        <span class="pill">${esc(n.role || n.tag || 'node')}</span>
                        <span style="white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(n.label || n.name || n.placeholder || n.value || n.tag || '')}</span>
                      </span>
                      <button type="button" class="btn xs primary" data-cockpit-ax-click="${esc(n.ref)}">${esc(t('ax.click'))}</button>
                    </div>
                  `).join('')}
                </div>
              </div>
            </div>

            <!-- Engine B: Hybrid Local Browser Network & Intranet Relay -->
            <div class="panel" style="background:var(--ink-0);">
              <div class="panel-head">
                <div class="panel-head-title">
                  <span class="led ${this.hybridEdge.connected ? 'ok' : 'warn'}"></span>
                  <span>Engine B · ${esc(t('cockpit.hybrid.engine_b'))}</span>
                  <span class="pill ${this.hybridEdge.connected ? 'ok' : 'warn'}">
                    ${this.hybridEdge.connected ? `Relay Active (${this.hybridLease?.lease_id})` : 'Auto-Connect on Navigate'}
                  </span>
                </div>
              </div>
              <div class="panel-body">
                <form style="display:flex;gap:6px;" id="cockpit-hybrid-url-form">
                  <input class="input mono" id="cockpit-hybrid-url-input" style="flex:1;" value="${esc(this.hybridUrl)}" placeholder="http://intranet.corp.local/erp-metrics" />
                  <button type="submit" class="btn xs primary" ${this.busy ? 'disabled' : ''}>
                    ${esc(t('cockpit.hybrid.fetch_btn'))}
                  </button>
                </form>

                ${this.hybridNavResult ? `
                  <div style="display:flex;align-items:center;justify-content:space-between;font-size:var(--text-2xs);font-family:var(--font-mono);color:var(--fg-2);">
                    <span>HTTP ${this.hybridNavResult.status_code} · via <strong>${esc(this.hybridNavResult.via)}</strong> · ${esc(this.hybridNavResult.title)}</span>
                    <a href="${esc(hybridProxySrc)}" target="_blank" rel="noreferrer" style="color:var(--info);">/peer-proxy ↗</a>
                  </div>
                  <iframe
                    title="Hybrid Local Browser Proxied View"
                    src="${esc(hybridProxySrc)}"
                    style="width:100%;height:195px;border:1px solid var(--accent);border-radius:var(--radius-sm);background:var(--ink-1);"
                  ></iframe>
                ` : `
                  <div style="padding:26px 16px;text-align:center;color:var(--fg-3);font-size:var(--text-xs);border:1px dashed var(--line-strong);border-radius:var(--radius-sm);">
                    ${esc(t('cockpit.hybrid.relay_hint'))}
                  </div>
                `}
              </div>
            </div>
          </div>
        </div>
      </section>
    `;
  }

  _bindEvents() {
    this.root.querySelector('#cockpit-clear-err')?.addEventListener('click', () => {
      this.bannerError = '';
      this.render();
    });
    this.root.querySelector('#cockpit-clear-notice')?.addEventListener('click', () => {
      this.statusNotice = '';
      this.render();
    });

    this.root.querySelectorAll('[data-cockpit-layout]').forEach((btn) => {
      btn.addEventListener('click', () => {
        this.layoutMode = btn.getAttribute('data-cockpit-layout') || 'all';
        this.render();
      });
    });

    // 1. Internal Terminal events
    this.root.querySelector('#cockpit-term-reconnect-btn')?.addEventListener('click', () => {
      this.connectInternalTerminal();
    });
    this.root.querySelector('#cockpit-term-ctrlc-btn')?.addEventListener('click', () => {
      this.termClient.sendInterrupt();
    });
    this.root.querySelector('#cockpit-term-tab-btn')?.addEventListener('click', () => {
      const inp = this.root.querySelector('#cockpit-term-input');
      if (inp && inp.value) {
        this.termClient.sendInput(inp.value + '\t');
        inp.value = '';
      } else {
        this.termClient.sendInput('\t');
      }
    });
    this.root.querySelector('#cockpit-term-form')?.addEventListener('submit', (e) => {
      e.preventDefault();
      const inp = this.root.querySelector('#cockpit-term-input');
      if (inp && inp.value) {
        this.termClient.sendLine(inp.value);
        inp.value = '';
      }
    });
    this.root.querySelectorAll('[data-cockpit-term-cmd]').forEach((btn) => {
      btn.addEventListener('click', () => {
        this.termClient.sendLine(btn.getAttribute('data-cockpit-term-cmd') || '');
      });
    });

    this.root.querySelector('#cockpit-seed-upload-btn')?.addEventListener('click', () => {
      void this.uploadFileToInternalLinux(
        'browser_handoff_report.txt',
        `Kernuq Browser -> Internal WASM-Linux Airlock File\nTimestamp: ${new Date().toISOString()}\nStatus: VERIFIED\n`
      );
    });
    this.root.querySelector('#cockpit-file-input')?.addEventListener('change', async (e) => {
      const f = e.target.files?.[0];
      if (!f) return;
      const txt = await f.text();
      await this.uploadFileToInternalLinux(f.name, txt);
    });
    this.root.querySelectorAll('[data-cockpit-dl]').forEach((btn) => {
      btn.addEventListener('click', () => {
        void this.downloadFromInternalLinux(btn.getAttribute('data-cockpit-dl') || '');
      });
    });

    // 2. Internal Desktop VNC events
    this.root.querySelector('#cockpit-desk-wake-btn')?.addEventListener('click', () => {
      void this.wakeInternalDesktopWithLab();
    });
    this.root.querySelector('#cockpit-desk-wake-hero')?.addEventListener('click', () => {
      void this.wakeInternalDesktopWithLab();
    });
    this.root.querySelector('#cockpit-desk-freeze-btn')?.addEventListener('click', () => {
      void this.freezeInternalDesktop();
    });
    this.root.querySelector('#cockpit-desk-clipboard-btn')?.addEventListener('click', () => {
      if (this.vnc) {
        this.vnc.sendClipboardText('Kernuq-Cockpit-Clipboard-Sync');
        this.statusNotice = 'Synced clipboard text into internal VNC desktop!';
        this.render();
      }
    });

    const stage = this.root.querySelector('#cockpit-vnc-stage');
    const canvas = this.root.querySelector('#cockpit-vnc-canvas');
    if (stage && canvas) {
      canvas.addEventListener('mousedown', (e) => {
        stage.focus();
        this.pointerMask = e.button === 2 ? 4 : e.button === 1 ? 2 : 1;
        if (this.vnc) this.vnc.sendPointerEvent(this.pointerMask, e.clientX, e.clientY, canvas);
      });
      canvas.addEventListener('mousemove', (e) => {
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
      stage.addEventListener('keydown', (e) => {
        const ks = mapDomKeyToX11Keysym(e);
        if (!ks) return;
        e.preventDefault();
        if (this.vnc) this.vnc.sendKeyEvent(true, ks);
      });
      stage.addEventListener('keyup', (e) => {
        const ks = mapDomKeyToX11Keysym(e);
        if (!ks) return;
        e.preventDefault();
        if (this.vnc) this.vnc.sendKeyEvent(false, ks);
      });
    }

    // 3. Dual-Engine Hybrid Browser events
    this.root.querySelector('#cockpit-internal-url-form')?.addEventListener('submit', (e) => {
      e.preventDefault();
      const u = this.root.querySelector('#cockpit-internal-url-input')?.value || '';
      void this.openInternalBrowserUrl(u);
    });
    this.root.querySelector('#cockpit-ax-refresh-btn')?.addEventListener('click', () => {
      void this.extractInternalAxSnapshot();
    });
    this.root.querySelectorAll('[data-cockpit-ax-click]').forEach((btn) => {
      btn.addEventListener('click', () => {
        void this.clickInternalAxNode(btn.getAttribute('data-cockpit-ax-click') || '');
      });
    });
    this.root.querySelectorAll('[data-cockpit-tab]').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const tid = btn.getAttribute('data-cockpit-tab');
        if (!tid) return;
        const r = await this.rpc.call('sandbox.browser_tabs', { op: 'switch', tab_id: tid });
        this.browserTabs = r?.tabs || [];
        this.render();
      });
    });

    this.root.querySelector('#cockpit-hybrid-url-form')?.addEventListener('submit', (e) => {
      e.preventDefault();
      const u = this.root.querySelector('#cockpit-hybrid-url-input')?.value || '';
      void this.navigateHybridLocalBrowser(u);
    });
    this.root.querySelector('#cockpit-project-hybrid-btn')?.addEventListener('click', () => {
      void this.projectHybridSnapshotIntoInternalChrome();
    });
    this.root.querySelector('#cockpit-open-local-tab-btn')?.addEventListener('click', () => {
      const target = this.internalUrl.startsWith('http') ? this.internalUrl : 'https://example.com';
      window.open(target, '_blank', 'noopener,noreferrer');
    });
  }
}
