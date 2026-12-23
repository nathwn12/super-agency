"""Dracula-pattern port checks: durable store, approval gates, retry classes,
uncertain-call verdicts, budgets, and random-sequence invariants.

These drive the real dispatch CLI and Mission loop. No model is started.
"""
from pathlib import Path
import json
import random
import sqlite3
import subprocess
import sys
import tempfile
import unittest

from dispatch import Mission, MissionStore

ROOT = Path(__file__).resolve().parent


def job(key, after=(), **extra):
    row = dict(id=key, task="backend architect", check="test")
    if after:
        row["after"] = list(after)
    row.update(extra)
    return row


def passed(key, **extra):
    event = dict(id=key, state="passed", terminal=True, evidence="test output")
    event.update(extra)
    return event


class DurableStore(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def test_store_roundtrip_restores_mission_midflight(self):
        payload = dict(run="store-1", jobs=[job("a"), job("b", after=["a"])])
        mission = Mission(payload["run"], payload["jobs"])
        mission.advance()
        store = MissionStore(self.dir / "missions.sqlite")
        store.save(payload["run"], payload, mission.snapshot(),
                   dict(id="a", state="started"))
        restored = Mission.restore(*store.load(payload["run"])[:2])
        out = restored.advance(passed("a"))
        self.assertEqual(out["active"], ["b"])
        out = restored.advance(passed("b"))
        self.assertTrue(out["complete"])
        self.assertEqual(store.load(payload["run"])[2], 1)
        store.close()

    def test_store_refuses_foreign_format_version(self):
        path = self.dir / "foreign.sqlite"
        con = sqlite3.connect(path)
        con.execute("PRAGMA user_version = 99")
        con.commit()
        con.close()
        with self.assertRaises(ValueError):
            MissionStore(path)

    def test_cli_store_resumes_after_process_kill(self):
        store = self.dir / "cli.sqlite"
        payload = dict(run="cli-1", jobs=[job("a"), job("b", after=["a"])])
        proc = subprocess.Popen(
            [sys.executable, "-I", "-B", str(ROOT / "dispatch.py"),
             "--store", str(store)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, encoding="utf8", cwd=str(ROOT))
        proc.stdin.write(json.dumps(payload) + "\n")
        proc.stdin.flush()
        first = json.loads(proc.stdout.readline())
        self.assertEqual(first["active"], ["a"])
        proc.stdin.write(json.dumps(passed("a")) + "\n")
        proc.stdin.flush()
        second = json.loads(proc.stdout.readline())
        self.assertEqual(second["active"], ["b"])
        proc.kill()
        proc.wait(timeout=10)
        proc.stdin.close()
        proc.stdout.close()
        proc2 = subprocess.Popen(
            [sys.executable, "-I", "-B", str(ROOT / "dispatch.py"),
             "--store", str(store)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            text=True, encoding="utf8", cwd=str(ROOT))
        proc2.stdin.write(json.dumps(payload) + "\n")
        proc2.stdin.flush()
        resumed = json.loads(proc2.stdout.readline())
        self.assertEqual(resumed["active"], ["b"])
        proc2.stdin.write(json.dumps(passed("b")) + "\n")
        proc2.stdin.flush()
        final = json.loads(proc2.stdout.readline())
        proc2.stdin.close()
        proc2.wait(timeout=10)
        proc2.stdout.close()
        self.assertTrue(final["complete"])


class ApprovalGate(unittest.TestCase):
    def test_approval_gate_pauses_until_approved(self):
        mission = Mission("appr-1", [job("a", requires_approval=True),
                                     job("b", after=["a"])])
        out = mission.advance()
        self.assertEqual(out["assign"], [])
        self.assertEqual(out["approvals"], ["a"])
        out = mission.advance(dict(id="a", state="approved",
                                   evidence="lead approved"))
        self.assertEqual([row["id"] for row in out["assign"]], ["a"])
        out = mission.advance(passed("a"))
        self.assertEqual(out["active"], ["b"])

    def test_approval_rejection_blocks_dependents(self):
        mission = Mission("appr-2", [job("a", requires_approval=True),
                                     job("b", after=["a"])])
        mission.advance()
        out = mission.advance(dict(id="a", state="rejected", terminal=True,
                                   evidence="lead said no"))
        self.assertEqual(out["blocked"], {"b": "a"})
        self.assertEqual(mission.results["a"]["cause"], "approval_rejected")


class RetryAndUncertain(unittest.TestCase):
    def test_unknown_never_holds_uncertain_until_verdict(self):
        mission = Mission("unc-1", [job("a", retry="never")])
        mission.advance()
        out = mission.advance(dict(id="a", state="unknown"))
        self.assertEqual(out["uncertain"], ["a"])
        self.assertEqual(out["active"], [])
        with self.assertRaises(ValueError):
            mission.advance(passed("a"))
        out = mission.advance(dict(id="a", state="uncertain_resolved",
                                   outcome="did_not_happen",
                                   evidence="provider log shows no call"))
        self.assertEqual([row["id"] for row in out["assign"]], ["a"])
        out = mission.advance(passed("a"))
        self.assertTrue(out["complete"])

    def test_uncertain_happened_is_terminal_failure(self):
        mission = Mission("unc-2", [job("a", retry="never"),
                                    job("b", after=["a"])])
        mission.advance()
        mission.advance(dict(id="a", state="unknown"))
        out = mission.advance(dict(id="a", state="uncertain_resolved",
                                   outcome="happened",
                                   evidence="refund settled at provider"))
        self.assertEqual(mission.results["a"]["cause"], "uncertain_happened")
        self.assertEqual(out["blocked"], {"b": "a"})

    def test_unknown_idempotent_auto_retries(self):
        mission = Mission("ret-1", [job("a", retry="idempotent")])
        mission.advance()
        out = mission.advance(dict(id="a", state="unknown"))
        self.assertEqual(out["retried"], ["a"])
        self.assertEqual(out["uncertain"], [])
        self.assertEqual([row["id"] for row in out["assign"]], ["a"])
        out = mission.advance(passed("a"))
        self.assertTrue(out["complete"])


class BudgetsAndContracts(unittest.TestCase):
    def test_budget_exceeded_converts_pass_and_blocks(self):
        mission = Mission("bud-1", [job("a", budget={"calls": 2}),
                                    job("b", after=["a"])])
        mission.advance()
        out = mission.advance(passed("a", usage={"calls": 3}))
        self.assertEqual(mission.results["a"]["state"], "failed")
        self.assertEqual(mission.results["a"]["cause"], "budget_exceeded")
        self.assertEqual(out["usage"]["a"]["calls"], 3)
        self.assertEqual(out["blocked"], {"b": "a"})

    def test_contract_validation_rejects_bad_fields(self):
        for extra in (dict(retry="sometimes"), dict(retry=3),
                      dict(requires_approval="yes"),
                      dict(budget={"calls": 0}),
                      dict(budget={"tokens": -1}),
                      dict(budget={"dollars": 5}),
                      dict(budget="lots")):
            with self.assertRaises(ValueError, msg=str(extra)):
                Mission("bad", [job("a", **extra)])

    def test_random_event_sequences_never_leak_seats(self):
        for seed in range(12):
            rng = random.Random(seed)
            jobs = [job(f"j{i}") for i in range(6)]
            mission = Mission(f"rnd-{seed}", jobs)
            total_seats = sum(len(v) for v in mission.roster["teams"].values())
            out = mission.advance()
            guard = 0
            while not out["settled"] and guard < 200:
                guard += 1
                active = list(out["active"])
                if not active:
                    break
                key = rng.choice(active)
                state = rng.choice(["passed", "passed", "failed"])
                out = mission.advance(dict(id=key, state=state, terminal=True,
                                           evidence="random receipt"))
                free = len(mission.free)
                self.assertEqual(free + len(mission.running), total_seats)
                self.assertLessEqual(free, total_seats)
            self.assertTrue(out["settled"], f"seed {seed} never settled")


if __name__ == "__main__":
    unittest.main()
