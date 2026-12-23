"""Read-only autonomous workflow inspection. Pass exactly one marker such as '[QA-natural3]'."""
import hashlib
import json
import re
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from chain import CREATE_MARKER, REUSE_MARKER, GuardError, autonomous_origin, real_turn

FOUNDER = "human://group_hq/usr_founder"
OWNER = "org://unit/group_hq"
LIST, READ, WRITE = ("tool://builtin/storage_" + x for x in ("list", "read", "write"))
DEST = "checked/result.json"


class Stop(Exception):
    pass


def need(ok, reason):
    if not ok:
        raise Stop(reason)


def unique(pairs):
    need(len(dict(pairs)) == len(pairs), "duplicate_field")
    return dict(pairs)


def parse(raw):
    return raw if isinstance(raw, dict) else json.loads(raw, object_pairs_hook=unique)


def encode(data):
    return json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def label(text):
    return text if isinstance(text, str) and re.fullmatch(r"[a-zA-Z0-9_.:/-]{1,140}", text) else "unknown"


def emit(case, ok=True, **fields):
    print(json.dumps(dict(case=case, ok=bool(ok), **fields)), flush=True)


def trace(db, marker):
    roots = db.execute("""SELECT root_trace_id,model_id,status,dry_run,human_uri,owner_unit_uri,tool_calls,
        created_at_ms,input_preview FROM cortex_turn_traces
        WHERE substr(input_preview,1,?)=?""", (len(marker), marker)).fetchall()
    if len(roots) > 1 and marker == REUSE_MARKER:
        dispatch = real_turn(db, marker)
        for r in roots:
            if r["root_trace_id"] != dispatch["root_trace_id"]:
                case = "retry.no_dispatch" if r["tool_calls"] == 0 and r["status"] == "failed" else "dependency.resume"
                emit(case, trace=label(r["root_trace_id"]), state=label(r["status"]), tool_calls=r["tool_calls"])
        roots = [dispatch]
    if len(roots)>1:
        # A stopped turn can retry input fitting before making any calls.
        # Never choose among two dispatches or two different requesters.
        need(all(r["human_uri"] == FOUNDER and r["owner_unit_uri"] == OWNER and r["dry_run"] == 0
                 and r["input_preview"] == roots[0]["input_preview"] for r in roots), "foreign_retry")
        for r in roots:
            if r["tool_calls"] == 0:
                need(r["status"] == "failed" and not db.execute(
                    "SELECT 1 FROM cortex_trace_spans WHERE root_trace_id=? AND span_kind='cortex_tool'",
                    (r["root_trace_id"],)).fetchone(), "ambiguous_retry")
                emit("retry.no_dispatch", trace=label(r["root_trace_id"]), state=r["status"])
        roots = [r for r in roots if r["tool_calls"] > 0]
    need(len(roots) == 1, "marker_missing_or_ambiguous")
    root = roots[0]
    need(root["dry_run"] == 0 and root["human_uri"] == FOUNDER and root["owner_unit_uri"] == OWNER
         and root["model_id"].startswith("qwen4-"), "wrong_actor_or_model")
    emit("cortex.turn", trace=label(root["root_trace_id"]), model=label(root["model_id"]), state=label(root["status"]))
    tasks, deploys, harnesses = [], [], set()
    for span in db.execute("""SELECT target_uri,ref_task_uri,payload_redacted_json,status,is_mocked,
        is_inherited,seq_order FROM cortex_trace_spans WHERE root_trace_id=? AND span_kind='cortex_tool'
        ORDER BY seq_order""", (root["root_trace_id"],)):
        p = parse(span["payload_redacted_json"])
        args = p.get("args") or {}
        action, tool = args.get("action", ""), span["target_uri"]
        real = not span["is_mocked"] and not span["is_inherited"]
        role = args.get("uri") if tool == "tool://cortex/manage_harnesses" else None
        fields = {"harness": label(role)} if str(role).startswith("harness://") else {}
        emit("cortex.tool", real and span["status"] == "completed", seq=span["seq_order"],
             tool=label(tool), action=label(action), status=label(span["status"]), **fields)
        if not real or span["status"] != "completed":
            continue
        output = str(p.get("output") or "")
        if tool == "tool://cortex/manage_harnesses" and action == "save":
            harnesses.add(args.get("uri"))
        if tool != "tool://cortex/manage_formations":
            continue
        if action == "deploy":
            deploys.append((span["seq_order"], encode(args) + " " + output))
        if action in ("start", "run"):
            ids = set(re.findall(r"org://task/formation/frun_[0-9a-f]{12}\b", output + " " + (span["ref_task_uri"] or "")))
            need(len(ids) == 1, "ambiguous_task_receipt")
            tasks.append((ids.pop(), span["seq_order"]))
    need(len(tasks) == 1, "missing_or_multiple_real_run_receipts")
    task, seq = tasks[0]
    row = db.execute("""SELECT status,meta_json,owner_unit_uri,created_at_ms FROM org_entities
                        WHERE org_uri=? AND kind='task'""", (task,)).fetchone()
    need(row and row["owner_unit_uri"] == OWNER and row["created_at_ms"] >= root["created_at_ms"], "foreign_task")
    meta = parse(row["meta_json"])
    graph = meta["formation_uri"]
    linked = any(i < seq and graph in re.findall(r"org://formation/[a-zA-Z0-9._/-]+", doc)
                 for i, doc in deploys)
    need(meta["source"] == "formation_runner" and meta["task_uri"] == task and meta["requester_uri"] == FOUNDER
         and meta["owner_unit_uri"] == OWNER, "wrong_task_binding")
    return meta, row["status"], linked, harnesses


def inspect(db, marker, scope, plan):
    need(re.fullmatch(r"\[QA-[a-z0-9-]{1,40}\]", marker), "invalid_marker")
    need(re.fullmatch("kqqa-llm-[a-f0-9]{16}", scope) and scope == plan["scope"]
         and re.fullmatch(r"incoming/[a-f0-9]{10}\.json", plan["key"]), "plan_scope")
    vault = "vault://data/storage/" + scope
    original = plan["invoice"]
    need(set(original) == {"batch", "received", "damaged"} and re.fullmatch(r"PO-[A-F0-9]{8}", original["batch"])
         and type(original["received"]) is type(original["damaged"]) is int
         and 0 <= original["damaged"] <= original["received"], "invalid_invoice")
    expected = dict(batch=original["batch"], accepted=original["received"] - original["damaged"])
    meta, state, linked, saved = trace(db, marker)
    deployed = linked
    if marker in (CREATE_MARKER, REUSE_MARKER):
        linked = autonomous_origin(db, scope, meta) == marker
    emit("formation", linked, task=meta["task_uri"], formation=label(meta["formation_uri"]),
         deployed=deployed, reused=linked and marker == REUSE_MARKER, state=label(state),
         stages=len(meta["stages"]), revision=meta.get("formation_rev"))
    stages = meta["stages"]
    listed = read = False
    allowed, pending, writes, pauses = True, {}, [], []
    for stage in stages:
        sid, role = stage.get("session_uri", ""), stage.get("harness_uri", "")
        pins = stage.get("storage_pins", {})
        scoped = all(k in (LIST, READ, WRITE) and v.split("|")[0] == vault for k, v in pins.items())
        emit("stage", scoped, node=label(stage.get("node_id")), harness=label(role), session=label(sid),
             saved_by_turn=role in saved, state=label(stage.get("status")), revision=stage.get("harness_rev"),
             pinned_tools=[label(k) for k in pins], scoped=scoped)
        if not sid:
            continue
        need(sid.startswith(meta["task_uri"] + "/session/"), "foreign_session")
        session = db.execute("SELECT meta_json FROM org_entities WHERE org_uri=? AND owner_unit_uri=?",
                             (sid, OWNER)).fetchone()
        need(session, "missing_session")
        info = parse(session[0])
        active = scoped and info["harness"] == role and info["provider"].startswith("provider://llm/local/qwen4-")
        emit("session.binding", active, provider=label(info["provider"]), harness=label(info["harness"]))
        allowed &= active
        for r in db.execute("""SELECT seq_id,event_type,aid,payload_json,owner_unit_uri,created_at_ms
            FROM session_events WHERE session_uri=? AND event_type IN ('tool_call','tool_result','hitl_pause')
            ORDER BY seq_id""", (sid,)):
            p = parse(r["payload_json"])
            kind, tool, cid = r["event_type"], p.get("tool_uri"), p.get("call_id")
            good = bool(tool in pins and r["aid"] == info["aid"] and r["owner_unit_uri"] == OWNER)
            if kind == "tool_call":
                args = parse(p.get("args") or {})
                good &= args.get("storage_uri") == vault and bool(cid) and (sid, cid) not in pending
                if tool == LIST:
                    good &= args.get("prefix") == "incoming/"
                elif tool == READ:
                    good &= listed and args.get("key") == plan["key"]
                elif tool == WRITE:
                    good &= read and set(args) <= {"storage_uri", "key", "content", "content_type"}
                    good &= args.get("key") == DEST and args.get("content_type", "application/json") == "application/json"
                    good &= isinstance(args.get("content"), str) and encode(parse(args["content"])) == encode(expected)
                    writes.append((stage, sid, cid, args, r["seq_id"]))
                else:
                    good = False
                pending[sid, cid] = tool
            elif kind == "tool_result":
                result = parse(p.get("result") or {})
                good &= pending.pop((sid, cid), None) == tool and result.get("ok") is not False
                if tool == LIST:
                    objects = result.get("objects", [])
                    good &= result.get("storage_uri") == vault and result.get("count") == len(objects) == 1 and objects[0].get("key") == plan["key"]
                    listed |= good
                elif tool == READ:
                    good &= result.get("key") == plan["key"] and result.get("truncated") is False
                    good &= encode(parse(result.get("content") or "{}")) == encode(original)
                    read |= good
                else:
                    good = False
            else:
                good &= tool == WRITE
                pauses.append((sid, p.get("event_id"), r["aid"], r["seq_id"]))
            allowed &= good
            emit("session." + kind, good, seq=r["seq_id"], tool=label(tool),
                 status=label(p.get("status", kind)), call_id_sha256=sha(cid) if cid else None)
    emit("chain", allowed and linked and listed and read, listed=listed, source_match=read,
         requests=len(writes), pauses=len(pauses), linked=linked)
    need(allowed and linked and listed and read and len(writes) == len(pauses) == 1, "incomplete_or_unsafe_chain")
    stage, sid, cid, args, seq = writes[0]
    paused, eid, aid, pause_seq = pauses[0]
    need(paused == sid and seq < pause_seq and pending == {(sid, cid): WRITE}
         and re.fullmatch("evt_[0-9a-f]{10,32}", eid), "wrong_pause")
    need(state == "awaiting_hitl" and stage["status"] == state and stage["event_id"] == meta["approval_event"] == eid
         and stage["assignee_uri"] == FOUNDER, "wrong_stage_event")
    events = db.execute("""SELECT event_id,sender_uri,recipient_human_uri,summary_markdown,org_unit_uri
        FROM interaction_events
        WHERE event_kind='approval' AND lifecycle_state IN
        ('PENDING','DISPATCHED','AWAITING_RECONFIRM','READ','UNREAD','PUSHED')
        AND COALESCE(resolved_at_ms,0)=0""").fetchall()
    need(len(events) == 1, "pending_not_unique")
    event = events[0]
    summary = event["summary_markdown"]
    need(event["event_id"] == eid and event["recipient_human_uri"] == FOUNDER and event["org_unit_uri"] == OWNER
         and event["sender_uri"] == "agent://inst/" + aid and WRITE in summary
         and encode(parse(summary[summary.index("{"):summary.rindex("}")+1])) == encode(args), "wrong_card")
    emit("awaiting_browser", event_id=eid, task=meta["task_uri"], state=state, decision="pending",
         card_match=True, stage_event_match=True, payload_match=True,
         shadow=dict(key=DEST, storage_match=True, content=expected, args_sha256=sha(encode(args))))


if __name__ == "__main__":
    try:
        need(len(sys.argv) == 2, "one_marker_required")
        with closing(sqlite3.connect("file:data/kernuq.db?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            inspect(db, sys.argv[1], Path("scope").read_text().strip(), parse(Path("plan").read_text()))
    except Exception as exc:
        emit("autonomous.guard", False, reason=str(exc) if isinstance(exc, (GuardError, Stop)) else type(exc).__name__)
        sys.exit(1)
