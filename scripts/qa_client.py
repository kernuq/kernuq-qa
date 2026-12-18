#!/usr/bin/env python3
"""
Kernuq Dual-Model QA Driver (runs directly on 192.168.1.23 against isolated knq-qa-01).
Supports:
- Privileged Unix Socket JSON-RPC
- Authenticated HTTP Cookie (`kernuq_session`) JSON-RPC & REST/Multipart/SSE
- Unauthenticated / Bearer API Key (`sk-knq-...`) / Publishable Key (`knq_pub_...`) / Script Token HTTP calls
- Automatic ModelAlternator cycling between local Qwen4 (`provider://llm/local/qwen4-35b-a3b`)
  and cloud LLM API (`provider://llm/custom-gateway/gpt-6.2-sol`)
- Structured JSON + Markdown result & bug logging
"""
import base64
import datetime
import glob
import http.client
import json
import os
import socket
import ssl
import struct
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import zlib

QA_BASE_URL = os.environ.get("KERNUQ_QA_URL", "http://127.0.0.1:20261")
QA_ORIGIN = QA_BASE_URL
QA_BIN = os.path.expanduser("~/.kernuq/bin/kernuq")
QA_NODE_ID = os.environ.get("KERNUQ_QA_NODE", "knq-qa-01")
QA_OUT_DIR = os.path.expanduser("~/kernuq-qa")

MODEL_QWEN4 = "provider://llm/local/qwen4-35b-a3b"
MODEL_GPT62 = "provider://llm/custom-gateway/gpt-6.2-sol"
MODEL_NAMES = {
    MODEL_QWEN4: "Qwen4-35B-A3B-UD-Q4_K_XL (Local)",
    MODEL_GPT62: "gpt-6.2-sol (Cloud API)",
}

QA_FOUNDER_USER = "founder"
QA_FOUNDER_PASS = "QaFounder#2026!Kernuq"


def discover_qa_socket() -> str:
    reg_dir = os.path.expanduser("~/.kernuq/run/instances")
    for p in sorted(glob.glob(os.path.join(reg_dir, "*.json"))):
        try:
            d = json.load(open(p))
            if d.get("node_id") == QA_NODE_ID and d.get("unix_socket") and os.path.exists(d["unix_socket"]):
                return d["unix_socket"]
        except Exception:
            pass
    raise RuntimeError(f"Could not locate active unix_socket for {QA_NODE_ID}")


class UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, sock_path: str, timeout: float = 180.0):
        super().__init__("localhost", timeout=timeout)
        self.sock_path = sock_path

    def connect(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(self.timeout)
        s.connect(self.sock_path)
        self.sock = s


class KernuqQAClient:
    def __init__(self):
        self.sock_path = discover_qa_socket()
        self.base_url = QA_BASE_URL
        self.founder_cookie = None
        self.founder_token = None
        self._alt_idx = 0

    def next_model(self) -> str:
        m = MODEL_QWEN4 if (self._alt_idx % 2 == 0) else MODEL_GPT62
        self._alt_idx += 1
        return m

    def model_label(self, uri: str) -> str:
        return MODEL_NAMES.get(uri, uri)

    def sock_rpc(self, method: str, params: dict = None, timeout: float = 180.0) -> dict:
        payload = json.dumps({
            "jsonrpc": "2.0",
            "id": int(time.time() * 1000) % 1000000,
            "method": method,
            "params": params or {},
        }).encode("utf-8")
        conn = UnixHTTPConnection(self.sock_path, timeout=timeout)
        conn.request("POST", "/rpc", body=payload, headers={"Content-Type": "application/json"})
        resp = conn.getresponse()
        raw = resp.read().decode("utf-8", errors="replace")
        conn.close()
        return json.loads(raw)

    def ensure_founder_session(self) -> str:
        if self.founder_cookie:
            return self.founder_cookie
        candidates = [QA_FOUNDER_PASS]
        if os.environ.get("KERNUQ_QA_FOUNDER_PASS"):
            candidates.insert(0, os.environ["KERNUQ_QA_FOUNDER_PASS"])
        for candidate_pw in candidates:
            login = self.http_rpc("iam.login", {"username": QA_FOUNDER_USER, "password": candidate_pw})
            if login.get("result") and login["result"].get("token"):
                tok = login["result"]["token"]
                self.founder_token = tok
                self.founder_cookie = f"kernuq_session={tok}"
                return self.founder_cookie
        raise RuntimeError(f"Founder iam.login failed on {self.base_url}: {login}")

    def login_user(self, username: str, password: str, portal: bool = False) -> str:
        if portal:
            status, hdrs, body = self.http_request(
                "POST",
                "/rpc",
                json_body={"jsonrpc": "2.0", "id": 1, "method": "portal.login", "params": {"username": username, "password": password}},
            )
            sc = hdrs.get("Set-Cookie", "") or hdrs.get("set-cookie", "")
            for part in sc.split(";"):
                part = part.strip()
                if part.startswith("kernuq_session="):
                    return part
            d = json.loads(body)
            raise RuntimeError(f"portal.login did not set cookie: {d} / headers={hdrs}")
        res = self.http_rpc("iam.login", {"username": username, "password": password})
        if res.get("error"):
            raise RuntimeError(f"iam.login({username}) failed: {res}")
        return f"kernuq_session={res['result']['token']}"

    def http_request(
        self,
        method: str,
        path: str,
        json_body=None,
        raw_body: bytes = None,
        headers: dict = None,
        cookie: str = None,
        bearer: str = None,
        same_origin: bool = True,
        timeout: float = 180.0,
    ):
        url = self.base_url + path
        hdrs = {}
        if same_origin:
            hdrs["Origin"] = QA_ORIGIN
        if cookie:
            hdrs["Cookie"] = cookie
        if bearer:
            hdrs["Authorization"] = f"Bearer {bearer}"
        if json_body is not None:
            raw_body = json.dumps(json_body).encode("utf-8")
            hdrs["Content-Type"] = "application/json"
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(url, data=raw_body, headers=hdrs, method=method)
        ssl_ctx = ssl._create_unverified_context() if url.startswith("https://") else None
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ssl_ctx) as r:
                return r.status, dict(r.headers), r.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            body = e.read().decode("utf-8", errors="replace")
            return e.code, dict(e.headers), body

    def http_request_bytes(
        self,
        method: str,
        path: str,
        raw_body: bytes = None,
        headers: dict = None,
        cookie: str = None,
        same_origin: bool = True,
        timeout: float = 180.0,
    ):
        url = self.base_url + path
        hdrs = {}
        if same_origin:
            hdrs["Origin"] = QA_ORIGIN
        if cookie:
            hdrs["Cookie"] = cookie
        if headers:
            hdrs.update(headers)
        req = urllib.request.Request(url, data=raw_body, headers=hdrs, method=method)
        ssl_ctx = ssl._create_unverified_context() if url.startswith("https://") else None
        try:
            with urllib.request.urlopen(req, timeout=timeout, context=ssl_ctx) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def http_rpc(self, method: str, params: dict = None, cookie: str = None, bearer: str = None, portal: bool = False, timeout: float = 180.0) -> dict:
        path = "/rpc"
        status, _, body = self.http_request(
            "POST",
            path,
            json_body={
                "jsonrpc": "2.0",
                "id": int(time.time() * 1000) % 1000000,
                "method": method,
                "params": params or {},
            },
            cookie=cookie,
            bearer=bearer,
            timeout=timeout,
        )
        try:
            return json.loads(body)
        except Exception:
            return {"http_status": status, "raw_body": body}

    def select_workspace_provider(self, provider_uri: str):
        res = self.sock_rpc("console.workspace.provider.select", {"uri": provider_uri})
        for slot in [
            "provider://llm/auto/flagship-reasoning",
            "provider://llm/auto/coding",
            "provider://llm/auto/balanced-workhorse",
            "provider://llm/auto/fast-router",
        ]:
            self.sock_rpc("console.workspace.provider.route.set", {
                "slot_uri": slot,
                "primary_uri": provider_uri,
                "fallback_uris": [MODEL_QWEN4 if provider_uri == MODEL_GPT62 else MODEL_GPT62],
            })
        return res


class QARecorder:
    def __init__(self, suite_id: str, suite_title: str):
        self.suite_id = suite_id
        self.suite_title = suite_title
        self.started_at = datetime.datetime.now().isoformat()
        self.cases = []
        self.bugs = []
        self._prev_cases = {}
        self._prev_bugs = []
        self._only_cases = set(x.strip() for x in os.environ.get("ONLY_CASES", "").split(",") if x.strip())
        os.makedirs(os.path.join(QA_OUT_DIR, "results"), exist_ok=True)
        os.makedirs(os.path.join(QA_OUT_DIR, "bugs"), exist_ok=True)
        os.makedirs(os.path.join(QA_OUT_DIR, "artifacts"), exist_ok=True)
        prev_path = os.path.join(QA_OUT_DIR, "results", f"{suite_id}_results.json")
        if self._only_cases and os.path.exists(prev_path):
            try:
                prev_data = json.load(open(prev_path, encoding="utf-8"))
                for c in prev_data.get("cases", []):
                    self._prev_cases[c["case_id"]] = c
                self._prev_bugs = prev_data.get("bugs", [])
            except Exception:
                pass

    def run_case(self, case_id: str, module: str, title: str, model_used: str, fn):
        if self._only_cases and case_id not in self._only_cases and case_id in self._prev_cases and self._prev_cases[case_id].get("status") == "PASS":
            cached = self._prev_cases[case_id]
            self.cases.append(cached)
            print(f"⏭ [{case_id}] (cached PASS {cached.get('duration_ms')} ms) {title}", flush=True)
            return cached
        t0 = time.time()
        print(f"▶ [{case_id}] ({module} | {model_used}) {title} ...", flush=True)
        try:
            detail = fn()
            elapsed = round((time.time() - t0) * 1000, 1)
            status = "PASS"
            if isinstance(detail, dict) and detail.get("_status"):
                status = detail.pop("_status")
            rec = {
                "case_id": case_id,
                "module": module,
                "title": title,
                "model": model_used,
                "status": status,
                "duration_ms": elapsed,
                "detail": detail,
            }
            self.cases.append(rec)
            print(f"  ✔ {status} ({elapsed} ms): {str(detail)[:220]}", flush=True)
            return rec
        except Exception as e:
            elapsed = round((time.time() - t0) * 1000, 1)
            tb = traceback.format_exc()
            rec = {
                "case_id": case_id,
                "module": module,
                "title": title,
                "model": model_used,
                "status": "FAIL",
                "duration_ms": elapsed,
                "error": str(e),
                "traceback": tb,
            }
            self.cases.append(rec)
            print(f"  ✘ FAIL ({elapsed} ms): {e}", flush=True)
            return rec

    def record_bug(self, bug_id: str, severity: str, module: str, title: str, symptom: str, repro_steps: str, evidence: str, root_cause: str = ""):
        b = {
            "bug_id": bug_id,
            "severity": severity,
            "module": module,
            "title": title,
            "symptom": symptom,
            "repro_steps": repro_steps,
            "evidence": evidence,
            "root_cause": root_cause,
            "recorded_at": datetime.datetime.now().isoformat(),
        }
        self.bugs.append(b)
        bug_md_path = os.path.join(QA_OUT_DIR, "bugs", f"{bug_id}.md")
        with open(bug_md_path, "w", encoding="utf-8") as f:
            f.write(f"# {bug_id}: {title}\n\n")
            f.write(f"- **严重程度 (Severity)**: `{severity}`\n")
            f.write(f"- **所属模块 (Module)**: `{module}`\n")
            f.write(f"- **发现套件 (Suite)**: `{self.suite_id}`\n")
            f.write(f"- **发现时间**: `{b['recorded_at']}`\n\n")
            f.write(f"## 1. 问题现象 (Symptom)\n{symptom}\n\n")
            f.write(f"## 2. 复现步骤 (Reproduction Steps)\n{repro_steps}\n\n")
            f.write(f"## 3. 实测证据 (Live Evidence)\n```json\n{evidence}\n```\n\n")
            if root_cause:
                f.write(f"## 4. 代码根因定位与修复建议 (Root Cause & Fix)\n{root_cause}\n")
        print(f"  🐞 RECORDED BUG [{bug_id}] ({severity}): {title}", flush=True)

    def save(self):
        if self._prev_bugs:
            seen_ids = {b["bug_id"] for b in self.bugs}
            for pb in self._prev_bugs:
                if pb["bug_id"] not in seen_ids:
                    self.bugs.append(pb)
        finished_at = datetime.datetime.now().isoformat()
        counts = {}
        for c in self.cases:
            counts[c["status"]] = counts.get(c["status"], 0) + 1
        summary = {
            "suite_id": self.suite_id,
            "suite_title": self.suite_title,
            "started_at": self.started_at,
            "finished_at": finished_at,
            "total_cases": len(self.cases),
            "counts": counts,
            "bugs_found": len(self.bugs),
            "cases": self.cases,
            "bugs": self.bugs,
        }
        json_path = os.path.join(QA_OUT_DIR, "results", f"{self.suite_id}_results.json")
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)

        md_path = os.path.join(QA_OUT_DIR, "results", f"{self.suite_id}_report.md")
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(f"# {self.suite_title} (`{self.suite_id}`)\n\n")
            f.write(f"- **开始时间**: `{self.started_at}`\n")
            f.write(f"- **结束时间**: `{finished_at}`\n")
            f.write(f"- **总用例数**: `{len(self.cases)}` | **统计**: `{json.dumps(counts, ensure_ascii=False)}` | **发现 BUG 数**: `{len(self.bugs)}`\n\n")
            f.write("| 用例 ID | 模块 | 模型 | 状态 | 耗时(ms) | 用例标题 | 关键结果摘要 |\n")
            f.write("| :--- | :--- | :--- | :--- | ---: | :--- | :--- |\n")
            for c in self.cases:
                summ = json.dumps(c.get("detail", c.get("error", "")), ensure_ascii=False)[:140].replace("|", "\\|").replace("\n", " ")
                f.write(f"| `{c['case_id']}` | `{c['module']}` | `{c['model']}` | **{c['status']}** | {c['duration_ms']} | {c['title']} | {summ} |\n")
            if self.bugs:
                f.write("\n## 本套件发现的 BUG 列表\n\n")
                for b in self.bugs:
                    f.write(f"- **[`{b['bug_id']}`](../bugs/{b['bug_id']}.md)** (`{b['severity']}`, `{b['module']}`): {b['title']}\n")
        print(f"\n=== Saved {json_path} & {md_path} ({counts}, bugs={len(self.bugs)}) ===", flush=True)
        return summary


# --- Pure-Python Synthetic Multimodal Fixture Builders (PNG, WAV, PDF) ---

def make_test_png(width=96, height=48) -> bytes:
    """Create a valid RGB PNG image with high-contrast red/white/blue blocks."""
    raw_rows = []
    for y in range(height):
        row = bytearray([0])  # filter type 0
        for x in range(width):
            if x < width // 3:
                row.extend([220, 40, 40])   # Red left third
            elif x < 2 * width // 3:
                row.extend([250, 250, 250]) # White middle third
            else:
                row.extend([30, 80, 220])   # Blue right third
        raw_rows.append(bytes(row))
    raw_data = b"".join(raw_rows)

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(raw_data, 9)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def make_test_wav(duration_ms=400, sample_rate=16000) -> bytes:
    """Create a valid 16-bit PCM mono WAV audio clip."""
    import math
    n_samples = int(sample_rate * duration_ms / 1000)
    pcm = bytearray()
    for i in range(n_samples):
        val = int(12000 * math.sin(2 * math.pi * 440.0 * i / sample_rate))
        pcm.extend(struct.pack("<h", val))
    data_size = len(pcm)
    header = struct.pack(
        "<4sI4s4sIHHIIHH4sI",
        b"RIFF", 36 + data_size, b"WAVE",
        b"fmt ", 16, 1, 1, sample_rate, sample_rate * 2, 2, 16,
        b"data", data_size,
    )
    return header + bytes(pcm)


def make_test_pdf(text="KERNUQ_QA_PDF_CODE_2026_ALPHA") -> bytes:
    """Create a valid minimal PDF 1.4 with a text stream readable by ParseDocumentBytes."""
    stream_body = f"BT /F1 18 Tf 50 700 Td ({text}) Tj ET".encode("latin1")
    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>\nendobj\n",
        f"4 0 obj\n<< /Length {len(stream_body)} >>\nstream\n".encode("latin1") + stream_body + b"\nendstream\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for o in objs:
        offsets.append(len(out))
        out.extend(o)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(offsets)}\n0000000000 65535 f \n".encode("latin1"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin1"))
    out.extend(f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin1"))
    return bytes(out)


def make_test_docx(text="KERNUQ_QA_DOCX_SECRET_9981") -> bytes:
    """Create a valid minimal OOXML .docx ZIP archive."""
    import io, zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
                   '</Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
                   '</Relationships>')
        z.writestr("word/document.xml", '<?xml version="1.0" encoding="UTF-8"?>'
                   '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                   f'<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>')
    return buf.getvalue()


def make_test_xlsx(cell_text="KERNUQ_QA_XLSX_REVENUE_88000") -> bytes:
    """Create a valid minimal OOXML .xlsx ZIP archive."""
    import io, zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?>'
                   '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Default Extension="xml" ContentType="application/xml"/>'
                   '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
                   '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
                   '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
                   '</Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
                   '</Relationships>')
        z.writestr("xl/workbook.xml", '<?xml version="1.0" encoding="UTF-8"?>'
                   '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                   '<sheets><sheet name="Revenue" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0" encoding="UTF-8"?>'
                   '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
                   '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/sharedStrings" Target="sharedStrings.xml"/>'
                   '</Relationships>')
        z.writestr("xl/sharedStrings.xml", '<?xml version="1.0" encoding="UTF-8"?>'
                   f'<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="2" uniqueCount="2">'
                   f'<si><t>Tag</t></si><si><t>{cell_text}</t></si></sst>')
        z.writestr("xl/worksheets/sheet1.xml", '<?xml version="1.0" encoding="UTF-8"?>'
                   '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                   '<sheetData>'
                   '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>1</v></c></row>'
                   '<row r="2"><c r="A2" t="n"><v>100</v></c><c r="B2" t="n"><v>88000</v></c></row>'
                   '</sheetData></worksheet>')
    return buf.getvalue()


if __name__ == "__main__":
    cli = KernuqQAClient()
    cookie = cli.ensure_founder_session()
    print("QA Socket:", cli.sock_path)
    print("Founder Session Cookie prefix:", cookie[:32] + "...")
    for _ in range(2):
        m = cli.next_model()
        p = cli.sock_rpc("console.workspace.provider.probe", {"uri": m})
        print("Alternator probe:", cli.model_label(m), "->", p.get("result"))
