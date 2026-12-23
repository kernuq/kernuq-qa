"""Read-only verification of a resumed natural-language run and its actual report block."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

DEST = "checked/result.json"
LIST, READ, WRITE = ("tool://builtin/storage_" + name for name in ("list", "read", "write"))


class EvidenceError(Exception):
    pass


def check(ok, reason):
    if not ok:
        raise EvidenceError(reason)


def unique(pairs):
    check(len(dict(pairs)) == len(pairs), "duplicate_json_key")
    return dict(pairs)


def decode(raw):
    return json.loads(raw, object_pairs_hook=unique)


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def valid_sha(s):
    return re.fullmatch("[a-f0-9]{64}", s or "")


def emit(case, **fields):
    print(json.dumps(dict(case=case, ok=True, **fields), ensure_ascii=False))


def single(rows, name):
    found = [r for r in rows if r["case"] == name]
    check(len(found) == 1 and found[0]["ok"] is True, "missing_duplicate_or_failed_" + name)
    return found[0]


def load(directory, trial="natural4", origin="natural3"):
    check(all(re.fullmatch("[a-z][a-z0-9-]*", n) for n in (trial, origin)) and trial != origin, "invalid_label")
    directory = Path(directory)

    def rows(filename):
        return [decode(line) for line in (directory / (filename + ".jsonl")).read_text().splitlines()]

    data = {case: rows(trial + "-" + case) for case in
            ("waiting", "start", "pending-oss", "ui", "delivery", "confirm")}
    data.update(seed=rows("seed"), chat=decode((directory / (trial + "-chat.json")).read_text()),
                original=rows(origin + "-start"), prior_delivery=rows(origin + "-delivery"),
                reset=rows(origin + "-reset"), marker="[QA-" + trial + "]")
    # A transient guard can precede the final snapshot. Preserve it in the verdict.
    data["early"] = rows(trial + "-oss") if (directory / (trial + "-oss.jsonl")).exists() else None
    return data


def inventory(rows, source, size, present):
    header, proof = single(rows, "prefix.inventory"), single(rows, "source.intact")
    check(proof["key"] == source["source"] and proof["sha256"] == source["sha256"]
          and proof["size"] == size, "source_changed")
    assets = [r for r in rows if r["case"] in ("asset.formation", "asset.cortex")]
    mapped = {a["key"]: (a["size"], a["sha256"]) for a in assets}
    check(len(assets) == len(mapped) == header["mapped"] and not header["unexpected"] and not header["missing"]
          and header["objects"] == len(mapped) + 1 + int(present)
          and len(rows) == len(mapped) + 3 + int(present)
          and all(type(n) is int and n > 0 and valid_sha(h) for n, h in mapped.values()), "inventory_mismatch")
    single(rows, "result.only" if present else "result.absent")
    return mapped


def report(reply, task, graph, event, expected, size, vault):
    blocks = re.findall(r"(?ms)^```kernuq-report[ \t]*\r?\n(.*?)\r?\n```[ \t]*$", reply)
    check(len(blocks) == 1 and reply.count("```kernuq-report") == 1, "report_count")
    card = decode(blocks[0])

    def field(items, label, value, prefix):
        matches = [item[value] for item in items if item[label].startswith(prefix)]
        check(len(matches) == 1, "missing_or_duplicate_report_field")
        return matches[0]

    batch, count, status = [field(card["metrics"], "label", "value", k) for k in ("批次", "合格数", "状态")]
    check(batch == expected["batch"] and type(count) is int and count == expected["accepted"], "report_metrics")
    check("已完成" in status and "审批通过" in status, "report_status")
    info, write, read = [field(card["notes"], "title", "message", k) for k in ("任务信息", "写入结果", "读回校验")]
    rid = task.split("/")[-1]
    check(task in info and set(re.findall(r"frun_[a-z0-9_-]+", reply)) == {rid}
          and graph.split("/")[-1] in info and set(re.findall(r"evt_[a-z0-9_-]+", reply)) == {event}, "report_task")
    objects = re.findall(r"\{[^{}]+\}", write)
    check(len(objects) == 1 and vault in write and DEST in write and "已写入" in write
          and f"{size} 字节" in write and "逐字一致" in read and f"{size} 字节" in read, "report_write_read")
    body = decode(objects[0])
    check(body == expected and type(body["accepted"]) is int, "report_embedded_result")
    return sha(blocks[0])


def verify(data):
    for name in ("seed", "waiting", "start", "pending-oss", "ui", "delivery", "confirm", "prior_delivery", "reset"):
        check(data[name] and all(row["ok"] is True for row in data[name]), "failed_" + name)
    for name in ("seed", "waiting", "ui", "delivery", "prior_delivery"):
        check(len(data[name]) == 1, "duplicate_" + name)
    seed, wait, chat = single(data["seed"], "seed"), single(data["waiting"], "waiting_dependency"), data["chat"]
    source = seed["invoice"]
    raw = json.dumps(source, separators=(",", ":"))
    check(set(source) == {"batch", "received", "damaged"} and re.fullmatch("PO-[0-9A-F]{8}", source["batch"])
          and type(source["received"]) is type(source["damaged"]) is int and 0 <= source["damaged"] <= source["received"]
          and sha(raw) == seed["sha256"] and re.fullmatch(r"incoming/[a-f0-9]{10}\.json", seed["source"]), "seed")
    expected = dict(batch=source["batch"], accepted=source["received"] - source["damaged"])
    start, original = data["start"], data["original"]
    turn, current, prior = single(start, "cortex.turn"), single(start, "formation"), single(original, "formation")
    task, graph = current["task"], current["formation"]
    check(re.fullmatch(r"org://task/formation/frun_[0-9a-f]{12}", task)
          and re.fullmatch("org://formation/[a-zA-Z0-9_-]+", graph)
          and wait["reason"] == "job_running" and type(wait["seq"]) is int and wait["seq"] > 0
          and wait["run"] == chat["run"] and re.fullmatch("run_[0-9a-f-]{36}", chat["run"])
          and turn["state"] == "waiting_dependency" and chat["prompt"].startswith(data["marker"] + " ")
          and graph in chat["prompt"] and chat["model"] == turn["model"] and turn["model"].startswith("qwen4-"),
          "wrong_waiting_run")
    check(current["reused"] is True and current["deployed"] is False and prior["deployed"] is True
          and prior["task"] != task and prior["formation"] == graph and prior["revision"] == current["revision"]
          and current["state"] == "awaiting_hitl" and prior["stages"] == current["stages"] == 2, "graph_reuse")
    old = single(data["prior_delivery"], "autonomous.delivery")
    dispatch = [r for r in original if r["case"] == "cortex.tool" and r["action"] in ("run", "start")
                and r["tool"] == "tool://cortex/manage_formations"]
    check(len(dispatch) == 1 and dispatch[0]["ok"] is True and dispatch[0]["status"] == "completed"
          and single(original, "awaiting_browser")["event_id"] == old["event_id"]
          and single(original, "awaiting_browser")["task"] == prior["task"]
          and old["sha256"] == single(data["reset"], "delete.verified")["sha256"], "original_dispatch")
    check(old["task"] == prior["task"] and old["formation"] == graph and single(data["reset"], "prefix.reset")["remaining"] > 0
          and single(data["reset"], "delete.verified")["key"] == DEST, "previous_task")
    tools = [r for r in start if r["case"] == "cortex.tool"]
    check(len(tools) == 1 and tools[0]["tool"] == "tool://cortex/manage_formations"
          and tools[0]["action"] in ("run", "start") and tools[0]["status"] == "completed", "dispatch_count")
    stages, prior_stages = ([r for r in rows if r["case"] == "stage"] for rows in (start, original))
    bindings = [r for r in start if r["case"] == "session.binding"]
    check(len(stages) == len(prior_stages) == len(bindings) == 2 and len({s["harness"] for s in stages}) == 2,
          "stage_count")
    for i, (stage, base, binding) in enumerate(zip(stages, prior_stages, bindings)):
        check(base["ok"] is True and base["saved_by_turn"] is True and stage["saved_by_turn"] is False
              and all(stage[k] == base[k] for k in ("node", "revision", "harness", "pinned_tools"))
              and stage["harness"] == binding["harness"] and binding["provider"].startswith("provider://llm/local/qwen4-")
              and stage["scoped"] is True and stage["state"] == ("completed", "awaiting_hitl")[i]
              and stage["session"] == f"{task}/session/stage_{i+1}_" + stage["node"]
              and sorted(stage["pinned_tools"]) == sorted(([LIST, READ], [READ, WRITE])[i]), "stage_binding")
    trajectory = [r for r in start if r["case"].startswith("session.") and r["case"] != "session.binding"]
    seq = [r["seq"] for r in trajectory]
    check([(r["case"], r["tool"]) for r in trajectory] ==
          [("session.tool_call", LIST), ("session.tool_result", LIST), ("session.tool_call", READ),
           ("session.tool_result", READ), ("session.tool_call", WRITE), ("session.hitl_pause", WRITE)]
          and all(r["case"] == "session." + r["status"] for r in trajectory)
          and all(type(n) is int and n > 0 for n in seq) and valid_sha(trajectory[4]["call_id_sha256"])
          and seq == sorted(set(seq)) and all(trajectory[i]["call_id_sha256"] == trajectory[i+1]["call_id_sha256"]
          and valid_sha(trajectory[i]["call_id_sha256"]) for i in (0, 2)), "stage_trajectory")
    chain = single(start, "chain")
    check(chain["linked"] is chain["listed"] is chain["source_match"] is True
          and chain["requests"] == chain["pauses"] == 1, "not_one_request")
    emit("resume.dispatch", run=wait["run"], initial_trace=turn["trace"], task=task, original_task=prior["task"],
         formation=graph, revision=current["revision"], dispatches=1)
    pending, ui = single(start, "awaiting_browser"), single(data["ui"], "browser.approved")
    shadow, event = pending["shadow"], pending["event_id"]
    check(pending is start[-1] and pending["task"] == task and pending["decision"] == "pending"
          and pending["state"] == current["state"] and re.fullmatch("evt_[a-f0-9]{16}", event)
          and old["event_id"] != event and pending["payload_match"] is pending["stage_event_match"] is pending["card_match"] is True
          and shadow["storage_match"] is True and shadow["key"] == DEST and shadow["content"] == expected
          and type(shadow["content"]["accepted"]) is int and ui["via"] == "web_ui"
          and ui["event_id"] == event and sorted(ui["fields"]) == ["accepted", "batch"]
          and ui["args_sha256"] == shadow["args_sha256"], "approval")
    vaults = re.findall("vault://data/storage/kqqa-llm-[a-f0-9]{16}", chat["prompt"])
    check(len(vaults) == 1, "scope")
    delivery = single(data["delivery"], "autonomous.delivery")
    content = single(data["confirm"], "result.content")
    # Reconstruct the actual byte representation by matching its independent SDK digest.
    variants = [json.dumps(obj, separators=sep) for obj in (expected, dict(reversed(list(expected.items()))))
                for sep in ((", ", ": "), (",", ":"))]
    body = next((v for v in variants if sha(v) == content["sha256"]), None)
    check(body and len(body.encode()) == content["size"], "unverified_bytes")
    args = dict(key=DEST, storage_uri=vaults[0], content=body, content_type="application/json")
    check(sha(json.dumps(args, sort_keys=True, separators=(",", ":"))) == ui["args_sha256"], "approval_payload_hash")
    before = inventory(data["pending-oss"], seed, len(raw), False)
    check("asset/formations/" + prior["task"].split("/")[-1] + ".md" in before, "previous_asset")
    emit("resume.approval", event_id=event, via=ui["via"], args_sha256=ui["args_sha256"], absent_before=True)
    check(delivery["task"] == task and delivery["event_id"] == event and delivery["formation"] == graph
          and delivery["seq"][:2] == seq[-2:] and delivery["seq"] == sorted(set(delivery["seq"]))
          and len(delivery["seq"]) in (5, 6) and all(type(n) is int for n in delivery["seq"])
          and type(delivery["written"]) is type(delivery["readback"]) is int
          and delivery["written"] == delivery["readback"] == 1
          and valid_sha(delivery["output_sha256"]) and delivery["sha256"] == content["sha256"]
          and delivery["expected"] == content["expected"] == expected
          and type(delivery["expected"]["accepted"]) is type(content["expected"]["accepted"]) is int, "delivery")
    after = inventory(data["confirm"], seed, len(raw), True)
    asset = "asset/formations/" + task.split("/")[-1] + ".md"
    check(set(before.items()) <= set(after.items()) and asset not in before and asset in after
          and [k for k in after.keys() - before.keys() if k.startswith("asset/formations/")] == [asset]
          and single(data["confirm"], "result.only")["unexpected"] == 0, "formation_result")
    transient = data["early"]
    if transient is not None and transient != data["confirm"]:
        check(transient == [dict(case="chain.guard", ok=False, reason="empty_dispatch")], "unknown_early_failure")
    emit("resume.delivery", sha256=content["sha256"], size=content["size"], written=1, readback=1,
         intermediate_guard="empty_dispatch" if transient and transient != data["confirm"] else None)
    check(chat["status"] == "succeeded" and chat["trace"] != turn["trace"]
          and all(re.fullmatch("trc_[a-f0-9]+_[a-f0-9]+", t) for t in (turn["trace"], chat["trace"]))
          and chat["tools"] == [{"name":"manage_formations", "action":"run_status", "status":"completed"}],
          "resume_not_status_only")
    report_hash = report(chat["reply"], task, graph, event, expected, content["size"], vaults[0])
    emit("resume.report", trace=chat["trace"], state=chat["status"], status_calls=1, report_sha256=report_hash,
         task=task, **expected)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("traces")
    cli.add_argument("--trial", default="natural4")
    cli.add_argument("--origin", default="natural3")
    args = cli.parse_args()
    try:
        verify(load(args.traces, args.trial, args.origin))
    except Exception as exc:
        why = str(exc) if isinstance(exc, EvidenceError) else type(exc).__name__
        print(json.dumps(dict(case="resume.guard", ok=False, reason=why)))
        sys.exit(1)
