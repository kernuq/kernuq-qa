#!/usr/bin/env python3
"""
Kernuq Live Capability Demo Server & Transparent HTTP/WebSocket Proxy (`demo/serve.py`)
=======================================================================================
Zero third-party Python dependencies (pure stdlib `asyncio`).
- Serves `kernuq-qa/demo/` static ESM/CSS/HTML files on `http://127.0.0.1:<port>` (default 8788).
- Transparently proxies `/rpc`, `/healthz`, `/events/*`, `/_knq_wasm/*`, and binary WebSockets
  `/rpc/ws/vnc/*` & `/krbp/*` to a live running `kernuq` instance (preserving streaming SSE and
  bidirectional RFC 6143 RFB 003.008 WebSocket frames).
- Auto-discovers an existing local `kernuq` daemon, or compiles & boots an isolated `kernuq serve`
  instance automatically when none is running.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import mimetypes
import os
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

DEMO_DIR = Path(__file__).resolve().parent
QA_ROOT = DEMO_DIR.parent
KERNUQ_ROOT = QA_ROOT.parent / "kernuq"

PROXY_PREFIXES = (
    "/rpc",
    "/portal/rpc",
    "/healthz",
    "/events/",
    "/_knq_wasm/",
    "/krbp/",
    "/_krbp/",
    "/terminal/",
    "/c/",
    "/peer-proxy/",
    "/_kernuq/",
)

MIME_OVERRIDES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".mjs": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
}


def pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def is_healthy_kernuq(origin: str) -> bool:
    try:
        with urllib.request.urlopen(f"{origin.rstrip('/')}/healthz", timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False


def discover_running_kernuq(bin_hint: str = "") -> str:
    if is_healthy_kernuq("http://127.0.0.1:7680"):
        return "http://127.0.0.1:7680"
    candidates = [b for b in [bin_hint, shutil.which("kernuq") or ""] if b]
    for b in candidates:
        try:
            out = subprocess.check_output([b, "ps", "--json"], text=True, timeout=3)
            data = json.loads(out)
            for inst in data.get("instances") or []:
                url = inst.get("listen_url") or ""
                if url and is_healthy_kernuq(url):
                    return url
        except Exception:
            pass
    return ""


async def pipe_stream(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while True:
            chunk = await reader.read(65536)
            if not chunk:
                break
            writer.write(chunk)
            await writer.drain()
    except Exception:
        pass
    finally:
        try:
            writer.close()
        except Exception:
            pass


class DemoGatewayServer:
    def __init__(self, demo_root: Path, upstream_origin: str):
        self.demo_root = demo_root
        parsed = urlparse(upstream_origin)
        self.up_host = parsed.hostname or "127.0.0.1"
        self.up_port = parsed.port or (443 if parsed.scheme == "https" else 80)
        self.up_origin = f"{parsed.scheme or 'http'}://{self.up_host}:{self.up_port}"

    def _should_proxy(self, path_only: str) -> bool:
        for pref in PROXY_PREFIXES:
            if path_only == pref.rstrip("/") or path_only.startswith(pref):
                return True
        return False

    async def handle_client(self, client_r: asyncio.StreamReader, client_w: asyncio.StreamWriter) -> None:
        try:
            header_bytes = await asyncio.wait_for(client_r.readuntil(b"\r\n\r\n"), timeout=15)
        except Exception:
            client_w.close()
            return

        header_text = header_bytes.decode("iso-8859-1", errors="replace")
        lines = header_text.split("\r\n")
        if not lines or " " not in lines[0]:
            client_w.close()
            return

        parts = lines[0].split(" ")
        if len(parts) < 3:
            client_w.close()
            return
        method, raw_target, http_ver = parts[0], parts[1], parts[2]
        path_only = raw_target.split("?", 1)[0]

        if self._should_proxy(path_only):
            await self._proxy_raw(lines, client_r, client_w)
            return

        await self._serve_static(method, path_only, client_w)

    async def _proxy_raw(
        self,
        req_lines: list[str],
        client_r: asyncio.StreamReader,
        client_w: asyncio.StreamWriter,
    ) -> None:
        try:
            up_r, up_w = await asyncio.wait_for(
                asyncio.open_connection(self.up_host, self.up_port), timeout=10
            )
        except Exception as exc:
            msg = f"Upstream kernuq unreachable ({self.up_origin}): {exc}".encode("utf-8")
            client_w.write(
                b"HTTP/1.1 502 Bad Gateway\r\n"
                b"Content-Type: text/plain; charset=utf-8\r\n"
                + f"Content-Length: {len(msg)}\r\nConnection: close\r\n\r\n".encode("ascii")
                + msg
            )
            await client_w.drain()
            client_w.close()
            return

        is_upgrade = False
        content_len = 0
        rewritten = [req_lines[0]]
        for ln in req_lines[1:]:
            if not ln:
                continue
            low = ln.lower()
            if low.startswith("content-length:"):
                try:
                    content_len = int(ln.split(":", 1)[1].strip())
                except ValueError:
                    content_len = 0
                rewritten.append(ln)
            elif low.startswith("host:"):
                rewritten.append(f"Host: {self.up_host}:{self.up_port}")
            elif low.startswith("origin:"):
                rewritten.append(f"Origin: {self.up_origin}")
            elif low.startswith("connection:") and "upgrade" in low:
                is_upgrade = True
                rewritten.append(ln)
            elif low.startswith("connection:"):
                rewritten.append("Connection: close")
            else:
                if low.startswith("upgrade:"):
                    is_upgrade = True
                rewritten.append(ln)

        if not is_upgrade and not any(l.lower().startswith("connection:") for l in rewritten[1:]):
            rewritten.append("Connection: close")

        out_head = ("\r\n".join(rewritten) + "\r\n\r\n").encode("iso-8859-1")
        up_w.write(out_head)

        if is_upgrade:
            await up_w.drain()
            t1 = asyncio.create_task(pipe_stream(client_r, up_w))
            t2 = asyncio.create_task(pipe_stream(up_r, client_w))
            await asyncio.wait([t1, t2], return_when=asyncio.FIRST_COMPLETED)
            for t in (t1, t2):
                if not t.done():
                    t.cancel()
            try:
                up_w.close()
            except Exception:
                pass
            try:
                client_w.close()
            except Exception:
                pass
            return

        if content_len > 0:
            req_body = await asyncio.wait_for(client_r.readexactly(content_len), timeout=20)
            up_w.write(req_body)
        await up_w.drain()

        try:
            while True:
                chunk = await up_r.read(65536)
                if not chunk:
                    break
                client_w.write(chunk)
                await client_w.drain()
        except Exception:
            pass
        finally:
            try:
                up_w.close()
            except Exception:
                pass
            try:
                client_w.close()
            except Exception:
                pass

    async def _serve_static(self, method: str, path_only: str, client_w: asyncio.StreamWriter) -> None:
        if method not in ("GET", "HEAD"):
            client_w.write(b"HTTP/1.1 405 Method Not Allowed\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            await client_w.drain()
            client_w.close()
            return

        rel = path_only.lstrip("/") or "index.html"
        target = (self.demo_root / rel).resolve()
        if not str(target).startswith(str(self.demo_root)) or target.is_dir():
            target = (target / "index.html").resolve() if target.is_dir() else (self.demo_root / "index.html")

        if not target.exists() or not target.is_file():
            body = b"404 Not Found"
            client_w.write(
                b"HTTP/1.1 404 Not Found\r\nContent-Type: text/plain\r\n"
                + f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode("ascii")
                + (b"" if method == "HEAD" else body)
            )
            await client_w.drain()
            client_w.close()
            return

        ext = target.suffix.lower()
        ctype = MIME_OVERRIDES.get(ext) or mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        data = target.read_bytes()
        hdr = (
            f"HTTP/1.1 200 OK\r\n"
            f"Content-Type: {ctype}\r\n"
            f"Content-Length: {len(data)}\r\n"
            f"Cache-Control: no-cache\r\n"
            f"Connection: close\r\n\r\n"
        ).encode("ascii")
        client_w.write(hdr)
        if method != "HEAD":
            client_w.write(data)
        await client_w.drain()
        client_w.close()


def boot_ephemeral_kernuq(binary_path: str) -> tuple[subprocess.Popen, str, Path]:
    tmp_home = Path(tempfile.mkdtemp(prefix="knq-demo-instance-"))
    data_dir = tmp_home / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    port = pick_free_port()
    origin = f"http://127.0.0.1:{port}"

    if not binary_path:
        bin_out = tmp_home / "kernuq"
        print(f"[demo] Compiling fresh kernuq binary from {KERNUQ_ROOT} ...")
        env = os.environ.copy()
        env["PATH"] = f"/opt/homebrew/bin:/usr/local/bin:/usr/local/go/bin:{env.get('PATH', '')}"
        subprocess.check_call(["go", "build", "-o", str(bin_out), "./cmd/kernuq"], cwd=str(KERNUQ_ROOT), env=env)
        binary_path = str(bin_out)

    env = os.environ.copy()
    env["KERNUQ_HOME"] = str(tmp_home)
    proc = subprocess.Popen(
        [
            binary_path,
            "serve",
            "--ui",
            "--bind",
            f"127.0.0.1:{port}",
            "--db",
            str(data_dir / "kernuq.db"),
            "--data-dir",
            str(data_dir),
            "--node-id",
            "knq-demo-showcase-01",
        ],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(60):
        if is_healthy_kernuq(origin):
            return proc, origin, tmp_home
        time.sleep(0.25)
    proc.kill()
    shutil.rmtree(tmp_home, ignore_errors=True)
    raise RuntimeError("Timed out waiting for ephemeral kernuq instance to become healthy")


async def run_server(host: str, port: int, upstream: str) -> None:
    gw = DemoGatewayServer(DEMO_DIR, upstream)
    server = await asyncio.start_server(gw.handle_client, host, port)
    print(f"\n==================================================================")
    print(f"  Kernuq Live Capability Showcase Web Portal")
    print(f"  Demo Web URL    : http://{host}:{port}/")
    print(f"  Upstream Kernuq : {upstream}")
    print(f"==================================================================\n", flush=True)
    stop_ev = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_ev.set)
        except NotImplementedError:
            pass
    async with server:
        await stop_ev.wait()


def main() -> int:
    ap = argparse.ArgumentParser(description="Serve Kernuq Live Capability Reference Showcase")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8788)
    ap.add_argument("--kernuq", default="", help="Existing running kernuq origin URL (e.g. http://127.0.0.1:7680)")
    ap.add_argument("--binary", default="", help="Optional pre-compiled kernuq binary when auto-booting")
    ap.add_argument("--boot", action="store_true", help="Always boot an isolated fresh kernuq instance")
    args = ap.parse_args()

    proc = None
    tmp_home = None
    upstream = args.kernuq.strip()

    try:
        if not upstream and not args.boot:
            upstream = discover_running_kernuq(args.binary)
            if upstream:
                print(f"[demo] Attached to running kernuq instance at {upstream}")
        if not upstream:
            proc, upstream, tmp_home = boot_ephemeral_kernuq(args.binary)
            print(f"[demo] Booted isolated kernuq instance at {upstream}")

        asyncio.run(run_server(args.host, args.port, upstream))
    finally:
        if proc is not None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()
        if tmp_home is not None:
            shutil.rmtree(tmp_home, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
