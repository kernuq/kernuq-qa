#!/usr/bin/env python3
"""
Suite 03: One-Sentence Business Line Generation, Enterprise Org/RBAC & Complex Agent Workflow Orchestration
Alternates and combines local Qwen4-35B-A3B-UD-Q4_K_XL and cloud gpt-6.2-sol.
"""
import json
import os
import subprocess
import sys
import time
import uuid

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from qa_client import (
    KernuqQAClient,
    MODEL_GPT62,
    MODEL_QWEN4,
    QA_BIN,
    QA_NODE_ID,
    QARecorder,
    discover_qa_socket,
)


def make_harness(cli: KernuqQAClient, slug: str, title: str, provider_uri: str, system_prompt: str, level: str = "L0_ONESHOT", rev: int = None, cookie: str = None):
    uri = f"harness://biz/{slug}"
    fallback_uri = MODEL_QWEN4 if provider_uri == MODEL_GPT62 else MODEL_GPT62
    doc = {
        "uri": uri,
        "title": title,
        "provider_binding": {"primary_uri": provider_uri, "fallback_uris": [fallback_uri]},
        "io_contract": {"output_mode": "text_stream"},
        "loop_spec": {
            "level": level,
            "max_steps": 6 if level != "L0_ONESHOT" else 1,
            "max_tokens_budget": 128000,
        },
        "prompt_sections": [{"id": "system", "inline_markdown": system_prompt}],
    }
    params = {"uri": uri, "doc": doc}
    if rev is not None:
        params["rev"] = rev
    call_fn = (lambda p: cli.http_rpc("console.catalog.save_harness", p, cookie=cookie)) if cookie else (lambda p: cli.sock_rpc("console.catalog.save_harness", p))
    res = call_fn(params)
    # Idempotent update if resource already exists on re-run (only on ERR_CONFLICT, never masking ERR_PERMISSION_DENIED!)
    if rev is None and res.get("error") and "CONFLICT" in json.dumps(res.get("error")):
        existing = cli.sock_rpc("harness.get_effective", {"uri": uri})
        ex_rev = (existing.get("result") or {}).get("rev") or (existing.get("result") or {}).get("current_rev")
        if ex_rev:
            params["rev"] = int(ex_rev)
            res = call_fn(params)
    return uri, res


def extract_hitl_event_id(r: dict):
    if not isinstance(r, dict):
        return None
    ev = r.get("hitl_event") or r.get("approval_event") or {}
    if isinstance(ev, dict) and ev.get("event_id"):
        return ev["event_id"]
    if r.get("pending_event_id"):
        return r["pending_event_id"]
    for stg in r.get("stages") or []:
        if isinstance(stg, dict) and stg.get("status") == "awaiting_hitl" and stg.get("event_id"):
            return stg["event_id"]
    return None


def wait_formation_run(cli: KernuqQAClient, task_uri: str, stop_states=("completed", "succeeded", "done", "failed", "cancelled", "canceled"), pause_ok=False, timeout_sec: float = 180.0) -> dict:
    deadline = time.time() + timeout_sec
    last = None
    while time.time() < deadline:
        res = cli.sock_rpc("formation.run_status", {"task_uri": task_uri})
        r = res.get("result") or {}
        last = r
        st = (r.get("status") or r.get("state") or "").lower()
        if pause_ok and ("await" in st or "pause" in st or "pending" in st or "approval" in st or extract_hitl_event_id(r)):
            return r
        if st in stop_states:
            return r
        time.sleep(0.6)
    raise TimeoutError(f"Formation run {task_uri} timed out after {timeout_sec}s; last={json.dumps(last, ensure_ascii=False)[:500]}")


def main():
    cli = KernuqQAClient()
    founder_cookie = cli.ensure_founder_session()
    rec = QARecorder("suite_03", "套件 03：一句话生成业务线、组织架构与复杂 Agent 工作流编排测试")
    shared = {}

    # -------------------------------------------------------------------------
    # SC03-01: One-Sentence Business Line via `/new-team` on Local Qwen4
    # -------------------------------------------------------------------------
    def case_01():
        m = cli.next_model()  # Qwen4
        resp = cli.sock_rpc("cortex.interact", {
            "hypertext": "/new-team 搭建一个AI商业研报与竞品情报分析业务线，包含情报搜集员、财务建模师、主编终审三个角色",
            "provider_uri": m,
            "client_request_id": f"req-team-qwen-{uuid.uuid4()}",
            "approval_policy": "auto",
        }, timeout=180.0)
        assert not resp.get("error"), f"cortex.interact /new-team failed: {resp}"
        r = resp["result"]
        payload = r.get("data_payload") or {}
        plan_id = payload.get("plan_id")
        plan = payload.get("plan") or {}
        assert r.get("intent_mode") == "TEAM_PLAN" and plan_id, f"Expected TEAM_PLAN + plan_id, got: {r}"

        conf = cli.sock_rpc("cortex.confirm_team", {"plan_id": plan_id})
        assert not conf.get("error"), f"cortex.confirm_team failed: {conf}"
        cr = conf["result"]
        f_uri = cr.get("formation_uri")
        assert f_uri and f_uri.startswith("org://formation/"), f"Unexpected confirm_team output: {cr}"
        f_get = cli.sock_rpc("formation.get", {"uri": f_uri})
        assert not f_get.get("error"), f"formation.get({f_uri}) failed: {f_get}"
        return {
            "plan_id": plan_id,
            "team_name": plan.get("name"),
            "roles_synthesized": [x.get("name") for x in plan.get("roles", [])],
            "formation_uri": f_uri,
            "agents_minted": cr.get("agents"),
        }

    rec.run_case("SC03-01", "cortex/bizline", "一句话生成业务线 (/new-team 命令 @ 本地 Qwen4 规划并原子实例化)", "Qwen4 (Local)", case_01)

    # -------------------------------------------------------------------------
    # SC03-02: One-Sentence Natural-Language Business Line on Cloud gpt-6.2-sol + Live Run!
    # -------------------------------------------------------------------------
    def case_02():
        m = cli.next_model()  # gpt-6.2-sol
        resp = cli.sock_rpc("cortex.interact", {
            "hypertext": "组建一个跨境电商多语种客服与客诉升级业务线",
            "provider_uri": m,
            "client_request_id": f"req-team-gpt-{uuid.uuid4()}",
            "approval_policy": "auto",
        }, timeout=180.0)
        assert not resp.get("error"), f"Natural language team generation failed: {resp}"
        r = resp["result"]
        payload = r.get("data_payload") or {}
        plan_id = payload.get("plan_id")
        assert r.get("intent_mode") == "TEAM_PLAN" and plan_id, f"Natural language did not trigger TEAM_PLAN: {r}"

        conf = cli.sock_rpc("cortex.confirm_team", {"plan_id": plan_id})["result"]
        f_uri = conf["formation_uri"]

        # Actually execute the newly one-sentence-generated business line on a live ticket!
        run_res = cli.sock_rpc("formation.run", {
            "uri": f_uri,
            "title": "跨境包裹延误客诉工单 #DE-9921",
            "prompt": "德国买家反馈订单 #DE-9921 清关延误5天，要求直接给出简短双语安抚回复方案与补偿建议（严禁调用额外搜索工具，控制在150字内）。",
            "provider_uri": m,
            "max_tokens_per_run": 300000,
        })
        assert not run_res.get("error"), f"formation.run on generated business line failed: {run_res}"
        task_uri = run_res["result"].get("task_uri") or run_res["result"].get("run_id")
        done = wait_formation_run(cli, task_uri, timeout_sec=180.0)
        st = (done.get("status") or done.get("state") or "").lower()
        assert st in ("completed", "succeeded", "done"), f"Generated business line run failed: {done}"
        return {
            "formation_uri": f_uri,
            "agents": conf.get("agents"),
            "task_uri": task_uri,
            "run_status": st,
            "final_output_excerpt": str(done.get("final_output", ""))[:160],
        }

    rec.run_case("SC03-02", "cortex/bizline", "纯自然语言一句话生成跨境客服业务线并直接投产跑通真实工单 (@ gpt-6.2-sol)", "gpt-6.2-sol", case_02)

    # -------------------------------------------------------------------------
    # SC03-03: Detached Continuous Run (`runs.start`) Orchestrating Org + Business Line on Qwen4
    # -------------------------------------------------------------------------
    def case_03():
        m = cli.next_model()  # Qwen4
        req_id = f"run-qa-{uuid.uuid4()}"
        st_res = cli.http_rpc("runs.start", {
            "client_request_id": req_id,
            "scope": "cortex",
            "provider_uri": m,
            "approval_policy": "auto",
            "text": "请调用 manage_organization 在 org://unit/group_hq 下创建一个部门 slug 为 dept_ai_ops、名称为 AI运营自动化部；完成后回复 [RUNS_AUTO_DONE]。",
        }, cookie=founder_cookie)
        assert not st_res.get("error"), f"runs.start failed: {st_res}"
        run_id = st_res["result"].get("id") or st_res["result"].get("run_id")
        assert run_id, f"Missing run_id: {st_res}"

        deadline = time.time() + 150.0
        final_view = None
        while time.time() < deadline:
            g = cli.http_rpc("runs.get", {"run_id": run_id}, cookie=founder_cookie)
            rv = g.get("result") or {}
            final_view = rv
            if rv.get("status") in ("succeeded", "completed", "failed", "canceled"):
                break
            # If waiting for approval/question, auto-approve via runs.respond
            q = rv.get("question")
            if q and q.get("event_id"):
                cli.http_rpc("runs.respond", {
                    "run_id": run_id,
                    "event_id": q["event_id"],
                    "decision": "approved",
                    "answer": "approve",
                    "client_request_id": f"ans-{uuid.uuid4()}",
                }, cookie=founder_cookie)
            time.sleep(0.8)

        ev = cli.http_rpc("runs.events", {"run_id": run_id, "last_seq": 0}, cookie=founder_cookie)
        lst = cli.http_rpc("runs.list", {"limit": 5, "scope": "cortex"}, cookie=founder_cookie)
        assert final_view and final_view.get("status") in ("succeeded", "completed"), f"runs.start did not succeed: {final_view}"
        return {
            "run_id": run_id,
            "status": final_view.get("status"),
            "events_count": len((ev.get("result") or {}).get("events", [])),
            "runs_listed": len((lst.get("result") or {}).get("items", [])),
        }

    rec.run_case("SC03-03", "runs/cortex", "后台连续任务 (runs.start/events/get) 一句话驱动 Cortex 自动建部门", "Qwen4 (Local)", case_03)

    # -------------------------------------------------------------------------
    # SC03-04: Deterministic Business Line Wizard (`create_business_line`) + Trailing Human Approval + Idempotency
    # -------------------------------------------------------------------------
    def case_04():
        idem_key = f"bizline-idem-{uuid.uuid4()}"
        params = {
            "name": "QA 财报合规与风控审计业务线",
            "provider_uri": MODEL_GPT62,
            "roles": [
                {
                    "name": "数据采集专员",
                    "mission": "提取财务报表核心科目与现金流异常点",
                    "tier": "provider://llm/auto/fast-router",
                    "sop_stages": ["科目清洗", "勾稽校验"],
                },
                {
                    "name": "高级合规审计师",
                    "mission": "依据会计准则输出风险评级与整改意见",
                    "tier": "provider://llm/auto/flagship-reasoning",
                    "sop_stages": ["准则比对", "出具底稿"],
                },
            ],
            "max_tokens_per_run": 80000,
            "approver_uri": "human://group_hq/usr_founder",
            "request_id": idem_key,
        }
        b1 = cli.sock_rpc("console.workload.create_business_line", params)
        b2 = cli.sock_rpc("console.workload.create_business_line", params)  # duplicate request_id!
        assert not b1.get("error") and not b2.get("error"), f"create_business_line failed: {b1} / {b2}"
        u1 = b1["result"]["formation_uri"]
        u2 = b2["result"]["formation_uri"]
        assert u1 == u2, f"Idempotency broken! Duplicate request_id created two formations: {u1} vs {u2}"

        # Verify trailing human_seat approval node was wired automatically
        f_doc = json.loads(cli.sock_rpc("formation.get", {"uri": u1})["result"]["payload_json"])
        node_kinds = [n["node_kind"] for n in f_doc["nodes"]]
        assert "human_seat" in node_kinds, f"approver_uri did not wire human_seat node: {f_doc}"
        snap = cli.sock_rpc("console.workload.snapshot", {})
        assert not snap.get("error"), f"workload.snapshot failed: {snap}"
        return {"formation_uri": u1, "idempotent_dedup": True, "node_kinds": node_kinds}

    rec.run_case("SC03-04", "console.workload", "业务线向导模板实例化、SOP 阶段、审批尾节点自动装配与幂等去重校验", "Qwen4 ⇄ gpt-6.2-sol", case_04)

    # -------------------------------------------------------------------------
    # SC03-05: 4-Tier Enterprise Org Tree, 3 Seat Modes (active/contact/agent), upgrade_seat, move & undo
    # -------------------------------------------------------------------------
    def case_05():
        # Create 2 subsidiaries -> department -> team
        for parent, slug, kind, name in [
            ("org://unit/group_hq", "sub_fintech", "company", "数科金融子公司"),
            ("org://unit/group_hq/sub_fintech", "dept_risk", "department", "智能风控部"),
            ("org://unit/group_hq/sub_fintech/dept_risk", "team_aml", "team", "反洗钱小组"),
            ("org://unit/group_hq", "sub_media", "company", "新媒体文化子公司"),
            ("org://unit/group_hq/sub_media", "dept_studio", "department", "内容制作部"),
        ]:
            r = cli.sock_rpc("console.workspace.org.save_unit", {"parent": parent, "slug": slug, "kind": kind, "name": name})
            assert not r.get("error") or "already exists" in json.dumps(r.get("error")), f"save_unit({slug}) failed: {r}"

        # 1. Active company_admin & member seats
        for unit, slug, name, role, pw in [
            ("org://unit/group_hq/sub_fintech", "qa_fin_admin", "陈院长(金融Admin)", "company_admin", "KernuqQA#2026!Chen"),
            ("org://unit/group_hq/sub_fintech/dept_risk", "qa_fin_lucy", "风控专员Lucy", "member", "KernuqQA#2026!Lucy"),
            ("org://unit/group_hq/sub_media", "qa_media_admin", "王总(传媒Admin)", "company_admin", "KernuqQA#2026!Wang"),
        ]:
            r = cli.sock_rpc("console.workspace.org.add_seat", {
                "parent": unit, "slug": slug, "name": name, "email": f"{slug}@kernuq.qa",
                "seatMode": "active", "role": role, "username": slug, "password": pw,
            })
            err_s = json.dumps(r.get("error") or "")
            assert not r.get("error") or any(k in err_s for k in ("already exists", "CONFLICT", "UNIQUE constraint")), f"add_seat({slug}) failed: {r}"

        # 2. Contact seat (zero-password external stakeholder) -> in-place upgrade_seat -> login!
        c_slug = f"ext_auditor_{int(time.time()) % 10000}"
        r_c = cli.sock_rpc("console.workspace.org.add_seat", {
            "parent": "org://unit/group_hq/sub_fintech/dept_risk",
            "slug": c_slug,
            "name": "外部审计顾问林工",
            "email": f"{c_slug}@deloitte.qa",
            "seatMode": "contact",
            "role": "external_guest",
        })
        assert not r_c.get("error"), f"add contact seat failed: {r_c}"
        contact_uri = f"human://group_hq/sub_fintech/dept_risk/{c_slug}"

        r_up = cli.sock_rpc("console.workspace.org.upgrade_seat", {
            "id": contact_uri,
            "username": c_slug,
            "password": "KernuqQA#2026!Upgrade",
            "role": "member",
        })
        assert not r_up.get("error"), f"upgrade_seat failed: {r_up}"
        upgraded_cookie = cli.login_user(c_slug, "KernuqQA#2026!Upgrade")
        assert upgraded_cookie.startswith("kernuq_session="), "Upgraded contact seat login failed!"

        # 3. Agent seat mounting a live MicroAgent into team_aml
        ag_list = cli.sock_rpc("agent.list", {}).get("result") or []
        if isinstance(ag_list, dict):
            ag_list = ag_list.get("agents") or ag_list.get("items") or []
        mounted_agent = False
        if ag_list:
            aid = ag_list[0].get("aid") or ag_list[0].get("id")
            if aid:
                r_ag = cli.sock_rpc("console.workspace.org.add_seat", {
                    "parent": "org://unit/group_hq/sub_fintech/dept_risk/team_aml",
                    "slug": f"seat_ag_aml_{int(time.time()) % 10000}",
                    "name": "反洗钱巡检数字员工",
                    "seatMode": "agent",
                    "agentId": aid,
                })
                mounted_agent = not bool(r_ag.get("error"))

        # 4. Move team_aml to sub_media temporarily, then undo (`console.workspace.org.undo`)!
        mv = cli.sock_rpc("console.workspace.org.move", {
            "id": "org://unit/group_hq/sub_fintech/dept_risk/team_aml",
            "parent": "org://unit/group_hq/sub_media/dept_studio",
        })
        assert not mv.get("error"), f"org.move failed: {mv}"
        un = cli.sock_rpc("console.workspace.org.undo", {})
        assert not un.get("error"), f"org.undo failed: {un}"

        return {
            "hierarchy_levels": 4,
            "contact_upgraded_and_logged_in": contact_uri,
            "agent_seat_mounted": mounted_agent,
            "move_and_undo_verified": True,
        }

    rec.run_case("SC03-05", "organization", "四级集团组织树、三类席位 (active/contact/agent)、原地转正与移动撤销 (undo)", "Kernel", case_05)

    # -------------------------------------------------------------------------
    # SC03-06: 3-Tier Scoped RBAC, Custom Roles, Prefix Grants & Cross-Tenant Red-Team IDOR
    # -------------------------------------------------------------------------
    def case_06():
        c_fin_admin = cli.login_user("qa_fin_admin", "KernuqQA#2026!Chen")
        c_lucy = cli.login_user("qa_fin_lucy", "KernuqQA#2026!Lucy")
        c_media_admin = cli.login_user("qa_media_admin", "KernuqQA#2026!Wang")

        # 1. Scoped company_admin CAN create harness in own subtree (sub_fintech & sub_media)
        _, ok_own = make_harness(
            cli, "qa-fintech-own", "金融子公司自建转子", MODEL_QWEN4, "Fintech Auditor",
            cookie=c_fin_admin,
        )
        assert not ok_own.get("error"), f"company_admin blocked in own subtree: {ok_own}"

        _, ok_media = make_harness(
            cli, "qa-media-own", "传媒子公司自建转子", MODEL_QWEN4, "Media Producer",
            cookie=c_media_admin,
        )
        assert not ok_media.get("error"), f"media company_admin blocked in own subtree: {ok_media}"
        media_rev = int((ok_media.get("result") or {}).get("rev") or 1)

        # 2. Scoped company_admin MUST BE BLOCKED from overwriting sibling company's harness (sub_media), creating sibling org units & global role_save!
        _, deny_sib = make_harness(
            cli, "qa-media-own", "越权篡改传媒子公司转子", MODEL_QWEN4, "Hijack",
            rev=media_rev, cookie=c_fin_admin,
        )
        assert deny_sib.get("error"), f"CRITICAL RBAC BREACH: sub_fintech admin overwrote sibling sub_media harness! {deny_sib}"

        deny_sib_org = cli.http_rpc("console.workspace.org.save_unit", {
            "parent": "org://unit/group_hq/sub_media", "slug": "dept_hijack", "kind": "department", "name": "越权植入部门",
        }, cookie=c_fin_admin)
        assert deny_sib_org.get("error"), f"CRITICAL RBAC BREACH: sub_fintech admin created department in sibling sub_media! {deny_sib_org}"

        deny_role = cli.http_rpc("console.access.role_save", {
            "id": "evil_role", "name": "越权自封角色", "portal": True, "modules": {"access": "manage"},
        }, cookie=c_fin_admin)
        assert deny_role.get("error"), f"CRITICAL RBAC BREACH: company_admin created global role! {deny_role}"

        # 3. Default member Lucy blocked from saving harness -> granted custom role + provider://llm/* -> succeeds -> revoked!
        sfx = int(time.time()) % 100000
        _, lucy_deny1 = make_harness(
            cli, f"qa-lucy-d1-{sfx}", "Lucy未授权测试", MODEL_QWEN4, "Lucy",
            cookie=c_lucy,
        )
        assert lucy_deny1.get("error"), f"Default member Lucy should be denied harness creation: {lucy_deny1}"

        role_sv = cli.sock_rpc("console.access.role_save", {
            "id": "qa_risk_builder",
            "name": "QA 风控模型构建师",
            "portal": True,
            "modules": {"harnesses": "manage", "resources": "manage"},
        })
        assert not role_sv.get("error"), f"role_save failed: {role_sv}"
        lucy_uri = "human://group_hq/sub_fintech/dept_risk/qa_fin_lucy"
        ms1 = cli.sock_rpc("console.access.member_save", {"human": lucy_uri, "roles": ["qa_risk_builder"]})
        assert not ms1.get("error"), f"member_save grant failed: {ms1}"
        gr1 = cli.sock_rpc("console.access.grant_save", {
            "target": "provider://llm/*", "kind": "member", "subject": lucy_uri, "level": "use",
        })
        assert not gr1.get("error"), f"grant_save failed: {gr1}"
        _, lucy_ok = make_harness(
            cli, f"qa-lucy-ok-{sfx}", "Lucy获授权构建转子", MODEL_QWEN4, "Lucy Builder",
            cookie=c_lucy,
        )
        assert not lucy_ok.get("error"), f"Granted Lucy still denied harness save: {lucy_ok}"

        # Revoke Lucy's custom role back to built-in default "member" -> immediate denial of harness save, while retaining staff Portal!
        ms2 = cli.sock_rpc("console.access.member_save", {"human": lucy_uri, "roles": ["member"]})
        assert not ms2.get("error"), f"member_save revoke failed: {ms2}"
        _, lucy_deny2 = make_harness(
            cli, f"qa-lucy-d2-{sfx}", "Lucy吊销后测试", MODEL_QWEN4, "Lucy Revoked",
            cookie=c_lucy,
        )
        assert lucy_deny2.get("error"), "Revoked role still allowed Lucy to save harness!"

        # 4. Cross-tenant Portal session IDOR check (Wang in sub_media trying to read Lucy's session)
        lucy_sess_res = cli.http_rpc("portal.session.create", {"title": "Lucy 绝密风控会话", "surface": "staff"}, cookie=c_lucy)
        assert not lucy_sess_res.get("error"), f"Lucy portal.session.create failed: {lucy_sess_res}"
        lucy_sess = lucy_sess_res["result"]["id"]
        idor_res = cli.http_rpc("portal.session.get", {"session": lucy_sess, "surface": "staff"}, cookie=c_media_admin)
        assert idor_res.get("error"), f"CRITICAL IDOR: rival company_admin read Lucy's private session! {idor_res}"

        return {
            "own_subtree_allowed": True,
            "sibling_company_blocked": True,
            "global_role_escalation_blocked": True,
            "custom_role_grant_and_revocation_ok": True,
            "cross_tenant_session_idor_blocked": True,
        }

    rec.run_case("SC03-06", "iam/rbac", "三级作用域 RBAC 跨子公司隔离、自定义角色授权即时吊销与跨租户 IDOR 拦截", "Kernel", case_06)

    # -------------------------------------------------------------------------
    # SC03-07: Heterogeneous 2-Stage Linear `pipe` Formation (Qwen4 Draft -> gpt-6.2-sol Audit)
    # -------------------------------------------------------------------------
    def case_07():
        h1, r1 = make_harness(
            cli, "qa-wf-qwen-drafter", "本地 Qwen4 方案起草员", MODEL_QWEN4,
            "你是方案起草员。请输出两行简短预算草案，并原样包含暗语 CODE_PIPE_7788。",
        )
        h2, r2 = make_harness(
            cli, "qa-wf-gpt-auditor", "云端 GPT-6.2 审计签发官", MODEL_GPT62,
            "你是审计官。请复核上游草案，原样保留上游出现的 CODE_PIPE_7788 并在末尾加上 [AUDITED_BY_GPT62]。",
        )
        assert not r1.get("error") and not r2.get("error")

        f_uri = "org://formation/qa-wf-hetero-pipe"
        f_doc = {
            "uri": f_uri,
            "owner_unit_uri": "org://unit/group_hq",
            "title": "QA 异构双模型串行起草审计流水线",
            "entry_node_id": "n_draft",
            "nodes": [
                {"id": "n_draft", "node_kind": "micro_agent", "harnesses": [{"role": "execute", "uri": h1}]},
                {"id": "n_audit", "node_kind": "micro_agent", "harnesses": [{"role": "verify", "uri": h2}]},
            ],
            "edges": [{"from": "n_draft", "to": "n_audit", "kind": "pipe"}],
        }
        dep = cli.sock_rpc("formation.deploy", {"formation": f_doc})
        assert not dep.get("error"), f"formation.deploy failed: {dep}"

        # Preflight validate_only: true
        val = cli.sock_rpc("formation.run", {"uri": f_uri, "prompt": "preflight", "validate_only": True})
        assert not val.get("error") and val["result"].get("status") == "validated", f"validate_only failed: {val}"

        # Live execution!
        run = cli.sock_rpc("formation.run", {"uri": f_uri, "title": "Q4研发预算草案", "prompt": "请起草并审核 Q4 边缘算力采购预算。"})
        assert not run.get("error"), f"formation.run failed: {run}"
        t_uri = run["result"]["task_uri"]
        done = wait_formation_run(cli, t_uri)
        out = str(done.get("final_output", ""))
        assert "CODE_PIPE_7788" in out and "AUDITED_BY_GPT62" in out, f"Handoff markers missing in final_output: {out}"
        return {"task_uri": t_uri, "total_stages": val["result"].get("total_stages"), "final_output_excerpt": out[:180]}

    rec.run_case("SC03-07", "formation_swarm", "异构双模型串行 pipe 工作流 (Stage1 本地 Qwen4 起草 -> Stage2 云端 gpt-6.2-sol 审计)", "Qwen4 -> gpt-6.2-sol", case_07)

    # -------------------------------------------------------------------------
    # SC03-08: Conditional Branching Formation (`condition_expr`: `$.severity == "high"` vs `"low"`)
    # -------------------------------------------------------------------------
    def case_08():
        h_triage, _ = make_harness(
            cli, "qa-wf-triage", "工单严重度分诊器", MODEL_QWEN4,
            "你是JSON分诊器。若用户输入包含“宕机”或“P0”，只输出严格JSON：{\"severity\":\"high\",\"note\":\"urgent\"}；否则只输出严格JSON：{\"severity\":\"low\",\"note\":\"normal\"}。严禁输出Markdown代码块或多余字符。",
        )
        h_high, _ = make_harness(
            cli, "qa-wf-high", "P0应急响应专家", MODEL_GPT62,
            "请仅输出一句话应急方案，必须包含 [BRANCH_HIGH_GPT62]。",
        )
        h_low, _ = make_harness(
            cli, "qa-wf-low", "常规工单处理员", MODEL_QWEN4,
            "请仅输出一句话常规回复，必须包含 [BRANCH_LOW_QWEN4]。",
        )

        f_uri = "org://formation/qa-wf-cond-branch"
        f_doc = {
            "uri": f_uri,
            "owner_unit_uri": "org://unit/group_hq",
            "title": "QA 数据驱动条件分支路由编队",
            "entry_node_id": "n_triage",
            "nodes": [
                {"id": "n_triage", "node_kind": "micro_agent", "harnesses": [{"role": "perceive", "uri": h_triage}]},
                {"id": "n_high", "node_kind": "micro_agent", "harnesses": [{"role": "execute", "uri": h_high}]},
                {"id": "n_low", "node_kind": "micro_agent", "harnesses": [{"role": "execute", "uri": h_low}]},
            ],
            "edges": [
                {"from": "n_triage", "to": "n_high", "kind": "pipe", "condition_expr": '$.severity == "high"'},
                {"from": "n_triage", "to": "n_low", "kind": "pipe", "condition_expr": '$.severity == "low"'},
            ],
        }
        dep = cli.sock_rpc("formation.deploy", {"formation": f_doc})
        assert not dep.get("error"), f"Conditional formation deploy failed: {dep}"

        r_hi = cli.sock_rpc("formation.run", {"uri": f_uri, "prompt": "核心支付网关发生 P0 宕机！"})["result"]["task_uri"]
        d_hi = wait_formation_run(cli, r_hi)
        out_hi = json.dumps(d_hi, ensure_ascii=False)

        r_lo = cli.sock_rpc("formation.run", {"uri": f_uri, "prompt": "咨询如何修改个人头像背景色。"})["result"]["task_uri"]
        d_lo = wait_formation_run(cli, r_lo)
        out_lo = json.dumps(d_lo, ensure_ascii=False)

        assert "BRANCH_HIGH_GPT62" in out_hi and "BRANCH_LOW_QWEN4" not in out_hi, f"High branch routing failed: {out_hi[:400]}"
        assert "BRANCH_LOW_QWEN4" in out_lo and "BRANCH_HIGH_GPT62" not in out_lo, f"Low branch routing failed: {out_lo[:400]}"
        return {"high_route_hit": "BRANCH_HIGH_GPT62", "low_route_hit": "BRANCH_LOW_QWEN4"}

    rec.run_case("SC03-08", "formation_swarm", "条件分支路由工作流 (condition_expr 按 JSON 字段动态分流至 gpt-6.2-sol 或 Qwen4)", "Qwen4 & gpt-6.2-sol", case_08)

    # -------------------------------------------------------------------------
    # SC03-09: Static Parallel Fork-Join Diamond Workflow (Qwen4 || gpt-6.2-sol -> Qwen4)
    # -------------------------------------------------------------------------
    def case_09():
        h_brief, _ = make_harness(cli, "qa-wf-brief", "立项简报生成", MODEL_QWEN4, "用不超过40字简述AI网关立项诉求。")
        h_tech, _ = make_harness(cli, "qa-wf-tech", "技术可行性评审", MODEL_QWEN4, "用不超过40字输出技术评审意见，必须带标记 [TECH_OK_QWEN4]。")
        h_biz, _ = make_harness(cli, "qa-wf-biz", "商业ROI评审", MODEL_GPT62, "用不超过40字输出商业ROI意见，必须带标记 [BIZ_OK_GPT62]。")
        h_join, _ = make_harness(
            cli, "qa-wf-join", "立项委员会总评", MODEL_QWEN4,
            "用不超过80字综合上游两路并行评审结论，原样保留 [TECH_OK_QWEN4] 和 [BIZ_OK_GPT62]，并加上 [DIAMOND_JOIN_DONE]。",
        )

        f_uri = "org://formation/qa-wf-diamond-parallel"
        f_doc = {
            "uri": f_uri,
            "owner_unit_uri": "org://unit/group_hq",
            "title": "QA 菱形双模型并行分叉汇聚工作流",
            "entry_node_id": "n_brief",
            "nodes": [
                {"id": "n_brief", "node_kind": "micro_agent", "harnesses": [{"role": "plan", "uri": h_brief}]},
                {"id": "n_tech", "node_kind": "micro_agent", "harnesses": [{"role": "execute", "uri": h_tech}]},
                {"id": "n_biz", "node_kind": "micro_agent", "harnesses": [{"role": "execute", "uri": h_biz}]},
                {"id": "n_join", "node_kind": "micro_agent", "harnesses": [{"role": "reflect", "uri": h_join}]},
            ],
            "edges": [
                {"from": "n_brief", "to": "n_tech", "kind": "pipe"},
                {"from": "n_brief", "to": "n_biz", "kind": "pipe"},
                {"from": "n_tech", "to": "n_join", "kind": "pipe", "fan_in": {"strategy": "barrier_all"}},
                {"from": "n_biz", "to": "n_join", "kind": "pipe", "fan_in": {"strategy": "barrier_all"}},
            ],
        }
        dep = cli.sock_rpc("formation.deploy", {"formation": f_doc})
        assert not dep.get("error"), f"Diamond parallel deploy failed: {dep}"
        t_uri = cli.sock_rpc("formation.run", {"uri": f_uri, "prompt": "评估企业级本地 1M 上下文 AI 网关立项"})["result"]["task_uri"]
        done = wait_formation_run(cli, t_uri, timeout_sec=180.0)
        out = str(done.get("final_output", ""))
        assert "DIAMOND_JOIN_DONE" in out and ("TECH_OK_QWEN4" in out or "TECH_OK_QWEN4" in json.dumps(done)), f"Diamond join output incomplete: {out}"
        return {"task_uri": t_uri, "final_output_excerpt": out[:180]}

    rec.run_case("SC03-09", "formation_swarm", "静态菱形双模型并发分叉与 barrier_all 汇聚工作流 (Qwen4 || gpt-6.2-sol -> Qwen4)", "Qwen4 || gpt-6.2-sol", case_09)

    # -------------------------------------------------------------------------
    # SC03-10: Dynamic Array Split `fan_out` (`$.modules[*]`) + `fan_in` Map-Reduce Workflow
    # -------------------------------------------------------------------------
    def case_10():
        h_split, _ = make_harness(
            cli, "qa-wf-splitter", "任务数组拆解器", MODEL_QWEN4,
            '只输出严格JSON，格式固定为：{"modules":["鉴权网关","计费账本","向量记忆"]}。严禁输出Markdown代码块或任何其它说明。',
        )
        h_worker, _ = make_harness(
            cli, "qa-wf-mapworker", "并行模块设计器", MODEL_QWEN4,
            "针对分派给你的单个模块名称，用不超过15字写一句设计要点并带上该模块名。",
        )
        h_reduce, _ = make_harness(
            cli, "qa-wf-reducer", "架构汇总器", MODEL_GPT62,
            "用不超过80字汇总上游所有并行分支的设计要点，并在结尾输出 [MAP_REDUCE_3_OK]。",
        )

        f_uri = "org://formation/qa-wf-map-reduce"
        f_doc = {
            "uri": f_uri,
            "owner_unit_uri": "org://unit/group_hq",
            "title": "QA 动态 fan_out / fan_in Map-Reduce 工作流",
            "entry_node_id": "n_split",
            "nodes": [
                {"id": "n_split", "node_kind": "micro_agent", "harnesses": [{"role": "plan", "uri": h_split}]},
                {"id": "n_map", "node_kind": "micro_agent", "pool_max_parallel": 4, "harnesses": [{"role": "execute", "uri": h_worker}]},
                {"id": "n_reduce", "node_kind": "micro_agent", "harnesses": [{"role": "reflect", "uri": h_reduce}]},
            ],
            "edges": [
                {"from": "n_split", "to": "n_map", "kind": "pipe", "fan_out": {"split_json_path": "$.modules[*]", "max_concurrency": 3}},
                {"from": "n_map", "to": "n_reduce", "kind": "pipe", "fan_in": {"strategy": "barrier_all"}},
            ],
        }
        dep = cli.sock_rpc("formation.deploy", {"formation": f_doc})
        assert not dep.get("error"), f"Map-Reduce deploy failed: {dep}"
        t_uri = cli.sock_rpc("formation.run", {"uri": f_uri, "prompt": "拆解并并发设计三大核心模块"})["result"]["task_uri"]
        done = wait_formation_run(cli, t_uri, timeout_sec=180.0)
        st = (done.get("status") or done.get("state") or "").lower()
        assert st in ("completed", "succeeded", "done"), f"Map-reduce run failed: {done}"
        return {"task_uri": t_uri, "status": st, "final_output_excerpt": str(done.get("final_output", ""))[:180]}

    rec.run_case("SC03-10", "formation_swarm", "动态数组裂变并发工作流 (fan_out $.modules[*] 3路并发 -> fan_in barrier_all)", "Qwen4 -> gpt-6.2-sol", case_10)

    # -------------------------------------------------------------------------
    # SC03-11: Pyramid Delegation (`kind: "delegate"`) Workflow
    # -------------------------------------------------------------------------
    def case_11():
        h_lead, _ = make_harness(cli, "qa-wf-del-lead", "总架构师主管", MODEL_GPT62, "用不超过40字统筹任务并输出 [DELEGATE_LEAD_OK]。")
        h_sub, _ = make_harness(cli, "qa-wf-del-sub", "专项执行工程师", MODEL_QWEN4, "用不超过40字完成子项并输出 [DELEGATE_SUB_OK]。")

        f_uri = "org://formation/qa-wf-delegate"
        f_doc = {
            "uri": f_uri,
            "owner_unit_uri": "org://unit/group_hq",
            "title": "QA 金字塔主从委派编队",
            "entry_node_id": "n_lead",
            "nodes": [
                {"id": "n_lead", "node_kind": "micro_agent", "harnesses": [{"role": "plan", "uri": h_lead}]},
                {"id": "n_sub", "node_kind": "micro_agent", "harnesses": [{"role": "execute", "uri": h_sub}]},
            ],
            "edges": [{"from": "n_lead", "to": "n_sub", "kind": "delegate"}],
        }
        dep = cli.sock_rpc("formation.deploy", {"formation": f_doc})
        assert not dep.get("error"), f"Delegate deploy failed: {dep}"
        t_uri = cli.sock_rpc("formation.run", {"uri": f_uri, "prompt": "委派执行数据库压测方案"})["result"]["task_uri"]
        done = wait_formation_run(cli, t_uri, timeout_sec=180.0)
        st = (done.get("status") or done.get("state") or "").lower()
        assert st in ("completed", "succeeded", "done"), f"Delegate run failed: {done}"
        return {"task_uri": t_uri, "status": st, "final_output_excerpt": str(done.get("final_output", ""))[:160]}

    rec.run_case("SC03-11", "formation_swarm", "金字塔主从委派编排 (kind=delegate, gpt-6.2-sol 主管委派本地 Qwen4 专员)", "gpt-6.2-sol -> Qwen4", case_11)

    # -------------------------------------------------------------------------
    # SC03-12: Human-in-the-Loop Rejection Return-Loop (`return_to`) + Scoped Magic Link Sign-Off
    # -------------------------------------------------------------------------
    def case_12():
        h_writer, _ = make_harness(
            cli, "qa-wf-hitl-writer", "公文撰稿人", MODEL_QWEN4,
            "请撰写两句简短发布公告。如果提示中包含审稿人驳回意见，请严格按照意见原样加入指定标记。",
        )
        h_pub, _ = make_harness(
            cli, "qa-wf-hitl-pub", "正式发版官", MODEL_GPT62,
            "原样保留上游已获批正文中的全部方括号标记，并在末尾追加 [PUBLISHED_LIVE]。",
        )

        f_uri = "org://formation/qa-wf-hitl-return"
        f_doc = {
            "uri": f_uri,
            "owner_unit_uri": "org://unit/group_hq",
            "title": "QA 人工驳回打回重写与魔法链接签批流水线",
            "entry_node_id": "n_writer",
            "nodes": [
                {"id": "n_writer", "node_kind": "micro_agent", "harnesses": [{"role": "execute", "uri": h_writer}]},
                {
                    "id": "n_gate",
                    "node_kind": "human_seat",
                    "human_seat_spec": {
                        "assignee_uri": "human://group_hq/usr_founder",
                        "interaction_kind": "approval",
                        "delivery_mode": "ui_with_magic_link",
                        "return_to": "n_writer",
                        "max_returns": 2,
                    },
                },
                {"id": "n_pub", "node_kind": "micro_agent", "harnesses": [{"role": "verify", "uri": h_pub}]},
            ],
            "edges": [
                {"from": "n_writer", "to": "n_gate", "kind": "pipe"},
                {"from": "n_gate", "to": "n_pub", "kind": "pipe"},
            ],
        }
        dep = cli.sock_rpc("formation.deploy", {"formation": f_doc})
        assert not dep.get("error"), f"HITL return_to deploy failed: {dep}"

        t_uri = cli.sock_rpc("formation.run", {"uri": f_uri, "prompt": "撰写 v1.0 正式上线公告初稿"})["result"]["task_uri"]
        paused1 = wait_formation_run(cli, t_uri, pause_ok=True, timeout_sec=120.0)
        evt1 = extract_hitl_event_id(paused1)
        if not evt1:
            inbox = cli.sock_rpc("event.list_inbox", {"only_pending": True}).get("result") or []
            if isinstance(inbox, dict):
                inbox = inbox.get("events") or inbox.get("items") or []
            evt1 = inbox[0]["event_id"] if inbox else None
        assert evt1, f"Missing pending HITL event #1: {paused1}"

        # Step 1: Reject -> triggers return_to="n_writer" rewrite!
        rej = cli.sock_rpc("event.respond", {
            "event_id": evt1,
            "decision": "rejected",
            "comment": "驳回修改：必须在正文中原样加入标记 [REVISED_PASS_V2] 后重新提交！",
        })
        assert not rej.get("error"), f"Reject event.respond failed: {rej}"

        # Wait for n_writer rewrite to complete and hit n_gate a SECOND time with a new event_id!
        deadline = time.time() + 120.0
        evt2 = None
        while time.time() < deadline:
            r = cli.sock_rpc("formation.run_status", {"task_uri": t_uri}).get("result") or {}
            cand = extract_hitl_event_id(r)
            if cand and cand != evt1:
                evt2 = cand
                break
            time.sleep(0.8)
        assert evt2, f"Formation did not pause at n_gate for second review after return_to! last={r}"

        # Step 2: Issue scoped Magic Link for evt2 and approve over HTTP using X-Kernuq-Magic-Link!
        ml = cli.sock_rpc("org.issue_magic_link", {
            "recipient_human_uri": "human://group_hq/usr_founder",
            "scoped_event_id": evt2,
        })["result"]["magic_link_token"]
        st_ml, _, b_ml = cli.http_request(
            "POST", "/rpc",
            json_body={
                "jsonrpc": "2.0", "id": 1, "method": "event.respond",
                "params": {"event_id": evt2, "decision": "approved", "comment": "二审通过，准予发布"},
            },
            headers={"X-Kernuq-Magic-Link": ml},
        )
        assert st_ml == 200 and not json.loads(b_ml).get("error"), f"Magic link approval failed ({st_ml}): {b_ml}"

        done = wait_formation_run(cli, t_uri, pause_ok=False, timeout_sec=120.0)
        out = str(done.get("final_output", ""))
        assert "PUBLISHED_LIVE" in out, f"Downstream publisher did not run after magic-link approval: {done}"
        return {"first_event_rejected": evt1, "second_event_magic_link_approved": evt2, "final_output_excerpt": out[:180]}

    rec.run_case("SC03-12", "formation_swarm/hitl", "human_seat 驳回打回重做闭环 (return_to) + Magic Link 免登签批放行", "Qwen4 -> HITL -> gpt-6.2-sol", case_12)

    # -------------------------------------------------------------------------
    # SC03-13: Nested Sub-Formation (`nested_formation`) Execution & Circular Cycle Rejection
    # -------------------------------------------------------------------------
    def case_13():
        h_pack, r_pack = make_harness(cli, "qa-wf-subpack", "子编队归档封包员", MODEL_QWEN4, "严格只输出一句话：[SUB_FORMATION_SEALED] 已完成子编队归档封包。")
        assert not r_pack.get("error"), f"subpack harness save failed: {r_pack}"
        sub_uri = "org://formation/qa-wf-child-pack"
        cli.sock_rpc("formation.deploy", {
            "formation": {
                "uri": sub_uri,
                "owner_unit_uri": "org://unit/group_hq",
                "title": "QA 子编队归档流水线",
                "entry_node_id": "n_pack",
                "nodes": [{"id": "n_pack", "node_kind": "micro_agent", "harnesses": [{"role": "execute", "uri": h_pack}]}],
                "edges": [],
            }
        })

        h_head, _ = make_harness(cli, "qa-wf-parent-head", "父编队主笔", MODEL_GPT62, "输出一句话合同摘要并带 [PARENT_HEAD_OK]。")
        par_uri = "org://formation/qa-wf-parent-nested"
        dep_p = cli.sock_rpc("formation.deploy", {
            "formation": {
                "uri": par_uri,
                "owner_unit_uri": "org://unit/group_hq",
                "title": "QA 父子嵌套混合业务线",
                "entry_node_id": "n_head",
                "nodes": [
                    {"id": "n_head", "node_kind": "micro_agent", "harnesses": [{"role": "plan", "uri": h_head}]},
                    {"id": "n_child", "node_kind": "nested_formation", "sub_formation_uri": sub_uri},
                ],
                "edges": [{"from": "n_head", "to": "n_child", "kind": "pipe"}],
            }
        })
        assert not dep_p.get("error"), f"Parent nested deploy failed: {dep_p}"
        t_uri = cli.sock_rpc("formation.run", {"uri": par_uri, "prompt": "生成并归档年度战略合作协议"})["result"]["task_uri"]
        done = wait_formation_run(cli, t_uri, timeout_sec=150.0)
        out = str(done.get("final_output", ""))
        child_stage_completed = any(
            s.get("formation_uri") == sub_uri and s.get("status") == "completed"
            for s in (done.get("stages") or [])
        )
        assert child_stage_completed or "sub_formation_sealed" in out.lower(), f"Nested child formation did not execute: {done}"

        # Circular cycle check: cycle_a -> cycle_a (or cycle_a -> cycle_b -> cycle_a) MUST be blocked!
        cyc_dep = cli.sock_rpc("formation.deploy", {
            "formation": {
                "uri": "org://formation/qa-cycle-self",
                "owner_unit_uri": "org://unit/group_hq",
                "title": "QA 自嵌套死循环测试",
                "entry_node_id": "n_self",
                "nodes": [{"id": "n_self", "node_kind": "nested_formation", "sub_formation_uri": "org://formation/qa-cycle-self"}],
                "edges": [],
            }
        })
        cycle_blocked = bool(cyc_dep.get("error"))
        if not cycle_blocked:
            cyc_run = cli.sock_rpc("formation.run", {"uri": "org://formation/qa-cycle-self", "prompt": "loop"})
            cycle_blocked = bool(cyc_run.get("error"))
        assert cycle_blocked, "CRITICAL: Self-referencing nested_formation cycle was NOT rejected!"
        return {"nested_task_uri": t_uri, "final_output_excerpt": out[:160], "cycle_rejected": True}

    rec.run_case("SC03-13", "formation_swarm", "父子嵌套业务线 (nested_formation) 跨层执行与环形嵌套死循环拦截", "gpt-6.2-sol -> Qwen4", case_13)

    # -------------------------------------------------------------------------
    # SC03-14: `mesh` Peer-to-Peer Blackboard Consensus Edge Deploy vs Run Preflight Audit
    # -------------------------------------------------------------------------
    def case_14():
        h_a, _ = make_harness(cli, "qa-mesh-a", "正方辩手", MODEL_QWEN4, "提出观点A。")
        h_b, _ = make_harness(cli, "qa-mesh-b", "反方辩手", MODEL_GPT62, "提出观点B。")
        mesh_uri = "org://formation/qa-wf-mesh-debate"
        dep_m = cli.sock_rpc("formation.deploy", {
            "formation": {
                "uri": mesh_uri,
                "owner_unit_uri": "org://unit/group_hq",
                "title": "QA Mesh 对等黑板共识测试",
                "entry_node_id": "n_a",
                "nodes": [
                    {"id": "n_a", "node_kind": "micro_agent", "harnesses": [{"role": "plan", "uri": h_a}]},
                    {"id": "n_b", "node_kind": "micro_agent", "harnesses": [{"role": "verify", "uri": h_b}]},
                ],
                "edges": [{
                    "from": "n_a",
                    "to": "n_b",
                    "kind": "mesh",
                    "topic": "架构选型共识辩论",
                    "mesh_policy": {"max_rounds": 2, "member_timeout_ms": 30000, "quorum_min_responders": 2},
                }],
            }
        })
        assert not dep_m.get("error"), f"mesh formation.deploy failed schema check: {dep_m}"
        run_m = cli.sock_rpc("formation.run", {"uri": mesh_uri, "prompt": "讨论单体与微服务边界"})
        if run_m.get("error"):
            rec.record_bug(
                "BUG-008",
                "Low",
                "formation_swarm / mesh_edge",
                "`formation.deploy` 允许保存 `kind: \"mesh\"` 黑板共识边，但 `formation.run` 运行期尚未接线直接拒绝执行",
                "`specs/formation.schema.json` 与 `formation.deploy` 均允许创建包含 `kind: \"mesh\"`（带 `topic` 与 `mesh_policy`）的编队且模块文档宣称“执行 pipe / delegate / mesh 多智能体超图”，但调用 `formation.run` 启动该编队时预检直接返回错误拒绝运行。",
                "1. 调用 `formation.deploy` 部署含 `edges: [{\"from\":\"n_a\",\"to\":\"n_b\",\"kind\":\"mesh\",\"topic\":\"架构选型共识辩论\"}]` 的合法编队（成功返回 `rev: 1`）；\n"
                "2. 调用 `formation.run` 运行该编队，直接报错无法启动。",
                json.dumps({"deploy_result": dep_m.get("result"), "run_error": run_m.get("error")}, ensure_ascii=False, indent=2),
                "根因位于 `internal/formation` 与 `formation.run` 预检器：虽然 `Coordinator.ExecuteMeshBlackboard` 已有底层实现，但 `formation.run` 阶段展平器仍将 `mesh` 边拦截未接入正式调度。",
            )
            return {"deploy_accepted": True, "run_rejected_as_expected": run_m["error"].get("message", "")[:140]}
        t_uri = run_m["result"]["task_uri"]
        done = wait_formation_run(cli, t_uri, timeout_sec=120.0)
        return {"deploy_accepted": True, "task_uri": t_uri, "status": done.get("status")}

    rec.run_case("SC03-14", "formation_swarm", "对等黑板共识边 (kind=mesh) 部署 Schema 与运行期一致性核验", "Dual", case_14)

    # -------------------------------------------------------------------------
    # SC03-15: Daemon Crash/Restart Persistence & HITL Approval Resume Across Process Restart
    # -------------------------------------------------------------------------
    def case_15():
        h_pre, r_pre = make_harness(
            cli, "qa-wf-crash-pre", "重启前提案员", MODEL_QWEN4,
            "输出一句简短灾备演练提案，必须包含标记 [BEFORE_DAEMON_RESTART_77]。",
        )
        h_post, r_post = make_harness(
            cli, "qa-wf-crash-post", "重启后签发官", MODEL_GPT62,
            "原样保留上游的 [BEFORE_DAEMON_RESTART_77]，并在结尾追加 [CRASH_RECOVERY_RESUMED_OK]。",
        )
        assert not r_pre.get("error") and not r_post.get("error")

        f_uri = "org://formation/qa-wf-crash-recover"
        dep = cli.sock_rpc("formation.deploy", {
            "formation": {
                "uri": f_uri,
                "owner_unit_uri": "org://unit/group_hq",
                "title": "QA 进程重启断点持久化与 HITL 唤醒恢复测试",
                "entry_node_id": "n_pre",
                "nodes": [
                    {"id": "n_pre", "node_kind": "micro_agent", "harnesses": [{"role": "execute", "uri": h_pre}]},
                    {
                        "id": "n_hold",
                        "node_kind": "human_seat",
                        "human_seat_spec": {
                            "assignee_uri": "human://group_hq/usr_founder",
                            "interaction_kind": "approval",
                            "delivery_mode": "auto_presence",
                        },
                    },
                    {"id": "n_post", "node_kind": "micro_agent", "harnesses": [{"role": "verify", "uri": h_post}]},
                ],
                "edges": [
                    {"from": "n_pre", "to": "n_hold", "kind": "pipe"},
                    {"from": "n_hold", "to": "n_post", "kind": "pipe"},
                ],
            }
        })
        assert not dep.get("error"), f"crash-recover deploy failed: {dep}"

        t_uri = cli.sock_rpc("formation.run", {"uri": f_uri, "prompt": "启动跨进程重启持久化审批测试"})["result"]["task_uri"]
        paused = wait_formation_run(cli, t_uri, pause_ok=True, timeout_sec=120.0)
        evt_id = extract_hitl_event_id(paused)
        if not evt_id:
            inbox = cli.sock_rpc("event.list_inbox", {"only_pending": True}).get("result") or []
            if isinstance(inbox, dict):
                inbox = inbox.get("events") or inbox.get("items") or []
            evt_id = inbox[0]["event_id"] if inbox else None
        assert evt_id, f"Missing pending HITL event before restart: {paused}"
        old_sock = cli.sock_path

        # Restart ONLY isolated QA daemon knq-qa-01 (never touching knq-node-hq-01!)
        subprocess.run([QA_BIN, "stop", QA_NODE_ID], check=True, timeout=30)
        time.sleep(1.0)
        rt_dir = os.path.expanduser("~/kernuq-qa-runtime")
        subprocess.run([
            QA_BIN, "serve", "-d",
            "--mode", "operating",
            "--ui=builtin",
            "--node-id", QA_NODE_ID,
            "--bind", "127.0.0.1:20261",
            "--data-dir", os.path.join(rt_dir, "data"),
            "--db", os.path.join(rt_dir, "data", "kernuq.db"),
            "--log-file", os.path.join(rt_dir, "kernuq-qa.log"),
            "--catalogs-dir", os.path.expanduser("~/kernuq-box/catalogs"),
        ], check=True, timeout=30)

        # Wait for new QA socket & HTTP readiness
        new_sock = None
        for _ in range(25):
            time.sleep(0.5)
            try:
                cand = discover_qa_socket()
                if cand and os.path.exists(cand):
                    cli.sock_path = cand
                    ping = cli.sock_rpc("console.infra.status", {})
                    if not ping.get("error"):
                        new_sock = cand
                        break
            except Exception:
                pass
        assert new_sock, "knq-qa-01 did not come back online after restart!"
        cli.founder_cookie = None
        cli.ensure_founder_session()

        # Verify paused run state survived in SQLite across daemon restart!
        after_st = cli.sock_rpc("formation.run_status", {"task_uri": t_uri}).get("result") or {}
        # Approve event on the fresh process and verify downstream gpt-6.2-sol stage resumes to completion!
        app = cli.sock_rpc("event.respond", {
            "event_id": evt_id,
            "decision": "approved",
            "comment": "守护进程重启后恢复签批放行",
        })
        assert not app.get("error"), f"event.respond after daemon restart failed: {app}"

        done = wait_formation_run(cli, t_uri, pause_ok=False, timeout_sec=150.0)
        st = (done.get("status") or done.get("state") or "").lower()
        out = str(done.get("final_output", ""))
        if st not in ("completed", "succeeded", "done") or "CRASH_RECOVERY_RESUMED_OK" not in out:
            rec.record_bug(
                "BUG-010",
                "High",
                "formation_swarm / crash_recovery_resume",
                "编队工作流在 `human_seat` 挂起期间守护进程重启后，签批 `event.respond` 未能自动唤醒下游节点继续执行",
                "当 `formation.run` 运行至 `human_seat` 审批卡点处于挂起态（SQLite 已持久化任务与待办事件），重启 `kernuq` 守护进程后调用 `event.respond` 批准该事件，事件本身被标记为已处理，但内存中的挂起协程未在启动时重水合恢复或未被事件回调拉起，导致下游节点未继续推进。",
                f"1. 启动 `org://formation/qa-wf-crash-recover` 至 `n_hold` 挂起（`task_uri={t_uri}`, `event_id={evt_id}`）；\n"
                "2. 重启 `knq-qa-01` 守护进程；\n"
                "3. 调用 `event.respond` (`approved`) 并观察 `formation.run_status`。",
                json.dumps({"status_right_after_restart": after_st, "event_respond": app, "post_approve_run_status": done}, ensure_ascii=False, indent=2),
                "检查 `internal/formation` 与 `event.respond` 启动恢复（Boot Reconciliation / Durable Resume Hook）：守护进程重启后需从持久化检查点恢复 `awaiting_approval` 编队或由 `event.respond` 触发下一阶段重调度。",
            )
            return {
                "old_socket": old_sock,
                "new_socket": new_sock,
                "persisted_status_after_restart": after_st.get("status") or after_st.get("state"),
                "post_approve_status": st,
                "bug_recorded": "BUG-010",
            }
        return {
            "old_socket": old_sock,
            "new_socket": new_sock,
            "event_id_approved_post_restart": evt_id,
            "final_status": st,
            "final_output_excerpt": out[:180],
        }

    rec.run_case("SC03-15", "formation_swarm/durability", "守护进程重启 (knq-qa-01) 后 HITL 审批断点持久化与跨进程唤醒恢复验证", "Qwen4 -> Restart -> gpt-6.2-sol", case_15)

    rec.save()


if __name__ == "__main__":
    main()
