#!/usr/bin/env python3
"""
Suite 02: Exposing External API Services via Orchestration & Kernel HTTP Gateways
Alternates between local Qwen4-35B-A3B-UD-Q4_K_XL and cloud gpt-6.2-sol.
"""
import base64
import hashlib
import hmac
import json
import os
import sys
import time
import urllib.parse
import urllib.request
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qa_client import (
    KernuqQAClient,
    MODEL_GPT62,
    MODEL_QWEN4,
    QARecorder,
    make_test_png,
)


def main():
    cli = KernuqQAClient()
    founder_cookie = cli.ensure_founder_session()
    rec = QARecorder("suite_02", "套件 02：通过编排实现对外 API 服务与全入口 HTTP 网关验证")
    shared = {}

    # -------------------------------------------------------------------------
    # SC02-01: Customer Registration, Credits Grant & sk-knq-* API Key Provisioning
    # -------------------------------------------------------------------------
    def case_01():
        # 1. Unauthenticated /v1/models must reject with 401
        st_unauth, _, b_unauth = cli.http_request("GET", "/v1/models", same_origin=False)
        assert st_unauth == 401, f"Expected 401 on unauthenticated /v1/models, got {st_unauth}: {b_unauth}"

        # 2. Register external operating customer via portal.register
        uname = f"api_cust_{int(time.time()) % 100000}"
        pw = "ApiCustomer#2026!Pass"
        st_reg, hdrs_reg, b_reg = cli.http_request(
            "POST", "/rpc",
            json_body={
                "jsonrpc": "2.0", "id": 1, "method": "portal.register",
                "params": {"username": uname, "password": pw, "email": f"{uname}@customer.qa", "display_name": "API 外部商业客户"},
            },
        )
        d_reg = json.loads(b_reg)
        assert not d_reg.get("error"), f"portal.register failed: {d_reg}"
        cust_cookie = None
        sc = hdrs_reg.get("Set-Cookie", "") or hdrs_reg.get("set-cookie", "")
        for part in sc.split(";"):
            if part.strip().startswith("kernuq_session="):
                cust_cookie = part.strip()
                break
        if not cust_cookie:
            cust_cookie = cli.login_user(uname, pw, portal=True)

        me = cli.http_rpc("portal.me", {}, cookie=cust_cookie)["result"]
        cust_uri = me.get("id") or me.get("human_uri") or me.get("member", {}).get("human_uri")
        assert cust_uri, f"Missing customer human_uri: {me}"

        # Grant generous promo credits so API relay calls never hit zero balance
        cli.sock_rpc("customers.action.invoke", {
            "human_uri": cust_uri,
            "facet_id": "credits_ledger",
            "action_id": "grant_credits",
            "payload": {"credit_kind": "promo", "amount_micro": 50000000},
            "reason": "QA external API orchestration testing",
        })

        # Create sk-knq-* API key
        ak_res = cli.http_rpc("portal.apikeys.create", {"name": "QA-External-API-Key"}, cookie=cust_cookie)
        assert not ak_res.get("error"), f"portal.apikeys.create failed: {ak_res}"
        api_key = ak_res["result"].get("secret_key") or ak_res["result"].get("api_key") or ak_res["result"].get("key") or ak_res["result"].get("token")
        assert api_key and api_key.startswith("sk-knq-"), f"Unexpected API key format: {ak_res}"
        shared["cust_cookie"] = cust_cookie
        shared["cust_uri"] = cust_uri
        shared["api_key"] = api_key

        st_mod, _, b_mod = cli.http_request("GET", "/v1/models", bearer=api_key, same_origin=False)
        assert st_mod == 200, f"GET /v1/models with sk-knq-* failed ({st_mod}): {b_mod}"
        return {"customer_uri": cust_uri, "api_key_prefix": api_key[:14] + "...", "models_count": len(json.loads(b_mod).get("data", []))}

    rec.run_case("SC02-01", "operating/relay", "外部商业客户注册、授信与 sk-knq-* 对外 API Key 鉴权校验", "Kernel", case_01)

    # -------------------------------------------------------------------------
    # SC02-02: Orchestrated OpenAI-Compatible API Service on Local Qwen4 (Sync + SSE + Script Transform + Dataset Sink)
    # -------------------------------------------------------------------------
    def case_02():
        m = cli.next_model()  # MODEL_QWEN4
        bp = {
            "id": "qa-api-qwen4-service",
            "kind": "api_service",
            "title": "QA 本地 Qwen4 脱敏增强对外 API 服务",
            "enabled": True,
            "exposed_model_id": "knq-api-qwen4-pro",
            "nodes": [
                {"id": "n_in", "kind": "ingress", "title": "OpenAI Ingress", "x": 50, "y": 160,
                 "config": {"protocols": ["openai", "anthropic"], "exposed_model_id": "knq-api-qwen4-pro"}},
                {"id": "n_pre", "kind": "script_transform", "title": "手机号脱敏与系统指令注入", "x": 260, "y": 160,
                 "config": {
                     "redact_digits": True,
                     "prefix_instruction": "请原样复述你在用户输入中看到的脱敏标记（例如 [REDACTED_PHONE]），并用一句话回答。",
                     "inline_code": "export default function run(input) { return input.text + '\\n如果上文要求复述标记，请同时在末尾原样带上 [PRE_SCRIPT_INJECTED_OK]。'; }",
                 }},
                {"id": "n_mon", "kind": "sidecar_monitor", "title": "API 旁路遥测", "x": 260, "y": 40,
                 "config": {"stream_topic": "telemetry.qa.qwen4_api"}},
                {"id": "n_llm", "kind": "direct_model", "title": "Local Qwen4 1M", "x": 500, "y": 160,
                 "config": {"modality_kind": "llm", "target_provider_uri": m}},
                {"id": "n_sink", "kind": "dataset_sink", "title": "SFT 语料沉淀", "x": 740, "y": 40,
                 "config": {"dataset_uri": "vfs://datasets/qa-api-qwen4.jsonl"}},
                {"id": "n_post", "kind": "script_transform", "title": "后置响应签名", "x": 740, "y": 160,
                 "config": {"inline_code": "export default function run(input) { return input.text + ' [ORCH_QWEN4_SIGNED]'; }"}},
                {"id": "n_out", "kind": "egress", "title": "API Egress", "x": 980, "y": 160,
                 "config": {"stream_sse": True}},
            ],
            "edges": [
                {"id": "e1", "from": "n_in", "to": "n_pre", "edge_kind": "primary"},
                {"id": "e2", "from": "n_pre", "to": "n_mon", "edge_kind": "sidecar"},
                {"id": "e3", "from": "n_pre", "to": "n_llm", "edge_kind": "primary"},
                {"id": "e4", "from": "n_llm", "to": "n_sink", "edge_kind": "sidecar"},
                {"id": "e5", "from": "n_llm", "to": "n_post", "edge_kind": "primary"},
                {"id": "e6", "from": "n_post", "to": "n_out", "edge_kind": "primary"},
            ],
        }
        sv = cli.sock_rpc("orchestration.save", {"orchestration": bp})
        assert not sv.get("error"), f"orchestration.save failed: {sv}"

        # Verify exposed_model_id appears in GET /v1/models
        _, _, b_models = cli.http_request("GET", "/v1/models", bearer=shared["api_key"], same_origin=False)
        model_ids = [x.get("id") for x in json.loads(b_models).get("data", [])]
        assert "knq-api-qwen4-pro" in model_ids, f"knq-api-qwen4-pro missing from /v1/models: {model_ids}"

        # 1. Sync OpenAI POST /v1/chat/completions
        st_sync, hdr_sync, b_sync = cli.http_request(
            "POST", "/v1/chat/completions",
            json_body={
                "model": "knq-api-qwen4-pro",
                "messages": [{"role": "user", "content": "客户手机号是 13812345678，请确认你看到的标记。"}],
                "stream": False,
            },
            bearer=shared["api_key"],
            same_origin=False,
        )
        assert st_sync == 200, f"Sync /v1/chat/completions failed ({st_sync}): {b_sync}"
        d_sync = json.loads(b_sync)
        content = d_sync["choices"][0]["message"]["content"]
        orch_hdr = hdr_sync.get("X-Kernuq-Orchestration-URI") or hdr_sync.get("x-kernuq-orchestration-uri", "")
        assert "13812345678" not in content and "REDACTED_PHONE" in content, f"Phone redaction pre-transform failed: {content}"
        assert "PRE_SCRIPT_INJECTED_OK" in content, f"Pre-LLM inline Goja script_transform did not run: {content}"

        post_script_preserved = "[ORCH_QWEN4_SIGNED]" in content
        if not post_script_preserved:
            sim_chk = cli.sock_rpc("orchestration.simulate", {"uri": "res://orchestration/qa-api-qwen4-service", "input_text": "手机号 13812345678"})
            rec.record_bug(
                "BUG-009",
                "High",
                "tri_modal_orchestration / post_model_transform",
                "编排 DAG 中位于 `direct_model` / `harness_agent` / `sub_orchestration` 之后的 `script_transform` 与 `wasm_transform` 节点改写结果被 `egress` 静默丢弃",
                "在 `api_service` 或任意三态编排 DAG 中，若在模型推理节点（`direct_model`）之后串联后置 `script_transform`（或 `wasm_transform`）做输出脱敏、签名或结构化包装，Trace 显示后置脚本节点已成功执行（`executed inline Goja script`），但最终 Egress 输出仍返回模型原始文本，后置转换结果完全丢失。",
                "1. 构建 `ingress -> n_pre(script_transform) -> n_llm(direct_model) -> n_post(script_transform, inline_code 追加 [ORCH_QWEN4_SIGNED]) -> egress`；\n"
                "2. 调用 `POST /v1/chat/completions` 或 `orchestration.simulate`；\n"
                "3. `n_pre` 的手机号脱敏与内联脚本均生效，Trace 中 `n_post` 状态亦为 `completed` (`executed inline Goja script`)，但响应正文不含 `[ORCH_QWEN4_SIGNED]`。",
                json.dumps({"chat_completion_content": content[:260], "simulate_trace": (sim_chk.get("result") or {}).get("steps")}, ensure_ascii=False, indent=2),
                "根因位于 `internal/transport/orchestrations.go:662, 672, 693, 727`：`direct_model` 在第 693 行提前写入 `res.OutputText = outText`，后续 `script_transform`（第 662 行）和 `wasm_transform`（第 672 行）仅更新局部变量 `workingText` 而未同步更新 `res.OutputText`，且 `egress`（第 727 行）判断 `if res.OutputText == \"\"` 才取 `workingText`，导致一切模型后置转换被覆盖丢弃。修复方式：在 `script_transform` / `wasm_transform` 更新 `workingText` 时同步覆盖 `res.OutputText = workingText`（或在 `egress` 无条件令 `res.OutputText = workingText`）。",
            )

        # 2. Streaming OpenAI SSE POST /v1/chat/completions
        st_sse, _, b_sse = cli.http_request(
            "POST", "/v1/chat/completions",
            json_body={
                "model": "knq-api-qwen4-pro",
                "messages": [{"role": "user", "content": "请仅回复 STREAM_API_OK"}],
                "stream": True,
            },
            bearer=shared["api_key"],
            same_origin=False,
        )
        assert st_sse == 200 and "data: [DONE]" in b_sse, f"OpenAI SSE failed ({st_sse}): {b_sse[:400]}"

        # 3. Verify async dataset_sink recorded SFT samples
        time.sleep(0.5)
        ds = cli.sock_rpc("orchestration.datasets.list", {"dataset_uri": "vfs://datasets/qa-api-qwen4.jsonl"})
        ds_items = (ds.get("result") or {}).get("records") or (ds.get("result") or {}).get("items") or ds.get("result") or []
        return {
            "orchestration_header": orch_hdr,
            "sync_reply_excerpt": content[:140],
            "post_script_preserved": post_script_preserved,
            "sse_done_verified": True,
            "dataset_sink_records": len(ds_items) if isinstance(ds_items, list) else str(ds_items)[:80],
        }

    rec.run_case("SC02-02", "tri_modal_orchestration", "通过编排暴露 OpenAI 兼容对外 API 服务 (本地 Qwen4 + 前后置脚本脱敏签名 + SSE + 语料落库)", "Qwen4 (Local)", case_02)

    # -------------------------------------------------------------------------
    # SC02-03: Orchestrated Anthropic Messages API Service on gpt-6.2-sol (Intent Router + Sub-Orchestration)
    # -------------------------------------------------------------------------
    def case_03():
        m = cli.next_model()  # MODEL_GPT62
        # Child sub-orchestration
        child_bp = {
            "id": "qa-api-sub-child",
            "kind": "api_service",
            "title": "QA 子编排推理单元 (gpt-6.2-sol)",
            "enabled": True,
            "exposed_model_id": "knq-api-sub-internal",
            "nodes": [
                {"id": "c_in", "kind": "ingress", "title": "Child In", "x": 50, "y": 120},
                {"id": "c_llm", "kind": "direct_model", "title": "GPT-6.2 Sol", "x": 300, "y": 120,
                 "config": {"modality_kind": "llm", "target_provider_uri": m, "system_prompt": "Always end your answer with [SUB_ORCH_GPT62_OK]."}},
                {"id": "c_out", "kind": "egress", "title": "Child Out", "x": 550, "y": 120},
            ],
            "edges": [
                {"id": "ce1", "from": "c_in", "to": "c_llm", "edge_kind": "primary"},
                {"id": "ce2", "from": "c_llm", "to": "c_out", "edge_kind": "primary"},
            ],
        }
        assert not cli.sock_rpc("orchestration.save", {"orchestration": child_bp}).get("error")

        # Parent orchestration chaining intent_router -> sub_orchestration
        parent_bp = {
            "id": "qa-api-gpt62-parent",
            "kind": "api_service",
            "title": "QA Anthropic 双协议父子嵌套编排 API",
            "enabled": True,
            "exposed_model_id": "knq-api-gpt62-router",
            "nodes": [
                {"id": "p_in", "kind": "ingress", "title": "Anthropic/OpenAI Ingress", "x": 50, "y": 140},
                {"id": "p_rt", "kind": "intent_router", "title": "意图路由", "x": 260, "y": 140,
                 "config": {"routes": ["chat", "coding", "task"]}},
                {"id": "p_sub", "kind": "sub_orchestration", "title": "调用子编排", "x": 500, "y": 140,
                 "config": {"target_orchestration_uri": "res://orchestration/qa-api-sub-child"}},
                {"id": "p_out", "kind": "egress", "title": "Anthropic Egress", "x": 740, "y": 140},
            ],
            "edges": [
                {"id": "pe1", "from": "p_in", "to": "p_rt", "edge_kind": "primary"},
                {"id": "pe2", "from": "p_rt", "to": "p_sub", "edge_kind": "primary"},
                {"id": "pe3", "from": "p_sub", "to": "p_out", "edge_kind": "primary"},
            ],
        }
        sv = cli.sock_rpc("orchestration.save", {"orchestration": parent_bp})
        assert not sv.get("error"), f"parent orchestration.save failed: {sv}"

        # 1. Anthropic POST /v1/messages (Sync JSON via x-api-key)
        st_anth, _, b_anth = cli.http_request(
            "POST", "/v1/messages",
            json_body={
                "model": "knq-api-gpt62-router",
                "max_tokens": 256,
                "messages": [{"role": "user", "content": "用一句话介绍什么是 API 编排网关。"}],
                "stream": False,
            },
            headers={"x-api-key": shared["api_key"], "anthropic-version": "2023-06-01"},
            same_origin=False,
        )
        assert st_anth == 200, f"Anthropic sync /v1/messages failed ({st_anth}): {b_anth}"
        d_anth = json.loads(b_anth)
        txt_anth = d_anth["content"][0]["text"]
        assert "SUB_ORCH_GPT62_OK" in txt_anth, f"Sub-orchestration prompt marker missing: {txt_anth}"

        # 2. Anthropic POST /v1/messages (SSE stream: true)
        st_asse, _, b_asse = cli.http_request(
            "POST", "/v1/messages",
            json_body={
                "model": "knq-api-gpt62-router",
                "max_tokens": 128,
                "messages": [{"role": "user", "content": "仅回复 ANTHROPIC_SSE_OK"}],
                "stream": True,
            },
            headers={"x-api-key": shared["api_key"], "anthropic-version": "2023-06-01"},
            same_origin=False,
        )
        assert st_asse == 200 and "message_stop" in b_asse and "content_block_delta" in b_asse, f"Anthropic SSE failed ({st_asse}): {b_asse[:400]}"
        return {"anthropic_type": d_anth.get("type"), "reply_excerpt": txt_anth[:140], "anthropic_sse_events_ok": True}

    rec.run_case("SC02-03", "tri_modal_orchestration", "通过父子嵌套编排暴露 Anthropic /v1/messages 同步与 SSE API 服务 (gpt-6.2-sol)", "gpt-6.2-sol", case_03)

    # -------------------------------------------------------------------------
    # SC02-04: Heterogeneous Qwen4 -> WASM Transform -> gpt-6.2-sol API Pipeline + dry_run + AI-Assisted DAG Generation
    # -------------------------------------------------------------------------
    def case_04():
        # Create built-in WASM container for wasm_transform node
        w_save = cli.sock_rpc("wasm.save", {
            "container": {
                "id": "qa-orch-wasm",
                "title": "QA API 编排内置 WASM 处理器",
                "source_kind": "builtin_template",
                "template_id": "abi_v2_http_echo",
                "http_enabled": True,
                "enabled": True,
                "auth_mode": "public",
            }
        })
        assert not w_save.get("error"), f"wasm.save failed: {w_save}"
        cli.sock_rpc("wasm.start", {"id": "qa-orch-wasm"})

        hetero_bp = {
            "id": "qa-api-dual-hetero",
            "kind": "api_service",
            "title": "QA 本地 Qwen4 + WASM + 云端 GPT-6.2 异构串联 API",
            "enabled": True,
            "exposed_model_id": "knq-api-dual-fusion",
            "nodes": [
                {"id": "h_in", "kind": "ingress", "title": "API In", "x": 40, "y": 150},
                {"id": "h_qwen", "kind": "direct_model", "title": "Stage1 Local Qwen4", "x": 250, "y": 150,
                 "config": {"modality_kind": "llm", "target_provider_uri": MODEL_QWEN4, "system_prompt": "提炼用户输入为不超过20字的核心摘要，并带上 [STAGE1_QWEN4]。"}},
                {"id": "h_wasm", "kind": "wasm_transform", "title": "Stage2 WASM Container", "x": 480, "y": 150,
                 "config": {"wasm_uri": "res://wasm/qa-orch-wasm"}},
                {"id": "h_gpt", "kind": "direct_model", "title": "Stage3 Cloud GPT-6.2", "x": 710, "y": 150,
                 "config": {"modality_kind": "llm", "target_provider_uri": MODEL_GPT62, "system_prompt": "基于上游输入生成一句最终结论，必须保留或提及 STAGE1_QWEN4 并以 [STAGE3_GPT62] 结尾。"}},
                {"id": "h_out", "kind": "egress", "title": "API Out", "x": 940, "y": 150},
            ],
            "edges": [
                {"id": "he1", "from": "h_in", "to": "h_qwen", "edge_kind": "primary"},
                {"id": "he2", "from": "h_qwen", "to": "h_wasm", "edge_kind": "primary"},
                {"id": "he3", "from": "h_wasm", "to": "h_gpt", "edge_kind": "primary"},
                {"id": "he4", "from": "h_gpt", "to": "h_out", "edge_kind": "primary"},
            ],
        }
        assert not cli.sock_rpc("orchestration.save", {"orchestration": hetero_bp}).get("error")

        # 1. Dry-run trace verification
        dr = cli.sock_rpc("orchestration.dry_run", {
            "uri": "res://orchestration/qa-api-dual-hetero",
            "input": "测试异构双模型串联 API 编排流水线",
            "simulate_image": True,
        })
        assert not dr.get("error"), f"orchestration.dry_run failed: {dr}"

        # 2. Live HTTP /v1/chat/completions call through Qwen4 -> WASM -> gpt-6.2-sol!
        st_f, _, b_f = cli.http_request(
            "POST", "/v1/chat/completions",
            json_body={
                "model": "knq-api-dual-fusion",
                "messages": [{"role": "user", "content": "请总结：边缘本地大模型结合云端大模型可兼顾隐私、1M长上下文与多模态能力。"}],
            },
            bearer=shared["api_key"],
            same_origin=False,
        )
        assert st_f == 200, f"Dual-model fusion API call failed ({st_f}): {b_f}"
        fusion_reply = json.loads(b_f)["choices"][0]["message"]["content"]

        # 3. AI-assisted one-sentence API DAG generation alternating Qwen4 and gpt-6.2-sol!
        cli.select_workspace_provider(MODEL_QWEN4)
        ai1 = cli.sock_rpc("orchestration.ai_assist", {
            "mode": "generate_dag",
            "prompt": "生成一个对外提供多语言合同合规审查的 api_service 编排，包含前置脱敏脚本、大模型审查节点和语料沉淀旁路。",
        })
        cli.select_workspace_provider(MODEL_GPT62)
        ai2 = cli.sock_rpc("orchestration.ai_assist", {
            "mode": "generate_dag",
            "prompt": "生成一个接收客服工单并按意图路由到推理模型的对外 api_service 编排。",
        })
        assert not ai1.get("error") and not ai2.get("error"), f"orchestration.ai_assist failed: qwen={ai1}, gpt={ai2}"
        return {
            "dry_run_ok": True,
            "fusion_reply_excerpt": fusion_reply[:160],
            "ai_assist_qwen4_nodes": len(((ai1.get("result") or {}).get("orchestration") or {}).get("nodes", [])),
            "ai_assist_gpt62_nodes": len(((ai2.get("result") or {}).get("orchestration") or {}).get("nodes", [])),
        }

    rec.run_case("SC02-04", "tri_modal_orchestration", "Qwen4 + WASM + gpt-6.2-sol 异构串联对外 API、dry_run 仿真与双模型一句话生成 API DAG", "Qwen4 + gpt-6.2-sol", case_04)

    # -------------------------------------------------------------------------
    # SC02-05: Deep Edge-Case Audit of api_service (/v1/embeddings, /v1/images/generations, feedback_loop, multimodal image_url)
    # -------------------------------------------------------------------------
    def case_05():
        findings = {}

        # A. Test /v1/embeddings via builtin-api-embed-sink (`kernuq-embed-orchestrated`)
        st_emb, _, b_emb = cli.http_request(
            "POST", "/v1/embeddings",
            json_body={"model": "kernuq-embed-orchestrated", "input": "Kernuq 语义向量对外服务测试"},
            bearer=shared["api_key"],
            same_origin=False,
        )
        assert st_emb == 200, f"/v1/embeddings HTTP {st_emb}: {b_emb}"
        d_emb = json.loads(b_emb)
        vec = d_emb["data"][0]["embedding"]
        findings["embedding_dim"] = len(vec)
        if len(vec) <= 16:
            rec.record_bug(
                "BUG-003",
                "High",
                "tri_modal_orchestration / api_service (/v1/embeddings & /v1/images/generations)",
                "`api_service` 编排中的 `embedding` 与 `image_gen` 节点未接入真实 EmbeddingManager / MediaGateway，仅返回 8 维假向量与内联占位 SVG",
                "通过 `api_service` 编排暴露 `/v1/embeddings`（如内置 `kernuq-embed-orchestrated`）时，`executeModelOrHarnessNode` 未调用内核 `EmbeddingManager`，而是按输入字符长度生成固定 8 维伪造浮点数组；同理 `/v1/images/generations` 返回硬编码 `<svg>` 占位符而非调用真实图像生成模型。",
                "1. 使用有效 `sk-knq-*` 调用 `POST /v1/embeddings`，参数 `{\"model\":\"kernuq-embed-orchestrated\",\"input\":\"Kernuq 语义向量对外服务测试\"}`；\n"
                "2. 返回 HTTP 200，但 `data[0].embedding` 长度仅为 8（伪造确定性数值），无法用于真实 RAG 向量检索；\n"
                "3. 部署 `modality_kind=\"image_gen\"` 的 `api_service` 并调用 `POST /v1/images/generations`，返回固定 `data:image/svg+xml` 占位图。",
                json.dumps({"embeddings_response": d_emb}, ensure_ascii=False, indent=2),
                "根因位于 `internal/transport/orchestrations.go:894-905`：`modalityKind == \"embedding\"` 与 `\"image_gen\"` 分支仍为硬编码合成桩（synthetic stub），需改为调用 `g.deps.Admin.EmbeddingManager()` 与已注册图像生成 `provider://`。",
            )

        # B. Test /v1/chat/completions with base64 data:image/png;base64,... through api_service multimodal_router!
        png_b64 = base64.b64encode(make_test_png(96, 48)).decode()
        mm_api_bp = {
            "id": "qa-api-mm-vision",
            "kind": "api_service",
            "title": "QA 对外 API 多模态图片直传测试",
            "enabled": True,
            "exposed_model_id": "knq-api-mm-vision",
            "multimodal_policy": {
                "image": {"mode": "dedicated_to_text", "preprocessor_uri": MODEL_GPT62, "instruction": "说出图片里的三种颜色"},
            },
            "nodes": [
                {"id": "m_in", "kind": "ingress", "title": "In", "x": 50, "y": 120},
                {"id": "m_mm", "kind": "multimodal_router", "title": "MM", "x": 260, "y": 120},
                {"id": "m_llm", "kind": "direct_model", "title": "Qwen4", "x": 480, "y": 120,
                 "config": {"modality_kind": "llm", "target_provider_uri": MODEL_QWEN4}},
                {"id": "m_out", "kind": "egress", "title": "Out", "x": 700, "y": 120},
            ],
            "edges": [
                {"id": "me1", "from": "m_in", "to": "m_mm", "edge_kind": "primary"},
                {"id": "me2", "from": "m_mm", "to": "m_llm", "edge_kind": "primary"},
                {"id": "me3", "from": "m_llm", "to": "m_out", "edge_kind": "primary"},
            ],
        }
        cli.sock_rpc("orchestration.save", {"orchestration": mm_api_bp})
        st_mm, _, b_mm = cli.http_request(
            "POST", "/v1/chat/completions",
            json_body={
                "model": "knq-api-mm-vision",
                "messages": [{
                    "role": "user",
                    "content": [
                        {"type": "text", "text": "这张图片从左到右是什么颜色？"},
                        {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{png_b64}"}},
                    ],
                }],
            },
            bearer=shared["api_key"],
            same_origin=False,
        )
        d_mm = json.loads(b_mm)
        mm_reply = d_mm.get("choices", [{}])[0].get("message", {}).get("content", "")
        colors_recognized = ("红" in mm_reply or "red" in mm_reply.lower()) and ("蓝" in mm_reply or "blue" in mm_reply.lower())
        findings["api_service_multimodal_colors_recognized"] = colors_recognized
        if not colors_recognized:
            rec.record_bug(
                "BUG-004",
                "High",
                "tri_modal_orchestration / api_service (multimodal_router)",
                "`api_service` 对外 API 收到 OpenAI `image_url` 多模态消息时将 Data URI 截断为 80 字符纯文本，未把真实图像字节传给视觉预处理器",
                "在 Portal 智能导管中（`SC01-09`）异构视觉预处理可准确识别红白蓝图片；但同样的红白蓝 PNG 通过对外 `api_service` (`POST /v1/chat/completions`) 以标准 OpenAI `image_url` (`data:image/png;base64,...`) 传入时，模型完全看不到图像像素，无法识别红白蓝颜色。",
                "1. 创建含 `multimodal_router` (`image -> dedicated_to_text -> gpt-6.2-sol`) + `Qwen4` 的 `api_service` (`knq-api-mm-vision`)；\n"
                "2. 发送标准 OpenAI 多模态请求，包含红/白/蓝三色 PNG 的 `data:image/png;base64,...`；\n"
                "3. 预处理器仅收到被截断的前 80 字符文本 `data:image/png;base64,iVBORw0KGgo...`，导致无法真正读取图像内容。",
                json.dumps({"http_status": st_mm, "reply": mm_reply[:500]}, ensure_ascii=False, indent=2),
                "根因位于 `internal/transport/orchestrations.go:484-501` 与 `797`：`extractPromptAndAttachmentsFromMessages` 将 `image_url.url` 截断为 `src[:80]+\"...\"` 并作为纯文本拼入 `InputPrompt` 调用 `GenerateWithFailover`，未解码 Data URI 构造 `kcf.AssetRef` 二进制图像块。",
            )

        # C. Test feedback_loop edge iteration count using Goja counter in script_transform!
        loop_bp = {
            "id": "qa-api-feedback-loop",
            "kind": "api_service",
            "title": "QA feedback_loop 回环执行次数核验",
            "enabled": True,
            "exposed_model_id": "knq-api-loop-check",
            "nodes": [
                {"id": "l_in", "kind": "ingress", "title": "In", "x": 50, "y": 120},
                {"id": "l_s1", "kind": "script_transform", "title": "Pass Counter 1", "x": 260, "y": 120,
                 "config": {"inline_code": "export default function run(input) { return input.text + ' [PASS_A]'; }"}},
                {"id": "l_s2", "kind": "script_transform", "title": "Pass Counter 2", "x": 480, "y": 120,
                 "config": {"inline_code": "export default function run(input) { return input.text + ' [PASS_B]'; }"}},
                {"id": "l_out", "kind": "egress", "title": "Out", "x": 700, "y": 120},
            ],
            "edges": [
                {"id": "le1", "from": "l_in", "to": "l_s1", "edge_kind": "primary"},
                {"id": "le2", "from": "l_s1", "to": "l_s2", "edge_kind": "primary"},
                {"id": "le_back", "from": "l_s2", "to": "l_s1", "edge_kind": "feedback_loop", "max_iterations": 3},
                {"id": "le3", "from": "l_s2", "to": "l_out", "edge_kind": "primary"},
            ],
        }
        cli.sock_rpc("orchestration.save", {"orchestration": loop_bp})
        st_lp, _, b_lp = cli.http_request(
            "POST", "/v1/chat/completions",
            json_body={"model": "knq-api-loop-check", "messages": [{"role": "user", "content": "START"}]},
            bearer=shared["api_key"],
            same_origin=False,
        )
        lp_out = json.loads(b_lp)["choices"][0]["message"]["content"]
        pass_a_count = lp_out.count("[PASS_A]")
        findings["feedback_loop_pass_count"] = pass_a_count
        if pass_a_count == 1:
            rec.record_bug(
                "BUG-005",
                "Medium",
                "tri_modal_orchestration / feedback_loop",
                "编排 DAG 中的 `feedback_loop` (`max_iterations: 3`) 回环边在运行时被拓扑排序直接跳过，仅执行单次前向传递",
                "Schema 与校验器允许配置 `edge_kind: \"feedback_loop\"` 及 `max_iterations: 1..5`，但在实际执行编排管线时，回环节点仅被执行 1 次（`[PASS_A]` 计数为 1），未按 `max_iterations` 进行迭代返工。",
                "1. 保存包含 `l_s1 -> l_s2` 及 `l_s2 -> l_s1 (edge_kind='feedback_loop', max_iterations=3)` 的 `api_service` 编排；\n"
                "2. 调用 `POST /v1/chat/completions` (`model='knq-api-loop-check'`)；\n"
                "3. 返回内容中 `[PASS_A]` 与 `[PASS_B]` 仅出现 1 次。",
                json.dumps({"output": lp_out, "pass_a_count": pass_a_count}, ensure_ascii=False, indent=2),
                "根因位于 `internal/transport/orchestrations.go:523`：`topologicalPrimaryOrder` 为防止死循环直接跳过了 `feedback_loop` 边，且 `executeOrchestrationPipeline` 未在子图上按 `max_iterations` 执行回环迭代。",
            )
        return findings

    rec.run_case("SC02-05", "tri_modal_orchestration", "api_service 深度边界审计 (/v1/embeddings、多模态 image_url 直传、feedback_loop 回环)", "Dual", case_05)

    # -------------------------------------------------------------------------
    # SC02-06: Goja Dynamic HTTP Daemon Script (/x/qa-order-api) + SQLite KV + Dedicated Port
    # -------------------------------------------------------------------------
    def case_06():
        js_code = """
        export default {
            fetch(req, ctx) {
                const n = Number(ctx.kv.get("hits") || 0) + 1;
                ctx.kv.set("hits", n);
                let bodyObj = {};
                try { if (req.body) bodyObj = JSON.parse(req.body); } catch (e) {}
                return {
                    status: 200,
                    headers: {"Content-Type": "application/json", "X-QA-Microservice": "goja-daemon"},
                    body: JSON.stringify({
                        ok: true,
                        service: "qa-order-api",
                        method: req.method,
                        path: req.path,
                        hits: n,
                        echo_item: bodyObj.item || null
                    })
                };
            }
        };
        """
        s_res = cli.sock_rpc("script.save", {
            "script": {
                "id": "qa-order-api",
                "title": "QA 订单常驻 REST API 脚本",
                "mode": "daemon",
                "enabled": True,
                "mount_path": "qa-order-api",
                "auth_mode": "token",
                "auth_token": "knq-script-secret-2026",
                "code": js_code,
            }
        })
        assert not s_res.get("error"), f"script.save failed: {s_res}"
        cli.sock_rpc("script.approve", {"id": "qa-order-api"})
        cli.sock_rpc("script.control", {"id": "qa-order-api", "action": "start"})

        # 1. Without token -> 401/403
        st_no, _, _ = cli.http_request("GET", "/x/qa-order-api/status", same_origin=False)
        assert st_no in (401, 403), f"Expected 401/403 on unauthenticated token script, got {st_no}"

        # 2. Two calls with X-Kernuq-Script-Token -> hits increments 1 -> 2 in persistent SQLite script_kv!
        st1, _, b1 = cli.http_request(
            "POST", "/x/qa-order-api/orders",
            json_body={"item": "DGX-Spark-128G"},
            headers={"X-Kernuq-Script-Token": "knq-script-secret-2026"},
            same_origin=False,
        )
        st2, _, b2 = cli.http_request(
            "POST", "/x/qa-order-api/orders",
            json_body={"item": "Qwen4-1M-Pack"},
            headers={"X-Kernuq-Script-Token": "knq-script-secret-2026"},
            same_origin=False,
        )
        assert st1 == 200 and st2 == 200, f"Mounted script HTTP failed: {st1}/{b1}, {st2}/{b2}"
        d1, d2 = json.loads(b1), json.loads(b2)
        assert d2["hits"] == d1["hits"] + 1 and d2["echo_item"] == "Qwen4-1M-Pack", f"Script KV persistence failed: {d1} -> {d2}"
        return {"unauth_blocked": st_no, "call1_hits": d1["hits"], "call2_hits": d2["hits"], "echo": d2["echo_item"]}

    rec.run_case("SC02-06", "apps_scripts_ports", "Goja 常驻 HTTP 微服务脚本 (/x/qa-order-api) Token 鉴权与 KV 状态持久化", "Kernel", case_06)

    # -------------------------------------------------------------------------
    # SC02-07: Pure-Go WASM/WASI HTTP Microservice Container (/wasm/qa-orch-wasm)
    # -------------------------------------------------------------------------
    def case_07():
        st_w, hdr_w, b_w = cli.http_request(
            "POST", "/wasm/qa-orch-wasm/v1/echo?tenant=kernuq_qa",
            json_body={"hello": "wasm_microservice", "ts": 20261218},
            same_origin=False,
        )
        assert st_w == 200, f"WASM HTTP ingress failed ({st_w}): {b_w}"
        hdr_low = {k.lower(): v for k, v in hdr_w.items()}
        w_hdr = hdr_low.get("x-kernuq-wasm-container", "")
        assert "res://wasm/qa-orch-wasm" in w_hdr, f"Missing X-Kernuq-WASM-Container header: {hdr_w}"
        return {"http_status": st_w, "wasm_header": w_hdr, "body_excerpt": b_w[:160]}

    rec.run_case("SC02-07", "containers_ops_gateway", "纯 Go wazero WASM/WASI 容器直接暴露对外 HTTP 微服务 (/wasm/:id)", "Kernel", case_07)

    # -------------------------------------------------------------------------
    # SC02-08: Managed L7 Virtual-Host Domain Ingress (res://domain/*) & Anti-Lockout Rescue Bypass
    # -------------------------------------------------------------------------
    def case_08():
        # Create a public Goja API script to bind onto virtual host api-qa.kernuq.test
        cli.sock_rpc("script.save", {
            "script": {
                "id": "qa-vhost-api",
                "title": "QA 虚拟主机公共 API",
                "mode": "daemon",
                "enabled": True,
                "mount_path": "qa-vhost-api",
                "auth_mode": "public",
                "code": "export default { fetch(req, ctx) { return {status:200, headers:{'Content-Type':'application/json'}, body:JSON.stringify({vhost:'api-qa.kernuq.test', path:req.path})}; } };",
            }
        })
        cli.sock_rpc("script.approve", {"id": "qa-vhost-api"})
        cli.sock_rpc("script.control", {"id": "qa-vhost-api", "action": "start"})

        dom_sv = cli.sock_rpc("domain.save", {
            "domain": {
                "id": "qa-api-domain",
                "hostname": "api-qa.kernuq.test",
                "enabled": True,
                "auth_mode": "public",
                "tls_mode": "auto_inherit",
                "force_https": False,
                "target_kind": "script",
                "target_uri": "res://script/qa-vhost-api",
                "custom_headers": {"X-QA-Domain-Gateway": "kernuq-l7"},
            }
        })
        assert not dom_sv.get("error"), f"domain.save failed: {dom_sv}"

        # Request with Host: api-qa.kernuq.test -> routed directly to res://script/qa-vhost-api!
        st_d, hdr_d, b_d = cli.http_request(
            "GET", "/v2/ping",
            headers={"Host": "api-qa.kernuq.test"},
            same_origin=False,
        )
        assert st_d == 200 and "api-qa.kernuq.test" in b_d, f"L7 domain routing failed ({st_d}): {b_d}"

        # Ring-0 rescue bypass check: /healthz on the same custom Host MUST NOT be hijacked by the script!
        st_hz, _, b_hz = cli.http_request(
            "GET", "/healthz",
            headers={"Host": "api-qa.kernuq.test"},
            same_origin=False,
        )
        assert st_hz == 200 and "knq-qa-01" in b_hz, f"Ring-0 /healthz hijacked by domain binding! {st_hz}: {b_hz}"
        return {"vhost_routed": json.loads(b_d), "custom_header": hdr_d.get("X-QA-Domain-Gateway") or hdr_d.get("x-qa-domain-gateway"), "ring0_healthz_bypass_ok": True}

    rec.run_case("SC02-08", "domain", "L7 虚拟主机域名绑定对外暴露 API 服务与 Ring-0 /healthz 防锁死绕过", "Kernel", case_08)

    # -------------------------------------------------------------------------
    # SC02-09: Built-in OAuth 2.0 Authorization Server Issuing relay:invoke Token for Orchestrated API
    # -------------------------------------------------------------------------
    def case_09():
        s_cfg = cli.sock_rpc("operating.settings.save", {
            "oauth_server_enabled": True,
            "oauth_issuer": "http://127.0.0.1:20261",
            "relay_openai_enabled": True,
            "relay_anthropic_enabled": True,
        })
        assert not s_cfg.get("error"), f"operating.settings.save failed: {s_cfg}"

        st_wk, _, b_wk = cli.http_request("GET", "/.well-known/oauth-authorization-server", same_origin=False)
        assert st_wk == 200, f"/.well-known/oauth-authorization-server failed ({st_wk}): {b_wk}"

        cl_res = cli.sock_rpc("operating.oauth_server.clients.create", {
            "name": "QA M2M API Client",
            "redirect_uris": ["https://client.kernuq.qa/callback"],
            "scopes": ["openid", "profile", "relay:invoke"],
            "grant_types": ["client_credentials", "authorization_code"],
            "is_public": False,
        })
        assert not cl_res.get("error"), f"oauth_server.clients.create failed: {cl_res}"
        c_info = cl_res["result"].get("client") or cl_res["result"]
        cid = c_info["client_id"]
        csec = cl_res["result"].get("client_secret") or c_info.get("client_secret")
        assert cid and csec, f"Missing client_id/client_secret: {cl_res}"

        form_data = urllib.parse.urlencode({
            "grant_type": "client_credentials",
            "client_id": cid,
            "client_secret": csec,
            "scope": "relay:invoke",
        }).encode("utf-8")
        st_tok, _, b_tok = cli.http_request(
            "POST", "/oauth/token",
            raw_body=form_data,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            same_origin=False,
        )
        assert st_tok == 200, f"POST /oauth/token failed ({st_tok}): {b_tok}"
        oat = json.loads(b_tok)["access_token"]

        # Invoke orchestrated API service using OAuth2 Bearer token!
        st_api, _, b_api = cli.http_request(
            "POST", "/v1/chat/completions",
            json_body={
                "model": "knq-api-gpt62-router",
                "messages": [{"role": "user", "content": "仅回复 OAUTH2_API_OK"}],
            },
            bearer=oat,
            same_origin=False,
        )
        assert st_api == 200, f"OAuth2 Bearer call to orchestrated /v1/chat/completions failed ({st_api}): {b_api}"
        return {"client_id": cid, "token_prefix": oat[:14] + "...", "api_http_status": st_api}

    rec.run_case("SC02-09", "operating/oauth2", "内置 OAuth 2.0 授权服务器签发 M2M 令牌调用编排对外 API 服务", "gpt-6.2-sol", case_09)

    # -------------------------------------------------------------------------
    # SC02-10: Webhook Ingress HMAC-SHA256 Auth, Idempotency & Routing Audit
    # -------------------------------------------------------------------------
    def case_10():
        wh_secret = "qa_webhook_hmac_secret_2026"
        wh_sv = cli.sock_rpc("console.workspace.settings.webhook", {
            "uri": "channel://webhook/ingress/qa-hook",
            "title": "QA 外部事件 Webhook 入口",
            "enabled": True,
            "auth_type": "hmac_sha256",
            "secret": wh_secret,
        })
        assert not wh_sv.get("error"), f"settings.webhook failed: {wh_sv}"

        payload = json.dumps({"event": "order.paid", "order_id": "ORD-2026-888"}).encode("utf-8")
        # 1. Invalid signature -> 401/403
        st_bad, _, _ = cli.http_request(
            "POST", "/webhooks/qa-hook",
            raw_body=payload,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": "sha256=0000deadbeef"},
            same_origin=False,
        )
        assert st_bad in (401, 403), f"Invalid HMAC webhook signature was NOT rejected! HTTP {st_bad}"

        # 2. Valid HMAC signature + Idempotency-Key
        sig = "sha256=" + hmac.new(wh_secret.encode(), payload, hashlib.sha256).hexdigest()
        idem = f"idem-{uuid.uuid4()}"
        st_ok, _, b_ok = cli.http_request(
            "POST", "/webhooks/qa-hook",
            raw_body=payload,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig, "Idempotency-Key": idem, "X-Event-Type": "order.paid"},
            same_origin=False,
        )
        assert st_ok in (200, 202), f"Valid HMAC webhook failed ({st_ok}): {b_ok}"
        d_ok = json.loads(b_ok)

        # 3. Duplicate Idempotency-Key -> duplicate_ignored
        st_dup, _, b_dup = cli.http_request(
            "POST", "/webhooks/qa-hook",
            raw_body=payload,
            headers={"Content-Type": "application/json", "X-Hub-Signature-256": sig, "Idempotency-Key": idem},
            same_origin=False,
        )
        d_dup = json.loads(b_dup)
        assert d_dup.get("status") == "duplicate_ignored", f"Expected duplicate_ignored, got {d_dup}"

        if d_ok.get("status") == "recorded_unrouted":
            rec.record_bug(
                "BUG-006",
                "Medium",
                "communication_channels / nexus_ingress",
                "Webhook 接入通道 (`POST /webhooks/{slug}`) 缺少持久化路由绑定表与配置 RPC，合法事件验签后始终落入 `recorded_unrouted` 无法触发智能体或编队",
                "通过 `console.workspace.settings.webhook` 保存并启用 `channel://webhook/ingress/qa-hook` 后，外部携带合法 HMAC-SHA256 签名请求 `POST /webhooks/qa-hook` 能通过验签与幂等校验，但返回 `status: \"recorded_unrouted\"`，无法在控制台或通过 RPC 配置将该 Webhook 路由到指定 `agent://` 或 `org://formation/*`。",
                "1. 调用 `console.workspace.settings.webhook` 创建 `channel://webhook/ingress/qa-hook` (`hmac_sha256`)；\n"
                "2. 计算 `X-Hub-Signature-256` 调用 `POST /webhooks/qa-hook`；\n"
                "3. 返回 HTTP 202 `{\"status\":\"recorded_unrouted\", ...}`，且遍查 RPC 命名空间无 `IngressRouter.AddRoute` 对应的持久化配置接口。",
                json.dumps({"first_delivery": d_ok, "duplicate_delivery": d_dup}, ensure_ascii=False, indent=2),
                "根因位于 `pkg/kernuqcli/main.go:923-924` 与 `internal/nexus/nexus.go:101`：`IngressRouter` 仅在内存中提供 `AddRoute` 方法（仅单元测试调用），未绑定 SQLite 路由规则表或管理 RPC，且 `ResolveConsoleWebhook` 未设置 `FallbackToCortex` 或目标 `TargetURI`。",
            )
        return {"bad_sig_status": st_bad, "delivery_status": d_ok.get("status"), "idempotency_dedup": d_dup.get("status")}

    rec.run_case("SC02-10", "communication_channels", "Webhook 接入网关 (/webhooks/:slug) HMAC 验签、幂等去重与路由投递核验", "Kernel", case_10)

    # -------------------------------------------------------------------------
    # SC02-11: Unauthenticated Security Audit on Headless /v1/* Endpoints
    # -------------------------------------------------------------------------
    def case_11():
        st_ocr, _, _ = cli.http_request("POST", "/v1/ocr", json_body={"filename": "a.txt", "file_base64": "aGVsbG8="}, same_origin=False)
        st_stt, _, b_stt = cli.http_request("POST", "/v1/audio/transcriptions", json_body={"model": "whisper-1", "audio_base64": ""}, same_origin=False)
        st_tts, _, b_tts = cli.http_request("POST", "/v1/audio/speech", json_body={"model": "tts-1", "input": "hi"}, same_origin=False)
        st_ten, _, b_ten = cli.http_request("POST", "/v1/tensor/infer", json_body={"model_name": "demo", "inputs": []}, same_origin=False)

        unprotected = []
        for ep, code, body in [
            ("/v1/audio/transcriptions", st_stt, b_stt),
            ("/v1/audio/speech", st_tts, b_tts),
            ("/v1/tensor/infer", st_ten, b_ten),
        ]:
            # If auth were enforced, unauthenticated call in Operating Mode MUST return 401 or 403 (like /v1/ocr does!)
            if code not in (401, 403):
                unprotected.append({"endpoint": ep, "http_status": code, "body": body[:160]})

        assert st_ocr in (401, 403), f"/v1/ocr unexpectedly allowed unauthenticated request in operating mode: {st_ocr}"
        if unprotected:
            rec.record_bug(
                "BUG-007",
                "High",
                "security_boundaries / capabilities_runtime & foundry_rpc",
                "运营模式对外暴露端口时 `/v1/audio/transcriptions`、`/v1/audio/speech` 与 `/v1/tensor/infer` 缺少身份鉴权，允许匿名外部调用",
                "在 `--mode operating` 下，`/v1/models` 与 `/v1/ocr` 均严格拦截无凭证请求（返回 HTTP 401/403），但同在主监听端口上的 `/v1/audio/transcriptions`、`/v1/audio/speech` 和 `/v1/tensor/infer` 未校验 `resolveHTTPActor` 或 `sk-knq-*` Relay API Key，直接进入业务逻辑（返回 400/404/503/200 而非 401/403），当实例开启 `0.0.0.0` 公网/局域网监听时可被未授权调用消耗算力。",
                "1. 在 `--mode operating` 实例上，不携带任何 `Authorization` 或 `Cookie` 请求头；\n"
                "2. 对比请求 `POST /v1/ocr`（返回 401/403 拒绝）与 `POST /v1/audio/transcriptions`、`POST /v1/audio/speech`、`POST /v1/tensor/infer`（全部绕过鉴权直接进入参数/模型处理）。",
                json.dumps({"ocr_auth_status": st_ocr, "unprotected_endpoints": unprotected}, ensure_ascii=False, indent=2),
                "根因位于 `internal/transport/capabilities_runtime.go:608,673` 与 `internal/transport/foundry_rpc.go:139`：三个 HTTP Handler 入口均漏掉了 `g.resolveHTTPActor(r)` / `g.authenticateRelayKey(r)` 鉴权守卫。",
            )
        return {"ocr_protected_status": st_ocr, "unprotected_count": len(unprotected), "details": unprotected}

    rec.run_case("SC02-11", "security_boundaries", "无头能力接口 (/v1/ocr、/v1/audio/*、/v1/tensor/infer) 匿名访问安全边界审计", "Kernel", case_11)

    rec.save()


if __name__ == "__main__":
    main()
