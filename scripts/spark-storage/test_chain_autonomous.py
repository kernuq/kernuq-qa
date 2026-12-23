"""Offline natural3 creation, natural4 replay and foreign-task rejection."""
import contextlib
import io
import json
import runpy
import sqlite3
import unittest
from pathlib import Path

import chain

QA = runpy.run_path(str(Path(__file__).with_name("inspect-autonomous.py")))
FOUNDER, OWNER = chain.FOUNDER, chain.OWNER
SCOPE = "kqqa-llm-" + "b" * 16
VAULT = "vault://data/storage/" + SCOPE
GRAPH = "org://formation/qafin-173dea"
PLAN = dict(scope=SCOPE, key="incoming/123456789a.json", invoice=dict(batch="PO-FEEDC0DE", received=20, damaged=5))
RESULT = '{"batch":"PO-FEEDC0DE","accepted":15}'
ARGS = dict(key=chain.DST, storage_uri=VAULT, content=RESULT, content_type="application/json")


class AutonomousChainTest(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.db.row_factory = sqlite3.Row
        self.addCleanup(self.db.close)
        self.db.executescript("""
            CREATE TABLE cortex_turn_traces(root_trace_id,model_id,status,dry_run,human_uri,owner_unit_uri,
                                            created_at_ms,input_preview,tool_calls);
            CREATE TABLE cortex_trace_spans(target_uri,ref_task_uri,payload_redacted_json,status,is_mocked,
                is_inherited,seq_order,root_trace_id,span_kind,started_at_ms,ended_at_ms,metrics_json);
            CREATE TABLE org_entities(org_uri,kind,status,meta_json,owner_unit_uri,created_at_ms,title);
            CREATE TABLE session_events(seq_id,event_type,aid,payload_json,owner_unit_uri,created_at_ms,session_uri);
            CREATE TABLE interaction_events(event_id,sender_uri,recipient_human_uri,summary_markdown,event_kind,
                lifecycle_state,resolved_at_ms,org_unit_uri,response_json,resolved_via);
            CREATE TABLE assets(asset_id,owner_unit_uri,title,asset_type,mime_type,byte_size,storage_uri,
                sha256_hash,creator_aid,trace_id,org_uri,meta_json);
        """)
        self.make_task(chain.CREATE_MARKER, 100)

    def make_task(self, marker, clock, waiting=False):
        db, create = self.db, marker == chain.CREATE_MARKER
        root, run = "trc_" + str(clock), f"frun_{clock:012x}"
        task = "org://task/formation/" + run
        event = f"evt_{clock:012x}"
        status = "awaiting_hitl" if waiting else "completed"
        preview = marker + " " + GRAPH + " " + VAULT
        db.execute("INSERT INTO cortex_turn_traces VALUES (?,?,?,?,?,?,?,?,?)",
                   (root, "qwen4-test", "failed", 0, FOUNDER, OWNER, clock, preview, 4 if create else 1))
        if create:
            db.execute("INSERT INTO cortex_turn_traces VALUES ('no_dispatch','qwen4-test','failed',0,?,?,?,?,0)",
                       (FOUNDER, OWNER, clock+10, preview))

        def span(seq, tool, args, result):
            payload = dict(args=args, output=json.dumps(result), output_truncated=False)
            db.execute("""INSERT INTO cortex_trace_spans
                VALUES (?,'',?,'completed',0,0,?,?,'cortex_tool',?,?,'{}')""",
                       ("tool://cortex/manage_" + tool, json.dumps(payload), seq, root, clock+seq, clock+seq+2))

        nodes = []
        meta = dict(task_uri=task, run_id=run, owner_unit_uri=OWNER, requester_uri=FOUNDER,
                    formation_uri=GRAPH, formation_rev=1, definition_revisions={GRAPH: 1},
                    stages=[], source="formation_runner", storage_interactive=True)
        for idx in (1, 2):
            node, role = "n" + str(idx), "harness://biz/qa-" + str(idx)
            nodes.append(dict(id=node, node_kind="micro_agent", harnesses=[dict(uri=role)]))
            sid, aid = task + f"/session/stage_{idx}_{node}", "ag_" + run + "_s" + str(idx)
            tools = [chain.LIST, chain.READ] if idx == 1 else [chain.WRITE, chain.READ]
            provider = "provider://llm/local/qwen4-fixture"
            stage = dict(stage_index=idx, node_id=node, node_kind="micro_agent", formation_uri=GRAPH, formation_rev=1,
                         harness_uri=role, harness_hash="a"*64, harness_rev=1, session_uri=sid,
                         storage_pins={key: VAULT + "|1|example" for key in tools},
                         status="completed" if idx == 1 else status)
            if create:
                caps = [dict(tool_uri=key, vault_refs=[VAULT], require_hitl_approval=key == chain.WRITE) for key in tools]
                span(idx, "harnesses", dict(action="save", uri=role, harness=dict(capabilities=caps),
                     system_prompt="fixture", loop_level="L2_STEERED", primary_provider_uri=provider),
                     dict(uri=role, committed=True, new_revision=1))
            session = dict(formation_uri=GRAPH, harness=role, aid=aid, provider=provider)
            db.execute("INSERT INTO org_entities VALUES (?,'session',?,?,?,?,?)",
                       (sid, stage["status"], json.dumps(session), OWNER, clock+5, "fixture"))

            def step(seq, kind, tool, **payload):
                db.execute("INSERT INTO session_events VALUES (?,?,?,?,?,?,?)",
                           (seq, kind, aid, json.dumps(dict(tool_uri=tool, **payload)), OWNER, clock+seq, sid))
            if idx == 1:
                step(1, "tool_call", chain.LIST, call_id="1", args=dict(prefix="incoming/", storage_uri=VAULT))
                step(2, "tool_result", chain.LIST, call_id="1",
                     result=dict(storage_uri=VAULT, count=1, objects=[dict(key=PLAN["key"])]))
                step(3, "tool_call", chain.READ, call_id="2", args=dict(storage_uri=VAULT, key=PLAN["key"]))
                step(4, "tool_result", chain.READ, call_id="2",
                     result=dict(key=PLAN["key"], content=json.dumps(PLAN["invoice"]), truncated=False))
            else:
                stage.update(event_id=event, assignee_uri=FOUNDER)
                step(5, "tool_call", chain.WRITE, call_id="3", args=ARGS)
                step(6, "hitl_pause", chain.WRITE, event_id=event)
                if waiting:
                    meta["approval_event"] = event
                else:
                    stage.update(decision="approved", resolved_via="web_ui")
                    step(7, "tool_call", chain.READ, call_id="4", args=dict(storage_uri=VAULT, key=chain.DST))
                db.execute("INSERT INTO interaction_events VALUES (?,?,?,?,'approval',?,?,?,?,?)",
                           (event, "agent://inst/" + aid, FOUNDER, chain.WRITE + " " + json.dumps(ARGS),
                            "PENDING" if waiting else "RESOLVED", 0 if waiting else clock+6, OWNER,
                            None if waiting else json.dumps(dict(decision="approved", resolved_by_human_uri=FOUNDER)),
                            None if waiting else "web_ui"))
            meta["stages"].append(stage)
        if create:
            graph = dict(uri=GRAPH, entry_node_id="n1", nodes=nodes, edges=[dict(kind="pipe", to="n2", **{"from":"n1"})])
            span(3, "formations", dict(action="deploy", uri=GRAPH, formation=graph),
                 dict(committed=True, new_revision=1, rev=1, uri=GRAPH))
        span(4, "formations", dict(action="run", uri=GRAPH),
             dict(task_uri=task, run_id=run, formation_uri=GRAPH, formation_rev=1))
        if not waiting:
            meta.update(final_asset_id="ast_" + run, final_output=RESULT)
            key = "asset/formations/" + run + ".md"
            md = ("# QA\n\n- **Formation**: `" + GRAPH + "`\n- **Task**: `" + task + "`\n\n---\n\n" + RESULT).encode()
            db.execute("INSERT INTO assets VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                       (meta["final_asset_id"], OWNER, "QA", "document", "text/markdown", len(md),
                        "vfs://" + key, chain.digest(md), "formation/" + run, "trc_" + run, task,
                        json.dumps(dict(formation_uri=GRAPH))))
        db.execute("INSERT INTO org_entities VALUES (?,'task',?,?,?,?,?)",
                   (task, status, json.dumps(meta), OWNER, clock+5, "QA"))

    def test_bound_receipts(self):
        self.assertEqual(len(chain.manifest(self.db, SCOPE, "unused")), 1)
        self.make_task(chain.REUSE_MARKER, 200)
        self.assertEqual(len(chain.manifest(self.db, SCOPE, "unused")), 2)
        with self.assertRaises(chain.GuardError):
            chain.manifest(self.db, "kqqa-llm-" + "d"*16, "unused")

    def test_reuse_waits_for_matching_browser(self):
        self.make_task(chain.REUSE_MARKER, 200, waiting=True)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            QA["inspect"](self.db, chain.REUSE_MARKER, SCOPE, PLAN)
        lines = [json.loads(x) for x in buf.getvalue().splitlines()]
        self.assertTrue(next(x for x in lines if x["case"] == "formation")["reused"])
        self.assertEqual(lines[-1]["case"], "awaiting_browser")
        self.assertEqual(lines[-1]["shadow"]["args_sha256"], QA["sha"](QA["encode"](ARGS)))
        self.db.execute("UPDATE interaction_events SET summary_markdown='{}' WHERE lifecycle_state='PENDING'")
        with self.assertRaises(QA["Stop"]), contextlib.redirect_stdout(io.StringIO()):
            QA["inspect"](self.db, chain.REUSE_MARKER, SCOPE, PLAN)

    def test_unknown_or_changed_origin_never_enters_manifest(self):
        self.make_task(chain.REUSE_MARKER, 200)
        for change in (
            "UPDATE cortex_turn_traces SET human_uri='other'",
            "UPDATE cortex_turn_traces SET dry_run=1",
            "UPDATE cortex_turn_traces SET input_preview='[QA-other]' WHERE root_trace_id='trc_200'",
            "UPDATE cortex_turn_traces SET tool_calls=1 WHERE root_trace_id='no_dispatch'",
            "UPDATE cortex_trace_spans SET is_mocked=1 WHERE seq_order=3",
            "UPDATE cortex_trace_spans SET is_inherited=1 WHERE seq_order=4",
            "UPDATE cortex_trace_spans SET ended_at_ms=1 WHERE root_trace_id='trc_200'",
            "DELETE FROM cortex_trace_spans WHERE seq_order=1",
            "UPDATE org_entities SET meta_json=json_set(meta_json,'$.formation_rev',2) WHERE kind='task'",
            "UPDATE org_entities SET meta_json=json_set(meta_json,'$.stages[0].harness_uri','other') WHERE kind='task'",
            "UPDATE org_entities SET meta_json=json_set(meta_json,'$.harness','other') WHERE kind='session'",
            "UPDATE session_events SET owner_unit_uri='other'",
            "UPDATE session_events SET payload_json=json_set(payload_json,'$.args.storage_uri','other')",
            "UPDATE interaction_events SET resolved_via='other'",
            "DELETE FROM interaction_events",
            "UPDATE assets SET storage_uri='vfs://asset/other'",
        ):
            with self.subTest(change=change):
                self.db.execute("SAVEPOINT tamper")
                self.db.execute(change)
                with self.assertRaises(chain.GuardError):
                    chain.manifest(self.db, SCOPE, "unused")
                self.db.execute("ROLLBACK TO tamper")
                self.db.execute("RELEASE tamper")

    def test_resume_can_only_observe_original_dispatch(self):
        self.make_task(chain.REUSE_MARKER, 200)
        db = self.db
        db.execute("UPDATE cortex_turn_traces SET status='waiting_dependency' WHERE root_trace_id='trc_200'")
        db.execute("""INSERT INTO cortex_turn_traces SELECT 'resume',model_id,'completed',dry_run,
            human_uri,owner_unit_uri,300,input_preview,2 FROM cortex_turn_traces WHERE root_trace_id='trc_200'""")
        task = "org://task/formation/frun_0000000000c8"
        for i, (tool, args) in enumerate([("manage_formations", dict(action="run_status", task_uri=task)),
                                          ("todo_write", dict(todos=[]))]):
            db.execute("""INSERT INTO cortex_trace_spans VALUES (?,'',?,'completed',0,0,?,'resume',
                'cortex_tool',310,312,'{}')""", ("tool://cortex/" + tool, json.dumps(dict(args=args)), i))
        self.assertEqual(len(chain.manifest(db, SCOPE, "unused")), 2)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(QA["trace"](db, chain.REUSE_MARKER)[0]["task_uri"], task)
        for tool, args in [("manage_formations", dict(action="run_status", task_uri=task + "-foreign")),
                           ("manage_formations", dict(action="run", uri=GRAPH)),
                           ("manage_formations", dict(action="deploy", uri=GRAPH)),
                           ("manage_harnesses", dict(action="save")),
                           ("manage_vfs_and_assets", dict(action="write_text"))]:
            with self.subTest(tool=tool, action=args["action"]):
                db.execute("""UPDATE cortex_trace_spans SET target_uri=?,payload_redacted_json=?
                    WHERE root_trace_id='resume' AND seq_order=0""", ("tool://cortex/" + tool, json.dumps(dict(args=args))))
                with self.assertRaises(chain.GuardError):
                    chain.manifest(db, SCOPE, "unused")


if __name__ == "__main__":
    unittest.main()
