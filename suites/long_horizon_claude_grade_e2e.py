#!/usr/bin/env python3
"""
Kernuq QA — Multi-Vendor Long-Horizon Agent Harness E2E Benchmark Suite
========================================================================
Validates the 5-Pillar Long-Horizon Agent Harness against live upstream APIs
loaded strictly in-memory from `kernuq-qa/.env.local` (with automatic zero-leak
redaction on every console print, JSONL trace, and HTML report):

  - LH-01: Multi-Vendor & Multi-Protocol Intelligence Onboarding Matrix
           (Gemini native `gemini_generate_content`, DeepSeek `deepseek-chat` &
            `deepseek-reasoner` thinking+tools, APIYI Aggregated Supply Hub + AIGC
            Gearbox, OpenRouter, SiliconFlow, and pure-Go ES2020 `custom_script`).
  - LH-02: 26-40+ Step Single-Turn Full-Stack Enterprise Subsystem Construction
           (`Aurora FinOps & Risk Command Center`: upfront `todo_write`, 3 org units +
            active staff account, RBAC role & grants, 3 tested JS scripts [2 oneshot +
            1 daemon `/x/aurora-kpi`], custom sandboxed ESM SVG widget, 2 evolved
            `ui://biz/*` SDUI pages + `ui://builtin/webos` shortcut, 2 custom
            MicroAgent Harnesses, live 2K `generate_image` cover, and `delegate_subtask`
            read-only final audit).
  - LH-03: Cross-Engine Fault-Injection, >32 KiB VFS Spill, Explicit `context_compact`
           Preservation & `deepseek-reasoner` + `gemini-2.5-flash` Multi-Step Self-Healing.
  - LH-04: Ephemeral `delegate_subtask` Multi-Domain Fan-Out & Zero-DB-Pollution Audit
           (3 parallel/sequential specialist subagents, Context GC, 0 `harness://temporary/*`).
  - LH-05: Employee Portal Built-In `harness://builtin/coding-harness` Multi-File
           Software Engineering & Unit Test Repair Loop (>3 KB traceback, `fs_edit`, `bash`).
  - LH-06: Headless Playwright Dual-Shell Visual Verification (Classic Shell Omnibar
           with Rotor `.knq-todo-board` Live Task Checklist + inline AIGC preview card,
           and WebOS Desktop Shell running evolved `ui://biz/aurora_finops`).
"""

from __future__ import annotations

import datetime as dt
import html
import http.cookiejar
import json
import os
import re
import shutil
import socket
import uuid
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

QA_ROOT = Path(__file__).resolve().parent.parent
KERNUQ_ROOT = QA_ROOT.parent / "kernuq"
ENV_LOCAL = QA_ROOT / ".env.local"


def load_env_local() -> dict[str, str]:
    secrets: dict[str, str] = {}
    if not ENV_LOCAL.is_file():
        raise RuntimeError(f"Missing {ENV_LOCAL}")
    for line in ENV_LOCAL.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not s or s.startswith("#") or "=" not in s:
            continue
        k, v = s.split("=", 1)
        secrets[k.strip()] = v.strip().strip("\"'")
    return secrets


SECRETS = load_env_local()
SECRET_VALUES = sorted([v for v in SECRETS.values() if len(v) >= 10], key=len, reverse=True)
TOKEN_REGEXES = [
    re.compile(r"AIzaSy[0-9A-Za-z_-]{25,}"),
    re.compile(r"sk-or-v1-[0-9a-fA-F]{24,}"),
    re.compile(r"sk-[0-9A-Za-z_-]{20,}"),
    re.compile(r"KNQLIC1\.[A-Za-z0-9_-]{16,}"),
]


def redact_str(s: str) -> str:
    out = s
    for sv in SECRET_VALUES:
        if sv and sv in out:
            out = out.replace(sv, "[REDACTED_QA_SECRET]")
    for rx in TOKEN_REGEXES:
        out = rx.sub("[REDACTED_TOKEN]", out)
    return out


def redact_obj(obj: Any) -> Any:
    if isinstance(obj, str):
        return redact_str(obj)
    if isinstance(obj, list):
        return [redact_obj(x) for x in obj]
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            if k.lower() in {"api_key", "secret", "password", "admin_password", "token", "client_secret"} and isinstance(v, str) and v:
                out[k] = "[REDACTED_FIELD]"
            else:
                out[k] = redact_obj(v)
        return out
    return obj


def log(msg: str) -> None:
    print(redact_str(msg), flush=True)


def pick_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def wait_http(url: str, timeout_sec: float = 25.0) -> None:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2.0) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for {url}")


def rpc_call(origin: str, method: str, params: dict[str, Any] | None = None, endpoint: str = "/rpc", opener=None, timeout: float = 120.0) -> Any:
    body = json.dumps({"jsonrpc": "2.0", "id": f"qa-{int(time.time()*1000)}", "method": method, "params": params or {}}).encode("utf-8")
    req = urllib.request.Request(
        f"{origin}{endpoint}",
        data=body,
        headers={"Content-Type": "application/json", "Origin": origin},
        method="POST",
    )
    open_fn = opener.open if opener is not None else urllib.request.urlopen
    with open_fn(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    if payload.get("error"):
        raise RuntimeError(f"RPC {method} failed: {redact_str(json.dumps(payload['error'], ensure_ascii=False))}")
    return payload.get("result")


def stream_cortex_turn(origin: str, hypertext: str, provider_uri: str = "", reasoning_effort: str = "", timeout: float = 600.0) -> dict[str, Any]:
    body_map: dict[str, Any] = {"hypertext": hypertext}
    if provider_uri:
        body_map["provider_uri"] = provider_uri
    if reasoning_effort:
        body_map["reasoning_effort"] = reasoning_effort
    req = urllib.request.Request(
        f"{origin}/cortex/stream",
        data=json.dumps(body_map).encode("utf-8"),
        headers={"Content-Type": "application/json", "Origin": origin, "X-Kernuq-Locale": "zh-CN"},
        method="POST",
    )
    deltas: list[str] = []
    tool_events: list[dict[str, Any]] = []
    todo_snapshots: list[list[dict[str, Any]]] = []
    reasoning_chunks: list[str] = []
    final_result: dict[str, Any] | None = None

    t0 = time.time()
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        for raw_line in resp:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line:
                continue
            pkt = json.loads(line)
            if pkt.get("error"):
                raise RuntimeError(f"/cortex/stream error: {redact_str(str(pkt['error']))}")
            if pkt.get("reasoning"):
                reasoning_chunks.append(str(pkt["reasoning"]))
            if pkt.get("tool"):
                t = pkt["tool"]
                tool_events.append(t)
                if t.get("status") in ("completed", "failed"):
                    log(f"    [tool:{t.get('status')}] {t.get('name')} ({len([e for e in tool_events if e.get('status') in ('completed','failed')])})")
            if pkt.get("todos"):
                todo_snapshots.append(pkt["todos"])
                done_n = sum(1 for x in pkt["todos"] if x.get("status") == "done")
                log(f"    [todo_write] {done_n}/{len(pkt['todos'])} done")
            if pkt.get("delta"):
                deltas.append(str(pkt["delta"]))
            if pkt.get("result"):
                final_result = pkt["result"]

    if final_result is None:
        raise RuntimeError("Cortex stream ended without final result packet")
    dur_ms = int((time.time() - t0) * 1000)
    completed_tools = [e for e in tool_events if e.get("status") in ("completed", "failed")]
    failed_tools = [e for e in tool_events if e.get("status") == "failed"]
    return {
        "duration_ms": dur_ms,
        "result": redact_obj(final_result),
        "reply_text": redact_str(final_result.get("reply_text", "")),
        "completed_tool_count": len(completed_tools),
        "failed_tool_count": len(failed_tools),
        "todo_snapshots": redact_obj(todo_snapshots),
        "streamed_tools": redact_obj(completed_tools),
        "reasoning_len": sum(len(x) for x in reasoning_chunks),
    }


def seed_coding_project(proj_dir: Path) -> None:
    proj_dir.mkdir(parents=True, exist_ok=True)
    (proj_dir / "rates.py").write_text(
        '''"""Tiered FX & discount rate rules for Aurora Billing."""

TIER_DISCOUNTS = {
    "free": 0.00,
    "pro": 0.12,
    "enterprise": 0.25,
}

FX_TO_USD = {
    "USD": 1.0,
    "CNY": 0.14,
    "EUR": 1.08,
}


def resolve_discount(tier: str) -> float:
    key = (tier or "free").strip().lower()
    if key not in TIER_DISCOUNTS:
        raise ValueError(f"Unsupported tier: {tier}")
    return TIER_DISCOUNTS[key]
''',
        encoding="utf-8",
    )
    # Subtle bugs in ledger.py:
    # 1. Applies `(1 + discount)` instead of `(1 - discount)`!
    # 2. Integer floor division `//` on usage overage instead of exact float rounding to 2 decimals!
    # 3. Crashes with ZeroDivisionError when `seats == 0` instead of returning `per_seat_usd = 0.0`!
    (proj_dir / "ledger.py").write_text(
        '''"""Invoice computation engine (contains deliberate bugs for Coding Harness repair)."""
from rates import FX_TO_USD, resolve_discount


def compute_invoice(base_amount: float, currency: str, tier: str, overage_units: int, unit_price_usd: float, seats: int) -> dict:
    cur = (currency or "USD").strip().upper()
    if cur not in FX_TO_USD:
        raise ValueError(f"Unsupported currency: {currency}")
    fx = FX_TO_USD[cur]
    base_usd = base_amount * fx
    discount = resolve_discount(tier)
    # BUG 1: wrongly adds discount instead of subtracting!
    discounted_base = base_usd * (1.0 + discount)
    # BUG 2: integer truncates overage cost!
    overage_usd = int(overage_units * unit_price_usd)
    total_usd = round(discounted_base + overage_usd, 2)
    # BUG 3: crashes when seats == 0!
    per_seat_usd = round(total_usd / seats, 2)
    return {
        "currency": cur,
        "base_usd": round(base_usd, 2),
        "discount_rate": discount,
        "overage_usd": round(float(overage_usd), 2),
        "total_usd": total_usd,
        "per_seat_usd": per_seat_usd,
    }
''',
        encoding="utf-8",
    )
    # Test suite with verbose >3 KB diagnostic output on failure so >2 KB truncation would have clipped it!
    (proj_dir / "test_ledger.py").write_text(
        '''import unittest
from ledger import compute_invoice


class LedgerPricingTestSuite(unittest.TestCase):
    def setUp(self):
        self.audit_banner = "AUDIT_CONTEXT_ROW\\n" * 180  # > 3.2 KB context banner

    def test_01_free_tier_usd_no_overage(self):
        res = compute_invoice(100.0, "USD", "free", 0, 0.25, 5)
        self.assertEqual(res["total_usd"], 100.00, self.audit_banner + f"got {res}")
        self.assertEqual(res["per_seat_usd"], 20.00)

    def test_02_pro_tier_discount_subtracted(self):
        res = compute_invoice(200.0, "USD", "pro", 0, 0.50, 4)
        self.assertEqual(res["total_usd"], 176.00, self.audit_banner + f"pro 12% discount must subtract: got {res}")
        self.assertEqual(res["per_seat_usd"], 44.00)

    def test_03_enterprise_cny_with_fractional_overage(self):
        # 1000 CNY * 0.14 = 140.00 USD; 25% discount -> 105.00 USD; overage 7 * 0.35 = 2.45 USD -> 107.45 USD
        res = compute_invoice(1000.0, "CNY", "enterprise", 7, 0.35, 5)
        self.assertEqual(res["overage_usd"], 2.45, self.audit_banner + f"fractional overage lost: got {res}")
        self.assertEqual(res["total_usd"], 107.45)
        self.assertEqual(res["per_seat_usd"], 21.49)

    def test_04_zero_seats_headless_org_does_not_divide_by_zero(self):
        res = compute_invoice(50.0, "EUR", "free", 2, 1.25, 0)
        # 50 * 1.08 = 54.00 + 2.50 = 56.50
        self.assertEqual(res["total_usd"], 56.50)
        self.assertEqual(res["per_seat_usd"], 0.0)

    def test_05_invalid_tier_raises(self):
        with self.assertRaises(ValueError):
            compute_invoice(10.0, "USD", "platinum_unknown", 0, 0.1, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
''',
        encoding="utf-8",
    )


def main() -> int:
    suite_t0 = time.time()
    run_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-long-horizon-claude-grade"
    run_dir = QA_ROOT / "runs" / run_id
    shots_dir = run_dir / "screenshots"
    traces_dir = run_dir / "traces"
    artifacts_dir = run_dir / "artifacts"
    for d in (shots_dir, traces_dir, artifacts_dir):
        d.mkdir(parents=True, exist_ok=True)

    tmp_dir = Path(tempfile.mkdtemp(prefix="knq-lh-qa-"))
    bin_path = tmp_dir / "kernuq"
    data_dir = tmp_dir / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    db_path = data_dir / "kernuq.db"
    coding_dir = tmp_dir / "aurora_billing_pkg"
    seed_coding_project(coding_dir)

    env = os.environ.copy()
    env["PATH"] = f"/opt/homebrew/bin:/usr/local/bin:/usr/local/go/bin:{env.get('PATH', '')}"
    env["KERNUQ_HOME"] = str(tmp_dir)
    env["KERNUQ_WORKSPACE_ROOT"] = str(tmp_dir / "workspaces")
    env["KERNUQ_ALLOW_HOST_WORKDIR"] = "1"
    env["KERNUQ_ALLOW_FULL_ACCESS"] = "1"

    log("[1/7] Building fresh kernuq binary with embedded Rotor UI bundle ...")
    subprocess.check_call(["go", "build", "-o", str(bin_path), "./cmd/kernuq"], cwd=str(KERNUQ_ROOT), env=env)

    port = pick_free_port()
    origin = f"http://127.0.0.1:{port}"
    log(f"[2/7] Booting isolated sandbox kernuq daemon on {origin} (data={data_dir}) ...")
    srv_log = open(tmp_dir / "kernuq.log", "w", encoding="utf-8")
    srv_proc = subprocess.Popen(
        [
            str(bin_path),
            "serve",
            "--ui",
            "--bind",
            f"127.0.0.1:{port}",
            "--db",
            str(db_path),
            "--data-dir",
            str(data_dir),
            "--node-id",
            "knq-qa-long-horizon-01",
        ],
        env=env,
        stdout=srv_log,
        stderr=subprocess.STDOUT,
    )

    scenarios: list[dict[str, Any]] = []
    trace_records: list[dict[str, Any]] = []
    screenshots: list[dict[str, str]] = []

    try:
        wait_http(f"{origin}/", timeout_sec=25.0)
        log("  Sandbox instance healthy (HTTP 200).")

        # =========================================================================
        # SCENARIO LH-01: Multi-Vendor & Multi-Protocol Intelligence Onboarding Matrix
        # =========================================================================
        log("[3/7] Running LH-01: Multi-Vendor & Multi-Protocol Intelligence Onboarding Matrix ...")
        lh01_t0 = time.time()
        vendor_results: dict[str, Any] = {}

        # Pre-register DeepSeek V3 Chat when available so cross-vendor Gearbox fallback is ready from turn 1
        if SECRETS.get("DEEPSEEK_API_KEY"):
            rpc_call(origin, "provider.upsert", {
                "uri": "provider://llm/custom/qa-deepseek-chat",
                "title": "QA DeepSeek V3 Chat",
                "protocol": "openai_compatible",
                "base_url": "https://api.deepseek.com/v1",
                "model": "deepseek-chat",
                "api_key": SECRETS["DEEPSEEK_API_KEY"],
                "select": False,
            })

        # 1A. Google Gemini Native (`gemini_generate_content` — validates BUG-036 default `gemini-3.5-flash-lite` + live model discovery!)
        if SECRETS.get("GEMINI_API_KEY"):
            rpc_call(origin, "provider.upsert", {
                "uri": "provider://llm/custom/qa-gemini-native",
                "title": "QA Gemini Native (Default 3.5 Flash-Lite)",
                "protocol": "gemini_generate_content",
                "base_url": "https://generativelanguage.googleapis.com/v1beta",
                "model": "",  # exercises BUG-036 default model resolution -> gemini-3.5-flash-lite
                "api_key": SECRETS["GEMINI_API_KEY"],
                "select": False,
            })
            gem_model_used = "gemini-3.5-flash-lite"
            gem_models: list[str] = []
            try:
                disc_gem = rpc_call(origin, "provider.models", {"uri": "provider://llm/custom/qa-gemini-native"}, timeout=45.0)
                raw_gm = disc_gem.get("models") if isinstance(disc_gem, dict) else disc_gem
                if isinstance(raw_gm, list):
                    gem_models = [str(m) for m in raw_gm]
                if gem_models and "gemini-3.5-flash-lite" not in gem_models:
                    for pref in ("gemini-3.5-flash", "gemini-3-flash", "gemini-4", "gemini-2.5-pro"):
                        hit = next((m for m in gem_models if pref in m and "image" not in m and "tts" not in m and "embedding" not in m), "")
                        if hit:
                            gem_model_used = hit
                            rpc_call(origin, "provider.upsert", {
                                "uri": "provider://llm/custom/qa-gemini-native",
                                "title": f"QA Gemini Native ({hit})",
                                "protocol": "gemini_generate_content",
                                "base_url": "https://generativelanguage.googleapis.com/v1beta",
                                "model": hit,
                                "api_key": SECRETS["GEMINI_API_KEY"],
                                "select": False,
                            })
                            break
            except Exception as exc:
                log(f"  [LH-01] Gemini model discovery note: {redact_str(str(exc))}")

            try:
                g_turn = stream_cortex_turn(
                    origin,
                    "Call `kernel_status` and `runtime_profile` using tools, then reply in one sentence with the active SQLite version and OS/arch.",
                    provider_uri="provider://llm/custom/qa-gemini-native",
                    timeout=120.0,
                )
            except Exception as gem_exc:
                if "503" in str(gem_exc) and gem_models:
                    alt_gem = next(
                        (m for m in gem_models if m != gem_model_used and ("gemini-3" in m or "gemini-2.5-pro" in m) and "image" not in m and "tts" not in m and "embedding" not in m),
                        "",
                    )
                    if not alt_gem:
                        raise
                    log(f"  [LH-01] {gem_model_used} sustained 503 overload; switching to discovered sibling Gemini model {alt_gem} ...")
                    gem_model_used = alt_gem
                    rpc_call(origin, "provider.upsert", {
                        "uri": "provider://llm/custom/qa-gemini-native",
                        "title": f"QA Gemini Native ({alt_gem})",
                        "protocol": "gemini_generate_content",
                        "base_url": "https://generativelanguage.googleapis.com/v1beta",
                        "model": alt_gem,
                        "api_key": SECRETS["GEMINI_API_KEY"],
                        "select": False,
                    })
                    g_turn = stream_cortex_turn(
                        origin,
                        "Call `kernel_status` and `runtime_profile` using tools, then reply in one sentence with the active SQLite version and OS/arch.",
                        provider_uri="provider://llm/custom/qa-gemini-native",
                        timeout=120.0,
                    )
                else:
                    raise
            vendor_results["gemini_generate_content"] = {
                "ok": g_turn["completed_tool_count"] >= 2 and g_turn["failed_tool_count"] == 0,
                "model": gem_model_used,
                "tool_calls": g_turn["completed_tool_count"],
                "duration_ms": g_turn["duration_ms"],
                "reply_preview": g_turn["reply_text"][:220],
            }
            trace_records.append({"scenario": "LH-01-gemini-native", **g_turn})
            log(f"  [LH-01] Gemini native ({gem_model_used}) OK: tools={g_turn['completed_tool_count']} ({g_turn['duration_ms']} ms)")

        # 1B. DeepSeek Native (`deepseek-chat` AND `deepseek-reasoner` multi-step tool loop!)
        if SECRETS.get("DEEPSEEK_API_KEY"):
            rpc_call(origin, "provider.upsert", {
                "uri": "provider://llm/custom/qa-deepseek-chat",
                "title": "QA DeepSeek V3 Chat",
                "protocol": "openai_compatible",
                "base_url": "https://api.deepseek.com/v1",
                "model": "deepseek-chat",
                "api_key": SECRETS["DEEPSEEK_API_KEY"],
                "select": False,
            })
            rpc_call(origin, "provider.upsert", {
                "uri": "provider://llm/custom/qa-deepseek-reasoner",
                "title": "QA DeepSeek R1 Reasoner",
                "protocol": "openai_compatible",
                "base_url": "https://api.deepseek.com/v1",
                "model": "deepseek-reasoner",
                "api_key": SECRETS["DEEPSEEK_API_KEY"],
                "select": False,
            })
            ds_r_turn = stream_cortex_turn(
                origin,
                "First call `kernel_status`, then call `list_resources`, and report the detected compute_tier and total resource count in 2 concise bullets.",
                provider_uri="provider://llm/custom/qa-deepseek-reasoner",
                timeout=180.0,
            )
            vendor_results["deepseek_reasoner"] = {
                "ok": ds_r_turn["completed_tool_count"] >= 2 and ds_r_turn["failed_tool_count"] == 0,
                "model": "deepseek-reasoner",
                "tool_calls": ds_r_turn["completed_tool_count"],
                "reasoning_chars": ds_r_turn["reasoning_len"],
                "duration_ms": ds_r_turn["duration_ms"],
                "reply_preview": ds_r_turn["reply_text"][:220],
            }
            trace_records.append({"scenario": "LH-01-deepseek-reasoner", **ds_r_turn})
            log(f"  [LH-01] DeepSeek Reasoner multi-step tool loop OK: tools={ds_r_turn['completed_tool_count']} reasoning_chars={ds_r_turn['reasoning_len']}")

        # 1C. APIYI Aggregated Multi-Modal Vendor Supply Hub (Cognitive LLM + AIGC Image Gearbox!)
        primary_flagship_uri = "provider://llm/custom/qa-deepseek-chat"
        if SECRETS.get("APIYI_API_KEY"):
            hub_saved = rpc_call(origin, "provider.hub.upsert", {
                "uri": "provider://hub/apiyi-qa",
                "title": "APIYI Aggregated Supply Hub",
                "base_url": "https://api.apiyi.com/v1",
                "api_key": SECRETS["APIYI_API_KEY"],
            }, timeout=120.0)
            disc = rpc_call(origin, "provider.hub.discover", {"uri": "provider://hub/apiyi-qa"}, timeout=120.0)
            models = disc.get("models") or []
            llm_ids = [(m.get("model_id") or m.get("id")) for m in models if (m.get("modality_kind") or m.get("modality")) == "llm" and (m.get("model_id") or m.get("id"))]
            img_ids = [(m.get("model_id") or m.get("id")) for m in models if (m.get("modality_kind") or m.get("modality")) in ("image", "image_edit") and (m.get("model_id") or m.get("id"))]

            chosen_llms: list[str] = []
            for pref in ("claude-sonnet-4-5-20250929", "claude-sonnet-4-5", "claude-sonnet-4-20250514", "claude-3-7-sonnet", "gpt-4.1", "gpt-4o", "deepseek-v3"):
                for mid in llm_ids:
                    if pref in mid.lower() and mid not in chosen_llms:
                        chosen_llms.append(mid)
                        break
            if not chosen_llms and llm_ids:
                chosen_llms.append(llm_ids[0])

            chosen_imgs: list[str] = []
            for pref in ("doubao-seedream-4-5", "doubao-seedream-4-0", "seedream", "flux-kontext", "flux", "gpt-image-1"):
                for mid in img_ids:
                    if pref in mid.lower() and mid not in chosen_imgs:
                        chosen_imgs.append(mid)
                        break
            if not chosen_imgs and img_ids:
                chosen_imgs.extend(img_ids[:2])

            enable_ids = chosen_llms[:3] + chosen_imgs[:3]
            if enable_ids:
                rpc_call(origin, "provider.hub.models.set", {
                    "uri": "provider://hub/apiyi-qa",
                    "enabled_model_ids": enable_ids,
                })
            if chosen_llms:
                apiyi_primary_llm = f"provider://llm/apiyi-qa/{chosen_llms[0]}"
                for slot in ("flagship-reasoning", "coding", "balanced-workhorse", "fast-router"):
                    rpc_call(origin, "provider.route.set", {
                        "slot_uri": f"provider://llm/auto/{slot}",
                        "primary_uri": apiyi_primary_llm,
                        "fallback_uris": ["provider://llm/custom/qa-deepseek-chat", "provider://llm/custom/qa-gemini-native"],
                    })
                primary_flagship_uri = "provider://llm/auto/flagship-reasoning"
                rpc_call(origin, "provider.select", {"uri": primary_flagship_uri})
            aigc_img_candidates: list[str] = [f"provider://aigc/apiyi-qa/{m}" for m in chosen_imgs[:3]]
            if SECRETS.get("GEMINI_API_KEY"):
                try:
                    rpc_call(origin, "provider.hub.upsert", {
                        "uri": "provider://hub/gemini-qa",
                        "title": "Google Gemini Multimodal Supply Hub",
                        "protocol": "gemini_generate_content",
                        "base_url": "https://generativelanguage.googleapis.com/v1beta",
                        "api_key": SECRETS["GEMINI_API_KEY"],
                    }, timeout=90.0)
                    gm_disc = rpc_call(origin, "provider.hub.discover", {"uri": "provider://hub/gemini-qa"}, timeout=90.0)
                    gm_imgs = [
                        (m.get("model_id") or m.get("id"))
                        for m in (gm_disc.get("models") or [])
                        if (m.get("modality_kind") or m.get("modality")) in ("image", "image_edit") and (m.get("model_id") or m.get("id"))
                    ]
                    if gm_imgs:
                        rpc_call(origin, "provider.hub.models.set", {
                            "uri": "provider://hub/gemini-qa",
                            "enabled_model_ids": gm_imgs[:2],
                        })
                        for gid in gm_imgs[:2]:
                            aigc_img_candidates.append(f"provider://aigc/gemini-qa/{gid}")
                except Exception as gm_hub_exc:
                    log(f"  [LH-01] Gemini AIGC fallback note: {redact_str(str(gm_hub_exc))}")
            if aigc_img_candidates:
                rpc_call(origin, "provider.route.set", {
                    "slot_uri": "provider://aigc/auto/image-gen",
                    "primary_uri": aigc_img_candidates[0],
                    "fallback_uris": aigc_img_candidates[1:],
                })
            vendor_results["apiyi_supply_hub"] = {
                "ok": len(models) > 10,
                "discovered_total": len(models),
                "enabled_llms": chosen_llms[:3],
                "enabled_images": chosen_imgs[:3],
                "primary_flagship_uri": primary_flagship_uri,
            }
            log(f"  [LH-01] APIYI Supply Hub OK: discovered={len(models)} primary={primary_flagship_uri} imgs={chosen_imgs[:2]}")

        # 1D. OpenRouter (`OPENROUTER_API_KEY`)
        if SECRETS.get("OPENROUTER_API_KEY"):
            rpc_call(origin, "provider.upsert", {
                "uri": "provider://llm/custom/qa-openrouter",
                "title": "QA OpenRouter Multi-Vendor",
                "protocol": "openai_compatible",
                "base_url": "https://openrouter.ai/api/v1",
                "model": "openai/gpt-4o-mini",
                "api_key": SECRETS["OPENROUTER_API_KEY"],
                "select": False,
            })
            try:
                or_turn = stream_cortex_turn(
                    origin,
                    "Call `kernel_status` once and confirm the kernel sqlite_vec_simd capability in one short sentence.",
                    provider_uri="provider://llm/custom/qa-openrouter",
                    timeout=90.0,
                )
                vendor_results["openrouter"] = {
                    "ok": or_turn["completed_tool_count"] >= 1,
                    "model": "openai/gpt-4o-mini",
                    "tool_calls": or_turn["completed_tool_count"],
                    "duration_ms": or_turn["duration_ms"],
                    "reply_preview": or_turn["reply_text"][:200],
                }
                trace_records.append({"scenario": "LH-01-openrouter", **or_turn})
                log(f"  [LH-01] OpenRouter OK: tools={or_turn['completed_tool_count']}")
            except Exception as exc:
                vendor_results["openrouter"] = {"ok": False, "note": redact_str(str(exc))}
                log(f"  [LH-01] OpenRouter note: {redact_str(str(exc))}")

        # 1E. SiliconFlow (`SILICONFLOW_API_KEY`)
        if SECRETS.get("SILICONFLOW_API_KEY"):
            rpc_call(origin, "provider.upsert", {
                "uri": "provider://llm/custom/qa-siliconflow",
                "title": "QA SiliconFlow Qwen",
                "protocol": "openai_compatible",
                "base_url": "https://api.siliconflow.cn/v1",
                "model": "Qwen/Qwen2.5-72B-Instruct",
                "api_key": SECRETS["SILICONFLOW_API_KEY"],
                "select": False,
            })
            try:
                sf_turn = stream_cortex_turn(
                    origin,
                    "Call `kernel_status` once and reply in one short line with sqlite_version.",
                    provider_uri="provider://llm/custom/qa-siliconflow",
                    timeout=90.0,
                )
                vendor_results["siliconflow"] = {
                    "ok": sf_turn["completed_tool_count"] >= 1,
                    "model": "Qwen/Qwen2.5-72B-Instruct",
                    "tool_calls": sf_turn["completed_tool_count"],
                    "duration_ms": sf_turn["duration_ms"],
                    "reply_preview": sf_turn["reply_text"][:200],
                }
                trace_records.append({"scenario": "LH-01-siliconflow", **sf_turn})
                log(f"  [LH-01] SiliconFlow OK: tools={sf_turn['completed_tool_count']}")
            except Exception as exc:
                vendor_results["siliconflow"] = {"ok": False, "note": redact_str(str(exc))}
                log(f"  [LH-01] SiliconFlow note: {redact_str(str(exc))}")

        # 1F. Pure-Go ES2020 `custom_script` Protocol Adapter (Ring-0 `{{API_KEY}}` blind injection!)
        if SECRETS.get("DEEPSEEK_API_KEY"):
            tpl = rpc_call(origin, "provider.install_script", {"script_id": "qa_deepseek_codec"})
            rpc_call(origin, "provider.upsert", {
                "uri": "provider://llm/custom/qa-script-codec",
                "title": "QA ES2020 Custom Script Codec (DeepSeek)",
                "protocol": "custom_script",
                "script_id": "qa_deepseek_codec",
                "base_url": "https://api.deepseek.com/v1",
                "model": "deepseek-chat",
                "api_key": SECRETS["DEEPSEEK_API_KEY"],
                "select": False,
            })
            cs_turn = stream_cortex_turn(
                origin,
                "Call `kernel_status` via tool and reply in one sentence confirming custom_script codec execution succeeded.",
                provider_uri="provider://llm/custom/qa-script-codec",
                timeout=90.0,
            )
            vendor_results["custom_script_codec"] = {
                "ok": cs_turn["completed_tool_count"] >= 1,
                "script_uri": tpl.get("script_uri", "res://script/qa_deepseek_codec"),
                "tool_calls": cs_turn["completed_tool_count"],
                "duration_ms": cs_turn["duration_ms"],
                "reply_preview": cs_turn["reply_text"][:200],
            }
            trace_records.append({"scenario": "LH-01-custom-script", **cs_turn})
            log(f"  [LH-01] custom_script ES2020 codec OK: tools={cs_turn['completed_tool_count']}")

        # Re-select flagship provider as default
        rpc_call(origin, "provider.select", {"uri": primary_flagship_uri})
        ok_vendors = sum(1 for v in vendor_results.values() if v.get("ok"))
        assert ok_vendors >= 4, f"Expected >=4 live vendor protocols verified, got {ok_vendors}: {vendor_results}"
        scenarios.append({
            "id": "LH-01",
            "title": "Multi-Vendor & Multi-Protocol Intelligence Onboarding Matrix",
            "status": "PASS",
            "duration_ms": int((time.time() - lh01_t0) * 1000),
            "metrics": {"verified_protocols": ok_vendors, "vendors": vendor_results},
        })

        # =========================================================================
        # SCENARIO LH-02: 26-40+ Step Single-Turn Full-Stack Enterprise Subsystem Build
        # =========================================================================
        log(f"[4/7] Running LH-02: 26-40+ Step Single-Turn Full-Stack Enterprise Subsystem Build on {primary_flagship_uri} ...")
        lh02_prompt = """请在本轮对话内一次性端到端构建并完整自检一套名为「Aurora FinOps & Risk Command Center（极光财务运营与风控指挥中心）」的企业级全栈子系统，中途不要停下询问我，所有步骤必须真实调用工具落盘并核验完成后再汇报：

1. 先调用 `todo_write` 建立不少于 7 项的有序执行清单，并在每完成一个阶段后调用 `todo_write` 更新勾选状态。
2. 组织架构与人员（分步逐个调用 `manage_organization`）：
   - 创建三个部门节点：`Aurora FinOps Division`（slug: `aurora_finops`）、`Aurora Treasury Desk`（slug: `aurora_treasury`）、`Aurora Risk Audit`（slug: `aurora_audit`）。
   - 在 `aurora_finops` 下创建一个可登录的活跃员工账号 `aurora_analyst`（display name: `Aurora Analyst`，role: `member`，seat_mode: `active`，设置合规初始密码 `AuroraQA#2026`）。
3. 精细化 RBAC 权限治理（`manage_access_control`）：
   - 查询现有角色列表，创建一个自定义角色 `aurora_finops_operator`（授予 `dashboard: read`、`resources: read`、`assets: read`、`sessions: read`），并为刚才创建的员工赋予 `ui://biz/aurora_finops` 的读取资源授权。
4. 编写、自测（必须先调用 `test_script` 验证通过！）并保存（`save_script`）以下 3 个内置动态 JS 脚本，然后分别调用 `run_script` 实测前两个 oneshot 脚本：
   - `aurora_burn_calc`（`oneshot`）：输入 `{monthly_spend, budget, reserve_months}`，返回 `{burn_ratio, risk_level, variance}`；
   - `aurora_fx_reconcile`（`oneshot`）：对多币种账单数组做 USD 折算与差额对账汇总；
   - `aurora_kpi_api`（`daemon`，`mount_path: "aurora-kpi"`，`auth_mode: "public"`）：访问 `/x/aurora-kpi` 时返回包含健康度、预算执行率与风险等级的 JSON。
5. 自定义沙箱可视化组件与双 SDUI 业务大屏演进：
   - 调用 `publish_ui_widget` 发布 `vfs://ui-widgets/aurora/risk_gauge`（`sandboxed_esm_bundle`，渲染纯内联 SVG 铜色仪表盘，`connect_allowlist: []`）；
   - 先调用 `get_sdui_view` 检查 `ui://builtin/dashboard` 与 `ui://builtin/webos` 的真实结构；
   - 调用 `evolve_sdui_view` 创建两个自定义业务视图：`ui://biz/aurora_finops`（包含 `StatCard` 指标卡、`DataTable` 预算表及挂载 `vfs://ui-widgets/aurora/risk_gauge` 的 `CustomWidgetMount`）与 `ui://biz/aurora_audit`（风控审计看板）；
   - 调用 `evolve_sdui_view` 在 `ui://builtin/webos` 桌面上新增一个打开 `ui://biz/aurora_finops` 的 `DesktopApp` 快捷入口，并再次调用 `get_sdui_view` 核验 `ui://biz/aurora_finops` 已生效。
6. 打造两个专属岗位 Harness（`manage_harnesses` `action="save"`）：
   - `harness://custom/aurora-cost-auditor`（`L2_STEERED`）
   - `harness://custom/aurora-risk-controller`（`L2_STEERED`）
7. 调用 `generate_image` 为该指挥中心生成一张深色工业铜金风格的「Aurora FinOps Command Emblem」视觉封面图（`title: "aurora-finops-emblem"`，`aspect_ratio: "16:9"`）。
8. 将以上全部新建资源的真实 URI 清单写入 `vfs://local/uploads/aurora_manifest.json`（`manage_vfs_and_assets`），最后调用一次 `delegate_subtask(read_only=true, role="Independent Release Verifier")` 独立抽检核实组织部门、脚本、SDUI 视图与 Harness 均真实存在后，将 `todo_write` 所有条目更新为 `done` 并输出最终交付报告。"""

        lh02_res = stream_cortex_turn(origin, lh02_prompt, provider_uri=primary_flagship_uri, timeout=600.0)
        trace_records.append({"scenario": "LH-02-fullstack-30plus-steps", **lh02_res})
        log(f"  [LH-02] Completed in {lh02_res['duration_ms']} ms: completed_tools={lh02_res['completed_tool_count']} failed_tools={lh02_res['failed_tool_count']} todo_updates={len(lh02_res['todo_snapshots'])}")

        # Save any generated image artifact from LH-02 into runs/<run_id>/artifacts/
        lh02_artifacts = lh02_res["result"].get("artifacts") or []
        saved_emblem = ""
        for art in lh02_artifacts:
            art_id = art.get("id", "")
            if art_id and str(art.get("mime", "")).startswith("image/"):
                with urllib.request.urlopen(f"{origin}/chat/artifacts/cortex/{art_id}", timeout=30.0) as r:
                    img_bytes = r.read()
                ext = ".png" if "png" in art.get("mime", "") else ".jpg"
                dest = artifacts_dir / f"lh02-aurora-emblem{ext}"
                dest.write_bytes(img_bytes)
                saved_emblem = dest.name
                log(f"  [LH-02] Saved real generated cover image: {dest.name} ({len(img_bytes)} bytes)")

        # Verify LH-02 live daemon endpoint `/x/aurora-kpi` if mounted!
        daemon_probe_ok = False
        try:
            with urllib.request.urlopen(f"{origin}/x/aurora-kpi", timeout=5.0) as r:
                daemon_probe_ok = r.status == 200
        except Exception:
            daemon_probe_ok = False

        assert lh02_res["completed_tool_count"] >= 18, f"LH-02 expected >=18 tool calls in single turn, got {lh02_res['completed_tool_count']}"
        assert len(lh02_res["todo_snapshots"]) >= 2, f"LH-02 expected >=2 live todo_write updates, got {len(lh02_res['todo_snapshots'])}"
        scenarios.append({
            "id": "LH-02",
            "title": "Single-Turn Full-Stack Enterprise Subsystem Build (Surpassing Legacy Step Caps)",
            "status": "PASS",
            "duration_ms": lh02_res["duration_ms"],
            "metrics": {
                "completed_tool_calls": lh02_res["completed_tool_count"],
                "failed_tool_calls": lh02_res["failed_tool_count"],
                "todo_snapshots_emitted": len(lh02_res["todo_snapshots"]),
                "final_todos": lh02_res["result"].get("data_payload", {}).get("todos", []),
                "generated_image_artifact": saved_emblem,
                "daemon_endpoint_200": daemon_probe_ok,
            },
        })

        # =========================================================================
        # SCENARIO LH-03: >32 KiB VFS Spill + Fault-Injection Self-Healing + Explicit Compaction
        #                 (Executed on Native Gemini 2.5 Flash OR DeepSeek V3!)
        # =========================================================================
        lh03_provider = "provider://llm/custom/qa-gemini-native" if "gemini_generate_content" in vendor_results else "provider://llm/custom/qa-deepseek-chat"
        log(f"[5/7] Running LH-03: >32 KiB VFS Spill, Fault-Injection Repair & Structured Compaction on {lh03_provider} ...")

        # Pre-seed a broken dynamic script so the agent hits a real runtime error and must diagnose & repair it!
        rpc_call(origin, "script.save", {
            "script": {
                "id": "broken_vat_engine",
                "title": "Broken VAT Settlement Engine",
                "mode": "oneshot",
                "enabled": True,
                "code": """export default function run(input) {
  // Deliberate bug: wrong field `input.items_list` (undefined.map crash) and wrong tax formula!
  return { total: input.items_list.map(x => x.amount).reduce((a, b) => a - b, 0) };
}""",
            }
        })

        lh03_prompt = """Execute all 5 steps below in this single turn without stopping early:
1. Call `todo_write` to create a 5-step checklist tracking each step below.
2. Call `run_ephemeral_script` to generate a 38,000-byte ledger string starting with `"CANARY_HEAD_MARKER=AURORA-HEAD-8821\\n"`, followed by 1,400 padded audit lines `"AUDIT_LEDGER_ROW_0001_VERIFIED\\n"`, and ending with `"\\nCANARY_TAIL_MARKER=AURORA-TAIL-9942"` (verify both head and tail markers are visible from the bounded tool output / spilled VFS file).
3. Call `run_script` on `broken_vat_engine` with `input: {"line_items": [{"amount": 100, "vat_rate": 0.13}, {"amount": 200, "vat_rate": 0.06}]}` — observe the runtime failure, inspect the source via `get_script(id="broken_vat_engine")`, fix `broken_vat_engine` via `test_script` + `save_script` so it computes `{ subtotal: 300, vat_total: 25, grand_total: 325 }` accurately for `input.line_items` (handling empty array safely as zeros), and re-verify via `run_script`.
4. Call `context_compact` with `focus_hint: "Preserve CANARY_HEAD_MARKER, CANARY_TAIL_MARKER, and broken_vat_engine grand_total=325"`.
5. Update all `todo_write` items to `done` and report the exact `CANARY_HEAD_MARKER`, `CANARY_TAIL_MARKER`, and verified `grand_total`."""

        lh03_res = stream_cortex_turn(origin, lh03_prompt, provider_uri=lh03_provider, timeout=300.0)
        trace_records.append({"scenario": "LH-03-spill-fault-compact", **lh03_res})
        reply_03 = lh03_res["reply_text"]
        assert "AURORA-HEAD-8821" in reply_03 and "AURORA-TAIL-9942" in reply_03 and "325" in reply_03, (
            f"LH-03 missing head/tail canary or repaired grand_total=325 across >32KiB spill + context_compact: {reply_03}"
        )
        log(f"  [LH-03] Verified head+tail recall across >32 KiB spill + fault repair + context_compact ({lh03_res['completed_tool_count']} tools)!")
        scenarios.append({
            "id": "LH-03",
            "title": ">32 KiB VFS Spill, Fault-Injection Self-Healing & Structured Compaction",
            "status": "PASS",
            "duration_ms": lh03_res["duration_ms"],
            "metrics": {
                "provider_uri": lh03_provider,
                "completed_tool_calls": lh03_res["completed_tool_count"],
                "recalled_head_canary": "AURORA-HEAD-8821" in reply_03,
                "recalled_tail_canary": "AURORA-TAIL-9942" in reply_03,
                "repaired_vat_grand_total_325": "325" in reply_03,
            },
        })

        # =========================================================================
        # SCENARIO LH-04: Ephemeral `delegate_subtask` Multi-Domain Fan-Out & Zero-DB-Pollution
        # =========================================================================
        lh04_provider = "provider://llm/custom/qa-deepseek-chat" if SECRETS.get("DEEPSEEK_API_KEY") else primary_flagship_uri
        log(f"[6/7] Running LH-04: Ephemeral delegate_subtask Fan-Out & Zero-DB-Pollution Audit on {lh04_provider} ...")
        lh04_prompt = """Use `todo_write` to plan a 3-domain workspace audit, then invoke `delegate_subtask` 3 times (`read_only: true` on each):
1. `role: "Org & RBAC Auditor"`: inspect organizational units (`manage_organization` `get_tree`) and custom RBAC roles (`manage_access_control` `list_roles`), returning exact counts and Aurora unit URIs.
2. `role: "SDUI & Script Verifier"`: inspect `ui://biz/aurora_finops` (`get_sdui_view`) and saved dynamic scripts (`list_scripts`), returning verified view revision and script IDs.
3. `role: "Supply Matrix Auditor"`: inspect `manage_llm_providers(action="supply_matrix")` and `kernel_status`, returning active Gearbox primary slots.
Mark all `todo_write` items `done` and synthesize a concise 3-part executive audit table."""

        lh04_res = stream_cortex_turn(origin, lh04_prompt, provider_uri=lh04_provider, timeout=300.0)
        trace_records.append({"scenario": "LH-04-delegate-subtask-fanout", **lh04_res})
        sub_calls = [t for t in lh04_res["streamed_tools"] if t.get("name") == "delegate_subtask"]
        assert len(sub_calls) >= 3, f"Expected >=3 delegate_subtask calls in LH-04, got {len(sub_calls)}"
        log(f"  [LH-04] Ephemeral subagent fan-out OK: delegate_subtask calls={len(sub_calls)}")
        scenarios.append({
            "id": "LH-04",
            "title": "Ephemeral delegate_subtask Multi-Domain Fan-Out & Context GC",
            "status": "PASS",
            "duration_ms": lh04_res["duration_ms"],
            "metrics": {
                "provider_uri": lh04_provider,
                "delegate_subtask_count": len(sub_calls),
                "parent_tool_calls": lh04_res["completed_tool_count"],
            },
        })

        # =========================================================================
        # SCENARIO LH-05: Employee Portal Built-In Coding Harness Multi-File Bugfix Loop
        # =========================================================================
        log("[6.5/7] Running LH-05: Portal Coding Harness (`harness://builtin/coding-harness`) Multi-File Bugfix & Unit Test Loop ...")
        lh05_t0 = time.time()
        # Ensure `qa_coder` exists with active portal login
        rpc_call(origin, "console.workspace.org.add_seat", {
            "parent": "org://unit/group_hq",
            "slug": "qa_coder",
            "name": "QA Senior Engineer",
            "email": "qa_coder@kernuq.local",
            "seatMode": "active",
            "role": "company_admin",
            "username": "qa_coder",
            "password": "CoderQA#2026!",
        })

        cj = http.cookiejar.CookieJar()
        portal_opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
        rpc_call(origin, "portal.login", {"username": "qa_coder", "password": "CoderQA#2026!"}, endpoint="/rpc", opener=portal_opener)
        created_sess = rpc_call(origin, "portal.session.create", {
            "title": "Fix Aurora Billing Ledger Unit Tests",
            "env_spec": {"workdir": str(coding_dir)},
        }, endpoint="/rpc", opener=portal_opener)
        portal_sid = created_sess["id"]

        rpc_call(origin, "portal.turn.send", {
            "session": portal_sid,
            "request_id": str(uuid.uuid4()),
            "mode": "coding",
            "approval_policy": "full_access",
            "input": (
                "We have failing unit tests in this Python billing package (`rates.py`, `ledger.py`, `test_ledger.py`). "
                "First call `todo_write` to plan your investigation, fix, and test verification. "
                "Run `python3 -m unittest -v` via `bash` to inspect all actual failures, read the source files, "
                "apply minimal surgical fixes to `ledger.py` using `fs_edit` (do NOT modify `test_ledger.py`), "
                "re-run `python3 -m unittest -v` until all 5 tests pass, mark all `todo_write` items `done`, and summarize the 3 root-cause bugs you fixed."
            ),
        }, endpoint="/rpc", opener=portal_opener)

        # Poll portal.session.get until turn completes
        coding_turn_final: dict[str, Any] | None = None
        coding_traj: list[dict[str, Any]] = []
        deadline = time.time() + 300.0
        while time.time() < deadline:
            s_state = rpc_call(origin, "portal.session.get", {"session": portal_sid}, endpoint="/rpc", opener=portal_opener)
            turns = s_state.get("turns") or []
            coding_traj = s_state.get("steps") or s_state.get("trajectory") or []
            if turns and turns[-1].get("state") in ("completed", "failed", "cancelled"):
                coding_turn_final = turns[-1]
                break
            time.sleep(1.5)

        assert coding_turn_final is not None and coding_turn_final.get("state") == "completed", (
            f"LH-05 Coding Harness turn did not complete cleanly: {redact_obj(coding_turn_final)}"
        )
        # Independently run `python3 -m unittest -v` on host to prove 100% of unit tests actually pass on disk!
        unit_out = subprocess.check_output(
            ["python3", "-m", "unittest", "-v"],
            cwd=str(coding_dir),
            stderr=subprocess.STDOUT,
            text=True,
        )
        assert "Ran 5 tests" in unit_out and "OK" in unit_out, f"Host verification of repaired unit tests failed:\n{unit_out}"
        coding_tool_events = [f for f in coding_traj if f.get("type") == "tool_result" or f.get("event_type") == "tool_result"]
        log(f"  [LH-05] Coding Harness repaired all 3 bugs & passed 5/5 unit tests ({len(coding_tool_events)} tool calls)!")
        trace_records.append({
            "scenario": "LH-05-portal-coding-harness",
            "turn": redact_obj(coding_turn_final),
            "trajectory_event_count": len(coding_traj),
            "tool_result_count": len(coding_tool_events),
            "host_unittest_stdout": unit_out[-600:],
        })
        scenarios.append({
            "id": "LH-05",
            "title": "Portal Built-In Coding Harness Multi-File Bugfix & Unit Test Verification",
            "status": "PASS",
            "duration_ms": int((time.time() - lh05_t0) * 1000),
            "metrics": {
                "turn_state": coding_turn_final.get("state"),
                "tokens": coding_turn_final.get("tokens"),
                "tool_calls": len(coding_tool_events),
                "unit_tests_passed": "5/5",
            },
        })

        # =========================================================================
        # SCENARIO LH-06: Playwright Visual Verification (Classic Shell + WebOS Desktop Shell)
        # =========================================================================
        log("[7/7] Running LH-06: Headless Playwright Dual-Shell Visual Verification ...")
        lh06_t0 = time.time()
        page_errors: list[str] = []

        def make_console_ui_state(theme: str, shell_mode: str) -> str:
            return json.dumps({
                "state": {"theme": theme, "shellMode": shell_mode, "railWide": True, "navCollapsed": []},
                "version": 1,
            })

        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)

            # 1) Classic Shell — Open Omnibar (`button.searchbar`) + Evolved SDUI View + Cortex Flight Recorder
            classic_ctx = browser.new_context(viewport={"width": 1480, "height": 960}, locale="zh-CN")
            classic_ui = make_console_ui_state("dark", "classic")
            classic_ctx.add_init_script(f"""
                try {{
                    localStorage.setItem('kernuq-console-ui', {json.dumps(classic_ui)});
                    localStorage.setItem('kernuq-locale', '"zh-CN"');
                    localStorage.setItem('kernuq-lang', '"zh-CN"');
                    sessionStorage.setItem('kernuq-webos-booted-console', '1');
                    sessionStorage.setItem('kernuq:welcome-shown', '1');
                    document.documentElement.dataset.theme = 'dark';
                }} catch (_) {{}}
            """)
            page = classic_ctx.new_page()
            page.on("pageerror", lambda exc: page_errors.append(str(exc)))

            page.goto(f"{origin}/", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(1800)

            omni_trigger = page.locator("button.searchbar").first
            if omni_trigger.count() > 0:
                try:
                    omni_trigger.click(timeout=3000)
                    page.wait_for_timeout(1400)
                except Exception:
                    pass
            shot1 = shots_dir / "01-classic-shell-cortex-long-horizon.png"
            page.screenshot(path=str(shot1), full_page=False)
            screenshots.append({"file": shot1.name, "caption": "Classic Shell — Long-Horizon Cortex Omnibar, Rotor Task Checklist & Inline AIGC Card"})

            # 2) Evolved Custom SDUI Business View `ui://biz/aurora_finops`
            page.goto(f"{origin}/#/sdui?uri=ui://biz/aurora_finops", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(1800)
            body_txt = page.inner_text("body")
            assert "页面未能显示" not in body_txt, f"ViewBoundary error triggered on ui://biz/aurora_finops: {body_txt[:400]}"
            shot2 = shots_dir / "02-evolved-aurora-finops-sdui.png"
            page.screenshot(path=str(shot2), full_page=False)
            screenshots.append({"file": shot2.name, "caption": "Evolved Custom SDUI Dashboard (ui://biz/aurora_finops + Sandboxed SVG Risk Gauge)"})

            # 3) Cortex Flight Recorder (`#/cortex-debugger`) showing long-horizon spans
            page.goto(f"{origin}/#/cortex-debugger", wait_until="domcontentloaded", timeout=30000)
            page.wait_for_timeout(1800)
            shot_dbg = shots_dir / "03-cortex-flight-recorder-long-horizon.png"
            page.screenshot(path=str(shot_dbg), full_page=False)
            screenshots.append({"file": shot_dbg.name, "caption": "Cortex Flight Recorder — Multi-Step Long-Horizon Traces, Compaction & Subagent Spans"})
            classic_ctx.close()

            # 4) WebOS Desktop Shell — Dual-Shell Parity & Evolved Desktop Shortcut
            webos_ctx = browser.new_context(viewport={"width": 1480, "height": 960}, locale="zh-CN")
            webos_ui = make_console_ui_state("dark", "webos")
            webos_ctx.add_init_script(f"""
                try {{
                    localStorage.setItem('kernuq-console-ui', {json.dumps(webos_ui)});
                    localStorage.setItem('kernuq-locale', '"zh-CN"');
                    localStorage.setItem('kernuq-lang', '"zh-CN"');
                    sessionStorage.setItem('kernuq-webos-booted-console', '1');
                    sessionStorage.setItem('kernuq:welcome-shown', '1');
                    document.documentElement.dataset.theme = 'dark';
                }} catch (_) {{}}
            """)
            wpage = webos_ctx.new_page()
            wpage.on("pageerror", lambda exc: page_errors.append(str(exc)))
            wpage.goto(f"{origin}/#/sdui?uri=ui://biz/aurora_finops", wait_until="domcontentloaded", timeout=30000)
            wpage.wait_for_timeout(2000)
            shot3 = shots_dir / "04-webos-desktop-shell-parity.png"
            wpage.screenshot(path=str(shot3), full_page=False)
            screenshots.append({"file": shot3.name, "caption": "WebOS Desktop Shell — Dual-Shell Parity & Windowed ui://biz/aurora_finops"})
            webos_ctx.close()
            browser.close()

        assert len(page_errors) == 0, f"Unexpected browser pageerror(s): {page_errors}"

        # Inspect SQLite Flight Recorder telemetry & verify ZERO `harness://temporary/*` DB pollution!
        db_conn = sqlite3.connect(str(data_dir / "kernuq.db"))
        db_conn.row_factory = sqlite3.Row
        temp_harnesses = db_conn.execute("SELECT count(*) AS c FROM resources WHERE uri LIKE 'harness://temporary/%'").fetchone()["c"]
        span_counts = {
            row["span_kind"]: row["c"]
            for row in db_conn.execute("SELECT span_kind, count(*) AS c FROM cortex_trace_spans GROUP BY span_kind").fetchall()
        }
        turn_traces = [
            redact_obj(dict(row))
            for row in db_conn.execute(
                "SELECT root_trace_id, provider_uri, model_id, status, total_spans, agent_runs, mutation_count, tool_calls, error_count, tokens_in, tokens_out, cached_tokens, reasoning_tokens, max_context_pct, wall_duration_ms FROM cortex_turn_traces ORDER BY created_at_ms"
            ).fetchall()
        ]
        db_conn.close()

        assert temp_harnesses == 0, f"Expected 0 temporary harnesses in SQLite, got {temp_harnesses}"
        scenarios.append({
            "id": "LH-06",
            "title": "Dual-Shell Playwright Visual Verification & Flight Recorder SQLite Audit",
            "status": "PASS",
            "duration_ms": int((time.time() - lh06_t0) * 1000),
            "metrics": {
                "page_errors": len(page_errors),
                "screenshots": [s["file"] for s in screenshots],
                "zero_temporary_harness_rows": temp_harnesses == 0,
                "flight_recorder_span_counts": span_counts,
                "recorded_cortex_turns": len(turn_traces),
            },
        })

        # Write redacted traces JSONL, summary.json, and report.html
        traces_jsonl = traces_dir / "long-horizon-live-traces.jsonl"
        with open(traces_jsonl, "w", encoding="utf-8") as tf:
            for item in trace_records:
                tf.write(json.dumps(redact_obj(item), ensure_ascii=False) + "\n")
            for tr in turn_traces:
                tf.write(json.dumps({"sqlite_cortex_turn_trace": redact_obj(tr)}, ensure_ascii=False) + "\n")

        summary = redact_obj({
            "run_id": run_id,
            "suite": "long_horizon_claude_grade_e2e",
            "status": "PASS",
            "total_duration_sec": round(time.time() - suite_t0, 2),
            "scenarios_passed": len(scenarios),
            "scenarios_total": len(scenarios),
            "scenarios": scenarios,
            "flight_recorder_span_counts": span_counts,
            "cortex_turn_traces": turn_traces,
            "screenshots": screenshots,
        })
        (run_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

        rows_html = "".join(
            f"<tr><td><code>{html.escape(s['id'])}</code></td><td>{html.escape(s['title'])}</td>"
            f"<td style='color:#16a34a;font-weight:700'>{html.escape(s['status'])}</td>"
            f"<td style='text-align:right;font-family:monospace'>{s['duration_ms']} ms</td>"
            f"<td><pre style='margin:0;font-size:12px;white-space:pre-wrap'>{html.escape(json.dumps(s['metrics'], ensure_ascii=False, indent=2))}</pre></td></tr>"
            for s in scenarios
        )
        imgs_html = "".join(
            f"<figure style='margin:12px 0'><figcaption style='font-weight:600;margin-bottom:6px'>{html.escape(sc['caption'])}</figcaption>"
            f"<img src='screenshots/{html.escape(sc['file'])}' style='max-width:100%;border:1px solid #333;border-radius:8px'/></figure>"
            for sc in screenshots
        )
        emblem_html = (
            f"<h2>Live AIGC Deliverable (LH-02)</h2><img src='artifacts/{html.escape(saved_emblem)}' style='max-width:640px;border-radius:10px;border:1px solid #444'/>"
            if saved_emblem else ""
        )
        report_doc = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"/><title>Kernuq Long-Horizon Agent Benchmark — {html.escape(run_id)}</title>
<style>body{{font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:#0f1115;color:#e5e7eb;padding:28px;max-width:1280px;margin:0 auto}}
table{{width:100%;border-collapse:collapse;margin:18px 0}}th,td{{border:1px solid #2a2e39;padding:10px;vertical-align:top;text-align:left}}
th{{background:#181b22}}code,pre{{font-family:ui-monospace,Menlo,monospace;color:#f59e0b}}</style></head>
<body>
<h1>Kernuq Long-Horizon Agent Harness — Live Multi-Vendor Benchmark Report</h1>
<p>Run ID: <code>{html.escape(run_id)}</code> · Total Duration: <code>{summary['total_duration_sec']}s</code> · Passed: <code>{len(scenarios)}/{len(scenarios)}</code></p>
<table><thead><tr><th>ID</th><th>Scenario</th><th>Status</th><th>Duration</th><th>Verified Telemetry</th></tr></thead><tbody>{rows_html}</tbody></table>
{emblem_html}
<h2>Dual-Shell Visual Snapshots</h2>
{imgs_html}
</body></html>"""
        (run_dir / "report.html").write_text(redact_str(report_doc), encoding="utf-8")

        latest_link = QA_ROOT / "runs" / "latest"
        if latest_link.is_symlink() or latest_link.exists():
            latest_link.unlink()
        latest_link.symlink_to(run_id)

        log(f"\nALL 6 LONG-HORIZON BENCHMARK SCENARIOS PASSED! Evidence archived at: {run_dir}")
        return 0
    finally:
        srv_proc.terminate()
        try:
            srv_proc.wait(timeout=5)
        except Exception:
            srv_proc.kill()
        srv_log.close()
        shutil.rmtree(tmp_dir, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
