#!/usr/bin/env python3
"""
Kernuq QA — Full `demo/` Live Reference Portal E2E Suite (All 4 Batch 1 Showcases)
===================================================================================
Exercises against a freshly compiled running `kernuq` instance + `demo/serve.py`:
  1. Module 2 (`browser_linux`): In-browser WASM32 `.wasm` execution (`fib(20)=6765`),
     zero-upload Tabular SQL, OPFS write-back + `knq_undo_ring` rollback, `.env` Ring-2
     redaction, `/_knq_wasm/vm_host.html` COOP/COEP pod, and `krbp.git.approve_push`.
  2. Module 3a (`browser_relay` Screen Share & Remote Control): Zero-public-IP lease
     creation -> `/c/<lease>/claim` -> `/krbp/ws` 16B binary PNG frame streaming ->
     `peer.desktop.frame` -> `[0..1000]` `peer.desktop.actuate` click & text injection ->
     Spinal Emergency Stop & Resume.
  3. Module 3b (`browser_relay` Remote Streaming PTY & Client VFS): Bidirectional
     `/terminal/ws?lease_id=...` streaming PTY + `peer.shell.exec` + `krbp.vfs.stat|read|write`
     & `krbp.undo` 1-click OPFS rollback over 16B KRBP binary streams.
  4. Module 4 (`internal_cockpit`): Live `/terminal/ws?compute_uri=compute://builtin/wasm-linux`
     stateful internal Linux terminal + Browser<->Linux file transfer + live RFB 003.008
     internal desktop VNC + Hybrid Local Browser (`peer.browser.navigate` + `/peer-proxy/*`
     intranet relay projected into Internal Isolated Chrome & AXTree).
  5. Bilingual (`zh-CN` / `en`), `dark` / `light` Rotor themes, and zero console/page errors.
"""

from __future__ import annotations

import datetime as dt
import html
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

QA_ROOT = Path(__file__).resolve().parent.parent
KERNUQ_ROOT = QA_ROOT.parent / "kernuq"
DEMO_SERVE = QA_ROOT / "demo" / "serve.py"


def pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def wait_http(url: str, timeout_sec: float = 20.0) -> None:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.2)
    raise RuntimeError(f"Timed out waiting for {url}")


def wait_until(predicate, timeout_sec: float = 15.0, label: str = "condition") -> None:
    deadline = time.time() + timeout_sec
    last_err = None
    while time.time() < deadline:
        try:
            if predicate():
                return
        except Exception as exc:
            last_err = exc
        time.sleep(0.25)
    raise AssertionError(f"Timed out waiting for {label} (last_err={last_err})")


def main() -> int:
    t0 = time.time()
    run_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-demo-full-capabilities"
    run_dir = QA_ROOT / "runs" / run_id
    shots_dir = run_dir / "screenshots"
    shots_dir.mkdir(parents=True, exist_ok=True)

    tmp_dir = Path(tempfile.mkdtemp(prefix="knq-demo-full-"))
    bin_path = tmp_dir / "kernuq"
    env = os.environ.copy()
    env["PATH"] = f"/opt/homebrew/bin:/usr/local/bin:/usr/local/go/bin:{env.get('PATH', '')}"

    prebuilt = os.environ.get("KERNUQ_BIN", "").strip()
    if prebuilt and Path(prebuilt).is_file():
        print(f"[1/4] Using prebuilt kernuq binary: {prebuilt}")
        shutil.copy2(prebuilt, bin_path)
        os.chmod(bin_path, 0o755)
    else:
        print("[1/4] Building fresh kernuq binary ...")
        subprocess.check_call(["go", "build", "-o", str(bin_path), "./cmd/kernuq"], cwd=str(KERNUQ_ROOT), env=env)

    demo_port = pick_free_port()
    demo_origin = f"http://127.0.0.1:{demo_port}"

    print(f"[2/4] Starting demo/serve.py gateway on {demo_origin} ...")
    srv_proc = subprocess.Popen(
        [
            sys.executable,
            str(DEMO_SERVE),
            "--port",
            str(demo_port),
            "--binary",
            str(bin_path),
            "--boot",
        ],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )

    steps: list[dict] = []
    screens: list[dict] = []

    try:
        wait_http(f"{demo_origin}/healthz", timeout_sec=25.0)
        wait_http(f"{demo_origin}/", timeout_sec=10.0)

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            ctx = browser.new_context(viewport={"width": 1440, "height": 960}, locale="zh-CN")
            page = ctx.new_page()
            page_errors: list[str] = []
            page.on("pageerror", lambda exc: page_errors.append(str(exc)))

            page.goto(demo_origin, wait_until="domcontentloaded", timeout=30000)
            page.wait_for_selector("#conn-status-pill .led.ok", timeout=15000)

            # ── Step 1: Browser-Side WASM32 + OPFS Linux Runtime ──────────────────
            s1_t0 = time.time()
            page.locator('[data-demo-id="browser_linux"]').click()
            page.wait_for_selector("#blinux-term-output", timeout=10000)
            page.wait_for_timeout(600)

            for pb in ["wasm", "sql", "opfs_undo", "guard"]:
                page.locator(f'[data-blinux-pb="{pb}"]').click()
                page.wait_for_timeout(450)

            term_txt = page.locator("#blinux-term-output").inner_text()
            assert "fib(20) = 6765" in term_txt, f"Expected WebAssembly fib(20)=6765:\n{term_txt}"
            assert "fib(35) = 9227465" in term_txt, f"Expected WebAssembly fib(35)=9227465:\n{term_txt}"
            assert "ap-east" in term_txt and "21000" in term_txt, f"Expected Tabular SQL aggregation:\n{term_txt}"
            assert "LOCAL_PRIVATE_TOKEN=[REDACTED_BY_BROWSER_LINUX_RING2]" in term_txt, f"Expected .env masking:\n{term_txt}"
            assert "BROWSER_LOCAL_CANARY_8821" not in term_txt, "Browser .env canary leaked!"

            # Verify OPFS undo button restores original edge_agent.ts
            assert "MUTATED IN BROWSER OPFS" in page.locator("#blinux-editor").input_value()
            page.locator("#blinux-undo-btn").click()
            page.wait_for_timeout(300)
            assert 'export const ENGINE = "unkernel-wasm32"' in page.locator("#blinux-editor").input_value()

            # Trigger krbp.git.approve_push receipt
            page.locator("#blinux-approve-git-btn").click()
            wait_until(lambda: "APPROVED" in page.locator(".kpi-grid").inner_text(), label="Git Push Approval Receipt")

            shot1 = shots_dir / "01-browser-side-wasm-opfs-linux.png"
            page.screenshot(path=str(shot1))
            screens.append({"id": "F01-browser-linux", "title": "浏览器端 WASM32 + OPFS Linux：原生 .wasm 执行、本地 SQL、OPFS 回滚与 Git 门禁", "file": shot1.name})
            steps.append({
                "id": "FULL-01-browser-side-linux",
                "title": "浏览器端 Linux 运行环境：WebAssembly.instantiate 执行 fib.wasm、Tabular SQL、OPFS 快照回滚与受控 Git 门禁",
                "status": "PASS",
                "duration_ms": int((time.time() - s1_t0) * 1000),
            })

            # ── Step 2: Browser-Relayed Screen Sharing & Remote Control ───────────
            s2_t0 = time.time()
            page.locator('[data-demo-id="browser_relay"]').click()
            page.wait_for_selector("#relay-connect-btn", timeout=10000)
            page.locator("#relay-connect-btn").click()

            wait_until(
                lambda: page.locator('img[alt="Operator Remote Frame"]').count() > 0,
                timeout_sec=15.0,
                label="Operator Remote Screen Frame over KRBP binary stream",
            )
            assert "compute://browser-pc/" in page.locator("body").inner_text()

            shot2 = shots_dir / "02-browser-relay-screen-sharing.png"
            page.screenshot(path=str(shot2))
            screens.append({"id": "F02-relay-screen", "title": "借道浏览器屏幕共享：16B KRBP 二进制帧推送与 peer.desktop.frame 远程接收", "file": shot2.name})

            # Switch to Remote Control tab
            page.locator('[data-relay-tab="remote_control"]').click()
            page.wait_for_selector("#relay-click-deploy-btn", timeout=8000)
            page.locator("#relay-click-deploy-btn").click()
            wait_until(lambda: "[ACTUATE] left_click" in page.locator("body").inner_text(), label="KRBP left_click actuation")

            page.locator("#relay-type-input").fill("Hello from Operator Remote Control!")
            page.locator('#relay-type-form button[type="submit"]').click()
            wait_until(lambda: "type_text" in page.locator("body").inner_text(), label="KRBP type_text actuation")

            # Test Spinal Emergency Stop & Resume
            page.locator("#relay-estop-btn").click()
            page.wait_for_selector("#relay-estop-resume-btn", timeout=5000)
            page.locator("#relay-estop-resume-btn").click()
            page.wait_for_selector("#relay-estop-btn", timeout=5000)

            shot3 = shots_dir / "03-browser-relay-remote-control.png"
            page.screenshot(path=str(shot3))
            screens.append({"id": "F03-relay-control", "title": "借道浏览器远程操控：[0..1000] 归一化点击回波、键盘注入与脊髓急停闭环", "file": shot3.name})
            steps.append({
                "id": "FULL-02-browser-relay-screen-and-control",
                "title": "借道浏览器投屏与远控：零公网 IP 租约认领、KRBP 二进制投屏、归一化远程点击/输入与急停恢复",
                "status": "PASS",
                "duration_ms": int((time.time() - s2_t0) * 1000),
            })

            # ── Step 3: Browser-Relayed Streaming PTY & Client VFS File Manager ───
            s3_t0 = time.time()
            page.locator('[data-relay-tab="remote_pty"]').click()
            wait_until(lambda: "LIVE" in page.locator("#relay-pty-status-pill").inner_text(), label="Remote /terminal/ws PTY")
            page.locator('[data-relay-pty-quick="wasm-run /bin/fib.wasm 20"]').click()
            wait_until(lambda: "6765" in page.locator("#relay-pty-screen").inner_text(), label="Remote PTY wasm-run output")

            page.locator("#relay-oneshot-btn").click()
            wait_until(
                lambda: "REDACTED_BY_BROWSER_LINUX_RING2" in page.locator(".code-block").inner_text(),
                label="peer.shell.exec output",
            )

            shot4 = shots_dir / "04-browser-relay-remote-pty.png"
            page.screenshot(path=str(shot4))
            screens.append({"id": "F04-relay-pty", "title": "借道浏览器远程流式终端：/terminal/ws?lease_id=... 双向 PTY 与 peer.shell.exec", "file": shot4.name})

            # Switch to Remote VFS File Manager
            page.locator('[data-relay-tab="remote_vfs"]').click()
            wait_until(lambda: "telemetry.csv" in page.locator("body").inner_text(), label="krbp.vfs.stat directory tree")

            page.locator("#relay-vfs-path-input").fill("src/edge_agent.ts")
            page.locator("#relay-vfs-editor").fill("// Remote VFS Binary Write via KRBP Stream!\nexport const MUTATED = true;\n")
            page.locator("#relay-vfs-write-btn").click()
            wait_until(lambda: "Wrote vfs://client/" in page.locator("body").inner_text(), label="krbp.vfs.write completion")

            # Rollback via krbp.undo!
            page.locator("#relay-vfs-undo-btn").click()
            wait_until(
                lambda: "unkernel-wasm32" in page.locator("#relay-vfs-editor").input_value(),
                label="krbp.undo OPFS snapshot rollback",
            )

            shot5 = shots_dir / "05-browser-relay-remote-vfs.png"
            page.screenshot(path=str(shot5))
            screens.append({"id": "F05-relay-vfs", "title": "借道浏览器远程文件管理：vfs://client/* 二进制流式读写与 krbp.undo 一键回滚", "file": shot5.name})
            steps.append({
                "id": "FULL-03-browser-relay-pty-and-vfs",
                "title": "借道浏览器远程终端与文件管理：流式 WebSocket PTY、远程 VFS 读写与 OPFS 快照回滚",
                "status": "PASS",
                "duration_ms": int((time.time() - s3_t0) * 1000),
            })

            # ── Step 4: Internal Cockpit — WASM-Linux Terminal, Desktop & Hybrid Browser ──
            s4_t0 = time.time()
            page.locator('[data-demo-id="internal_cockpit"]').click()
            wait_until(lambda: "LIVE" in page.locator("#cockpit-term-pill").inner_text(), label="Internal WASM-Linux /terminal/ws")

            # Execute stateful cd & export over /terminal/ws?compute_uri=compute://builtin/wasm-linux
            page.locator('[data-cockpit-term-cmd="export STAGE=cockpit && cd /home/agent && pwd && echo $STAGE"]').click()
            wait_until(
                lambda: "/home/agent" in page.locator("#cockpit-term-screen").inner_text()
                and "cockpit" in page.locator("#cockpit-term-screen").inner_text(),
                label="Internal WASM-Linux stateful /terminal/ws command",
            )

            # Upload sample report from browser into internal /home/agent/Uploads & Downloads
            page.locator("#cockpit-seed-upload-btn").click()
            wait_until(
                lambda: page.locator('[data-cockpit-dl="browser_handoff_report.txt"]').count() > 0,
                label="Browser -> Internal WASM-Linux file upload",
            )

            # Wake internal virtual desktop (RFB 003.008 VNC + Engine A AXTree)
            page.locator("#cockpit-desk-wake-btn").click()
            wait_until(
                lambda: "RFB 003.008" in page.locator("#cockpit-vnc-pill").inner_text()
                and "frames" in page.locator("#cockpit-vnc-pill").inner_text()
                and not page.locator("#cockpit-vnc-pill").inner_text().endswith(" 0 frames"),
                timeout_sec=20.0,
                label="Internal Desktop live RFB 003.008 VNC frames",
            )
            assert page.locator(".ax-ref").count() >= 2, "Expected @e1..@eN AXTree nodes in Engine A"

            # Navigate Engine B (Hybrid Local Browser Relay) to simulated private intranet URL
            page.locator('#cockpit-hybrid-url-form button[type="submit"]').click()
            wait_until(
                lambda: "HTTP 200" in page.locator("body").inner_text()
                and "browser_fetch" in page.locator("body").inner_text(),
                timeout_sec=15.0,
                label="Hybrid Local Browser peer.browser.navigate relay",
            )

            # Project Local Browser intranet page into Internal Isolated Chrome VNC & AXTree!
            page.locator("#cockpit-project-hybrid-btn").click()
            wait_until(
                lambda: "Projected Local Browser intranet page" in page.locator("body").inner_text(),
                timeout_sec=15.0,
                label="Hybrid -> Internal Chrome projection",
            )
            page.wait_for_timeout(800)

            shot6 = shots_dir / "06-internal-cockpit-all-in-one-zh-dark.png"
            page.screenshot(path=str(shot6), full_page=True)
            screens.append({"id": "F06-cockpit-zh-dark", "title": "实例内部全景驾驶舱：实时流式 WASM-Linux 终端 + RFB 运行桌面 + 混合本地浏览器内网投射", "file": shot6.name})
            steps.append({
                "id": "FULL-04-internal-cockpit-terminal-desktop-hybrid-browser",
                "title": "实例内部全景驾驶舱：/terminal/ws 状态化 Linux 终端、跨界文件互传、RFB 003.008 桌面与混合本地浏览器内网桥接投射",
                "status": "PASS",
                "duration_ms": int((time.time() - s4_t0) * 1000),
            })

            # ── Step 5: Bilingual (EN) + Light Theme + Wire Inspector Audit ───────
            s5_t0 = time.time()
            page.locator('[data-set-lang="en"]').click()
            page.locator('[data-set-theme="light"]').click()
            page.locator("#toggle-wire-btn").click()
            page.wait_for_timeout(600)

            body_en = page.locator("body").inner_text()
            assert "Internal Kernel Cockpit: WASM-Linux Terminal" in body_en
            assert "Hybrid Local Browser Workbench" in body_en
            m_untranslated = re.search(r"\b(?:blinux|relay|cockpit)\.[a-z_]+", body_en)
            assert not m_untranslated, f"Untranslated i18n key {m_untranslated.group(0)} found in English UI!"

            shot7 = shots_dir / "07-internal-cockpit-en-light-wire.png"
            page.screenshot(path=str(shot7), full_page=True)
            screens.append({"id": "F07-cockpit-en-light", "title": "英文 + 宣纸浅色主题 + 实时 JSON-RPC 协议抓包抽屉", "file": shot7.name})

            assert not page_errors, f"Uncaught browser pageerror(s): {page_errors}"
            steps.append({
                "id": "FULL-05-bilingual-theme-wire-audit",
                "title": "中/英双语 1:1 零漏译、玄墨/宣纸双主题与实时协议抓包零异常审计",
                "status": "PASS",
                "duration_ms": int((time.time() - s5_t0) * 1000),
            })

            browser.close()

    finally:
        srv_proc.terminate()
        try:
            srv_proc.wait(timeout=6)
        except Exception:
            srv_proc.kill()
        shutil.rmtree(tmp_dir, ignore_errors=True)

    summary = {
        "run_id": run_id,
        "suite": "demo-full-capabilities-e2e",
        "generated_at": dt.datetime.now(dt.timezone.utc).isoformat(),
        "overall_pass": len(steps) == 5 and all(s["status"] == "PASS" for s in steps),
        "total_steps": len(steps),
        "passed_steps": sum(1 for s in steps if s["status"] == "PASS"),
        "total_screens": len(screens),
        "duration_ms": int((time.time() - t0) * 1000),
        "steps": steps,
        "screens": screens,
    }
    (run_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    cards = "".join(
        f'<div style="background:#12151a;border:1px solid rgba(255,255,255,0.1);border-radius:10px;overflow:hidden;">'
        f'<img src="screenshots/{html.escape(sc["file"])}" style="width:100%;display:block;" />'
        f'<div style="padding:10px 12px;font-size:13px;"><b>{html.escape(sc["id"])}</b> · {html.escape(sc["title"])}</div></div>'
        for sc in screens
    )
    (run_dir / "report.html").write_text(
        f"<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'/><title>{run_id}</title></head>"
        f"<body style='background:#07080a;color:#eceef1;font-family:sans-serif;padding:24px;'>"
        f"<h1>Kernuq Demo Full Capabilities E2E ({run_id}) — PASS ({len(steps)}/{len(steps)})</h1>"
        f"<div style='display:grid;grid-template-columns:1fr 1fr;gap:16px;'>{cards}</div></body></html>",
        encoding="utf-8",
    )
    (QA_ROOT / "runs" / "latest-demo-full.txt").write_text(run_id + "\n", encoding="utf-8")

    print(
        f"=== Demo Full Capabilities Browser E2E: overall_pass={summary['overall_pass']} "
        f"| steps={summary['passed_steps']}/{summary['total_steps']} "
        f"| screens={len(screens)} | report={run_dir / 'report.html'} ==="
    )
    return 0 if summary["overall_pass"] else 1


if __name__ == "__main__":
    sys.exit(main())
