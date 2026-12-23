"""Audit an already approved two-stage invoice against the receipt captured before clicking."""
import hashlib
import json
import re
import sqlite3
import sys
from pathlib import Path
from contextlib import closing

def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()

def require(ok, why):
    if not ok:
        raise ValueError(why)

def check(db, pre):
    require(pre["case"] == "awaiting_browser" and pre["ok"] is True and pre["payload_match"]
            and pre["card_match"] and pre["stage_event_match"], "unverified_request")
    event, task = pre["event_id"], pre["task"]
    require(re.fullmatch("org://task/formation/frun_[a-f0-9]{12}", task), "wrong_task")
    state = db.execute("select status,meta_json from org_entities where org_uri=? and kind='task'", (task,)).fetchone()
    require(state and state[0] == "completed", "unfinished_task")
    meta = json.loads(state[1])
    require(meta["task_uri"] == task and meta["requester_uri"] == "human://group_hq/usr_founder"
            and all(s["status"] == "completed" for s in meta["stages"]), "wrong_requester_or_stage")
    decisions = [s for s in meta["stages"] if s.get("event_id") == event and s.get("decision") == "approved"]
    require(len(decisions) == 1, "decision_mismatch")
    session = decisions[0]["session_uri"]
    e = db.execute("""select resolved_at_ms,response_json from interaction_events where event_id=?
        and lifecycle_state='RESOLVED' and resolved_via='web_ui' and recipient_human_uri=?""",
        (event, meta["requester_uri"])).fetchone()
    require(e and json.loads(e[1])["decision"] == "approved"
            and json.loads(e[1])["resolved_by_human_uri"] == meta["requester_uri"], "unverified_decision")
    rows = [(n,kind,json.loads(payload),stamp) for n,kind,payload,stamp in db.execute("""
        select seq_id,event_type,payload_json,created_at_ms from session_events
        where session_uri=? and event_type in ('tool_call','hitl_pause','tool_result') order by seq_id""", (session,))]
    require([r[1] for r in rows] == ["tool_call","hitl_pause","tool_call","tool_result","tool_call","tool_result"],
            "wrong_call_sequence")
    call, pause, resumed, written, read, received = [r[2] for r in rows]
    require(pause["event_id"] == event and call["tool_uri"] == resumed["tool_uri"] == written["tool_uri"] ==
            "tool://builtin/storage_write" and call["call_id"] == resumed["call_id"] == written["call_id"]
            and call["args"] == resumed["args"] and rows[1][3] <= e[0] <= rows[3][3], "replay_mismatch")
    args = call["args"]
    expected = pre["shadow"]["content"]
    key = "checked/result.json"
    require(digest(json.dumps(args, ensure_ascii=False, sort_keys=True, separators=(",",":"))) ==
            pre["shadow"]["args_sha256"] and args["key"] == key and json.loads(args["content"]) == expected,
            "wrong_approved_payload")
    require(written["result"]["ok"] and written["result"]["object"]["key"] == key and
            read["tool_uri"] == received["tool_uri"] == "tool://builtin/storage_read"
            and read["call_id"] == received["call_id"] and read["args"]["key"] == key and
            read["args"]["storage_uri"] == args["storage_uri"] and not received["result"]["truncated"] and
            received["result"]["content"] == args["content"], "readback_mismatch")
    final = meta["final_output"]
    require(expected["batch"] in final and re.search(r"\b"+str(expected["accepted"])+r"\b",final), "wrong_final_output")
    return dict(case="autonomous.delivery",ok=True,task=task,event_id=event,formation=meta["formation_uri"],
                output_sha256=digest(final),sha256=digest(args["content"]),seq=[r[0] for r in rows],
                written=1,readback=1,expected=expected)

if __name__ == "__main__":
    try:
        with closing(sqlite3.connect("file:data/kernuq.db?mode=ro",uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            print(json.dumps(check(db,json.load(sys.stdin))))
    except Exception as exc:
        print(json.dumps(dict(case="autonomous.delivery",ok=False,reason=str(exc) if type(exc)==ValueError else type(exc).__name__)))
        sys.exit(1)
