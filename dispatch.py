"""Single-lead event loop. One JSON object per line. Never starts a provider.

Dracula-pattern port (danieljvdm/dracula, engine semantics reimplemented here):
- Durable runs: MissionStore (SQLite, stdlib only) persists an append-only
  event stream plus a small checkpoint snapshot per run, keyed by run ID.
  A later process restores the mission and continues where it stopped.
- Approval gates: jobs with requires_approval park in `approvals` until an
  approved/rejected event arrives. Rejection is a terminal failure.
- Typed retry classes: retry is "never", "read_only", or "idempotent".
  Unknown outcomes on never-retry jobs park in `uncertain` until a human
  verdict (uncertain_resolved) says what happened. Read-only/idempotent
  jobs requeue automatically and are recorded in `retried`.
- Budgets: per-job budget {calls, tokens} charged from receipt `usage`.
  Exceeding a budget converts a pass into a budget_exceeded failure.
Contracts are validated at submission (the boundary check). Jobs without
the new fields keep the legacy behavior exactly, including `unknown`.
"""
from collections import deque
from graphlib import TopologicalSorter
from heapq import heappop, heappush
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from agency import roster, route

RETRY_CLASSES = {"never", "read_only", "idempotent"}
BUDGET_KEYS = {"calls", "tokens"}


def _validate_contract(job):
    retry = job.get("retry")
    if retry is not None and retry not in RETRY_CLASSES:
        raise ValueError("retry must be never, read_only, or idempotent")
    if "requires_approval" in job and not isinstance(job["requires_approval"], bool):
        raise ValueError("requires_approval must be a boolean")
    budget = job.get("budget")
    if budget is not None:
        if not isinstance(budget, dict) or not budget or set(budget) - BUDGET_KEYS:
            raise ValueError("budget keys must be a nonempty subset of calls/tokens")
        for value in budget.values():
            if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
                raise ValueError("budget values must be positive integers")


class Mission:
    def __init__(self, run, jobs, capacity=30):
        self.jobs = {job["id"]: job for job in jobs}
        if not jobs or len(self.jobs) != len(jobs):
            raise ValueError("empty or duplicate jobs")
        graph = {key: job.get("after", []) for key, job in self.jobs.items()}
        for key, job in self.jobs.items():
            if not key or not job["task"].strip() or not job["check"].strip():
                raise ValueError("missing task or acceptance check")
            _validate_contract(job)
            resources = job.get("writes", [])
            if not isinstance(resources, list) or any(not isinstance(s, str) or not s.strip() for s in resources):
                raise ValueError("writes must be a list of nonempty shared domain names")
            if not isinstance(key, str) or not key.strip():
                raise ValueError("job IDs must be nonempty strings")
            if not isinstance(graph[key], list) or any(not isinstance(d, str) or not d.strip() for d in graph[key]):
                raise ValueError("after must be a list of nonempty job IDs")
            if set(graph[key]) - self.jobs.keys():
                raise ValueError("missing prerequisite")
        self.order = list(TopologicalSorter(graph).static_order())
        self.blocked = {}
        self.roster = roster(len(jobs), run, capacity)
        self.free = deque((m, seat) for m, team in self.roster["teams"].items() for seat in team)
        self.running = {}
        self.results = {}
        # Preserve input priority, but visit only jobs whose prerequisites passed.
        self.pending = dict.fromkeys(self.jobs)
        self.priority = {key: i for i, key in enumerate(self.jobs)}
        self.children = {key: [] for key in self.jobs}
        self.remaining = {}
        self.ready = []
        for key, deps in graph.items():
            self.remaining[key] = len(deps)
            if not deps:
                self.ready.append((self.priority[key], key))
            for dep in deps:
                self.children[dep].append(key)
        self.paused = False
        self.approvals = []
        self.approved = set()
        self.uncertain = {}
        self.retried = []
        self.usage = {}
        self.contracts = {
            key: dict(retry=job.get("retry"),
                      requires_approval=bool(job.get("requires_approval")),
                      budget=job.get("budget"))
            for key, job in self.jobs.items()}

    def snapshot(self):
        return dict(jobs=self.jobs, order=self.order, blocked=self.blocked,
                    roster=self.roster, free=[list(s) for s in self.free],
                    running=self.running, results=self.results,
                    pending=list(self.pending), priority=self.priority,
                    children=self.children, remaining=self.remaining,
                    ready=[list(r) for r in self.ready], paused=self.paused,
                    approvals=list(self.approvals), approved=sorted(self.approved),
                    uncertain=self.uncertain, retried=list(self.retried),
                    usage=self.usage, contracts=self.contracts)

    @classmethod
    def restore(cls, payload, snap):
        mission = cls.__new__(cls)
        mission.jobs = snap["jobs"]
        mission.order = snap["order"]
        mission.blocked = snap["blocked"]
        mission.roster = snap["roster"]
        mission.free = deque(tuple(s) for s in snap["free"])
        mission.running = {k: tuple(v) for k, v in snap["running"].items()}
        mission.results = snap["results"]
        mission.pending = dict.fromkeys(snap["pending"])
        mission.priority = snap["priority"]
        mission.children = snap["children"]
        mission.remaining = snap["remaining"]
        mission.ready = [tuple(r) for r in snap["ready"]]
        mission.paused = snap["paused"]
        mission.approvals = list(snap.get("approvals", []))
        mission.approved = set(snap.get("approved", []))
        mission.uncertain = snap.get("uncertain", {})
        mission.retried = list(snap.get("retried", []))
        mission.usage = snap.get("usage", {})
        mission.contracts = snap.get("contracts") or {
            key: dict(retry=job.get("retry"),
                      requires_approval=bool(job.get("requires_approval")),
                      budget=job.get("budget"))
            for key, job in mission.jobs.items()}
        return mission

    def _block_dependents(self):
        for child in self.order:
            if child in self.results:
                continue
            for dep in self.jobs[child].get("after", []):
                if dep in self.results and self.results[dep]["state"] != "passed":
                    self.blocked[child] = dep
                    self.results[child] = dict(state="blocked", terminal=True, cause=dep)
                    break
        for child in self.blocked:
            self.pending.pop(child, None)

    def _charge(self, key, event):
        usage = event.get("usage")
        if usage is None:
            return False
        if not isinstance(usage, dict) or set(usage) - BUDGET_KEYS:
            raise ValueError("usage keys must be a subset of calls/tokens")
        spent = self.usage.setdefault(key, {})
        for name, value in usage.items():
            if isinstance(value, bool) or not isinstance(value, int) or value < 0:
                raise ValueError("usage values must be nonnegative integers")
            spent[name] = spent.get(name, 0) + value
        budget = self.contracts.get(key, {}).get("budget") or {}
        return any(spent.get(name, 0) > limit for name, limit in budget.items())

    def advance(self, event=None):
        if event:
            state = event["state"]
            if state in ("pause", "resume"):
                self.paused = state == "pause"
            elif state == "approved":
                key = event["id"]
                if key not in self.approvals or not str(event.get("evidence") or "").strip():
                    raise ValueError("approval needs a parked job and evidence")
                self.approvals.remove(key)
                self.approved.add(key)
                heappush(self.ready, (self.priority[key], key))
            elif state == "rejected":
                key = event["id"]
                if not event.get("terminal") is True or not str(event.get("evidence") or "").strip():
                    raise ValueError("require confirmed termination and evidence")
                if key not in self.approvals:
                    raise ValueError("job is not waiting for approval")
                self.approvals.remove(key)
                self.results[key] = dict(event, state="failed",
                                         cause="approval_rejected")
                self._block_dependents()
            elif state == "uncertain_resolved":
                key = event["id"]
                outcome = event.get("outcome")
                if key not in self.uncertain or outcome not in ("happened", "did_not_happen") \
                        or not str(event.get("evidence") or "").strip():
                    raise ValueError("verdict needs an uncertain job, outcome and evidence")
                del self.uncertain[key]
                if outcome == "did_not_happen":
                    self.pending[key] = None
                    heappush(self.ready, (self.priority[key], key))
                else:
                    self.results[key] = dict(event, state="failed",
                                             cause="uncertain_happened")
                    self._block_dependents()
            elif state in ("passed", "failed", "cancelled"):
                key = event["id"]
                if not event.get("terminal") is True or not str(event.get("evidence") or "").strip():
                    raise ValueError("require confirmed termination and evidence")
                if key not in self.running:
                    raise ValueError("unassigned or duplicate receipt")
                exceeded = self._charge(key, event)
                self.free.append(self.running.pop(key))
                result = dict(event)
                if exceeded:
                    result.update(state="failed", cause="budget_exceeded")
                self.results[key] = result
                if result["state"] == "passed":
                    for child in self.children[key]:
                        self.remaining[child] -= 1
                        if not self.remaining[child] and child in self.pending:
                            heappush(self.ready, (self.priority[child], child))
                else:
                    self._block_dependents()
            elif state == "unknown":
                key = event["id"]
                if key not in self.running:
                    raise ValueError("invalid event")
                self._charge(key, event)
                retry = self.contracts.get(key, {}).get("retry")
                if retry == "never":
                    seat = self.running.pop(key)
                    self.free.append(seat)
                    self.uncertain[key] = dict(retry=retry, seat=list(seat),
                                               evidence=str(event.get("evidence") or ""))
                elif retry in ("read_only", "idempotent"):
                    self.free.append(self.running.pop(key))
                    self.retried.append(key)
                    self.pending[key] = None
                    heappush(self.ready, (self.priority[key], key))
            else:
                raise ValueError("invalid event")
        assignments = []
        owned = set()
        for key in self.running:
            owned.update(self.resources(key))
        deferred = []
        while self.ready and not self.paused and self.free:
            priority, key = heappop(self.ready)
            job = self.jobs[key]
            if job.get("requires_approval") and key not in self.approved:
                if key not in self.approvals:
                    self.approvals.append(key)
                continue
            resources = self.resources(key)
            if resources & owned:
                deferred.append((priority, key))
                continue
            matches = route(job["task"])
            manager, seat = self.free.popleft()
            self.running[key] = manager, seat
            del self.pending[key]
            owned.update(resources)
            assignments.append(dict(job, manager=manager, seat=seat,
                                    candidates=[r[1] for r in matches]))
        for item in deferred:
            heappush(self.ready, item)
        return dict(assign=assignments, active=list(self.running), waiting=list(self.pending),
                    settled=not self.pending and not self.running and not self.approvals
                    and not self.uncertain,
                    blocked=self.blocked.copy(),
                    paused=self.paused, complete=len(self.results)==len(self.jobs) and
                    all(r["state"]=="passed" for r in self.results.values()),
                    approvals=list(self.approvals), uncertain=list(self.uncertain),
                    retried=list(self.retried),
                    usage={k: dict(v) for k, v in self.usage.items()})

    def resources(self, key):
        # Lead supplies canonical, shared write domains. Empty means read-only.
        return {s.strip().casefold().replace("\\", "/") for s in self.jobs[key].get("writes", [])}


class MissionStore:
    """SQLite event stream plus checkpoint per run. Refuses foreign formats."""

    VERSION = 1

    def __init__(self, path):
        self.path = str(path)
        self.con = sqlite3.connect(self.path)
        version = self.con.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, self.VERSION):
            self.con.close()
            raise ValueError(f"refusing foreign dispatch store format version {version}")
        self.con.execute("PRAGMA synchronous = FULL")
        self.con.executescript(
            "CREATE TABLE IF NOT EXISTS events(run TEXT, seq INTEGER, event TEXT,"
            " PRIMARY KEY(run, seq));"
            "CREATE TABLE IF NOT EXISTS checkpoints(run TEXT PRIMARY KEY, seq INTEGER,"
            " payload TEXT, state TEXT);")
        if version == 0:
            self.con.execute(f"PRAGMA user_version = {self.VERSION}")
        self.con.commit()

    def has(self, run):
        return self.con.execute(
            "SELECT 1 FROM checkpoints WHERE run = ?", (run,)).fetchone() is not None

    def save(self, run, payload, snapshot, event):
        with self.con:
            seq = self.con.execute(
                "SELECT COALESCE(MAX(seq), -1) + 1 FROM events WHERE run = ?",
                (run,)).fetchone()[0]
            self.con.execute("INSERT INTO events(run, seq, event) VALUES (?, ?, ?)",
                             (run, seq, json.dumps(event)))
            self.con.execute(
                "INSERT INTO checkpoints(run, seq, payload, state) VALUES (?, ?, ?, ?)"
                " ON CONFLICT(run) DO UPDATE SET seq = excluded.seq,"
                " payload = excluded.payload, state = excluded.state",
                (run, seq, json.dumps(payload), json.dumps(snapshot)))
        return seq

    def load(self, run):
        row = self.con.execute(
            "SELECT payload, state FROM checkpoints WHERE run = ?", (run,)).fetchone()
        if row is None:
            raise ValueError("unknown run")
        count = self.con.execute(
            "SELECT COUNT(*) FROM events WHERE run = ?", (run,)).fetchone()[0]
        return json.loads(row[0]), json.loads(row[1]), count

    def close(self):
        self.con.close()


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[:1] == ["dispatch"]:  # agency.py runpy entry keeps its argv
        args = args[1:]
    store_path = None
    if args[:1] == ["--store"]:
        if len(args) != 2:
            raise SystemExit("usage: dispatch.py [--store PATH]")
        store_path = args[1]
    elif args:
        raise SystemExit("usage: dispatch.py [--store PATH]")
    first = json.loads(input())
    run = first["run"]
    store = MissionStore(store_path) if store_path else None
    if store is not None and store.has(run):
        payload, snap, _ = store.load(run)
        if json.dumps(payload, sort_keys=True) != json.dumps(first, sort_keys=True):
            raise SystemExit("stored mission differs from submitted payload")
        mission = Mission.restore(payload, snap)
        print(json.dumps(dict(mission.advance(), roster=mission.roster,
                              resumed=True)), flush=True)
    else:
        mission = Mission(**first)
        out = mission.advance()
        if store is not None:
            store.save(run, first, mission.snapshot(), {"state": "submit"})
        print(json.dumps(dict(out, roster=mission.roster)), flush=True)
    for line in sys.stdin:
        if not line.strip():
            continue
        event = json.loads(line)
        out = mission.advance(event)
        if store is not None:
            store.save(run, first, mission.snapshot(), event)
        print(json.dumps(out), flush=True)
    if store is not None:
        store.close()
