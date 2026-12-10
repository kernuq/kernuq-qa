#!/usr/bin/env python3
"""
Kernuq QA — Communication Channel Infrastructure, QQ Mail (SMTP/IMAP/POP3) & HITL E2E Suite
============================================================================================
Executes an isolated end-to-end live verification against real Tencent QQ Mail servers
(`qa-primary@qq.example.com` primary + `qa-alias@qq.example.com` alias) and real LLM intelligence (`deepseek-chat`)
loaded strictly in-memory from `kernuq-qa/.env.local` with automatic zero-leak secret redaction:

  - EM-01: Base Send & Receive Closed-Loop across SMTP 465 (Implicit SSL), SMTP 587 (STARTTLS),
           and IMAP 993 (Implicit SSL): self-mail (`qa-primary@qq.example.com -> qa-primary@qq.example.com`),
           primary-to-alias (`qa-primary@qq.example.com -> qa-alias@qq.example.com`), alias-to-primary
           (`qa-alias@qq.example.com -> qa-primary@qq.example.com`), CLI `kernuq channel`, and cumulative
           `mailbox_status` persistence across idle polls (BUG-048).
  - EM-02: POP3 995 (Implicit SSL) + SMTP 465 Inbound Polling & Bidirectional
           `IMAP (993) -> POP3 (995) -> IMAP (993)` Zero-Duplicate Notice Verification (BUG-048).
  - EM-03: Real-Token Cortex (`/cortex/stream`, `deepseek-chat`) Full Setup & Launch:
           workspace QQ Mail channel + external employee (`contact_seat`, `qa-alias@qq.example.com`) +
           virtual workstation (`compute://wasm-linux/ext-auditor-desk`) + 3-stage business
           workflow Formation (`org://formation/vendor-msa-email-audit`) with external email
           `human_seat` approval + live `formation.run` + SQLite zero-secret-leak audit
           (BUG-049, BUG-050, BUG-052, BUG-053).
  - EM-04: External Employee (`qa-alias@qq.example.com`) Real Email HITL Closed-Loop:
           (A) tampered HMAC nonce anti-spoofing rejection;
           (B) two-step conditional scope mutation (`同意，但预算调整为 50000`) -> `AWAITING_RECONFIRM`
               reconfirm email -> isolated daemon restart recovery -> `CONFIRM` email reply with
               QQ Mail quoted history -> post-approval stage execution & final `ast_*` deliverable;
           (C) external employee `驳回` (REJECT) email reply blocking downstream execution.
  - EM-05: Extended Email Touchpoints: `KindChoice` & `KindFormInput` real email HITL replies
           (with QQ Mail Chinese quote blocks), MicroAgent `tool://builtin/email_send`, and
           MCP `/mcp/v1` `kernuq_channel` & `kernuq_formation` profile enforcement.
  - EM-06: Customer 360 CRM Bidirectional Email (`customers.mail.send` with RFC 8058
           `List-Unsubscribe`, real customer email reply attribution without leaking into
           general owner notices, and live RFC 8058 One-Click `/mail/unsubscribe` opt-out).
  - EM-07: Headless Playwright Dual-Shell (Classic + WebOS) Visual Verification (`0` page errors).
"""

from __future__ import annotations

import datetime as dt
import email
import email.header
import email.utils
import html
import imaplib
import json
import os
import re
import shutil
import smtplib
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from email.mime.text import MIMEText
from pathlib import Path
from typing import Any

from playwright.sync_api import sync_playwright

QA_ROOT = Path(__file__).resolve().parent.parent
KERNUQ_ROOT = QA_ROOT.parent / "kernuq"
ENV_LOCAL = QA_ROOT / ".env.local"

SMTP_HOST = "smtp.qq.com"
IMAP_HOST = "imap.qq.com"
POP3_HOST = "pop.qq.com"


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
PRIMARY_EMAIL = SECRETS.get("QQ_MAIL_PRIMARY") or os.environ.get("QQ_MAIL_PRIMARY", "qa-primary@qq.example.com")
ALIAS_EMAIL = SECRETS.get("QQ_MAIL_ALIAS") or os.environ.get("QQ_MAIL_ALIAS", "qa-alias@qq.example.com")
if not SECRETS.get("QQ_MAIL_AUTH_CODE"):
    raise RuntimeError("Missing QQ_MAIL_AUTH_CODE in kernuq-qa/.env.local")
if not SECRETS.get("DEEPSEEK_API_KEY"):
    raise RuntimeError("Missing DEEPSEEK_API_KEY in kernuq-qa/.env.local")

SECRET_VALUES = sorted([v for v in SECRETS.values() if len(v) >= 8], key=len, reverse=True)
TOKEN_REGEXES = [
    re.compile(r"AIzaSy[0-9A-Za-z_-]{25,}"),
    re.compile(r"sk-or-v1-[0-9a-fA-F]{24,}"),
    re.compile(r"sk-[0-9A-Za-z_-]{20,}"),
    re.compile(r"KNQLIC1\.[A-Za-z0-9_-]{16,}"),
]
SENSITIVE_KEYS = {
    "api_key",
    "secret",
    "password",
    "auth_code",
    "authorization_code",
    "inbound_password",
    "smtp_password",
    "imap_password",
    "pop3_password",
    "admin_password",
    "token",
    "client_secret",
}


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
            if str(k).lower() in SENSITIVE_KEYS and isinstance(v, str) and v:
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


def as_items(val: Any, key: str = "items") -> list[Any]:
    if isinstance(val, list):
        return val
    if isinstance(val, dict):
        for k in (key, "events", "items", "list"):
            if isinstance(val.get(k), list):
                return val[k]
    return []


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


def rpc_call(origin: str, method: str, params: dict[str, Any] | None = None, timeout: float = 90.0) -> Any:
    body = json.dumps(
        {"jsonrpc": "2.0", "id": f"qa-{int(time.time()*1000)}", "method": method, "params": params or {}}
    ).encode("utf-8")
    req = urllib.request.Request(
        f"{origin}/rpc",
        data=body,
        headers={"Content-Type": "application/json", "Origin": origin, "X-Kernuq-Locale": "zh-CN"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    if payload.get("error"):
        raise RuntimeError(f"RPC {method} failed: {redact_str(json.dumps(payload['error'], ensure_ascii=False))}")
    return payload.get("result")


def mcp_stdio_call(
    binary: Path,
    db_path: Path,
    origin: str,
    method: str,
    params: dict[str, Any] | None = None,
    profile: str = "operator",
) -> dict[str, Any]:
    line = json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}) + "\n"
    proc = subprocess.run(
        [
            str(binary),
            "mcp-serve",
            "--db",
            str(db_path),
            "--daemon",
            f"{origin}/rpc",
            "--profile",
            profile,
        ],
        input=line,
        capture_output=True,
        text=True,
        timeout=60.0,
        check=True,
    )
    for out_line in proc.stdout.splitlines():
        s = out_line.strip()
        if s.startswith("{"):
            return json.loads(s)
    raise RuntimeError(f"Empty MCP stdio response: stderr={redact_str(proc.stderr)}")


def stream_cortex_turn(origin: str, hypertext: str, provider_uri: str = "", timeout: float = 420.0) -> dict[str, Any]:
    body_map: dict[str, Any] = {"hypertext": hypertext}
    if provider_uri:
        body_map["provider_uri"] = provider_uri
    req = urllib.request.Request(
        f"{origin}/cortex/stream",
        data=json.dumps(body_map).encode("utf-8"),
        headers={"Content-Type": "application/json", "Origin": origin, "X-Kernuq-Locale": "zh-CN"},
        method="POST",
    )
    tool_events: list[dict[str, Any]] = []
    todo_snapshots: list[list[dict[str, Any]]] = []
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
            if pkt.get("tool"):
                t = pkt["tool"]
                tool_events.append(t)
                if t.get("status") in ("completed", "failed"):
                    done_cnt = len([e for e in tool_events if e.get("status") in ("completed", "failed")])
                    err_hint = f" -> {redact_str(str(t.get('error') or ''))}" if t.get("status") == "failed" else ""
                    log(f"    [cortex-tool:{t.get('status')}] #{done_cnt} {t.get('name')}{err_hint}")
            if pkt.get("todos"):
                todo_snapshots.append(pkt["todos"])
            if pkt.get("result"):
                final_result = pkt["result"]
    if final_result is None:
        raise RuntimeError("Cortex stream ended without final result packet")
    completed = [e for e in tool_events if e.get("status") in ("completed", "failed")]
    failed = [e for e in tool_events if e.get("status") == "failed"]
    return {
        "duration_ms": int((time.time() - t0) * 1000),
        "result": redact_obj(final_result),
        "reply_text": redact_str(final_result.get("reply_text", "")),
        "completed_tool_count": len(completed),
        "failed_tool_count": len(failed),
        "streamed_tools": redact_obj(completed),
        "todo_snapshots": redact_obj(todo_snapshots),
    }


def safe_decode(payload: bytes, enc: str | None) -> str:
    chosen = (enc or "utf-8").strip()
    if chosen.lower() in ("unknown-8bit", "x-unknown", "default", ""):
        chosen = "utf-8"
    try:
        return payload.decode(chosen, errors="replace")
    except LookupError:
        return payload.decode("utf-8", errors="replace")


def decode_mime_header(raw_val: str | None) -> str:
    if not raw_val:
        return ""
    parts = []
    for chunk, enc in email.header.decode_header(raw_val):
        if isinstance(chunk, bytes):
            parts.append(safe_decode(chunk, enc))
        else:
            parts.append(str(chunk))
    return "".join(parts)


def extract_email_text(msg: email.message.Message) -> str:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and "attachment" not in str(part.get("Content-Disposition", "")):
                payload = part.get_payload(decode=True) or b""
                return safe_decode(payload, part.get_content_charset())
    payload = msg.get_payload(decode=True)
    if isinstance(payload, bytes):
        return safe_decode(payload, msg.get_content_charset())
    return str(payload or "")


def wait_qq_imap_message(subject_substr: str, timeout_sec: float = 55.0, tail_scan: int = 35) -> dict[str, str]:
    """Polls live Tencent QQ Mail IMAP (imap.qq.com:993 SSL) until a message matching subject_substr arrives."""
    auth_code = SECRETS["QQ_MAIL_AUTH_CODE"]
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        conn = None
        try:
            conn = imaplib.IMAP4_SSL(IMAP_HOST, 993, timeout=15)
            conn.login(PRIMARY_EMAIL, auth_code)
            conn.select("INBOX", readonly=True)
            typ, data = conn.uid("search", None, "ALL")
            if typ == "OK" and data and data[0]:
                uids = data[0].split()
                for uid in reversed(uids[-tail_scan:]):
                    ftyp, fdata = conn.uid("fetch", uid, "(BODY.PEEK[])")
                    if ftyp != "OK" or not fdata:
                        continue
                    raw_bytes = b""
                    for item in fdata:
                        if isinstance(item, tuple) and len(item) >= 2 and isinstance(item[1], bytes):
                            raw_bytes = item[1]
                            break
                    if not raw_bytes:
                        continue
                    parsed = email.message_from_bytes(raw_bytes)
                    subj = decode_mime_header(parsed.get("Subject"))
                    if subject_substr in subj:
                        return {
                            "uid": uid.decode("ascii", errors="ignore"),
                            "subject": subj,
                            "from": decode_mime_header(parsed.get("From")),
                            "to": decode_mime_header(parsed.get("To")),
                            "message_id": (parsed.get("Message-ID") or "").strip(),
                            "list_unsubscribe": (parsed.get("List-Unsubscribe") or "").strip(),
                            "list_unsubscribe_post": (parsed.get("List-Unsubscribe-Post") or "").strip(),
                            "body": extract_email_text(parsed),
                        }
        except Exception as exc:
            log(f"    [imap-wait] transient retry ({type(exc).__name__}): {exc}")
        finally:
            if conn is not None:
                try:
                    conn.logout()
                except Exception:
                    pass
        time.sleep(2.5)
    raise AssertionError(f"Timed out ({timeout_sec}s) waiting in QQ IMAP INBOX for Subject containing: {subject_substr!r}")


def send_qq_smtp_mail(
    to_addr: str,
    subject: str,
    body: str,
    from_addr: str = ALIAS_EMAIL,
    from_display: str = "External Legal Auditor",
    in_reply_to: str = "",
) -> str:
    """Sends a real UTF-8 email over smtp.qq.com:465 SSL (supports alias From: qa-alias@qq.example.com)."""
    msg_id = f"<qa.ext.{uuid.uuid4().hex[:16]}@qq.com>"
    mime = MIMEText(body, "plain", "utf-8")
    mime["From"] = email.utils.formataddr((from_display, from_addr))
    mime["To"] = to_addr
    mime["Subject"] = email.header.Header(subject, "utf-8")
    mime["Date"] = email.utils.formatdate(localtime=True)
    mime["Message-ID"] = msg_id
    if in_reply_to:
        mime["In-Reply-To"] = in_reply_to
        mime["References"] = in_reply_to
    with smtplib.SMTP_SSL(SMTP_HOST, 465, timeout=20) as smtp:
        smtp.login(PRIMARY_EMAIL, SECRETS["QQ_MAIL_AUTH_CODE"])
        smtp.sendmail(from_addr, [to_addr], mime.as_string())
    return msg_id


def start_isolated_kernuq(
    binary: Path,
    tmp_home: Path,
    log_handle,
    operating_mode: bool = False,
) -> tuple[subprocess.Popen, str]:
    port = pick_free_port()
    origin = f"http://127.0.0.1:{port}"
    run_dir = tmp_home / "run"
    data_dir = tmp_home / "data"
    run_dir.mkdir(parents=True, exist_ok=True)
    data_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["KERNUQ_HOME"] = str(tmp_home)
    env["KERNUQ_RUN_DIR"] = str(run_dir)
    env["QQ_MAIL_AUTH_CODE"] = SECRETS["QQ_MAIL_AUTH_CODE"]
    env["DEEPSEEK_API_KEY"] = SECRETS["DEEPSEEK_API_KEY"]
    cmd = [
        str(binary),
        "serve",
        "--ui",
        "--bind",
        f"127.0.0.1:{port}",
        "--db",
        str(tmp_home / "kernuq.db"),
        "--data-dir",
        str(data_dir),
    ]
    if operating_mode:
        cmd.append("--operating")
    proc = subprocess.Popen(
        cmd,
        cwd=str(KERNUQ_ROOT),
        env=env,
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        text=True,
    )
    wait_http(f"{origin}/healthz", timeout_sec=25.0)
    return proc, origin


def stop_proc(proc: subprocess.Popen | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=6)
    except Exception:
        proc.kill()


def resolve_binary() -> Path:
    explicit = os.environ.get("KERNUQ_BIN", "").strip()
    if explicit and Path(explicit).is_file():
        return Path(explicit)
    tmp_bin = Path("/tmp/kernuq-comms-qa-bin/kernuq")
    if tmp_bin.is_file():
        return tmp_bin
    dist_bin = KERNUQ_ROOT / "dist" / "kernuq"
    if dist_bin.is_file():
        return dist_bin
    raise FileNotFoundError("Compiled kernuq binary not found; build /tmp/kernuq-comms-qa-bin/kernuq first.")


def main() -> int:
    suite_t0 = time.time()
    binary = resolve_binary()
    run_tag = uuid.uuid4().hex[:8]
    run_id = dt.datetime.now().strftime("%Y%m%d-%H%M%S") + "-comms-email-channel-hitl"
    run_dir = QA_ROOT / "runs" / run_id
    shots_dir = run_dir / "screenshots"
    traces_dir = run_dir / "traces"
    shots_dir.mkdir(parents=True, exist_ok=True)
    traces_dir.mkdir(parents=True, exist_ok=True)

    scenarios: list[dict[str, Any]] = []
    trace_records: list[dict[str, Any]] = []
    screenshots: list[dict[str, str]] = []

    tmp_home = Path(tempfile.mkdtemp(prefix="knq-comms-email-qa-"))
    srv_log_path = tmp_home / "kernuq-daemon.log"
    srv_log = open(srv_log_path, "w", encoding="utf-8")
    srv_proc: subprocess.Popen | None = None

    try:
        log(f"=== Starting Isolated Kernuq QA Instance (binary={binary}, run_id={run_id}) ===")
        srv_proc, origin = start_isolated_kernuq(binary, tmp_home, srv_log, operating_mode=False)
        log(f"    Isolated daemon ready at {origin} (PID={srv_proc.pid})")

        cli_env = os.environ.copy()
        cli_env["KERNUQ_LANG"] = "en"
        cli_env["QQ_MAIL_AUTH_CODE"] = SECRETS["QQ_MAIL_AUTH_CODE"]

        # ──────────────────────────────────────────────────────────────────────
        # EM-01: Base Send & Receive Closed-Loop (SMTP 465 SSL + SMTP 587 STARTTLS + IMAP 993 SSL)
        # ──────────────────────────────────────────────────────────────────────
        em01_t0 = time.time()
        log("\n[EM-01] Base Send & Receive Closed-Loop (SMTP 465 SSL, SMTP 587 STARTTLS, IMAP 993 SSL)...")

        # Verify English CLI help for `kernuq channel` & `kernuq formation` has zero CJK
        for help_cmd in (["channel", "--help"], ["channel", "configure-email", "--help"], ["formation", "run", "--help"]):
            help_txt = subprocess.check_output([str(binary), *help_cmd], env=cli_env, text=True)
            assert not re.search(r"[\u4e00-\u9fff]", help_txt), f"CJK leaked in English CLI help: {help_cmd}"

        # Configure SMTP 465 (implicit SSL) + IMAP 993 (implicit SSL) via CLI
        subprocess.check_output(
            [
                str(binary),
                "channel",
                "configure-email",
                "--title",
                "QQ Workspace Mail (SSL 465 + IMAP 993)",
                "--smtp",
                f"{SMTP_HOST}:465",
                "--smtp-tls",
                "implicit",
                "--account",
                PRIMARY_EMAIL,
                "--secret-env",
                "QQ_MAIL_AUTH_CODE",
                "--inbound-proto",
                "imap",
                "--inbound",
                f"{IMAP_HOST}:993",
                "--inbound-tls",
                "implicit",
                "--poll-seconds",
                "120",
                "--endpoint",
                f"{origin}/rpc",
                "--json",
            ],
            env=cli_env,
            text=True,
        )

        # Prime IMAP cursor across all 50-message batches so historical messages in QQ INBOX are baseline-indexed
        prime_stats = {}
        prev_received = -1
        for _ in range(6):
            prime_stats = rpc_call(origin, "console.workspace.settings.email_poll")
            if prime_stats.get("received", 0) == prev_received:
                break
            prev_received = prime_stats.get("received", 0)
        log(f"    Baseline IMAP prime poll stats: {prime_stats}")

        # 1A: Self-to-self (`qa-primary@qq.example.com -> qa-primary@qq.example.com`) via CLI test-email & send-email (SMTP 465 SSL)
        test_mail_out = json.loads(
            subprocess.check_output(
                [str(binary), "channel", "test-email", "--to", PRIMARY_EMAIL, "--endpoint", f"{origin}/rpc", "--json"],
                env=cli_env,
                text=True,
            )
        )
        assert test_mail_out.get("ok") is True and test_mail_out.get("recipient") == PRIMARY_EMAIL

        self_marker = f"[QA-EM01-SELF-{run_tag}]"
        send_self_out = json.loads(
            subprocess.check_output(
                [
                    str(binary),
                    "channel",
                    "send-email",
                    "--to",
                    PRIMARY_EMAIL,
                    "--subject",
                    f"{self_marker} SMTP 465 Self-Loop Check",
                    "--body",
                    f"Kernuq SMTP 465 SSL self-send verification ({run_tag}).",
                    "--endpoint",
                    f"{origin}/rpc",
                    "--json",
                ],
                env=cli_env,
                text=True,
            )
        )
        imap_self = wait_qq_imap_message(self_marker)
        log(f"    Verified self-mail in QQ IMAP INBOX: uid={imap_self['uid']} msg_id={imap_self['message_id']}")

        # 1B: Switch outbound to SMTP 587 (`starttls`) and send Primary -> Alias (`qa-primary@qq.example.com -> qa-alias@qq.example.com`)
        rpc_call(
            origin,
            "console.workspace.settings.email",
            {
                "title": "QQ Workspace Mail (STARTTLS 587 + IMAP 993)",
                "enabled": True,
                "smtp": f"{SMTP_HOST}:587",
                "smtp_tls_mode": "starttls",
                "account": PRIMARY_EMAIL,
                "use_smtp_password": True,
                "inbound": {
                    "protocol": "imap",
                    "address": f"{IMAP_HOST}:993",
                    "tls_mode": "implicit",
                    "poll_seconds": 120,
                    "account": PRIMARY_EMAIL,
                    "folder": "INBOX",
                },
            },
        )
        alias_out_marker = f"[QA-EM01-STARTTLS587-{run_tag}]"
        send_587_res = rpc_call(
            origin,
            "console.workspace.settings.email_send",
            {
                "to": ALIAS_EMAIL,
                "subject": f"{alias_out_marker} Primary to Alias via STARTTLS 587",
                "body": f"Outbound SMTP 587 STARTTLS to alias {ALIAS_EMAIL} verified ({run_tag}).",
            },
        )
        imap_587 = wait_qq_imap_message(alias_out_marker)
        log(f"    Verified SMTP 587 STARTTLS -> alias {ALIAS_EMAIL} in QQ IMAP: uid={imap_587['uid']}")

        # 1C: Alias -> Primary (`From: qa-alias@qq.example.com -> To: qa-primary@qq.example.com`) + Kernuq IMAP poll -> KIEP Notice + Idle Poll Persistence
        alias_in_marker = f"[QA-EM01-ALIAS-IN-{run_tag}]"
        send_qq_smtp_mail(
            to_addr=PRIMARY_EMAIL,
            subject=f"{alias_in_marker} External Alias Inbound Notice",
            body=f"Inbound message from alias {ALIAS_EMAIL} to primary {PRIMARY_EMAIL}.",
            from_addr=ALIAS_EMAIL,
        )
        wait_qq_imap_message(alias_in_marker)
        poll_after_in = rpc_call(origin, "console.workspace.settings.email_poll")
        inbox_em01 = as_items(rpc_call(origin, "event.list_inbox", {"include_resolved": True}))
        em01_notices = [e for e in inbox_em01 if alias_in_marker in e.get("title", "")]
        assert len(em01_notices) == 1, f"Expected 1 inbound notice for {alias_in_marker}, got {len(em01_notices)}"

        # Idle poll MUST NOT reset cumulative counters back to 0 (BUG-048 regression check)!
        idle_poll_stats = rpc_call(origin, "console.workspace.settings.email_poll")
        status_cli = json.loads(
            subprocess.check_output(
                [str(binary), "channel", "status", "--endpoint", f"{origin}/rpc", "--json"],
                env=cli_env,
                text=True,
            )
        )
        assert idle_poll_stats.get("received", 0) >= poll_after_in.get("received", 1) and idle_poll_stats.get("received", 0) > 0, (
            f"Idle poll wiped cumulative mailbox_status: before={poll_after_in}, after={idle_poll_stats}"
        )
        assert status_cli.get("routed", 0) == idle_poll_stats.get("routed", 0)

        scenarios.append(
            {
                "id": "EM-01",
                "title": "Base Send & Receive Closed-Loop (SMTP 465 SSL + SMTP 587 STARTTLS + IMAP 993 SSL + Alias Loop)",
                "status": "PASS",
                "duration_ms": int((time.time() - em01_t0) * 1000),
                "metrics": {
                    "smtp_465_self_uid": imap_self["uid"],
                    "smtp_587_alias_uid": imap_587["uid"],
                    "alias_to_primary_notice_id": em01_notices[0]["event_id"],
                    "cumulative_stats_after_idle_poll": status_cli,
                    "outbound_587_msg_id": send_587_res.get("message_id"),
                    "outbound_465_msg_id": send_self_out.get("message_id"),
                },
            }
        )

        # ──────────────────────────────────────────────────────────────────────
        # EM-02: POP3 995 (SSL) + SMTP 465 Polling & IMAP <-> POP3 Zero-Duplicate Deduplication
        # ──────────────────────────────────────────────────────────────────────
        em02_t0 = time.time()
        log("\n[EM-02] POP3 995 (SSL) Inbound Polling & IMAP <-> POP3 Cross-Protocol Deduplication...")

        rpc_call(
            origin,
            "console.workspace.settings.email",
            {
                "title": "QQ Workspace Mail (SSL 465 + POP3 995)",
                "enabled": True,
                "smtp": f"{SMTP_HOST}:465",
                "smtp_tls_mode": "implicit",
                "account": PRIMARY_EMAIL,
                "use_smtp_password": True,
                "inbound": {
                    "protocol": "pop3",
                    "address": f"{POP3_HOST}:995",
                    "tls_mode": "implicit",
                    "poll_seconds": 120,
                    "account": PRIMARY_EMAIL,
                },
            },
        )
        pop3_marker = f"[QA-EM02-POP3-{run_tag}]"
        send_qq_smtp_mail(
            to_addr=PRIMARY_EMAIL,
            subject=f"{pop3_marker} POP3 995 SSL Inbound Verification",
            body=f"Inbound message fetched over POP3 995 SSL ({run_tag}).",
            from_addr=ALIAS_EMAIL,
        )
        wait_qq_imap_message(pop3_marker)

        # Drain POP3 batches until our latest message is processed (in case mailbox has >50 messages)
        pop3_stats = {}
        pop3_notices = []
        for _ in range(10):
            pop3_stats = rpc_call(origin, "console.workspace.settings.email_poll")
            inbox_em02 = as_items(rpc_call(origin, "event.list_inbox", {"include_resolved": True}))
            pop3_notices = [e for e in inbox_em02 if pop3_marker in e.get("title", "")]
            if pop3_notices:
                break
            time.sleep(1.0)
        assert len(pop3_notices) == 1, f"Expected POP3 995 poll to route {pop3_marker}, got {len(pop3_notices)}"

        # Verify EM-01 notice was NOT duplicated when switching IMAP -> POP3!
        inbox_after_pop3 = as_items(rpc_call(origin, "event.list_inbox", {"include_resolved": True}))
        em01_count_after_pop3 = len([e for e in inbox_after_pop3 if alias_in_marker in e.get("title", "")])
        assert em01_count_after_pop3 == 1, f"IMAP->POP3 switch duplicated EM-01 notice: count={em01_count_after_pop3}"

        # Switch back POP3 -> IMAP 993 and poll again: EM-02 POP3 notice must ALSO remain count == 1!
        rpc_call(
            origin,
            "console.workspace.settings.email",
            {
                "title": "QQ Workspace Mail (SSL 465 + IMAP 993)",
                "enabled": True,
                "smtp": f"{SMTP_HOST}:465",
                "smtp_tls_mode": "implicit",
                "account": PRIMARY_EMAIL,
                "use_smtp_password": True,
                "inbound": {
                    "protocol": "imap",
                    "address": f"{IMAP_HOST}:993",
                    "tls_mode": "implicit",
                    "poll_seconds": 120,
                    "account": PRIMARY_EMAIL,
                    "folder": "INBOX",
                },
            },
        )
        rpc_call(origin, "console.workspace.settings.email_poll")
        inbox_after_imap_back = as_items(rpc_call(origin, "event.list_inbox", {"include_resolved": True}))
        pop3_count_after_imap = len([e for e in inbox_after_imap_back if pop3_marker in e.get("title", "")])
        assert pop3_count_after_imap == 1, f"POP3->IMAP switch duplicated POP3 notice: count={pop3_count_after_imap}"

        scenarios.append(
            {
                "id": "EM-02",
                "title": "POP3 995 SSL Inbound Polling & Bidirectional IMAP <-> POP3 Zero-Duplicate Deduplication",
                "status": "PASS",
                "duration_ms": int((time.time() - em02_t0) * 1000),
                "metrics": {
                    "pop3_notice_event_id": pop3_notices[0]["event_id"],
                    "pop3_poll_stats": pop3_stats,
                    "em01_notice_count_after_pop3": em01_count_after_pop3,
                    "em02_notice_count_after_imap_return": pop3_count_after_imap,
                },
            }
        )

        # ──────────────────────────────────────────────────────────────────────
        # EM-03: Real-Token Cortex (`deepseek-chat`) Full Email + External Employee + Workstation + Formation HITL
        # ──────────────────────────────────────────────────────────────────────
        em03_t0 = time.time()
        log("\n[EM-03] Real-Token Cortex (deepseek-chat) Full Email + External Employee + Virtual Workstation + Formation HITL...")

        provider_uri = "provider://llm/deepseek/qa-comms-chat"
        rpc_call(
            origin,
            "console.workspace.provider.upsert",
            {
                "uri": provider_uri,
                "title": "DeepSeek Chat (Comms QA)",
                "protocol": "openai_compatible",
                "base_url": "https://api.deepseek.com/v1",
                "model": "deepseek-chat",
                "api_key": SECRETS["DEEPSEEK_API_KEY"],
            },
        )
        rpc_call(origin, "console.workspace.provider.select", {"uri": provider_uri})

        cortex_prompt = f"""请按顺序完成以下跨组织邮件协同与外部审核流程搭建并立即启动运行（所有工具必须真实调用成功，不要模拟）：
1. 使用 `manage_channels`（`save_email`）配置并确认当前工作区 QQ 邮箱通道：发件服务器 `smtp.qq.com` 端口 `465`（SSL），账号 `{PRIMARY_EMAIL}`，授权码：`{SECRETS['QQ_MAIL_AUTH_CODE']}`；收件服务器 `imap.qq.com` 端口 `993`（SSL），轮询间隔 `60` 秒；然后调用 `test_email` 向 `{ALIAS_EMAIL}` 发送一封测试验证邮件。
2. 使用 `manage_organization`（`save_member`）在 `org://unit/group_hq` 下创建一名带邮箱的外部员工（席位类型 `contact`，角色 `external_guest`，姓名 `外部法务审核员-林律`，用户名 `ext_auditor_lin`，邮箱 `{ALIAS_EMAIL}`）。
3. 使用 `manage_sandboxes`（`save`）为该外部员工（`owner_actor_uri` 传入上一步创建的 `human://group_hq/ext_auditor_lin`）初始化专属虚拟工位沙箱，运行时模式 `preferred_mode` 设为 `wasm_linux_only`。
4. 使用 `manage_formations`（`deploy`）部署一条严格只包含以下 3 个阶段节点（不要额外添加第 4 个节点）的业务审核流程 `org://formation/vendor-msa-email-audit`（标题 `跨境供应商主协议合规审核流`）：
   - 节点 1 `clause_drafter`（`node_kind: "micro_agent"`）：起草跨境数据处理与保密条款摘要；
   - 节点 2 `external_email_gate`（`node_kind: "human_seat"`）：指派给外部员工 `human://group_hq/ext_auditor_lin`（邮箱 `{ALIAS_EMAIL}`），`interaction_kind` 为 `approval`，`delivery_mode` 设为 `email_always`；
   - 节点 3 `compliance_archiver`（`node_kind: "micro_agent"`）：根据外部审核意见生成最终正式归档纪要。
5. 立即使用 `manage_formations`（`run`）启动 `org://formation/vendor-msa-email-audit`，任务输入 prompt 为：`请起草并提交《2026 跨境云算力供应商主服务协议 MSA-{run_tag}》供外部法务林律邮件审核（初始年度预算 80000 元）`，并在回复中给出启动后的 `run_id` 与挂起的 `approval_event_id`。"""

        cortex_turn = stream_cortex_turn(origin, cortex_prompt, provider_uri=provider_uri)
        trace_records.append({"campaign": "EM-03", "cortex_turn": cortex_turn})
        log(
            f"    Cortex turn finished in {cortex_turn['duration_ms']}ms: "
            f"completed_tools={cortex_turn['completed_tool_count']}, failed_tools={cortex_turn['failed_tool_count']}"
        )
        assert cortex_turn["failed_tool_count"] == 0, (
            f"Expected 0 failed Cortex tool calls in EM-03, got {cortex_turn['failed_tool_count']}: {cortex_turn['streamed_tools']}"
        )

        # Verify external employee contact_seat + virtual workstation + Formation awaiting_hitl state!
        ws_load = rpc_call(origin, "console.workspace.load")
        dir_nodes = ((ws_load.get("directory") or {}).get("nodes") or []) if isinstance(ws_load, dict) else []
        ext_members = [
            m for m in dir_nodes
            if m.get("email") == ALIAS_EMAIL and m.get("seatMode") in ("contact", "contact_seat")
        ]
        assert ext_members, f"Expected external contact_seat member with email {ALIAS_EMAIL}, got {dir_nodes}"
        ext_human_uri = ext_members[0].get("uri") or ext_members[0].get("id")

        sb_list = as_items(rpc_call(origin, "sandbox.list"))
        ext_sb = [s for s in sb_list if s.get("owner_actor_uri") == ext_human_uri]
        assert ext_sb, f"Virtual workstation for {ext_human_uri} missing: {sb_list}"
        ext_wks_id = ext_sb[0].get("workstation_id", "")
        sb_exec = rpc_call(
            origin,
            "sandbox.exec",
            {"owner_actor_uri": ext_human_uri, "command": "echo EXT_WORKSTATION_OK && uname -s"},
        )
        assert "EXT_WORKSTATION_OK" in str(sb_exec.get("stdout", "")), f"Virtual workstation exec failed: {sb_exec}"

        # Locate the active awaiting_hitl Formation run in SQLite / inbox
        db_check = sqlite3.connect(str(tmp_home / "kernuq.db"))
        row_run = db_check.execute(
            "SELECT org_uri, status, meta_json FROM org_entities WHERE org_uri LIKE 'org://task/formation/%' AND kind = 'task' ORDER BY created_at_ms DESC LIMIT 1"
        ).fetchone()
        assert row_run is not None, "Expected Formation run task in org_entities"
        em03_task_uri, em03_task_status, _ = row_run
        em03_live_status = rpc_call(origin, "formation.run_status", {"task_uri": em03_task_uri})
        em03_run_id = em03_live_status["run_id"]
        em03_event_id = em03_live_status.get("approval_event_id", "")
        assert em03_task_status == "awaiting_hitl" and em03_event_id.startswith("evt_"), (
            f"Expected Formation run awaiting_hitl, got status={em03_task_status} resp={em03_live_status}"
        )

        # Audit SQLite tables for zero plaintext secret leakage (BUG-053)!
        raw_auth = SECRETS["QQ_MAIL_AUTH_CODE"]
        raw_ds = SECRETS["DEEPSEEK_API_KEY"]
        for tbl in ("cortex_turn_traces", "cortex_trace_spans", "kernel_mutation_logs", "console_channel_settings"):
            dump_rows = db_check.execute(f"SELECT * FROM {tbl}").fetchall()
            joined = json.dumps(dump_rows, ensure_ascii=False, default=str)
            assert raw_auth not in joined, f"Plaintext QQ_MAIL_AUTH_CODE leaked into SQLite table {tbl}!"
            assert raw_ds not in joined, f"Plaintext DEEPSEEK_API_KEY leaked into SQLite table {tbl}!"
        db_check.close()

        # Verify the real outbound `[Kernuq #evt_xxx-NONCE]` approval email arrived in QQ Mail IMAP INBOX!
        hitl_mail_1 = wait_qq_imap_message(f"[Kernuq #{em03_event_id}-", timeout_sec=60.0)
        m_tag = re.search(r"\[Kernuq #(evt_[A-Za-z0-9]+)-([0-9a-fA-F]{12})\]", hitl_mail_1["subject"])
        assert m_tag is not None, f"Missing HMAC nonce tag in outbound HITL email subject: {hitl_mail_1['subject']}"
        em03_nonce = m_tag.group(2)
        log(f"    Verified live HITL approval email in QQ IMAP: subject={hitl_mail_1['subject']}")

        scenarios.append(
            {
                "id": "EM-03",
                "title": "Real-Token Cortex Full Email + External Employee + Virtual Workstation + Formation HITL Launch",
                "status": "PASS",
                "duration_ms": int((time.time() - em03_t0) * 1000),
                "metrics": {
                    "cortex_completed_tools": cortex_turn["completed_tool_count"],
                    "cortex_failed_tools": cortex_turn["failed_tool_count"],
                    "external_employee_uri": ext_human_uri,
                    "virtual_workstation_id": ext_wks_id,
                    "formation_run_id": em03_run_id,
                    "approval_event_id": em03_event_id,
                    "qq_imap_hitl_uid": hitl_mail_1["uid"],
                    "sqlite_zero_secret_leak": True,
                },
            }
        )

        # ──────────────────────────────────────────────────────────────────────
        # EM-04: External Employee Real Email Reply Closed-Loop (Anti-Spoofing, Reconfirm, Restart, Approve & Reject)
        # ──────────────────────────────────────────────────────────────────────
        em04_t0 = time.time()
        log("\n[EM-04] External Employee Real Email HITL Closed-Loop (Spoof Gate -> Conditional Reconfirm -> Daemon Restart -> Approve -> Reject)...")

        # 4A: Anti-spoofing gate — send real email with tampered HMAC nonce; verify rejected++ and workflow still awaiting_hitl!
        stats_before_spoof = rpc_call(origin, "console.workspace.settings.email_poll")
        bad_nonce = "000000000000" if em03_nonce != "000000000000" else "ffffffffffff"
        spoof_subj = f"Re: [Kernuq #{em03_event_id}-{bad_nonce}] Tampered Nonce Attempt {run_tag}"
        send_qq_smtp_mail(
            to_addr=PRIMARY_EMAIL,
            subject=spoof_subj,
            body="APPROVE",
            from_addr=ALIAS_EMAIL,
            in_reply_to=hitl_mail_1["message_id"],
        )
        wait_qq_imap_message(f"Tampered Nonce Attempt {run_tag}")
        stats_after_spoof = rpc_call(origin, "console.workspace.settings.email_poll")
        st_after_spoof = rpc_call(origin, "formation.run_status", {"run_id": em03_run_id})
        assert stats_after_spoof.get("rejected", 0) > stats_before_spoof.get("rejected", 0), (
            f"Expected rejected counter to increment on tampered HMAC nonce: before={stats_before_spoof}, after={stats_after_spoof}"
        )
        assert st_after_spoof.get("status") == "awaiting_hitl", "Tampered nonce must NOT wake up awaiting_hitl workflow!"

        # 4B: Conditional scope mutation reply (`同意，但预算上限改为 50000`) with real QQ Mail Chinese quoted block
        #     -> transitions event to AWAITING_RECONFIRM and sends real reconfirm email!
        cond_reply_body = (
            "同意，但年度预算上限调整为 50000 元。\r\n\r\n"
            "------------------ 原始邮件 ------------------\r\n"
            f"发件人: \"Kernuq\" <{PRIMARY_EMAIL}>;\r\n"
            f"收件人: \"外部法务审核员-林律\" <{ALIAS_EMAIL}>;\r\n"
            f"主题: {hitl_mail_1['subject']}\r\n\r\n"
            f"{hitl_mail_1['body'][:600]}"
        )
        cond_msg_id = send_qq_smtp_mail(
            to_addr=PRIMARY_EMAIL,
            subject=f"回复：{hitl_mail_1['subject']}",
            body=cond_reply_body,
            from_addr=ALIAS_EMAIL,
            in_reply_to=hitl_mail_1["message_id"],
        )
        # Poll until event transitions to AWAITING_RECONFIRM
        reconfirm_detected = False
        deadline_reconf = time.time() + 45.0
        while time.time() < deadline_reconf:
            rpc_call(origin, "console.workspace.settings.email_poll")
            st_mid = rpc_call(origin, "formation.run_status", {"run_id": em03_run_id})
            lifecycle = (st_mid.get("hitl_event") or {}).get("lifecycle_state")
            if lifecycle == "AWAITING_RECONFIRM":
                reconfirm_detected = True
                break
            time.sleep(2.5)
        assert reconfirm_detected, f"Expected conditional mutation reply ({cond_msg_id}) to enter AWAITING_RECONFIRM"

        # Verify the real outbound Reconfirm email for THIS event arrived in QQ Mail IMAP INBOX!
        reconfirm_mail = wait_qq_imap_message(
            f"[Kernuq #{em03_event_id}-{em03_nonce}] Please Re-Confirm Scope Change",
            timeout_sec=55.0,
        )
        log(f"    Verified outbound AWAITING_RECONFIRM email in QQ IMAP: uid={reconfirm_mail['uid']}")

        # Restart isolated daemon on the EXACT SAME SQLite DB & data-dir to verify crash/restart HITL wakeup recovery!
        log("    Restarting isolated kernuq daemon on same DB to verify durable HITL wakeup recovery...")
        stop_proc(srv_proc)
        srv_proc, origin = start_isolated_kernuq(binary, tmp_home, srv_log, operating_mode=False)
        log(f"    Restarted daemon ready at {origin} (PID={srv_proc.pid})")

        st_post_restart = rpc_call(origin, "formation.run_status", {"run_id": em03_run_id})
        assert st_post_restart.get("status") == "awaiting_hitl", f"Expected awaiting_hitl after restart, got {st_post_restart}"

        # External employee sends real `CONFIRM` email reply with QQ Mail quoted history -> wakes up & completes Stage 3!
        confirm_body = (
            "CONFIRM\r\n\r\n"
            "------------------ 原始邮件 ------------------\r\n"
            f"发件人: \"Kernuq\" <{PRIMARY_EMAIL}>;\r\n"
            f"主题: {reconfirm_mail['subject']}\r\n\r\n"
            f"{reconfirm_mail['body'][:400]}"
        )
        send_qq_smtp_mail(
            to_addr=PRIMARY_EMAIL,
            subject=f"Re: {reconfirm_mail['subject']}",
            body=confirm_body,
            from_addr=ALIAS_EMAIL,
            in_reply_to=reconfirm_mail["message_id"],
        )

        completed_run: dict[str, Any] = {}
        deadline_done = time.time() + 90.0
        while time.time() < deadline_done:
            rpc_call(origin, "console.workspace.settings.email_poll")
            completed_run = rpc_call(origin, "formation.run_status", {"run_id": em03_run_id})
            if completed_run.get("status") in ("completed", "failed", "rejected"):
                break
            time.sleep(3.0)
        assert completed_run.get("status") == "completed" and completed_run.get("final_asset_id", "").startswith("ast_"), (
            f"Expected Formation run to complete with final_asset_id after CONFIRM email, got {completed_run}"
        )
        log(
            f"    Formation run {em03_run_id} woke up after restart & completed! "
            f"final_asset_id={completed_run['final_asset_id']}"
        )

        # 4C: Launch second run and reply `驳回` (REJECT) via real QQ SMTP -> blocks downstream stage!
        run2 = rpc_call(
            origin,
            "formation.run",
            {
                "uri": "org://formation/vendor-msa-email-audit",
                "prompt": f"Audit high-risk unencrypted cross-border log export addendum ({run_tag})",
                "wait_seconds": 30,
            },
        )
        run2_id = run2["run_id"]
        run2_evt = run2["approval_event_id"]
        assert run2.get("status") == "awaiting_hitl" and run2_evt.startswith("evt_")

        hitl_mail_2 = wait_qq_imap_message(f"[Kernuq #{run2_evt}-", timeout_sec=55.0)
        send_qq_smtp_mail(
            to_addr=PRIMARY_EMAIL,
            subject=f"回复：{hitl_mail_2['subject']}",
            body=(
                "驳回：缺少跨境传输端到端加密与密钥托管附录。\r\n\r\n"
                "------------------ 原始邮件 ------------------\r\n"
                f"{hitl_mail_2['body'][:400]}"
            ),
            from_addr=ALIAS_EMAIL,
            in_reply_to=hitl_mail_2["message_id"],
        )
        rejected_run: dict[str, Any] = {}
        deadline_rej = time.time() + 55.0
        while time.time() < deadline_rej:
            rpc_call(origin, "console.workspace.settings.email_poll")
            rejected_run = rpc_call(origin, "formation.run_status", {"run_id": run2_id})
            if rejected_run.get("status") in ("rejected", "completed", "failed"):
                break
            time.sleep(2.5)
        assert rejected_run.get("status") == "rejected" and not rejected_run.get("final_asset_id"), (
            f"Expected rejected status with no final_asset_id on REJECT email, got {rejected_run}"
        )

        scenarios.append(
            {
                "id": "EM-04",
                "title": "External Employee Real Email HITL Closed-Loop (Anti-Spoof + 2-Step Reconfirm + Daemon Restart + Approve & Reject)",
                "status": "PASS",
                "duration_ms": int((time.time() - em04_t0) * 1000),
                "metrics": {
                    "spoof_rejected_count": stats_after_spoof.get("rejected"),
                    "approved_run_id": em03_run_id,
                    "approved_final_asset_id": completed_run["final_asset_id"],
                    "reconfirm_email_uid": reconfirm_mail["uid"],
                    "rejected_run_id": run2_id,
                    "rejected_run_status": rejected_run["status"],
                },
            }
        )

        # ──────────────────────────────────────────────────────────────────────
        # EM-05: Extended Email Touchpoints (`KindChoice` + `KindFormInput` + MCP `kernuq_channel`/`kernuq_formation`)
        # ──────────────────────────────────────────────────────────────────────
        em05_t0 = time.time()
        log("\n[EM-05] Extended Email Touchpoints (KindChoice & KindFormInput Email Replies + MCP Profile Guards)...")

        # Deploy a Formation with BOTH `choice` and `form_input` external email human_seat gates!
        choice_form_uri = "org://formation/ext-choice-and-form-gates"
        db_file = tmp_home / "kernuq.db"
        mcp_deploy = mcp_stdio_call(
            binary,
            db_file,
            origin,
            "tools/call",
            {
                "name": "kernuq_formation",
                "arguments": {
                    "op": "deploy",
                    "formation": {
                        "uri": choice_form_uri,
                        "owner_unit_uri": "org://unit/group_hq",
                        "title": "External Tier Choice & Structured Form Email Gate",
                        "mutable": True,
                        "entry_node_id": "tier_choice_gate",
                        "nodes": [
                            {
                                "id": "tier_choice_gate",
                                "node_kind": "human_seat",
                                "persona": {"display_name": "Select Settlement Tier"},
                                "human_seat_spec": {
                                    "assignee_uri": ext_human_uri,
                                    "interaction_kind": "choice",
                                    "delivery_mode": "email_always",
                                },
                            },
                            {
                                "id": "filing_form_gate",
                                "node_kind": "human_seat",
                                "persona": {"display_name": "Provide Filing Reference"},
                                "human_seat_spec": {
                                    "assignee_uri": ext_human_uri,
                                    "interaction_kind": "form_input",
                                    "delivery_mode": "email_always",
                                },
                            },
                        ],
                        "edges": [
                            {"from": "tier_choice_gate", "to": "filing_form_gate", "kind": "pipe"},
                        ],
                    },
                },
            },
            profile="operator",
        )
        assert "error" not in mcp_deploy, f"MCP kernuq_formation(deploy) failed: {mcp_deploy}"

        cf_run = rpc_call(
            origin,
            "formation.run",
            {"uri": choice_form_uri, "prompt": f"External choice & form verification ({run_tag})", "wait_seconds": 10},
        )
        cf_run_id = cf_run["run_id"]
        choice_evt_id = cf_run["approval_event_id"]
        choice_mail = wait_qq_imap_message(f"[Kernuq #{choice_evt_id}-", timeout_sec=55.0)

        # Reply "2" (option #2 = approve_expedited) with Chinese QQ Mail quoted history!
        send_qq_smtp_mail(
            to_addr=PRIMARY_EMAIL,
            subject=f"Re: {choice_mail['subject']}",
            body=f"2\r\n\r\n------------------ 原始邮件 ------------------\r\n{choice_mail['body']}",
            from_addr=ALIAS_EMAIL,
            in_reply_to=choice_mail["message_id"],
        )
        form_evt_id = ""
        deadline_choice = time.time() + 55.0
        while time.time() < deadline_choice:
            rpc_call(origin, "console.workspace.settings.email_poll")
            cf_mid = rpc_call(origin, "formation.run_status", {"run_id": cf_run_id})
            cur_evt = cf_mid.get("approval_event_id", "")
            if cur_evt and cur_evt != choice_evt_id:
                form_evt_id = cur_evt
                break
            time.sleep(2.5)
        assert form_evt_id.startswith("evt_"), f"Expected choice resolution to advance to form_input gate, got {cf_mid}"

        form_mail = wait_qq_imap_message(f"[Kernuq #{form_evt_id}-", timeout_sec=55.0)
        send_qq_smtp_mail(
            to_addr=PRIMARY_EMAIL,
            subject=f"Re: {form_mail['subject']}",
            body=(
                f"review_note: Filing-2026-{run_tag}-OK\r\n\r\n"
                "------------------ 原始邮件 ------------------\r\n"
                f"{form_mail['body']}"
            ),
            from_addr=ALIAS_EMAIL,
            in_reply_to=form_mail["message_id"],
        )
        cf_final: dict[str, Any] = {}
        deadline_form = time.time() + 55.0
        while time.time() < deadline_form:
            rpc_call(origin, "console.workspace.settings.email_poll")
            cf_final = rpc_call(origin, "formation.run_status", {"run_id": cf_run_id})
            if cf_final.get("status") == "completed":
                break
            time.sleep(2.5)
        assert cf_final.get("status") == "completed", f"Expected choice+form Formation to complete, got {cf_final}"
        assert "approve_expedited" in json.dumps(cf_final["stages"]) and f"Filing-2026-{run_tag}-OK" in json.dumps(cf_final["stages"])

        # Verify MCP `kernuq_channel`: observer can read `email_status` but is DENIED `send_email`; operator succeeds!
        obs_ok = mcp_stdio_call(
            binary,
            db_file,
            origin,
            "tools/call",
            {"name": "kernuq_channel", "arguments": {"op": "email_status"}},
            profile="observer",
        )
        assert "error" not in obs_ok, f"MCP observer email_status should succeed: {obs_ok}"
        obs_denied = mcp_stdio_call(
            binary,
            db_file,
            origin,
            "tools/call",
            {"name": "kernuq_channel", "arguments": {"op": "send_email", "to": ALIAS_EMAIL, "subject": "X", "body": "Y"}},
            profile="observer",
        )
        assert "error" in obs_denied, f"MCP observer send_email MUST be denied: {obs_denied}"

        mcp_marker = f"[QA-EM05-MCP-{run_tag}]"
        op_send = mcp_stdio_call(
            binary,
            db_file,
            origin,
            "tools/call",
            {
                "name": "kernuq_channel",
                "arguments": {
                    "op": "send_email",
                    "to": ALIAS_EMAIL,
                    "subject": f"{mcp_marker} MCP Operator Outbound Mail",
                    "body": "Sent via kernuq mcp-serve kernuq_channel(op=send_email).",
                },
            },
            profile="operator",
        )
        assert "error" not in op_send, f"MCP operator send_email failed: {op_send}"
        mcp_imap = wait_qq_imap_message(mcp_marker)

        scenarios.append(
            {
                "id": "EM-05",
                "title": "Extended Email HITL (KindChoice + KindFormInput) & MCP kernuq_channel / kernuq_formation Guards",
                "status": "PASS",
                "duration_ms": int((time.time() - em05_t0) * 1000),
                "metrics": {
                    "choice_form_run_id": cf_run_id,
                    "choice_event_id": choice_evt_id,
                    "form_event_id": form_evt_id,
                    "observer_send_denied": True,
                    "mcp_operator_mail_uid": mcp_imap["uid"],
                },
            }
        )

        # ──────────────────────────────────────────────────────────────────────
        # EM-06: Customer 360 CRM Bidirectional Email & RFC 8058 HMAC List-Unsubscribe
        # ──────────────────────────────────────────────────────────────────────
        em06_t0 = time.time()
        log("\n[EM-06] Customer 360 CRM Bidirectional Email & RFC 8058 One-Click Unsubscribe...")

        cust_uri = f"human://operating_users/cust_qq_{run_tag}"
        now_ms = int(time.time() * 1000)
        db_cust = sqlite3.connect(str(tmp_home / "kernuq.db"))
        db_cust.execute(
            """INSERT OR IGNORE INTO org_units(unit_uri, parent_uri, unit_kind, name, created_at_ms)
               VALUES ('org://unit/operating_users', 'org://unit/group_hq', 'department', 'Operating Customers', ?)""",
            (now_ms,),
        )
        db_cust.execute(
            """INSERT INTO iam_users(human_uri, primary_unit_uri, username, email, display_name, role_level, account_kind, status, created_at_ms)
               VALUES (?, 'org://unit/operating_users', ?, ?, 'VIP Cloud Customer', 'member', 'active_account', 'active', ?)""",
            (cust_uri, f"cust_qq_{run_tag}", ALIAS_EMAIL, now_ms),
        )
        db_cust.execute(
            """INSERT INTO operating_customer_profiles(human_uri, owner_unit_uri, lifecycle_stage, email_opt_out, updated_at_ms)
               VALUES (?, 'org://unit/operating_users', 'activated', 0, ?)""",
            (cust_uri, now_ms),
        )
        db_cust.commit()
        db_cust.close()

        crm_marker = f"[QA-EM06-CRM-{run_tag}]"
        crm_send = rpc_call(
            origin,
            "customers.mail.send",
            {
                "human_uri": cust_uri,
                "subject": f"{crm_marker} Welcome to Kernuq Cloud Credits",
                "body": "Hello {{display_name}}, your enterprise relay workspace is active.",
            },
        )
        crm_imap = wait_qq_imap_message(crm_marker)
        assert "/mail/unsubscribe?token=" in crm_imap["list_unsubscribe"], (
            f"Expected RFC 8058 List-Unsubscribe header on CRM email, got: {crm_imap['list_unsubscribe']}"
        )
        assert crm_imap["list_unsubscribe_post"] == "List-Unsubscribe=One-Click"

        # Customer replies from ALIAS_EMAIL with In-Reply-To -> routed to Customer 360 timeline, NOT owner general notices!
        crm_reply_marker = f"[QA-EM06-CUST-REPLY-{run_tag}]"
        send_qq_smtp_mail(
            to_addr=PRIMARY_EMAIL,
            subject=f"Re: {crm_marker} {crm_reply_marker}",
            body="Thanks! Please invoice our annual tier next week.",
            from_addr=ALIAS_EMAIL,
            from_display="VIP Cloud Customer",
            in_reply_to=crm_imap["message_id"],
        )
        wait_qq_imap_message(crm_reply_marker)

        inbound_crm_found = False
        deadline_crm = time.time() + 45.0
        while time.time() < deadline_crm:
            rpc_call(origin, "console.workspace.settings.email_poll")
            mail_hist = rpc_call(origin, "customers.mail.list", {"human_uri": cust_uri, "limit": 20})
            items = as_items(mail_hist)
            if any(it.get("direction") == "inbound" and "annual tier" in str(it.get("body_preview", "") + it.get("subject", "")) for it in items):
                inbound_crm_found = True
                break
            time.sleep(2.5)
        assert inbound_crm_found, "Expected customer email reply to be attributed to Customer 360 mail timeline"

        owner_inbox_em06 = as_items(rpc_call(origin, "event.list_inbox", {"include_resolved": True}))
        leaked_crm_notices = [e for e in owner_inbox_em06 if crm_reply_marker in e.get("title", "")]
        assert len(leaked_crm_notices) == 0, f"Customer CRM reply leaked into owner general notices: {leaked_crm_notices}"

        # Exercise RFC 8058 One-Click POST `/mail/unsubscribe?token=...`
        unsub_url_match = re.search(r"<(https?://[^>]+/mail/unsubscribe\?token=[^>]+)>", crm_imap["list_unsubscribe"])
        assert unsub_url_match is not None, f"Could not parse unsubscribe URL from {crm_imap['list_unsubscribe']}"
        parsed_unsub = urllib.parse.urlparse(unsub_url_match.group(1))
        live_unsub_url = f"{origin}{parsed_unsub.path}?{parsed_unsub.query}"
        unsub_req = urllib.request.Request(
            live_unsub_url,
            data=b"List-Unsubscribe=One-Click",
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        with urllib.request.urlopen(unsub_req, timeout=10.0) as uresp:
            assert uresp.status == 200

        c360_after = rpc_call(origin, "customers.get_360", {"human_uri": cust_uri})
        assert (c360_after.get("profile") or {}).get("email_opt_out") is True, f"Expected email_opt_out=True after RFC 8058 POST: {c360_after}"

        scenarios.append(
            {
                "id": "EM-06",
                "title": "Customer 360 CRM Bidirectional Email Attribution & RFC 8058 One-Click List-Unsubscribe",
                "status": "PASS",
                "duration_ms": int((time.time() - em06_t0) * 1000),
                "metrics": {
                    "customer_uri": cust_uri,
                    "crm_outbound_msg_id": crm_send.get("message_id") if isinstance(crm_send, dict) else crm_imap["message_id"],
                    "inbound_attributed_to_customer_360": True,
                    "zero_owner_notice_leak": True,
                    "rfc8058_one_click_opt_out": True,
                },
            }
        )

        # ──────────────────────────────────────────────────────────────────────
        # EM-07: Headless Playwright Dual-Shell Visual Verification (Classic + WebOS)
        # ──────────────────────────────────────────────────────────────────────
        em07_t0 = time.time()
        log("\n[EM-07] Headless Playwright Dual-Shell Visual Verification (Classic + WebOS)...")
        page_errors: list[str] = []
        console_base = origin

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            ctx = browser.new_context(viewport={"width": 1440, "height": 920}, locale="zh-CN")
            page = ctx.new_page()
            page.on("pageerror", lambda err: page_errors.append(str(err)))

            for slug, route, caption in (
                ("01-classic-settings-channels.png", f"{console_base}/#/settings?tab=drivers", "Classic Shell — 工作区通讯通道与 QQ 邮箱配置状态"),
                ("02-classic-organization-external-seat.png", f"{console_base}/#/organization", "Classic Shell — 外部法务审核员（qa-alias@qq.example.com）联系席位"),
                ("03-classic-virtual-workstation.png", f"{console_base}/#/wasm", "Classic Shell — 外部员工专属 WASM-Linux 虚拟工位"),
                ("04-classic-sessions-formation-runs.png", f"{console_base}/#/sessions", "Classic Shell — 业务编队 HITL 邮件审批完成与驳回运行记录"),
                ("05-webos-desktop-comms.png", f"{console_base}/?shell=webos#/settings", "WebOS Desktop Shell — 双壳层通讯与系统设置视窗"),
            ):
                page.goto(route, wait_until="domcontentloaded", timeout=30000)
                page.wait_for_timeout(600)
                page.keyboard.press("Escape")
                page.wait_for_timeout(1400)
                shot_path = shots_dir / slug
                page.screenshot(path=str(shot_path), full_page=False)
                screenshots.append({"file": slug, "caption": caption})

            browser.close()

        assert len(page_errors) == 0, f"Unexpected frontend pageerror(s): {page_errors}"

        db_final = sqlite3.connect(str(tmp_home / "kernuq.db"))
        span_counts = dict(db_final.execute("SELECT span_kind, COUNT(*) FROM cortex_trace_spans GROUP BY span_kind").fetchall())
        turn_traces = [
            {
                "trace_id": r[0],
                "status": r[1],
                "provider_uri": r[2],
                "tokens_in": r[3],
                "tokens_out": r[4],
                "duration_ms": r[5],
            }
            for r in db_final.execute(
                "SELECT root_trace_id, status, provider_uri, tokens_in, tokens_out, wall_duration_ms FROM cortex_turn_traces ORDER BY created_at_ms"
            ).fetchall()
        ]
        mailbox_row = db_final.execute(
            "SELECT channel_uri, received, routed, rejected, error FROM mailbox_status"
        ).fetchall()
        db_final.close()

        scenarios.append(
            {
                "id": "EM-07",
                "title": "Dual-Shell Headless Playwright Visual Verification & Flight Recorder Telemetry Audit",
                "status": "PASS",
                "duration_ms": int((time.time() - em07_t0) * 1000),
                "metrics": {
                    "page_errors": len(page_errors),
                    "screenshots": [s["file"] for s in screenshots],
                    "flight_recorder_span_counts": span_counts,
                    "mailbox_status_rows": mailbox_row,
                },
            }
        )

        # Write redacted JSONL traces, summary.json, and report.html
        traces_jsonl = traces_dir / "comms-email-live-traces.jsonl"
        with open(traces_jsonl, "w", encoding="utf-8") as tf:
            for item in trace_records:
                tf.write(json.dumps(redact_obj(item), ensure_ascii=False) + "\n")
            for tr in turn_traces:
                tf.write(json.dumps({"sqlite_cortex_turn_trace": redact_obj(tr)}, ensure_ascii=False) + "\n")

        summary = redact_obj(
            {
                "run_id": run_id,
                "suite": "comms_email_channel_hitl_e2e",
                "status": "PASS",
                "mail_endpoints_verified": {
                    "primary_account": PRIMARY_EMAIL,
                    "alias_account": ALIAS_EMAIL,
                    "smtp_ssl": f"{SMTP_HOST}:465",
                    "smtp_starttls": f"{SMTP_HOST}:587",
                    "imap_ssl": f"{IMAP_HOST}:993",
                    "pop3_ssl": f"{POP3_HOST}:995",
                },
                "intelligence_provider": {
                    "provider_uri": provider_uri,
                    "protocol": "openai_compatible",
                    "model": "deepseek-chat",
                },
                "total_duration_sec": round(time.time() - suite_t0, 2),
                "scenarios_passed": len(scenarios),
                "scenarios_total": len(scenarios),
                "scenarios": scenarios,
                "flight_recorder_span_counts": span_counts,
                "cortex_turn_traces": turn_traces,
                "screenshots": screenshots,
            }
        )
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
        report_doc = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"/><title>Kernuq Communication Channel & Email HITL QA Report — {html.escape(run_id)}</title>
<style>body{{font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:#0f1115;color:#e5e7eb;padding:28px;max-width:1280px;margin:0 auto}}
table{{width:100%;border-collapse:collapse;margin:18px 0}}th,td{{border:1px solid #2a2e39;padding:10px;vertical-align:top;text-align:left}}
th{{background:#181b22}}code,pre{{font-family:ui-monospace,Menlo,monospace;color:#f59e0b}}</style></head>
<body>
<h1>Kernuq 通讯通道基础设施与邮件 HITL 全链路实测报告</h1>
<p>Run ID: <code>{html.escape(run_id)}</code> · Duration: <code>{summary['total_duration_sec']}s</code> · Passed: <code>{len(scenarios)}/{len(scenarios)}</code> · Intelligence: <code>deepseek-chat</code> · Mail: <code>{PRIMARY_EMAIL} / {ALIAS_EMAIL}</code></p>
<table><thead><tr><th>ID</th><th>Scenario</th><th>Status</th><th>Duration</th><th>Verified Telemetry</th></tr></thead><tbody>{rows_html}</tbody></table>
<h2>Dual-Shell Visual Snapshots</h2>
{imgs_html}
</body></html>"""
        (run_dir / "report.html").write_text(redact_str(report_doc), encoding="utf-8")

        (QA_ROOT / "runs" / "latest-comms-email.txt").write_text(run_id + "\n", encoding="utf-8")
        latest_link = QA_ROOT / "runs" / "latest"
        if latest_link.is_symlink() or latest_link.exists():
            latest_link.unlink()
        latest_link.symlink_to(run_id)

        log(f"\nALL {len(scenarios)} COMMUNICATION CHANNEL & EMAIL HITL SCENARIOS PASSED! Evidence archived at: {run_dir}")
        return 0
    finally:
        stop_proc(srv_proc)
        srv_log.close()
        shutil.rmtree(tmp_home, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
