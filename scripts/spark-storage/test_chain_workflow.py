"""Exercise the two-stage QA drivers offline. No network, live browser or QA run files."""
import contextlib
import importlib.util
import io
import json
import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent
SCOPE = "kqqa-llm-" + "a" * 16
VAULT = "vault://data/storage/" + SCOPE
PLAN = dict(scope=SCOPE, key="incoming/ffeeddccbb.json",
            invoice=dict(batch="PO-1234ABCD", received=24, damaged=3))
INVOICE = json.dumps(PLAN["invoice"])
FINAL = json.dumps(dict(batch=PLAN["invoice"]["batch"], accepted=21))
ACTOR = "human://group_hq/usr_founder"
TASK = "org://task/formation/frun_0123456789ab"
EVENT = "evt_00112233445566"
SLUG = "kqt-simulated"


def module(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / (name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class OfflineWorkflow(unittest.TestCase):
    def setUp(self):
        wd = tempfile.TemporaryDirectory()
        self.addCleanup(wd.cleanup)
        self.addCleanup(os.chdir, Path.cwd())
        os.chdir(wd.name)
        self.addCleanup(os.umask, os.umask(0o077))
        Path("token").write_text("offline-fixture")
        Path("scope").write_text(SCOPE)
        Path("plan").write_text(json.dumps(PLAN))
        self.write = module("bound-write")
        self.flow = self.write.flow
        self.write.rpc = self.flow.rpc = self.rpc
        self.trace = io.StringIO()
        self.enter(contextlib.redirect_stdout(self.trace))
        self.enter(patch("socket.socket.connect", side_effect=AssertionError("No live network")))
        self.docs, self.graph = {}, None
        self.decision, self.fault = "", ""
        self.args = dict(storage_uri=VAULT, key=self.write.DEST, content=FINAL, content_type="application/json")

    def enter(self, cm):
        cm.__enter__()
        self.addCleanup(cm.__exit__, None, None, None)

    def tearDown(self):
        trace = self.trace.getvalue()
        for secret in ("offline-fixture", VAULT, PLAN["key"]):
            self.assertNotIn(secret, trace)
        for line in trace.splitlines():
            self.assertIs(type(json.loads(line)["ok"]), bool)

    def rpc(self, method, **params):
        # Only the fixture supplies the hidden random key and invoice, never any driver prompt.
        self.assertNotIn(PLAN["key"], str(params))
        self.assertNotIn(PLAN["invoice"]["batch"], str(params))
        if method == "cortex.runtime_profile":
            return dict(node_id="kq-qa-cloudflow")
        if method == "console.workspace.identity.get":
            return dict(actor_uri=ACTOR)
        if method == "console.infra.status":
            return dict(can_manage=True, object_storages=[dict(uri=VAULT)])
        if method == "console.workspace.provider.list":
            return dict(selected="provider://llm/local/qwen4-sim")
        if method == "formation.get" and self.graph:
            return dict(payload_json=json.dumps(self.graph))
        if method == "harness.get_effective" and params["uri"] in self.docs:
            doc = self.docs[params["uri"]]
            if self.fault == "binding":
                doc["capabilities"][0]["vault_refs"] = []
            return dict(doc=doc, current_rev=1)
        if method in ("formation.get", "harness.get_effective"):
            raise self.flow.Failure(method + ".ERR_NOT_FOUND")
        if method == "console.catalog.save_harness":
            self.docs[params["uri"]] = params["doc"]
            return {}
        if method == "formation.deploy":
            self.graph = params["formation"]
            return dict(rev=1)
        if method == "formation.run":
            return dict(task_uri=TASK)
        if method == "formation.run_status":
            state = {"pending": "awaiting_hitl", "rejected": "rejected"}.get(self.decision, "completed")
            stages = [dict(node_id=n["id"], harness_uri=n["harnesses"][0]["uri"],
                           session_uri=f"{TASK}/session/stage_{i+1}_" + n["id"],
                           status=state if i else "completed", output_text=FINAL if i else INVOICE)
                      for i, n in enumerate(self.graph["nodes"])]
            stages[1].update(event_id=EVENT, assignee_uri=ACTOR, resolved_via="web_ui", decision=self.decision)
            return dict(task_uri=TASK, status=state, formation_uri=self.graph["uri"], formation_rev=1,
                        stages=stages, final_output=FINAL, approval_event_id=EVENT,
                        hitl_event=dict(event_id=EVENT, recipient_uri=ACTOR, resolution=dict(decision=self.decision)))
        if method == "session.get_trajectory":
            return self.frames(params["session_uri"])
        if method == "event.list_inbox":
            event = dict(event_id=EVENT, kind="approval", recipient_uri=ACTOR, sender_uri="agent://inst/reviewer",
                         lifecycle_state="PENDING", summary_markdown=self.write.WRITE + " " + json.dumps(self.args))
            if self.decision != "pending":
                event.update(lifecycle_state="RESOLVED", resolved_at_ms=100,
                             resolution=dict(decision=self.decision, resolved_by_human_uri=ACTOR, resolved_via="web_ui"))
            return [event]
        self.fail("Unexpected RPC, including direct approval: " + method)

    def frames(self, sid):
        rows = []

        def add(kind, **payload):
            rows.append(dict(seq_id=len(rows) + 1, created_at_ms=110, aid="reviewer", session_uri=sid,
                             event_type=kind, payload=payload))
        first = sid.endswith("intake")
        add("user_msg", hypertext="start" if first or self.fault == "handoff" else "upstream " + INVOICE)
        if first or not self.decision:
            listing, read = self.flow.TOOLS
            add("tool_call", tool_uri=listing, call_id="1", args=dict(storage_uri=VAULT, prefix="incoming/"))
            add("tool_result", tool_uri=listing, call_id="1",
                result=dict(storage_uri=VAULT, count=1, objects=[dict(key=PLAN["key"])]))
            add("tool_call", tool_uri=read, call_id="2", args=dict(storage_uri=VAULT, key=PLAN["key"]))
            add("tool_result", tool_uri=read, call_id="2", result=dict(key=PLAN["key"], content=INVOICE, truncated=False))
            return rows
        write, read, key = self.write.WRITE, self.write.READ, self.write.DEST
        add("tool_call", tool_uri=write, call_id="3", args=self.args)
        add("hitl_pause", tool_uri=write, event_id=EVENT)
        if self.decision == "approved" or self.fault == "after_rejection":
            add("tool_call", tool_uri=write, call_id="3", args=self.args)
            add("tool_result", tool_uri=write, call_id="3", result=dict(ok=True, object=dict(key=key, size=len(FINAL))))
            if self.fault == "double_write":
                add("tool_result", tool_uri=write, call_id="3", result={})
            add("tool_call", tool_uri=read, call_id="4", args=dict(key=key, storage_uri=VAULT))
            add("tool_result", tool_uri=read, call_id="4",
                result=dict(key=key, content="{}" if self.fault == "changed" else FINAL, truncated=False))
        return rows

    def test_independent_read(self):
        self.assertTrue(self.flow.run(SLUG))

    def test_mismatched_handoff(self):
        self.fault = "handoff"
        self.assertFalse(self.flow.run(SLUG))

    def test_binding_changed(self):
        self.fault = "binding"
        self.assertFalse(self.flow.run(SLUG))
        self.assertIsNone(self.graph)

    def workflow(self, decision, fault=""):
        self.decision = "pending"
        self.assertTrue(self.write.run("start", SLUG))
        ready = json.loads(self.trace.getvalue().splitlines()[-1])
        self.assertEqual((ready["case"], ready["event_id"]), ("awaiting_browser", EVENT))
        self.assertEqual(ready["shadow"]["args_sha256"], self.flow.sha(self.write.canonical(self.args)))
        self.decision, self.fault = decision, fault
        self.assertEqual(self.write.run("inspect", SLUG), not fault)

    def test_approved(self):
        self.workflow("approved")

    def test_minimal_prompt_must_match_during_inspection(self):
        with patch.dict(os.environ, {"KQ_MINIMAL_OUTPUT": "1"}):
            self.workflow("approved")
        with patch.dict(os.environ, {"KQ_MINIMAL_OUTPUT": "0"}):
            with self.assertRaisesRegex(self.flow.Failure, "binding_mismatch"):
                self.write.run("inspect", SLUG)

    def test_rejected(self):
        self.workflow("rejected")

    def test_rejected_but_wrote(self):
        self.workflow("rejected", "after_rejection")

    def test_repeated_write(self):
        self.workflow("approved", "double_write")

    def test_modified_readback(self):
        self.workflow("approved", "changed")

    def test_extra_fields_cannot_be_approved(self):
        self.decision = "pending"
        self.args["content"] = json.dumps(dict(PLAN["invoice"], accepted=21))
        self.assertFalse(self.write.run("start", SLUG))
        self.assertFalse(json.loads(self.trace.getvalue().splitlines()[-1])["payload_match"])

    def offline_http(self, req, **kwargs):
        query = json.loads(req.data)
        method, args = query["method"], query["params"]
        if method == "cortex.runtime_profile":
            reply = dict(result=dict(node_id="kq-qa-cloudflow"))
        elif method == "system.introspect":
            tools = [dict(name=n, tool_uri="tool://builtin/" + n, require_hitl=n == "storage_write")
                     for n in ("kernel_introspect", "storage_read", "storage_write", "storage_list", "storage_presign")]
            reply = dict(result=dict(tools=dict(builtin_tools=tools)))
        else:
            self.assertIn(method, ("vfs.list", "console.catalog.files"))
            rows = [dict(asset_id="a", uri="vfs://asset/uploads/a/file.txt"),
                    dict(asset_id="b", uri="vfs://asset/formations/b.md")]
            uri = args.get("uri")
            if "uri" not in args:
                reply = dict(result=rows)
            elif not uri or not uri.startswith("vfs://") or ".." in uri or "%2e" in uri:
                reply = dict(error=dict(ksp_code="ERR_INVALID_ARGUMENT"))
            else:
                prefix = uri.rstrip("/") + "/"
                reply = dict(result=rows if self.fault == "leak" else [x for x in rows if x["uri"].startswith(prefix)])
        return io.BytesIO(json.dumps(reply).encode())

    def test_catalog(self):
        with patch("urllib.request.urlopen", side_effect=self.offline_http):
            runpy.run_path(str(ROOT / "chain-catalog.py"))
        self.assertEqual(len(self.trace.getvalue().splitlines()), 4)

    def test_vfs_directory_scope(self):
        vfs = module("chain-vfs-list")
        with patch.object(vfs.client, "build_opener") as opener:
            opener.return_value.open.side_effect = self.offline_http
            vfs.main()
            final = json.loads(self.trace.getvalue().splitlines()[-1])
            self.assertEqual((final["case"], final["assets"], final["methods"]), ("complete", 2, 2))
            self.fault = "leak"
            with self.assertRaises(SystemExit):
                vfs.main()


if __name__ == "__main__":
    unittest.main()
