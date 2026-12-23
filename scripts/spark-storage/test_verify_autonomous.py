"""Replay the archived natural-language evidence in memory. Never edit the source artifacts."""
import contextlib
import io
import json
import runpy
import unittest
from copy import deepcopy
from pathlib import Path

HERE = Path(__file__).resolve().parent
AUDIT = runpy.run_path(str(HERE / "verify-autonomous.py"))
TRACES = HERE.parents[1] / "runs" / "spark-1223-cloud-chain" / "traces"


class VerifyAutonomousTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = AUDIT["load"](TRACES)

    def test_original(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            AUDIT["verify"](self.data)
        rows = [json.loads(line) for line in output.getvalue().splitlines()]
        self.assertEqual([r["case"] for r in rows], ["resume.dispatch", "resume.approval", "resume.delivery", "resume.report"])
        self.assertEqual(rows[-1]["accepted"], self.data["delivery"][0]["expected"]["accepted"])
        self.assertNotIn("vault://", output.getvalue())

    def fail_closed(self, data):
        with contextlib.redirect_stdout(io.StringIO()), self.assertRaises(AUDIT["EvidenceError"]):
            AUDIT["verify"](data)

    def test_reject_wrong_chain(self):
        for path, wrong in [
            (("waiting", 0, "run"), "foreign"),
            (("start", -1, "event_id"), "evt_0000000000000000"),
            (("ui", 0, "args_sha256"), "a"*64),
            (("ui", 0, "via"), "rpc"),
            (("delivery", 0, "written"), 2),
            (("delivery", 0, "readback"), 0),
            (("delivery", 0, "seq", 0), -1),
            (("confirm", -2, "sha256"), "b"*64),
            (("pending-oss", -1, "ok"), False),
            (("chat", "status"), "failed"),
            (("chat", "trace"), self.data["start"][0]["trace"]),
            (("chat", "tools", 0, "action"), "run"),
        ]:
            with self.subTest(path=path):
                data = deepcopy(self.data)
                item = data
                for key in path[:-1]:
                    item = item[key]
                item[path[-1]] = wrong
                self.fail_closed(data)

    def test_reject_duplicate_dispatch(self):
        data = deepcopy(self.data)
        run = next(r for r in data["start"] if r["case"] == "cortex.tool" and r["action"] == "run")
        data["start"].insert(2, run)
        self.fail_closed(data)

    def test_reject_bad_card_even_when_plain_text_still_matches(self):
        for part in ("id", "batch", "accepted", "duplicate", "readback"):
            with self.subTest(part=part):
                data = deepcopy(self.data)
                before, fenced = data["chat"]["reply"].split("```kernuq-report\n")
                block, after = fenced.split("\n```", 1)
                card = json.loads(block)
                if part == "id":
                    card["notes"][0]["message"] = "wrong task"
                elif part == "batch":
                    card["metrics"][0]["value"] = "PO-00000000"
                elif part == "accepted":
                    card["metrics"][1]["value"] = str(card["metrics"][1]["value"])
                elif part == "duplicate":
                    card["metrics"].append(card["metrics"][1])
                else:
                    card["notes"][2]["message"] = "not checked"
                data["chat"]["reply"] = before + "```kernuq-report\n" + json.dumps(card) + "\n```" + after
                self.fail_closed(data)


if __name__ == "__main__":
    unittest.main()
