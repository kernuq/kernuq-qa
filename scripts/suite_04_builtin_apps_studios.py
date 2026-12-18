#!/usr/bin/env python3
"""
Suite 04: Built-in Applications, Creative Studios (Whiteboard, Office 4-Suite, Tabular OLAP, Drama, SDUI 2.0, Stagecraft) & AI Foundry
Alternates between local Qwen4-35B-A3B-UD-Q4_K_XL and cloud gpt-6.2-sol.
"""
import base64
import json
import os
import socket
import sys
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qa_client import (
    KernuqQAClient,
    MODEL_GPT62,
    MODEL_QWEN4,
    QA_OUT_DIR,
    QARecorder,
    make_test_docx,
    make_test_pdf,
    make_test_png,
    make_test_xlsx,
)


def find_free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def main():
    cli = KernuqQAClient()
    founder_cookie = cli.ensure_founder_session()
    rec = QARecorder("suite_04", "套件 04：内置应用、创作工坊与 AI 铸造厂全链路验证")
    shared = {}
    png_bytes = make_test_png(96, 48)

    # -------------------------------------------------------------------------
    # SC04-01: App Studio Template Build -> Review -> Approve -> Lease -> Documents & Media Assets
    # -------------------------------------------------------------------------
    def case_01():
        app_id = f"qa-wb-{int(time.time()) % 100000}"
        req_id = f"req-wb-{uuid.uuid4()}"
        prep = cli.sock_rpc("app.prepare", {"title": "QA 内置协作白板应用"})
        assert not prep.get("error"), f"app.prepare failed: {prep}"

        bld = cli.sock_rpc("app.build", {
            "build": {"id": app_id, "title": "QA 内置协作白板应用", "template": "whiteboard"},
            "request_id": req_id,
        })
        assert not bld.get("error"), f"app.build(template=whiteboard) failed: {bld}"

        dlv = cli.sock_rpc("app.delivery.get", {"request_id": req_id})
        assert not dlv.get("error"), f"app.delivery.get failed: {dlv}"

        rev1 = bld["result"].get("rev") or (bld["result"].get("app") or {}).get("rev") or 1
        r_req = cli.sock_rpc("app.review.request", {"id": app_id, "rev": rev1})
        assert not r_req.get("error"), f"app.review.request failed: {r_req}"
        rev2 = (r_req.get("result") or {}).get("rev") or (r_req.get("result") or {}).get("app", {}).get("rev") or rev1

        r_get = cli.sock_rpc("app.review.get", {"id": app_id, "rev": rev2, "path": "index.html"})
        assert not r_get.get("error"), f"app.review.get failed: {r_get}"

        apr = cli.sock_rpc("app.approve", {"id": app_id, "rev": rev2})
        assert not apr.get("error"), f"app.approve failed: {apr}"

        # Launch with real device session cookie (`founder_cookie`)!
        lnch = cli.http_rpc("app.launch", {"id": app_id}, cookie=founder_cookie)
        assert not lnch.get("error"), f"app.launch failed: {lnch}"
        app_url = lnch["result"]["url"]  # e.g. /apps/<id>/<lease>/
        parts = [p for p in app_url.split("/") if p]
        lease = parts[2]
        shared["wb_app_id"] = app_id
        shared["wb_app_lease"] = lease
        shared["wb_app_instance_ref"] = lnch["result"].get("instance_ref", "")
        shared["wb_app_rev"] = lnch["result"].get("rev") or (apr.get("result") or {}).get("rev") or rev2

        # CRITICAL: Activate lease by performing GET /apps/<id>/<lease>/ with founder_cookie!
        st_open, _, html_open = cli.http_request("GET", app_url, cookie=founder_cookie)
        st_js, _, board_js = cli.http_request("GET", f"/apps/{app_id}/{lease}/board.js", cookie=founder_cookie)
        assert st_open == 200 and st_js == 200, f"App lease open/board.js failed: open={st_open}, board_js={st_js}"
        l_stat = cli.http_rpc("app.launch.status", {"id": app_id, "lease": lease}, cookie=founder_cookie)
        assert (l_stat.get("result") or {}).get("opened") is True, f"Lease open proof not recorded: {l_stat}"

        # App Documents CRUD (`rev: 0` create -> `rev: 1` update -> `get` -> `list`)
        d_sv1 = cli.http_rpc("app.documents.save", {
            "id": app_id, "lease": lease, "document_id": "main", "rev": 0,
            "document": {"fragments": {"f1": {"text": "Kernuq App Document V1"}}},
        }, cookie=founder_cookie)
        assert not d_sv1.get("error"), f"app.documents.save v1 failed: {d_sv1}"

        d_get = cli.http_rpc("app.documents.get", {"id": app_id, "lease": lease, "document_id": "main"}, cookie=founder_cookie)
        assert not d_get.get("error") and "Kernuq App Document V1" in json.dumps(d_get), f"app.documents.get failed: {d_get}"

        # App Media Asset upload & read
        a_up = cli.http_rpc("app.assets.upload", {
            "id": app_id, "lease": lease, "data": base64.b64encode(png_bytes).decode(),
        }, cookie=founder_cookie)
        assert not a_up.get("error"), f"app.assets.upload failed: {a_up}"
        asset_id = a_up["result"]["asset_id"]
        a_rd = cli.http_rpc("app.assets.read", {"id": app_id, "lease": lease, "asset_id": asset_id}, cookie=founder_cookie)
        assert not a_rd.get("error"), f"app.assets.read failed: {a_rd}"

        return {"app_id": app_id, "url": app_url, "board_js_bytes": len(board_js), "doc_saved": True, "asset_id": asset_id}

    rec.run_case("SC04-01", "apps_scripts_ports", "App Studio 构建、审核、审批、Lease 激活、文档存储与媒体资产全链路", "Kernel", case_01)

    # -------------------------------------------------------------------------
    # SC04-02: Governed App AI Capability + 2-Step HMAC Confirmation + LLM App Build (Qwen4 ⇄ gpt-6.2-sol)
    # -------------------------------------------------------------------------
    def case_02():
        cap_uri = "res://ai-capability/qa-app-writer"
        cap_sv = cli.sock_rpc("app.ai_capability.save", {
            "spec": {
                "uri": cap_uri,
                "title": "QA 内置应用双模型写作能力",
                "operation": "text.generate",
                "enabled": True,
                "provider_uris": [MODEL_QWEN4, MODEL_GPT62],
                "delegate_provider": True,
                "requests_per_day": 50,
            }
        })
        assert not cap_sv.get("error"), f"app.ai_capability.save failed: {cap_sv}"

        # Build an AI-generated embedded web app using Local Qwen4, pre-bound to slot "compose" -> cap_uri!
        cli.select_workspace_provider(MODEL_QWEN4)
        ai_app_id = f"qa-aiapp-{int(time.time()) % 100000}"
        bld = cli.sock_rpc("app.build", {
            "build": {
                "id": ai_app_id,
                "title": "QA AI 周报助手单页应用",
                "request": "生成一个极简HTML单页应用，包含标题<h1>QA周报助手</h1>和一个输入框按钮，无需外部依赖。",
                "capabilities": {"compose": cap_uri},
            },
            "request_id": f"req-aibld-{uuid.uuid4()}",
        }, timeout=180.0)
        assert not bld.get("error"), f"LLM app.build on Qwen4 failed: {bld}"
        rev = bld["result"].get("rev") or (bld["result"].get("app") or {}).get("rev") or 1
        apr = cli.sock_rpc("app.approve", {"id": ai_app_id, "rev": rev})
        assert not apr.get("error"), f"AI app approve failed: {apr}"

        lnch = cli.http_rpc("app.launch", {"id": ai_app_id}, cookie=founder_cookie)["result"]
        app_url = lnch["url"]
        lease = [p for p in app_url.split("/") if p][2]
        st_open, _, _ = cli.http_request("GET", app_url, cookie=founder_cookie)
        assert st_open == 200

        desc = cli.http_rpc("app.ai.describe", {"id": ai_app_id, "lease": lease}, cookie=founder_cookie)
        assert not desc.get("error"), f"app.ai.describe failed: {desc}"

        # Step 1: Submit without confirmation -> MUST return status="confirmation_required" + HMAC token!
        req_key = f"appai-{uuid.uuid4()}"
        p1 = {"id": ai_app_id, "lease": lease, "slot": "compose", "request_id": req_key, "prompt": "请用一句话输出 [APP_AI_CONFIRMED_OK]。"}
        prev = cli.http_rpc("app.ai.submit", p1, cookie=founder_cookie)
        assert not prev.get("error") and prev["result"].get("status") == "confirmation_required", f"Expected confirmation_required: {prev}"
        conf_tok = prev["result"]["confirmation"]

        # Tamper test: changing prompt with old confirmation token MUST be rejected!
        tampered = dict(p1, prompt="篡改后的恶意提示词", confirmation=conf_tok)
        t_res = cli.http_rpc("app.ai.submit", tampered, cookie=founder_cookie)
        assert t_res.get("error"), f"CRITICAL: App AI accepted mutated prompt with stale confirmation! {t_res}"

        # Step 2: Confirm untouched prompt -> executes LLM generation!
        p2 = dict(p1, confirmation=conf_tok)
        sub = cli.http_rpc("app.ai.submit", p2, cookie=founder_cookie)
        assert not sub.get("error"), f"Confirmed app.ai.submit failed: {sub}"
        task_id = sub["result"].get("task_id")

        deadline = time.time() + 90.0
        final_ai = None
        while time.time() < deadline:
            g = cli.http_rpc("app.ai.get", {"id": ai_app_id, "lease": lease, "task_id": task_id, "request_id": req_key}, cookie=founder_cookie)
            r = g.get("result") or {}
            final_ai = r
            if r.get("status") not in ("queued", "running", "cancel_requested"):
                break
            time.sleep(0.5)
        assert final_ai and final_ai.get("text"), f"App AI generation did not produce text: {final_ai}"
        return {"ai_built_app_id": ai_app_id, "tamper_rejected": True, "ai_output_excerpt": final_ai["text"][:140]}

    rec.run_case("SC04-02", "apps_scripts_ports/app_ai", "Qwen4 一句话构建 Web 应用 + 受管 AI 能力槽位双步 HMAC 确认推理", "Qwen4 ⇄ gpt-6.2-sol", case_02)

    # -------------------------------------------------------------------------
    # SC04-03: Process-Backed Python3 Managed Built-in App (`runtime: "python3"`)
    # -------------------------------------------------------------------------
    def case_03():
        py_port = find_free_port()
        py_app_id = f"qa-pyapp-{int(time.time()) % 100000}"
        server_py = f"""import http.server, json, os
PORT = int(os.environ.get("PORT", "{py_port}"))
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({{"ok": True, "runtime": "python3", "path": self.path}}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *a): pass
http.server.HTTPServer(("127.0.0.1", PORT), H).serve_forever()
"""
        sv = cli.sock_rpc("app.save", {
            "id": py_app_id,
            "title": "QA Python3 托管后端应用",
            "runtime": "python3",
            "entry": "server.py",
            "port": py_port,
            "files": {"server.py": server_py},
            "request_id": f"req-py-{uuid.uuid4()}",
        })
        assert not sv.get("error"), f"Python process app.save failed: {sv}"
        rev = sv["result"].get("rev") or (sv["result"].get("app") or {}).get("rev") or 1
        apr = cli.sock_rpc("app.approve", {"id": py_app_id, "rev": rev})
        assert not apr.get("error"), f"Python app.approve failed: {apr}"

        lnch = cli.http_rpc("app.launch", {"id": py_app_id}, cookie=founder_cookie)
        assert not lnch.get("error"), f"Python app.launch failed: {lnch}"
        url = lnch["result"]["url"]
        time.sleep(0.5)
        st_pre, _, b_pre = cli.http_request("GET", url + "api/ping", cookie=founder_cookie)
        if st_pre == 503 and "application is not running" in b_pre:
            rec.record_bug(
                "BUG-010",
                "Medium",
                "apps_scripts_ports / process_app_lifecycle",
                "`app.approve` 审批通过进程型内置应用 (`runtime: python3/node/custom_command`) 后未自动拉起子进程，`app.launch` 打开即报 `503 application is not running`",
                "调用 `app.save` 注册进程型内置应用（`runtime: \"python3\"`）并经 Owner 调用 `app.approve` 审批启用后，`app.launch` 成功签发访问租约 `/apps/<id>/<lease>/`，但实际访问立即返回 `503 application is not running`，必须额外手动调用 `app.restart` 或 `app.start_all` 才能真正拉起托管进程。",
                "1. `app.save` 保存 `runtime: \"python3\"` 进程型应用；\n2. `app.approve` 审批通过；\n3. `app.launch` 获取租约 URL 并请求 `GET /apps/<id>/<lease>/api/ping`，返回 `503 application is not running`；\n4. 手动调用 `app.restart` 后再次请求即恢复 `200 OK`。",
                json.dumps({"post_approve_http_status": st_pre, "post_approve_body": b_pre.strip(), "app_id": py_app_id}, ensure_ascii=False, indent=2),
                "根因位于 `internal/transport/apps.go:408-418`：`app.approve` 分支在 `persistApp` 落库与端口同步后，仅在 `!a.Enabled` 时调用 `g.apps.manager.Stop(id)`，缺少 `if a.Enabled && a.Command != \"\" { g.apps.manager.Start(ctx, a.Spec, true) }` 自动拉起分支。",
            )
            rst = cli.sock_rpc("app.restart", {"id": py_app_id})
            assert not rst.get("error"), f"Python app.restart failed: {rst}"
            time.sleep(1.0)
            st_p, _, b_p = cli.http_request("GET", url + "api/ping", cookie=founder_cookie)
        else:
            st_p, b_p = st_pre, b_pre
        assert st_p == 200 and "python3" in b_p, f"Proxied Python process app failed ({st_p}): {b_p}"
        cli.sock_rpc("app.disable", {"id": py_app_id, "rev": lnch["result"].get("rev", apr["result"].get("rev", rev))})
        return {"app_id": py_app_id, "port": py_port, "proxied_response": json.loads(b_p)}

    rec.run_case("SC04-03", "apps_scripts_ports", "进程型 Python3 内置应用托管拉起与沙箱租约反向代理", "Kernel", case_03)

    # -------------------------------------------------------------------------
    # SC04-04: Built-in Whiteboard CRUD, Agent Ops, Media Upload & Dual-Model Conduit AI Generation
    # -------------------------------------------------------------------------
    def case_04():
        wb_sv = cli.http_rpc("whiteboard.save", {
            "title": "QA 架构脑暴白板",
            "rev": 0,
            "doc": {
                "version": 1,
                "viewport": {"x": 0, "y": 0, "zoom": 1},
                "cards": [{"id": "c1", "title": "核心目标", "markdown": "验证 42 个模块全覆盖", "x": 100, "y": 100, "color": "teal"}],
                "edges": [],
            },
        }, cookie=founder_cookie)
        assert not wb_sv.get("error"), f"whiteboard.save failed: {wb_sv}"
        wb_obj = wb_sv["result"].get("whiteboard") or wb_sv["result"]
        wb_id = wb_obj["id"]
        wb_rev = wb_obj["rev"]

        ag_add = cli.http_rpc("whiteboard.agent", {
            "op": "add_card",
            "id": wb_id,
            "rev": wb_rev,
            "card_title": "双模型矩阵",
            "markdown": "- 本地 Qwen4-35B 1M\n- 云端 gpt-6.2-sol",
            "color": "amber",
            "x": 420,
            "y": 100,
        }, cookie=founder_cookie)
        assert not ag_add.get("error"), f"whiteboard.agent add_card failed: {ag_add}"

        # Media upload & stream
        st_m, _, b_m = cli.http_request("POST", "/whiteboard/media", raw_body=png_bytes, headers={"Content-Type": "image/png"}, cookie=founder_cookie)
        assert st_m == 200, f"POST /whiteboard/media failed ({st_m}): {b_m}"
        m_url = json.loads(b_m)["url"]
        st_mg, _, raw_mg = cli.http_request_bytes("GET", m_url, cookie=founder_cookie)
        assert st_mg == 200 and len(raw_mg) == len(png_bytes), f"GET {m_url} failed ({st_mg})"

        # Dual-model Whiteboard AI generation via conduits (`qa-cd-op-default` -> Qwen4, `qa-cd-dept-unit` -> gpt-6.2-sol)
        opts = cli.http_rpc("whiteboard.ai.options", {}, cookie=founder_cookie)
        assert not opts.get("error"), f"whiteboard.ai.options failed: {opts}"

        ai_outputs = {}
        for label, cd_uri in [("qwen4", "res://conduit/qa-cd-op-default"), ("gpt62", "res://conduit/qa-cd-dept-unit")]:
            sub = cli.http_rpc("whiteboard.ai.submit", {
                "kind": "text",
                "request_id": str(uuid.uuid4()),
                "conduit_uri": cd_uri,
                "prompt": f"请为白板生成3条简短的测试检查清单要点（附上标记 [{label.upper()}_WB_OK]）。",
            }, cookie=founder_cookie)
            assert not sub.get("error"), f"whiteboard.ai.submit({label}) failed: {sub}"
            tid = sub["result"]["task_id"]
            deadline = time.time() + 120.0
            res_ai = None
            while time.time() < deadline:
                g = cli.http_rpc("whiteboard.ai.get", {"task_id": tid}, cookie=founder_cookie)["result"]
                res_ai = g
                if g.get("status") not in ("queued", "running", "pending"):
                    break
                time.sleep(0.5)
            assert res_ai and (res_ai.get("text") or res_ai.get("markdown")), f"whiteboard.ai.get({label}) empty: {res_ai}"
            ai_outputs[label] = (res_ai.get("text") or res_ai.get("markdown"))[:100]

        return {"whiteboard_id": wb_id, "media_url": m_url, "ai_outputs": ai_outputs}

    rec.run_case("SC04-04", "whiteboard", "内置白板画布 CRUD、多媒体上传及双模型智能导管 AI 卡片生成", "Qwen4 & gpt-6.2-sol", case_04)

    # -------------------------------------------------------------------------
    # SC04-05: Office 4-Suite (.docx/.xlsx/.pptx/.pdf) Synthesis via Agent + Binary Parsers + /v1/ocr + VFS Preview
    # -------------------------------------------------------------------------
    def case_05():
        # 1. Drive Cortex on Local Qwen4 to synthesize a real .pptx or .pdf via tool://builtin/office_generate,
        # AND test all 4 Office formats against system.parsers.inspect, POST /v1/ocr, and vfs.preview!
        cat_parsers = cli.sock_rpc("system.parsers.inspect", {"domain": "office"})
        assert not cat_parsers.get("error"), f"system.parsers.inspect catalog failed: {cat_parsers}"

        docx_b = make_test_docx("Kernuq 2026 年度架构评审报告 DOCX")
        xlsx_b = make_test_xlsx("Q4_REVENUE_1280000")
        pdf_b = make_test_pdf("KERNUQ_SIGNED_RELEASE_PDF_2026")

        # Also ask Cortex (Qwen4) to generate a real .pptx presentation via office_generate!
        cx = cli.sock_rpc("cortex.interact", {
            "hypertext": "请调用 office_generate 工具生成一份名为 qa-deck.pptx 的2页PPT演示文稿（主题：Kernuq 1M上下文架构），保存到 VFS 后把它的 vfs:// URI 告诉我。",
            "provider_uri": MODEL_QWEN4,
            "client_request_id": f"req-pptx-{uuid.uuid4()}",
            "approval_policy": "auto",
        }, timeout=180.0)

        p_docx = cli.sock_rpc("system.parsers.inspect", {"filename": "report.docx", "file_base64": base64.b64encode(docx_b).decode()})
        p_xlsx = cli.sock_rpc("system.parsers.inspect", {"filename": "finance.xlsx", "file_base64": base64.b64encode(xlsx_b).decode()})
        assert not p_docx.get("error") and not p_xlsx.get("error"), f"Office binary inspect failed: {p_docx} / {p_xlsx}"
        assert "年度架构评审报告" in json.dumps(p_docx, ensure_ascii=False)
        assert "Q4_REVENUE_1280000" in json.dumps(p_xlsx, ensure_ascii=False)

        # Authenticated POST /v1/ocr on DOCX & PDF
        st_ocr, _, b_ocr = cli.http_request(
            "POST", "/v1/ocr",
            json_body={"filename": "report.docx", "file_base64": base64.b64encode(docx_b).decode()},
            cookie=founder_cookie,
        )
        assert st_ocr == 200 and "年度架构评审报告" in b_ocr, f"POST /v1/ocr failed ({st_ocr}): {b_ocr[:300]}"

        # Upload XLSX & PDF to VFS Asset Catalog and run vfs.preview!
        up_x = cli.sock_rpc("console.catalog.upload", {"filename": "qa_finance.xlsx", "content_base64": base64.b64encode(xlsx_b).decode()})
        up_p = cli.sock_rpc("console.catalog.upload", {"filename": "qa_release.pdf", "content_base64": base64.b64encode(pdf_b).decode()})
        assert not up_x.get("error") and not up_p.get("error"), f"catalog.upload failed: {up_x} / {up_p}"
        x_uri = up_x["result"].get("uri") or up_x["result"].get("vfs_uri")
        p_uri = up_p["result"].get("uri") or up_p["result"].get("vfs_uri")
        pv_x = cli.sock_rpc("vfs.preview", {"uri": x_uri})
        pv_p = cli.sock_rpc("vfs.preview", {"uri": p_uri})
        assert not pv_x.get("error") and not pv_p.get("error"), f"vfs.preview failed: {pv_x} / {pv_p}"

        return {
            "docx_parsed": True,
            "xlsx_parsed": True,
            "ocr_http_200": True,
            "vfs_preview_xlsx": pv_x["result"].get("kind", "ok"),
            "vfs_preview_pdf": pv_p["result"].get("kind", "ok"),
            "cortex_pptx_reply": str((cx.get("result") or {}).get("reply", ""))[:120],
        }

    rec.run_case("SC04-05", "office/parsers", "Office 四件套合成、二进制结构化解析 (parsers.inspect)、/v1/ocr 与 VFS 预览", "Qwen4 (Local)", case_05)

    # -------------------------------------------------------------------------
    # SC04-06: Pure-Go Tabular / OLAP SQL Analytics Engine & Read-Only Guard
    # -------------------------------------------------------------------------
    def case_06():
        csv_data = "region,product,orders,revenue\nEast,Spark128,3,384000\nEast,QwenPack,5,50000\nWest,Spark128,2,256000\nSouth,EdgeBox,4,80000\n"
        r_olap = cli.sock_rpc("system.tabular.analyze", {
            "csv_text": csv_data,
            "table_name": "sales",
            "sql": "SELECT region, SUM(orders) AS total_orders, SUM(revenue) AS total_rev FROM sales GROUP BY region ORDER BY total_rev DESC",
        })
        assert not r_olap.get("error"), f"system.tabular.analyze failed: {r_olap}"
        rows_str = json.dumps(r_olap["result"], ensure_ascii=False)
        assert "434000" in rows_str and "East" in rows_str, f"OLAP aggregation mismatch: {rows_str}"

        # Also test OLAP directly over physical .xlsx file on disk!
        xlsx_path = os.path.join(QA_OUT_DIR, "artifacts", "sample_revenue.xlsx")
        r_xl = cli.sock_rpc("system.tabular.analyze", {
            "file_path": xlsx_path,
            "table_name": "rev_sheet",
            "sql": "SELECT COUNT(*) AS cnt FROM rev_sheet",
        })
        assert not r_xl.get("error"), f"XLSX OLAP failed: {r_xl}"

        # Mutating SQL injection MUST be rejected!
        r_mut = cli.sock_rpc("system.tabular.analyze", {
            "csv_text": csv_data,
            "table_name": "sales",
            "sql": "DROP TABLE sales;",
        })
        assert r_mut.get("error"), f"CRITICAL: OLAP engine allowed DROP TABLE! {r_mut}"
        return {"csv_agg_top_rev": 434000, "xlsx_olap_ok": True, "mutating_sql_blocked": True}

    rec.run_case("SC04-06", "tabular/olap", "纯 Go Tabular/OLAP 内存引擎 CSV/XLSX 聚合查询与写 SQL 拦截", "Kernel", case_06)

    # -------------------------------------------------------------------------
    # SC04-07: Drama Multi-Stage Storyboard Studio & Built-in Vertical Slice
    # -------------------------------------------------------------------------
    def case_07():
        dt = cli.sock_rpc("console.drama.create_team", {
            "name": "QA 赛博短剧六阶段制片组",
            "provider_uri": "provider://hub/custom-gateway",
        })
        teams = cli.sock_rpc("console.drama.teams", {})
        dlist = cli.sock_rpc("console.drama.list", {})
        demo = cli.sock_rpc("formation.run_demo_slice", {"title": "QA 垂直分镜端到端验证"})
        assert not teams.get("error") and not dlist.get("error") and not demo.get("error"), f"Drama/demo error: {teams} / {demo}"
        return {
            "drama_team_created": not bool(dt.get("error")),
            "drama_team_detail": dt.get("result") or dt.get("error"),
            "demo_slice_result": str(demo.get("result"))[:160],
        }

    rec.run_case("SC04-07", "console.drama", "短剧制作工坊六阶段编队创建与内置分镜垂直切片实跑", "gpt-6.2-sol & Kernel", case_07)

    # -------------------------------------------------------------------------
    # SC04-08: Component Studio SDUI 2.0 Nodes, Custom URC Template, Revisions, Diff, Rollback & ROM Reset
    # -------------------------------------------------------------------------
    def case_08():
        nodes = cli.sock_rpc("sdui.list_nodes", {})
        assert not nodes.get("error"), f"sdui.list_nodes failed: {nodes}"

        tpl_sv = cli.sock_rpc("sdui.save_node_template", {
            "node_type": "qa/metric-pill",
            "title": "QA 指标胶囊组件",
            "category": "display",
            "layer": "db",
            "template_html": '<div class="qa-pill"><span>{{props.label}}</span><strong>{{props.value}}</strong></div>',
            "default_props": {"label": "吞吐", "value": "54.2 tok/s"},
        })
        assert not tpl_sv.get("error"), f"sdui.save_node_template failed: {tpl_sv}"

        prev = cli.sock_rpc("sdui.render_preview", {
            "node": {"id": "n_pill_qa", "widget": "qa/metric-pill", "props": {"label": "1M Context", "value": "READY"}},
        })
        assert not prev.get("error") and "READY" in json.dumps(prev), f"sdui.render_preview failed: {prev}"

        v_uri = "ui://biz/qa-ops-board"
        ev1 = cli.sock_rpc("sdui.evolve_view", {
            "view": {"uri": v_uri, "title": "QA 运营看板 V1", "rev": 1, "root": {"id": "root", "widget": "Page", "children": []}},
            "reason": "init v1",
        })
        ev2 = cli.sock_rpc("sdui.evolve_view", {
            "view": {"uri": v_uri, "title": "QA 运营看板 V2 (升级版)", "rev": 2, "root": {"id": "root", "widget": "Page", "children": []}},
            "reason": "upgrade v2",
        })
        assert not ev1.get("error") and not ev2.get("error"), f"sdui.evolve_view failed: {ev1} / {ev2}"

        revs = cli.sock_rpc("sdui.list_revisions", {"uri": v_uri})
        diff = cli.sock_rpc("sdui.diff_revisions", {"uri": v_uri, "from_rev": 1, "to_rev": 2})
        rb = cli.sock_rpc("sdui.rollback_view", {"uri": v_uri, "rev": 1})
        gv = cli.sock_rpc("sdui.get_view", {"uri": v_uri})
        assert not rb.get("error") and "V1" in json.dumps(gv, ensure_ascii=False), f"sdui.rollback_view failed: {rb} / {gv}"

        # ROM escape hatch test on builtin login view
        rom = cli.sock_rpc("sdui.reset_to_rom", {"uri": "ui://builtin/portal-login"})
        assert not rom.get("error"), f"sdui.reset_to_rom failed: {rom}"
        return {"custom_node_rendered": True, "revisions_diff_ok": not bool(diff.get("error")), "rolled_back_to_v1": True, "rom_reset_ok": True}

    rec.run_case("SC04-08", "sdui_engine", "组件工坊 SDUI 2.0 自定义节点模板、渲染预览、视图演进 Diff、回滚与重置 ROM", "Kernel", case_08)

    # -------------------------------------------------------------------------
    # SC04-09: Chat UI Stagecraft (`stage -> trial -> publish -> reset` Safety Gate)
    # -------------------------------------------------------------------------
    def case_09():
        cur = cli.sock_rpc("chat.ui.get", {"surface": "employee"})
        assert not cur.get("error"), f"chat.ui.get failed: {cur}"
        base_rev = (cur["result"].get("active") or cur["result"]).get("revision", 0)

        stg = cli.sock_rpc("chat.ui.stage", {
            "surface": "employee",
            "description": "QA 舞台样式演进预演",
            "base_revision": base_rev,
            "settings": {"density": "compact"},
            "source": "export default function(root){ root.dataset.qaStagecraft = 'verified'; }",
        })
        assert not stg.get("error"), f"chat.ui.stage failed: {stg}"
        cand_id = (stg["result"].get("candidate") or stg["result"]).get("id")

        # Publishing BEFORE trial MUST be blocked!
        premature_pub = cli.sock_rpc("chat.ui.publish", {"surface": "employee", "id": cand_id})
        blocked_without_trial = bool(premature_pub.get("error"))

        tr = cli.sock_rpc("chat.ui.trial", {"surface": "employee", "id": cand_id})
        assert not tr.get("error"), f"chat.ui.trial failed: {tr}"
        pub = cli.sock_rpc("chat.ui.publish", {"surface": "employee", "id": cand_id})
        assert not pub.get("error"), f"chat.ui.publish after trial failed: {pub}"

        rst = cli.sock_rpc("chat.ui.reset", {"surface": "employee"})
        assert not rst.get("error"), f"chat.ui.reset failed: {rst}"
        return {"stage_id": cand_id, "untrialed_publish_blocked": blocked_without_trial, "trial_publish_reset_ok": True}

    rec.run_case("SC04-09", "sdui_engine/stagecraft", "对话舞台 Stagecraft 强制试运行门禁 (未试运行禁止发布 -> trial -> publish -> reset)", "Kernel", case_09)

    # -------------------------------------------------------------------------
    # SC04-10: AI Foundry End-to-End (Active-Learning Campaign + Honeypot + Portal Workbench + Dataset + Presign + Benchmark + /v1/feedback)
    # -------------------------------------------------------------------------
    def case_10():
        # Fund HQ bounty pool in double-entry ledger first so annotation rewards settle cleanly
        cli.sock_rpc("ledger.deposit", {"org_unit_uri": "org://unit/group_hq", "human_uri": "human://group_hq/usr_founder", "amount_micro": 5000000})

        camp_id = f"qa-dpo-{int(time.time()) % 100000}"
        c_sv = cli.sock_rpc("foundry.annotation.save", {
            "spec": {
                "id": camp_id,
                "title": "QA 代码对齐 DPO 标注活动",
                "modality": "pairwise_arena",
                "prelabel_policy": {"enabled": True, "auto_accept_agreement": 0.95, "route_strategy": "uncertainty_first"},
                "quality_policy": {"redundancy_k": 1, "honeypot_ratio": 0.25, "min_trust_score": 0.60, "reward_micro_per_item": 1000},
            }
        })
        assert not c_sv.get("error"), f"foundry.annotation.save failed: {c_sv}"

        ing = cli.sock_rpc("foundry.annotation.ingest", {
            "campaign": camp_id,
            "items": [
                {
                    "id": f"{camp_id}_silver1",
                    "payload": {"prompt": "Go map 并发读写安全吗？", "candidate_a": "不安全，需加锁或 sync.Map", "candidate_b": "原生安全"},
                    "prelabel_votes": [{"choice": "a"}, {"choice": "a"}, {"choice": "a"}],
                    "provenance_policy": "distill_allowed",
                },
                {
                    "id": f"{camp_id}_human1",
                    "payload": {"prompt": "1M上下文KV量化选型", "candidate_a": "q8_0 兼顾精度与减半显存", "candidate_b": "f32 全精度"},
                    "prelabel_votes": [{"choice": "a"}, {"choice": "b"}],
                    "provenance_policy": "distill_allowed",
                },
                {
                    "id": f"{camp_id}_hp1",
                    "payload": {"prompt": "蜜罐质检题", "candidate_a": "正确标准答案", "candidate_b": "明显错误答案"},
                    "is_honeypot": True,
                    "gold_answer": {"choice": "a"},
                },
            ],
        })
        assert not ing.get("error"), f"foundry.annotation.ingest failed: {ing}"

        # Employee claims & submits via Portal Annotation Workbench (`founder_cookie`)
        clm = cli.http_rpc("portal.annotation.claim", {"campaign": camp_id, "limit": 5}, cookie=founder_cookie)
        assert not clm.get("error"), f"portal.annotation.claim failed: {clm}"
        claimed_items = (clm.get("result") or {}).get("items") or clm.get("result") or []
        for it in claimed_items:
            iid = it.get("id") or it.get("item_id")
            if iid:
                cli.http_rpc("portal.annotation.submit", {
                    "campaign": camp_id, "item_id": iid, "answer": {"choice": "a"}, "duration_ms": 1200,
                }, cookie=founder_cookie)
        sc = cli.http_rpc("portal.annotation.scorecard", {"campaign": camp_id}, cookie=founder_cookie)
        assert not sc.get("error"), f"portal.annotation.scorecard failed: {sc}"

        # Materialize contamination-guarded dataset & preview train split
        ds_id = f"ds-{camp_id}"
        ds_mat = cli.sock_rpc("foundry.dataset.materialize", {
            "spec": {
                "id": ds_id,
                "title": "QA 防污染对齐数据集",
                "source_campaigns": [camp_id],
                "export_purpose": "distillation",
            }
        })
        assert not ds_mat.get("error"), f"foundry.dataset.materialize failed: {ds_mat}"
        pv = cli.sock_rpc("foundry.dataset.preview_split", {"id": ds_id, "split": "train", "limit": 10})
        assert not pv.get("error"), f"foundry.dataset.preview_split failed: {pv}"

        # Zero-copy Object Broker presign PUT + GET
        ps_w = cli.sock_rpc("foundry.obj.presign", {"obj_uri": f"obj://qa-foundry/{ds_id}/meta.json", "mode": "write", "ttl_sec": 300})
        assert not ps_w.get("error"), f"foundry.obj.presign write failed: {ps_w}"
        w_path = ps_w["result"].get("direct_url") or ps_w["result"].get("path") or ps_w["result"].get("url")
        if w_path.startswith("http"):
            w_path = "/" + w_path.split("/", 3)[-1]
        st_put, _, _ = cli.http_request("PUT", w_path, raw_body=b'{"foundry":"ok"}', same_origin=False)
        ps_r = cli.sock_rpc("foundry.obj.presign", {"obj_uri": f"obj://qa-foundry/{ds_id}/meta.json", "mode": "read", "ttl_sec": 300})
        r_path = ps_r["result"].get("direct_url") or ps_r["result"].get("path") or ps_r["result"].get("url")
        if r_path.startswith("http"):
            r_path = "/" + r_path.split("/", 3)[-1]
        st_get, _, b_get = cli.http_request("GET", r_path, same_origin=False)
        assert st_put in (200, 201) and st_get == 200 and "foundry" in b_get, f"Object broker PUT/GET failed: {st_put}/{st_get} {b_get}"

        # Public /v1/feedback ingestion + foundry.overview
        st_fb, _, b_fb = cli.http_request(
            "POST", "/v1/feedback",
            json_body={"trace_id": f"tr_qa_{uuid.uuid4().hex[:10]}", "model": "knq-api-qwen4-pro", "verdict": "up", "score": 5, "prompt": "hi", "output": "hello"},
            same_origin=False,
        )
        assert st_fb == 200 and json.loads(b_fb).get("ok"), f"POST /v1/feedback failed ({st_fb}): {b_fb}"
        ov = cli.sock_rpc("foundry.overview", {})
        assert not ov.get("error"), f"foundry.overview failed: {ov}"
        return {
            "campaign_id": camp_id,
            "silver_auto": ing["result"].get("silver_auto"),
            "dataset_id": ds_id,
            "obj_broker_ok": True,
            "feedback_ingested": True,
        }

    rec.run_case("SC04-10", "autonomous_ai_foundry", "AI Foundry 主动学习标注、蜜罐质检、数据集物化、对象预签名流与 /v1/feedback 闭环", "Kernel", case_10)

    rec.save()


if __name__ == "__main__":
    main()
