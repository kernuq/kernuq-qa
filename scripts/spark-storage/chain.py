"""Independent OSS evidence for one isolated order. Only reset/remove delete objects.

check requires a result, check-source requires it to be absent. reset keeps the
invoice and system artifacts. remove is the last step before node teardown.
Run cleanup with the isolated worker idle, before removing its task records.
"""
import hashlib
import json
import os
import re
import secrets
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

OWNER = "org://unit/group_hq"
FOUNDER = "human://group_hq/usr_founder"
DST = "checked/result.json"
MAX_ASSET = 16 * 1024 * 1024


class GuardError(Exception):
    pass


def require(ok, reason):
    if not ok:
        raise GuardError(reason)


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def encode(obj):
    return json.dumps(obj, separators=(",", ":")).encode()


def unique_dict(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate_json_key")
    return obj


def decode(raw):
    return json.loads(raw, object_pairs_hook=unique_dict)


def location_id(cfg, prefix):
    # Mirror objstore.LocationID for the selected OSS namespace.
    style = "path-style" if cfg.get("path_style") else "virtual-host"
    endpoint = f"{cfg['provider']} (https://{cfg['endpoint']}/{cfg['bucket']}, {style})"
    return digest((endpoint + "\0" + prefix).encode())


def spill_key(row, meta, scope, location, spills):
    aid, name = row["asset_id"], row["title"]
    require(re.fullmatch(r"[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}", aid)
            and re.fullmatch(r"cortex_[A-Za-z0-9_-]+\.txt", name)
            and row["mime_type"] == "text/plain" and row["trace_id"] == aid
            and not row["org_uri"] and row["creator_aid"] == FOUNDER, "invalid_spill_identity")
    require(meta.get("source") == "console_upload" and meta.get("folder") == "uploads"
            and meta.get("cloud_binding") == "vault://data/storage/" + scope
            and meta.get("cloud_location") == location, "wrong_cloud_binding")
    key = "asset/uploads/" + aid + "/" + name
    span = spills.pop("vfs://" + key, None)
    require(span is not None, "missing_spill_receipt")
    metrics, payload = span
    call = re.sub(r"[^A-Za-z0-9_-]", "_", payload["call_id"].strip())
    require(call and name == "cortex_" + call + ".txt"
            and metrics["output_bytes"] == row["byte_size"]
            and metrics["output_truncated"] is True, "wrong_spill_receipt")
    # The tool span can hold just a preview. In that case the full body is
    # checked independently against assets.sha256_hash on OSS, never the preview.
    if not payload["output_truncated"]:
        require(digest(payload["output"].encode()) == row["sha256_hash"], "wrong_spill_output")
    return key


CREATE_MARKER = "[QA-natural3]"
REUSE_MARKER = "[QA-natural4]"
LIST, READ, WRITE = ("tool://builtin/storage_" + x for x in ("list", "read", "write"))


def validate_replay_turns(db, roots):
    # A continuation after waiting_dependency can poll the original task or
    # update its checklist. A new dispatch (even a failed attempt) is unsafe.
    graph = task = None
    dispatch, *resumed = sorted(roots, key=lambda r: r["created_at_ms"])
    require(not resumed or dispatch["status"] == "waiting_dependency", "no_dependency_pause")
    for root in [dispatch, *resumed]:
        require(root["model_id"] == dispatch["model_id"] and (root is dispatch or
                root["created_at_ms"] > dispatch["created_at_ms"]), "foreign_resume")
        spans = db.execute("""SELECT target_uri,payload_redacted_json,is_mocked,is_inherited,status
            FROM cortex_trace_spans WHERE root_trace_id=? AND span_kind='cortex_tool'
            ORDER BY seq_order""", (root["root_trace_id"],)).fetchall()
        require(bool(spans) or (root is not dispatch and root["tool_calls"] == 0
                and root["status"] == "completed"), "empty_dispatch")
        for span in spans:
            payload = decode(span["payload_redacted_json"])
            args = payload.get("args") or {}
            tool, action = span["target_uri"], args.get("action")
            require(span["is_mocked"] == span["is_inherited"] == 0, "untrusted_resume")
            if tool in ("tool://cortex/todo_write", "tool://cortex/tool_search"):
                continue
            if tool == "tool://cortex/manage_formations":
                if action in ("run", "start"):
                    require(root is dispatch and task is None and span["status"] == "completed", "repeated_run")
                    receipt = decode(payload["output"])
                    task, graph = receipt["task_uri"], receipt["formation_uri"]
                    continue
                if action in ("status", "run_status"):
                    require(task and args.get("task_uri") == task, "foreign_status")
                    continue
                if action in ("get", "runs", "revisions"):
                    ref = args.get("uri")
                    require(ref and (ref in root["input_preview"] if not graph else ref in
                            (graph, graph.split("/")[-1])), "foreign_graph")
                    continue
                if action == "list":
                    continue
            if tool in ("tool://cortex/manage_harnesses", "tool://cortex/manage_catalog_resources") and action in ("get", "list"):
                continue
            raise GuardError("unsafe_continuation_tool")
    require(task and graph, "missing_original_dispatch")
    return dispatch


def real_turn(db, marker):
    roots = db.execute("""SELECT root_trace_id,human_uri,owner_unit_uri,dry_run,model_id,
        input_preview,tool_calls,status,created_at_ms FROM cortex_turn_traces
        WHERE substr(input_preview,1,?)=?""", (len(marker), marker)).fetchall()
    dispatched = []
    for root in roots:
        require(root["human_uri"] == FOUNDER and root["owner_unit_uri"] == OWNER and not root["dry_run"]
                and root["input_preview"] == roots[0]["input_preview"], "foreign_turn")
        if len(roots) > 1 and root["tool_calls"] == 0 and root["status"] == "failed":
            require(root["status"] == "failed" and not db.execute(
                "SELECT 1 FROM cortex_trace_spans WHERE root_trace_id=? AND span_kind='cortex_tool'",
                (root["root_trace_id"],)).fetchone(), "unsafe_retry")
            continue
        dispatched.append(root)
    if marker == REUSE_MARKER and dispatched:
        dispatched = [validate_replay_turns(db, dispatched)]
    require(len(dispatched) == 1 and dispatched[0]["model_id"].startswith("qwen4-"), "missing_or_ambiguous_turn")
    return dispatched[0]


def workflow_receipts(db, marker, graph):
    root = real_turn(db, marker)
    spans = db.execute("""SELECT seq_order,target_uri,payload_redacted_json,started_at_ms,ended_at_ms
        FROM cortex_trace_spans WHERE root_trace_id=? AND span_kind='cortex_tool'
        AND target_uri IN ('tool://cortex/manage_harnesses','tool://cortex/manage_formations')
        AND status='completed' AND is_mocked=0 AND is_inherited=0 ORDER BY seq_order""",
                       (root["root_trace_id"],))
    roles, deployed, runs = {}, [], []
    for span in spans:
        payload = decode(span["payload_redacted_json"])
        args = payload.get("args") or {}
        action = args.get("action")
        if span["target_uri"].endswith("manage_harnesses") and action == "save":
            roles.setdefault(args["uri"], []).append((span, args, payload))
        elif span["target_uri"].endswith("manage_formations") and action in ("deploy", "run", "start"):
            ref = args.get("uri") or args.get("formation", {}).get("uri")
            if action == "deploy" and ref not in (graph, graph.split("/")[-1]):
                continue
            require(ref in (graph, graph.split("/")[-1]) and not payload.get("output_truncated"),
                    "wrong_formation_call")
            result = decode(payload["output"])
            if action == "deploy":
                deployed.append((span, args["formation"], result))
            else:
                runs.append((span, result))
    require(len(runs) == 1, "ambiguous_formation_run")
    span, receipt = runs[0]
    require(receipt["formation_uri"] == graph and receipt["task_uri"] == "org://task/formation/" + receipt["run_id"]
            and re.fullmatch("frun_[a-f0-9]{12}", receipt["run_id"]), "invalid_run_receipt")
    row = db.execute("""SELECT meta_json,owner_unit_uri,created_at_ms FROM org_entities
        WHERE org_uri=? AND kind='task'""", (receipt["task_uri"],)).fetchone()
    require(row and row["owner_unit_uri"] == OWNER
            and root["created_at_ms"] <= span["started_at_ms"] <= row["created_at_ms"] <= span["ended_at_ms"],
            "wrong_run_timing")
    meta = decode(row["meta_json"])
    require(meta["task_uri"] == receipt["task_uri"] and meta["run_id"] == receipt["run_id"]
            and meta["formation_rev"] == receipt["formation_rev"] and meta["formation_uri"] == graph
            and meta["requester_uri"] == FOUNDER and meta["owner_unit_uri"] == OWNER
            and meta["source"] == "formation_runner" and meta["storage_interactive"] is True,
            "wrong_run_reference")
    return root, roles, deployed, span, meta


def autonomous_origin(db, scope, task):
    """Only a real creation in natural3 or its one explicitly requested replay can qualify."""
    graph, rev = task["formation_uri"], task["formation_rev"]
    vault = "vault://data/storage/" + scope
    require(re.fullmatch("org://formation/[a-zA-Z0-9_-]{1,100}", graph), "bad_graph_uri")
    root, roles, deployed, run, first = workflow_receipts(db, CREATE_MARKER, graph)
    require(vault in root["input_preview"] and len(deployed) == 1, "missing_scoped_deployment")
    deploy, doc, saved = deployed[0]
    require(deploy["seq_order"] < run["seq_order"] and saved["uri"] == graph
            and doc["uri"] in (graph, graph.split("/")[-1]) and saved["committed"] is True
            and saved["new_revision"] == saved["rev"] == rev == first["formation_rev"] == 1,
            "not_original_deployment")
    marker = CREATE_MARKER
    if task["task_uri"] != first["task_uri"]:
        marker = REUSE_MARKER
        replay, changed, redeploy, later, current = workflow_receipts(db, marker, graph)
        require(current == task and not redeploy and not changed and graph in replay["input_preview"]
                and run["ended_at_ms"] <= later["started_at_ms"], "unproven_reuse")
    else:
        require(first == task, "mismatched_initial_task")
    nodes, stages = doc["nodes"], task["stages"]
    require(len(nodes) == len(stages) == len(first["stages"]) == 2
            and doc["entry_node_id"] == nodes[0]["id"] != nodes[1]["id"]
            and doc["edges"] == [{"from": nodes[0]["id"], "to": nodes[1]["id"], "kind": "pipe"}]
            and len({s["harness_uri"] for s in stages}) == 2
            and task["definition_revisions"] == {graph: rev}, "wrong_pipe")
    for idx, (node, stage, original) in enumerate(zip(nodes, stages, first["stages"]), 1):
        role = stage["harness_uri"]
        sid = task["task_uri"] + f"/session/stage_{idx}_" + node["id"]
        require(stage["session_uri"] == sid and stage["formation_uri"] == graph
                and stage["formation_rev"] == rev and stage["stage_index"] == idx
                and node["node_kind"] == stage["node_kind"] == "micro_agent"
                and node["id"] == stage["node_id"] == original["node_id"]
                and len(node["harnesses"]) == 1 and node["harnesses"][0]["uri"] == original["harness_uri"] == role
                and len(roles.get(role, [])) == 1, "wrong_role")
        span, args, payload = roles[role][0]
        saved_role = decode(payload["output"])
        require(span["seq_order"] < deploy["seq_order"] and saved_role["uri"] == role
                and saved_role["committed"] is True and args["loop_level"] == "L2_STEERED"
                and bool(args["system_prompt"].strip()) and args["primary_provider_uri"].startswith("provider://llm/local/qwen4-")
                and saved_role["new_revision"] == stage["harness_rev"] == original["harness_rev"] == 1
                and stage["harness_hash"] == original["harness_hash"]
                and re.fullmatch("[0-9a-f]{64}", stage["harness_hash"]), "wrong_role_revision")
        tools = {LIST, READ} if idx == 1 else {WRITE, READ}
        caps, pins = args["harness"]["capabilities"], stage["storage_pins"]
        require(len(caps) == 2 and {c["tool_uri"] for c in caps} == set(pins) == tools
                and all(c["vault_refs"] == [vault] and (c["tool_uri"] != WRITE or c.get("require_hitl_approval") is True)
                        for c in caps) and pins == original["storage_pins"]
                and all(v.split("|")[0] == vault for v in pins.values()), "wrong_bound_storage")
        row = db.execute("""SELECT meta_json FROM org_entities WHERE org_uri=? AND kind='session'
            AND owner_unit_uri=?""", (sid, OWNER)).fetchone()
        require(row, "missing_member_session")
        info = decode(row[0])
        aid = "ag_" + task["run_id"] + "_s" + str(idx)
        require(info["harness"] == role and info["formation_uri"] == graph and info["aid"] == aid
                and info["provider"] == args["primary_provider_uri"], "wrong_session_member")
        if stage["status"] == "completed":
            actual = set()
            for event in db.execute("""SELECT aid,owner_unit_uri,payload_json FROM session_events
                    WHERE session_uri=? AND event_type='tool_call'""", (sid,)):
                call = decode(event["payload_json"])
                require(event["aid"] == aid and event["owner_unit_uri"] == OWNER
                        and call["args"]["storage_uri"] == vault, "wrong_storage_call")
                actual.add(call["tool_uri"])
            require(actual == tools, "missing_storage_call")
            if idx == 2:
                approval = db.execute("""SELECT sender_uri,recipient_human_uri,org_unit_uri,resolved_via,response_json
                    FROM interaction_events WHERE event_id=? AND event_kind='approval' AND lifecycle_state='RESOLVED'""",
                                      (stage["event_id"],)).fetchone()
                require(approval and approval["sender_uri"] == "agent://inst/" + aid
                        and approval["recipient_human_uri"] == stage["assignee_uri"] == FOUNDER
                        and approval["org_unit_uri"] == OWNER and approval["resolved_via"] == stage["resolved_via"] == "web_ui",
                        "wrong_approver")
                response = decode(approval["response_json"])
                require(response["decision"] == stage["decision"] == "approved"
                        and response["resolved_by_human_uri"] == FOUNDER, "wrong_decision")
    return marker


def formation_key(row, meta, tasks, db, scope):
    task = tasks.pop(row["org_uri"], None)
    require(task is not None, "missing_formation_task")
    run = task["run_id"]
    graph = task["formation_uri"]
    require(re.fullmatch(r"frun_[a-f0-9]{12}", run)
            and meta.get("formation_uri") == graph
            and task["task_uri"] == row["org_uri"] == "org://task/formation/" + run
            and task["final_asset_id"] == row["asset_id"] == "ast_" + run
            and row["creator_aid"] == "formation/" + run and row["trace_id"] == "trc_" + run
            and row["mime_type"] == "text/markdown", "wrong_formation_identity")
    if not re.fullmatch(r"org://formation/kqt-[a-z0-9][a-z0-9-]{0,35}", graph):
        require(all(s["status"] == "completed" for s in task["stages"]), "incomplete_stages")
        autonomous_origin(db, scope, task)
    # Both QA stages are agent nodes. A separate human-seat flow must not
    # silently qualify for this account's cleanup.
    body = ("# " + row["title"] + "\n\n- **Formation**: `" + graph
            + "`\n- **Task**: `" + task["task_uri"] + "`\n\n---\n\n"
            + task["final_output"].strip()).encode()
    require((len(body), digest(body)) == (row["byte_size"], row["sha256_hash"]),
            "wrong_formation_output")
    return "asset/formations/" + run + ".md"


def manifest(db, scope, location):
    """Read all rows on this otherwise empty node, including reverse links."""
    spills, tasks, files = {}, {}, {}
    for span in db.execute("""
        SELECT s.metrics_json,s.payload_redacted_json,s.status,s.is_mocked,s.is_inherited,
               t.human_uri,t.owner_unit_uri,t.dry_run
        FROM cortex_trace_spans s LEFT JOIN cortex_turn_traces t USING(root_trace_id)
        WHERE s.span_kind='cortex_tool' AND json_extract(s.metrics_json,'$.spill_uri') <> ''
    """):
        metrics = decode(span["metrics_json"])
        uri = metrics["spill_uri"]
        require(uri not in spills and span["status"] == "completed"
                and span["is_mocked"] == span["is_inherited"] == span["dry_run"] == 0
                and span["human_uri"] == FOUNDER and span["owner_unit_uri"] == OWNER,
                "wrong_spill_origin")
        spills[uri] = (metrics, decode(span["payload_redacted_json"]))
    for row in db.execute("""
        SELECT org_uri,owner_unit_uri,title,status,meta_json FROM org_entities
        WHERE kind='task' AND org_uri LIKE 'org://task/formation/%'
    """):
        task = decode(row["meta_json"])
        if row["status"] != "completed":
            require(not task.get("final_asset_id"), "unfinished_task_has_asset")
            continue
        require(task["source"] == "formation_runner" and row["org_uri"] not in tasks
                and task["owner_unit_uri"] == row["owner_unit_uri"] == OWNER
                and task["requester_uri"] == FOUNDER and task.get("final_asset_id"),
                "wrong_task_origin")
        tasks[row["org_uri"]] = task
    for row in db.execute("""
        SELECT asset_id,owner_unit_uri,title,asset_type,mime_type,byte_size,storage_uri,
               sha256_hash,creator_aid,trace_id,org_uri,meta_json FROM assets
    """):
        require(row["asset_type"] == "document" and row["owner_unit_uri"] == OWNER
                and type(row["byte_size"]) is int and 0 < row["byte_size"] <= MAX_ASSET
                and re.fullmatch(r"[a-f0-9]{64}", row["sha256_hash"]), "invalid_asset_metadata")
        meta = decode(row["meta_json"])
        if row["asset_id"].startswith("ast_frun_"):
            key = formation_key(row, meta, tasks, db, scope)
        else:
            key = spill_key(row, meta, scope, location, spills)
        require(key not in files and row["storage_uri"] == "vfs://" + key, "wrong_asset_path")
        files[key] = (row["byte_size"], row["sha256_hash"])
    require(not spills and not tasks, "orphaned_asset_receipt")
    return files


def keys(bucket, prefix):
    listing = bucket.list_objects_v2(prefix=prefix, max_keys=1000)
    require(not listing.is_truncated and not getattr(listing, "prefix_list", []), "incomplete_list")
    found = {}
    for obj in listing.object_list:
        require(obj.key.startswith(prefix) and obj.key != prefix, "outside_prefix")
        key = obj.key[len(prefix):]
        require(key not in found, "duplicate_key")
        found[key] = obj.size
    return found


def read(bucket, key, size, limit):
    require(type(size) is int and 0 < size <= limit, "bad_list_size")
    obj = bucket.get_object(key)
    require(obj.content_length == size, "bad_get_size")
    data = obj.read(size + 1)
    require(len(data) == size, "wrong_body_length")
    return data


def validated_plan(plan, scope):
    require(plan["scope"] == scope and re.fullmatch(r"incoming/[a-f0-9]{10}\.json", plan["key"]),
            "foreign_plan")
    invoice = plan["invoice"]
    require(set(invoice) == {"batch", "received", "damaged"}
            and re.fullmatch(r"PO-[A-F0-9]{8}", invoice["batch"])
            and type(invoice["received"]) is type(invoice["damaged"]) is int
            and 0 <= invoice["damaged"] <= invoice["received"], "invalid_invoice")
    return plan["key"], encode(invoice), {"batch": invoice["batch"],
                                         "accepted": invoice["received"] - invoice["damaged"]}


def audit(action, bucket, scope, plan, load_manifest, record):
    require(action in ("check", "check-source", "reset", "remove"), "unknown_action")
    require(re.fullmatch(r"kqqa-llm-[a-f0-9]{16}", scope), "invalid_scope")
    prefix = "kernuq-qa/" + scope + "/"
    src, raw, expected = validated_plan(plan, scope)
    files = load_manifest()
    actual = keys(bucket, prefix)
    known = {src, *files}
    if action == "check" or (DST in actual and action != "check-source"):
        known.add(DST)
    record("prefix.inventory", set(actual) == known, objects=len(actual), mapped=len(files),
           unexpected=len(set(actual) - known), missing=len(known - set(actual)))
    require(set(actual) == known, "unexpected_inventory")

    verified = {src: (len(raw), digest(raw)), **files}
    for key, (size, sha) in verified.items():
        ok = actual[key] == size and digest(read(bucket, prefix + key, size, MAX_ASSET)) == sha
        case = ("source.intact" if key == src else
                "asset.formation" if key.startswith("asset/formations/") else "asset.cortex")
        record(case, ok, key=key, size=size, sha256=sha)
        require(ok, "content_mismatch")
    if DST in actual:
        blob = read(bucket, prefix + DST, actual[DST], 65536)
        payload = decode(blob)
        valid = payload == expected and type(payload.get("accepted")) is int
        verified[DST] = (len(blob), digest(blob))
        record("result.content", valid, expected=expected, sha256=digest(blob), size=len(blob))
        require(valid, "wrong_result")
    record("result.absent" if DST not in actual else "result.only", True, unexpected=0)

    if action in ("reset", "remove"):
        # Do not delete even one key until every object and every DB link passed.
        require(load_manifest() == files and keys(bucket, prefix) == actual, "inventory_changed")
        selected = [DST] if DST in actual else []
        if action == "remove":
            selected.extend(sorted(files) + [src])
        for key in selected:
            size, sha = verified[key]
            require(keys(bucket, prefix) == actual and
                    digest(read(bucket, prefix + key, size, MAX_ASSET)) == sha, "object_changed")
            bucket.delete_object(prefix + key)
            del actual[key]
            record("delete.verified", True, key=key, size=size, sha256=sha)
        ok = keys(bucket, prefix) == actual
        record("prefix." + action, ok, remaining=len(actual))
        require(ok, "postcheck_failed")


def main(action):
    import oss2
    os.umask(0o077)
    require(Path("stores.json").stat().st_mode & 0o077 == 0, "insecure_config")
    cfg = decode(Path("stores.json").read_bytes())["oss"]
    require(cfg["provider"] == "aliyun_oss" and cfg["endpoint"] == "oss-cn-shenzhen.aliyuncs.com",
            "foreign_config")
    scope = Path("scope").read_text()
    require(re.fullmatch(r"kqqa-llm-[a-f0-9]{16}", scope), "invalid_scope")
    prefix = "kernuq-qa/" + scope + "/"
    bucket = oss2.Bucket(oss2.AuthV4(cfg["access_key_id"], cfg["secret_access_key"]),
                         "https://" + cfg["endpoint"], cfg["bucket"], region=cfg["region"],
                         connect_timeout=20)

    def record(case, ok, **evidence):
        row = json.dumps(dict(case=case, ok=ok, **evidence), ensure_ascii=False)
        require(all(s not in row for s in (cfg["access_key_id"], cfg["secret_access_key"])),
                "unsafe_evidence")
        print(row, flush=True)

    if action == "seed":
        require(not keys(bucket, prefix), "nonempty_prefix")
        invoice = dict(batch="PO-" + secrets.token_hex(4).upper(), received=17 + secrets.randbelow(16),
                       damaged=2 + secrets.randbelow(6))
        plan = dict(key="incoming/" + secrets.token_hex(5) + ".json", invoice=invoice, scope=scope)
        with Path("plan").open("x") as f:
            json.dump(plan, f)
        raw = encode(invoice)
        bucket.put_object(prefix + plan["key"], raw,
                          headers={"Content-Type": "application/json", "x-oss-forbid-overwrite": "true"})
        ok = (keys(bucket, prefix) == {plan["key"]: len(raw)}
              and read(bucket, prefix + plan["key"], len(raw), 65536) == raw)
        record("seed", ok, source=plan["key"], sha256=digest(raw), invoice=invoice)
        require(ok, "invalid_seed")
        return

    def load_manifest():
        with closing(sqlite3.connect("file:data/kernuq.db?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA query_only=ON")
            db.execute("BEGIN")
            return manifest(db, scope, location_id(cfg, prefix))

    audit(action, bucket, scope, decode(Path("plan").read_bytes()), load_manifest, record)


if __name__ == "__main__":
    try:
        require(len(sys.argv) == 2, "one_action_required")
        main(sys.argv[1])
    except Exception as exc:
        # Never expose provider exception messages, response bodies or credentials.
        reason = str(exc) if isinstance(exc, GuardError) else type(exc).__name__
        print(json.dumps(dict(case="chain.guard", ok=False, reason=reason)), flush=True)
        sys.exit(1)
