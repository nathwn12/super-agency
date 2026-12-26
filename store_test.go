package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func TestMissionStoreRoundTripAndReopen(t *testing.T) {
	dir := t.TempDir()
	path := filepath.Join(dir, "store.db")
	first := `{"run": "run-1", "jobs": [{"id": "a", "task": "audit cloud security", "check": "report written", "writes": []}]}`
	store, err := openMissionStore(path)
	if err != nil {
		t.Fatal(err)
	}
	payload, err := parseOrderedJSON([]byte(first))
	if err != nil {
		t.Fatal(err)
	}
	m, err := newMission("run-1", jobsFromJSON(t, payload), 30)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := m.advance(nil); err != nil {
		t.Fatal(err)
	}
	snap := dumpsJSON(m.snapshot(), true)
	if _, err := store.save("run-1", dumpsJSON(payload.(*OObj), true), snap, `{"state": "submit"}`); err != nil {
		t.Fatal(err)
	}
	if !store.has("run-1") || store.has("other") {
		t.Fatal("has() mismatch")
	}
	store.close()

	reopened, err := openMissionStore(path)
	if err != nil {
		t.Fatal(err)
	}
	defer reopened.close()
	gotPayload, gotSnap, count, err := reopened.load("run-1")
	if err != nil {
		t.Fatal(err)
	}
	if count != 1 {
		t.Fatalf("event count = %d, want 1", count)
	}
	if gotPayload != dumpsJSON(payload.(*OObj), true) || gotSnap != snap {
		t.Fatal("checkpoint payload or snapshot changed on reopen")
	}
	if _, err := reopened.save("run-1", gotPayload, gotSnap, `{"state": "passed", "id": "a", "terminal": true, "evidence": "x"}`); err != nil {
		t.Fatal(err)
	}
	if _, _, count, err = reopened.load("run-1"); err != nil || count != 2 {
		t.Fatalf("event count after append = %d (%v), want 2", count, err)
	}
}

func jobsFromJSON(t *testing.T, payload any) []*OObj {
	t.Helper()
	obj, ok := payload.(*OObj)
	if !ok {
		t.Fatal("payload is not an object")
	}
	v, _ := obj.Get("jobs")
	arr, ok := v.([]any)
	if !ok {
		t.Fatal("jobs is not a list")
	}
	out := []*OObj{}
	for _, item := range arr {
		jo, ok := item.(*OObj)
		if !ok {
			t.Fatal("job is not an object")
		}
		out = append(out, jo)
	}
	return out
}

func TestMissionStoreRefusesForeignVersion(t *testing.T) {
	path := filepath.Join(t.TempDir(), "foreign.db")
	store, err := openMissionStore(path)
	if err != nil {
		t.Fatal(err)
	}
	store.close()
	db, err := openMissionStore(path)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := db.db.Exec("PRAGMA user_version = 7"); err != nil {
		t.Fatal(err)
	}
	db.close()
	if _, err := openMissionStore(path); err == nil || !strings.Contains(err.Error(), "refusing foreign dispatch store format version 7") {
		t.Fatalf("expected foreign version refusal, got %v", err)
	}
}

func TestMissionStoreResumeMidFlight(t *testing.T) {
	path := filepath.Join(t.TempDir(), "resume.db")
	first := `{"run": "resume-run", "jobs": [{"id": "a", "task": "audit cloud security", "check": "report written", "writes": []}, {"id": "b", "task": "build a sales dashboard", "check": "page loads", "writes": [], "after": ["a"]}]}`
	payload, err := parseOrderedJSON([]byte(first))
	if err != nil {
		t.Fatal(err)
	}
	store, err := openMissionStore(path)
	if err != nil {
		t.Fatal(err)
	}
	m, err := newMission("resume-run", jobsFromJSON(t, payload), 30)
	if err != nil {
		t.Fatal(err)
	}
	out, err := m.advance(nil)
	if err != nil {
		t.Fatal(err)
	}
	payloadText := dumpsJSON(payload.(*OObj), true)
	if _, err := store.save("resume-run", payloadText, dumpsJSON(m.snapshot(), true), `{"state": "submit"}`); err != nil {
		t.Fatal(err)
	}
	if got := dumpsJSON(out, true); !strings.Contains(got, `"active": ["a"]`) || !strings.Contains(got, `"waiting": ["b"]`) {
		t.Fatalf("unexpected submit state: %s", got)
	}
	if _, err := m.advance(parseObj(t, `{"state": "passed", "id": "a", "evidence": "report.md"}`)); err == nil {
		t.Fatal("receipt without terminal confirmation must be rejected")
	}
	store.close()

	reopened, err := openMissionStore(path)
	if err != nil {
		t.Fatal(err)
	}
	defer reopened.close()
	storedPayload, storedSnap, count, err := reopened.load("resume-run")
	if err != nil {
		t.Fatal(err)
	}
	if count != 1 {
		t.Fatalf("event count = %d, want 1", count)
	}
	if dumpsSortedJSON(po(t, storedPayload)) != dumpsSortedJSON(po(t, first)) {
		t.Fatal("stored payload differs from the submitted payload")
	}
	restored, err := restoreMission(po(t, storedPayload), po(t, storedSnap))
	if err != nil {
		t.Fatal(err)
	}
	resumed, err := restored.advance(nil)
	if err != nil {
		t.Fatal(err)
	}
	got := dumpsJSON(resumed, true)
	if !strings.Contains(got, `"active": ["a"]`) || !strings.Contains(got, `"waiting": ["b"]`) || len(restored.running) != 1 {
		t.Fatalf("resume state lost mid-flight assignment: %s", got)
	}
	if _, err := restored.advance(parseObj(t, `{"state": "passed", "id": "a", "evidence": "report.md", "terminal": true}`)); err != nil {
		t.Fatal(err)
	}
	if _, err := reopened.save("resume-run", storedPayload, dumpsJSON(restored.snapshot(), true), `{"state": "passed", "id": "a", "evidence": "report.md", "terminal": true}`); err != nil {
		t.Fatal(err)
	}
	_, _, count, err = reopened.load("resume-run")
	if err != nil || count != 2 {
		t.Fatalf("event count after resume append = %d (%v), want 2", count, err)
	}
}

func TestMissionStoreIdempotentReplay(t *testing.T) {
	path := filepath.Join(t.TempDir(), "replay.db")
	first := `{"run": "replay", "jobs": [{"id": "a", "task": "audit cloud security", "check": "report written"}]}`
	store, err := openMissionStore(path)
	if err != nil {
		t.Fatal(err)
	}
	defer store.close()
	payload := po(t, first)
	m, err := newMission("replay", jobsFromJSON(t, payload), 30)
	if err != nil {
		t.Fatal(err)
	}
	if _, err := m.advance(nil); err != nil {
		t.Fatal(err)
	}
	if _, err := store.save("replay", dumpsJSON(payload, true), dumpsJSON(m.snapshot(), true), `{"state": "submit"}`); err != nil {
		t.Fatal(err)
	}
	if !store.has("replay") {
		t.Fatal("run was not recorded")
	}
	if _, err := store.save("replay", dumpsJSON(payload, true), dumpsJSON(m.snapshot(), true), `{"state": "submit"}`); err != nil {
		t.Fatal(err)
	}
	storedPayload, _, count, err := store.load("replay")
	if err != nil {
		t.Fatal(err)
	}
	if count != 2 {
		t.Fatalf("event count = %d, want 2 appended copies", count)
	}
	if dumpsSortedJSON(po(t, storedPayload)) != dumpsSortedJSON(payload) {
		t.Fatal("replayed payload no longer matches")
	}
	other := po(t, `{"run": "replay", "jobs": [{"id": "a", "task": "different", "check": "x"}]}`)
	if dumpsSortedJSON(po(t, storedPayload)) == dumpsSortedJSON(other) {
		t.Fatal("payload comparison must notice changed jobs")
	}
}

func po(t *testing.T, text string) *OObj {
	t.Helper()
	v, err := parseOrderedJSON([]byte(text))
	if err != nil {
		t.Fatalf("parse %q: %v", text, err)
	}
	o, ok := v.(*OObj)
	if !ok {
		t.Fatalf("not an object: %q", text)
	}
	return o
}

func TestJSONDecodeWording(t *testing.T) {
	for _, row := range []struct{ in, want string }{
		{"{not json", "Expecting property name enclosed in double quotes: line 1 column 2 (char 1)"},
		{"", "Expecting value: line 1 column 1 (char 0)"},
		{"{\"a\": 1", "Expecting ',' delimiter: line 1 column 8 (char 7)"},
		{"{\"a\":", "Expecting value: line 1 column 6 (char 5)"},
		{"[1,]", "Illegal trailing comma before end of array: line 1 column 3 (char 2)"},
		{"{} x", "Extra data: line 1 column 4 (char 3)"},
		{"\"abc", "Unterminated string starting at: line 1 column 1 (char 0)"},
		{"{\"a\" 1}", "Expecting ':' delimiter: line 1 column 6 (char 5)"},
	} {
		if got := jsonDecodeLine([]byte(row.in)); got != "json.decoder.JSONDecodeError: "+row.want {
			t.Fatalf("input %q: got %q, want %q", row.in, got, row.want)
		}
	}
	if got := pyJSONErrorText([]byte(`{"run": "x"}`)); got != "" {
		t.Fatalf("valid JSON reported an error: %q", got)
	}
}

func TestDispatchStoreGapReplaced(t *testing.T) {
	out, errOut := captureIO(t, func() {
		if code := cmdDispatch([]string{"dispatch", "--store"}); code != 1 {
			t.Fatalf("bad --store arity must exit 1, got %d", code)
		}
	})
	if strings.TrimSpace(out) != "" || !strings.Contains(errOut, "usage: dispatch.py [--store PATH]") {
		t.Fatalf("unexpected usage output stdout=%q stderr=%q", out, errOut)
	}
	env := t.TempDir()
	oldWd, err := os.Getwd()
	if err != nil {
		t.Fatal(err)
	}
	if err := os.Chdir(env); err != nil {
		t.Fatal(err)
	}
	defer os.Chdir(oldWd)
	writeStdin(t, `{"run": "store-run", "jobs": [{"id": "a", "task": "audit cloud security", "check": "report written"}]}
{"state": "approved", "id": "a", "evidence": "manual ok"}
`)
	stdout, stderr := captureIO(t, func() {
		code := cmdDispatch([]string{"dispatch", "--store", filepath.Join(env, "store.db")})
		if code != 1 {
			t.Fatalf("approval without a parked job must exit 1, got %d", code)
		}
	})
	if !strings.Contains(stdout, `"active": ["a"]`) || !strings.Contains(stdout, `"roster"`) {
		t.Fatalf("submit line missing: %q", stdout)
	}
	if !strings.Contains(stderr, "approval needs a parked job and evidence") {
		t.Fatalf("unexpected stderr %q", stderr)
	}
	store, err := openMissionStore(filepath.Join(env, "store.db"))
	if err != nil {
		t.Fatal(err)
	}
	defer store.close()
	if _, _, count, err := store.load("store-run"); err != nil || count != 1 {
		t.Fatalf("mid-flight failure must persist exactly the submit event, got %d (%v)", count, err)
	}
}
