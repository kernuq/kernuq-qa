/**
 * browser-linux-showcase.js — Module 2: Browser-Side Linux Runtime Environment Showcase
 * =====================================================================================
 * Demonstrates pure in-browser WASM + OPFS Linux execution paired with a live `kernuq` instance:
 *   1. Stateful Browser POSIX Shell (`BrowserLinuxKernel`) with pipelines (`|`, `&&`, `>`), `/proc`, `/etc`
 *   2. Genuine WebAssembly binary execution (`WebAssembly.instantiate` on 83-byte `/bin/fib.wasm`)
 *   3. Zero-upload local Tabular SQL analytics on `/workspace/telemetry.csv`
 *   4. OPFS `navigator.storage.getDirectory()` write-back persistence + `knq_undo_ring` 1-click time-travel rollback
 *   5. `classifyBrowserEntry` workspace guard (`.git` pass-through, `.crswap` ignore, `.env` Ring-2 redaction)
 *      + optional `window.showDirectoryPicker()` real host directory mount into `/workspace/host_mount`
 *   6. Live `/_knq_wasm/vm_host.html` scoped `COOP/COEP` compute pod + HTTP `206` Range block paging probe
 *      + `krbp.git.approve_push` protected-branch (`refs/heads/main`) approval receipt gate.
 */
import { t } from '../i18n.js';
import { BrowserLinuxKernel } from '../kernuq-edge-runtime.js';

function esc(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;');
}

export class BrowserLinuxShowcase {
  constructor({ rootEl, rpcClient }) {
    this.root = rootEl;
    this.rpc = rpcClient;
    this.kernel = new BrowserLinuxKernel();

    this.busy = false;
    this.bannerError = '';
    this.currentDir = '/workspace';
    this.selectedFile = '/workspace/src/edge_agent.ts';
    this.editorContent = '';
    this.cmdHistory = [];
    this.historyCursor = -1;
    this.termEntries = [
      {
        cmd: 'uname -a && cat /etc/os-release',
        cwd: '/workspace',
        exitCode: 0,
        durationMs: 1,
        stdout:
          'Linux browser-wasm-opfs 6.12.0-kernuq-edge #1 SMP wasm32 BrowserLinux GNU/Linux\n' +
          'NAME="Kernuq Browser WASM-Linux"\nVERSION="2026.12 (OPFS + WebAssembly)"\nID=kernuq-browser-linux\nARCH=wasm32\n',
        stderr: '',
      },
    ];

    this.podProbe = null;
    this.gitApproval = null;
    this.mountedHostFolder = '';
  }

  async bootstrap() {
    await this.kernel.initOpfs();
    this._syncEditorFromSelected();
    await this.probeWasmComputePod();
    this.render();
  }

  destroy() {
    /* Pure browser-local state + stateless RPC probes; nothing to tear down */
  }

  _syncEditorFromSelected() {
    try {
      const raw = this.kernel.readFileRaw(this.selectedFile, { maskSecrets: true });
      this.editorContent = raw instanceof Uint8Array ? `<binary WebAssembly module: ${raw.byteLength} bytes>` : String(raw);
    } catch {
      this.editorContent = '';
    }
  }

  _countUndoSnapshots() {
    let total = 0;
    for (const list of this.kernel.undoRing.values()) {
      total += list.length;
    }
    return total;
  }

  async runShellCommand(cmdLine) {
    const trimmed = String(cmdLine || '').trim();
    if (!trimmed) return;
    this.cmdHistory.push(trimmed);
    this.historyCursor = this.cmdHistory.length;
    const cwdBefore = this.kernel.cwd;
    const t0 = performance.now();
    const res = await this.kernel.exec(trimmed);
    const dur = Math.max(1, Math.round((performance.now() - t0) * 10) / 10);
    this.termEntries.push({
      cmd: trimmed,
      cwd: cwdBefore,
      exitCode: res.exitCode,
      durationMs: dur,
      stdout: res.stdout,
      stderr: res.stderr,
    });
    if (this.kernel.dirs.has(this.kernel.cwd)) {
      this.currentDir = this.kernel.cwd;
    }
    this._syncEditorFromSelected();
    this.render();
    const termEl = this.root.querySelector('#blinux-term-output');
    if (termEl) termEl.scrollTop = termEl.scrollHeight;
  }

  async runPlaybook(kind) {
    if (kind === 'wasm') {
      await this.runShellCommand(
        'ls -la /bin && wasm-run /bin/fib.wasm 20 && wasm-run /bin/fib.wasm 35 && sha256sum /bin/fib.wasm'
      );
    } else if (kind === 'sql') {
      await this.runShellCommand(
        'cat /workspace/telemetry.csv && sql SELECT region, SUM(requests), AVG(latency_ms) FROM /workspace/telemetry.csv GROUP BY region'
      );
    } else if (kind === 'opfs_undo') {
      this.selectedFile = '/workspace/src/edge_agent.ts';
      await this.runShellCommand(
        'echo "// [MUTATED IN BROWSER OPFS] experimental hotpatch v2" > /workspace/src/edge_agent.ts && cat /workspace/src/edge_agent.ts'
      );
    } else if (kind === 'guard') {
      await this.runShellCommand('ls -la /workspace && cat /workspace/.env && cat /workspace/.git/HEAD');
    }
  }

  undoSelectedFile() {
    try {
      this.bannerError = '';
      const res = this.kernel.undoFile(this.selectedFile);
      this._syncEditorFromSelected();
      this.termEntries.push({
        cmd: `[knq_undo_ring] rollback ${res.restored}`,
        cwd: this.kernel.cwd,
        exitCode: 0,
        durationMs: 0.4,
        stdout: `Restored ${res.restored} from OPFS snapshot (remaining snapshots: ${res.remainingSnapshots})\n`,
        stderr: '',
      });
      this.render();
    } catch (err) {
      this.bannerError = err.message;
      this.render();
    }
  }

  saveSelectedFile(pathStr, contentStr) {
    try {
      this.bannerError = '';
      const target = String(pathStr || this.selectedFile).trim();
      const abs = this.kernel.writeFile(target, contentStr, { backupUndo: true });
      this.selectedFile = abs;
      this._syncEditorFromSelected();
      this.render();
    } catch (err) {
      this.bannerError = err.message;
      this.render();
    }
  }

  async mountHostDirectoryPicker() {
    if (typeof window.showDirectoryPicker !== 'function') {
      this.bannerError = 'File System Access API (window.showDirectoryPicker) requires Chromium Secure Context.';
      this.render();
      return;
    }
    try {
      this.bannerError = '';
      const dirHandle = await window.showDirectoryPicker({ mode: 'read' });
      let imported = 0;
      this.kernel.dirs.add('/workspace/host_mount');
      for await (const [name, handle] of dirHandle.entries()) {
        if (imported >= 25) break;
        if (handle.kind === 'file') {
          const f = await handle.getFile();
          if (f.size <= 128 * 1024) {
            const txt = await f.text();
            this.kernel.writeFile(`/workspace/host_mount/${name}`, txt, { backupUndo: false });
            imported += 1;
          }
        }
      }
      this.mountedHostFolder = `${dirHandle.name} (${imported} files -> /workspace/host_mount)`;
      this.currentDir = '/workspace/host_mount';
      await this.runShellCommand('ls -la /workspace/host_mount');
    } catch (err) {
      if (err && err.name !== 'AbortError') {
        this.bannerError = err.message;
        this.render();
      }
    }
  }

  async probeWasmComputePod() {
    try {
      const podInfo = await this.rpc.probeWasmComputePod();
      this.podProbe = {
        ...podInfo,
        rangeHeader: podInfo.acceptRanges || 'bytes 0-31',
      };
    } catch (err) {
      this.podProbe = { error: err.message };
    }
  }

  async requestGitPushApproval() {
    this.busy = true;
    this.bannerError = '';
    this.render();
    try {
      const res = await this.rpc.call('krbp.git.approve_push', {
        host: 'github.com',
        repo: 'kernuq/browser-edge-service',
        refs: ['refs/heads/main'],
      });
      this.gitApproval = res;
    } catch (err) {
      this.bannerError = err.message;
    } finally {
      this.busy = false;
      this.render();
    }
  }

  render() {
    const entries = this.kernel.dirs.has(this.currentDir) ? this.kernel.listDir(this.currentDir) : [];
    const selectedSnapshots = (this.kernel.undoRing.get(this.selectedFile) || []).length;
    const totalUndo = this._countUndoSnapshots();
    const roots = ['/', '/bin', '/etc', '/proc', '/workspace', '/workspace/src', '/workspace/.git'];
    if (this.kernel.dirs.has('/workspace/host_mount')) roots.push('/workspace/host_mount');

    const podOk = Boolean(this.podProbe && this.podProbe.coop === 'same-origin');

    this.root.innerHTML = `
      <section class="module-head">
        <div class="module-head-title">
          <div class="module-eyebrow">
            <span>compute://browser/wasm-linux-opfs · /_knq_wasm/vm_host.html · krbp.git.approve_push</span>
          </div>
          <h1>${esc(t('blinux.head.title'))}</h1>
          <p>${esc(t('blinux.head.desc'))}</p>
        </div>
        <div style="display:flex;gap:8px;flex-wrap:wrap;">
          <button type="button" class="btn xs" id="blinux-mount-host-btn">${esc(t('blinux.mount_host'))}</button>
          <button type="button" class="btn xs primary" id="blinux-reprobe-pod-btn">${esc(t('blinux.reprobe_pod'))}</button>
        </div>
      </section>

      ${this.bannerError ? `
        <div class="hitl-banner" style="border-radius:var(--radius-sm);">
          <span>${esc(this.bannerError)}</span>
          <button type="button" class="btn xs ghost" id="blinux-clear-err">×</button>
        </div>
      ` : ''}

      <section class="kpi-grid">
        <div class="kpi-card">
          <span class="kpi-label">${esc(t('blinux.kpi.engine'))}</span>
          <span class="kpi-val">WASM32 + OPFS</span>
          <span class="kpi-sub">${this.kernel.opfsAvailable ? esc(t('blinux.kpi.opfs_ready')) : esc(t('blinux.kpi.opfs_mem'))}</span>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">${esc(t('blinux.kpi.files'))}</span>
          <span class="kpi-val">${this.kernel.files.size} files · ${totalUndo} snaps</span>
          <span class="kpi-sub">Write-Back Tx: ${this.kernel.txDirtyCount} (${esc(this.mountedHostFolder || 'Zero-Upload Sandbox')})</span>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">${esc(t('blinux.kpi.pod'))}</span>
          <span class="kpi-val">${podOk ? 'COOP/COEP ISOLATED' : 'PROBING'}</span>
          <span class="kpi-sub">HTTP Range: ${this.podProbe?.rangeStatus || '—'} ${esc(this.podProbe?.rangeHeader || '')}</span>
        </div>
        <div class="kpi-card">
          <span class="kpi-label">${esc(t('blinux.kpi.git_gate'))}</span>
          <span class="kpi-val">${this.gitApproval?.receipt_id ? 'APPROVED' : 'PROTECTED'}</span>
          <span class="kpi-sub">${esc(this.gitApproval?.receipt_id || 'refs/heads/main -> HITL Receipt Required')}</span>
        </div>
      </section>

      <section class="split-2">
        <!-- Left Column: In-Browser POSIX + WASM + SQL Interactive Shell -->
        <div class="panel">
          <div class="panel-head">
            <div class="panel-head-title">
              <span class="led ok"></span>
              <span>${esc(t('blinux.term.title'))}</span>
              <span class="pill accent">0 Server CPU · Local V8 JIT</span>
            </div>
            <div style="display:flex;gap:6px;">
              <button type="button" class="btn xs ghost" id="blinux-term-clear">${esc(t('term.clear'))}</button>
            </div>
          </div>

          <div class="term-box" id="blinux-term-output">
            ${this.termEntries.map((item) => `
              <div class="term-entry">
                <div class="term-cmd-line">
                  <span>browser@wasm-opfs:${esc(item.cwd)}$ ${esc(item.cmd)}</span>
                  <span class="term-meta">[exit=${item.exitCode} · ${item.durationMs}ms]</span>
                </div>
                ${item.stdout ? `<div class="term-stdout">${esc(item.stdout)}</div>` : ''}
                ${item.stderr ? `<div class="term-stderr">${esc(item.stderr)}</div>` : ''}
              </div>
            `).join('')}
          </div>

          <form class="term-input-bar" id="blinux-term-form">
            <span class="term-prompt">browser@wasm-opfs:${esc(this.kernel.cwd)}$</span>
            <input
              class="term-input"
              id="blinux-term-input"
              autocomplete="off"
              placeholder="${esc(t('blinux.term.placeholder'))}"
            />
            <button type="submit" class="btn xs primary">${esc(t('term.run'))}</button>
          </form>

          <div class="panel-body">
            <div style="font-size:var(--text-xs);font-weight:600;color:var(--fg-2);">${esc(t('blinux.pb.heading'))}</div>
            <div class="playbook-grid">
              <button type="button" class="playbook-btn" data-blinux-pb="wasm">
                <b>${esc(t('blinux.pb.wasm.title'))}</b>
                <span>${esc(t('blinux.pb.wasm.desc'))}</span>
              </button>
              <button type="button" class="playbook-btn" data-blinux-pb="sql">
                <b>${esc(t('blinux.pb.sql.title'))}</b>
                <span>${esc(t('blinux.pb.sql.desc'))}</span>
              </button>
              <button type="button" class="playbook-btn" data-blinux-pb="opfs_undo">
                <b>${esc(t('blinux.pb.undo.title'))}</b>
                <span>${esc(t('blinux.pb.undo.desc'))}</span>
              </button>
              <button type="button" class="playbook-btn" data-blinux-pb="guard">
                <b>${esc(t('blinux.pb.guard.title'))}</b>
                <span>${esc(t('blinux.pb.guard.desc'))}</span>
              </button>
            </div>
          </div>
        </div>

        <!-- Right Column: OPFS Explorer & Snapshot Time-Travel + Scoped /_knq_wasm Pod & Git Gate -->
        <div style="display:flex;flex-direction:column;gap:14px;">
          <div class="panel">
            <div class="panel-head">
              <div class="panel-head-title">
                <span>${esc(t('blinux.opfs.title'))}</span>
                <span class="pill info">${esc(this.currentDir)}</span>
              </div>
              ${selectedSnapshots > 0 ? `
                <button type="button" class="btn xs primary" id="blinux-undo-btn">
                  ↺ ${esc(t('blinux.opfs.undo_btn'))} (${selectedSnapshots})
                </button>
              ` : ''}
            </div>

            <div class="panel-body">
              <div class="fhs-roots">
                ${roots.map((r) => `
                  <button type="button" class="btn xs ${this.currentDir === r ? 'primary' : 'ghost'}" data-blinux-dir="${esc(r)}">
                    ${esc(r)}
                  </button>
                `).join('')}
              </div>

              <div class="fhs-list">
                ${entries.map((e) => `
                  <button type="button" class="fhs-row" data-blinux-entry="${esc(e.fullPath)}" data-is-dir="${e.isDir ? '1' : '0'}">
                    <span>${e.isDir ? '📁' : e.isBinary ? '⚙️' : '📄'} ${esc(e.name)}</span>
                    <span style="display:flex;align-items:center;gap:6px;">
                      <span class="pill ${e.policy === 'mask_secret' ? 'warn' : e.policy === 'ignore_crswap' ? 'err' : 'ok'}">${esc(e.policy)}</span>
                      ${e.undoSnapshots > 0 ? `<span class="pill accent">undo:${e.undoSnapshots}</span>` : ''}
                      <span class="num" style="color:var(--fg-3);font-size:11px;">${e.byteSize}B</span>
                    </span>
                  </button>
                `).join('')}
              </div>

              <div style="display:flex;align-items:center;gap:6px;">
                <input class="input mono" id="blinux-save-path" style="flex:1;" value="${esc(this.selectedFile)}" />
                <button type="button" class="btn xs primary" id="blinux-save-btn">${esc(t('blinux.opfs.save_btn'))}</button>
              </div>
              <textarea class="fhs-editor" id="blinux-editor">${esc(this.editorContent)}</textarea>
            </div>
          </div>

          <div class="panel">
            <div class="panel-head">
              <div class="panel-head-title">
                <span>${esc(t('blinux.pod.title'))}</span>
                <span class="pill ${podOk ? 'ok' : 'warn'}">${podOk ? 'Isolated Pod Ready' : 'Pending'}</span>
              </div>
              <button type="button" class="btn xs primary" id="blinux-approve-git-btn" ${this.busy ? 'disabled' : ''}>
                ${esc(t('blinux.git.approve_btn'))}
              </button>
            </div>
            <div class="panel-body">
              <table class="rotor-table">
                <tbody>
                  <tr>
                    <th>Cross-Origin-Opener-Policy</th>
                    <td class="num">${esc(this.podProbe?.coop || '—')}</td>
                  </tr>
                  <tr>
                    <th>Cross-Origin-Embedder-Policy</th>
                    <td class="num">${esc(this.podProbe?.coep || '—')}</td>
                  </tr>
                  <tr>
                    <th>HTTP 206 Block Lazy-Paging</th>
                    <td class="num">HTTP ${esc(this.podProbe?.rangeStatus || '—')} (${esc(this.podProbe?.rangeHeader || 'Range bytes=0-63')})</td>
                  </tr>
                  <tr>
                    <th>Protected Git Push Receipt</th>
                    <td class="num">${this.gitApproval?.receipt_id ? `<span class="pill ok">${esc(this.gitApproval.receipt_id)}</span>` : '<span class="pill warn">Awaiting Founder/Operator Approval</span>'}</td>
                  </tr>
                </tbody>
              </table>
              <iframe
                title="Kernuq Scoped WASM Compute Pod"
                src="${esc(this.rpc.resolveHttpUrl('/_knq_wasm/vm_host.html'))}"
                style="width:100%;height:74px;border:1px solid var(--line-strong);border-radius:var(--radius-sm);background:var(--ink-0);"
              ></iframe>
            </div>
          </div>
        </div>
      </section>
    `;

    this._bindEvents();
  }

  _bindEvents() {
    this.root.querySelector('#blinux-clear-err')?.addEventListener('click', () => {
      this.bannerError = '';
      this.render();
    });

    this.root.querySelector('#blinux-term-clear')?.addEventListener('click', () => {
      this.termEntries = [];
      this.render();
    });

    const form = this.root.querySelector('#blinux-term-form');
    const input = this.root.querySelector('#blinux-term-input');
    if (form && input) {
      form.addEventListener('submit', (e) => {
        e.preventDefault();
        const val = input.value;
        input.value = '';
        void this.runShellCommand(val);
      });
      input.addEventListener('keydown', (e) => {
        if (e.key === 'ArrowUp' && this.cmdHistory.length > 0) {
          e.preventDefault();
          this.historyCursor = Math.max(0, this.historyCursor - 1);
          input.value = this.cmdHistory[this.historyCursor] || '';
        } else if (e.key === 'ArrowDown' && this.cmdHistory.length > 0) {
          e.preventDefault();
          this.historyCursor = Math.min(this.cmdHistory.length, this.historyCursor + 1);
          input.value = this.cmdHistory[this.historyCursor] || '';
        }
      });
    }

    this.root.querySelectorAll('[data-blinux-pb]').forEach((btn) => {
      btn.addEventListener('click', () => {
        void this.runPlaybook(btn.getAttribute('data-blinux-pb'));
      });
    });

    this.root.querySelectorAll('[data-blinux-dir]').forEach((btn) => {
      btn.addEventListener('click', () => {
        this.currentDir = btn.getAttribute('data-blinux-dir') || '/workspace';
        this.render();
      });
    });

    this.root.querySelectorAll('[data-blinux-entry]').forEach((btn) => {
      btn.addEventListener('click', () => {
        const p = btn.getAttribute('data-blinux-entry') || '';
        const isDir = btn.getAttribute('data-is-dir') === '1';
        if (isDir) {
          this.currentDir = p;
        } else {
          this.selectedFile = p;
          this._syncEditorFromSelected();
        }
        this.render();
      });
    });

    this.root.querySelector('#blinux-save-btn')?.addEventListener('click', () => {
      const pathVal = this.root.querySelector('#blinux-save-path')?.value || this.selectedFile;
      const contentVal = this.root.querySelector('#blinux-editor')?.value ?? '';
      this.saveSelectedFile(pathVal, contentVal);
    });

    this.root.querySelector('#blinux-undo-btn')?.addEventListener('click', () => {
      this.undoSelectedFile();
    });

    this.root.querySelector('#blinux-mount-host-btn')?.addEventListener('click', () => {
      void this.mountHostDirectoryPicker();
    });

    this.root.querySelector('#blinux-reprobe-pod-btn')?.addEventListener('click', async () => {
      await this.probeWasmComputePod();
      this.render();
    });

    this.root.querySelector('#blinux-approve-git-btn')?.addEventListener('click', () => {
      void this.requestGitPushApproval();
    });
  }
}
