package main

import (
	"crypto/rand"
	"encoding/hex"
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"unicode/utf8"
)

func readStdinLimited(limit int) ([]byte, error) {
	buf := make([]byte, 0, 4096)
	tmp := make([]byte, 32*1024)
	for {
		n, err := os.Stdin.Read(tmp)
		if n > 0 {
			buf = append(buf, tmp[:n]...)
			if len(buf) > limit {
				return buf, fmt.Errorf("too large")
			}
		}
		if err != nil {
			break
		}
	}
	return buf, nil
}

func randomSuffix() string {
	b := make([]byte, 6)
	if _, err := rand.Read(b); err != nil {
		return "000000000000"
	}
	return hex.EncodeToString(b)
}

func captureErrors(profile string, meta map[string]string, body, relDest string, errs []string) []string {
	if meta != nil {
		errs = append(errs, validateMeta(meta, body, relDest, true, []string{"intake", "01-capture"})...)
		checkLinks(profile, relDest, body, &errs)
	} else {
		errs = append(errs, validateMeta(map[string]string{}, body, relDest, true, []string{"intake", "01-capture"})...)
	}
	return errs
}

func cmdCapture(profile, slug string) int {
	if !validSlug(slug) {
		errln("ERROR: slug must be a lowercase ascii hyphen slug")
		return 1
	}
	raw, err := readStdinLimited(maxInputBytes)
	if err != nil {
		errln("ERROR: input exceeds size bound")
		return 1
	}
	if len(raw) == 0 {
		errln("ERROR: empty input; pipe complete Markdown to stdin")
		return 1
	}
	if !utf8.Valid(raw) {
		errln("ERROR: input is not valid UTF-8")
		return 1
	}
	text := normalizeText(sourceText(raw))
	if hasSecret(text) {
		errln("ERROR: obvious secret detected; capture refused")
		return 1
	}
	if controlRe.MatchString(text) {
		errln("ERROR: control characters not allowed")
		return 1
	}
	relDest := "intake/01-capture/" + slug + ".md"
	meta, body, errs := parseMarkdown(text)
	errs = captureErrors(profile, meta, body, relDest, errs)
	if len(errs) == 0 {
		if meta["id"] != slug {
			errs = append(errs, "id does not match capture slug")
		}
		if meta["status"] != "candidate" {
			errs = append(errs, "capture accepts candidates only; review manually before promotion")
		}
		if sup := meta["supersedes"]; sup != "" && sup != "null" && sup == slug {
			errs = append(errs, "supersedes cannot reference itself")
		}
	}
	if len(errs) > 0 {
		sorted := dedupeSorted(errs)
		for _, m := range sorted {
			if strings.Contains(m, "secret") {
				continue
			}
			errln("ERROR: " + m)
		}
		return 1
	}
	var code int
	err = withCaptureLock(profile, func() error {
		code = captureLocked(profile, slug, meta, []byte(text), relDest)
		return nil
	})
	if err != nil {
		errln("ERROR: unsafe capture directory")
		return 1
	}
	return code
}

func dedupeSorted(in []string) []string {
	cp := append([]string{}, in...)
	for i := 0; i < len(cp); i++ {
		for j := i + 1; j < len(cp); j++ {
			if cp[j] < cp[i] {
				cp[i], cp[j] = cp[j], cp[i]
			}
		}
	}
	out := []string{}
	for _, s := range cp {
		if !containsStr(out, s) {
			out = append(out, s)
		}
	}
	return out
}

func captureLocked(profile, slug string, meta map[string]string, data []byte, relDest string) int {
	parent, err := ensureDirParts(profile, []string{"intake", "01-capture"})
	if err != nil {
		errln("ERROR: unsafe capture directory")
		return 1
	}
	parentCheck, err := checkedParts(profile, []string{"intake", "01-capture"}, false)
	if err != nil || !isDirPath(parentCheck) || isLink(parentCheck) {
		errln("ERROR: unsafe capture directory")
		return 1
	}
	target := filepath.Join(parent, slug+".md")
	if lexists(target) {
		errln("ERROR: capture destination already exists")
		return 1
	}
	existing, _ := analyze(profile)
	existingIDs := map[string]bool{}
	existingDesc := map[string]bool{}
	for _, rec := range existing {
		if id := rec.meta["id"]; validSlug(id) {
			existingIDs[id] = true
		}
		typ := rec.meta["type"]
		desc := rec.meta["description"]
		if _, ok := shelves[typ]; ok && desc != "" {
			existingDesc[typ+"\x00"+strings.Join(strings.Fields(strings.ToLower(desc)), " ")] = true
		}
	}
	if existingIDs[slug] {
		errln("ERROR: duplicate id: " + slug)
		return 1
	}
	key := meta["type"] + "\x00" + strings.Join(strings.Fields(strings.ToLower(meta["description"])), " ")
	if existingDesc[key] {
		errln("ERROR: duplicate description in " + meta["type"])
		return 1
	}
	if sup := meta["supersedes"]; sup != "" && sup != "null" && !existingIDs[sup] && !archivedSupersedesExists(profile, sup) {
		errln("ERROR: supersedes target not found: " + sup)
		return 1
	}
	if !isWithin(profile, target) {
		errln("ERROR: path escapes project root")
		return 1
	}
	if err := writeExclusiveFile(parent, target, data, ".agency-capture-"); err != nil {
		if err == errExists {
			errln("ERROR: capture destination already exists")
		} else {
			errln("ERROR: cannot create capture file safely")
		}
		return 1
	}
	outln("captured: " + relDest)
	return 0
}

var errExists = fmt.Errorf("exists")

func writeExclusiveFile(parent, target string, data []byte, prefix string) error {
	tmp := filepath.Join(parent, prefix+fmt.Sprint(os.Getpid())+"-"+randomSuffix()+".tmp")
	f, err := os.OpenFile(tmp, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0o600)
	if err != nil {
		return err
	}
	ok := false
	defer func() {
		f.Close()
		os.Remove(tmp)
	}()
	if _, err := f.Write(data); err != nil {
		return err
	}
	if err := f.Sync(); err != nil {
		return err
	}
	if err := f.Close(); err != nil {
		return err
	}
	if lexists(target) {
		return errExists
	}
	if err := os.Link(tmp, target); err != nil {
		if lexists(target) {
			return errExists
		}
		g, err2 := os.OpenFile(target, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0o600)
		if err2 != nil {
			if os.IsExist(err2) {
				return errExists
			}
			return err2
		}
		if _, err2 := g.Write(data); err2 != nil {
			g.Close()
			os.Remove(target)
			return err2
		}
		if err2 := g.Sync(); err2 != nil {
			g.Close()
			os.Remove(target)
			return err2
		}
		if err2 := g.Close(); err2 != nil {
			os.Remove(target)
			return err2
		}
	}
	ok = true
	_ = ok
	return nil
}
