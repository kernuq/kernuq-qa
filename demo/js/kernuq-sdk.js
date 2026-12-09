/**
 * kernuq-sdk.js — Standalone Zero-Dependency Reference Web SDK for Kernuq
 * =======================================================================
 * Demonstrates how any external web page or micro-frontend connects to a running
 * `kernuq` instance over:
 *   1. JSON-RPC 2.0 (`POST /rpc`) with locale negotiation (`X-Kernuq-Locale`) and optional Bearer auth
 *   2. Binary RFC 6143 RFB 003.008 WebSocket (`GET /rpc/ws/vnc/<single_use_ticket>`)
 *   3. Browser Same-Origin Isolated WASM Compute Pod (`/_knq_wasm/manifest.json` & `/_knq_wasm/vm_host.html`)
 */

const RFB_HEADER_BYTES = new TextEncoder().encode('RFB 003.008\n');
export const ENC_RAW = 0;
export const ENC_DESKTOP_SIZE = -223;
export const ENC_FAST_JPEG = -310;
export const ENC_GHOST_CURSOR = -311;

function concatUint8(a, b) {
  if (a.length === 0) return b;
  if (b.length === 0) return a;
  const out = new Uint8Array(a.length + b.length);
  out.set(a, 0);
  out.set(b, a.length);
  return out;
}

export function mapDomKeyToX11Keysym(e) {
  switch (e.key) {
    case 'Backspace': return 0xff08;
    case 'Tab': return 0xff09;
    case 'Enter': return 0xff0d;
    case 'Escape': return 0xff1b;
    case 'Delete': return 0xffff;
    case 'Home': return 0xff50;
    case 'ArrowLeft': return 0xff51;
    case 'ArrowUp': return 0xff52;
    case 'ArrowRight': return 0xff53;
    case 'ArrowDown': return 0xff54;
    case 'PageUp': return 0xff55;
    case 'PageDown': return 0xff56;
    case 'End': return 0xff57;
    case 'Shift': return 0xffe1;
    case 'Control': return 0xffe3;
    case 'Alt': return 0xffe9;
    case 'Meta': return 0xffeb;
    default:
      if (e.key && e.key.length === 1) return e.key.codePointAt(0) || 0;
      return 0;
  }
}

export class KernuqRpcClient {
  constructor({ baseUrl = '', token = '', getLocale = () => 'zh-CN' } = {}) {
    this.baseUrl = baseUrl.replace(/\/+$/, '');
    this.token = token;
    this.getLocale = getLocale;
    this.seq = 0;
    this.wireLog = [];
    this.subscribers = new Set();
  }

  setConnection({ baseUrl, token }) {
    if (typeof baseUrl === 'string') this.baseUrl = baseUrl.trim().replace(/\/+$/, '');
    if (typeof token === 'string') this.token = token.trim();
  }

  onWire(fn) {
    this.subscribers.add(fn);
    return () => this.subscribers.delete(fn);
  }

  clearWireLog() {
    this.wireLog = [];
    this.subscribers.forEach((fn) => fn(this.wireLog));
  }

  _recordWire(entry) {
    this.wireLog = [entry, ...this.wireLog].slice(0, 80);
    this.subscribers.forEach((fn) => fn(this.wireLog));
  }

  resolveHttpUrl(path) {
    const p = path.startsWith('/') ? path : `/${path}`;
    return this.baseUrl ? `${this.baseUrl}${p}` : p;
  }

  resolveWsUrl(path) {
    const p = path.startsWith('/') ? path : `/${path}`;
    if (this.baseUrl) {
      const u = new URL(this.baseUrl);
      const proto = u.protocol === 'https:' ? 'wss:' : 'ws:';
      return `${proto}//${u.host}${p}`;
    }
    const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
    return `${proto}//${window.location.host}${p}`;
  }

  async probeHealth() {
    const t0 = performance.now();
    const res = await fetch(this.resolveHttpUrl('/healthz'), { cache: 'no-store' });
    const text = await res.text();
    let json = {};
    try {
      json = JSON.parse(text);
    } catch {
      json = { raw: text };
    }
    return {
      ok: res.ok,
      status: res.status,
      latencyMs: Math.round(performance.now() - t0),
      data: json,
    };
  }

  async call(method, params = {}) {
    const id = ++this.seq;
    const locale = this.getLocale();
    const headers = {
      'Content-Type': 'application/json',
      'X-Kernuq-Locale': locale,
    };
    if (this.token) {
      headers['Authorization'] = `Bearer ${this.token}`;
    }

    const t0 = performance.now();
    let envelope = null;
    try {
      const resp = await fetch(this.resolveHttpUrl('/rpc'), {
        method: 'POST',
        headers,
        credentials: this.baseUrl ? 'include' : 'same-origin',
        body: JSON.stringify({ jsonrpc: '2.0', id, method, params }),
      });
      envelope = await resp.json();
    } catch (netErr) {
      const dur = Math.round(performance.now() - t0);
      this._recordWire({
        id,
        ts: new Date().toLocaleTimeString(),
        method,
        durationMs: dur,
        ok: false,
        summary: String(netErr),
      });
      throw netErr;
    }

    const dur = Math.round(performance.now() - t0);
    if (envelope && envelope.error) {
      const msg = envelope.error.detail || envelope.error.message || JSON.stringify(envelope.error);
      this._recordWire({
        id,
        ts: new Date().toLocaleTimeString(),
        method,
        durationMs: dur,
        ok: false,
        code: envelope.error.code,
        summary: msg,
      });
      const err = new Error(msg);
      err.rpcError = envelope.error;
      throw err;
    }

    const preview = JSON.stringify(envelope?.result ?? {}).slice(0, 180);
    this._recordWire({
      id,
      ts: new Date().toLocaleTimeString(),
      method,
      durationMs: dur,
      ok: true,
      summary: preview,
    });
    return envelope?.result;
  }

  async probeWasmComputePod() {
    const manifestResp = await fetch(this.resolveHttpUrl('/_knq_wasm/manifest.json'), { cache: 'no-store' });
    let manifest = null;
    if (manifestResp.ok) {
      manifest = await manifestResp.json();
    }
    const vmResp = await fetch(this.resolveHttpUrl('/_knq_wasm/vm_host.html'), {
      method: 'GET',
      cache: 'no-store',
    });
    const coop = vmResp.headers.get('Cross-Origin-Opener-Policy') || '';
    const coep = vmResp.headers.get('Cross-Origin-Embedder-Policy') || '';
    const corp = vmResp.headers.get('Cross-Origin-Resource-Policy') || '';

    const rangeResp = await fetch(this.resolveHttpUrl('/_knq_wasm/vm_host.html'), {
      method: 'GET',
      headers: { Range: 'bytes=0-31' },
      cache: 'no-store',
    });

    return {
      manifestOk: manifestResp.ok,
      manifestStatus: manifestResp.status,
      manifest,
      vmHostOk: vmResp.ok,
      vmHostStatus: vmResp.status,
      coop,
      coep,
      corp,
      hostPageCoepFree: !window.crossOriginIsolated,
      rangeStatus: rangeResp.status,
      acceptRanges: rangeResp.headers.get('Accept-Ranges') || vmResp.headers.get('Accept-Ranges') || '',
    };
  }
}

/**
 * KernuqRfbVncClient — Pure JavaScript RFC 6143 RFB 003.008 WebSocket Stream Decoder & Input Multiplexer
 */
export class KernuqRfbVncClient {
  constructor({ canvas, onStateChange, onGhostCursor, onServerClipboard }) {
    this.canvas = canvas;
    this.onStateChange = onStateChange || (() => {});
    this.onGhostCursor = onGhostCursor || (() => {});
    this.onServerClipboard = onServerClipboard || (() => {});
    this.ws = null;
    this.connected = false;
    this.connecting = false;
    this.width = 1280;
    this.height = 800;
    this.framesReceived = 0;
    this.bytesReceived = 0;
    this._cancelled = false;
    this._backingCanvas = document.createElement('canvas');
    this._hasBackingFrame = false;
  }

  setCanvas(canvas) {
    this.canvas = canvas;
    if (this.canvas && this._hasBackingFrame) {
      this.canvas.width = this.width;
      this.canvas.height = this.height;
      const ctx = this.canvas.getContext('2d');
      if (ctx) ctx.drawImage(this._backingCanvas, 0, 0);
    }
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      const buf = new ArrayBuffer(10);
      const dv = new DataView(buf);
      dv.setUint8(0, 3);
      dv.setUint8(1, 0);
      dv.setUint16(6, this.width, false);
      dv.setUint16(8, this.height, false);
      this.ws.send(buf);
    }
  }

  disconnect() {
    this._cancelled = true;
    if (this.ws) {
      try {
        this.ws.close();
      } catch {
        /* ignore */
      }
      this.ws = null;
    }
    this.connected = false;
    this.connecting = false;
    this._emitState();
  }

  _emitState(extra = {}) {
    this.onStateChange({
      connected: this.connected,
      connecting: this.connecting,
      width: this.width,
      height: this.height,
      framesReceived: this.framesReceived,
      bytesReceived: this.bytesReceived,
      ...extra,
    });
  }

  connectWithTicketUrl(wsUrl, initialWidth = 1280, initialHeight = 800) {
    this.disconnect();
    this._cancelled = false;
    this.connecting = true;
    this.width = initialWidth || 1280;
    this.height = initialHeight || 800;
    this._emitState();

    const ws = new WebSocket(wsUrl);
    ws.binaryType = 'arraybuffer';
    this.ws = ws;

    let phase = 'version';
    let rx = new Uint8Array(0);

    const sendEncodings = () => {
      if (ws.readyState !== WebSocket.OPEN) return;
      const encs = [ENC_FAST_JPEG, ENC_GHOST_CURSOR, ENC_DESKTOP_SIZE, ENC_RAW];
      const buf = new ArrayBuffer(4 + encs.length * 4);
      const dv = new DataView(buf);
      dv.setUint8(0, 2); // SetEncodings
      dv.setUint8(1, 0);
      dv.setUint16(2, encs.length, false);
      encs.forEach((enc, idx) => dv.setInt32(4 + idx * 4, enc, false));
      ws.send(buf);
    };

    const sendFrameReq = (incremental) => {
      if (ws.readyState !== WebSocket.OPEN) return;
      const buf = new ArrayBuffer(10);
      const dv = new DataView(buf);
      dv.setUint8(0, 3); // FramebufferUpdateRequest
      dv.setUint8(1, incremental ? 1 : 0);
      dv.setUint16(2, 0, false);
      dv.setUint16(4, 0, false);
      dv.setUint16(6, this.width, false);
      dv.setUint16(8, this.height, false);
      ws.send(buf);
    };

    const syncBackingSize = () => {
      if (this._backingCanvas.width !== this.width || this._backingCanvas.height !== this.height) {
        this._backingCanvas.width = this.width;
        this._backingCanvas.height = this.height;
      }
      if (this.canvas && (this.canvas.width !== this.width || this.canvas.height !== this.height)) {
        this.canvas.width = this.width;
        this.canvas.height = this.height;
      }
    };

    const drawJpeg = (jpegBytes, x, y, w, h) => {
      syncBackingSize();
      const bCtx = this._backingCanvas.getContext('2d');
      const copy = new Uint8Array(jpegBytes.byteLength);
      copy.set(jpegBytes);
      const blob = new Blob([copy], { type: 'image/jpeg' });
      if (typeof createImageBitmap === 'function') {
        createImageBitmap(blob)
          .then((bmp) => {
            if (!this._cancelled) {
              if (bCtx) {
                bCtx.drawImage(bmp, x, y, w, h);
                this._hasBackingFrame = true;
              }
              if (this.canvas) {
                const ctx = this.canvas.getContext('2d');
                if (ctx) ctx.drawImage(this._backingCanvas, 0, 0);
              }
              bmp.close();
            }
          })
          .catch(() => {});
      }
    };

    const drawRawBGRX = (rawBytes, x, y, w, h) => {
      if (w <= 0 || h <= 0) return;
      syncBackingSize();
      const bCtx = this._backingCanvas.getContext('2d');
      if (!bCtx) return;
      const img = bCtx.createImageData(w, h);
      const dst = img.data;
      for (let i = 0; i < w * h * 4; i += 4) {
        dst[i] = rawBytes[i + 2];
        dst[i + 1] = rawBytes[i + 1];
        dst[i + 2] = rawBytes[i];
        dst[i + 3] = 255;
      }
      bCtx.putImageData(img, x, y);
      this._hasBackingFrame = true;
      if (this.canvas) {
        const ctx = this.canvas.getContext('2d');
        if (ctx) ctx.drawImage(this._backingCanvas, 0, 0);
      }
    };

    const drain = () => {
      if (ws.readyState !== WebSocket.OPEN) return;
      for (;;) {
        if (phase === 'version') {
          if (rx.length < 12) return;
          rx = rx.slice(12);
          ws.send(RFB_HEADER_BYTES);
          phase = 'sec_types';
          continue;
        }
        if (phase === 'sec_types') {
          if (rx.length < 1) return;
          const count = rx[0];
          if (count === 0) {
            ws.close();
            return;
          }
          if (rx.length < 1 + count) return;
          rx = rx.slice(1 + count);
          ws.send(new Uint8Array([1])); // SecurityTypeNone (ticket-authenticated)
          phase = 'sec_result';
          continue;
        }
        if (phase === 'sec_result') {
          if (rx.length < 4) return;
          const dv = new DataView(rx.buffer, rx.byteOffset, rx.byteLength);
          const status = dv.getUint32(0, false);
          rx = rx.slice(4);
          if (status !== 0) {
            ws.close();
            return;
          }
          ws.send(new Uint8Array([1])); // ClientInit shared=1
          phase = 'server_init';
          continue;
        }
        if (phase === 'server_init') {
          if (rx.length < 24) return;
          const dv = new DataView(rx.buffer, rx.byteOffset, rx.byteLength);
          const w = dv.getUint16(0, false);
          const h = dv.getUint16(2, false);
          const nameLen = dv.getUint32(20, false);
          if (rx.length < 24 + nameLen) return;
          rx = rx.slice(24 + nameLen);
          this.width = w || 1280;
          this.height = h || 800;
          if (this.canvas) {
            this.canvas.width = this.width;
            this.canvas.height = this.height;
          }
          this.connected = true;
          this.connecting = false;
          this._emitState();
          sendEncodings();
          sendFrameReq(false);
          phase = 'steady';
          continue;
        }
        if (phase === 'steady') {
          if (rx.length < 1) return;
          const msgType = rx[0];
          if (msgType === 0) {
            if (rx.length < 4) return;
            const dv = new DataView(rx.buffer, rx.byteOffset, rx.byteLength);
            const nRects = dv.getUint16(2, false);
            let off = 4;
            const ops = [];
            for (let i = 0; i < nRects; i++) {
              if (rx.length < off + 12) return;
              const rxX = dv.getUint16(off, false);
              const rxY = dv.getUint16(off + 2, false);
              const rxW = dv.getUint16(off + 4, false);
              const rxH = dv.getUint16(off + 6, false);
              const enc = dv.getInt32(off + 8, false);
              off += 12;
              if (enc === ENC_FAST_JPEG) {
                if (rx.length < off + 4) return;
                const jLen = dv.getUint32(off, false);
                off += 4;
                if (rx.length < off + jLen) return;
                ops.push({ kind: 'jpeg', x: rxX, y: rxY, w: rxW, h: rxH, data: rx.subarray(off, off + jLen) });
                off += jLen;
              } else if (enc === ENC_RAW) {
                const rLen = rxW * rxH * 4;
                if (rx.length < off + rLen) return;
                ops.push({ kind: 'raw', x: rxX, y: rxY, w: rxW, h: rxH, data: rx.subarray(off, off + rLen) });
                off += rLen;
              } else if (enc === ENC_GHOST_CURSOR) {
                if (rx.length < off + rxW) return;
                const act = rxW > 0 ? new TextDecoder().decode(rx.subarray(off, off + rxW)) : 'act';
                ops.push({ kind: 'ghost', x: rxX, y: rxY, action: act });
                off += rxW;
              } else if (enc === ENC_DESKTOP_SIZE) {
                ops.push({ kind: 'resize', w: rxW, h: rxH });
              }
            }
            for (const op of ops) {
              if (op.kind === 'resize') {
                this.width = op.w || this.width;
                this.height = op.h || this.height;
              } else if (op.kind === 'jpeg') {
                drawJpeg(op.data, op.x, op.y, op.w, op.h);
                this.framesReceived += 1;
              } else if (op.kind === 'raw') {
                drawRawBGRX(op.data, op.x, op.y, op.w, op.h);
                this.framesReceived += 1;
              } else if (op.kind === 'ghost') {
                this.onGhostCursor({ x: op.x, y: op.y, action: op.action });
              }
            }
            rx = rx.slice(off);
            this._emitState();
            sendFrameReq(true);
            continue;
          }
          if (msgType === 2) {
            rx = rx.slice(1);
            continue;
          }
          if (msgType === 3) {
            if (rx.length < 8) return;
            const dv = new DataView(rx.buffer, rx.byteOffset, rx.byteLength);
            const cutLen = dv.getUint32(4, false);
            if (rx.length < 8 + cutLen) return;
            const txt = new TextDecoder().decode(rx.subarray(8, 8 + cutLen));
            rx = rx.slice(8 + cutLen);
            this.onServerClipboard(txt);
            continue;
          }
          ws.close();
          return;
        }
      }
    };

    ws.onmessage = (ev) => {
      if (!(ev.data instanceof ArrayBuffer)) return;
      const chunk = new Uint8Array(ev.data);
      this.bytesReceived += chunk.byteLength;
      rx = concatUint8(rx, chunk);
      drain();
    };
    ws.onclose = () => {
      if (!this._cancelled) {
        this.connected = false;
        this.connecting = false;
        this._emitState();
      }
    };
    ws.onerror = () => {
      if (!this._cancelled) {
        this.connected = false;
        this.connecting = false;
        this._emitState();
      }
    };
  }

  sendPointerEvent(buttonMask, clientX, clientY, surfaceEl) {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN || !surfaceEl) return;
    const rect = surfaceEl.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    const x = Math.max(0, Math.min(this.width - 1, Math.round(((clientX - rect.left) / rect.width) * this.width)));
    const y = Math.max(0, Math.min(this.height - 1, Math.round(((clientY - rect.top) / rect.height) * this.height)));
    const buf = new ArrayBuffer(6);
    const dv = new DataView(buf);
    dv.setUint8(0, 5); // PointerEvent
    dv.setUint8(1, buttonMask & 0xff);
    dv.setUint16(2, x, false);
    dv.setUint16(4, y, false);
    this.ws.send(buf);
  }

  sendKeyEvent(down, keysym) {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN || !keysym) return;
    const buf = new ArrayBuffer(8);
    const dv = new DataView(buf);
    dv.setUint8(0, 4); // KeyEvent
    dv.setUint8(1, down ? 1 : 0);
    dv.setUint16(2, 0, false);
    dv.setUint32(4, keysym >>> 0, false);
    this.ws.send(buf);
  }

  sendClipboardText(text) {
    if (!this.ws || this.ws.readyState !== WebSocket.OPEN || !text) return;
    const bytes = new TextEncoder().encode(text);
    const buf = new ArrayBuffer(8 + bytes.length);
    const dv = new DataView(buf);
    dv.setUint8(0, 6); // ClientCutText
    dv.setUint32(4, bytes.length, false);
    new Uint8Array(buf, 8).set(bytes);
    this.ws.send(buf);
  }
}
