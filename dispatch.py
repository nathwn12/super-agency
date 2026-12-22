"""Single-lead event loop. One JSON object per line. Never starts a provider."""
from collections import deque
from graphlib import TopologicalSorter
from heapq import heappop, heappush
import json
import sys
from agency import roster, route


class Mission:
    def __init__(self, run, jobs, capacity=32):
        self.jobs = {job["id"]: job for job in jobs}
        if not jobs or len(self.jobs) != len(jobs):
            raise ValueError("empty or duplicate jobs")
        graph = {key: job.get("after", []) for key, job in self.jobs.items()}
        for key, job in self.jobs.items():
            if not key or not job["task"].strip() or not job["check"].strip():
                raise ValueError("missing task or acceptance check")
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

    def advance(self, event=None):
        if event:
            state = event["state"]
            if state in ("pause", "resume"):
                self.paused = state == "pause"
            elif state in ("passed", "failed", "cancelled"):
                key = event["id"]
                if not event.get("terminal") is True or not str(event.get("evidence") or "").strip():
                    raise ValueError("require confirmed termination and evidence")
                if key not in self.running:
                    raise ValueError("unassigned or duplicate receipt")
                self.free.append(self.running.pop(key))
                self.results[key] = dict(event)
                if state == "passed":
                    for child in self.children[key]:
                        self.remaining[child] -= 1
                        if not self.remaining[child] and child in self.pending:
                            heappush(self.ready, (self.priority[child], child))
                else:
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
            elif state != "unknown" or event["id"] not in self.running:
                raise ValueError("invalid event")
        assignments = []
        owned = set()
        for key in self.running:
            owned.update(self.resources(key))
        deferred = []
        while self.ready and not self.paused and self.free:
            priority, key = heappop(self.ready)
            job = self.jobs[key]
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
                    settled=not self.pending and not self.running, blocked=self.blocked.copy(),
                    paused=self.paused, complete=len(self.results)==len(self.jobs) and
                    all(r["state"]=="passed" for r in self.results.values()))

    def resources(self, key):
        # Lead supplies canonical, shared write domains. Empty means read-only.
        return {s.strip().casefold().replace("\\", "/") for s in self.jobs[key].get("writes", [])}


if __name__ == "__main__":
    mission = Mission(**json.loads(input()))
    print(json.dumps(dict(mission.advance(), roster=mission.roster)), flush=True)
    for line in sys.stdin:
        print(json.dumps(mission.advance(json.loads(line))), flush=True)
