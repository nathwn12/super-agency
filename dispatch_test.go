package main

import (
	"strings"
	"testing"
)

func parseObj(t *testing.T, s string) *OObj {
	t.Helper()
	v, err := parseOrderedJSON([]byte(s))
	if err != nil {
		t.Fatalf("parse %s: %v", s, err)
	}
	o, ok := v.(*OObj)
	if !ok {
		t.Fatalf("not object: %s", s)
	}
	return o
}

func jobsFrom(t *testing.T, items ...string) []*OObj {
	t.Helper()
	out := []*OObj{}
	for _, it := range items {
		out = append(out, parseObj(t, it))
	}
	return out
}

func TestDispatchBasicStreamAndDependents(t *testing.T) {
	m, err := newMission("run-1", jobsFrom(t,
		`{"id": "a", "task": "frontend developer", "writes": ["ui"], "check": "keyboard flow"}`,
		`{"id": "b", "task": "accessibility audit", "after": ["a"], "check": "focus order"}`,
	), 30)
	if err != nil {
		t.Fatal(err)
	}
	out, err := m.advance(nil)
	if err != nil {
		t.Fatal(err)
	}
	if got := dumpsJSON(out, true); !strings.Contains(got, `"active": ["a"]`) {
		t.Fatalf("expected a active, got %s", got)
	}
	out, err = m.advance(parseObj(t, `{"id": "a", "state": "passed", "terminal": true, "evidence": "report"}`))
	if err != nil {
		t.Fatal(err)
	}
	got := dumpsJSON(out, true)
	if !strings.Contains(got, `"active": ["b"]`) || !strings.Contains(got, `"complete": false`) {
		t.Fatalf("unexpected advance: %s", got)
	}
	out, err = m.advance(parseObj(t, `{"id": "b", "state": "passed", "terminal": true, "evidence": "focus"}`))
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(dumpsJSON(out, true), `"complete": true`) {
		t.Fatalf("expected complete: %s", dumpsJSON(out, true))
	}
}

func TestDispatchRejectsBadContracts(t *testing.T) {
	bad := []string{
		`{"id": "a", "task": "t", "check": "c", "retry": "sometimes"}`,
		`{"id": "a", "task": "t", "check": "c", "retry": 3}`,
		`{"id": "a", "task": "t", "check": "c", "requires_approval": "yes"}`,
		`{"id": "a", "task": "t", "check": "c", "budget": {"calls": 0}}`,
		`{"id": "a", "task": "t", "check": "c", "budget": {"tokens": -1}}`,
		`{"id": "a", "task": "t", "check": "c", "budget": {"dollars": 5}}`,
		`{"id": "a", "task": "t", "check": "c", "budget": "lots"}`,
		`{"id": "a", "task": "", "check": "c"}`,
		`{"id": "a", "task": "t", "check": ""}`,
		`{"id": "", "task": "t", "check": "c"}`,
		`{"id": "b", "task": "t", "check": "c", "after": ["missing"]}`,
		`{"id": "b", "task": "t", "check": "c", "after": [""]}`,
		`{"id": "b", "task": "t", "check": "c", "writes": [""]}`,
	}
	for _, raw := range bad {
		if _, err := newMission("bad", jobsFrom(t, raw), 30); err == nil {
			t.Fatalf("contract %s must be rejected", raw)
		}
	}
	if _, err := newMission("dup", jobsFrom(t, `{"id": "a", "task": "t", "check": "c"}`, `{"id": "a", "task": "t", "check": "c"}`), 30); err == nil {
		t.Fatal("duplicate job ids must be rejected")
	}
	if _, err := newMission("empty", []*OObj{}, 30); err == nil {
		t.Fatal("empty jobs must be rejected")
	}
	if _, err := newMission("cyc", jobsFrom(t, `{"id": "a", "task": "t", "check": "c", "after": ["b"]}`, `{"id": "b", "task": "t", "check": "c", "after": ["a"]}`), 30); err == nil {
		t.Fatal("cycles must be rejected")
	}
	if _, err := newMission("cap", jobsFrom(t, `{"id": "a", "task": "t", "check": "c"}`), 31); err == nil {
		t.Fatal("capacity above 30 must be rejected")
	}
}

func TestDispatchTerminationErrors(t *testing.T) {
	m, err := newMission("term", jobsFrom(t, `{"id": "a", "task": "audit cloud security", "check": "c"}`), 30)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := m.advance(nil); err != nil {
		t.Fatal(err)
	}
	for _, raw := range []string{
		`{"id": "a", "state": "passed", "terminal": false, "evidence": "x"}`,
		`{"id": "a", "state": "passed", "terminal": true, "evidence": "   "}`,
		`{"id": "a", "state": "passed", "terminal": true}`,
		`{"id": "b", "state": "passed", "terminal": true, "evidence": "x"}`,
		`{"id": "a", "state": "bogus"}`,
	} {
		if _, err := m.advance(parseObj(t, raw)); err == nil {
			t.Fatalf("event %s must be rejected", raw)
		}
	}
	if _, err := m.advance(parseObj(t, `{"id": "a", "state": "passed", "terminal": true, "evidence": "ok"}`)); err != nil {
		t.Fatalf("valid receipt rejected: %v", err)
	}
}

func TestDispatchApprovalBudgetRetry(t *testing.T) {
	m, err := newMission("gate", jobsFrom(t,
		`{"id": "a", "task": "t", "check": "c", "requires_approval": true}`,
		`{"id": "b", "task": "t", "check": "c", "after": ["a"]}`,
	), 30)
	if err != nil {
		t.Fatal(err)
	}
	out, err := m.advance(nil)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(dumpsJSON(out, true), `"approvals": ["a"]`) {
		t.Fatalf("expected parked approval: %s", dumpsJSON(out, true))
	}
	if _, err := m.advance(parseObj(t, `{"id": "a", "state": "approved", "evidence": "   "}`)); err == nil {
		t.Fatal("approval without evidence must fail")
	}
	out, err = m.advance(parseObj(t, `{"id": "a", "state": "approved", "evidence": "lead approved"}`))
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(dumpsJSON(out, true), `"id": "a"`) {
		t.Fatalf("expected assign after approval: %s", dumpsJSON(out, true))
	}

	b, err := newMission("budget", jobsFrom(t,
		`{"id": "a", "task": "t", "check": "c", "budget": {"calls": 2}}`,
		`{"id": "b", "task": "t", "check": "c", "after": ["a"]}`,
	), 30)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := b.advance(nil); err != nil {
		t.Fatal(err)
	}
	out, err = b.advance(parseObj(t, `{"id": "a", "state": "passed", "terminal": true, "evidence": "x", "usage": {"calls": 3}}`))
	if err != nil {
		t.Fatal(err)
	}
	got := dumpsJSON(out, true)
	resState, _ := objStr(b.results["a"], "state")
	resCause, _ := objStr(b.results["a"], "cause")
	if resState != "failed" || resCause != "budget_exceeded" {
		t.Fatalf("expected budget failure, got state=%s cause=%s", resState, resCause)
	}
	if !strings.Contains(got, `"blocked": {"b": "a"}`) || !strings.Contains(got, `"usage": {"a": {"calls": 3}}`) {
		t.Fatalf("expected blocked b and usage 3: %s", got)
	}

	r, err := newMission("retry", jobsFrom(t, `{"id": "a", "task": "t", "check": "c", "retry": "idempotent"}`), 30)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := r.advance(nil); err != nil {
		t.Fatal(err)
	}
	out, err = r.advance(parseObj(t, `{"id": "a", "state": "unknown"}`))
	if err != nil {
		t.Fatal(err)
	}
	got = dumpsJSON(out, true)
	if !strings.Contains(got, `"retried": ["a"]`) || !strings.Contains(got, `"id": "a"`) {
		t.Fatalf("expected auto retry: %s", got)
	}

	n, err := newMission("never", jobsFrom(t, `{"id": "a", "task": "t", "check": "c", "retry": "never"}`), 30)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := n.advance(nil); err != nil {
		t.Fatal(err)
	}
	out, err = n.advance(parseObj(t, `{"id": "a", "state": "unknown"}`))
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(dumpsJSON(out, true), `"uncertain": ["a"]`) {
		t.Fatalf("expected uncertain hold: %s", dumpsJSON(out, true))
	}
	if _, err := n.advance(parseObj(t, `{"id": "a", "state": "uncertain_resolved", "outcome": "maybe", "evidence": "x"}`)); err == nil {
		t.Fatal("bad verdict outcome must fail")
	}
	out, err = n.advance(parseObj(t, `{"id": "a", "state": "uncertain_resolved", "outcome": "did_not_happen", "evidence": "provider log"}`))
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(dumpsJSON(out, true), `"id": "a"`) {
		t.Fatalf("expected reassignment: %s", dumpsJSON(out, true))
	}
}

func TestDispatchUsageContract(t *testing.T) {
	m, err := newMission("usage", jobsFrom(t, `{"id": "a", "task": "t", "check": "c"}`), 30)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := m.advance(nil); err != nil {
		t.Fatal(err)
	}
	for _, raw := range []string{
		`{"id": "a", "state": "passed", "terminal": true, "evidence": "x", "usage": {"dollars": 1}}`,
		`{"id": "a", "state": "passed", "terminal": true, "evidence": "x", "usage": {"calls": -1}}`,
		`{"id": "a", "state": "passed", "terminal": true, "evidence": "x", "usage": "lots"}`,
		`{"id": "a", "state": "passed", "terminal": true, "evidence": "x", "usage": {"calls": true}}`,
	} {
		if _, err := m.advance(parseObj(t, raw)); err == nil {
			t.Fatalf("usage %s must be rejected", raw)
		}
	}
}

func TestDispatchPauseAndBlockedChain(t *testing.T) {
	m, err := newMission("pause", jobsFrom(t,
		`{"id": "a", "task": "t", "check": "c"}`,
		`{"id": "b", "task": "t", "check": "c", "after": ["a"]}`,
		`{"id": "c", "task": "t", "check": "c", "after": ["b"]}`,
		`{"id": "d", "task": "t", "check": "c"}`,
	), 30)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := m.advance(nil); err != nil {
		t.Fatal(err)
	}
	if _, err := m.advance(parseObj(t, `{"state": "pause"}`)); err != nil {
		t.Fatal(err)
	}
	out, err := m.advance(parseObj(t, `{"id": "a", "state": "failed", "terminal": true, "evidence": "x"}`))
	if err != nil {
		t.Fatal(err)
	}
	got := dumpsJSON(out, true)
	if !strings.Contains(got, `"blocked": {"b": "a", "c": "b"}`) {
		t.Fatalf("expected blocked chain: %s", got)
	}
	if !strings.Contains(got, `"settled": false`) {
		t.Fatalf("paused mission must not settle early: %s", got)
	}
	out, err = m.advance(parseObj(t, `{"id": "d", "state": "passed", "terminal": true, "evidence": "x"}`))
	if err != nil {
		t.Fatal(err)
	}
	got = dumpsJSON(out, true)
	if !strings.Contains(got, `"settled": true`) || !strings.Contains(got, `"complete": false`) {
		t.Fatalf("expected settled but incomplete: %s", got)
	}
}

func TestDispatchStoreGap(t *testing.T) {
	out, errOut := captureIO(t, func() {
		if code := cmdDispatch([]string{"dispatch", "--store", "x.sqlite"}); code != 1 {
			t.Fatalf("--store must exit 1, got %d", code)
		}
	})
	if strings.TrimSpace(out) != "" {
		t.Fatalf("--store must not print stdout, got %q", out)
	}
	if !strings.Contains(errOut, "dispatch --store is not implemented in this native build") || !strings.Contains(errOut, "Gap: durable run store.") {
		t.Fatalf("unexpected gap message %q", errOut)
	}
	_, errOut = captureIO(t, func() {
		if code := cmdDispatch([]string{"dispatch", "bogus"}); code != 1 {
			t.Fatalf("bad args must exit 1, got %d", code)
		}
	})
	if !strings.Contains(errOut, "usage: dispatch.py [--store PATH]") {
		t.Fatalf("unexpected usage message %q", errOut)
	}
}
