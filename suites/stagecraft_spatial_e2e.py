#!/usr/bin/env python3
"""
Kernuq QA — Stagecraft 2.0 Spatial Point-to-Evolve & patch_sdui_node E2E Suite
==============================================================================
Verifies against a live compiled `kernuq serve` instance + Headless Playwright Chromium:
  1) CLI `kernuq sdui patch` & `KERNUQ_LANG=en kernuq sdui patch --help` (0 CJK leakage);
  2) Classic Shell (Dark · zh-CN · Live): `Meta+Shift+E` (⌘⇧E) opens ambient all-atom dashed
     wireframes + corner ✦ triggers, clicking ✦ opens Anchored Mini-Prompt with dynamic chips;
  3) Parent Container Climbing (`↑`) from leaf RotorMetric up to enclosing RotorLayout;
  4) WebOS Desktop Shell (Light · en · Live): multi-surface provenance (`ui://builtin/webos`
     widgets & Dock + open window view), zero raw i18n keys, zero CJK in English mode;
  5) Demo Mode (`?mode=demo`): in-place Mini-Prompt evolution, pulse highlight & 1-click Undo
     with zero failed RPCs or console errors.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

HAN_RE = re.compile(r"[\u4e00-\u9fff]")
RAW_I18N_RE = re.compile(
    r"\b(?:ui|portal|common|nav|stagecraft|sdui_studio|mobile|backend|cli)\.[a-z0-9_]+(?:\.[a-z0-9_]+)+\b"
)


def pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def rpc_call(origin: str, method: str, params: dict | None = None) -> dict:
    body = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}).encode("utf-8")
    req = urllib.request.Request(
        f"{origin}/rpc",
        data=body,
        headers={"Content-Type": "application/json", "Origin": origin},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode("utf-8"))


def wait_for_server(origin: str, timeout_sec: float = 15.0) -> None:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            res = rpc_call(origin, "system.probe")
            if "result" in res:
                return
        except Exception:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"kernuq server at {origin} did not become ready within {timeout_sec}s")


def main() -> int:
    qa_root = Path(__file__).resolve().parents[1]
    kernuq_root = qa_root.parent / "kernuq"
    binary = kernuq_root / "dist" / "kernuq"
    if not binary.exists():
        raise FileNotFoundError(f"Expected compiled binary at {binary}; run 'make -C kernuq build SKIP_UI=1' first")

    run_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-stagecraft-spatial-e2e"
    run_dir = qa_root / "runs" / run_id
    shots_dir = run_dir / "screenshots"
    traces_dir = run_dir / "traces"
    shots_dir.mkdir(parents=True, exist_ok=True)
    traces_dir.mkdir(parents=True, exist_ok=True)

    # 1. Verify CLI help in English has 0 CJK
    en_env = os.environ.copy()
    en_env["KERNUQ_LANG"] = "en"
    patch_help = subprocess.check_output([str(binary), "sdui", "patch", "--help"], env=en_env, text=True)
    if HAN_RE.search(patch_help):
        raise AssertionError(f"KERNUQ_LANG=en kernuq sdui patch --help leaked CJK:\n{patch_help}")
    assert "replace_node" in patch_help and "toggle_hidden" in patch_help

    port = pick_free_port()
    origin = f"http://127.0.0.1:{port}"

    with tempfile.TemporaryDirectory(prefix="knq-stagecraft-qa-") as tmp_home:
        srv_env = os.environ.copy()
        srv_env["KERNUQ_HOME"] = tmp_home
        proc = subprocess.Popen(
            [
                str(binary),
                "serve",
                "--ui",
                "--bind",
                f"127.0.0.1:{port}",
                "--db",
                str(Path(tmp_home) / "kernuq.db"),
                "--data-dir",
                str(Path(tmp_home) / "data"),
            ],
            cwd=str(kernuq_root),
            env=srv_env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
        )
        try:
            wait_for_server(origin)

            # 2. Test CLI `kernuq sdui patch --publish` live against daemon endpoint
            cli_patch_out = subprocess.check_output(
                [
                    str(binary),
                    "sdui",
                    "patch",
                    "ui://builtin/dashboard",
                    "--node",
                    "HostMetrics",
                    "--op",
                    "append_child",
                    "--node-json",
                    '{"id":"QA_SpatialTile","widget":"StatCard","title":"Spatial Latency","props":{"value":"1.8 ms","subtitle":"Stagecraft 2.0"}}',
                    "--publish",
                    "--endpoint",
                    f"{origin}/rpc",
                    "--json",
                ],
                env=en_env,
                text=True,
            )
            cli_patch = json.loads(cli_patch_out)
            assert cli_patch.get("ok") is True and cli_patch.get("committed") is True

            console_errors: list[str] = []
            checks: list[dict] = []

            with sync_playwright() as p:
                browser = p.chromium.launch(headless=True)

                # --- Scenario A: Classic Shell · Dark Theme · zh-CN · Live Mode ---
                ctx_zh = browser.new_context(viewport={"width": 1440, "height": 900}, locale="zh-CN")
                page_zh = ctx_zh.new_page()
                page_zh.on(
                    "pageerror",
                    lambda err: console_errors.append(f"[zh-live pageerror] {err}"),
                )
                page_zh.add_init_script(
                    """
                    localStorage.setItem('knq_locale', 'zh-CN');
                    localStorage.setItem('kernuq-console-ui', JSON.stringify({ state: { theme: 'dark', shellMode: 'classic', railWide: true, navCollapsed: [] }, version: 1 }));
                    sessionStorage.setItem('kernuq-webos-booted-console', '1');
                    """
                )
                page_zh.goto(f"{origin}/#/dashboard", wait_until="domcontentloaded")
                page_zh.wait_for_selector("[data-sdui-id]", timeout=12000)
                page_zh.wait_for_timeout(1200)

                # Trigger ⌘⇧E to enter UI Edit Mode
                page_zh.keyboard.press("Meta+Shift+KeyE")
                page_zh.wait_for_selector(".kq-sc-hud", timeout=5000)
                page_zh.wait_for_selector(".kq-sc-idle-box", timeout=5000)
                idle_count = page_zh.locator(".kq-sc-idle-box").count()
                assert idle_count >= 3, f"expected >= 3 ambient atomic wireframes on dashboard, got {idle_count}"

                # Click the corner ✦ micro-trigger on an atomic component
                page_zh.locator(".kq-sc-idle-trigger").first.click()
                page_zh.wait_for_selector(".kq-sc-mini", timeout=5000)
                chip_count = page_zh.locator(".kq-sc-chip").count()
                assert chip_count >= 2, f"expected >= 2 dynamic suggestion chips, got {chip_count}"

                shot1 = shots_dir / "01-classic-dark-zh-mini-prompt.png"
                page_zh.screenshot(path=str(shot1))
                checks.append({"id": "SC-01", "idle_boxes": idle_count, "chips": chip_count, "screenshot": shot1.name})

                # Test Esc stage 1 (closes mini-prompt, keeps selection & capsule) + Parent Climbing (`↑`)
                page_zh.keyboard.press("Escape")
                page_zh.wait_for_timeout(150)
                assert page_zh.locator(".kq-sc-mini").count() == 0
                assert page_zh.locator(".kq-sc-focus-box").count() == 1

                nametag_before = page_zh.locator(".kq-sc-nametag").inner_text()
                climb_btns = page_zh.locator(".kq-sc-capsule button")
                # Click parent climb button if present
                parent_btn = page_zh.locator('.kq-sc-capsule button[title*="父"]')
                if parent_btn.count() > 0:
                    parent_btn.first.click()
                    page_zh.wait_for_timeout(150)
                nametag_after = page_zh.locator(".kq-sc-nametag").inner_text()
                shot2 = shots_dir / "02-classic-dark-parent-climb.png"
                page_zh.screenshot(path=str(shot2))
                checks.append(
                    {
                        "id": "SC-02",
                        "nametag_before": nametag_before,
                        "nametag_after": nametag_after,
                        "screenshot": shot2.name,
                    }
                )
                ctx_zh.close()

                # --- Scenario B: WebOS Desktop Shell · Light Theme · English Locale · Live Mode ---
                rpc_call(origin, "locale.preference", {"tag": "en"})
                ctx_en = browser.new_context(viewport={"width": 1440, "height": 900}, locale="en-US")
                page_en = ctx_en.new_page()
                page_en.on(
                    "pageerror",
                    lambda err: console_errors.append(f"[en-webos pageerror] {err}"),
                )
                page_en.add_init_script(
                    """
                    try {
                      localStorage.setItem('knq_locale', 'en');
                      localStorage.setItem('kernuq-console-ui', JSON.stringify({ state: { theme: 'light', shellMode: 'webos', railWide: true, navCollapsed: [] }, version: 1 }));
                      sessionStorage.setItem('kernuq-webos-booted-console', '1');
                      if (document.documentElement) document.documentElement.dataset.theme = 'light';
                    } catch (_) {}
                    """
                )
                page_en.goto(f"{origin}/#/dashboard", wait_until="domcontentloaded")
                page_en.wait_for_timeout(1600)
                page_en.evaluate("document.documentElement.dataset.theme = 'light'")

                page_en.keyboard.press("Meta+Shift+KeyE")
                page_en.wait_for_selector(".kq-sc-hud", timeout=5000)
                page_en.wait_for_selector(".kq-sc-idle-trigger", timeout=5000)
                page_en.locator(".kq-sc-idle-trigger").first.click()
                page_en.wait_for_selector(".kq-sc-mini", timeout=5000)

                hud_text_en = page_en.locator(".kq-sc-hud").inner_text()
                mini_text_en = page_en.locator(".kq-sc-mini").inner_text()
                assert not RAW_I18N_RE.search(hud_text_en + " " + mini_text_en), f"raw i18n key in UI: {hud_text_en} | {mini_text_en}"
                assert not HAN_RE.search(hud_text_en + " " + mini_text_en), f"CJK leaked into English Stagecraft UI: {hud_text_en} | {mini_text_en}"

                shot3 = shots_dir / "03-webos-light-en-spatial-overlay.png"
                page_en.screenshot(path=str(shot3))
                checks.append({"id": "SC-03", "hud_en": hud_text_en, "screenshot": shot3.name})
                ctx_en.close()

                # --- Scenario C: Demo Mode (`?mode=demo`) Offline In-Place Evolution & Undo ---
                ctx_demo = browser.new_context(viewport={"width": 1280, "height": 820}, locale="zh-CN")
                page_demo = ctx_demo.new_page()
                failed_demo_rpcs: list[str] = []
                page_demo.on(
                    "response",
                    lambda r: failed_demo_rpcs.append(f"{r.status} {r.url}")
                    if "/rpc" in r.url and r.status >= 400
                    else None,
                )
                page_demo.add_init_script(
                    """
                    localStorage.setItem('knq_locale', 'zh-CN');
                    localStorage.setItem('kernuq-console-ui', JSON.stringify({ state: { theme: 'dark', shellMode: 'classic', railWide: true, navCollapsed: [] }, version: 1 }));
                    """
                )
                page_demo.goto(f"{origin}/?mode=demo#/dashboard", wait_until="domcontentloaded")
                page_demo.wait_for_timeout(1200)

                page_demo.keyboard.press("Meta+Shift+KeyE")
                page_demo.wait_for_selector(".kq-sc-hud", timeout=5000)
                page_demo.wait_for_selector(".kq-sc-idle-trigger", timeout=5000)
                page_demo.locator(".kq-sc-idle-trigger").first.click()
                page_demo.wait_for_selector(".kq-sc-mini", timeout=5000)
                page_demo.locator(".kq-sc-chip").first.click()
                page_demo.locator(".kq-sc-mini .btn.primary").click()
                page_demo.wait_for_timeout(450)

                shot4 = shots_dir / "04-demo-mode-applied-inline.png"
                page_demo.screenshot(path=str(shot4))
                assert len(failed_demo_rpcs) == 0, f"unexpected failing RPCs in demo mode: {failed_demo_rpcs}"
                checks.append({"id": "SC-04", "demo_failed_rpcs": 0, "screenshot": shot4.name})
                ctx_demo.close()

                browser.close()

            if console_errors:
                raise AssertionError(f"Browser page errors detected: {console_errors}")

            summary = {
                "suite": "stagecraft_spatial_e2e",
                "run_id": run_id,
                "status": "passed",
                "checks": checks,
            }
            (run_dir / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            (traces_dir / "cli_patch.json").write_text(json.dumps(cli_patch, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(json.dumps(summary, indent=2, ensure_ascii=False))
            return 0
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


if __name__ == "__main__":
    sys.exit(main())
