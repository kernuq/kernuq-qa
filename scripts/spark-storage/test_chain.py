"""Offline guard tests. No OSS credentials, environment variables or network required."""
import io
import json
import sqlite3
import unittest
from types import SimpleNamespace

import chain

SCOPE = "kqqa-llm-" + "a" * 16
PREFIX = "kernuq-qa/" + SCOPE + "/"
LOCATION = chain.location_id(dict(provider="aliyun_oss", endpoint="example.invalid", bucket="qa"), PREFIX)
SRC = "incoming/123456789a.json"
PLAN = dict(scope=SCOPE, key=SRC, invoice=dict(batch="PO-00000001", received=3, damaged=2))
AID = "01234567-abcd-4123-a123-123456789abc"
RUN = "frun_123456789abc"
GRAPH = "org://formation/kqt-read01"
TASK = "org://task/formation/" + RUN
SPILL = "asset/uploads/" + AID + "/cortex_tool_1.txt"
FORM = "asset/formations/" + RUN + ".md"
MARKDOWN = f"# QA\n\n- **Formation**: `{GRAPH}`\n- **Task**: `{TASK}`\n\n---\n\nPASS".encode()
LARGE = b"z" * 275871


class Bucket:
    def __init__(self):
        self.objects = {PREFIX + k: v for k, v in {
            SRC: chain.encode(PLAN["invoice"]), chain.DST: b'{"batch":"PO-00000001","accepted":1}',
            SPILL: LARGE, FORM: MARKDOWN}.items()}
        self.objects["other/ignored"] = b"outside prefix"
        self.deleted = []
        self.truncated = False

    def list_objects_v2(self, prefix, max_keys):
        assert prefix == PREFIX
        rows = [SimpleNamespace(key=k, size=len(v)) for k, v in self.objects.items()
                if k.startswith(prefix)]
        return SimpleNamespace(is_truncated=self.truncated, object_list=rows)

    def get_object(self, key):
        data = self.objects[key]
        obj = io.BytesIO(data)
        obj.content_length = len(data)
        return obj

    def delete_object(self, key):
        del self.objects[key]
        self.deleted.append(key)


def fixture(db):
    db.executescript("""
        CREATE TABLE assets(asset_id,owner_unit_uri,title,asset_type,mime_type,byte_size,
                            storage_uri,sha256_hash,creator_aid,trace_id,org_uri,meta_json);
        CREATE TABLE cortex_trace_spans(root_trace_id,metrics_json,payload_redacted_json,
                                        status,is_mocked,is_inherited,span_kind);
        CREATE TABLE cortex_turn_traces(root_trace_id,human_uri,owner_unit_uri,dry_run);
        CREATE TABLE org_entities(org_uri,owner_unit_uri,title,status,meta_json,kind);
    """)
    db.execute("INSERT INTO cortex_turn_traces VALUES ('trc',?,?,0)", (chain.FOUNDER, chain.OWNER))
    metrics = dict(spill_uri="vfs://" + SPILL, output_bytes=len(LARGE), output_truncated=True)
    payload = dict(call_id="tool_1", output="preview", output_truncated=True)
    db.execute("INSERT INTO cortex_trace_spans VALUES ('trc',?,?,'completed',0,0,'cortex_tool')",
               (json.dumps(metrics), json.dumps(payload)))
    aid = "ast_" + RUN
    task = dict(source="formation_runner", run_id=RUN, task_uri=TASK, formation_uri=GRAPH,
                final_asset_id=aid, final_output="PASS", owner_unit_uri=chain.OWNER, requester_uri=chain.FOUNDER)
    db.execute("INSERT INTO org_entities VALUES (?,?,'QA','completed',?,'task')",
               (TASK, chain.OWNER, json.dumps(task)))
    upload = dict(source="console_upload", folder="uploads", cloud_binding="vault://data/storage/" + SCOPE,
                  cloud_location=LOCATION)
    db.executemany("INSERT INTO assets VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", [
        (AID, chain.OWNER, "cortex_tool_1.txt", "document", "text/plain", len(LARGE), "vfs://" + SPILL,
         chain.digest(LARGE), chain.FOUNDER, AID, None, json.dumps(upload)),
        (aid, chain.OWNER, "QA", "document", "text/markdown", len(MARKDOWN), "vfs://" + FORM,
         chain.digest(MARKDOWN), "formation/" + RUN, "trc_" + RUN, TASK, json.dumps(dict(formation_uri=GRAPH)))
    ])


class ChainTests(unittest.TestCase):
    def setUp(self):
        self.bucket = Bucket()
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        fixture(self.db)
        self.log = []

    def audit(self, action, *, plan=PLAN, load=None):
        def record(case, ok, **ev):
            self.log.append(dict(case=case, ok=ok, **ev))
        load = load or (lambda: chain.manifest(self.db, SCOPE, LOCATION))
        chain.audit(action, self.bucket, SCOPE, plan, load, record)

    def blocked(self, **kwargs):
        with self.assertRaises(chain.GuardError):
            self.audit("remove", **kwargs)
        self.assertFalse(self.bucket.deleted)

    def test_full_cycle_and_no_raw_output(self):
        self.audit("check")
        self.assertFalse(self.bucket.deleted)
        self.assertNotIn("preview", json.dumps(self.log))
        self.assertEqual({x["key"] for x in self.log if x["case"].startswith("asset.")}, {SPILL, FORM})
        self.audit("reset")
        self.assertEqual(self.bucket.deleted, [PREFIX + chain.DST])
        self.audit("check-source")
        self.audit("remove")
        self.assertEqual(self.bucket.deleted[-1], PREFIX + SRC)
        self.assertEqual(self.bucket.objects, {"other/ignored": b"outside prefix"})

    def test_rejected_and_approved_are_distinct(self):
        with self.assertRaises(chain.GuardError):
            self.audit("check-source")
        del self.bucket.objects[PREFIX + chain.DST]
        with self.assertRaises(chain.GuardError):
            self.audit("check")
        self.assertFalse(self.bucket.deleted)

    def test_unknown_or_missing_or_modified(self):
        for key in (SRC, SPILL, FORM):
            with self.subTest(key=key):
                original = self.bucket.objects.pop(PREFIX + key)
                self.blocked()
                self.bucket.objects[PREFIX + key] = original + b"!"
                self.blocked()
                self.bucket.objects[PREFIX + key] = b"!" + original[1:]
                self.blocked()
                self.bucket.objects[PREFIX + key] = original
        self.bucket.truncated = True
        self.blocked()
        self.bucket.truncated = False
        self.bucket.objects[PREFIX + SPILL.replace("tool_1", "other")] = LARGE
        self.blocked()

    def test_wrong_result_or_duplicate_fields(self):
        for fields in ('"accepted":true', '"accepted":1.0', '"accepted":1,"accepted":1',
                       '"accepted":1,"foo":2', '"accepted":42'):
            self.bucket.objects[PREFIX + chain.DST] = ('{"batch":"PO-00000001",' + fields + '}').encode()
            self.blocked()

    def test_wrong_db_bindings(self):
        for sql in (
            "UPDATE assets SET owner_unit_uri='elsewhere'",
            "UPDATE assets SET storage_uri='vfs://asset/other'",
            "UPDATE assets SET trace_id='unrelated'",
            "UPDATE assets SET byte_size=byte_size-1",
            "UPDATE assets SET sha256_hash=lower(hex(zeroblob(32)))",
            "UPDATE assets SET meta_json=json_set(meta_json,'$.cloud_location','other')",
            "UPDATE assets SET meta_json=json_set(meta_json,'$.cloud_binding','other')",
            "UPDATE cortex_trace_spans SET is_mocked=1",
            "UPDATE cortex_trace_spans SET is_inherited=1",
            "UPDATE cortex_turn_traces SET dry_run=1",
            "UPDATE cortex_trace_spans SET metrics_json=json_set(metrics_json,'$.spill_uri','other')",
            "UPDATE cortex_trace_spans SET payload_redacted_json=json_set(payload_redacted_json,'$.call_id','new')",
            "UPDATE cortex_trace_spans SET payload_redacted_json=json_set(payload_redacted_json,'$.output_truncated',0)",
            "UPDATE org_entities SET status='in_progress'",
            "UPDATE org_entities SET meta_json=json_set(meta_json,'$.final_output','edited')",
            "UPDATE org_entities SET meta_json=json_set(meta_json,'$.final_asset_id','other')",
            "DELETE FROM org_entities", "DELETE FROM assets", "DELETE FROM cortex_trace_spans",
            "INSERT INTO assets SELECT * FROM assets",
        ):
            with self.subTest(sql=sql):
                self.db.execute("SAVEPOINT tamper")
                self.db.execute(sql)
                self.blocked()
                self.db.execute("ROLLBACK TO tamper")
                self.db.execute("RELEASE tamper")

    def test_foreign_plan_and_change_between_checks(self):
        self.blocked(plan=dict(PLAN, scope="foreign"))
        self.blocked(plan=dict(PLAN, key="incoming/../../x"))
        callbacks = []

        def load():
            if callbacks:
                key = PREFIX + chain.DST
                self.bucket.objects[key] = self.bucket.objects[key].replace(b":1", b":2")
            callbacks.append(True)
            return chain.manifest(self.db, SCOPE, LOCATION)
        self.blocked(load=load)


if __name__ == "__main__":
    unittest.main()
