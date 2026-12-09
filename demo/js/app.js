/**
 * app.js — Kernuq Live Capability Reference Showcase Portal Controller
 * Extensible multi-batch registry + Live Instance Connection Bar + Wire Protocol Inspector.
 */
import { t, getLang, setLang, onLangChange } from './i18n.js';
import { KernuqRpcClient } from './kernuq-sdk.js';
import { WasmLinuxShowcase } from './demos/wasm-linux-showcase.js';
import { BrowserLinuxShowcase } from './demos/browser-linux-showcase.js';
import { BrowserRelayShowcase } from './demos/browser-relay-showcase.js';
import { InternalCockpitShowcase } from './demos/internal-cockpit-showcase.js';

function esc(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');
}

const DEMO_REGISTRY = [
  {
    id: 'wasm_linux',
    group: 'batch1',
    labelKey: 'rail.item.wasm_linux',
    live: true,
    mount: (ctx) => new WasmLinuxShowcase(ctx),
  },
  {
    id: 'browser_linux',
    group: 'batch1',
    labelKey: 'rail.item.browser_linux',
    live: true,
    mount: (ctx) => new BrowserLinuxShowcase(ctx),
  },
  {
    id: 'browser_relay',
    group: 'batch1',
    labelKey: 'rail.item.browser_relay',
    live: true,
    mount: (ctx) => new BrowserRelayShowcase(ctx),
  },
  {
    id: 'internal_cockpit',
    group: 'batch1',
    labelKey: 'rail.item.internal_cockpit',
    live: true,
    mount: (ctx) => new InternalCockpitShowcase(ctx),
  },
  {
    id: 'sdui_v2',
    group: 'upcoming',
    labelKey: 'rail.item.sdui_v2',
    live: false,
  },
  {
    id: 'cortex_loop',
    group: 'upcoming',
    labelKey: 'rail.item.cortex_loop',
    live: false,
  },
  {
    id: 'gitkern',
    group: 'upcoming',
    labelKey: 'rail.item.gitkern',
    live: false,
  },
  {
    id: 'conduits',
    group: 'upcoming',
    labelKey: 'rail.item.conduits',
    live: false,
  },
];

const urlParams = new URLSearchParams(window.location.search);
const initialOrigin = urlParams.get('kernuq') ?? localStorage.getItem('kernuq-demo-origin') ?? '';
const initialTheme = urlParams.get('theme') || localStorage.getItem('kernuq-demo-theme') || 'dark';
const requestedDemo = urlParams.get('demo') || 'wasm_linux';

let theme = initialTheme === 'light' ? 'light' : 'dark';
document.documentElement.dataset.theme = theme;
if (urlParams.get('lang')) {
  setLang(urlParams.get('lang'));
} else {
  document.documentElement.lang = getLang();
}

const rpc = new KernuqRpcClient({
  baseUrl: initialOrigin,
  token: '',
  getLocale: () => getLang(),
});

let connState = { ok: false, latencyMs: 0, nodeId: '', mode: '' };
let wireOpen = false;
let activeDemoId = DEMO_REGISTRY.some((d) => d.id === requestedDemo && d.live) ? requestedDemo : 'wasm_linux';
let activeDemoInstance = null;

function setTheme(next) {
  theme = next === 'light' ? 'light' : 'dark';
  localStorage.setItem('kernuq-demo-theme', theme);
  document.documentElement.dataset.theme = theme;
  renderChrome();
}

function selectDemo(nextId) {
  if (nextId === activeDemoId) return;
  const spec = DEMO_REGISTRY.find((d) => d.id === nextId && d.live);
  if (!spec) return;
  activeDemoId = spec.id;
  const nextUrl = new URL(window.location.href);
  nextUrl.searchParams.set('demo', activeDemoId);
  window.history.replaceState({}, '', nextUrl.toString());
  renderChrome();
  mountActiveDemo();
  if (connState.ok && activeDemoInstance && typeof activeDemoInstance.bootstrap === 'function') {
    void activeDemoInstance.bootstrap();
  }
}

async function checkConnectionAndRefresh() {
  try {
    const h = await rpc.probeHealth();
    let nodeId = h.data?.node_id || h.data?.node || 'kernuq-live';
    let mode = h.data?.mode || '';
    try {
      const uiSt = await rpc.call('system.ui.status', {});
      if (uiSt?.node_id) nodeId = uiSt.node_id;
      if (uiSt?.mode) mode = uiSt.mode;
    } catch {
      /* non-owner actor may not call system.ui.status */
    }
    connState = { ok: h.ok, latencyMs: h.latencyMs, nodeId, mode };
    renderChrome();
    if (activeDemoInstance && typeof activeDemoInstance.bootstrap === 'function') {
      await activeDemoInstance.bootstrap();
    }
  } catch (err) {
    connState = { ok: false, latencyMs: 0, nodeId: '', error: err.message };
    renderChrome();
  }
}

function renderChrome() {
  const railEl = document.getElementById('demo-rail');
  const topEl = document.getElementById('demo-topbar');
  const wireEl = document.getElementById('demo-wire-container');

  if (railEl) {
    const batch1 = DEMO_REGISTRY.filter((d) => d.group === 'batch1');
    const upcoming = DEMO_REGISTRY.filter((d) => d.group === 'upcoming');
    railEl.innerHTML = `
      <div class="brand-box">
        <div class="brand-mark" aria-hidden="true">
          <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2">
            <circle cx="12" cy="12" r="4"></circle>
            <path d="M12 2v4M12 18v4M4.93 4.93l2.83 2.83M16.24 16.24l2.83 2.83M2 12h4M18 12h4"></path>
          </svg>
        </div>
        <div class="brand-title">
          <b>${esc(t('brand.title'))}</b>
          <span>${esc(t('brand.sub'))}</span>
        </div>
      </div>

      <div class="rail-group">
        <div class="rail-group-label">${esc(t('rail.group.batch1'))}</div>
        ${batch1.map((item) => `
          <button type="button" class="rail-item ${activeDemoId === item.id ? 'active' : ''}" data-demo-id="${item.id}">
            <span class="rail-dot"></span>
            <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;">${esc(t(item.labelKey))}</span>
            <span class="rail-badge live">${esc(t('rail.badge.live'))}</span>
          </button>
        `).join('')}
      </div>

      <div class="rail-group">
        <div class="rail-group-label">${esc(t('rail.group.upcoming'))}</div>
        ${upcoming.map((item) => `
          <button type="button" class="rail-item" disabled>
            <span class="rail-dot"></span>
            <span style="min-width:0;overflow:hidden;text-overflow:ellipsis;">${esc(t(item.labelKey))}</span>
            <span class="rail-badge">${esc(t('rail.badge.next'))}</span>
          </button>
        `).join('')}
      </div>

      <div class="rail-footer">
        <div>${esc(t('rail.footer.note'))}</div>
        ${connState.mode === 'dir' ? `
          <a class="btn xs" href="/_kernuq/console/" target="_blank" rel="noreferrer" style="text-decoration:none;">
            ${esc(t('top.rescue_console'))} ↗
          </a>
        ` : ''}
      </div>
    `;

    railEl.querySelectorAll('[data-demo-id]').forEach((btn) => {
      btn.addEventListener('click', () => {
        selectDemo(btn.getAttribute('data-demo-id') || 'wasm_linux');
      });
    });
  }

  if (topEl) {
    const lang = getLang();
    topEl.innerHTML = `
      <div class="conn-pill" id="conn-status-pill">
        <span class="led ${connState.ok ? 'ok' : 'err'}"></span>
        <span>${connState.ok ? `${esc(t('top.connected'))} · ${esc(connState.nodeId)} (${connState.latencyMs}ms)` : esc(t('top.disconnected'))}</span>
      </div>

      <form class="conn-form" id="conn-origin-form">
        <input
          class="input mono"
          id="conn-origin-input"
          style="flex:1;min-width:170px;"
          value="${esc(rpc.baseUrl)}"
          placeholder="${esc(t('top.origin_placeholder'))}"
        />
        <input
          class="input mono"
          id="conn-token-input"
          type="password"
          style="width:155px;"
          value="${esc(rpc.token)}"
          placeholder="${esc(t('top.token_placeholder'))}"
        />
        <button type="submit" class="btn xs primary">${esc(t('top.connect_btn'))}</button>
      </form>

      <div class="topbar-actions">
        <button type="button" class="btn xs ${wireOpen ? 'primary' : ''}" id="toggle-wire-btn">
          ${esc(t('top.wire_btn'))} (${rpc.wireLog.length})
        </button>

        <div class="seg" role="group" aria-label="Language">
          <button type="button" class="${lang === 'zh-CN' ? 'active' : ''}" data-set-lang="zh-CN">中文</button>
          <button type="button" class="${lang === 'en' ? 'active' : ''}" data-set-lang="en">EN</button>
        </div>

        <div class="seg" role="group" aria-label="Theme">
          <button type="button" class="${theme === 'dark' ? 'active' : ''}" data-set-theme="dark">Dark</button>
          <button type="button" class="${theme === 'light' ? 'active' : ''}" data-set-theme="light">Light</button>
        </div>
      </div>
    `;

    const connForm = topEl.querySelector('#conn-origin-form');
    if (connForm) {
      connForm.addEventListener('submit', (e) => {
        e.preventDefault();
        const oVal = topEl.querySelector('#conn-origin-input')?.value || '';
        const tVal = topEl.querySelector('#conn-token-input')?.value || '';
        localStorage.setItem('kernuq-demo-origin', oVal.trim());
        rpc.setConnection({ baseUrl: oVal, token: tVal });
        void checkConnectionAndRefresh();
      });
    }

    topEl.querySelector('#toggle-wire-btn')?.addEventListener('click', () => {
      wireOpen = !wireOpen;
      renderChrome();
    });

    topEl.querySelectorAll('[data-set-lang]').forEach((btn) => {
      btn.addEventListener('click', () => setLang(btn.getAttribute('data-set-lang')));
    });

    topEl.querySelectorAll('[data-set-theme]').forEach((btn) => {
      btn.addEventListener('click', () => setTheme(btn.getAttribute('data-set-theme')));
    });
  }

  if (wireEl) {
    if (!wireOpen) {
      wireEl.innerHTML = '';
    } else {
      wireEl.innerHTML = `
        <section class="wire-drawer">
          <div class="panel-head">
            <div class="panel-head-title">
              <span>${esc(t('wire.title'))}</span>
              <span class="pill info">${rpc.wireLog.length} frames</span>
            </div>
            <button type="button" class="btn xs ghost" id="clear-wire-btn">${esc(t('wire.clear'))}</button>
          </div>
          <div class="wire-log-list">
            ${rpc.wireLog.length === 0 ? `<div style="padding:12px;color:var(--fg-3);">No RPC calls recorded yet.</div>` : rpc.wireLog.map((w) => `
              <div class="wire-row">
                <span style="color:var(--fg-3);">${esc(w.ts)}</span>
                <strong style="color:var(--${w.ok ? 'accent' : 'urgent'});">${esc(w.method)}</strong>
                <span class="pill ${w.ok ? 'ok' : 'err'}">${w.durationMs}ms</span>
                <span style="color:var(--fg-2);white-space:nowrap;overflow:hidden;text-overflow:ellipsis;">${esc(w.summary)}</span>
              </div>
            `).join('')}
          </div>
        </section>
      `;
      wireEl.querySelector('#clear-wire-btn')?.addEventListener('click', () => rpc.clearWireLog());
    }
  }
}

function mountActiveDemo() {
  const mainEl = document.getElementById('demo-view-root');
  if (!mainEl) return;
  if (activeDemoInstance && typeof activeDemoInstance.destroy === 'function') {
    activeDemoInstance.destroy();
  }
  const spec = DEMO_REGISTRY.find((d) => d.id === activeDemoId && d.live) || DEMO_REGISTRY[0];
  activeDemoInstance = spec.mount({
    rootEl: mainEl,
    rpcClient: rpc,
    onGlobalStatus: () => renderChrome(),
  });
  activeDemoInstance.render();
}

rpc.onWire(() => {
  const wireBtn = document.getElementById('toggle-wire-btn');
  if (wireBtn) wireBtn.textContent = `${t('top.wire_btn')} (${rpc.wireLog.length})`;
  if (wireOpen) renderChrome();
});

onLangChange(() => {
  renderChrome();
  if (activeDemoInstance) activeDemoInstance.render();
});

renderChrome();
mountActiveDemo();
void checkConnectionAndRefresh();
