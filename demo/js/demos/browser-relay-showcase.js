/**
 * browser-relay-showcase.js — Module 3: Browser-Relayed Screen Share, Remote Control, PTY & File Manager
 * ======================================================================================================
 * Demonstrates Kernuq's zero-public-IP Browser Reverse Bridge (`peer.lease.*` + `/c/<lease>/claim` + `/krbp/ws`
 * 16-byte `KRBP` binary streams + `/terminal/ws?lease_id=...` + `vfs://client/<session>/<alias>/*`) end-to-end:
 *   1. Screen Sharing: W3C `getDisplayMedia` or live interactive browser canvas -> 16-byte `KRBP` binary PNG
 *      frames -> received by Operator via `peer.desktop.frame`.
 *   2. Remote Control: `[0..1000] × [0..1000]` affine coordinates via `peer.desktop.actuate` (`left_click`,
 *      `type_text`, `scroll`), Copper Click-Echo crosshair, `view_only` / `confirm_key_steps` / `full_auto`
 *      consent gears, and `Esc × 2` (`< 450ms`) Spinal Emergency Stop (`krbp.computer.emergency_stop`).
 *   3. Remote Terminal: Bidirectional streaming WebSocket PTY (`/terminal/ws?lease_id=<lease_id>`) + `peer.shell.exec`.
 *   4. Remote File Management: Full `vfs://client/<session>/edge_workspace` directory tree, streaming binary
 *      read/write, delete, and 1-click OPFS snapshot rollback (`krbp.vfs.stat|read|write|remove` & `krbp.undo`).
 */
import { t } from '../i18n.js';
import {
  BrowserLinuxKernel,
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

export class BrowserRelayShowcase {
  constructor({ rootEl, rpcClient }) {
    this.root = rootEl;
    this.rpc = rpcClient;

    this.activeTab = 'screen_share'; // screen_share | remote_control | remote_pty | remote_vfs
    this.busy = false;
    this.bannerError = '';
    this.statusNotice = '';

    this.browserKernel = new BrowserLinuxKernel();
    this.edgeAgent = new KernuqKrbpEdgeAgent({
      rpcClient: this.rpc,
      browserKernel: this.browserKernel,
      onEvent: (ev) => this._handleEdgeEvent(ev),
    });

    this.lease = null;
    this.registeredComputeUri = '';
    this.emailResult = null;

    // Screen & Remote Control state
    this.remoteFrame = null; // { ok, mime_type, data_base64, width, height }
    this.autoPollScreen = false;
    this._pollTimer = null;
    this.lastEscTs = 0;
    this._escHandler = (e) => {
      if (e.key === 'Escape' && this.edgeAgent.connected) {
        const now = performance.now();
        if (now - this.lastEscTs < 450) {
          this.edgeAgent.triggerEmergencyStop('double_escape_shortcut');
          this.render();
        }
        this.lastEscTs = now;
      }
    };

    // Remote Streaming PTY state
    this.ptyText = '';
    this.ptyConnected = false;
    this.ptyMeta = null;
    this.ptyClient = new KernuqTerminalWsClient({
      onReady: (meta) => {
        this.ptyMeta = meta;
        this._patchPtyDom();
      },
      onOutput: (chunk) => {
        this.ptyText = appendTerminalStreamText(this.ptyText, chunk);
        this._patchPtyDom();
      },
      onStateChange: (st) => {
        this.ptyConnected = Boolean(st.connected);
        this._patchPtyDom();
      },
    });
    this.execOneShotResult = null;

    // Remote VFS (`vfs://client/<session>/edge_workspace`) state
    this.vfsRelDir = '';
    this.vfsEntries = [];
    this.vfsSelectedRelPath = 'src/edge_agent.ts';
    this.vfsEditorContent = '';
  }

  async bootstrap() {
    window.addEventListener('keydown', this._escHandler);
    this.edgeAgent.renderSyntheticSurface();
    this.render();
  }

  destroy() {
    window.removeEventListener('keydown', this._escHandler);
    if (this._pollTimer) {
      clearInterval(this._pollTimer);
      this._pollTimer = null;
    }
    this.ptyClient.disconnect();
    this.edgeAgent.disconnect();
  }

  _handleEdgeEvent(ev) {
    if (ev.type === 'estop' || ev.type === 'resumed' || ev.type === 'disconnected') {
      this.render();
    } else if (ev.type === 'actuated') {
      this._refreshGuestPreviewCanvas();
    }
  }

  _patchPtyDom() {
    const pre = this.root.querySelector('#relay-pty-screen');
    if (pre) {
      pre.textContent = this.ptyText || '(Connecting to remote browser PTY...)';
      pre.scrollTop = pre.scrollHeight;
    }
    const badge = this.root.querySelector('#relay-pty-status-pill');
    if (badge) {
      badge.textContent = this.ptyConnected ? `WS PTY LIVE (${this.ptyMeta?.shell || 'browser-bsh'})` : 'WS PTY IDLE';
      badge.className = `pill ${this.ptyConnected ? 'ok' : 'warn'}`;
    }
  }

  _refreshGuestPreviewCanvas() {
    const img = this.root.querySelector('#relay-guest-preview-img');
    if (img && this.edgeAgent.syntheticCanvas) {
      img.src = this.edgeAgent.syntheticCanvas.toDataURL('image/png');
    }
  }

  _clientVfsUri(relPath = '') {
    const sid = this.edgeAgent.claim?.session_id;
    if (!sid) return '';
    const clean = String(relPath || '').replace(/^\/+/, '');
    return clean
      ? `vfs://client/${sid}/${this.edgeAgent.mountAlias}/${clean}`
      : `vfs://client/${sid}/${this.edgeAgent.mountAlias}`;
  }

  async createAndConnectBrowserEdge() {
    this.busy = true;
    this.bannerError = '';
    this.statusNotice = '';
    this.render();
    try {
      const created = await this.rpc.call('peer.lease.create', {
        label: 'Browser Relayed Edge Workstation',
        input_mode: this.edgeAgent.inputMode,
        ttl_seconds: 1800,
        requested_scopes: this.edgeAgent.grantedScopes,
      });
      this.lease = created.lease;
      await this.edgeAgent.claimAndConnect(this.lease);

      const reg = await this.rpc.call('peer.lease.register_compute', {
        lease_id: this.lease.lease_id,
        title: 'Borrowed Browser WASM-Linux Pod',
      });
      this.registeredComputeUri = reg.compute_uri || '';
      if (reg.lease) this.lease = reg.lease;

      // 1. Pull first live remote screen frame through kernuq
      await this.refreshOperatorFrame(true);
      // 2. Connect streaming /terminal/ws?lease_id=...
      this.connectRemotePty();
      // 3. Load remote VFS root & default file over KRBP binary stream
      await this.refreshRemoteVfsDir('');
      await this.readRemoteVfsFile('src/edge_agent.ts');
    } catch (err) {
      this.bannerError = err.message;
    } finally {
      this.busy = false;
      this.render();
    }
  }

  async revokeCurrentLease() {
    if (!this.lease) return;
    this.busy = true;
    this.render();
    try {
      this.ptyClient.disconnect();
      this.edgeAgent.disconnect();
      await this.rpc.call('peer.lease.revoke', { lease_id: this.lease.lease_id });
      this.lease = null;
      this.remoteFrame = null;
      this.registeredComputeUri = '';
      this.ptyText = '';
      this.vfsEntries = [];
    } catch (err) {
      this.bannerError = err.message;
    } finally {
      this.busy = false;
      this.render();
    }
  }

  async sendEmailInviteTest() {
    if (!this.lease) return;
    try {
      this.bannerError = '';
      const res = await this.rpc.call('peer.lease.send_email', {
        lease_id: this.lease.lease_id,
        to_email: 'colleague@example.com',
        note: 'Join zero-public-IP browser relay session',
      });
      this.emailResult = res;
      this.statusNotice = `Invite prepared (${res.sent_via}) -> ${res.to_email}`;
      this.render();
    } catch (err) {
      this.bannerError = err.message;
      this.render();
    }
  }

  async refreshOperatorFrame(forceCapture = true) {
    if (!this.lease) return;
    try {
      const frame = await this.rpc.call('peer.desktop.frame', {
        lease_id: this.lease.lease_id,
        capture: Boolean(forceCapture),
      });
      if (frame && frame.ok) {
        this.remoteFrame = frame;
      }
      this.render();
    } catch (err) {
      this.bannerError = err.message;
      this.render();
    }
  }

  toggleAutoPollScreen() {
    this.autoPollScreen = !this.autoPollScreen;
    if (this._pollTimer) {
      clearInterval(this._pollTimer);
      this._pollTimer = null;
    }
    if (this.autoPollScreen) {
      this._pollTimer = setInterval(() => {
        if (this.edgeAgent.connected && (this.activeTab === 'screen_share' || this.activeTab === 'remote_control')) {
          void this.refreshOperatorFrame(true);
        }
      }, 1600);
    }
    this.render();
  }

  async actuateRemoteDesktop(op, extra = {}) {
    if (!this.lease) return;
    try {
      this.bannerError = '';
      await this.rpc.call('peer.desktop.actuate', {
        lease_id: this.lease.lease_id,
        op,
        force_browser_gear: true,
        ...extra,
      });
      await this.refreshOperatorFrame(false);
    } catch (err) {
      this.bannerError = err.message;
      this.render();
    }
  }

  connectRemotePty() {
    if (!this.lease) return;
    this.ptyText = '';
    const wsUrl = this.rpc.resolveWsUrl(`/terminal/ws?lease_id=${encodeURIComponent(this.lease.lease_id)}`);
    this.ptyClient.connect(wsUrl);
  }

  async runOneShotRemoteExec(cmd) {
    if (!this.lease) return;
    try {
      this.bannerError = '';
      this.execOneShotResult = await this.rpc.call('peer.shell.exec', {
        lease_id: this.lease.lease_id,
        command: cmd,
      });
      this.render();
    } catch (err) {
      this.bannerError = err.message;
      this.render();
    }
  }

  async refreshRemoteVfsDir(relDir = this.vfsRelDir) {
    if (!this.edgeAgent.claim) return;
    const uri = this._clientVfsUri(relDir);
    try {
      this.bannerError = '';
      const st = await this.rpc.call('krbp.vfs.stat', { uri });
      this.vfsRelDir = relDir;
      const rawEntries = st?.meta?.extra?.entries || st?.extra?.entries || st?.entries;
      this.vfsEntries = Array.isArray(rawEntries) ? rawEntries : [];
      this.render();
    } catch (err) {
      this.bannerError = err.message;
      this.render();
    }
  }

  async readRemoteVfsFile(relPath) {
    if (!this.edgeAgent.claim) return;
    const clean = String(relPath || '').replace(/^\/+/, '');
    const uri = this._clientVfsUri(clean);
    try {
      this.bannerError = '';
      const res = await this.rpc.call('krbp.vfs.read', { uri });
      this.vfsSelectedRelPath = clean;
      this.vfsEditorContent = res?.text ?? '';
      this.render();
    } catch (err) {
      this.bannerError = err.message;
      this.render();
    }
  }

  async writeRemoteVfsFile(relPath, content) {
    if (!this.edgeAgent.claim) return;
    const clean = String(relPath || '').replace(/^\/+/, '');
    const uri = this._clientVfsUri(clean);
    try {
      this.bannerError = '';
      await this.rpc.call('krbp.vfs.write', { uri, content });
      this.vfsSelectedRelPath = clean;
      await this.refreshRemoteVfsDir(this.vfsRelDir);
      await this.readRemoteVfsFile(clean);
      this.statusNotice = `Wrote ${uri} over KRBP binary stream (OPFS undo snapshot recorded)`;
      this.render();
    } catch (err) {
      this.bannerError = err.message;
      this.render();
    }
  }

  async undoRemoteVfsFile(relPath = this.vfsSelectedRelPath) {
    if (!this.edgeAgent.claim) return;
    const clean = String(relPath || '').replace(/^\/+/, '');
    const uri = this._clientVfsUri(clean);
    try {
      this.bannerError = '';
      await this.rpc.call('krbp.undo', { uri });
      await this.refreshRemoteVfsDir(this.vfsRelDir);
      await this.readRemoteVfsFile(clean);
      this.statusNotice = `Rolled back ${uri} from Guest Browser OPFS snapshot ring!`;
      this.render();
    } catch (err) {
      this.bannerError = err.message;
      this.render();
    }
  }

  async removeRemoteVfsFile(relPath) {
    if (!this.edgeAgent.claim) return;
    const clean = String(relPath || '').replace(/^\/+/, '');
    const uri = this._clientVfsUri(clean);
    try {
      this.bannerError = '';
      await this.rpc.call('krbp.vfs.remove', { uri, recursive: false });
      await this.refreshRemoteVfsDir(this.vfsRelDir);
      this.statusNotice = `Deleted ${uri} on remote browser mount`;
      this.render();
    } catch (err) {
      this.bannerError = err.message;
      this.render();
    }
  }

  render() {
    const connected = this.edgeAgent.connected;
    const sid = this.edgeAgent.claim?.session_id || '—';
    const guestDataUrl = this.edgeAgent.syntheticCanvas.toDataURL('image/png');
    const remoteImgSrc = this.remoteFrame?.data_base64
      ? `data:${this.remoteFrame.mime_type || 'image/png'};base64,${this.remoteFrame.data_base64}`
      : '';

    const tabs = [
      { id: 'screen_share', tag: 'KRBP Binary Stream', title: t('relay.tab.screen.title'), desc: t('relay.tab.screen.desc') },
      { id: 'remote_control', tag: '[0..1000] + Esc×2', title: t('relay.tab.control.title'), desc: t('relay.tab.control.desc') },
      { id: 'remote_pty', tag: '/terminal/ws PTY', title: t('relay.tab.pty.title'), desc: t('relay.tab.pty.desc') },
      { id: 'remote_vfs', tag: 'vfs://client/* + Undo', title: t('relay.tab.vfs.title'), desc: t('relay.tab.vfs.desc') },
    ];

    this.root.innerHTML = `
      <section class="module-head">
        <div class="module-head-title">
          <div class="module-eyebrow">
            <span>peer.lease.* · /c/{lease_id}/claim · /krbp/ws (16B Binary Frame) · vfs://client/*</span>
          </div>
          <h1>${esc(t('relay.head.title'))}</h1>
          <p>${esc(t('relay.head.desc'))}</p>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center;">
          ${!connected ? `
            <button type="button" class="btn primary" id="relay-connect-btn" ${this.busy ? 'disabled' : ''}>
              ⚡ ${esc(t('relay.connect_btn'))}
            </button>
          ` : `
            ${this.edgeAgent.emergencyStopped ? `
              <button type="button" class="btn primary" id="relay-estop-resume-btn">
                ▶ ${esc(t('relay.resume_estop'))}
              </button>
            ` : `
              <button type="button" class="btn danger" id="relay-estop-btn">
                🛑 ${esc(t('relay.trigger_estop'))} (Esc×2)
              </button>
            `}
            <button type="button" class="btn xs" id="relay-email-btn">${esc(t('relay.send_invite'))}</button>
            <button type="button" class="btn xs ghost" id="relay-revoke-btn">${esc(t('relay.revoke_btn'))}</button>
          `}
        </div>
      </section>

      ${this.bannerError ? `
        <div class="hitl-banner" style="border-radius:var(--radius-sm);">
          <span>${esc(this.bannerError)}</span>
          <button type="button" class="btn xs ghost" id="relay-clear-err">×</button>
        </div>
      ` : ''}

      ${this.statusNotice ? `
        <div class="panel" style="padding:8px 14px;border-color:var(--accent);background:var(--accent-soft);flex-direction:row;align-items:center;justify-content:space-between;">
          <span style="font-size:var(--text-xs);font-family:var(--font-mono);color:var(--fg-1);">${esc(this.statusNotice)}</span>
          <button type="button" class="btn xs ghost" id="relay-clear-notice">×</button>
        </div>
      ` : ''}

      <!-- Lease & Scope Governance Strip -->
      <section class="panel">
        <div class="panel-head">
          <div class="panel-head-title">
            <span class="led ${!connected ? 'warn' : this.edgeAgent.emergencyStopped ? 'err' : 'ok'}"></span>
            <span>${connected ? `${esc(t('relay.lease_active'))} · ${esc(this.lease?.lease_id)} (session: ${esc(sid)})` : esc(t('relay.lease_idle'))}</span>
            ${this.registeredComputeUri ? `<span class="pill accent">${esc(this.registeredComputeUri)}</span>` : ''}
          </div>
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <div class="seg" role="group" aria-label="Input Consent Gear">
              ${['view_only', 'confirm_key_steps', 'full_auto'].map((m) => `
                <button type="button" class="${this.edgeAgent.inputMode === m ? 'active' : ''}" data-relay-mode="${m}">
                  ${m}
                </button>
              `).join('')}
            </div>
            <div style="display:flex;gap:4px;">
              ${['screen', 'shell', 'fs', 'network'].map((sc) => {
                const on = this.edgeAgent.grantedScopes.includes(sc);
                return `<button type="button" class="btn xs ${on ? 'primary' : 'ghost'}" data-relay-scope="${sc}">${sc}</button>`;
              }).join('')}
            </div>
          </div>
        </div>
        ${this.lease ? `
          <div style="padding:8px 14px;display:flex;flex-wrap:wrap;gap:14px;font-size:var(--text-2xs);font-family:var(--font-mono);color:var(--fg-2);">
            <span>Pairing Code: <strong style="color:var(--accent);">${esc(this.lease.pairing_code || '—')}</strong></span>
            <span>External Guest Claim URL: <a href="${esc(this.lease.share_url || '#')}" target="_blank" rel="noreferrer" style="color:var(--info);">${esc(this.lease.share_url || '')}</a></span>
            <span>KRBP Frames Sent: <strong>${this.edgeAgent.frameSeq}</strong></span>
          </div>
        ` : ''}
      </section>

      <!-- 4-Capability Switcher Cards -->
      <section class="relay-cards-4">
        ${tabs.map((tb) => `
          <button type="button" class="mode-card ${this.activeTab === tb.id ? 'active' : ''}" data-relay-tab="${tb.id}">
            <div class="mode-card-top">
              <span class="mode-card-tag">${esc(tb.tag)}</span>
              <span class="led ${this.activeTab === tb.id ? 'ok' : ''}"></span>
            </div>
            <b>${esc(tb.title)}</b>
            <small>${esc(tb.desc)}</small>
          </button>
        `).join('')}
      </section>

      ${this._renderActiveWorkbench(connected, guestDataUrl, remoteImgSrc)}
    `;

    this._bindEvents();
    if (this.activeTab === 'remote_pty') {
      this._patchPtyDom();
    }
  }

  _renderActiveWorkbench(connected, guestDataUrl, remoteImgSrc) {
    if (!connected) {
      return `
        <section class="panel">
          <div class="panel-body" style="align-items:center;text-align:center;padding:38px 24px;">
            <div class="pill accent">Zero Public IP · Outbound WebSocket Reverse Tunnel</div>
            <h3 style="margin:6px 0 2px;font-family:var(--font-display);">${esc(t('relay.empty.title'))}</h3>
            <p style="max-width:640px;color:var(--fg-2);font-size:var(--text-sm);margin:0 0 12px;">${esc(t('relay.empty.desc'))}</p>
            <button type="button" class="btn primary" id="relay-connect-hero-btn" ${this.busy ? 'disabled' : ''}>
              ⚡ ${esc(t('relay.connect_btn'))}
            </button>
          </div>
        </section>
      `;
    }

    if (this.activeTab === 'screen_share') {
      return `
        <section class="split-2">
          <div class="panel">
            <div class="panel-head">
              <div class="panel-head-title">
                <span class="led ok"></span>
                <span>${esc(t('relay.screen.guest_title'))}</span>
              </div>
              <div style="display:flex;gap:6px;">
                <button type="button" class="btn xs" id="relay-real-display-btn">${esc(t('relay.screen.real_btn'))}</button>
                <button type="button" class="btn xs primary" id="relay-push-frame-btn">${esc(t('relay.screen.push_btn'))}</button>
              </div>
            </div>
            <div class="panel-body">
              <img id="relay-guest-preview-img" src="${esc(guestDataUrl)}" alt="Guest Browser Surface" style="width:100%;border-radius:var(--radius-sm);border:1px solid var(--line-strong);" />
              <div style="font-size:var(--text-2xs);color:var(--fg-3);font-family:var(--font-mono);">
                Source: ${this.edgeAgent.useSyntheticScreen ? 'Browser Interactive Canvas (960×540)' : 'W3C getDisplayMedia Track'} -> 16B KRBP Header (0x4B524250) + PNG Payload
              </div>
            </div>
          </div>

          <div class="panel">
            <div class="panel-head">
              <div class="panel-head-title">
                <span class="led ${remoteImgSrc ? 'ok' : 'warn'}"></span>
                <span>${esc(t('relay.screen.operator_title'))}</span>
                ${this.remoteFrame?.width ? `<span class="pill ok">${this.remoteFrame.width}×${this.remoteFrame.height}</span>` : ''}
              </div>
              <div style="display:flex;gap:6px;">
                <button type="button" class="btn xs ${this.autoPollScreen ? 'primary' : ''}" id="relay-autopoll-btn">
                  ${this.autoPollScreen ? 'Auto-Stream: ON' : 'Auto-Stream: OFF'}
                </button>
                <button type="button" class="btn xs primary" id="relay-pull-frame-btn">${esc(t('relay.screen.pull_btn'))}</button>
              </div>
            </div>
            <div class="panel-body">
              ${remoteImgSrc ? `
                <img src="${esc(remoteImgSrc)}" alt="Operator Remote Frame" style="width:100%;border-radius:var(--radius-sm);border:1px solid var(--accent);" />
              ` : `<div style="padding:36px;text-align:center;color:var(--fg-3);">No frame pulled yet. Click Pull Frame.</div>`}
              <div style="font-size:var(--text-2xs);color:var(--fg-3);font-family:var(--font-mono);">
                Fetched via JSON-RPC <code>peer.desktop.frame</code> from running Kernuq KRBPHub visual framebuffer.
              </div>
            </div>
          </div>
        </section>
      `;
    }

    if (this.activeTab === 'remote_control') {
      return `
        <section class="split-2">
          <div class="panel">
            <div class="panel-head">
              <div class="panel-head-title">
                <span class="led ${this.edgeAgent.emergencyStopped ? 'err' : 'ok'}"></span>
                <span>${esc(t('relay.ctrl.stage_title'))}</span>
                <span class="pill accent">CoordSpace: [0..1000]</span>
              </div>
              <div style="display:flex;gap:6px;">
                <button type="button" class="btn xs primary" id="relay-click-deploy-btn">
                  🎯 ${esc(t('relay.ctrl.click_deploy'))} (145, 350)
                </button>
                <button type="button" class="btn xs" id="relay-scroll-btn">↕ Scroll</button>
              </div>
            </div>
            <div class="panel-body">
              <div style="position:relative;cursor:crosshair;" id="relay-actuate-surface">
                ${remoteImgSrc ? `
                  <img id="relay-actuate-img" src="${esc(remoteImgSrc)}" alt="Interactive Remote Desktop" style="width:100%;display:block;border-radius:var(--radius-sm);border:1px solid var(--accent);" />
                ` : `<div style="padding:40px;text-align:center;color:var(--fg-3);">Click Refresh to load remote screen</div>`}
              </div>
              <form style="display:flex;gap:8px;" id="relay-type-form">
                <input class="input mono" id="relay-type-input" style="flex:1;" placeholder="${esc(t('relay.ctrl.type_placeholder'))}" value="Deployed via KRBP Remote Control!" />
                <button type="submit" class="btn xs primary">${esc(t('relay.ctrl.type_btn'))}</button>
              </form>
            </div>
          </div>

          <div class="panel">
            <div class="panel-head">
              <div class="panel-head-title">
                <span>${esc(t('relay.ctrl.audit_title'))}</span>
                <span class="pill info">${this.edgeAgent.auditLogs.length} events</span>
              </div>
            </div>
            <div class="panel-body">
              <div class="fhs-list" style="max-height:330px;">
                ${this.edgeAgent.auditLogs.map((l) => `
                  <div class="fhs-row" style="cursor:default;">
                    <span><strong style="color:var(--accent);">[${esc(l.kind)}]</strong> ${esc(l.detail)}</span>
                    <span class="num" style="color:var(--fg-3);font-size:11px;">${esc(l.ts)}</span>
                  </div>
                `).join('')}
              </div>
            </div>
          </div>
        </section>
      `;
    }

    if (this.activeTab === 'remote_pty') {
      return `
        <section class="split-2">
          <div class="panel">
            <div class="panel-head">
              <div class="panel-head-title">
                <span class="led ${this.ptyConnected ? 'ok' : 'warn'}"></span>
                <span>${esc(t('relay.pty.title'))}</span>
                <span class="pill ${this.ptyConnected ? 'ok' : 'warn'}" id="relay-pty-status-pill">WS PTY</span>
              </div>
              <div style="display:flex;gap:6px;">
                <button type="button" class="btn xs" id="relay-pty-ctrlc">Ctrl+C</button>
                <button type="button" class="btn xs primary" id="relay-pty-reconnect">Reconnect WS</button>
              </div>
            </div>

            <pre class="term-box" id="relay-pty-screen" style="margin:0;"></pre>

            <form class="term-input-bar" id="relay-pty-form">
              <span class="term-prompt">remote-pty&gt;</span>
              <input class="term-input" id="relay-pty-input" autocomplete="off" placeholder="Type command streamed via /terminal/ws?lease_id=... -> KRBP peer.pty.input" />
              <button type="submit" class="btn xs primary">${esc(t('term.run'))}</button>
            </form>

            <div class="panel-body" style="flex-direction:row;flex-wrap:wrap;gap:6px;">
              ${[
                'uname -a',
                'wasm-run /bin/fib.wasm 20',
                'ls -la /workspace',
                'sql SELECT region, SUM(requests) FROM /workspace/telemetry.csv GROUP BY region',
              ].map((cmd) => `
                <button type="button" class="btn xs" data-relay-pty-quick="${esc(cmd)}">${esc(cmd)}</button>
              `).join('')}
            </div>
          </div>

          <div class="panel">
            <div class="panel-head">
              <div class="panel-head-title">
                <span>${esc(t('relay.pty.oneshot_title'))} (<code>peer.shell.exec</code>)</span>
              </div>
              <button type="button" class="btn xs primary" id="relay-oneshot-btn">Run peer.shell.exec</button>
            </div>
            <div class="panel-body">
              <input class="input mono" id="relay-oneshot-cmd" value="sha256sum /bin/fib.wasm && cat /workspace/.env" />
              <pre class="code-block">${esc(this.execOneShotResult ? JSON.stringify(this.execOneShotResult, null, 2) : '// Click "Run peer.shell.exec" to execute a stateless RPC shell command on the borrowed browser node.')}</pre>
            </div>
          </div>
        </section>
      `;
    }

    // Tab 4: remote_vfs
    return `
      <section class="split-2">
        <div class="panel">
          <div class="panel-head">
            <div class="panel-head-title">
              <span class="led ok"></span>
              <span>${esc(t('relay.vfs.tree_title'))}</span>
              <span class="pill info">${esc(this._clientVfsUri(this.vfsRelDir))}</span>
            </div>
            <div style="display:flex;gap:6px;">
              ${this.vfsRelDir ? `<button type="button" class="btn xs" id="relay-vfs-root-btn">/ (Root)</button>` : ''}
              <button type="button" class="btn xs primary" id="relay-vfs-refresh-btn">${esc(t('fhs.refresh'))}</button>
            </div>
          </div>
          <div class="panel-body">
            <div class="fhs-list" style="max-height:310px;">
              ${this.vfsEntries.map((e) => `
                <div class="fhs-row" style="cursor:default;">
                  <button type="button" class="btn xs ghost" style="border:0;padding:2px 4px;" data-vfs-open="${esc(e.path)}" data-vfs-isdir="${e.is_dir ? '1' : '0'}">
                    ${e.is_dir ? '📁' : '📄'} ${esc(e.name)}
                  </button>
                  <span style="display:flex;align-items:center;gap:6px;">
                    ${e.policy ? `<span class="pill ${e.policy === 'mask_secret' ? 'warn' : 'ok'}">${esc(e.policy)}</span>` : ''}
                    ${e.undo_snapshots > 0 ? `<span class="pill accent">undo:${e.undo_snapshots}</span>` : ''}
                    <span class="num" style="font-size:11px;color:var(--fg-3);">${e.byte_size || 0}B</span>
                    ${!e.is_dir ? `<button type="button" class="btn xs danger" data-vfs-rm="${esc(e.path)}">rm</button>` : ''}
                  </span>
                </div>
              `).join('')}
            </div>
          </div>
        </div>

        <div class="panel">
          <div class="panel-head">
            <div class="panel-head-title">
              <span>${esc(t('relay.vfs.editor_title'))}</span>
            </div>
            <div style="display:flex;gap:6px;">
              <button type="button" class="btn xs" id="relay-vfs-undo-btn">↺ ${esc(t('relay.vfs.undo_btn'))}</button>
              <button type="button" class="btn xs primary" id="relay-vfs-write-btn">${esc(t('relay.vfs.write_btn'))}</button>
            </div>
          </div>
          <div class="panel-body">
            <input class="input mono" id="relay-vfs-path-input" value="${esc(this.vfsSelectedRelPath)}" placeholder="src/edge_agent.ts" />
            <textarea class="fhs-editor" style="min-height:210px;" id="relay-vfs-editor">${esc(this.vfsEditorContent)}</textarea>
            <div style="font-size:var(--text-2xs);color:var(--fg-3);font-family:var(--font-mono);">
              Reads/writes stream binary chunks through <code>krbp.vfs.read</code> / <code>krbp.vfs.write</code> -> 16B <code>KRBP</code> frames -> Guest Browser OPFS with <code>krbp.undo</code> protection.
            </div>
          </div>
        </div>
      </section>
    `;
  }

  _bindEvents() {
    this.root.querySelector('#relay-clear-err')?.addEventListener('click', () => {
      this.bannerError = '';
      this.render();
    });
    this.root.querySelector('#relay-clear-notice')?.addEventListener('click', () => {
      this.statusNotice = '';
      this.render();
    });

    this.root.querySelector('#relay-connect-btn')?.addEventListener('click', () => {
      void this.createAndConnectBrowserEdge();
    });
    this.root.querySelector('#relay-connect-hero-btn')?.addEventListener('click', () => {
      void this.createAndConnectBrowserEdge();
    });
    this.root.querySelector('#relay-revoke-btn')?.addEventListener('click', () => {
      void this.revokeCurrentLease();
    });
    this.root.querySelector('#relay-email-btn')?.addEventListener('click', () => {
      void this.sendEmailInviteTest();
    });

    this.root.querySelector('#relay-estop-btn')?.addEventListener('click', () => {
      this.edgeAgent.triggerEmergencyStop('operator_panel_button');
      this.render();
    });
    this.root.querySelector('#relay-estop-resume-btn')?.addEventListener('click', async () => {
      await this.edgeAgent.resumeFromEmergencyStop();
      this.render();
    });

    this.root.querySelectorAll('[data-relay-mode]').forEach((btn) => {
      btn.addEventListener('click', () => {
        this.edgeAgent.inputMode = btn.getAttribute('data-relay-mode') || 'full_auto';
        this.edgeAgent.syncConsentAndReady();
        this.render();
      });
    });

    this.root.querySelectorAll('[data-relay-scope]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const sc = btn.getAttribute('data-relay-scope');
        if (!sc) return;
        const set = new Set(this.edgeAgent.grantedScopes);
        if (set.has(sc)) set.delete(sc);
        else set.add(sc);
        this.edgeAgent.grantedScopes = Array.from(set);
        this.edgeAgent.syncConsentAndReady();
        this.edgeAgent.syncMounts();
        this.render();
      });
    });

    this.root.querySelectorAll('[data-relay-tab]').forEach((btn) => {
      btn.addEventListener('click', () => {
        this.activeTab = btn.getAttribute('data-relay-tab') || 'screen_share';
        this.render();
      });
    });

    // Screen Share events
    this.root.querySelector('#relay-real-display-btn')?.addEventListener('click', async () => {
      try {
        await this.edgeAgent.startRealDisplayMedia();
        await this.refreshOperatorFrame(false);
      } catch (err) {
        this.bannerError = err.message;
        this.render();
      }
    });
    this.root.querySelector('#relay-push-frame-btn')?.addEventListener('click', async () => {
      await this.edgeAgent.pushScreenFrame();
      await this.refreshOperatorFrame(false);
    });
    this.root.querySelector('#relay-pull-frame-btn')?.addEventListener('click', () => {
      void this.refreshOperatorFrame(true);
    });
    this.root.querySelector('#relay-autopoll-btn')?.addEventListener('click', () => {
      this.toggleAutoPollScreen();
    });

    // Remote Control events
    this.root.querySelector('#relay-actuate-img')?.addEventListener('click', (e) => {
      const rect = e.currentTarget.getBoundingClientRect();
      const normX = Math.max(0, Math.min(1000, Math.round(((e.clientX - rect.left) / rect.width) * 1000)));
      const normY = Math.max(0, Math.min(1000, Math.round(((e.clientY - rect.top) / rect.height) * 1000)));
      void this.actuateRemoteDesktop('left_click', { x: normX, y: normY });
    });
    this.root.querySelector('#relay-click-deploy-btn')?.addEventListener('click', () => {
      void this.actuateRemoteDesktop('left_click', { x: 145, y: 350 });
    });
    this.root.querySelector('#relay-scroll-btn')?.addEventListener('click', () => {
      void this.actuateRemoteDesktop('scroll', { x: 500, y: 500, delta_y: -180 });
    });
    this.root.querySelector('#relay-type-form')?.addEventListener('submit', (e) => {
      e.preventDefault();
      const txt = this.root.querySelector('#relay-type-input')?.value || '';
      void this.actuateRemoteDesktop('type_text', { text: txt });
    });

    // Remote PTY events
    this.root.querySelector('#relay-pty-reconnect')?.addEventListener('click', () => {
      this.connectRemotePty();
    });
    this.root.querySelector('#relay-pty-ctrlc')?.addEventListener('click', () => {
      this.ptyClient.sendInterrupt();
    });
    this.root.querySelector('#relay-pty-form')?.addEventListener('submit', (e) => {
      e.preventDefault();
      const inp = this.root.querySelector('#relay-pty-input');
      if (inp && inp.value) {
        this.ptyClient.sendLine(inp.value);
        inp.value = '';
      }
    });
    this.root.querySelectorAll('[data-relay-pty-quick]').forEach((btn) => {
      btn.addEventListener('click', () => {
        this.ptyClient.sendLine(btn.getAttribute('data-relay-pty-quick') || '');
      });
    });
    this.root.querySelector('#relay-oneshot-btn')?.addEventListener('click', () => {
      const cmd = this.root.querySelector('#relay-oneshot-cmd')?.value || 'uname -a';
      void this.runOneShotRemoteExec(cmd);
    });

    // Remote VFS events
    this.root.querySelector('#relay-vfs-root-btn')?.addEventListener('click', () => {
      void this.refreshRemoteVfsDir('');
    });
    this.root.querySelector('#relay-vfs-refresh-btn')?.addEventListener('click', () => {
      void this.refreshRemoteVfsDir(this.vfsRelDir);
    });
    this.root.querySelectorAll('[data-vfs-open]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const p = btn.getAttribute('data-vfs-open') || '';
        const isDir = btn.getAttribute('data-vfs-isdir') === '1';
        if (isDir) void this.refreshRemoteVfsDir(p);
        else void this.readRemoteVfsFile(p);
      });
    });
    this.root.querySelectorAll('[data-vfs-rm]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const p = btn.getAttribute('data-vfs-rm') || '';
        if (p) void this.removeRemoteVfsFile(p);
      });
    });
    this.root.querySelector('#relay-vfs-write-btn')?.addEventListener('click', () => {
      const p = this.root.querySelector('#relay-vfs-path-input')?.value || this.vfsSelectedRelPath;
      const c = this.root.querySelector('#relay-vfs-editor')?.value ?? '';
      void this.writeRemoteVfsFile(p, c);
    });
    this.root.querySelector('#relay-vfs-undo-btn')?.addEventListener('click', () => {
      const p = this.root.querySelector('#relay-vfs-path-input')?.value || this.vfsSelectedRelPath;
      void this.undoRemoteVfsFile(p);
    });
  }
}
