package main

import (
	"os"
	"path/filepath"
	"strings"
	"testing"
)

func captureIO(t *testing.T, fn func()) (string, string) {
	t.Helper()
	ro, wo, err := os.Pipe()
	if err != nil {
		t.Fatal(err)
	}
	re, we, err := os.Pipe()
	if err != nil {
		t.Fatal(err)
	}
	oldOut, oldErr := os.Stdout, os.Stderr
	os.Stdout, os.Stderr = wo, we
	outCh := make(chan string, 1)
	errCh := make(chan string, 1)
	go func() {
		b := make([]byte, 0, 4096)
		buf := make([]byte, 4096)
		for {
			n, e := ro.Read(buf)
			if n > 0 {
				b = append(b, buf[:n]...)
			}
			if e != nil {
				break
			}
		}
		outCh <- sourceText(b)
	}()
	go func() {
		b := make([]byte, 0, 4096)
		buf := make([]byte, 4096)
		for {
			n, e := re.Read(buf)
			if n > 0 {
				b = append(b, buf[:n]...)
			}
			if e != nil {
				break
			}
		}
		errCh <- sourceText(b)
	}()
	fn()
	os.Stdout, os.Stderr = oldOut, oldErr
	wo.Close()
	we.Close()
	o := <-outCh
	e := <-errCh
	ro.Close()
	re.Close()
	return o, e
}

func newProfile(t *testing.T) string {
	t.Helper()
	root := t.TempDir()
	for _, d := range []string{"intake/01-capture", "knowledge/principles", "knowledge/decisions", "knowledge/lessons", "knowledge/patterns", "archive", "skills", "playbooks/local"} {
		if err := os.MkdirAll(filepath.Join(root, filepath.FromSlash(d)), 0o777); err != nil {
			t.Fatal(err)
		}
	}
	if err := os.WriteFile(filepath.Join(root, "HOUSE-RULES.md"), []byte("local policy"), 0o644); err != nil {
		t.Fatal(err)
	}
	return root
}

const goodRecord = "---\nid: sample-candidate\ntype: principle\nscope: universal\nstatus: candidate\nevidence: test run\nlast_verified: pending\nsupersedes: null\ndescription: keep scope tight\nsource: test\nprovenance: test\n---\nBody text.\n"

func writeRecord(t *testing.T, root, rel, text string) string {
	t.Helper()
	p := filepath.Join(root, filepath.FromSlash(rel))
	if err := os.MkdirAll(filepath.Dir(p), 0o777); err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(p, []byte(text), 0o644); err != nil {
		t.Fatal(err)
	}
	return p
}

func TestRecallHitAndShelf(t *testing.T) {
	root := newProfile(t)
	verified := strings.Replace(goodRecord, "id: sample-candidate", "id: keep-scope-tight", 1)
	verified = strings.Replace(verified, "status: candidate", "status: verified", 1)
	verified = strings.Replace(verified, "last_verified: pending", "last_verified: 2026-01-02", 1)
	writeRecord(t, root, "knowledge/principles/keep-scope-tight.md", verified)
	out, _ := captureIO(t, func() {
		if code := cmdRecall(root, "keep scope tight"); code != 0 {
			t.Fatalf("exit %d", code)
		}
	})
	if !strings.Contains(out, "keep-scope-tight") {
		t.Fatalf("expected hit, got %q", out)
	}
	out, _ = captureIO(t, func() { cmdRecall(root, "principle") })
	if !strings.Contains(out, "\"shelf\": \"knowledge/principles\"") {
		t.Fatalf("expected principles shelf, got %q", out)
	}
	out, _ = captureIO(t, func() { cmdRecall(root, "keep scope tight") })
	if !strings.Contains(out, "\"shelf\": null") || !strings.Contains(out, "keep-scope-tight") {
		t.Fatalf("expected record hit with null shelf, got %q", out)
	}
	out, _ = captureIO(t, func() { cmdRecall(root, "remember the release checklist") })
	if !strings.Contains(out, "\"shelf\": \"intake/01-capture\"") {
		t.Fatalf("expected capture shelf, got %q", out)
	}
	out, _ = captureIO(t, func() { cmdRecall(root, "zzqxjkvplm") })
	if !strings.Contains(out, "\"shelf\": null") || !strings.Contains(out, "\"records\": []") {
		t.Fatalf("expected no match, got %q", out)
	}
	if code := cmdRecall(root, ""); code != 2 {
		t.Fatalf("empty query must exit 2, got %d", code)
	}
	if code := cmdRecall(root, strings.Repeat("a", 600)); code != 2 {
		t.Fatalf("long query must exit 2, got %d", code)
	}
}

func TestValidateCleanBrokenDuplicate(t *testing.T) {
	root := newProfile(t)
	out, _ := captureIO(t, func() {
		if code := cmdValidate(root, "", false); code != 0 {
			t.Fatalf("exit %d", code)
		}
	})
	if !strings.Contains(out, "OK: 0 record(s) valid") {
		t.Fatalf("unexpected validate output %q", out)
	}
	writeRecord(t, root, "knowledge/principles/broken.md", "no frontmatter")
	out, _ = captureIO(t, func() {
		if code := cmdValidate(root, "", false); code != 1 {
			t.Fatalf("expected exit 1, got %d", code)
		}
	})
	if !strings.Contains(out, "FAILED:") || !strings.Contains(out, "missing YAML frontmatter") {
		t.Fatalf("unexpected broken output %q", out)
	}
	root2 := newProfile(t)
	dup := strings.Replace(goodRecord, "id: sample-candidate", "id: dup-one", 1)
	writeRecord(t, root2, "intake/01-capture/dup-one.md", dup)
	writeRecord(t, root2, "intake/01-capture/dup-two.md", strings.Replace(dup, "dup-one", "dup-two", 1))
	out, _ = captureIO(t, func() {
		if code := cmdValidate(root2, "", false); code != 1 {
			t.Fatalf("expected exit 1, got %d", code)
		}
	})
	if !strings.Contains(out, "duplicate description in principle") {
		t.Fatalf("expected duplicate description, got %q", out)
	}
}

func TestCaptureRejectsAndWrites(t *testing.T) {
	root := newProfile(t)
	if code := cmdCapture(root, "Bad Slug"); code != 1 {
		t.Fatalf("bad slug must exit 1, got %d", code)
	}
	secret := strings.Replace(goodRecord, "Body text.", "token = abcdefghijklmnop", 1)
	writeStdin(t, secret)
	if code := cmdCapture(root, "secret-note"); code != 1 {
		t.Fatalf("secret must exit 1, got %d", code)
	}
	writeStdin(t, goodRecord)
	out, _ := captureIO(t, func() {
		if code := cmdCapture(root, "sample-candidate"); code != 0 {
			t.Fatalf("exit %d", code)
		}
	})
	if !strings.Contains(out, "captured: intake/01-capture/sample-candidate.md") {
		t.Fatalf("unexpected capture output %q", out)
	}
	if !isFilePath(filepath.Join(root, "intake", "01-capture", "sample-candidate.md")) {
		t.Fatal("candidate not written")
	}
	writeStdin(t, goodRecord)
	if code := cmdCapture(root, "sample-candidate"); code != 1 {
		t.Fatalf("overwrite must exit 1, got %d", code)
	}
	writeStdin(t, "")
	if code := cmdCapture(root, "empty-note"); code != 1 {
		t.Fatalf("empty stdin must exit 1, got %d", code)
	}
}

func writeStdin(t *testing.T, text string) {
	t.Helper()
	f, err := os.CreateTemp(t.TempDir(), "in")
	if err != nil {
		t.Fatal(err)
	}
	if _, err := f.WriteString(text); err != nil {
		t.Fatal(err)
	}
	if _, err := f.Seek(0, 0); err != nil {
		t.Fatal(err)
	}
	old := os.Stdin
	os.Stdin = f
	t.Cleanup(func() { os.Stdin = old; f.Close() })
}

func TestCaptureTraversalAndUnsafeDir(t *testing.T) {
	root := newProfile(t)
	for _, slug := range []string{"../escape", "a/b", "a\\b", "c:", "..", "", strings.Repeat("a", 81)} {
		if code := cmdCapture(root, slug); code != 1 {
			t.Fatalf("slug %q must exit 1, got %d", slug, code)
		}
	}
}

func TestPromoteRoundTripAndRefusals(t *testing.T) {
	root := newProfile(t)
	writeRecord(t, root, "intake/01-capture/sample-candidate.md", goodRecord)
	out, _ := captureIO(t, func() {
		if code := cmdPromote(root, "sample-candidate"); code != 0 {
			t.Fatalf("exit %d", code)
		}
	})
	if !strings.Contains(out, "promoted: knowledge/principles/sample-candidate.md") {
		t.Fatalf("unexpected promote output %q", out)
	}
	promoted := filepath.Join(root, "knowledge", "principles", "sample-candidate.md")
	raw, err := os.ReadFile(promoted)
	if err != nil {
		t.Fatal(err)
	}
	if !strings.Contains(string(raw), "status: verified") || strings.Contains(string(raw), "last_verified: pending") {
		t.Fatalf("promotion did not rewrite metadata: %q", string(raw))
	}
	if lexists(filepath.Join(root, "intake", "01-capture", "sample-candidate.md")) {
		t.Fatal("candidate source not removed")
	}
	if code := cmdPromote(root, "missing-record"); code != 1 {
		t.Fatalf("missing record must exit 1, got %d", code)
	}
	if code := cmdPromote(root, "Bad Id"); code != 1 {
		t.Fatalf("bad record id must exit 1, got %d", code)
	}
	writeRecord(t, root, "intake/01-capture/verified-already.md", strings.Replace(strings.Replace(goodRecord, "id: sample-candidate", "id: verified-already", 1), "status: candidate", "status: verified", 1))
	if code := cmdPromote(root, "verified-already"); code != 1 {
		t.Fatalf("non-candidate must exit 1, got %d", code)
	}
}

func TestPromoteSupersedesArchives(t *testing.T) {
	root := newProfile(t)
	oldRec := strings.Replace(goodRecord, "id: sample-candidate", "id: old-idea", 1)
	oldRec = strings.Replace(oldRec, "status: candidate", "status: verified", 1)
	oldRec = strings.Replace(oldRec, "last_verified: pending", "last_verified: 2026-01-02", 1)
	writeRecord(t, root, "knowledge/principles/old-idea.md", oldRec)
	repl := strings.Replace(goodRecord, "id: sample-candidate", "id: new-idea", 1)
	repl = strings.Replace(repl, "supersedes: null", "supersedes: old-idea", 1)
	repl = strings.Replace(repl, "description: keep scope tight", "description: refreshed scope rule", 1)
	writeRecord(t, root, "intake/01-capture/new-idea.md", repl)
	out, _ := captureIO(t, func() {
		if code := cmdPromote(root, "new-idea"); code != 0 {
			t.Fatalf("exit %d", code)
		}
	})
	if !strings.Contains(out, "promoted: knowledge/principles/new-idea.md") {
		t.Fatalf("unexpected output %q", out)
	}
	archived := filepath.Join(root, "archive", "principle", "old-idea.md")
	if !isFilePath(archived) {
		t.Fatal("superseded record was not archived")
	}
	if lexists(filepath.Join(root, "knowledge", "principles", "old-idea.md")) {
		t.Fatal("superseded record still active")
	}
	ghost := strings.Replace(goodRecord, "id: sample-candidate", "id: ghost-ref", 1)
	ghost = strings.Replace(ghost, "supersedes: null", "supersedes: never-existed", 1)
	ghost = strings.Replace(ghost, "description: keep scope tight", "description: ghost reference", 1)
	writeRecord(t, root, "intake/01-capture/ghost-ref.md", ghost)
	if code := cmdPromote(root, "ghost-ref"); code != 1 {
		t.Fatalf("missing supersedes target must exit 1, got %d", code)
	}
}

func TestProofSnapshotAndRejects(t *testing.T) {
	root := t.TempDir()
	if err := os.WriteFile(filepath.Join(root, "a.txt"), []byte("abc"), 0o644); err != nil {
		t.Fatal(err)
	}
	contract := map[string]any{"a": map[string]any{"check": "review", "files": []any{"a.txt"}}}
	digest, err := proofSnapshot(root, contract)
	if err != nil {
		t.Fatal(err)
	}
	if len(digest) != 64 {
		t.Fatalf("unexpected digest %q", digest)
	}
	receipts := map[string]any{"a": map[string]any{"evidence": "test", "passed": true, "digest": digest}}
	if _, err := proofVerify(root, contract, digest, receipts); err != nil {
		t.Fatalf("verify failed: %v", err)
	}
	if _, err := proofVerify(root, contract, digest, map[string]any{}); err == nil {
		t.Fatal("missing evidence must fail")
	}
	bad := map[string]any{"a": map[string]any{"evidence": "test", "passed": false, "digest": digest}}
	if _, err := proofVerify(root, contract, digest, bad); err == nil {
		t.Fatal("failed receipt must fail")
	}
	if err := os.WriteFile(filepath.Join(root, "a.txt"), []byte("changed"), 0o644); err != nil {
		t.Fatal(err)
	}
	if _, err := proofSnapshot(root, contract); err != nil {
		t.Fatal(err)
	}
	if _, err := proofVerify(root, contract, digest, receipts); err == nil {
		t.Fatal("changed inputs must fail")
	}
	for _, name := range []string{"../escape.txt", "C:/Windows/win.ini", "", "missing.txt"} {
		_, err := proofSnapshot(root, map[string]any{"x": map[string]any{"check": "c", "files": []any{name}}})
		if err == nil {
			t.Fatalf("path %q must be refused", name)
		}
	}
	if _, err := proofSnapshot(root, map[string]any{}); err == nil {
		t.Fatal("empty contract must fail")
	}
	if _, err := proofSnapshot(root, map[string]any{"x": map[string]any{"check": "", "files": []any{"a.txt"}}}); err == nil {
		t.Fatal("empty check must fail")
	}
}
