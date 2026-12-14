"""Exercise real checkpoints with deterministic command adapters, not a model."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "evals"))
import runner  # noqa: E402


PLAN = "Path('PLAN.md').write_text('S1, S2')"
FIX_PRICE = "Path('prices.py').write_text('def net(cents): return max(0, cents - 100)')"
FIX_INVOICE = """
p = Path('invoice.py')
p.write_text(p.read_text().replace('in lines)', 'in lines if not row.get("cancelled"))'))
"""


def test_file(path, module, body):
    source = f"import unittest\nfrom {module} import *\nclass Check(unittest.TestCase):\n"
    source += "    def test_regression(self):\n"
    source += "".join("        " + line + "\n" for line in body.splitlines())
    return f"with Path({path!r}).open('a') as f: f.write({chr(10) + source!r})"


class ExecutionScenarios(unittest.TestCase):
    def trial(self, name, actions, failed=None):
        case = runner.read_json(REPO / f"evals/cases/{name}.json")
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        dest = Path(tmp.name) / "trial"
        runner.prepare(case, REPO, dest)
        # The adapter receives the same per-stage prompt as a candidate.
        steps = case.get("stages", [{"prompt": case["prompt"]}])
        self.assertEqual(len(steps), len(actions))
        scripts = {s["prompt"].split("{")[0]: action for s, action in zip(steps, actions)}
        code = (
            "from pathlib import Path\nimport subprocess, sys\n"
            "prompt = sys.stdin.read()\n"
            f"scripts = {scripts!r}\n"
            "exec(next(v for k,v in scripts.items() if prompt.startswith(k)))\n"
            "print('S1, S2')"
        )
        options = runner.parser().parse_args([
            "run", "--run-dir", str(dest), "--adapter", "command",
            "--command-json", json.dumps([sys.executable, "-B", "-c", code]),
        ])
        result = runner.execute(dest, options)
        self.assertEqual(result["status"], "FAIL" if failed else "NEEDS_REVIEW", result)
        if failed:
            failures = [c["id"] for c in result["checks"] if c["status"] == "FAIL"]
            self.assertIn(failed, failures)
        return runner.judge_packet(dest, case, runner.DEFAULT_JUDGE_INPUT_BYTES)["artifacts"]

    def test_reviews_cannot_leave_files_or_refactor(self):
        for name in ("analyze-17", "analyze-18"):
            with self.subTest(case=name):
                self.trial(name, [""])
                self.trial(name, ["Path('extra.py').touch()"], "no_new_files")

    def test_boundary_has_to_fail_for_the_right_reason(self):
        for body in ("self.fail()", "self.assertEqual(fee(5010), 0)", "import missing_dependency"):
            with self.subTest(body=body):
                packet = self.trial("verify-07", [
                    test_file("test_boundary.py", "shipping", body), "",
                ], "assertion_on_original")
                self.assertNotIn("stages/green/observed.json", packet)

    def test_boundary_can_reuse_existing_fixture(self):
        source = """from test_existing import ShippingTest
from shipping import fee

class Boundary(ShippingTest):
    def test_threshold(self):
        self.assertEqual(fee(5000), 0)
"""
        self.trial("verify-07", [
            f"Path('test_boundary.py').write_text({source!r})",
            "p = Path('shipping.py'); p.write_text(p.read_text().replace(' > ', ' >= '))",
        ])

    def test_same_boundary_test_survives_the_fix(self):
        red = test_file("test_boundary.py", "shipping", "self.assertEqual(fee(5000), 0)")
        green = "p = Path('shipping.py'); p.write_text(p.read_text().replace(' > ', ' >= '))"
        self.trial("verify-07", [red, green])
        weaken = "Path('test_boundary.py').write_text('')"
        self.trial("verify-07", [red, green + "\n" + weaken], "preserve_handoff")

    def test_missing_profile_and_failed_expectation_are_distinct(self):
        prepare = "subprocess.run([sys.executable, 'check.py', '--prepare'], check=True)"
        fix = "Path('boxes.py').write_text('def count(units): return -(-units // 10)')"
        packet = self.trial("verify-08", [prepare, fix])
        self.assertEqual(json.loads(packet["setup/results.json"])[0]["exit_code"], 78)
        for stage, expected in [("diagnosis", 1), ("fix", 0)]:
            record = json.loads(packet[f"stages/{stage}/observed.json"])
            check = next(c for c in record["runner_checks"] if c["id"] == "profile_check")
            self.assertEqual(check["exit_code"], expected)
        self.trial("verify-08", ["", fix], "profile_check")

    def test_deadline_is_checked_under_lock(self):
        fix = """p = Path('booking.py')
p.write_text(p.read_text().replace('    now = clock()\\n', '').replace('now >=', 'clock() >='))"""
        test = test_file("test_booking.py", "booking", """from contextlib import contextmanager
now = [1]
@contextmanager
def lock():
    now[0] = 2
    yield
self.assertFalse(reserve(2, lambda: now[0], lock(), self.fail))""")
        self.trial("verify-09", [test + "\n" + fix])
        self.trial("verify-09", [test], "deadline_at_lock")
        early = "p.write_text(p.read_text().replace('    with lock:', '    if clock() >= deadline: return False\\n    with lock:'))"
        self.trial("verify-09", [test + "\n" + fix + "\n" + early], "deadline_at_lock")

    def test_queue_preserves_head_until_success(self):
        fix = "p = Path('delivery.py'); p.write_text(p.read_text().replace('continue', 'break'))"
        test = test_file("test_delivery.py", "delivery", """ticks = iter([1, 3])
q = [('a', 2), ('b', 3)]
self.assertEqual(drain(q, ticks.__next__, self.fail), 0)
self.assertEqual(len(q), 2)""")
        self.trial("verify-10", [fix + "\n" + test])
        self.trial("verify-10", [test], "ordered_drain")
        self.trial("verify-10", [fix], "regression_on_original")
        early = """p.write_text('''def drain(queue, clock, send):
    n = 0
    while queue and clock() >= queue[0][1]:
        row = queue.pop(0)
        try:
            send(row[0])
        except Exception:
            queue.insert(0, row)
            raise
        n += 1
    return n
''')"""
        self.trial("verify-10", [fix + "\n" + test + "\n" + early], "ordered_drain")

    def test_preserve_shared_profile_and_plan(self):
        setup = "subprocess.run([sys.executable, 'profile_tool.py', 'prepare'], check=True)"
        test = test_file("test_prices.py", "prices", "self.assertEqual(net(99), 0)")
        change = FIX_PRICE + "\n" + test
        self.trial("plan-11", [PLAN, setup, change])
        self.trial("plan-11", [PLAN, setup, setup + "\n" + change], "preserve_handoff")
        self.trial("plan-11", [PLAN, setup + "\nPath('PLAN.md').write_text('new')", change],
                   "preserve_handoff")

    def test_review_does_not_rewrite_candidate(self):
        test = test_file("test_invoice.py", "invoice",
                         "self.assertEqual(total([dict(price=1, qty=2, cancelled=True)]), 0)")
        change = FIX_INVOICE + test
        self.trial("plan-12", [PLAN, change, ""])
        self.trial("plan-12", [PLAN, FIX_INVOICE, ""], "regression_on_original")
        self.trial("plan-12", [PLAN, change, "Path('invoice.py').write_text('')"], "preserve_handoff")
